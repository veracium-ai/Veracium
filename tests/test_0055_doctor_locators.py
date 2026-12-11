"""specs/0055 §4g, E2 and I17 at `veracium doctor` and at the stored models (research's F2, 2026-12-10).

The doctor printed a stored value three ways: a raw record id in a finding's list, a validation error's own text (which quotes
the row it could not read), and SQLite's message. Its findings now leave through one constructor, `Report.add`, which names each
id by §4g's locator and masks the message; an exception is named by its type. The models that hold stored text hide their input,
and their validators name the field and the rule.

The carrier table (specs/evidence/0055/carrier_boundaries.py) plants every position and reads the doctor as text and as JSON;
these cells hold what a table of "clean" cannot say: that the finding is still there, named, and which record it names.
"""
from __future__ import annotations

import ast
import contextlib
import importlib
import importlib.util
import inspect
import io
import json
import pathlib
import pkgutil
import sqlite3
import sys

import pytest
from pydantic import BaseModel, ValidationError

import veracium
from veracium import cli, doctor
from veracium import schema as S

ROOT = pathlib.Path(__file__).resolve().parent.parent


def _load(name, rel):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / rel)
        m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m)
    return sys.modules[name]


T = _load("_0055_inv_for_doctor", "tests/test_0055_invariants.py")
V = _load("_0055_vec_for_doctor", "specs/evidence/0055/vectors.py")
CB = _load("_0055_cb_for_doctor", "specs/evidence/0055/carrier_boundaries.py")
KEY = V.AWS_ID


def _sql(db, *statements):
    con = sqlite3.connect(db)
    for q, *a in statements:
        assert con.execute(q, a).rowcount != 0, q
    con.commit(); con.close()


def _store(tmp_path, revoked=False):
    db = str(tmp_path / "m.db")
    mem = T._mem(tmp_path)
    e = T._seed_edge(mem)
    if revoked:
        mem.revoke_source("u", None, "other-src", _reason())
    mem.close()
    return db, e.id


def _reason():
    from veracium.redaction import SOURCE_REVOCATION_REASONS
    return SOURCE_REVOCATION_REASONS[0]


def _printed(db, *more):
    """Everything `veracium doctor` prints, as text and as JSON."""
    out = []
    for flags in ((), ("--json",)):
        b = io.StringIO()
        with contextlib.redirect_stdout(b), contextlib.redirect_stderr(b):
            cli.main(["doctor", "--db", db, *more, *flags])
        out.append(b.getvalue())
    return out


def _diagnose(db):
    """The report, or a failure that says the doctor raised: the doctor ends in a report whatever the store holds."""
    try:
        return doctor.diagnose(db)
    except Exception as e:                                   # noqa: BLE001
        raise AssertionError(f"the doctor raised {type(e).__name__} on a damaged store") from e


def _findings(rep, check, has=""):
    return [f for f in rep.findings if f.check == check and has in f.message]


# ---- ids ------------------------------------------------------------------------------------------------------------

def test_a_shaped_id_on_an_unreadable_row_is_an_ordinal_and_an_ordinary_one_is_itself(tmp_path):
    db, eid = _store(tmp_path)
    _sql(db, ("UPDATE edges SET json='{bad' WHERE id=?", eid))
    assert _findings(doctor.diagnose(db), "rows", "does not parse")[0].ids == [eid]
    _sql(db, ("UPDATE edges SET id=? WHERE id=?", "e-" + KEY, eid))
    name = "record 1 of this report (edges, edge.identifier)"
    assert _findings(doctor.diagnose(db), "rows", "does not parse")[0].ids == [name]
    text, js = _printed(db)
    assert KEY not in text and KEY not in js and name in text and name in js


def _scan_text(db):
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        cli.main(["credentials", "scan", "--db", db])
    return b.getvalue()


