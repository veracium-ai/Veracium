"""specs/0055: every credential mask in src/ is held by a test that fails without it (research's closing read of 486294cb,
2026-12-10: eight masks could be removed and no test noticed; a count by CALL, not by line, found more).

Part 1, the census: every call of a mask outside credentials.py is removed by a mutant of 0055's table, so a new call with no
mutant is red. The product reaches a mask in one form; every other form is refused, and every function of credentials.py is
classed, so neither a disguised call nor a new helper can slip past the count.
Part 2, the cells: one per call that no older test held. Each plants a value PAST the screens (a legacy row, or a model that
writes a key), drives the one function that masks it, asserts the value is gone, and asserts the placeholder is there, so a
cell cannot pass by never reaching its text. A mask that another layer repeats is driven at its own function.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import pathlib
import sqlite3
import sys
from datetime import datetime, timezone
from types import SimpleNamespace as NS

import pytest

from veracium import EvidenceAuthor, EvidenceContext, Memory, MemoryConfig
from veracium.schema import Disclosure, Edge, Episode, Provenance, Volatility

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "src" / "veracium"


def _load(name, rel):
    if name not in sys.modules:
        spec = importlib.util.spec_from_file_location(name, ROOT / rel)
        m = importlib.util.module_from_spec(spec); sys.modules[name] = m; spec.loader.exec_module(m)
    return sys.modules[name]


V = _load("veracium_0055_vectors_for_mask_sites", "specs/evidence/0055/vectors.py")
KEY, HELD = V.AWS_ID, "[credential withheld"


# ---- part 1: the census -------------------------------------------------------------------------------------------------
#
# The product writes a mask in ONE form, `_cred.<name>(...)`, with `_cred` bound by one import. The census reads that form and
# REFUSES every other way to reach a mask, instead of trying to see through it: an alias, a local import, getattr, a mask passed
# as a value, another module's `_cred`. Every function of credentials.py is classed, so a new helper is red until it is. And the
# members src/ names through `_cred` are a CLOSED list (research's read of 6b0d06a9): a mask made some other way in
# credentials.py (an assignment, a lambda, a class's method, a function under an `if`) is a name that is on no list.
# What it does not see: a mask written by hand with no name of credentials.py in it.

ALIAS = "_cred"
IMPORTS = {"from . import credentials as _cred", "from .. import credentials as _cred"}


#: what src/ names through `_cred` beside the masks. A new member is red until it is read and put here.
MEMBERS = frozenset((
    "ArgumentRefused", "ArgumentTypeRefused", "CREDENTIAL_SHAPES_VERSION", "ClosedText", "CredentialRefused", "PEM_REOPEN",
    "ProductExit", "WithheldStderrHandler", "audit_fields", "chain_safe_offset", "closed_failure_text", "current_surface",
    "exact", "first_class", "merge_report", "on_surface", "outward_text", "path_segment", "pem_open_before",
    "run_entry", "scan", "withheld_defect"))


def _functions(credentials: str) -> dict:
    return {n.name: n for n in ast.parse(credentials).body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def masks(credentials: str) -> set:
    """The functions of credentials.py that return masked text: `mask`, `mask_from`, and each one that uses one of them."""
    fns, out = _functions(credentials), {"mask", "mask_from"}
    while True:
        more = {f for f, n in fns.items() if f not in out and {x.id for x in ast.walk(n) if isinstance(x, ast.Name)} & out}
        if not more:
            return out & set(fns)
        out |= more


def _looks_up(p) -> bool:
    """`p` finds something by name: a subscript, or a call of getattr, an import function or a mapping's `get`."""
    f = p.func if isinstance(p, ast.Call) else None
    name = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else ""
    return isinstance(p, ast.Subscript) or name in ("getattr", "__import__", "import_module", "attrgetter", "get")


