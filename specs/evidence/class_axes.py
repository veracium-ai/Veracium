"""The class-matrix registry and checker: strategies 1, 2 and 5 of the 0055 rounds 1-6 review (format agreed with
research, seats thread 2026-11-28 19:16 UTC; doc https://claude.ai/artifact/Q4ofxxsipvR5XSpKYVWruS).

For every category 1-3 finding (incomplete coverage, check-one-use-another, algorithm edges), before the first fix
commit, dev commits `specs/evidence/<spec>/class-matrix/<finding>.json`; research's stage 1 reviews the matrix in place
of a fix plan and checks every N/A. Its axes come from HERE, never typed per finding:

  INPUTS, STATES, SINKS   closed vocabularies (research's four dimensions included: depth, representation,
                          recovery after a stop, the next consumer of a stored value);
  routes(boundary)        DERIVED from the code: every function in src/veracium that calls one of the boundary's
                          functions (an AST walk, by call name), plus, one level up, its callers in the boundary's
                          `lift` packages (the adapter wrappers: S2-A's second route was Binding.call).

The coverage rule (research's): the FULL PRODUCT of derived routes x INPUTS, each cell a witness or an N/A with a
reason (one value per axis, each covered somewhere, would have passed S2-A); STATES and SINKS one value at a time, every
value present. A witness is {"node": <pytest node id>, "mutant": <row id>}: the row must be in the spec's implementation
mutation table, KILLED and good, with that node among the cells that actually failed. So "the cell reached its state"
is checked by the table's own run, not by reading (strategy 5).

Research's check at be1d5d60 (seats thread 21:29 UTC, research d1e32232) added three rules: a witness's mutant must
edit the boundary's own code (scope()) or the cell's route, and one node witnesses one cell (G1-1); a cell may be
`{"planned": <node>}` until stage 2 is requested, and the final check refuses it (G1-2); every derived display site
(display_sites(): a handler that prints or exits with the caught exception's own text) outside the routes is listed
under `bypasses` with a reason (G1-3).

Matrix shape:
  {"spec": "0055", "finding": "R7-01", "category": 1, "boundary": "exception-display",
   "routes": [<exactly routes(boundary)>],
   "cells": [{"route": r, "input": i, "witness": {"node": n, "mutant": m}} | {"route": r, "input": i, "na": "<why>"}],
   "states": {<every STATES value>: <witness> | {"na": "<why>"}},
   "sinks":  {<every SINKS value>: <witness> | {"na": "<why>"}}}
"""
from __future__ import annotations

import ast
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "veracium"

INPUTS = (
    "plain-str",                    # an exact built-in str
    "bytes",                        # bytes or bytearray where a str is expected
    "non-str-object",               # an int, None, a mapping where a str is expected
    "str-subclass-format",          # a str subclass whose __format__/__str__ differ from its data
    "str-subclass-eq",              # a str subclass whose __eq__/__hash__ claim another value
    "enum-str",                     # Enum(type=str): formats as its name
    "nested-container",             # the value inside a list, dict value or model field, at depth
    "nested-key",                   # the value as a mapping KEY, at depth
    "group-depth",                  # an exception group, at depth
    "multi-line",                   # a value whose grammar spans lines
    "window-edge",                  # a value cut by a read window or a size bound
    "non-ascii",                    # normalisation-changing, fullwidth, invisible characters
    # round 9 (0055 round 7's R7-02 axis, queued and carried on the owner's ruling, 2026-12-02): the exception's KIND
    # where the value arrives as or inside a terminating exception: a SystemExit with a text code, GeneratorExit,
    # KeyboardInterrupt, a direct BaseException, a user subclass of BaseException
    "terminating-kind",
)
STATES = ("fresh", "cached", "success", "failure", "replay", "recovery-after-stop")
SINKS = ("return-value", "exception-text", "rendered-traceback", "notes-and-chain", "served-text", "cli-output",
         "audit-log", "database", "diagnostic-log", "next-consumer",
         # round 9 (0055 round 7's R7-01 and R7-02, carried on the owner's ruling): what the INTERPRETER prints when an
         # exception or a text exit code leaves the process (no product formatter runs), and a line a logging handler
         # writes to a process stream (the SDK's own handler, logging's last-resort handler)
         "process-exit-display", "log-line")