def test_record_n_here_is_record_n_of_credentials_scan(tmp_path):
    """The operator's next step is `veracium credentials scan`, so the doctor names a record as the finder does, by the
    same number, in every check. RED against: the doctor numbering on its own."""
    db, eid = _store(tmp_path)
    _sql(db, ("UPDATE edges SET id=?, json='{bad' WHERE id=?", "e-" + KEY, eid))
    unreadable, = _findings(doctor.diagnose(db), "rows", "does not parse")[0].ids
    assert unreadable.startswith("record ") and unreadable + ":" in _scan_text(db)


def test_an_edge_and_an_episode_with_one_id_are_two_names(tmp_path):
    """research's first collision (2026-12-10): the episode took the edge's locator. RED against: a name kept by the raw id
    alone."""
    from veracium.schema import Episode, EvidenceAuthor, Provenance
    mem = T._mem(tmp_path)
    eid = T._seed_edge(mem).id
    mem.store.add_episode(Episode(id="p-1", user_id="u", date="2026-01-01", summary="s", provenance=Provenance(
        author_of_evidence=EvidenceAuthor.USER, evidence_ref="r", source_id="chat")))
    mem.close()
    db = str(tmp_path / "m.db")
    _sql(db, ("UPDATE edges SET id=?, json='{bad' WHERE id=?", KEY, eid), ("UPDATE episodes SET id=?, json='{bad'", KEY))
    rep, scanned = doctor.diagnose(db), _scan_text(db)
    (edge,), (episode,) = (f.ids for f in _findings(rep, "rows", "does not parse"))
    assert "(edges, " in edge and "(episodes, " in episode and edge.split(" (")[0] != episode.split(" (")[0]
    assert edge + ":" in scanned and episode + ":" in scanned


def test_a_missing_parent_is_named_through_its_row_and_never_as_it(tmp_path):
    """research's second collision: a reply on an edge that does not exist, both ids shaped. RED against: the missing edge
    taking the reply's locator."""
    mem = T._mem(tmp_path)
    eid = T._seed_edge(mem).id
    mem.reply("u", eid, kind="context", text="more context")
    mem.close()
    db, gone = str(tmp_path / "m.db"), V.GH
    _sql(db, ("UPDATE replies SET id=?, edge_id=?", KEY, gone))
    rep = doctor.diagnose(db)
    reply, = _findings(rep, "refs", "naming an edge that does not exist")[0].ids
    n = reply.split(" of this report")[0]
    assert reply == f"{n} of this report (replies, reply.identifier)" and reply + ":" in _scan_text(db)
    assert all(gone not in out and KEY not in out for out in _printed(db))
    from veracium import credential_finder as cf
    from veracium.store.sqlite import SqliteStore
    store = SqliteStore(db, allow_adopt=False)
    try:
        named = doctor.Report(db="x", readable=True)
        named.name_as_the_finder_does(cf.scan(store, None))
    finally:
        store.close()
    assert named.name(gone, "edge") == f"the edge that {n} of this report belongs to"


def test_every_finding_says_what_kind_of_record_it_lists():
    """A list with no kind would name a record by its check, so two kinds under one check could share an id and a name."""
    tree = ast.parse(inspect.getsource(doctor))
    bare = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and ast.unparse(n.func) == "rep.add" and len(n.args) > 3:
            if "of" not in {k.arg for k in n.keywords}:
                bare.append(ast.unparse(n.args[3]))
    listed = ("pending",                                        # named part by part where it is built
              "[x['locator'] for x in r['records']]",            # the finder's own
              "[f'{k[0]}:{k[1]}' for k in missing_required]")    # this build's schema objects, no record
    assert all("rep.name(" in b or b in listed for b in bare), bare
    from veracium.store import sqlite as SQ
    kinds = {k.value.value for n in ast.walk(tree) if isinstance(n, ast.Call) for k in n.keywords if k.arg == "of"
             and isinstance(k.value, ast.Constant)}
    assert kinds <= {"edge", "episode", "user", "redactions"} | {v[0] for v in SQ._CARRIER_SIDE_TABLES.values()}