def read_module(text: str, family: set) -> tuple:
    """({(function, call source): count}, [refused forms]) of one module."""
    tree = ast.parse(text)
    parent = {c: n for n in ast.walk(tree) for c in ast.iter_child_nodes(n)}
    calls, refused, stack = {}, [], []

    def walk(n):
        named = isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        if named:
            stack.append(n.name)
        at = f"line {getattr(n, 'lineno', '?')}"
        if isinstance(n, (ast.Import, ast.ImportFrom)) and "credentials" in ast.unparse(n).replace(",", " ").replace(".", " ").split():
            if ast.unparse(n) not in IMPORTS:                    # the same import inside a function binds the same name: read
                refused.append(f"{at}: credentials imported as `{ast.unparse(n)}`")
        elif ALIAS in (getattr(n, "name", None), getattr(n, "asname", None), getattr(n, "arg", None),
                       getattr(n, "rest", None)) and not isinstance(parent.get(n), (ast.Import, ast.ImportFrom)):
            refused.append(f"{at}: `{ALIAS}` bound to something else")       # a def, a class, a parameter, an except, a match
        elif isinstance(n, (ast.Import, ast.ImportFrom)) and any(ALIAS in (a.name, a.asname) for a in n.names):
            if ast.unparse(n) not in IMPORTS:
                refused.append(f"{at}: `{ALIAS}` imported as `{ast.unparse(n)}`")
        elif isinstance(n, ast.Name) and n.id == ALIAS:
            p = parent.get(n)
            if not isinstance(p, ast.Attribute):
                refused.append(f"{at}: `{ALIAS}` used as a value, not to name one of its members")
            elif p.attr not in family and p.attr not in MEMBERS:
                refused.append(f"{at}: `{ast.unparse(p)}` is neither a mask nor a member the census knows")
        elif isinstance(n, ast.Name) and n.id in family:
            refused.append(f"{at}: `{n.id}` without `{ALIAS}.`")
        elif isinstance(n, ast.Attribute) and n.attr == ALIAS:
            refused.append(f"{at}: another module's `{ALIAS}`, `{ast.unparse(n)}`")
        elif isinstance(n, ast.Attribute) and n.attr in family:
            p = parent.get(n)
            if not (isinstance(n.value, ast.Name) and n.value.id == ALIAS):
                refused.append(f"{at}: `{ast.unparse(n)}` names a mask through something else")
            elif not (isinstance(p, ast.Call) and p.func is n):
                refused.append(f"{at}: `{ast.unparse(n)}` used as a value, not called")
            else:
                k = (".".join(stack), " ".join(ast.get_source_segment(text, p).split()))
                calls[k] = calls.get(k, 0) + 1
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and (
                n.value in family or n.value.endswith(".credentials")
                or (n.value == "credentials" and _looks_up(parent.get(n)))):     # alone, it is the CLI verb's name
            refused.append(f"{at}: the name {n.value!r} as a string")
        for c in ast.iter_child_nodes(n):
            walk(c)
        if named:
            stack.pop()
    walk(tree)
    return calls, refused


def unheld(modules: dict, mutants, family: set) -> list:
    """The mask calls no mutant removes. `modules` is {relative path: text}; a call written twice in one function needs
    both copies removed, by one mutant or by several."""
    base = {rel: read_module(t, family)[0] for rel, t in modules.items()}
    removed: dict = {}
    for m in mutants:
        rel = m[2]
        if rel not in modules:
            continue
        for old, new in m[3]:                                 # each edit alone, so two edits of one call are two removals
            after = read_module(modules[rel].replace(old, new), family)[0]
            for k, v in base[rel].items():
                if after.get(k, 0) < v:
                    removed.setdefault((rel, k), {})[modules[rel].find(old)] = v - after.get(k, 0)
    return sorted(f"{rel} {q}: {c}" for rel, calls in base.items() for (q, c), v in calls.items()
                  if sum(removed.get((rel, (q, c)), {}).values()) < v)


def _modules():
    return {str(p.relative_to(ROOT)): p.read_text(encoding="utf-8")
            for p in sorted(SRC.rglob("*.py")) if p.name != "credentials.py"}


