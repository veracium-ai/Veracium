#!/usr/bin/env python3
"""The standing shifted-clock lane (0055 round 10, on the owner's ruling "Carry both", 2026-12-02).

Why: a fixture dated 2026-11-24 aged out of proactive recall's 7-day window on 2026-12-02 and turned CI red
(run 46776309438). A test that seeds a FIXED date inside a NOW-RELATIVE window passes until the window moves past it.
This lane runs the whole suite with the WALL clock shifted forward (default +30 days) so such a fixture fails here,
weeks before it fails everywhere.

The shift is libfaketime, built from a pinned source (see the workflow: version and sha256), with only the wall clock
faked: its sleep, timer, pthread and stat interception compiled out and the monotonic clock untouched, so timeouts and
waits behave. A control runs first and must pass, proving the shift reached Python and its subprocesses.

The verdict is exact. The failures must be EXACTLY the expected ones, and every expected one must actually fail:
  - EXPECTED is not typed per run. It is derived: the deadline gate (specs/retrospective_debt.py) is run under the same
    shifted clock, and if it reports an obligation past its date, its two nodes are expected to fail (the gate itself,
    and the closure-evidence row that runs it). That is the gate doing its job, a legitimate wall-clock read.
  - Any other failure is a new time-bomb (or a regression) and turns the lane red; so does an expected node that passed
    (a stale expectation).

Usage: python .github/shifted_clock.py --libfaketime <libfaketime.so.1> --out <dir> [--shift +30d] [--workers N]
Exit 0 iff the control passed, the verdict is exact, and the run directory's files are the verdict's. Writes
<dir>/verdict.json, p1.xml, p2.xml, p1.out, p2.out. Each phase's record in verdict.json carries `junit_sha256`, the
sha256 of the JUnit bytes its judgment read (null when the phase wrote none): round 11's verdict asked for the phase
XML hashes with their swap control. `--verify <dir>` re-reads a run directory against its verdict.json and exits 0
only when every phase's file hashes to its record (verify_run), so a copied run can be checked without re-running it.
"""
from __future__ import annotations

import argparse
import collections
import datetime
import hashlib
import json
import os
import pathlib
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

ROOT = pathlib.Path(__file__).resolve().parents[1]
DEADLINE_NODES = {
    "tests/test_spec_gate.py::test_no_security_hotfix_obligation_is_past_its_date_without_a_declared_discharge_or_deferral":
        "the retrospective deadline gate: an obligation's deferral is past its date at the shifted clock",
    "tests/test_spec_gate.py::test_every_closure_evidence_command_actually_runs":
        "its 0039-P1 closure-evidence row runs that same deadline gate",
}


def shifted_env(lib: str, shift: str) -> dict:
    env = dict(os.environ)
    env.update(LD_PRELOAD=lib, FAKETIME=shift, FAKETIME_DONT_FAKE_MONOTONIC="1")
    return env


def parse_shift_days(shift: str) -> int:
    m = re.fullmatch(r"\+(\d+)d", shift)
    if not m:
        raise SystemExit(f"--shift must look like +30d, not {shift!r}")
    return int(m.group(1))


CONTROL = r"""
import datetime, json, subprocess, sys, threading, time
t = time.monotonic(); time.sleep(0.2); slept = time.monotonic() - t
ev = threading.Event(); waited = ev.wait(0.1) is False
child = subprocess.run([sys.executable, "-c", "import datetime; print(datetime.date.today().isoformat())"],
                       capture_output=True, text=True, timeout=30).stdout.strip()
print(json.dumps({"today": datetime.date.today().isoformat(), "child_today": child,
                  "slept_s": round(slept, 3), "event_wait_ok": waited}))
"""


PLANTED = """import datetime
SEEDED = datetime.date.fromisoformat({seeded!r})          # the day the lane ran: inside a 7-day now-relative window


def test_a_fixture_dated_inside_a_now_relative_window():
    assert (datetime.date.today() - SEEDED).days < 7
"""