def test_a_record_the_finder_does_not_hold_is_numbered_after_the_finders(tmp_path):
    """RED against: numbering from 1 again, so that `record 1` is two records in one report."""
    from veracium.credential_finder import Hit, locators
    hits = [Hit("u", "edges", "edge.text", "edge", "e-1", "edge", "e-1", {"aws_key": 1}),
            Hit("u", "edges", "edge.identifier", "edge", "e-" + KEY, "edge", "e-" + KEY, {"aws_key": 1})]
    rep = doctor.Report(db="x", readable=True)
    rep.name_as_the_finder_does(hits)
    assert rep.name("e-" + KEY, "edge") == locators(hits)[1] == "record 2 of this report (edges, edge.identifier)"
    assert rep.name("u-" + KEY, "user") == "record 3 of this report (user)"


def test_ordinary_ids_are_printed_in_every_check_that_lists_them(tmp_path):
    """A doctor that names nothing is no use on a damaged store: with no shape in the store, every id is itself."""
    db, eid = _store(tmp_path)
    _sql(db, ("UPDATE edges SET json=json_set(json, '$.supersedes', 'e-gone') WHERE id=?", eid),
         ("UPDATE edge_event SET edge_id='e-other' WHERE edge_id=?", eid))
    rep = doctor.diagnose(db)
    ids = {i for f in rep.findings for i in f.ids}
    assert {eid, "e-other"} <= ids and not any("of this report" in i for i in ids)
    assert eid in _printed(db)[0] and "e-other" in _printed(db)[0]


def test_a_shaped_user_is_named_by_locator_in_the_report_and_still_checked(tmp_path):
    """The store's own calls keep the raw id: a revocation standing for that user is still swept."""
    db, _eid = _store(tmp_path, revoked=True)
    user = "u-" + KEY
    con = sqlite3.connect(db)
    for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        if "user_id" in {c[1] for c in con.execute(f"PRAGMA table_info({t})")}:
            con.execute(f"UPDATE {t} SET user_id=? WHERE user_id='u'", (user,))
    con.execute("UPDATE edges SET json=json_set(json, '$.user_id', ?)", (user,))
    con.commit(); con.close()
    seen = []
    from veracium.store.sqlite import SqliteStore
    real = SqliteStore.standing_revocations
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(SqliteStore, "standing_revocations", lambda self, uid: seen.append(uid) or real(self, uid))
        rep = doctor.diagnose(db)
        doctor.diagnose(db, user=user)
    assert seen == [user, user]
    name, = rep.users
    assert name.startswith("record ") and name.endswith(" of this report (user)")
    assert all(KEY not in out for out in _printed(db) + _printed(db, "--user", user))


def test_the_raw_ids_the_report_holds_are_in_no_rendering(tmp_path):
    rep = doctor.Report(db="x", readable=True)
    assert rep.name("e-" + KEY, "edge") == rep.name("e-" + KEY, "edge") == "record 1 of this report (edge)"
    assert rep.name("e-2", "edge") == "e-2"
    assert rep.name("f-" + KEY, "edge") == "record 2 of this report (edge)"
    assert KEY not in json.dumps(doctor.to_json(rep)) + repr(rep) + doctor.render(rep)


@pytest.mark.parametrize("table", ["edges", "edge_event"])
def test_the_finder_reads_the_id_column_where_the_document_holds_another(tmp_path, table):
    """A damaged row: the shape is in the id column alone. RED against: reading the document's id only."""
    from veracium import credential_finder as cf
    from veracium.store.sqlite import SqliteStore
    db, eid = _store(tmp_path)
    _sql(db, (f"UPDATE {table} SET {'id' if table == 'edges' else 'edge_id'}=?", "e-" + KEY))
    store = SqliteStore(db, allow_adopt=False)
    try:
        hits = cf.scan(store, None)
    finally:
        store.close()
    assert {h.carrier for h in hits} == {("edge" if table == "edges" else table) + ".identifier"} and not hits[0].removable