BOUNDARIES = {
    "exception-display": {"functions": ("withheld_defect", "outward_text"), "lift": ("veracium.adapters",),
                          "display_sites": True},
    "identifier-ingress": {"functions": ("_cred_ingress",), "lift": ()},
    "served-result": {"functions": ("served_result",), "lift": ("veracium.adapters",)},
    "diagnostic-tail": {"functions": ("log_tail",), "lift": ()},
}


def _callers(names: set, src: pathlib.Path) -> set:
    """`module:Qual.name` of every function in `src` whose body calls one of `names` (by call name)."""
    out = set()
    for f in sorted(src.rglob("*.py")):
        mod = ".".join(f.relative_to(src.parent).with_suffix("").parts)

        def walk(node, stack):
            for ch in ast.iter_child_nodes(node):
                if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    walk(ch, stack + [ch.name])
                    continue
                if isinstance(ch, ast.Call) and stack:
                    fn = ch.func
                    name = fn.attr if isinstance(fn, ast.Attribute) else getattr(fn, "id", None)
                    if name in names:
                        out.add(f"{mod}:{'.'.join(stack)}")
                walk(ch, stack)
        walk(ast.parse(f.read_text(encoding="utf-8")), [])
    return out


def routes(boundary: str, src: pathlib.Path = SRC) -> list:
    b = BOUNDARIES[boundary]
    direct = _callers(set(b["functions"]), src)
    lifted = set()
    if b["lift"]:
        up = _callers({r.split(":")[1].split(".")[-1] for r in direct}, src)
        lifted = {r for r in up if r.split(":")[0].startswith(b["lift"])}
    return sorted(direct | lifted)