CREDENTIALS = (SRC / "credentials.py").read_text(encoding="utf-8")
#: the functions of credentials.py that return no masked text. A new one is red until it is put here or is a mask.
NOT_A_MASK = frozenset((
    "_closed_log_arg", "_closed_type", "_content_free", "_declared_argument_names", "_declared_error_types",
    "_declared_field_names", "_declared_model_walk", "_declared_titles", "_display_safe", "_exit_display_safe", "_fold",
    "_formats_as", "_loc_segment", "_looks_generated", "_mask_once", "_norm_char", "_normalise", "_product_exit_ok",
    "_pydantic_errors", "_run", "_settled", "_value_ok", "_withheld", "_withheld_showwarning",
    "_withheld_thread_exception", "_withheld_unraisable", "audit_fields", "chain_safe_offset", "closed_failure_text",
    "closed_log_line", "current_surface", "entry_exit", "exact", "first_class", "install_outward_hooks", "merge_report",
    "on_surface", "outward_text", "path_segment", "pem_open_before", "run_entry", "scan", "withheld_defect"
))


def test_every_function_of_credentials_is_classed():
    family = masks(CREDENTIALS)
    assert family >= {"mask", "mask_text", "mask_from", "mask_deep", "masked_edge", "without_values"}
    assert set(_functions(CREDENTIALS)) - family == NOT_A_MASK


def test_src_reaches_a_mask_in_the_one_form_the_census_reads():
    family = masks(CREDENTIALS)
    assert {rel: r for rel, t in _modules().items() if (r := read_module(t, family)[1])} == {}


def test_the_closed_list_holds_only_members_in_use_and_no_mask():
    """A name src/ no longer uses leaves the list, so it cannot come back as something else unread; a function on it is
    classed as no mask; every name on it exists."""
    used = {n.attr for t in _modules().values() for n in ast.walk(ast.parse(t))
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == ALIAS}
    assert used - masks(CREDENTIALS) == MEMBERS
    assert MEMBERS & set(_functions(CREDENTIALS)) <= NOT_A_MASK
    from veracium import credentials
    assert [m for m in sorted(MEMBERS) if not hasattr(credentials, m)] == []


def test_every_mask_call_in_src_is_removed_by_a_mutant_of_the_table():
    sys.path.insert(0, str(ROOT / "specs" / "evidence"))
    try:
        im = _load("veracium_0055_mutants_for_mask_sites", "specs/evidence/0055/implementation_mutants.py")
    finally:
        sys.path.pop(0)
    modules, family = _modules(), masks(CREDENTIALS)
    assert sum(sum(read_module(t, family)[0].values()) for t in modules.values()) >= 62      # the census sees the product
    assert unheld(modules, im.MUTANTS, family) == []


_HEAD = "from . import credentials as _cred\n"
_HIDDEN = {
    "an alias of a mask": "m = _cred.mask_text\ndef f(a):\n    return m(a)\n",
    "an alias of the module": "c = _cred\ndef f(a):\n    return c.mask_text(a)\n",
    "a mask passed as a function": "def f(xs):\n    return list(map(_cred.mask_text, xs))\n",
    "getattr with the name": "def f(a):\n    return getattr(_cred, 'mask_text')(a)\n",
    "getattr with a built name": "def f(a, n):\n    return getattr(_cred, 'mask' + n)(a)\n",
    "a local import under another name": "def f(a):\n    from . import credentials as c\n    return c.mask_text(a)\n",
    "getattr on the package": "import veracium\ndef f(a, n):\n    return getattr(getattr(veracium, 'credentials'), n)(a)\n",
    "a direct import of a mask": "from .credentials import mask_text\ndef f(a):\n    return mask_text(a)\n",
    "a direct import under another name": "from .credentials import mask_text as clean\ndef f(a):\n    return clean(a)\n",
    "the module under another name": "from . import credentials\ndef f(a):\n    return credentials.mask_text(a)\n",
    "importlib": "import importlib\ndef f(a, n):\n    return vars(importlib.import_module('veracium.credentials'))[n](a)\n",
    "another module's _cred": "from . import ingest\ndef f(a):\n    return ingest._cred.mask_text(a)\n",
}