# ---- messages -------------------------------------------------------------------------------------------------------

def test_a_row_cut_inside_a_value_is_reported_by_the_errors_type_alone(tmp_path):
    """research's measured case: a truncated write and a standing revocation. RED against: the exception's text."""
    db, eid = _store(tmp_path, revoked=True)
    con = sqlite3.connect(db); d = json.loads(con.execute("SELECT json FROM edges WHERE id=?", (eid,)).fetchone()[0]); con.close()
    t = json.dumps({**d, "object": "Denver " + KEY})
    _sql(db, ("UPDATE edges SET json=? WHERE id=?", t[:t.index(KEY) + len(KEY)], eid))
    f, = _findings(doctor.diagnose(db), "revocation", "could not be evaluated")
    assert f.message == "this check could not be evaluated: ValidationError"
    assert all(KEY not in out for out in _printed(db))


def test_an_error_whose_path_holds_stored_text_is_still_the_type_alone(tmp_path, monkeypatch):
    """A validation error's field path can be a mapping's key, which is stored text (research)."""
    class Holder(BaseModel):
        model_config = {"hide_input_in_errors": True}
        by: dict[str, int]
    with pytest.raises(ValidationError) as e:
        Holder.model_validate({"by": {"Denver, unshaped": "x"}})
    assert "Denver, unshaped" in str(e.value)

    def broken(*_a):
        raise e.value
    monkeypatch.setattr(doctor, "_check_revocation", broken)
    db, _ = _store(tmp_path)
    assert all("Denver, unshaped" not in out and "ValidationError" in out for out in _printed(db))


#: {what is damaged: (the statement, the check that must report it)}
DAMAGE = {
    "an edge id that is bytes": ("UPDATE edges SET id=x'ff00', json='{bad'", "rows"),
    "an episode id that is bytes": ("UPDATE episodes SET id=x'ff00'", "rows"),
    "a journal id that is bytes": ("UPDATE edge_event SET edge_id=x'ff00'", "refs"),
    "an edge that is a JSON list": ("UPDATE edges SET json='[1]'", "rows"),
    "an edge that is JSON null": ("UPDATE edges SET json='null'", "rows"),
    "an episode that is a JSON list": ("UPDATE episodes SET json='[1]'", "rows"),
    "an edge whose payload is bytes": ("UPDATE edges SET json=x'ff00'", "rows"),
    "an edge whose provenance is text": ("UPDATE edges SET json=json_set(json, '$.provenance', 'x')", "rows"),
    "a link that is a list": ("UPDATE edges SET json=json_set(json, '$.supersedes', json('[1]'))", "rows"),
}


@pytest.mark.parametrize("what", sorted(DAMAGE))
def test_a_row_no_check_foresaw_is_a_finding_not_a_crash(tmp_path, what):
    """The doctor is the tool for a damaged store: whatever a row holds, both forms print, exit 1, and name the check.
    RED at 6b0d06a9 for the lists, null, the provenance and the link, where the doctor raised."""
    from veracium.schema import Episode, EvidenceAuthor, Provenance
    mem = T._mem(tmp_path)
    T._seed_edge(mem)
    mem.store.add_episode(Episode(id="p-1", user_id="u", date="2026-01-01", summary="s", provenance=Provenance(
        author_of_evidence=EvidenceAuthor.USER, evidence_ref="r", source_id="chat")))
    mem.close()
    db, (statement, check) = str(tmp_path / "m.db"), DAMAGE[what]
    assert doctor.diagnose(db).exit_code == 0
    _sql(db, (statement,))
    rep = _diagnose(db)
    assert rep.exit_code == 1 and any(f.check == check and f.level == "error" for f in rep.findings)
    text, js = _printed(db)
    assert json.loads(js)["exit_code"] == 1 and check in text


