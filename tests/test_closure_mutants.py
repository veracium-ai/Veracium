"""Every PRODUCT finding closed from the rule's adoption on is killed by its own cited closure cells — the owner's
standing check.

The owner, 2026-10-10: "make it a standard check", then, on its scope, "Code fixes only". NARROWED by the owner
2026-12-05 to PRODUCT fixes (src/): a fix to evidence tooling, a spec gate or CI needs its closure row and no
per-finding mutant; the row is still reported. The rule's evidence: 0043's
mechanism mutation table (specs/evidence/0043/mutation-table.json) found that 4 of that spec's 10 implementation-round
closure rows cited cells that PASSED but did not kill the finding's defect as its verdict described it; other existing
tests did. A closure row whose evidence cannot fail when the defect returns is a claim, not evidence.

THE RULE. A closure row in specs/closure_findings.py is SUBJECT when
  (1) its finding was RAISED by a verdict dated on or after RULE_DATE — the raising verdict's date in specs/reviews.py,
      keyed by (spec, finding id), because ids such as F1 recur across specs; and
  (2) it is a PRODUCT fix — decided by the FIX, never by the evidence (citing a grep instead of a test must not escape
      the rule): a commit the row cites, in its fix text or its evidence, touches a .py under src/, or the fix text itself
      names one. One such file is enough, whatever else the commit touches. A subject-by-date row that cites no resolvable commit REFUSES: it
      cannot be classified. STATED LIMIT: the classifier sees only the commits a row CITES, so a product fix whose row
      cites only another commit and names no src/ file is classed as not a product fix (0007's SA-R1-01 and SA-R1-02:
      design findings, each citing its design fold). The report LISTS it; it does not make it impossible.
A subject row needs a row in a mutation table that DECLARES its spec (header "spec"; the directory is location only),
for (spec, id), GOOD and KILLED, by EXACTLY the cells the closure row cites now, in a table that is CURRENT: every
digest its header records equals the bytes on disk.

Outside the rule BY PROPERTY, computed, never listed: findings raised before RULE_DATE, and fixes that touch no
product code. Such rows under the date, and any non-node evidence a subject row also cites (a script, a grep — not proven by the table),
are REPORTED as a warning in the suite's summary, never silently dropped.

What a spec needs when its first subject finding closes: a campaign writing a table in this schema (header "spec",
"cells", "digests"; rows with "finding", "outcome", "good") with a `--check` — specs/evidence/0043/mutation_campaign.py is
the worked example. See the /pre-seal runbook.
"""
import hashlib
import importlib.util
import json
import pathlib
import re
import shlex
import subprocess
import warnings

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
RULE_DATE = "2026-10-10"


def _load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def _strict_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k!r}")
        out[k] = v
    return out


def _strict(path):
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_strict_pairs)


def mapped_view(mapping: dict, table: dict) -> dict:
    """The table read BY FINDING: the rows a finding-map names, re-tagged, and each finding's cells as the union of those
    rows' own named cells. Nothing is re-run and nothing is added: outcome, goodness, cells and digests are the table's."""
    if set(mapping) != {"spec", "table", "findings"} or mapping["spec"] != table.get("header", {}).get("spec"):
        raise ValueError("a finding-map holds exactly spec, table and findings, and its spec is its table's")
    if not table["header"].get("digests"):
        raise ValueError("the table binds no file by digest, so nothing would ever call it stale")
    by_id = {r["id"]: r for r in table["rows"]}
    if len(by_id) != len(table["rows"]):
        raise ValueError("the table repeats a mutant id")
    rows, cells = [], {}
    for fid, ids in mapping["findings"].items():
        if not isinstance(ids, list) or not ids or len(set(ids)) != len(ids) or not set(ids) <= set(by_id):
            raise ValueError(f"{fid}: its mutants are not a non-empty list of distinct ids of the table")
        bad = [i for i in ids if by_id[i].get("good") is not True or by_id[i].get("outcome") != "KILLED"]
        if bad:
            raise ValueError(f"{fid}: mapped mutants are not GOOD and KILLED: {bad}")
        hollow = [i for i in ids if not by_id[i].get("named_cells")
                  or not set(by_id[i]["named_cells"]) <= set(by_id[i].get("cells_failed") or [])]
        if hollow:
            raise ValueError(f"{fid}: mapped mutants are called KILLED, but not every named cell failed: {hollow}")
        loose = [i for i in ids if by_id[i].get("file") not in table["header"]["digests"]]
        if loose:
            raise ValueError(f"{fid}: the table digests leave out the file these mutants edit: {loose}")
        rows += [{**by_id[i], "finding": fid} for i in ids]
        cells[fid] = sorted({c for i in ids for c in by_id[i]["named_cells"]})
    return {"header": {**table["header"], "cells": cells}, "rows": rows}