@pytest.mark.parametrize("form", list(_HIDDEN))
def test_controls_a_mask_reached_in_another_form_is_refused(form):
    family = masks(CREDENTIALS)
    assert read_module(_HEAD + "def g(a):\n    return _cred.mask_text(a)\n", family) == ({("g", "_cred.mask_text(a)"): 1}, [])
    local = "def g(a):\n    from . import credentials as _cred\n    return _cred.mask_text(a)\n"
    assert read_module(local, family) == ({("g", "_cred.mask_text(a)"): 1}, [])        # the one form, bound locally, is counted
    assert read_module(_HEAD + _HIDDEN[form], family)[1], form


#: research's forms (attack_census.py, 2026-12-10): {name: (what is added to credentials.py, the module that uses it)}
_MADE_ELSEWHERE = {
    "an assigned alias": ("tidy = mask_text\n", "_cred.tidy(a)"),
    "a lambda": ("tidy = lambda t: mask_text(t)\n", "_cred.tidy(a)"),
    "a partial": ("import functools\ntidy = functools.partial(mask_text)\n", "_cred.tidy(a)"),
    "a class whose method masks": ("class Tidy:\n    def run(self, t):\n        return mask_text(t)\n", "_cred.Tidy().run(a)"),
    "a function under an if": ("if True:\n    def tidy(t):\n        return mask_text(t)\n", "_cred.tidy(a)"),
    "a dict of masks": ("BY = {'x': mask_text}\n", "_cred.BY['x'](a)"),
    "the module's __dict__": ("", "_cred.__dict__['mask' + '_text'](a)"),
    "the unlisted private helper": ("", "_cred._mask_once(a)[0]"),
}
_BOUND_ELSEWHERE = {
    "another module": "def f(a):\n    from . import other as _cred\n    return _cred.exact(a)\n",
    "a plain import": "import other as _cred\ndef f(a):\n    return _cred.exact(a)\n",
    "a parameter": "def f(a, _cred=None):\n    return _cred.exact(a)\n",
    "a keyword-only parameter": "def f(a, *, _cred):\n    return _cred.exact(a)\n",
    "a lambda's parameter": "f = lambda a, _cred: _cred.exact(a)\n",
    "a function": "def _cred():\n    pass\n",
    "a class": "class _cred:\n    exact = str\n",
    "an except": "def f(a):\n    try:\n        a()\n    except ValueError as _cred:\n        return _cred.exact(a)\n",
    "an assignment": "_cred = object()\n",
    "a for": "def f(xs):\n    for _cred in xs:\n        _cred.exact(xs)\n",
    "a star import": "from .credentials import *\n",
}


@pytest.mark.parametrize("form", sorted(_MADE_ELSEWHERE))
def test_controls_a_mask_made_another_way_is_on_no_list(form):
    added, use = _MADE_ELSEWHERE[form]
    family = masks(CREDENTIALS + "\n\n" + added)
    module = _HEAD + "def f(a):\n    return {}\n"
    assert read_module(module.format("_cred.exact(a)"), family) == ({}, [])              # a listed member passes
    assert read_module(module.format(use), family)[1], form


@pytest.mark.parametrize("form", sorted(_BOUND_ELSEWHERE))
def test_controls_the_alias_bound_to_anything_else_is_refused(form):
    assert read_module(_BOUND_ELSEWHERE[form], masks(CREDENTIALS))[1], form


def test_controls_the_census_counts_each_copy_and_a_new_helper_is_a_mask():
    family = masks(CREDENTIALS)
    two = _HEAD + "def f(a, b):\n    x = _cred.mask_text(a)\n    y = _cred.mask_text(a)\n    return x, y\n"
    one = ("m", "product", "m.py", [("x = _cred.mask_text(a)", "x = a")])
    both = ("m", "product", "m.py", [("x = _cred.mask_text(a)", "x = a"), ("y = _cred.mask_text(a)", "y = a")])
    assert len(unheld({"m.py": two}, [], family)) == 1
    assert len(unheld({"m.py": two}, [one], family)) == 1                      # the second copy still has no mutant
    assert unheld({"m.py": two}, [both], family) == []
    assert len(unheld({"m.py": two.replace("return x, y", "return x, _cred.mask_deep(y)")}, [both], family)) == 1
    helper = CREDENTIALS + "\n\ndef tidy(text):\n    return mask_text(text)\n"
    assert "tidy" in masks(helper)                                             # a wrapper under any name joins the family
    other = CREDENTIALS + "\n\ndef scrub(text):\n    return text.replace('x', 'y')\n"
    assert set(_functions(other)) - masks(other) != NOT_A_MASK                 # and any other new function must be classed