def planted_fixture(lib: str, shift: str, work: pathlib.Path) -> dict:
    """Research's stage-1 control: a planted fixture dated inside a now-relative window must PASS at +0 and FAIL at the
    shift. If it passes at the shift, the shift is not in effect and nothing after it is evidence."""
    work.mkdir(parents=True, exist_ok=True)
    f = work / "test_planted_window_fixture.py"
    f.write_text(PLANTED.format(seeded=datetime.date.today().isoformat()), encoding="utf-8")
    base = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "no:randomly", str(f)]
    plain = subprocess.run(base, cwd=work, capture_output=True, text=True, timeout=120)
    shifted = subprocess.run(base, cwd=work, env=shifted_env(lib, shift), capture_output=True, text=True, timeout=120)
    return {"passes_at_plus0": plain.returncode == 0, "fails_at_shift": shifted.returncode == 1,
            "passed": plain.returncode == 0 and shifted.returncode == 1}


def control(lib: str, shift: str) -> dict:
    """The shift reached this interpreter and its subprocesses; sleep, waits and the monotonic clock still work."""
    real = datetime.date.today()
    want = (real + datetime.timedelta(days=parse_shift_days(shift))).isoformat()
    r = subprocess.run([sys.executable, "-c", CONTROL], env=shifted_env(lib, shift), capture_output=True, text=True,
                       timeout=60)
    got = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 and r.stdout.strip() else {}
    # a run that straddles midnight UTC may read one day later; anything else is a failed shift
    ok_dates = {want, (real + datetime.timedelta(days=parse_shift_days(shift) + 1)).isoformat()}
    passed = (got.get("today") in ok_dates and got.get("child_today") == got.get("today")
              and 0.15 <= got.get("slept_s", 0) < 5 and got.get("event_wait_ok") is True)
    return {"passed": passed, "wanted_today": want, "got": got, "stderr": r.stderr[-500:]}


# The deadline gate's own wording for an obligation past its date (specs/retrospective_debt.py's `problems`): only this
# condition is expected; any other problem it reports (a malformed deferral, a supersession without its fields) is not
# a legitimate wall-clock read, and judge refuses it by name even when an overdue obligation is reported beside it
# (R10-03, the reviewer's answer 4; the both-at-once cell from round 10's stage 2).
OBLIGATION = re.compile(r"^([0-9a-f]{7,40}) due \d{4}-\d{2}-\d{2}")


def expected_failures(lib: str, shift: str) -> dict:
    """The deadline gate run under the same shifted clock. Each OVERDUE OBLIGATION it reports is recorded by its
    identity, and its two nodes are expected to fail FOR THAT CAUSE: judge requires each failure's text to name every
    overdue obligation as a token. Derived, never typed."""
    probe = ("import json, pathlib, sys; sys.path.insert(0, 'specs'); import retrospective_debt as r; "
             "print(json.dumps(r.problems(pathlib.Path('.'))))")
    r = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, env=shifted_env(lib, shift), capture_output=True,
                       text=True, timeout=300)
    if r.returncode != 0:
        raise SystemExit(f"the deadline gate could not be evaluated under the shift:\n{r.stderr[-800:]}")
    problems = json.loads(r.stdout.strip().splitlines()[-1])
    overdue = [m.group(1) for m in map(OBLIGATION.match, problems) if m]
    other = [p for p in problems if not OBLIGATION.match(p)]
    expected = ({node: {"why": why, "obligations": overdue} for node, why in DEADLINE_NODES.items()}
                if overdue else {})
    return {"deadline_problems": problems, "overdue_obligations": overdue, "other_problems": other,
            "expected": expected}


def seam_files() -> list:
    """Phase 2's files, by the seam gate's own topology refusal (the same derivation as the gating suite's)."""
    out = set()
    for f in sorted((ROOT / "tests").glob("test_*.py")):
        if 'PYTEST_XDIST_WORKER") is None' in f.read_text(encoding="utf-8"):
            out.add(f.relative_to(ROOT).as_posix())
    out |= {f.relative_to(ROOT).as_posix() for f in (ROOT / "tests").glob("test_seam_model_*.py")}
    return sorted(out)


# pytest's exit statuses (pytest.ExitCode). Only 0 and 1 are a completed run; every other status is refused, whatever
# the JUnit file says (R10-03: a process that ended unsuccessfully after writing clean JUnit read GREEN).
COMPLETED_EXITS = {0: "all passed", 1: "tests failed"}
REFUSED_EXITS = {2: "interrupted", 3: "internal error", 4: "usage error", 5: "no tests collected"}