def _functions(src: pathlib.Path):
    """(module, qualname, node, file text) for every function in `src`."""
    for f in sorted(src.rglob("*.py")):
        mod = ".".join(f.relative_to(src.parent).with_suffix("").parts)
        text = f.read_text(encoding="utf-8")

        def walk(node, stack):
            for ch in ast.iter_child_nodes(node):
                if isinstance(ch, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    yield mod, ".".join(stack + [ch.name]), ch, text
                    yield from walk(ch, stack + [ch.name])
                elif isinstance(ch, ast.ClassDef):
                    yield from walk(ch, stack + [ch.name])
        yield from walk(ast.parse(text), [])


def scope(boundary: str, src: pathlib.Path = SRC) -> set:
    """The boundary's own code (research's G1-1): its functions and, transitively, the same-module functions they call
    by name. A witness's mutant must change this code or the cell's route."""
    fns = list(_functions(src))
    by_mod = {}
    for mod, qual, node, _ in fns:
        by_mod.setdefault(mod, {})[qual.split(".")[-1]] = (qual, node)
    todo = [(mod, qual, node) for mod, qual, node, _ in fns if qual.split(".")[-1] in BOUNDARIES[boundary]["functions"]]
    seen = set()
    while todo:
        mod, qual, node = todo.pop()
        if (mod, qual) in seen:
            continue
        seen.add((mod, qual))
        for c in ast.walk(node):
            if isinstance(c, ast.Call):
                nm = c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", None)
                if nm in by_mod[mod]:
                    q, n = by_mod[mod][nm]
                    todo.append((mod, q, n))
    return {f"{m}:{q}" for m, q in seen}


_DISPLAY_CALLS = {"print", "SystemExit", "write", "echo", "exit"}


def display_sites(src: pathlib.Path = SRC) -> list:
    """Research's G1-3: every place an exception handler DISPLAYS the caught exception's own text (print, a stream
    write, SystemExit/exit with it), as the function holding it, `module:Qual.name` (a line number would churn). Routes derived as callers of the safe formatters
    cannot include a display that bypasses them, so each of these must be a route or carry a reasoned bypass."""
    out = set()
    for mod, qual, node, _ in _functions(src):
        for h in ast.walk(node):
            if not (isinstance(h, ast.ExceptHandler) and h.name):
                continue
            for c in ast.walk(ast.Module(body=h.body, type_ignores=[])):
                if not isinstance(c, ast.Call):
                    continue
                nm = c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", None)
                if nm in _DISPLAY_CALLS and any(isinstance(x, ast.Name) and x.id == h.name
                                                for a in [*c.args, *(k.value for k in c.keywords)] for x in ast.walk(a)):
                    out.add(f"{mod}:{qual}")
    return sorted(out)


def _mutated_function(row: dict, root: pathlib.Path, anchors: dict):
    """`module:Qual.name` of the function whose code the table row's mutant edits (its first anchor), or None."""
    anchor = anchors.get(row.get("id"))
    f = root / row.get("file", "")
    if not anchor or not f.is_file():
        return None
    text = f.read_text(encoding="utf-8")
    if text.count(anchor) != 1:
        return None
    line = text[:text.index(anchor)].count("\n") + 1
    src = root / "src"
    if not f.is_relative_to(src):
        return None
    mod = ".".join(f.relative_to(src).with_suffix("").parts)
    best = None
    for m, qual, node, _ in _functions(src / "veracium"):
        if m == mod and node.lineno <= line <= node.end_lineno and (best is None or node.lineno > best[1]):
            best = (qual, node.lineno)
    return f"{mod}:{best[0]}" if best else None


def _anchors(spec: str, root: pathlib.Path) -> dict:
    """mutant id -> its first anchor, read from the spec's implementation mutation definitions."""
    import importlib.util
    import sys
    p = root / "specs" / "evidence" / spec / "implementation_mutants.py"
    if not p.is_file():
        return {}
    sys.path.insert(0, str(root / "specs" / "evidence"))
    try:
        s = importlib.util.spec_from_file_location(f"class_axes_defs_{spec}", p)
        m = importlib.util.module_from_spec(s)
        s.loader.exec_module(m)
    finally:
        sys.path.remove(str(root / "specs" / "evidence"))
    return {d[0]: d[3][0][0] for d in m.MUTANTS if d[3]}


def _witness_problems(where: str, w, spec: str, root: pathlib.Path, table_rows: dict, allowed=None, anchors=None,
                      final=False) -> list:
    if not isinstance(w, dict):
        return [f"{where}: neither a witness nor an N/A"]
    if "na" in w:
        return [] if isinstance(w["na"], str) and w["na"].strip() and set(w) == {"na"} else \
            [f"{where}: an N/A needs a non-empty reason and nothing else"]
    if "planned" in w:
        # research's G1-2: a matrix is committed BEFORE the fix, so a cell may name the node it plans; the final check
        # (stage 2 requested, or the seal) refuses any cell still planned
        if set(w) != {"planned"} or not isinstance(w["planned"], str) or "::" not in w["planned"]:
            return [f"{where}: a planned cell is exactly {{planned: <test node>}}"]
        return [f"{where}: still planned at the final check ({w['planned']})"] if final else []
    if set(w) != {"node", "mutant"}:
        return [f"{where}: a witness is exactly {{node, mutant}}"]
    out = []
    node, mutant = w["node"], w["mutant"]
    path, _, rest = node.partition("::")
    func = rest.split("[")[0].split("::")[-1]
    p = root / path
    if not p.is_file():
        out.append(f"{where}: witness node {node}: no file {path}")
    elif func not in {n.name for n in ast.walk(ast.parse(p.read_text(encoding="utf-8")))
                      if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}:
        out.append(f"{where}: witness node {node}: no test function {func} in {path}")
    row = table_rows.get(mutant)
    if row is None:
        out.append(f"{where}: mutant {mutant} is not a row of {spec}'s implementation mutation table")
    elif not (row.get("good") and row.get("outcome") == "KILLED" and node in (row.get("cells_failed") or [])):
        out.append(f"{where}: mutant {mutant} does not witness {node} (it must be KILLED, good, and fail that node)")
    elif allowed is not None:
        fn = _mutated_function(row, root, anchors or {})
        if fn not in allowed:
            out.append(f"{where}: mutant {mutant} edits {fn or 'an unlocated function'}, outside this boundary's code "
                       f"and the cell's route (research's G1-1: a witness is bound to its cell)")
    return out


def _strict_pairs(pairs):
    """A duplicate-refusing JSON object hook: a repeated key in the mutation table is an error, never last-wins."""
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k!r} in a JSON object")
        out[k] = v
    return out