# ---- part 2: the cells --------------------------------------------------------------------------------------------------

class Model:
    """Answers what it is told to, per role, and records each prompt."""

    def __init__(self, episode="a plain note", wiki="WIKI"):
        self.prompts, self.episode, self.wiki = [], episode, wiki

    def __call__(self, prompt, *, system=None, role="compile", json_schema=None):
        self.prompts.append((role, prompt))
        return json.dumps({"triples": [], "episode": self.episode, "instructions": []}) if role == "distill" else self.wiki


def _mem(tmp_path, model=None):
    return Memory(llm=model or Model(), config=MemoryConfig(db_path=str(tmp_path / "m.db"), wiki_recompile_after_writes=0))


def _prov(ref, author=EvidenceAuthor.USER, **kw):
    return Provenance(author_of_evidence=author, evidence_ref=ref, source_id="chat", **kw)


def _edge(i, subject, relation, obj, author=EvidenceAuthor.USER, **kw):
    return Edge(id=i, user_id="u", subject=subject, relation=relation, object=obj, provenance=_prov("ev-" + i, author), **kw)


def _plant(tmp_path, table, rid, **fields):
    """Written straight into the row (and the journal), as a store from before 0055 holds it."""
    con = sqlite3.connect(str(tmp_path / "m.db"))
    try:
        doc = {**json.loads(con.execute(f"SELECT json FROM {table} WHERE id=?", (rid,)).fetchone()[0]), **fields}
        con.execute(f"UPDATE {table} SET json=? WHERE id=?", (json.dumps(doc), rid))
        if table == "edges":
            con.execute("UPDATE edges SET subject=?, object=? WHERE id=?", (doc["subject"], doc["object"], rid))
            con.execute("UPDATE edge_event SET state=? WHERE edge_id=?", (json.dumps(doc), rid))
        con.commit()
    finally:
        con.close()


def _held(text, value=KEY):
    text = text if isinstance(text, str) else json.dumps(text, default=str)
    assert value not in text, text[:400]
    assert HELD in text, text[:400]                                            # the planted text was reached


def _contested(mem, who, tmp_path, **planted):
    from veracium.graph import apply_supersession
    first, second = (EvidenceAuthor.USER, EvidenceAuthor.SYSTEM) if who == "user" else (EvidenceAuthor.SYSTEM, EvidenceAuthor.USER)
    mem.store.add_edge(_edge("c1", who, "located_at", "Boston", first))
    apply_supersession(mem.store, _edge("c2", who, "located_at", "Denver", second), mem.config.relations)
    for i in ("c1", "c2"):
        _plant(tmp_path, "edges", i, **planted)


@pytest.mark.parametrize("what", ["subject", "member"])
def test_a_contested_line_masks_its_heading_and_its_members(tmp_path, what):
    mem = _mem(tmp_path)
    if what == "subject":
        _contested(mem, "person:Dana", tmp_path, subject="person:Dana " + KEY)
    else:
        _contested(mem, "user", tmp_path)
        _plant(tmp_path, "edges", "c1", object="Boston " + KEY)
    text = mem.recall("u", "where is Dana").context
    line = [ln for ln in text.split("\n") if "CONTESTED (" in ln]
    mem.close()
    assert len(line) == 1, text
    _held(line[0])


def test_a_contested_lines_relation_is_masked(tmp_path):
    """A functional relation's name is the host's registry's, and a host can register any name."""
    mem = _mem(tmp_path)
    group = NS(subject="user", relation="key " + KEY, exposed=[_edge("c9", "user", "located_at", "Boston")],
               members=[], exposed_total=1, distinct_values=1)
    try:
        line, _squeezed, _n = mem._contested_line(group)
    finally:
        mem.close()
    _held(line)


