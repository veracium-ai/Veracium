#!/usr/bin/env python3
"""Classify the 0044 campaign's cell files CORE or WIDE, so the campaign can be pinned in two parts (SDLC plan B3, on
Quentin's "yes, start with the speed work", 2026-12-06; the design agreed with research the same day).

    classify_cells.py --write [--workers N]   run every cell file once under _cell_audit.py and record the classes
    classify_cells.py --check                 STALE (exit 1) when any input of the classification has moved

Why two parts. The campaign's single pin covered every tests/*.py, so editing any test re-ran all 546 mutants (~30 min;
the 0002 closure paid it four times on 2026-12-05/06, once for a file no group runs). Most groups depend only on their
own cells. A cell is WIDE when its verdict can depend on files no list names: it LISTS a directory under tests/ (its
result depends on which files exist) or SPAWNS a child process (whose reads this hook cannot see; a `git` child reads
the whole index). Every other cell is CORE, and its pin is the files it was observed to read plus its static closure
(obligation_map.pin_parts). Measured at the build: 4 cell files WIDE, 4 groups and 34 mutants; 115 groups and 512
mutants CORE.

THE BOUND (research's read, 2026-12-06). Reads are observed on UNMUTATED runs. A mutant changes which src/ branch runs,
not which test files a test reads, ONLY because no src/ module reads under tests/; tests/test_0044_campaign_split.py
asserts that census, so the bound has a check and not only this sentence. The bound now covers the specs/ oracles a
cell loads as well (research's read of 74d02acc): their reads are observed on unmutated runs, which holds because src/
names no specs/ file (the extended census, same test file) and an oracle's file reads do not depend on the src branch a
mutant takes.

EACH CELL FILE RUNS IN ITS OWN PROCESS (2026-12-06). Under xdist a module a helper caches (a `sys.modules` entry, a
lazily filled global) was loaded by whichever cell came first in a worker, so per-cell reads depended on scheduling
and a cell using a model another cell cached recorded nothing. Alone, a cell's process observes every load it needs:
all of that process's reads (its collection, the modules it holds, the shared fixtures it sets up) are the cell's.
Its LISTINGS and SPAWNS count only from its own module and tests and the shared fixtures it uses (pytest's collection
lists tests/ in every process; research's reads of 205207f4 and 40ccf6d7 placed the attribution). Opens are
recorded repo-wide, with an empty bytecode cache (research's read of 7424b67f). A test that FAILS still runs to its
assertion, so a
failing cell is classified, and its failures are recorded; a collection error (pytest exit above 1) refuses."""
import glob
import hashlib
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = HERE / "cell_classes.json"
CONFIG_NAMES = ("pyproject.toml", "pytest.ini", "setup.cfg", "tox.ini")


def _defs():
    s = importlib.util.spec_from_file_location("campaign_defs_classify", HERE / "defs.py")
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m.GROUPS


def _strict_pairs(pairs):
    """0026's evidence-boundary rule: a duplicate key is a REFUSAL, never last-wins."""
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k!r}")
        out[k] = v
    return out


def cell_files(groups) -> list:
    return sorted({c for _g, cs, _m in groups for c in cs if c.startswith("tests/") and c.endswith(".py")})


def collection_inputs() -> list:
    """Files that change collection without being imported by name: every conftest.py on any path, and pytest config."""
    conf = [str(p.relative_to(ROOT)) for p in (ROOT / "tests").rglob("conftest.py") if "__pycache__" not in p.parts]
    conf += [n for n in ("conftest.py",) if (ROOT / n).is_file()]
    return sorted(set(conf) | {n for n in CONFIG_NAMES if (ROOT / n).is_file()})


def _digest(files) -> str:
    h = hashlib.sha256()
    for rel in sorted(set(files)):
        p = ROOT / rel
        h.update(rel.encode() + b"\0" + (p.read_bytes() if p.is_file() else b"<absent>") + b"\0")
    return h.hexdigest()


def _inputs(cells, recorded_reads) -> list:
    tools = [str(p.relative_to(ROOT)) for p in (HERE / "defs.py", HERE / "classify_cells.py", HERE / "_cell_audit.py")]
    return sorted(set(cells) | set(collection_inputs()) | set(tools) | set(recorded_reads))


def audit_env(out_dir: str, path: list) -> dict:
    """The audited run's environment. An EMPTY bytecode cache (research's read of 7424b67f): a module loaded from a
    valid .pyc never opens its source, and bytecode reads are not recorded, so whether a load was seen depended on the
    cache's state."""
    return {**os.environ, "CELL_AUDIT_DIR": out_dir, "PYTHONPATH": os.pathsep.join(path),
            "TMPDIR": os.environ.get("TMPDIR", "/dev/shm"),
            "PYTHONPYCACHEPREFIX": tempfile.mkdtemp(prefix="cell-audit-pyc-", dir=out_dir)}