def read_junit(xml_path, phase: int):
    """(failures: node -> {phase, text}, the number of test cases, the node ids that occur more than once) from one
    phase's JUnit file. A repeated node id is returned, never folded: keyed by node, a second failure's text would
    replace the first's, so an expected node that failed twice could pass the token check on one cause while the other
    carried another (round 11's R11-01 class). judge refuses any repeat, passing or failing. `xml_path` may be the
    file's bytes: run_suite reads each phase's file ONCE and both hashes and parses those bytes, so the recorded
    junit_sha256 is the identity of what was judged by construction (round 12's stage 1)."""
    failures, cases, seen = {}, 0, collections.Counter()
    root = ET.fromstring(xml_path) if isinstance(xml_path, bytes) else ET.parse(xml_path).getroot()
    for tc in root.iter("testcase"):
        cases += 1
        seen[tc.get("classname", "").replace(".", "/") + ".py::" + tc.get("name", "")] += 1
        f = tc.find("failure")
        if f is None:
            f = tc.find("error")
        if f is not None:
            node = tc.get("classname", "").replace(".", "/") + ".py::" + tc.get("name", "")
            failures.setdefault(node, {"phase": phase, "text": (f.get("message") or "") + "\n" + (f.text or "")})
    return failures, cases, sorted(n for n, k in seen.items() if k > 1)


class SuiteResult(frozenset):
    """run_suite's result: the set of failed node ids, carrying what each phase's PROCESS did. judge refuses a set
    without this record, so the verdict can never rest on JUnit alone."""

    def __new__(cls, failures: dict, phases: list):
        obj = super().__new__(cls, failures)
        obj.failures, obj.phases = failures, phases
        return obj


def run_suite(lib: str, shift: str, out: pathlib.Path, workers: str) -> SuiteResult:
    """The suite two-phase at the shifted clock: exactly two pytest processes. Each phase's old JUnit file is removed
    before it runs, so a leftover file is never read as this run's; each exit status is recorded."""
    env = shifted_env(lib, shift)
    seam = seam_files()
    ign = [f"--ignore={f}" for f in seam]
    base = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-r", "fE"]
    failures, phases = {}, []
    for phase, args in ((1, ["-n", workers, *ign]), (2, list(seam))):
        xml = out / f"p{phase}.xml"
        xml.unlink(missing_ok=True)
        if phase == 2 and not seam:
            phases.append({"phase": 2, "exit": None, "junit": False, "junit_sha256": None, "cases": 0, "failed": 0,
                           "duplicates": [],
                           "refused": "no phase-2 files: an empty file list would run the whole suite again"})
            continue
        with open(out / f"p{phase}.out", "w") as fh:
            r = subprocess.run(base + args + [f"--junitxml={xml}"], cwd=ROOT, env=env, stdout=fh,
                               stderr=subprocess.STDOUT)
        rec = {"phase": phase, "exit": r.returncode, "junit": xml.exists(), "junit_sha256": None, "cases": 0,
               "failed": 0, "duplicates": []}
        if rec["junit"]:
            # the identity of the bytes this phase's judgment reads (round 11's verdict: "phase XML hashes with their
            # swap control"); verify_run binds verdict.json to the files by it
            data = xml.read_bytes()
            rec["junit_sha256"] = hashlib.sha256(data).hexdigest()
            f, rec["cases"], rec["duplicates"] = read_junit(data, phase)
            rec["failed"] = len(f)
            failures.update(f)
        phases.append(rec)
    return SuiteResult(failures, phases)


# pytest's summary: "N tests collected in", "1 test collected, 1 error in", "no tests collected, 1 error in"
COLLECTED = re.compile(r"^(?:no tests|(\d+) tests?) collected(?:, (\d+) errors?)?", re.M)


def collect(lib: str, shift: str) -> dict:
    """Each phase's collection, IN THE SHIFTED ENVIRONMENT and under the same file set, with its collection errors, so
    a module that fails to import only at the shifted clock cannot be missing from both sides of the reconciliation."""
    env = shifted_env(lib, shift)
    seam = seam_files()
    base = [sys.executable, "-B", "-m", "pytest", "-q", "--collect-only", "-p", "no:cacheprovider"]
    got = {}
    for phase, args in ((1, [f"--ignore={f}" for f in seam]), (2, list(seam))):
        r = subprocess.run(base + args, cwd=ROOT, env=env, capture_output=True, text=True)
        m = COLLECTED.search(r.stdout)
        got[phase] = {"exit": r.returncode, "collected": int(m.group(1) or 0) if m else None,
                      "errors": int(m.group(2) or 0) if m else None}
    return got


_SHA256 = re.compile(r"[0-9a-f]{64}")


def _strict_object(pairs):
    out = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"duplicate key {k!r}")
        out[k] = v
    return out