def tables(root: pathlib.Path) -> list:
    """(path, parsed table) for every mutation table under specs/evidence, and, for a table with a `finding-map.json`
    beside it, its view by finding: one campaign then proves many closures, with no second table to re-run at every
    change to the same src/ files (0055's map, 2026-12-10)."""
    evidence = root / "specs" / "evidence"
    out = [(p, _strict(p)) for p in sorted(evidence.rglob("mutation-table.json"))]
    for m in sorted(evidence.rglob("finding-map.json")):
        mapping = _strict(m)
        if mapping.get("table") != "mutation-table.json":
            raise ValueError(f"{m}: names no table beside it")
        out.append((m, mapped_view(mapping, _strict(m.parent / "mutation-table.json"))))
    return out


def stale_digests(root: pathlib.Path, table: dict) -> list:
    out = []
    for rel, want in sorted(table.get("header", {}).get("digests", {}).items()):
        f = root / rel
        if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != want:
            out.append(rel)
    return out


def _tokens(cmd):
    """The command as the SHELL reads it: comments dropped (research, stage-1: an apostrophe inside a `# …` comment
    made plain shlex refuse 20 rows, and a node named only in a comment counted as cited though nothing runs it).
    With comments=True every row of specs/closure_findings.py parses (618 of 618, 2026-10-10), so there is no
    fallback: a command that does not parse is an error, not a guess."""
    return shlex.split(cmd, comments=True)


def git_classifier(root: pathlib.Path):
    """A callable: the set of files the commits cited in `text` touch, or None for a token git cannot resolve."""
    cache = {}

    def files(text):
        out = set()
        for tok in set(re.findall(r"\b[0-9a-f]{7,40}\b", text)):
            if tok not in cache:
                r = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", tok + "^{commit}"],
                                   capture_output=True, text=True)
                sha = r.stdout.strip() if r.returncode == 0 else None
                cache[tok] = set(subprocess.run(["git", "-C", str(root), "show", "--name-only", "--format=", sha],
                                                capture_output=True, text=True).stdout.split()) if sha else None
            if cache[tok] is not None:
                out |= cache[tok]
        return out
    return files


def _is_product(path):
    """A .py under src/. Evidence tooling, the specs/*.py gates and tests are not the product (the owner, 2026-12-05)."""
    return path.startswith("src/") and path.endswith(".py")


_NAMED_PRODUCT = re.compile(r"(?<![\w/.-])src/[\w/-]+\.py\b")       # a src/ path in prose, never `x/src/y.py`


