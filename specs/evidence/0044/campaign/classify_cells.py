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
asserts that census, so the bound has a check and not only this sentence.

A module's collection is attributed to its own cell, and a shared (non-function-scope) fixture's reads to every cell
that uses it (research's read of 205207f4). Other collection reads are recorded under "<collect>" (bytecode excluded), and every tests/ module a worker holds at the
end under "<modules>" (a run-time import is usually loaded from bytecode, so its source is never opened); its listing of tests/ is conftest discovery, which
the pin covers by naming every conftest.py and the pytest config. A test that FAILS still runs to its assertion, so a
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


def write(workers: int) -> int:
    groups = _defs()
    cells = cell_files(groups)
    with tempfile.TemporaryDirectory(prefix="cell-audit-") as d:
        env = {**os.environ, "CELL_AUDIT_DIR": d, "PYTHONPATH": os.pathsep.join([str(HERE), str(ROOT / "src")]),
               "TMPDIR": os.environ.get("TMPDIR", "/dev/shm")}
        r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-n", str(workers), "-p", "_cell_audit",
                            "-p", "no:cacheprovider", "-p", "no:randomly", "-rf", *cells],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        if r.returncode > 1:
            print(r.stdout[-3000:], r.stderr[-2000:])
            print(f"REFUSED: pytest exited {r.returncode} (a collection error, not a test failure); nothing written")
            return 2
        per = {}
        for f in glob.glob(os.path.join(d, "*.json")):
            for k, v in json.load(open(f)).items():
                cur = per.setdefault(k, {"reads": set(), "lists": set(), "spawns": set(), "uses": set()})
                for a in cur:
                    cur[a] |= set(v.get(a, []))
    failed = sorted(l.split(" ", 1)[1].split(" - ")[0] for l in r.stdout.splitlines() if l.startswith("FAILED "))
    shared = {k[len("<shared:"):-1]: v for k, v in per.items() if k.startswith("<shared:")}
    out_cells = {}
    for c in cells:
        v = per.get(c, {"reads": set(), "lists": set(), "spawns": set(), "uses": set()})
        reads, lists, spawns = set(v["reads"]), set(v["lists"]), set(v["spawns"])
        used = sorted(f for f in v["uses"] if f in shared)
        for f in used:                     # a shared fixture's reads are every using cell's reads
            reads |= shared[f]["reads"]
            lists |= {f"{x} (via fixture {f})" for x in shared[f]["lists"]}
            spawns |= {f"{x} (via fixture {f})" for x in shared[f]["spawns"]}
        out_cells[c] = {"class": "wide" if (lists or spawns) else "core", "reads": sorted(reads),
                        "lists": sorted(lists), "spawns": sorted(spawns), "shared_fixtures": used}
    collect = per.get("<collect>", {"reads": set()})
    held = per.get("<modules>", {"reads": set()})          # tests/ modules any worker held at the end (bytecode-loaded)
    # every worker collects (imports) EVERY cell file, so the unattributed sets name all of them: that put each WIDE cell
    # in the core pin, and an edit to one re-ran the core part too (found 2026-12-06, re-anchoring T12). A cell file is
    # pinned by its own group; a core cell's dependency on another cell module is its static closure (any module it
    # names) and its own attributed reads, so the unattributed sets carry non-cell files only.
    unattributed = (collect["reads"] | held["reads"]) - set(cells)
    core_reads = sorted({x for c in out_cells.values() if c["class"] == "core" for x in c["reads"]} | unattributed)
    inputs = _inputs(cells, core_reads)
    doc = {"inputs": inputs, "inputs_digest": _digest(inputs), "cells": out_cells,
           "collect_reads": sorted(unattributed), "failed_at_classification": failed,
           "result_line": (r.stdout.strip().splitlines() or [""])[-1]}
    OUT.write_text(json.dumps(doc, indent=1, sort_keys=True) + "\n")
    n_wide = sum(1 for c in out_cells.values() if c["class"] == "wide")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(cells)} cell files, {n_wide} WIDE, {len(cells) - n_wide} CORE; "
          f"{len(failed)} test(s) failed during classification; {doc['result_line']}")
    return 0


def load():
    return json.loads(OUT.read_text())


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