def phase_set_problem(phases):
    """None when `phases` is exactly two records whose phase ids are the ints 1 then 2; else why not. A bool or float
    compares equal to an int ([True, 2] == [1, 2]), so each id's type is checked too (round 12's stage 1)."""
    ids = [p.get("phase") if isinstance(p, dict) else p for p in phases] if isinstance(phases, list) else phases
    if isinstance(phases, list) and all(isinstance(p, dict) for p in phases) and len(ids) == 2 \
            and all(type(i) is int for i in ids) and ids == [1, 2]:
        return None
    return f"phases {ids!r}, not exactly the int phases [1, 2]"


def record_problem(p):
    """Why one phase record is not a process's values (None when it is), by the same rules process_problems and
    verify_run both read: a refused phase is a reason with no JUnit; any other phase has int statuses and counts, a
    bool `junit`, a list of repeated node ids, and the sha256 of its JUnit bytes (64 lowercase hex), null with none."""
    n = p.get("phase")
    if p.get("refused"):
        if type(p["refused"]) is str and p.get("junit") is False and p.get("junit_sha256", "missing") is None:
            return None
        return f"phase {n}: a refused phase's record must be a reason with no JUnit ({p})"
    bad = [k for k in ("cases", "failed") if not _count(p.get(k))]
    if type(p.get("exit")) is not int:                   # a status may be negative (a signal), never a bool
        bad.insert(0, "exit")
    if type(p.get("junit")) is not bool:
        bad.append("junit")
    if not (isinstance(p.get("duplicates"), list) and all(type(x) is str for x in p["duplicates"])):
        bad.append("duplicates")
    digest = p.get("junit_sha256", "missing")
    if not ((p.get("junit") is True and type(digest) is str and _SHA256.fullmatch(digest))
            or (p.get("junit") is False and digest is None)):
        bad.append("junit_sha256")      # a JUnit file has its sha256 (64 lowercase hex); no file, null
    return f"phase {n}: its record's {bad} are not a process's values ({p})" if bad else None


def verify_run(out: pathlib.Path) -> list:
    """Every way a run directory's files differ from its verdict.json (round 11's verdict, the standing request: "phase
    XML hashes with their swap control"). The verdict records each phase's JUnit sha256 as its judgment read it; here
    each phase's p<n>.xml is re-read and must hash to it, and a phase recorded with no JUnit must have no file. A
    swapped, edited or removed file, or a verdict with no phase records, is refused; an empty list accepts the run. A
    file that can't be read is a problem of the run, never an exception (m12-007: an unreadable p1.xml raised here)."""
    try:
        v = json.loads((out / "verdict.json").read_text(encoding="utf-8"), object_pairs_hook=_strict_object)
    except (OSError, ValueError) as e:
        return [f"verdict.json is not readable strict JSON: {e}"]
    phases = v.get("phases") if isinstance(v, dict) else None
    if not (isinstance(phases, list) and phases and all(isinstance(p, dict) for p in phases)):
        return ["verdict.json has no phase records"]
    # the records are exactly phases 1 and 2, each typed as process_problems types it (one reader), and every phase
    # file in the directory is one a record names (round 12's stage 1: a dropped record, a phase recorded twice, a
    # p3.xml nobody names, or a phase id of "1", true or 1.0 each verified OK before)
    problems = [x for x in [phase_set_problem(phases)] + [record_problem(p) for p in phases] if x]
    named = {f"p{p.get('phase')}.xml" for p in phases if p.get("junit") is True}
    for f in sorted(x.name for x in out.glob("p*.xml")):
        if f not in named:
            problems.append(f"{f} is in the run directory, but no phase record of the verdict read it")
    if problems:
        return problems
    for p in (p for p in phases if p.get("junit") is True):     # each record is typed above: its digest is a sha256
        n, f, want = p["phase"], out / f"p{p['phase']}.xml", p["junit_sha256"]
        try:
            got = hashlib.sha256(f.read_bytes()).hexdigest()
        except FileNotFoundError:
            problems.append(f"phase {n}: {f.name} is missing; the verdict read a file with sha256 {want}")
        except OSError as e:
            problems.append(f"phase {n}: {f.name} can't be read ({type(e).__name__}); the verdict read a file with "
                            f"sha256 {want}")
        else:
            if got != want:
                problems.append(f"phase {n}: {f.name} is not the file the verdict read: sha256 {got}, the verdict's {want}")
    return problems