def closure_mutant_problems(closures, reviews, mutation_tables, touched, root=ROOT, rule_date=RULE_DATE):
    """(problems, report). `touched(text)` returns the files the commits cited in `text` touch."""
    raised = {}
    for r in reviews:
        for fid in r.get("raised", []):
            raised.setdefault((r["spec"], fid), set()).add(r["date"])
    problems, report = [], []
    for row in closures:
        spec, fid, fix, evidence = row[0], row[3], row[5], row[-1]
        dates = raised.get((spec, fid))
        if not dates or len(dates) != 1:
            problems.append(f"{spec} {fid}: raised by {sorted(dates) if dates else 'no verdict'} in reviews.py — "
                            f"cannot be placed relative to the {rule_date} rule")
            continue
        if next(iter(dates)) < rule_date:
            continue
        files = touched(fix + " " + evidence)
        if not files:
            problems.append(f"{spec} {fid}: closed under the {rule_date} rule but cites no resolvable fix commit — "
                            f"cite it (fix text or `git show <sha>` evidence) so the rule can tell a product fix")
            continue
        if not any(_is_product(p) for p in files) and not _NAMED_PRODUCT.search(fix):
            report.append(f"{spec} {fid}: EXEMPT, not a product fix (no commit it cites touches a .py under src/, and its text names none)")
            continue
        toks = _tokens(evidence)
        cited = [t for t in toks if "::" in t]
        dropped = [t for t in toks if (t.endswith(".py") or t.endswith(".sh")) and "::" not in t
                   and not t.startswith("tests/")] + (["grep"] if "grep" in toks else [])
        if dropped:
            report.append(f"{spec} {fid}: its evidence also cites {dropped}, which no mutation table proves")
        mine = [(p, t, r) for p, t in mutation_tables if t.get("header", {}).get("spec") == spec
                for r in t.get("rows", []) if r.get("finding") == fid]
        if not mine:
            problems.append(f"{spec} {fid}: a PRODUCT fix closed under the {rule_date} rule with NO mechanism mutant in a "
                            f"mutation table declaring spec {spec}")
            continue
        ok = []
        for p, t, r in mine:
            stale = stale_digests(root, t)
            if stale:
                problems.append(f"{spec} {fid}: its mutation table {p.relative_to(root) if p.is_absolute() else p} is "
                                f"STALE (changed since --write: {stale})")
            elif r.get("good") is True and r.get("outcome") == "KILLED" and t.get("header", {}).get("cells", {}).get(fid) == cited:
                ok.append(r)
        if not ok and not any("STALE" in x and x.startswith(f"{spec} {fid}:") for x in problems):
            problems.append(f"{spec} {fid}: its mutant row(s) {[r.get('id') for _, _, r in mine]} are not GOOD, KILLED "
                            f"by exactly the cells the closure row cites now ({len(cited)} cited)")
    return problems, report


def _is_checkout():
    r = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--show-toplevel"], capture_output=True, text=True)
    return r.returncode == 0 and pathlib.Path(r.stdout.strip()).resolve() == ROOT.resolve()


def _real():
    return (_load(ROOT / "specs" / "closure_findings.py", "cm_cf").CLOSURES,
            _load(ROOT / "specs" / "reviews.py", "cm_rv").REVIEWS)


def test_every_product_finding_closed_under_the_rule_is_killed_by_its_own_cited_cells():
    closures, reviews = _real()
    dated = {(r["spec"], f): r["date"] for r in reviews for f in r.get("raised", [])}
    subject_by_date = [r for r in closures if dated.get((r[0], r[3]), "") >= RULE_DATE]
    if subject_by_date and not _is_checkout():
        pytest.skip("rows are subject by date, and telling a code fix needs the git history of their fix commits")
    problems, report = closure_mutant_problems(closures, reviews, tables(ROOT), git_classifier(ROOT))
    for line in report:
        warnings.warn(f"closure-mutant rule: {line}", UserWarning)
    assert problems == []


def test_every_mutation_table_declares_its_spec_and_is_current():
    found = tables(ROOT)
    assert found, "no mutation table under specs/evidence (0043's is the worked example)"
    for p, t in found:
        assert isinstance(t.get("header", {}).get("spec"), str), f"{p} declares no spec"
        assert stale_digests(ROOT, t) == [], f"{p} is stale"