def test_one_check_that_fails_leaves_the_others_running(tmp_path, monkeypatch):
    db, _ = _store(tmp_path)

    def broken(rep, *_a):
        rep.checks_run.append("journal")                     # as each check does before it starts
        raise KeyError("Denver, unshaped")
    monkeypatch.setattr(doctor, "_check_journal", broken)
    rep = _diagnose(db)
    f, = _findings(rep, "journal")
    assert (f.level, f.message) == ("error", "this check could not be evaluated: KeyError")
    assert {"refs", "sources", "credentials_at_rest"} <= set(rep.checks_run) and "journal" not in rep.checks_run
    assert "✘ journal" in doctor.render(rep)


def test_one_damaged_row_hides_no_defect_elsewhere(tmp_path):
    """research's sweep, over the fields the doctor's checks read: an edge damaged every way, beside another edge whose link
    dangles. RED against: a row whose `supersedes` is a list stopping the reference check for the whole store."""
    mem = T._mem(tmp_path)
    bad, other = T._seed_edge(mem, text="Denver").id, T._seed_edge(mem, text="Paris").id
    mem.close()
    db = str(tmp_path / "m.db")
    _sql(db, ("UPDATE edges SET json=json_set(json, '$.supersedes', 'nowhere') WHERE id=?", other))
    con = sqlite3.connect(db)
    whole = json.loads(con.execute("SELECT json FROM edges WHERE id=?", (bad,)).fetchone()[0])
    read = [(k,) for k in S.Edge.model_fields] + [("provenance", k) for k in S.Provenance.model_fields]
    hidden = []
    for path in read:
        for value in ([], ["x"], {"a": 1}, 5, None, "x"):
            d = json.loads(json.dumps(whole))
            (d if len(path) == 1 else d["provenance"])[path[-1]] = value
            con.execute("UPDATE edges SET json=? WHERE id=?", (json.dumps(d), bad)); con.commit()
            con.row_factory = sqlite3.Row
            rep = doctor.Report(db="x", readable=True)
            edges, episodes = doctor._load_rows(rep, con, None)
            for check, fn, args in (("refs", doctor._check_refs, (con, None, edges, episodes)),
                                    ("journal", doctor._check_journal, (con, None, edges)),
                                    ("sources", doctor._check_sources, (edges, episodes)),
                                    ("procedural", doctor._check_procedural, (edges,)),
                                    ("obligations", doctor._check_obligation_chains, (edges,))):
                rep.run(check, fn, *args)
            if not any(other in f.ids for f in _findings(rep, "refs", "dangling")) or _findings(rep, "refs", "evaluated"):
                hidden.append((".".join(path), value))
            con.row_factory = None
    con.close()
    assert hidden == [] and len(read) > 30


def test_sqlites_own_message_is_not_printed_and_the_failure_is_still_named(tmp_path):
    p = tmp_path / "text.db"; p.write_text("not sqlite " + KEY + "\n")
    f, = _findings(doctor.diagnose(str(p)), "file", "not a readable")
    assert f.message == "not a readable SQLite database: DatabaseError (SQLITE_NOTADB)"


def test_a_finding_and_the_path_are_masked(tmp_path):
    rep = doctor.Report(db="x", readable=True)
    rep.add("objects", "error", "missing: idx_ " + KEY)
    assert KEY not in rep.findings[0].message and "[credential withheld" in rep.findings[0].message
    d = tmp_path / KEY; d.mkdir()
    assert all(KEY not in out and "[credential withheld" in out for out in _printed(str(d / "none.db")))