@pytest.mark.parametrize("field", ["summary", "date"])
@pytest.mark.parametrize("author", [EvidenceAuthor.USER, EvidenceAuthor.THIRD_PARTY], ids=["assertable", "fenced"])
def test_recall_masks_an_episodes_summary_and_date_in_both_sections(tmp_path, author, field):
    mem = _mem(tmp_path)
    mem.store.add_episode(Episode(id="ep1", user_id="u", date="2026-11-24", summary="plain",
                                  provenance=_prov("ep1", author, disclosure=Disclosure.MENTIONABLE if author is EvidenceAuthor.USER
                                                   else Disclosure.USE_ONLY)))
    _plant(tmp_path, "episodes", "ep1", **{field: ("2020-01-01 " if field == "date" else "note ") + KEY})
    r = mem.recall("u", "note plain")
    mem.close()
    _held(r.grounded if author is EvidenceAuthor.USER else r.unverified)


def test_the_briefing_masks_a_recent_episode(tmp_path):
    mem = _mem(tmp_path)
    mem.store.add_episode(Episode(id="ep1", user_id="u", date=datetime.now(timezone.utc).date().isoformat(), summary="plain", provenance=_prov("ep1")))
    _plant(tmp_path, "episodes", "ep1", summary="note " + KEY)
    text = mem.recall("u").context
    mem.close()
    _held(text)


@pytest.mark.parametrize("field", ["summary", "date"])
def test_the_compile_prompt_masks_an_episode(tmp_path, field):
    from veracium import compile as _compile
    model = Model(); mem = _mem(tmp_path, model)
    mem.store.add_episode(Episode(id="ep1", user_id="u", date="2026-11-24", summary="plain", provenance=_prov("ep1")))
    _plant(tmp_path, "episodes", "ep1", **{field: ("2020-01-01 " if field == "date" else "note ") + KEY})
    _compile.compile_wiki(mem.store, model, "u", mem.config.relations)
    mem.close()
    _held(model.prompts[-1][1])


def test_the_compiled_wiki_masks_what_the_model_wrote(tmp_path):
    from veracium import compile as _compile
    model = Model(wiki="## USER MODEL\n- the key is " + KEY); mem = _mem(tmp_path, model)
    mem.store.add_edge(_edge("e1", "user", "located_at", "Denver"))
    body = _compile.compile_wiki(mem.store, model, "u", mem.config.relations)
    stored = mem.store.get_wiki("u")[0]
    mem.close()
    _held(body)
    _held(stored)


def test_the_episode_the_model_wrote_is_masked_where_stored_and_returned(tmp_path):
    mem = _mem(tmp_path, Model(episode="the user's key is " + KEY))
    result = mem.remember("u", "I like tea", context=EvidenceContext.direct())
    stored = [e.summary for e in mem.store.episodes("u")]
    mem.close()
    _held(stored)
    _held(result)
    assert result["credentials_withheld"]["episode"] == {"aws_access_key_id": 1}


def test_describe_procedures_masks_the_summary_and_the_attribution(tmp_path):
    mem = _mem(tmp_path)
    mem.record_procedure("u", "deploys on Fridays", author=EvidenceAuthor.USER, context=EvidenceContext.direct(basis="stated"))
    (eid,) = [e.id for e in mem.store.edges("u", active_only=False, include_quarantined=True)]
    _plant(tmp_path, "edges", eid, object="deploys with " + KEY)
    (d,) = mem.describe_procedures("u").descriptions
    mem.close()
    _held(d.summary)
    _held(d.attribution)


def test_a_line_is_masked_before_it_is_cut():
    """A key cut in half is not a key the renderer's own mask would name, so the clamp masks first."""
    from veracium.budgets import clamp_edge_line
    from veracium.graph import render_edges
    cut = 0
    for pad in range(60):
        line = clamp_edge_line(_edge("e9", "user", "located_at", "x" * pad + " " + KEY + " y" * 40), 24, render_edges)
        assert KEY[:9] not in line, line
        cut += "[credential" in line
    assert cut                                                                 # some widths show the placeholder itself


