#!/usr/bin/env python3
# Mutation-Matrix: tests/test_0055_r10_closure.py::test_each_damaged_row_or_record_is_refused_for_its_own_reason
"""0055 I9 as measured on the named runner, read from CI's own record (round 10: moved into the tree from the package's
build/i9-named-runner/, so it runs as tested behaviour with mutants; R10-01).

A lane is one CI `ci-evidence-*` artifact copied byte for byte: its `junit.xml` and its `manifest.json` (written by
.github/ci_run.py, which binds the JUnit file by sha256 under the key "junit.xml" and names the commit, the job and the
exit). The I9 test records its figures as the testsuite property `veracium_0055_i9`.

The rule each lane is held to is DERIVED from the pin's own tests/test_0055_recogniser.py, passed in as a file and read
by its syntax tree, never typed here (`definition`): the named measurement cases (the keys of `_named_inputs`'s dict),
the sizes, the ratio limit and its floor, the wall ceiling, the per-case label limit when that version of the file has
one, and the `test_i9_` test functions. A lane is checked against that definition and nothing else:

- the JUnit is bound by its own key in the manifest (`files["junit.xml"]` equals its sha256); the manifest names the
  pin as its commit and head, and the job exited the integer 0 (never `false`, `0.0` or a string, which Python
  compares equal to 0: round 11's R11-02); the manifest and the record are each one strict-JSON object (no duplicate
  keys, no NaN or Infinity), the record from the named runner;
- every `test_i9_` function the pin defines is in the lane, and every `test_i9_` case there occurs ONCE by its identity
  (classname, name) and passed: a repeated identity is refused, and a nonpassing occurrence is reported whatever comes
  before or after it (round 11's R11-01: the last occurrence stood for the others, so a clean duplicate erased a failure);
- every value is the pin's AS THE PIN WRITES IT (equal and of one type, recursively: an int never stands for the pin's
  float, nor a float for its int): the record's constants are the pin's ratio_limit, floor_s, ceiling_s and, when the
  pin has per-case limits, the label cases and their limit (a pin without them is read under the single-limit rule: no
  record may carry them);
- the rows are EXACTLY the pin's cases, each once, each named by a string: a missing case, a duplicate and an extra case
  are refused, and a case that is not a string makes the record invalid;
- every row has the pin's sizes, three finite positive wall medians and three finite positive CPU minima, at least
  five rounds, and the pin's own limit for that case; its stored ratios lie in the interval the stored CPU minima and
  their rounding allow (4 decimals on the minima, 2 on the ratios: [(c4 - e)/(c1 + e), (c4 + e)/(c1 - e)] with
  e = 0.00005, widened by 0.005);
- a case at or over the floor (4 MiB CPU >= floor_s) is within its limit, and on the named runner the 1 MiB wall
  median is under the ceiling.

Every refusal starts with a reason key (`REASONS`), so a control asserts the reason it expects, not only an exit.
Usage: python3 -I -B i9_from_ci.py <pin> [<the pin's tests/test_0055_recogniser.py>] <lane dir>...
(without the file, it is found bound to the pin: resolve_definition). Exit 0 iff every lane holds.
"""
from __future__ import annotations

import ast
import collections
import hashlib
import json
import math
import pathlib
import sys
import xml.etree.ElementTree as ET

RATIO_HALF_UNIT = 0.005 + 1e-9      # round(ratio, 2)
CPU_HALF_UNIT = 0.00005              # round(cpu_min_s, 4)
MIN_ROUNDS = 5
REASONS = ("lane-unreadable", "junit-not-bound", "commit", "job-exit", "record-count", "record-invalid", "not-named-runner",
           "test-missing", "test-not-passed", "test-duplicate", "constant", "case-missing", "case-duplicate", "case-extra", "sizes",
           "median", "cpu", "rounds", "case-limit", "ratio-unsound", "over-limit", "over-ceiling")


class DefinitionError(ValueError):
    pass


def _num(node):
    """An int or float literal, or + - * of them (I9_SIZES is written 256 * 1024); anything else refuses."""
    if isinstance(node, ast.Constant) and type(node.value) in (int, float):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Mult, ast.Add, ast.Sub)):
        a, b = _num(node.left), _num(node.right)
        return a * b if isinstance(node.op, ast.Mult) else a + b if isinstance(node.op, ast.Add) else a - b
    raise DefinitionError(f"not a numeric literal: {ast.dump(node)[:80]}")