def test_the_rule_is_placeable_every_closure_row_traces_to_one_raising_verdict_date():
    """The date half of the exemption is a computed property, so every row must have one (618 of 618, 2026-10-10)."""
    closures, reviews = _real()
    problems, _ = closure_mutant_problems(closures, reviews, [], lambda text: set(), rule_date="9999-12-31")
    assert problems == []


# ---- controls: each refusal and each pass, on synthetic records ------------------------------------------------------

A = ["tests/test_x.py::test_a"]
CODE, PROSE = (lambda text: {"src/veracium/x.py"}), (lambda text: {"specs/0099-x.md"})


def _row(spec, fid, nodes, fix="round 2 (abc1234): the fix", extra=""):
    return (spec, "external", 1, fid, "the defect", fix, ("$PY -m pytest " + " ".join(nodes) + extra).strip())


def _review(spec, date, raised):
    return {"spec": spec, "round": 1, "kind": "external", "date": date, "verdict": "x", "raised": raised}


def _table(spec, fid, cells, outcome="KILLED", good=True, digests=None):
    return {"header": {"spec": spec, "cells": {fid: cells}, "digests": digests or {}},
            "rows": [{"id": "m1", "file": "src.py", "finding": fid, "outcome": outcome, "good": good}]}


def test_controls_the_rule_refuses_and_passes_where_it_should(tmp_path):
    after, before = "2026-10-11", "2026-10-09"
    f = tmp_path / "src.py"; f.write_text("x = 1\n")
    digest = {"src.py": hashlib.sha256(b"x = 1\n").hexdigest()}
    P = pathlib.Path("specs/evidence/x/mutation-table.json")
    cases = {
        "pre-rule, no table: outside the rule": (
            [_row("0099", "R1", A)], [_review("0099", before, ["R1"])], [], CODE, None),
        "post-rule fix outside the product, no table: exempt, and reported": (
            [_row("0099", "R1", A)], [_review("0099", after, ["R1"])], [], PROSE, None),
        "post-rule product fix citing no resolvable commit": (
            [_row("0099", "R1", A)], [_review("0099", after, ["R1"])], [], lambda text: set(), "no resolvable fix commit"),
        "post-rule product fix, no table": (
            [_row("0099", "R1", A)], [_review("0099", after, ["R1"])], [], CODE, "NO mechanism mutant"),
        "post-rule product fix, GOOD and killed by the cited cells, current": (
            [_row("0099", "R1", A)], [_review("0099", after, ["R1"])], [(P, _table("0099", "R1", A, digests=digest))], CODE, None),
        "...a product fix citing a GREP instead of a test cannot escape": (
            [("0099", "external", 1, "R1", "d", "round 2 (abc1234)", "grep -q x specs/0099-x.md")],
            [_review("0099", after, ["R1"])], [], CODE, "NO mechanism mutant"),
        "the mutant SURVIVED": (
            [_row("0099", "R1", A)], [_review("0099", after, ["R1"])],
            [(P, _table("0099", "R1", A, outcome="SURVIVED", good=False, digests=digest))], CODE, "not GOOD"),
        "killed by cells the row no longer cites": (
            [_row("0099", "R1", A + ["tests/test_x.py::test_b"])], [_review("0099", after, ["R1"])],
            [(P, _table("0099", "R1", A, digests=digest))], CODE, "not GOOD"),
        "a table declaring ANOTHER spec, same bare id (research's shared-directory case)": (
            [_row("0099", "R1", A)], [_review("0099", after, ["R1"])],
            [(P, _table("0098", "R1", A, digests=digest))], CODE, "NO mechanism mutant"),
        "a STALE table (a digested file changed since --write)": (
            [_row("0099", "R1", A)], [_review("0099", after, ["R1"])],
            [(P, _table("0099", "R1", A, digests={"src.py": "0" * 64}))], CODE, "STALE"),
        "a row no verdict raised": ([_row("0099", "R7", A)], [_review("0099", after, ["R1"])], [], CODE, "cannot be placed"),
    }
    for name, (closures, reviews, tbls, touched, want) in cases.items():
        problems, report = closure_mutant_problems(closures, reviews, tbls, touched, root=tmp_path)
        if want is None:
            assert problems == [], (name, problems)
        else:
            assert problems and all(want in p for p in problems), (name, problems)
    # not the product, each alone: a gate, evidence tooling, a test, CI, src/ data, a src look-alike outside src/
    for path in ("specs/check_x.py", "specs/evidence/0099/run.py", "tests/test_x.py", ".github/x.py",
                 "src/veracium/store/evidence/x.json", "specs/evidence/0099/src/veracium/x.py"):
        problems, report = closure_mutant_problems([_row("0099", "R1", A)], [_review("0099", after, ["R1"])], [],
                                                   lambda text, path=path: {path}, root=tmp_path)
        assert problems == [] and report and "EXEMPT, not a product fix" in report[0], (path, problems, report)
        problems, _ = closure_mutant_problems([_row("0099", "R1", A)], [_review("0099", after, ["R1"])], [],
                                              lambda text, path=path: {path, "src/veracium/x.py"}, root=tmp_path)
        assert problems and "NO mechanism mutant" in problems[0], path          # beside product code it never exempts
    # a fix text that NAMES a src/ file is a product fix though its commit touches only prose; a look-alike path is not
    for named, subject in (("src/veracium/x.py", True), ("specs/evidence/0099/src/x.py", False), ("src/veracium/x.json", False)):
        problems, _ = closure_mutant_problems([_row("0099", "R1", A, fix=f"round 2 (abc1234): built in {named}.")],
                                              [_review("0099", after, ["R1"])], [], PROSE, root=tmp_path)
        assert bool(problems) is subject, (named, problems)
    commented = ("0099", "external", 1, "R1", "d", "round 2 (abc1234)", "$PY -m pytest tests/test_x.py  # tests/test_x.py::test_a")
    problems, _ = closure_mutant_problems([commented], [_review("0099", after, ["R1"])],
                                          [(P, _table("0099", "R1", A, digests=digest))], CODE, root=tmp_path)
    assert problems and "(0 cited)" in problems[0]                      # a node named only in a comment is not cited
    _, report = closure_mutant_problems([_row("0099", "R1", A)], [_review("0099", after, ["R1"])], [], PROSE, root=tmp_path)
    assert report and "EXEMPT, not a product fix" in report[0]
    _, report = closure_mutant_problems([_row("0099", "R1", A, extra=" && $PY specs/check_x.py")], [_review("0099", after, ["R1"])],
                                        [(P, _table("0099", "R1", A, digests=digest))], CODE, root=tmp_path)
    assert report and "specs/check_x.py" in report[0]                     # non-node evidence is SAID, not dropped