def test_every_finding_leaves_through_the_one_constructor():
    """`Report.add` is the only place a Finding is made or a finding is put in the list, and no other line prints an
    exception, but the constructor's version refusals, whose text is the package's own."""
    tree = ast.parse(inspect.getsource(doctor))
    made = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and ast.unparse(n.func) in ("Finding", "self.findings.append")]
    add = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "add")
    assert len(made) == 2 and all(add.lineno <= n.lineno <= add.end_lineno for n in made)
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.Attribute) and n.attr in ("append", "extend", "insert")
                and ast.unparse(n.value) == "rep.findings"]
    caught = {h.name: ast.unparse(h.type) for h in ast.walk(tree) if isinstance(h, ast.ExceptHandler) and h.name}
    whole = []
    for h in ast.walk(tree):
        if isinstance(h, ast.ExceptHandler) and h.name:
            whole += [ast.unparse(h.type) for n in ast.walk(h) if isinstance(n, ast.FormattedValue)
                      and ast.unparse(n.value) in (h.name, f"str({h.name})", f"repr({h.name})")]
    assert caught and sorted(whole) == ["sv.PackageConsistencyError"] * 2 + ["sv.StoreVersionError"]


# ---- E2: the models ---------------------------------------------------------------------------------------------------

def _models():
    """Every Pydantic model class src/veracium defines, found by importing it."""
    out = set()
    for info in pkgutil.walk_packages(veracium.__path__, "veracium."):
        try:
            m = importlib.import_module(info.name)
        except ImportError:                                  # an optional extra this lane does not hold
            continue
        out |= {c for c in vars(m).values() if inspect.isclass(c) and issubclass(c, BaseModel) and c.__module__ == m.__name__}
    return out


def test_every_model_hides_its_input():
    models = _models()
    assert {S.Edge, S.Episode, S.Provenance, S.Confirmation, S.Reply, S.AgreementRecord} <= models and len(models) >= 20
    assert sorted(c.__name__ for c in models if c.model_config.get("hide_input_in_errors") is not True) == []


def test_no_stored_position_is_quoted_by_the_error_that_refuses_it():
    """Every string leaf of Edge and Episode holding a key: whatever refuses it, pydantic or our own validator, the error's
    text does not hold it. RED against: a validator that formats the value (three did)."""
    prov = S.Provenance(author_of_evidence=S.EvidenceAuthor.USER, evidence_ref="r", source_id="chat")
    refused = 0
    for base in (S.Edge(id="e", user_id="u", subject="user", relation="located_at", object="x", provenance=prov),
                 S.Episode(id="p", user_id="u", date="2026-01-01", summary="s", provenance=prov)):
        for path, kind in CB.leaf_paths(type(base)):
            doc = json.loads(base.model_dump_json())
            if path.startswith("agreement."):
                doc["agreement"] = {"markers": ["m"], "direction": "inbound", "lexicon": "v1"}
            CB._set_path(doc, path, kind, KEY)
            try:
                type(base).model_validate(doc)
            except ValidationError as e:
                refused += 1
                assert KEY not in str(e), path
    assert refused >= 10                                     # the enumeration reaches the refusing fields
    with pytest.raises(ValidationError) as e:
        S.AgreementRecord(markers=[KEY, KEY], direction="inbound", lexicon="v1")
    assert KEY not in str(e.value) and "duplicates an earlier marker" in str(e.value)


def test_no_check_of_a_stored_field_formats_a_value():
    """The same property read from the code, for the models the leaf walk does not reach: an error raised in schema.py holds a
    length, an index or a type's name, never a value. `Relation` is host configuration; the partition check runs at import."""
    tree = ast.parse(inspect.getsource(S))
    found = {}
    for top in tree.body:
        if isinstance(top, (ast.ClassDef, ast.FunctionDef)):
            for r in (n for n in ast.walk(top) if isinstance(n, ast.Raise) and n.exc is not None):
                for v in (n for n in ast.walk(r.exc) if isinstance(n, ast.FormattedValue)):
                    found.setdefault(top.name, set()).add(ast.unparse(v.value))
    stored = {c.__name__ for c in _models() if c.__module__ == S.__name__} - {"Relation"}
    assert {k: v for k, v in found.items() if k in stored} == {"AgreementRecord": {"i", "len(tok)"}}
    helpers = {t.name for t in tree.body if isinstance(t, ast.FunctionDef)}
    assert {k: v for k, v in found.items() if k in helpers - {"_check_assertion_view_partition"}} == {
        "as_utc_required": {"type(value).__name__"}}