def _token(ident: str):
    return re.compile(rf"(?<![0-9A-Fa-f]){re.escape(ident)}(?![0-9A-Fa-f])")


def _count(v) -> bool:
    """A count or a status as a process reports it: an int, never a bool (False == 0 and True == 1 compare equal)."""
    return type(v) is int and v >= 0


def process_problems(failed, collected=None) -> list:
    """What makes a run not a result: refused or missing exit statuses, missing JUnit, a status the JUnit contradicts,
    a failure set the phase records do not account for, and (when given) a collection that did not exit 0 or that the
    phases' JUnit does not account for. Every status and count must be an int (round 10's stage 2: `"exit": false`
    passed `!= 0`), and every field is read with .get, so a record missing one is refused, never a KeyError. A phase
    whose JUnit repeats a test case (`duplicates`, from read_junit) is refused whatever the repeat's outcomes (round
    11's R11-01 class: one occurrence must never stand for another)."""
    if not isinstance(failed, SuiteResult):
        return ["no process record: the result is not run_suite's (its exit statuses are unknown)"]
    out = []
    bad_set = phase_set_problem(failed.phases)
    if bad_set:
        out.append(bad_set)
    for p in failed.phases:
        n, code = p.get("phase"), p.get("exit")
        if p.get("refused"):
            out.append(f"phase {n}: {p['refused']}")
            continue
        bad = record_problem(p)
        if bad:
            out.append(bad)
            continue
        if code not in COMPLETED_EXITS:
            out.append(f"phase {n} exited {code} ({REFUSED_EXITS.get(code, 'not a pytest result')})")
        if p["duplicates"]:
            out.append(f"phase {n}: its JUnit repeats test case(s) {p['duplicates']}; each must occur once")
        if not p["junit"]:
            out.append(f"phase {n} wrote no JUnit file")
        elif code == 1 and not p["failed"]:
            out.append(f"phase {n} exited 1 with no failed case in its JUnit")
        elif code == 0 and p["failed"]:
            out.append(f"phase {n} exited 0 with {p['failed']} failed case(s) in its JUnit")
    by_phase = collections.Counter(f.get("phase") if isinstance(f, dict) else None for f in failed.failures.values())
    recorded = {p.get("phase"): p.get("failed") for p in failed.phases if not p.get("refused")}
    if set(failed) != set(failed.failures) or by_phase != collections.Counter(
            {n: k for n, k in recorded.items() if k}):
        out.append(f"the failure set {dict(by_phase)} is not the phases' recorded failures {recorded}")
    if collected is not None:
        for p in failed.phases:
            c = collected.get(p.get("phase")) or {}
            if c.get("exit") != 0 or type(c.get("exit")) is not int or not _count(c.get("collected")) \
                    or not _count(c.get("errors")) or c.get("errors"):
                out.append(f"phase {p.get('phase')}: its collection did not complete ({c})")
            elif c["collected"] != p.get("cases"):
                out.append(f"phase {p.get('phase')}: {p.get('cases')} JUnit cases for {c['collected']} collected")
    return out