def definition(source: str) -> dict:
    """The I9 rule as the given tests/test_0055_recogniser.py states it."""
    tree = ast.parse(source)
    consts = {}
    for n in tree.body:
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            consts[n.targets[0].id] = n.value
    fn = next((n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_named_inputs"), None)
    ret = next((n for n in fn.body if isinstance(n, ast.Return)), None) if fn else None
    if ret is None or not isinstance(ret.value, ast.Dict):
        raise DefinitionError("_named_inputs does not return a dict display")
    cases = []
    for k in ret.value.keys:
        if not (isinstance(k, ast.Constant) and isinstance(k.value, str)):
            raise DefinitionError("a _named_inputs key is not a string literal")
        cases.append(k.value)
    if len(set(cases)) != len(cases):
        raise DefinitionError("_named_inputs repeats a key")
    for name in ("I9_SIZES", "I9_RATIO", "I9_FLOOR_S", "I9_CEILING_S"):
        if name not in consts:
            raise DefinitionError(f"{name} is not defined")
    sizes = consts["I9_SIZES"]
    if not isinstance(sizes, ast.Tuple):
        raise DefinitionError("I9_SIZES is not a tuple")
    d = {"cases": cases, "sizes": [_num(e) for e in sizes.elts], "ratio_limit": _num(consts["I9_RATIO"]),
         "floor_s": _num(consts["I9_FLOOR_S"]), "ceiling_s": _num(consts["I9_CEILING_S"]),
         "tests": sorted(n.name for n in tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith("test_i9_")),
         "label_cases": None, "label_ratio_limit": None}
    if ("I9_LABEL_CASES" in consts) != ("I9_LABEL_RATIO" in consts):
        raise DefinitionError("I9_LABEL_CASES and I9_LABEL_RATIO must be defined together")
    if "I9_LABEL_CASES" in consts:
        lc = consts["I9_LABEL_CASES"]
        if not (isinstance(lc, ast.Tuple) and all(isinstance(e, ast.Constant) and isinstance(e.value, str)
                                                    for e in lc.elts)):
            raise DefinitionError("I9_LABEL_CASES is not a tuple of string literals")
        d["label_cases"] = [e.value for e in lc.elts]
        d["label_ratio_limit"] = _num(consts["I9_LABEL_RATIO"])
        if not set(d["label_cases"]) <= set(cases):
            raise DefinitionError("a label case is not a named input")
    if not d["tests"]:
        raise DefinitionError("no test_i9_ function")
    return d


def limit_for(d: dict, case: str) -> float:
    return d["label_ratio_limit"] if d["label_cases"] and case in d["label_cases"] else d["ratio_limit"]


def _strict_pairs(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k!r}")
        out[k] = v
    return out


def _refuse_constant(name):
    raise ValueError(f"non-finite JSON number {name}")


def strict_loads(text):
    return json.loads(text, object_pairs_hook=_strict_pairs, parse_constant=_refuse_constant)


def _fp(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and x > 0


def _same(a, b):
    """Equal AND of one type, recursively: JSON's `false`, `0.0` and `6` compare equal to 0 and 6.0 in Python, and a
    record is only the pin's when it states the pin's values as the pin writes them (round 11's R11-02)."""
    if isinstance(b, list):
        return isinstance(a, list) and len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return type(a) is type(b) and a == b


def _three_fp(v):
    return isinstance(v, list) and len(v) == 3 and all(map(_fp, v))


def ratio_interval(lo_cpu, hi_cpu):
    """The interval the true hi/lo ratio lies in, given CPU minima rounded to 4 decimals."""
    e = CPU_HALF_UNIT
    return (hi_cpu - e) / (lo_cpu + e), (hi_cpu + e) / (lo_cpu - e)


def _in_interval(stored, lo_cpu, hi_cpu):
    if not _fp(stored) or lo_cpu <= CPU_HALF_UNIT:
        return False
    lo, hi = ratio_interval(lo_cpu, hi_cpu)
    return lo - RATIO_HALF_UNIT <= stored <= hi + RATIO_HALF_UNIT


def row_problems(c: dict, d: dict, named_runner: bool, floor_s: float, ceiling_s: float) -> list:
    """Why one measurement row does not hold, each with its reason key."""
    name, out = c.get("case"), []
    if not _same(c.get("sizes_bytes"), d["sizes"]):
        out.append(f"sizes: {name}: {c.get('sizes_bytes')} is not the pin's {d['sizes']}")
    if not _three_fp(c.get("median_s")):
        out.append(f"median: {name}: median_s {c.get('median_s')} is not three finite positive measurements")
    cpu = c.get("cpu_min_s")
    if not _three_fp(cpu):
        out.append(f"cpu: {name}: cpu_min_s {cpu} is not three finite positive measurements")
    r = c.get("rounds")
    if not (isinstance(r, int) and not isinstance(r, bool) and r >= MIN_ROUNDS):
        out.append(f"rounds: {name}: rounds {r} is not an integer of at least {MIN_ROUNDS}")
    want = limit_for(d, name)
    if d["label_cases"] is None:
        if "ratio_limit" in c:
            out.append(f"case-limit: {name}: a per-case ratio_limit under the pin's single-limit rule")
    elif not _same(c.get("ratio_limit"), want):
        out.append(f"case-limit: {name}: ratio_limit {c.get('ratio_limit')} is not the pin's {want}")
    if _three_fp(cpu):
        if not _in_interval(c.get("ratio"), cpu[1], cpu[2]):
            out.append(f"ratio-unsound: {name}: ratio {c.get('ratio')} is not the CPU minima's "
                       f"[{ratio_interval(cpu[1], cpu[2])[0]:.4f}, {ratio_interval(cpu[1], cpu[2])[1]:.4f}]")
        elif not _in_interval(c.get("ratio_256k_1m"), cpu[0], cpu[1]):
            out.append(f"ratio-unsound: {name}: ratio_256k_1m {c.get('ratio_256k_1m')} is not the CPU minima's")
        elif cpu[2] >= floor_s and c["ratio"] > want:
            out.append(f"over-limit: {name}: ratio {c['ratio']} over its limit {want}")
    if named_runner and _three_fp(c.get("median_s")) and c["median_s"][1] >= ceiling_s:
        out.append(f"over-ceiling: {name}: the 1 MiB wall median {c['median_s'][1]} s is not under {ceiling_s} s")
    return out


def lane_problems(pin: str, d: dict, lane: pathlib.Path):
    """(problems, the lane's record or None, the JUnit's sha256 or None, the manifest). Every problem starts with its
    reason, a lane whose files are missing, unreadable or not XML included: it never raises for one, so the lanes after
    it are still reported (m12-009). The JUnit is read once: the bytes hashed are the bytes parsed (m12-010)."""
    out, data, h, root = [], None, None, None
    try:
        data = (lane / "junit.xml").read_bytes()
        h = hashlib.sha256(data).hexdigest()
        root = ET.fromstring(data)
    except OSError as e:
        out.append(f"lane-unreadable: junit.xml: {type(e).__name__}")
    except (ET.ParseError, ValueError, LookupError) as e:      # LookupError: an encoding the document names and Python lacks
        out.append(f"lane-unreadable: junit.xml is not XML: {e}")
    try:
        m = strict_loads((lane / "manifest.json").read_text(encoding="utf-8"))
    except OSError as e:
        m = {}
        out.append(f"lane-unreadable: manifest.json: {type(e).__name__}")
    except (ValueError, RecursionError) as e:                  # RecursionError: nested deeper than the parser goes
        m = {}
        out.append(f"record-invalid: the manifest is not strict JSON: {e}")
    if not isinstance(m, dict):
        out.append(f"record-invalid: the manifest is a {type(m).__name__}, not an object")
        m = {}
    files = m.get("files")
    if not (h is not None and isinstance(files, dict) and files.get("junit.xml") == h):
        out.append(f"junit-not-bound: the manifest's files[\"junit.xml\"] is not the JUnit's sha256 {h}")
    if m.get("github_sha") != pin or m.get("head") != pin:
        out.append(f"commit: the manifest names {m.get('github_sha')} / {m.get('head')}, not the pin {pin}")
    if not _same(m.get("exit"), 0):                      # an int 0: never false, 0.0, "0" or missing (R11-02)
        out.append(f"job-exit: the job exited {m.get('exit')!r}, not the integer 0")
    if root is None:
        return out, None, h, m
    rec = []
    for p in root.iter("property"):
        if p.get("name") == "veracium_0055_i9":
            try:
                v = strict_loads(p.get("value") or "")
            except (ValueError, RecursionError) as e:
                out.append(f"record-invalid: {e}")
                continue
            if not isinstance(v, dict):
                out.append(f"record-invalid: the I9 record is a {type(v).__name__}, not an object")
                continue
            rec.append(v)
    # Every occurrence of an I9 testcase counts, keyed by its identity (classname, name). A repeated identity is
    # refused, and a nonpassing occurrence is reported whatever comes before or after it: the last occurrence never
    # stands for the others (round 11's R11-01: a later passing duplicate erased an earlier failure).
    seen, bad = collections.Counter(), set()
    for tc in root.iter("testcase"):
        if tc.get("classname") == "tests.test_0055_recogniser" and tc.get("name", "").startswith("test_i9_"):
            seen[tc.get("name")] += 1
            if any(x.tag in ("failure", "error", "skipped") for x in tc):
                bad.add(tc.get("name"))
    have = {n.split("[", 1)[0] for n in seen}
    for t in d["tests"]:
        if t not in have:
            out.append(f"test-missing: {t} is not in the lane")
    for n in sorted(n for n, k in seen.items() if k > 1):
        out.append(f"test-duplicate: tests.test_0055_recogniser::{n} occurs {seen[n]} times")
    for n in sorted(bad):
        out.append(f"test-not-passed: {n}")
    if len(rec) != 1:
        if not any(p.startswith("record-invalid") for p in out):
            out.append(f"record-count: {len(rec)} I9 records, not one")
        return out, None, h, m
    r = rec[0]
    if r.get("named_runner") is not True:
        out.append("not-named-runner: the record was not taken on the named runner")
    for key in ("ratio_limit", "floor_s", "ceiling_s"):
        if not _same(r.get(key), d[key]):
            out.append(f"constant: the record's {key} {r.get(key)} is not the pin's {d[key]}")
    if d["label_cases"] is None:
        for key in ("label_cases", "label_ratio_limit"):
            if key in r:
                out.append(f"constant: the record carries {key} under the pin's single-limit rule")
    else:
        if not _same(r.get("label_cases"), d["label_cases"]):
            out.append(f"constant: the record's label_cases {r.get('label_cases')} are not the pin's {d['label_cases']}")
        if not _same(r.get("label_ratio_limit"), d["label_ratio_limit"]):
            out.append(f"constant: the record's label_ratio_limit {r.get('label_ratio_limit')} is not the pin's "
                       f"{d['label_ratio_limit']}")
    rows = r.get("cases")
    if not isinstance(rows, list) or not all(isinstance(c, dict) for c in rows):
        out.append("record-invalid: cases is not a list of rows")
        return out, r, h, m
    names = [c.get("case") for c in rows]
    if not all(type(n) is str for n in names):
        out.append(f"record-invalid: a row's case is not a string: {[n for n in names if type(n) is not str]!r}")
        return out, r, h, m
    for n in sorted({n for n in names if names.count(n) > 1}, key=str):
        out.append(f"case-duplicate: {n} has {names.count(n)} rows")
    for n in d["cases"]:
        if n not in names:
            out.append(f"case-missing: {n} has no row")
    for n in sorted({n for n in names if n not in d["cases"]}, key=str):
        out.append(f"case-extra: {n} is not one of the pin's cases")
    named = r.get("named_runner") is True
    for c in rows:
        out += row_problems(c, d, named, d["floor_s"], d["ceiling_s"])
    return out, r, h, m


def report(pin: str, d: dict, lane: pathlib.Path) -> tuple:
    probs, r, h, m = lane_problems(pin, d, lane)
    lines = [f"== {lane.name}: job {m.get('job_name')!r}; exit {m.get('exit')}; commit {m.get('github_sha')}; "
             f"junit sha256 {h}; {len(probs)} problem(s); {'OK' if not probs else 'FAIL'}"]
    lines += [f"   PROBLEM {p}" for p in probs]
    rows = r.get("cases") if r is not None else None
    if isinstance(rows, list) and all(isinstance(c, dict) and type(c.get("case")) is str for c in rows):
        lines.append(f"   runner: {r.get('cpu_model')}, {r.get('cpus')} CPUs, {r.get('machine')}, Python {r.get('python')}; "
                     f"named_runner {r.get('named_runner')}; shard {r.get('ci_shard')}")
        lines.append(f"   asserted: 4 MiB / 1 MiB CPU ratio <= its limit where the 4 MiB CPU >= {d['floor_s']} s; "
                     f"1 MiB wall median < {d['ceiling_s']} s; limits "
                     + (f"{d['label_ratio_limit']} on {d['label_cases']}, {d['ratio_limit']} on every other case"
                        if d["label_cases"] else f"{d['ratio_limit']} on every case (single-limit rule)"))
        lines.append("   case | sizes (bytes) | CPU min (s) | wall median (s) | 4M/1M | limit | 1M/256K | rounds")
        for c in r["cases"]:
            lines.append(f"   {c.get('case')} | {c.get('sizes_bytes')} | {c.get('cpu_min_s')} | {c.get('median_s')} | "
                         f"{c.get('ratio')} | {limit_for(d, c.get('case'))} | {c.get('ratio_256k_1m')} | {c.get('rounds')}")
        by_limit = {}
        for c in r["cases"]:
            cpu = c.get("cpu_min_s")
            if _three_fp(cpu) and cpu[2] >= d["floor_s"] and _fp(c.get("ratio")):
                lim = limit_for(d, c.get("case"))
                by_limit[lim] = max(by_limit.get(lim, 0), c["ratio"])
        meds = [c["median_s"][1] for c in r["cases"] if _three_fp(c.get("median_s"))]
        lines.append(f"   max asserted ratio per limit {dict(sorted(by_limit.items()))}; max 1 MiB wall median "
                     f"{max(meds) if meds else None} s; rows {len(r['cases'])} of the pin's {len(d['cases'])} cases")
    return probs, lines


TEST_FILE = "tests/test_0055_recogniser.py"


def resolve_definition(pin: str, here: pathlib.Path):
    """(the pin's tests/test_0055_recogniser.py as bytes, where it was read) for the two-argument form, BOUND TO THE PIN:
    the package's own source/pinned-source.tar.gz when its git-archive commit (the pax header's comment) is the pin;
    else `git show <pin>:...` from a repository holding the checker; else a `definitions/<pin>-test_0055_recogniser.py`
    beside the checker (a git-less copy; its digest is printed). None when nothing binds it."""
    import subprocess
    import tarfile
    tarball = here.parents[1] / "source" / "pinned-source.tar.gz"
    if tarball.is_file():
        with tarfile.open(tarball, "r:gz") as t:
            if t.pax_headers.get("comment") == pin:
                return t.extractfile(TEST_FILE).read(), f"{tarball.parent.name}/{tarball.name} (commit {pin})"
    r = subprocess.run(["git", "-C", str(here), "show", f"{pin}:{TEST_FILE}"], capture_output=True)
    if r.returncode == 0:
        return r.stdout, f"git show {pin}:{TEST_FILE}"
    f = here / "definitions" / f"{pin}-test_0055_recogniser.py"
    if f.is_file():
        return f.read_bytes(), f"definitions/{f.name}"
    return None


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) < 2:
        print(__doc__.strip().splitlines()[-2])
        return 2
    pin = argv[0]
    if pathlib.Path(argv[1]).is_dir():
        # the two-argument form, <pin> <lane>...: the definition is found, bound to the pin (resolve_definition)
        found = resolve_definition(pin, pathlib.Path(__file__).resolve().parent)
        if found is None:
            print(f"DEFINITION REFUSED: no {TEST_FILE} bound to {pin} (no matching pinned-source tarball, no git, "
                  f"no definitions/ file); pass it as the second argument")
            return 2
        text, label = found
        lanes = argv[1:]
    else:
        if len(argv) < 3:
            print(__doc__.strip().splitlines()[-2])
            return 2
        src, lanes = pathlib.Path(argv[1]), argv[2:]
        text, label = src.read_bytes(), src.name
    try:
        d = definition(text.decode("utf-8"))
    except (DefinitionError, SyntaxError, UnicodeDecodeError) as e:
        print(f"DEFINITION REFUSED: {label}: {e}")
        return 2
    print(f"definition: {label} sha256 {hashlib.sha256(text).hexdigest()}; {len(d['cases'])} cases; sizes {d['sizes']}; "
          f"tests {d['tests']}")
    bad = 0
    for lane in map(pathlib.Path, lanes):
        probs, lines = report(pin, d, lane)
        bad += bool(probs)
        print("\n".join(lines))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