def test_controls_a_finding_map_adds_no_proof_the_table_does_not_hold(tmp_path):
    """The map is an index, so each way it could claim more than its table refuses, and a good one proves exactly its rows."""
    f = tmp_path / "src.py"; f.write_text("x = 1\n")
    rows = [{"id": "m1", "file": "src.py", "finding": "implementation", "outcome": "KILLED", "good": True, "named_cells": A, "cells_failed": A},
            {"id": "m4", "file": "src.py", "finding": "implementation", "outcome": "KILLED", "good": True, "named_cells": A, "cells_failed": []},
            {"id": "m6", "file": "other.py", "finding": "implementation", "outcome": "KILLED", "good": True, "named_cells": A, "cells_failed": A},
            {"id": "m5", "file": "src.py", "finding": "implementation", "outcome": "KILLED", "good": True, "named_cells": [], "cells_failed": A},
            {"id": "m2", "file": "src.py", "finding": "implementation", "outcome": "SURVIVED", "good": False, "named_cells": A},
            {"id": "m3", "file": "src.py", "finding": "implementation", "outcome": "KILLED", "good": True, "named_cells": ["tests/test_x.py::test_b"],
             "cells_failed": ["tests/test_x.py::test_b"]}]
    table = {"header": {"spec": "0099", "finding": "implementation", "cells": {}, "digests":
             {"src.py": hashlib.sha256(b"x = 1\n").hexdigest()}}, "rows": rows}
    good = {"spec": "0099", "table": "mutation-table.json", "findings": {"R1": ["m1"]}}
    refuse = {"another spec": {**good, "spec": "0098"}, "an extra key": {**good, "note": "x"},
              "no mutant": {**good, "findings": {"R1": []}}, "an unknown mutant": {**good, "findings": {"R1": ["m9"]}},
              "a repeated mutant": {**good, "findings": {"R1": ["m1", "m1"]}},
              "a mutant that survived": {**good, "findings": {"R1": ["m1", "m2"]}},
              "a bare string": {**good, "findings": {"R1": "m1"}},
              "a kill with no failed cell": {**good, "findings": {"R1": ["m4"]}},
              "a kill that names no cell": {**good, "findings": {"R1": ["m5"]}},
              "a mutated file the digests leave out": {**good, "findings": {"R1": ["m6"]}}}
    for name, mapping in refuse.items():
        with pytest.raises(ValueError):
            mapped_view(mapping, table)
            pytest.fail(name)
    with pytest.raises(ValueError):
        mapped_view(good, {**table, "rows": rows + [rows[0]]})
    with pytest.raises(ValueError):
        mapped_view(good, {**table, "header": {**table["header"], "digests": {}}})
    view = [(pathlib.Path("x/finding-map.json"), mapped_view(good, table))]
    reviews = [_review("0099", "2026-10-11", ["R1", "R2"])]
    run = lambda row, v=view: closure_mutant_problems([row], reviews, v, CODE, root=tmp_path)[0]
    assert run(_row("0099", "R1", A)) == []
    assert "NO mechanism mutant" in run(_row("0099", "R2", A))[0]                           # an unmapped finding gains nothing
    assert "not GOOD" in run(_row("0099", "R1", A + ["tests/test_x.py::test_b"]))[0]        # m3's cell is not m1's
    f.write_text("x = 2\n")
    assert "STALE" in run(_row("0099", "R1", A))[0]                                         # the table's own digests decide


