#!/usr/bin/env python3
# Mutation-Matrix: tests/test_0055_branch_witnesses.py::test_the_check_refuses_each_planted_defect
"""0055's machine-readable branch-witness index (the reviewer's artifact request, rounds 5 and 6; round 10 on the
owner's rulings "Carry 2, 3, 4; move 1" and "Carry both", 2026-12-02).

The reviewer, round 6: "a machine-readable branch witness for each inventory row: the asserted input state, executed
boundary, output state and discriminating mutant. A test name plus a red result at an old pin is insufficient when
several branches can fail"; and "the index mapping each claim to its pin, witness, command, result and scope limit".

Every row is DERIVED from an inventory already in the tree, never typed:
  sink-index      specs/evidence/0055/outward_sinks.py INDEX: every outward display; its witness tests and bypass
                  mutants are the ones the row names
  a5-census       specs/evidence/0055/a5-type-census.json: every public Memory string parameter, driven with a non-str
                  value by its parametrized node
  return-census   tests/test_0055_r5_closure.py RETURN_CENSUS: every public callable, by what its return carries
  carrier-table   specs/evidence/0055/carrier-boundaries.json: every stored place, planted and measured at every exit
For each row: the input state, the boundary driven, the output state asserted, the witness node(s), and the
DISCRIMINATING MUTANTS: the committed implementation table's rows (specs/evidence/0055/implementation/
mutation-table.json) that are KILLED and good AND whose actually-failed cells include that row's node, read from the
table's own run, never asserted. A row with none is listed as such ("no discriminating mutant"), with its scope limit
saying why; nothing is filled in. Each row also carries the command that re-runs its witness, its result, and the
tree it was derived at (the table's body digest and the src digest).

Round 10 (R10-02): a published command must SELECT its witnesses. The witnesses are read from an actual
`pytest --collect-only` of the inventories' test files at derive time (bound by the collection's digest), so a
return-census `none` row names its method's collected parametrizations, never the mutation table's `[name` prefix (kept
as its own field, `table_prefix`), which pytest cannot select. A kill is attributed to a row only on one of the row's own
collected ids (a prefix over-matched sibling methods: `[forget` took `[forget_everything_confirm-...]`). A row with no
witness publishes no command: `(none: no witness)` (its old command, a bare `python -m pytest -q`, ran the whole suite).
--check parses each row's command exactly as published (shlex) and refuses a command with no node argument, a command
whose arguments are not the row's witnesses, a `[...]` argument that is not a collected id, a function argument with no
collected test, and a command on a row with no witness; then it collects every published argument in one real run.

The invariant matrix is not a fifth inventory here: it is itself the claim-to-witness index for I1-I20, generated at
stage time from the same table (build/gen_matrix.py).

    --write   derive and write branch-witnesses.json
    --check   the stored index equals a fresh derivation, and holds: no missing or orphan row against its inventory, no
              dead witness node, every mutant a row names kills that row's node, no blank scope limit. Prints
              "branch-witnesses: current" and the summary line, else each problem, exit 1.
"""
from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import pathlib
import re
import shlex
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = HERE / "branch-witnesses.json"
TABLE = HERE / "implementation" / "mutation-table.json"
R4, R5, R7, CB = ("tests/test_0055_r4_closure.py", "tests/test_0055_r5_closure.py", "tests/test_0055_r7_closure.py",
                  "tests/test_0055_carrier_boundaries.py")
INVENTORIES = ("sink-index", "a5-census", "return-census", "carrier-table")
NO_COMMAND = "(none: no witness)"
PYTEST = ["python", "-m", "pytest", "-q"]
COLLECTED_FILES = (R4, R5, R7, CB)


def _pytest(args: list):
    """A pytest child from the tree's root, its environment cleared of an enclosing run's PYTEST_ variables."""
    import os
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTEST_")}
    return subprocess.run([sys.executable, "-B", "-m", "pytest", "-p", "no:randomly", "-p", "no:cacheprovider", *args],
                          cwd=ROOT, env=env, capture_output=True, text=True)


def collect_ids(files=COLLECTED_FILES) -> list:
    """The node ids an actual `pytest --collect-only` of these files gives, sorted."""
    r = _pytest(["--collect-only", "-q", *files])
    if r.returncode != 0:
        raise RuntimeError(f"collection failed (exit {r.returncode}):\n{r.stdout[-800:]}{r.stderr[-400:]}")
    return sorted(line.strip() for line in r.stdout.splitlines() if "::" in line and not line.startswith(" "))