def problems(matrix: dict, root: pathlib.Path = ROOT, src: pathlib.Path | None = None, final: bool = False) -> list:
    """Every way `matrix` fails the agreed format; [] when it holds. `final` (when stage 2 is requested, and at the
    seal) also refuses any cell still planned."""
    out = []
    spec, boundary = matrix.get("spec"), matrix.get("boundary")
    if matrix.get("category") not in (1, 2, 3):
        out.append("category must be 1, 2 or 3 (a category-5 claim needs strategy 7, not a matrix)")
    if boundary not in BOUNDARIES:
        return out + [f"boundary {boundary!r} is not in the registry {sorted(BOUNDARIES)}"]
    src = src or root / "src" / "veracium"
    derived = routes(boundary, src)
    own = scope(boundary, src)
    anchors = _anchors(str(spec), root)
    if matrix.get("routes") != derived:
        out.append(f"routes are not the derived set: missing {sorted(set(derived) - set(matrix.get('routes') or []))}, "
                   f"extra {sorted(set(matrix.get('routes') or []) - set(derived))}")
    tp = root / "specs" / "evidence" / str(spec) / "implementation" / "mutation-table.json"
    rows = ({r["id"]: r for r in json.loads(tp.read_text(encoding="utf-8"), object_pairs_hook=_strict_pairs)["rows"]}
            if tp.is_file() else {})
    if not tp.is_file():
        out.append(f"no implementation mutation table at {tp.relative_to(root)}")
    seen, by_node = {}, {}
    for c in matrix.get("cells") or []:
        key = (c.get("route"), c.get("input"))
        if key[1] not in INPUTS:
            out.append(f"cell {key}: input {key[1]!r} is not in the registry")
            continue
        if key in seen:
            out.append(f"cell {key} appears twice")
        seen[key] = c
        w = {"na": c["na"]} if "na" in c else ({"planned": c["planned"]} if "planned" in c else c.get("witness"))
        out += _witness_problems(f"cell {key}", w, spec, root, rows, allowed=own | {key[0]}, anchors=anchors,
                                 final=final)
        if isinstance(w, dict) and "node" in w:
            by_node.setdefault(w["node"], set()).add(key)
    for node, keys in sorted(by_node.items()):
        if len(keys) > 1:
            out.append(f"node {node} witnesses {len(keys)} cells {sorted(keys)}: one node witnesses one route and input "
                       f"(research's G1-1)")
    for r in derived:
        for i in INPUTS:
            if (r, i) not in seen:
                out.append(f"cell ({r}, {i}) is missing: give it a witness or an N/A with a reason")
    for axis, values in (("states", STATES), ("sinks", SINKS)):
        got = matrix.get(axis) or {}
        for k in sorted(set(got) - set(values)):
            out.append(f"{axis}: {k!r} is not in the registry")
        for v in values:
            if v not in got:
                out.append(f"{axis}: {v!r} is missing: give it a witness or an N/A with a reason")
            else:
                out += _witness_problems(f"{axis}.{v}", got[v], spec, root, rows, allowed=own | set(derived),
                                         anchors=anchors, final=final)
    if BOUNDARIES[boundary].get("display_sites"):
        route_fns = set(derived)
        sites = [s for s in display_sites(src) if s not in route_fns]
        got = matrix.get("bypasses") or {}
        for s in sites:
            r = got.get(s)
            if not (isinstance(r, str) and r.strip()):
                out.append(f"display site {s} shows an exception's own text outside every derived route: list it under "
                           f"bypasses with a reason (research's G1-3)")
        for s in sorted(set(got) - set(sites)):
            out.append(f"bypasses: {s} is not a derived display site (stale or hand-typed)")
    return out


def matrices(root: pathlib.Path = ROOT) -> list:
    return sorted((root / "specs" / "evidence").glob("*/class-matrix/*.json"))