def test_control_the_rule_on_real_rows_and_the_real_git_history():
    """The classifier on the repository's own record, both ways: 0048's product findings refuse without their tables and
    pass with them; 0043's ten implementation-round findings were fixed in evidence tooling only, so the narrowed rule
    (the owner, 2026-12-05) asks no mutant of them even with the date moved back, and says so."""
    if not _is_checkout():
        pytest.skip("telling a code fix needs the git history of the fix commits")     # the inventoried words (specs/skip_inventory.py)
    closures, reviews = _real()
    touched = git_classifier(ROOT)
    rows = [r for r in closures if r[0] == "0048"]
    tooling = {"0048-R1-04", "0048-R1-05", "0048-R2-01"}
    product = {r[3] for r in rows} - tooling
    assert len(product) >= 10
    problems, report = closure_mutant_problems(rows, reviews, [], touched)
    assert {p.split(":")[0].split()[1] for p in problems} == product and all("NO mechanism mutant" in p for p in problems)
    assert {x.split(":")[0].split()[1] for x in report if "EXEMPT" in x} == tooling
    problems, _ = closure_mutant_problems(rows, reviews, tables(ROOT), touched)
    assert problems == []
    rows = [r for r in closures if r[0] == "0043" and r[2] >= 5]
    assert len(rows) == 10
    problems, report = closure_mutant_problems(rows, reviews, [], touched, rule_date="2026-10-01")
    assert problems == [] and len([x for x in report if "EXEMPT, not a product fix" in x]) == 10, (problems, report)
