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
Exit 0 iff the control passed and the verdict is exact. Writes <dir>/verdict.json, p1.xml, p2.xml, p1.out, p2.out.
"""
from __future__ import annotations

import argparse
import datetime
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


def expected_failures(lib: str, shift: str) -> dict:
    """The deadline gate run under the same shifted clock: if it reports an obligation past its date, its nodes are
    expected to fail. Derived, never typed."""
    probe = ("import json, pathlib, sys; sys.path.insert(0, 'specs'); import retrospective_debt as r; "
             "print(json.dumps(r.problems(pathlib.Path('.'))))")
    r = subprocess.run([sys.executable, "-c", probe], cwd=ROOT, env=shifted_env(lib, shift), capture_output=True,
                       text=True, timeout=300)
    if r.returncode != 0:
        raise SystemExit(f"the deadline gate could not be evaluated under the shift:\n{r.stderr[-800:]}")
    problems = json.loads(r.stdout.strip().splitlines()[-1])
    return {"deadline_problems": problems, "expected": dict(DEADLINE_NODES) if problems else {}}


def seam_files() -> list:
    """Phase 2's files, by the seam gate's own topology refusal (the same derivation as the gating suite's)."""
    out = set()
    for f in sorted((ROOT / "tests").glob("test_*.py")):
        if 'PYTEST_XDIST_WORKER") is None' in f.read_text(encoding="utf-8"):
            out.add(f.relative_to(ROOT).as_posix())
    out |= {f.relative_to(ROOT).as_posix() for f in (ROOT / "tests").glob("test_seam_model_*.py")}
    return sorted(out)


def failed_nodes(xml_path: pathlib.Path) -> set:
    out = set()
    for tc in ET.parse(xml_path).getroot().iter("testcase"):
        if tc.find("failure") is not None or tc.find("error") is not None:
            cls, name = tc.get("classname", ""), tc.get("name", "")
            out.add(cls.replace(".", "/") + ".py::" + name)
    return out


def judge(failed: set, expected: dict) -> dict:
    """Exact: every failure expected, every expected node failed."""
    unexpected = sorted(failed - set(expected))
    stale = sorted(set(expected) - failed)
    return {"green": not unexpected and not stale, "unexpected": unexpected, "expected_but_passed": stale,
            "failed": sorted(failed), "expected": expected}


def run_suite(lib: str, shift: str, out: pathlib.Path, workers: str) -> set:
    env = shifted_env(lib, shift)
    seam = seam_files()
    ign = [f"--ignore={f}" for f in seam]
    base = [sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "-r", "fE"]
    with open(out / "p1.out", "w") as fh:
        subprocess.run(base + ["-n", workers, *ign, f"--junitxml={out / 'p1.xml'}"], cwd=ROOT, env=env, stdout=fh,
                       stderr=subprocess.STDOUT)
    with open(out / "p2.out", "w") as fh:
        subprocess.run(base + [*seam, f"--junitxml={out / 'p2.xml'}"], cwd=ROOT, env=env, stdout=fh,
                       stderr=subprocess.STDOUT)
    return failed_nodes(out / "p1.xml") | failed_nodes(out / "p2.xml")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--libfaketime", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--shift", default="+30d")
    ap.add_argument("--workers", default="auto")
    a = ap.parse_args(argv)
    out = pathlib.Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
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
    print(f"deadline gate under the shift: {len(exp['deadline_problems'])} problem(s); expected failures: "
          f"{len(exp['expected'])}")
    failed = run_suite(a.libfaketime, a.shift, out, a.workers)
    v = judge(failed, exp["expected"])
    v.update(control=ctl, shift=a.shift, deadline_problems=exp["deadline_problems"])
    (out / "verdict.json").write_text(json.dumps(v, indent=1, sort_keys=True) + "\n")
    for n in v["unexpected"]:
        print(f"UNEXPECTED FAILURE (a time-bomb or a regression): {n}")
    for n in v["expected_but_passed"]:
        print(f"EXPECTED BUT PASSED (a stale expectation): {n}")
    print(f"SHIFTED-CLOCK: {'GREEN' if v['green'] else 'RED'} at {a.shift}: {len(failed)} failed, "
          f"{len(v['expected'])} expected")
    return 0 if v["green"] else 1


if __name__ == "__main__":
    sys.exit(main())