def selects(arg: str, ids: set) -> set:
    """The collected ids a node argument selects: an exact id, or every parametrization of a file::function."""
    if arg in ids:
        return {arg}
    return set() if "[" in arg else {i for i in ids if i.startswith(arg + "[")}


def _strict_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k!r}")
        out[k] = v
    return out


def _refuse_constant(name):
    raise ValueError(f"non-finite JSON number {name}")


def load(text: str):
    return json.loads(text, object_pairs_hook=_strict_pairs, parse_constant=_refuse_constant)


def _module(name: str, path: pathlib.Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _functions(rel: str) -> set:
    return {n.name for n in ast.parse((ROOT / rel).read_text(encoding="utf-8")).body
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}


def _table():
    return load(TABLE.read_text(encoding="utf-8"))


def killers(table: dict) -> dict:
    """node -> the KILLED, good rows whose actually-failed cells include it (the table's own run)."""
    out = {}
    for r in table["rows"]:
        if r.get("outcome") == "KILLED" and r.get("good"):
            for node in r.get("cells_failed") or []:
                out.setdefault(node, []).append(r["id"])
    return out


def _discriminating(nodes: list, kills: dict) -> list:
    """Every (mutant, node) pair in which the mutant actually failed one of these witness nodes. A node may be a full
    node id or `file::function` (then any parametrization of it counts)."""
    out = set()
    for want in nodes:
        for node, ids in kills.items():
            if node == want or ("[" not in want and node.startswith(want + "[")):
                out |= {(i, node) for i in ids}
    return [{"mutant": i, "node": n} for i, n in sorted(out)]


def _sink_rows(kills: dict) -> list:
    OS = _module("bw_outward_sinks", HERE / "outward_sinks.py")
    rows = []
    for key, (kind, held) in sorted(OS.INDEX.items()):
        words = held.replace(",", " ").replace(";", " ").split()
        tests = [f"{R7}::{w}" for w in words if w.startswith("test_")]
        named = [w for w in words if re.match(r"R\d+-", w)]
        module, func = key.split(":")[0], key.split(":")[1]
        disc = _discriminating(tests, kills)
        rows.append({
            "inventory": "sink-index", "key": key,
            "input_state": "a value that reaches this display through its carrier, per the row: " + held,
            "boundary": f"{module}:{func} ({kind})", "output_state": f"the display is {kind}: no input-bearing text",
            "witnesses": tests, "named_mutants": named, "discriminating": disc,
            "scope_limit": ("a syntactic inventory of the stated sink forms (not a proof about arbitrary indirect "
                            "calls); a row of kind 'int' or 'closed' prints no input by construction, its witness "
                            "being the derivation test" if not tests else
                            "the named witnesses drive the route; other routes into the same sink are their own rows"),
        })
    return rows


def _a5_rows(kills: dict) -> list:
    doc = load((HERE / "a5-type-census.json").read_text(encoding="utf-8"))
    rows = []
    for r in doc["rows"]:
        node = f"{R4}::test_r4_01_a_non_str_value_is_admitted_no_further_than_a_str[{r['method']}.{r['parameter']}]"
        rows.append({
            "inventory": "a5-census", "key": f"{r['method']}.{r['parameter']}",
            "input_state": "a non-str value (bytes, and a str-shaped object) at this parameter",
            "boundary": f"Memory.{r['method']}({r['parameter']}=...), screened by {r.get('screened_by')}",
            "output_state": f"admitted no further than a str would be ({r.get('outcome', 'see the census row')})",
            "witnesses": [node], "named_mutants": [], "discriminating": _discriminating([node], kills),
            "scope_limit": "the parameter's annotated type surface at the pin; a parameter added later is a new row",
        })
    return rows


def _return_rows(kills: dict, ids: set) -> list:
    sys.path.insert(0, str(ROOT / "src"))
    T = _module("bw_r5_closure", ROOT / R5)
    rows = []
    for name, cls in sorted(T.RETURN_CENSUS.items()):
        if cls == "host-record":
            nodes = [f"{R5}::test_a_host_record_return_carries_the_raw_id_and_no_log_line_does[{name}]",
                     f"{R5}::test_a_host_record_method_reaches_no_outward_surface_but_through_a_screened_caller"]
        elif cls == "none":
            nodes = sorted(i for i in ids if i.startswith(f"{R5}::test_a_none_return_carries_no_stored_shape[")
                           and i.split("[", 1)[1].split("-", 1)[0] == name)
        elif cls == "caller-echo":
            nodes = [f"{R5}::test_{name}_echoes_only_the_callers_id"] if f"test_{name}_echoes_only_the_callers_id" in \
                _functions(R5) else [f"{R5}::test_return_census_covers_every_public_method"]
        else:                                                                     # host-supplied
            nodes = [f"{R5}::test_a_host_supplied_callable_is_the_hosts_own"]
        disc = _discriminating(nodes, kills)
        rows.append({
            "inventory": "return-census", "key": name,
            "input_state": "a store holding a credential-shaped legacy record id, and shaped stored text",
            "boundary": f"Memory.{name}'s return", "output_state": f"carries {cls}",
            "witnesses": nodes, "named_mutants": [],
            "table_prefix": f"{R5}::test_a_none_return_carries_no_stored_shape[{name}" if cls == "none" else None,
            "discriminating": sorted(disc, key=lambda d: (d["mutant"], d["node"])),
            "scope_limit": "what the return carries for the planted store; a host-supplied callable is the host's own",
        })
    return rows


def _carrier_rows(kills: dict) -> list:
    doc = load((HERE / "carrier-boundaries.json").read_text(encoding="utf-8"))
    node = f"{CB}::test_the_carrier_table_holds_its_invariants"
    disc = _discriminating([node], kills)
    rows = []
    for r in doc["rows"]:
        if not r.get("planted", True) or "refused" in r:
            outcome = f"refused at the store: {r.get('refused')}"
        else:
            seen = [f"{ex}:{name}" for ex in ("cli", "served", "provider") for name, v in (r.get(ex) or {}).items()
                    if v not in ("clean", "no payload") and not str(v).startswith("raised ")]
            outcome = ("clean at every cli, served and provider exit" if not seen else "token at " + ", ".join(seen))
            outcome += f"; export: {r.get('export')}; remedy: {r.get('remedy')}"
        rows.append({
            "inventory": "carrier-table", "key": r["row"],
            "input_state": f"a planted token in {r['row']} ({r.get('plant', 'refused plant')})",
            "boundary": "every exit: the CLI verbs, the served tools, the provider prompts, export, the finder, the remedy",
            "output_state": outcome,
            "witnesses": [node], "named_mutants": [], "discriminating": disc,
            "scope_limit": ("measured by planting and reading every exit (carrier_boundaries.py); the table is "
                            "whole-table checked, so a per-row mutant is the table's own invariants, not a row's; "
                            "export carries the token by design (outside every remedy)"),
        })
    return rows


def _src_digest() -> str:
    h = hashlib.sha256()
    for f in sorted((ROOT / "src" / "veracium").rglob("*.py")):
        h.update(f.relative_to(ROOT).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def derive(ids: list | None = None) -> dict:
    table = _table()
    kills = killers(table)
    ids = collect_ids() if ids is None else ids
    idset = set(ids)
    rows = _sink_rows(kills) + _a5_rows(kills) + _return_rows(kills, idset) + _carrier_rows(kills)
    for r in rows:
        r["command"] = shlex.join(PYTEST + r["witnesses"]) if r["witnesses"] else NO_COMMAND
        r["result"] = (f"KILLED by {len({d['mutant'] for d in r['discriminating']})} committed mutant(s)"
                       if r["discriminating"] else "no discriminating mutant")
    summary = {inv: {"rows": sum(r["inventory"] == inv for r in rows),
                     "with_mutant": sum(r["inventory"] == inv and bool(r["discriminating"]) for r in rows)}
               for inv in INVENTORIES}
    return {"about": __doc__.splitlines()[0], "table_body_sha256": table.get("body_sha256"), "src_digest": _src_digest(),
            "collected_sha256": hashlib.sha256("\n".join(ids).encode()).hexdigest(), "summary": summary, "rows": rows}


def summary_line(doc: dict) -> str:
    """Research's form: the totals first (rows: N; with a discriminating mutant: K; without: N - K, each listed with its
    scope limit), then each inventory's."""
    n = sum(s["rows"] for s in doc["summary"].values())
    k = sum(s["with_mutant"] for s in doc["summary"].values())
    return (f"rows: {n}; with a discriminating mutant: {k}; without: {n - k} (each listed with its scope limit) -- "
            + "; ".join(f"{inv} {s['rows']} rows, {s['with_mutant']} with a discriminating mutant"
                        for inv, s in doc["summary"].items()))


def problems_of(doc: dict, fresh: dict, ids: list | None = None) -> list:
    """Every way a stored index fails to hold (an empty list holds)."""
    out = []
    idset = set(collect_ids() if ids is None else ids)
    key = lambda r: (r.get("inventory"), r.get("key"))
    have, want = [key(r) for r in doc.get("rows", [])], [key(r) for r in fresh["rows"]]
    for k in sorted(set(want) - set(have)):
        out.append(f"missing row: {k[0]} {k[1]}")
    for k in sorted(set(have) - set(want)):
        out.append(f"orphan row (no such inventory row): {k[0]} {k[1]}")
    dup = sorted({k for k in have if have.count(k) > 1})
    out += [f"duplicate row: {k[0]} {k[1]}" for k in dup]
    kills = killers(_table())
    for r in doc.get("rows", []):
        where = f"({r.get('inventory')} {r.get('key')})"
        wit = r.get("witnesses", [])
        cmd = r.get("command")
        selected = set()
        if not wit:
            if cmd != NO_COMMAND:
                out.append(f"a command on a row with no witness: {cmd!r} {where}")
        else:
            try:
                argv = shlex.split(cmd or "")
            except ValueError as e:
                argv = []
                out.append(f"an unparseable command: {cmd!r} ({e}) {where}")
            nodes = argv[len(PYTEST):]
            if argv[:len(PYTEST)] != PYTEST or not nodes:
                out.append(f"a command with no node argument: {cmd!r} {where}")
            elif nodes != wit:
                out.append(f"a command whose arguments are not the row's witnesses: {cmd!r} {where}")
            for w in sorted(set(nodes) | set(wit)):          # the published arguments AND the witness field
                sel = selects(w, idset)
                if not sel:
                    out.append(f"dead witness node: {w} selects no collected test {where}")
                selected |= sel
        for d in r.get("discriminating", []):
            if d.get("mutant") not in kills.get(d.get("node"), []):
                out.append(f"{r['inventory']} {r['key']}: {d.get('mutant')} did not fail {d.get('node')}")
            elif d.get("node") not in selected:
                out.append(f"{r['inventory']} {r['key']}: {d.get('mutant')}'s node {d.get('node')} is not one of the "
                           f"row's witness tests")
        for m in r.get("named_mutants", []):
            if not any(d["mutant"] == m for d in r.get("discriminating", [])):
                out.append(f"{r['inventory']} {r['key']}: the named mutant {m} fails none of the row's witness nodes")
        if not str(r.get("scope_limit", "")).strip():
            out.append(f"{r['inventory']} {r['key']}: a blank scope limit")
    if doc.get("rows") and doc != fresh and not out:
        out.append("stale: the stored index is not a fresh derivation; run --write")
    return out


def published_args(doc: dict) -> list:
    """Every node argument the index publishes, read from each command exactly as written."""
    out = set()
    for r in doc.get("rows", []):
        if r.get("command") and r["command"] != NO_COMMAND:
            out |= set(shlex.split(r["command"])[len(PYTEST):])
    return sorted(out)


def problems() -> list:
    if not OUT.exists():
        return [f"{OUT.name} does not exist; run --write"]
    try:
        doc = load(OUT.read_text(encoding="utf-8"))
    except ValueError as e:
        return [f"{OUT.name} is not valid: {e}"]
    ids = collect_ids()
    probs = problems_of(doc, derive(ids), ids)
    args = published_args(doc)
    if args and not probs:
        # the published arguments, collected as a reader would run them (one run; a dead one fails it)
        r = _pytest(["--collect-only", "-q", *args])
        if r.returncode != 0:
            probs.append(f"the published commands do not all collect: exit {r.returncode}")
    return probs


def main(argv) -> int:
    if "--write" in argv:
        ids = collect_ids()
        doc = derive(ids)
        probs = problems_of(doc, doc, ids)
        if probs:
            for p in probs:
                print(f"REFUSED: {p}")
            return 1
        OUT.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {OUT.relative_to(ROOT)}: {summary_line(doc)}")
        return 0
    probs = problems()
    for p in probs:
        print(f"STALE: {p}")
    if not probs:
        print("branch-witnesses: current; " + summary_line(load(OUT.read_text(encoding="utf-8"))))
    return 1 if probs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