def test_each_renderer_masks_at_its_own_function():
    """The backstop's layers, each driven alone: what masks before them in a full recall is not in the call."""
    from veracium.asof.resolve import INDETERMINATE, Resolution, render_line
    from veracium.graph import edge_subject_span, render_edges
    e = _edge("e1", "person:Dana " + KEY, "works_as", "nurse " + KEY, note="n " + KEY)
    _held(render_edges([e]))
    _held(edge_subject_span(e)[0])
    now = datetime.now(timezone.utc)
    _held(render_line(e, Resolution(edge_id="e1", outcome=INDETERMINATE, tag="t", valid_from=now, invalidated_at=None,
                                    invalidation_reason=None, status="open"), now))


def test_the_diagnostics_log_masks_a_degradation_and_a_short_tail(tmp_path):
    from veracium.diagnostics import DiagnosticsConfig, Reporter
    log = tmp_path / "v.log"
    Reporter(DiagnosticsConfig(log_path=str(log), log_enabled=True)).record_degrade("remember", "unparseable", {"cause": "key " + KEY})
    _held(log.read_text(encoding="utf-8"))
    log.write_text("an older line, written unmasked: " + KEY + "\n", encoding="utf-8")
    _held(Reporter(DiagnosticsConfig(log_path=str(log), log_enabled=True)).log_tail())


@pytest.mark.parametrize("field", ["edge-reason", "episode-retired", "episode-kind"])
def test_the_import_commit_masks_the_value_its_refusal_quotes(tmp_path, monkeypatch, field):
    """The store's own closure at import, reached as a caller that skipped the import screen would reach it: the plan is
    changed after the screen, at the store's door."""
    from veracium.store.sqlite import SqliteStore
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    a = _mem(tmp_path / "a"); a.remember("u", "I like tea", context=EvidenceContext.direct())
    a.store.add_edge(_edge("i1", "user", "prefers", "tea")); a.export_memory("u", str(tmp_path / "x.jsonl")); a.close()
    real, reached = SqliteStore.commit_outcome_import_plan, []

    def door(self, user_id, plan, expected):
        kind, name = ("edges", "invalidation_reason") if field == "edge-reason" else \
            ("episodes", "retired_reason" if field == "episode-retired" else "kind")
        rows = plan[kind]
        assert rows, (kind, sorted(plan))
        reached.append(kind)
        return real(self, user_id, {**plan, kind: [rows[0].model_copy(update={name: "why " + KEY}), *rows[1:]]}, expected)
    monkeypatch.setattr(SqliteStore, "commit_outcome_import_plan", door)
    b = _mem(tmp_path / "b")
    with pytest.raises(ValueError) as ei:
        b.import_memory(str(tmp_path / "x.jsonl"))
    b.close()
    assert reached
    _held(str(ei.value))


def test_a_plain_import_stores_no_shaped_free_text_and_says_so(tmp_path):
    (tmp_path / "a").mkdir(); (tmp_path / "b").mkdir()
    a = _mem(tmp_path / "a"); a.store.add_edge(_edge("i1", "user", "prefers", "tea PLACE")); a.export_memory("u", str(tmp_path / "x.jsonl")); a.close()
    text = (tmp_path / "x.jsonl").read_text(encoding="utf-8")
    assert "PLACE" in text
    (tmp_path / "x.jsonl").write_text(text.replace("PLACE", KEY), encoding="utf-8")
    b = _mem(tmp_path / "b")
    try:
        result = b.import_memory(str(tmp_path / "x.jsonl"))
    except Exception as exc:                                                    # noqa: BLE001 - the store guard, were the screen gone
        result = f"{type(exc).__name__}"
    stored = [e.object for e in b.store.edges("u", active_only=False, include_quarantined=True)]
    b.close()
    _held(stored)
    assert isinstance(result, dict) and result.get("credentials_withheld"), result


