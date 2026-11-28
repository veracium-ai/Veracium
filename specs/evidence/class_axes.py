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
)
STATES = ("fresh", "cached", "success", "failure", "replay", "recovery-after-stop")
SINKS = ("return-value", "exception-text", "rendered-traceback", "notes-and-chain", "served-text", "cli-output",
         "audit-log", "database", "diagnostic-log", "next-consumer")

BOUNDARIES = {
    "exception-display": {"functions": ("withheld_defect", "outward_text"), "lift": ("veracium.adapters",)},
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


def _witness_problems(where: str, w, spec: str, root: pathlib.Path, table_rows: dict) -> list:
    if not isinstance(w, dict):
        return [f"{where}: neither a witness nor an N/A"]
    if "na" in w:
        return [] if isinstance(w["na"], str) and w["na"].strip() and set(w) == {"na"} else \
            [f"{where}: an N/A needs a non-empty reason and nothing else"]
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
    return out


def _strict_pairs(pairs):
    """A duplicate-refusing JSON object hook: a repeated key in the mutation table is an error, never last-wins."""
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k!r} in a JSON object")
        out[k] = v
    return out


def problems(matrix: dict, root: pathlib.Path = ROOT, src: pathlib.Path | None = None) -> list:
    """Every way `matrix` fails the agreed format; [] when it holds."""
    out = []
    spec, boundary = matrix.get("spec"), matrix.get("boundary")
    if matrix.get("category") not in (1, 2, 3):
        out.append("category must be 1, 2 or 3 (a category-5 claim needs strategy 7, not a matrix)")
    if boundary not in BOUNDARIES:
        return out + [f"boundary {boundary!r} is not in the registry {sorted(BOUNDARIES)}"]
    derived = routes(boundary, src or root / "src" / "veracium")
    if matrix.get("routes") != derived:
        out.append(f"routes are not the derived set: missing {sorted(set(derived) - set(matrix.get('routes') or []))}, "
                   f"extra {sorted(set(matrix.get('routes') or []) - set(derived))}")
    tp = root / "specs" / "evidence" / str(spec) / "implementation" / "mutation-table.json"
    rows = ({r["id"]: r for r in json.loads(tp.read_text(encoding="utf-8"), object_pairs_hook=_strict_pairs)["rows"]}
            if tp.is_file() else {})
    if not tp.is_file():
        out.append(f"no implementation mutation table at {tp.relative_to(root)}")
    seen = {}
    for c in matrix.get("cells") or []:
        key = (c.get("route"), c.get("input"))
        if key[1] not in INPUTS:
            out.append(f"cell {key}: input {key[1]!r} is not in the registry")
            continue
        if key in seen:
            out.append(f"cell {key} appears twice")
        seen[key] = c
        w = {"na": c["na"]} if "na" in c else c.get("witness")
        out += _witness_problems(f"cell {key}", w, spec, root, rows)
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
                out += _witness_problems(f"{axis}.{v}", got[v], spec, root, rows)
    return out


def matrices(root: pathlib.Path = ROOT) -> list:
    return sorted((root / "specs" / "evidence").glob("*/class-matrix/*.json"))