def _audit_one(cell: str, d: str):
    """One cell file in its OWN process (2026-12-06): nothing another cell loaded is cached, so every load this cell
    needs is observed here, and nothing depends on which cell a worker ran first."""
    out = os.path.join(d, cell.replace("/", "_"))
    os.makedirs(out)
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "_cell_audit", "-p", "no:cacheprovider",
                        "-p", "no:randomly", "-p", "no:xdist", "-rf", cell],
                       cwd=ROOT, env=audit_env(out, [str(HERE), str(ROOT / "src")]), capture_output=True, text=True)
    dump = os.path.join(out, "main.json")
    return cell, r, (json.loads(pathlib.Path(dump).read_text(), object_pairs_hook=_strict_pairs)
                     if os.path.isfile(dump) else None)


def write(workers: int) -> int:
    """Each cell file runs alone, `workers` at a time. Every file its process reads (its collection, the modules it
    holds, the shared fixtures it sets up) is that cell's read. Its LISTINGS and SPAWNS count only from its own tests'
    and module's code and the shared fixtures it uses: pytest's own collection lists tests/ in every process."""
    import concurrent.futures
    groups = _defs()
    cells = cell_files(groups)
    E = {"reads": set(), "lists": set(), "spawns": set(), "uses": set()}
    out_cells, failed, collect, summaries = {}, [], set(), []
    with tempfile.TemporaryDirectory(prefix="cell-audit-") as d:
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            runs = list(pool.map(lambda c: _audit_one(c, d), cells))
    for c, r, dump in runs:
        if r.returncode > 1 or dump is None:
            print(r.stdout[-3000:], r.stderr[-2000:])
            print(f"REFUSED: pytest exited {r.returncode} on {c} (a collection error, not a test failure); nothing written")
            return 2
        failed += [l.split(" ", 1)[1].split(" - ")[0] for l in r.stdout.splitlines() if l.startswith("FAILED ")]
        summaries.append((r.stdout.strip().splitlines() or [""])[-1])
        own = dump.get(c, E)
        shared = {k[len("<shared:"):-1]: v for k, v in dump.items() if k.startswith("<shared:")}
        used = sorted(f for f in own.get("uses", []) if f in shared)
        reads = set().union(*(set(v.get("reads", [])) for v in dump.values()))
        lists = set(own.get("lists", [])) | {f"{x} (via fixture {f})" for f in used for x in shared[f].get("lists", [])}
        spawns = set(own.get("spawns", [])) | {f"{x} (via fixture {f})" for f in used for x in shared[f].get("spawns", [])}
        collect |= set(dump.get("<collect>", E)["reads"])
        out_cells[c] = {"class": "wide" if (lists or spawns) else "core", "reads": sorted(reads),
                        "lists": sorted(lists), "spawns": sorted(spawns), "shared_fixtures": used}
    unattributed = collect - set(cells)        # conftests and config every collection reads (both pins hold them)
    core_reads = sorted({x for c in out_cells.values() if c["class"] == "core" for x in c["reads"]} | unattributed)
    inputs = _inputs(cells, core_reads)
    passed = sum(int(x.split(" passed")[0].split()[-1]) for x in summaries if " passed" in x)
    doc = {"inputs": inputs, "inputs_digest": _digest(inputs), "cells": out_cells,
           "collect_reads": sorted(unattributed), "failed_at_classification": sorted(failed),
           "result_line": f"{len(cells)} cell processes: {passed} passed, {len(failed)} failed"}
    OUT.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    n_wide = sum(1 for c in out_cells.values() if c["class"] == "wide")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(cells)} cell files, {n_wide} WIDE, {len(cells) - n_wide} CORE; "
          f"{len(failed)} test(s) failed during classification; {doc['result_line']}")
    return 0


def load():
    return json.loads(OUT.read_text(), object_pairs_hook=_strict_pairs)


def problems() -> list:
    """Why the stored classification no longer describes this tree (empty when current)."""
    if not OUT.is_file():
        return [f"{OUT.relative_to(ROOT)} is absent: run classify_cells.py --write"]
    doc = load()
    cells = cell_files(_defs())
    out = []
    if sorted(doc["cells"]) != cells:
        out.append("the campaign's cell files changed since classification (defs.py)")
    want = _inputs(cells, [x for c in doc["cells"].values() if c["class"] == "core" for x in c["reads"]]
                   + doc["collect_reads"])
    if want != doc["inputs"]:
        out.append("the classification's input set changed (a conftest, pytest config or tool was added or removed)")
    elif _digest(doc["inputs"]) != doc["inputs_digest"]:
        out.append("an input of the classification changed (a cell, a conftest, the pytest config, a tool, or a file "
                   "a core cell reads): run classify_cells.py --write")
    return out


if __name__ == "__main__":
    a = sys.argv[1:]
    if a[:1] == ["--write"]:
        w = int(a[a.index("--workers") + 1]) if "--workers" in a else 4
        sys.exit(write(w))
    if a[:1] == ["--check"]:
        p = problems()
        for x in p:
            print("STALE:", x)
        if not p:
            print(f"cell classes current: {len(load()['cells'])} cell files")
        sys.exit(1 if p else 0)
    print(__doc__)
    sys.exit(2)