class _Biographied:
    """A store that answers `why.gather` with one shaped value in every section it reads."""

    def __init__(self):
        s = "why " + KEY
        self.e = _edge("e1", "user", "located_at", "Denver " + KEY, supersedes="e0", active=True)
        self.rows = [self.e, _edge("e0", "user", "located_at", "Boston " + KEY)]
        self.s, self.next = s, _edge("e2", "user", "located_at", "Austin " + KEY)

    def read_window(self, _u):
        import contextlib
        return contextlib.nullcontext()

    def edges(self, _u, **_k): return self.rows
    def edge_events(self, _u, edge_id): return [NS(state="{}", kind="created", reason=self.s, seq=1, txn=1, recorded_at="t")]
    def challenge_snapshot(self, _u):
        return NS(inspect=lambda _e: NS(grounding=None, attestation_version=None, open_challenges=0, latest_challenge=None, unit=None,
                                        challenge_clear=True, withheld_by=[], waiting_on=[]))
    def act_rows(self, _u): return [{"id": i, "edge_id": "e1", "origin": "local", "recorded_correlation_id": None} for i in ("r1", "c1")]
    def replies_for(self, _u, _e): return [NS(id="r1", kind="note", target="x", text=self.s, actor=EvidenceAuthor.USER, written_at=datetime.now(timezone.utc))]
    def confirmations_for(self, _u, _e): return [NS(id="c1", confirmed_at="t", actor=EvidenceAuthor.USER, call_path=NS(value="host"), correlation_id=self.s)]
    def edges_superseding(self, _u, _e): return NS(disposition=NS(value="superseded"), successors=[self.next])
    def contributions(self, _u, _t, _e): return [{"site": "s", "created_at": "t", "contributor_type": "edge", "contributor_ref": self.s}]
    def contributions_naming(self, _u, _e): return [{"survivor_type": "edge", "survivor_id": self.s, "site": "s"}]
    def refusals(self, _u): return [{"prior_edge_id": "e1", "incoming_edge_id": self.s, "created_at": "t", "rule_version": 1}]
    def supersession_receipt(self, _u, _o): return {"operation_id": self.s}
    def current_state(self, _u, _e): raise type(KEY, (Exception,), {})()      # gather notes the class NAME
    def local_origin(self): return "here"
    def standing_revocations(self, _u): return set()
    def episodes(self, _u, include_retired=False):
        return [NS(kind="outcome", edge_id="e1", date="2026-01-01", outcome=None, provenance=_prov(self.s), retired_reason=None)]


@pytest.mark.parametrize("section", ["edge", "events", "confirmations", "outcomes", "predecessor", "successors", "absorbed",
                                     "absorbed_into", "refusals", "receipt", "notes", "replies"])
def test_why_masks_every_section_of_a_biography(section):
    from veracium import why
    bio = why.gather(_Biographied(), "u", "e1")
    _held(getattr(bio, section))


def test_the_sections_above_are_the_ones_gather_masks():
    import inspect
    import re
    from veracium import why
    named = re.findall(r"bio\.(\w+) = _cred\.mask_deep\(bio\.\1\)", inspect.getsource(why.gather))
    marks = [m for m in test_why_masks_every_section_of_a_biography.pytestmark if m.name == "parametrize"][0]
    assert sorted(named) == sorted(marks.args[1]) and len(named) == 12


def test_an_ordinary_store_is_untouched_by_every_mask(tmp_path):
    """The permission: with nothing shaped planted, no placeholder appears on the same routes."""
    mem = _mem(tmp_path, Model(episode="moved to Denver", wiki="## USER MODEL\n- lives in Denver"))
    mem.remember("u", "I moved to Denver", context=EvidenceContext.direct())
    mem.store.add_edge(_edge("e1", "user", "feeling", "tired", volatility=Volatility.TRANSIENT))
    texts = [mem.recall("u").context, mem.recall("u", "Denver").context, str(mem.describe_procedures("u"))]
    mem.close()
    assert not any(HELD in t for t in texts) and any("Denver" in t for t in texts)