def judge(failed, expected: dict, collected=None, other_problems=()) -> dict:
    """Exact: the run is a completed result, every failure is expected, every expected node failed, and each expected
    failure names its overdue obligation(s) as tokens. An expected failure with no obligation identity is refused, and
    so is any deadline-gate problem other than an overdue obligation (`other_problems`, from expected_failures): the
    expected nodes' failure would otherwise carry it unseen beside the obligation it names (round 10's stage 2)."""
    failed_set = set(failed)
    unexpected = sorted(failed_set - set(expected))
    stale = sorted(set(expected) - failed_set)
    process = process_problems(failed, collected)
    causes = []
    for node in sorted(set(expected) & failed_set):
        want = expected[node]
        obs = want.get("obligations") if isinstance(want, dict) else None
        if not obs:
            causes.append(f"{node}: expected with no obligation identity")
            continue
        text = failed.failures[node]["text"] if isinstance(failed, SuiteResult) else ""
        missing = [o for o in obs if not _token(o).search(text)]
        if missing:
            causes.append(f"{node}: its failure does not name the overdue obligation(s) {missing}")
    for prob in other_problems:
        causes.append(f"the deadline gate reports a problem that is not an overdue obligation: {prob}")
    green = not unexpected and not stale and not process and not causes
    return {"green": green, "unexpected": unexpected, "expected_but_passed": stale, "failed": sorted(failed_set),
            "expected": expected, "process_problems": process, "cause_problems": causes,
            "phases": getattr(failed, "phases", None), "collected": collected}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--libfaketime")
    ap.add_argument("--out")
    ap.add_argument("--shift", default="+30d")
    ap.add_argument("--workers", default="auto")
    ap.add_argument("--verify", metavar="DIR", help="re-read a run directory against its verdict.json and exit")
    a = ap.parse_args(argv)
    if a.verify:
        problems = verify_run(pathlib.Path(a.verify))
        for prob in problems:
            print(f"NOT THE VERDICT'S FILES: {prob}")
        print(f"SHIFTED-CLOCK VERIFY: {'OK' if not problems else 'REFUSED'}: {a.verify}")
        return 0 if not problems else 1
    if not (a.libfaketime is not None and a.out):
        ap.error("--libfaketime and --out are required unless --verify is given")
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    # an earlier run's verdict in a reused directory never outlives this one, wherever this one stops
    (out / "verdict.json").write_text(json.dumps({"green": False, "file_problems": ["this run has not ended"]}) + "\n")
    ctl = control(a.libfaketime, a.shift)
    print(f"control: {'PASSED' if ctl['passed'] else 'FAILED'} {json.dumps(ctl['got'])} (wanted {ctl['wanted_today']})")
    ctl["planted"] = planted_fixture(a.libfaketime, a.shift, out / "planted")
    print(f"planted window fixture: passes at +0 {ctl['planted']['passes_at_plus0']}, fails at {a.shift} "
          f"{ctl['planted']['fails_at_shift']}")
    ctl["passed"] = ctl["passed"] and ctl["planted"]["passed"]
    if not ctl["passed"]:
        (out / "verdict.json").write_text(json.dumps({"control": ctl, "green": False}, indent=1) + "\n")
        print("SHIFTED-CLOCK: RED (the shift did not apply; nothing else is evidence)")
        return 1
    exp = expected_failures(a.libfaketime, a.shift)
    print(f"deadline gate under the shift: {len(exp['deadline_problems'])} problem(s); overdue obligations "
          f"{exp['overdue_obligations']}; other problems {len(exp['other_problems'])}; expected failures: "
          f"{len(exp['expected'])}")
    collected = collect(a.libfaketime, a.shift)
    print(f"collection at the shift: {json.dumps(collected, sort_keys=True)}")
    failed = run_suite(a.libfaketime, a.shift, out, a.workers)
    for p in failed.phases:
        print(f"phase {p['phase']}: exit {p['exit']}; JUnit {'present' if p['junit'] else 'MISSING'}; "
              f"{p['cases']} cases, {p['failed']} failed")
    v = judge(failed, exp["expected"], collected, exp["other_problems"])
    v.update(control=ctl, shift=a.shift, deadline_problems=exp["deadline_problems"],
             overdue_obligations=exp["overdue_obligations"], other_problems=exp["other_problems"])
    # The verdict names the files it read, and a file that moved is no result. Until they are checked the file on disk says
    # not green, so whatever stops this process leaves no green verdict behind (m12-007: it was written green first).
    judged = v["green"]
    v.update(green=False, file_problems=["the run's files were not checked against this verdict"])
    (out / "verdict.json").write_text(json.dumps(v, indent=1, sort_keys=True) + "\n")
    bound = verify_run(out)
    v.update(green=judged and not bound, file_problems=bound)
    (out / "verdict.json").write_text(json.dumps(v, indent=1, sort_keys=True) + "\n")
    for n in bound:
        print(f"NOT THE VERDICT'S FILES: {n}")
    for n in v["unexpected"]:
        print(f"UNEXPECTED FAILURE (a time-bomb or a regression): {n}")
    for n in v["expected_but_passed"]:
        print(f"EXPECTED BUT PASSED (a stale expectation): {n}")
    for n in v["process_problems"]:
        print(f"NOT A RESULT: {n}")
    for n in v["cause_problems"]:
        print(f"WRONG CAUSE: {n}")
    print(f"SHIFTED-CLOCK: {'GREEN' if v['green'] else 'RED'} at {a.shift}: {len(failed)} failed, "
          f"{len(v['expected'])} expected; overdue obligations {exp['overdue_obligations']}")
    return 0 if v["green"] else 1            # a run whose files are not its verdict's was rewritten as not green


if __name__ == "__main__":
    sys.exit(main())
