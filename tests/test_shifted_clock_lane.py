"""The shifted-clock lane's own logic (.github/shifted_clock.py; 0055 round 10, the owner's ruling "Carry both").

The lane is only evidence if its verdict is exact in both directions and its control can fail. These tests hold the
judgment, the control's negative, and the expected nodes' existence. The lane itself runs in
.github/workflows/shifted-clock.yml (weekly and on demand), with libfaketime pinned by version and sha256.

Round 10's R10-03: the verdict read only the JUnit files and discarded both pytest processes' exit statuses, so a child
that exited 3 after writing clean JUnit read GREEN. The judgment now needs run_suite's process record and refuses a
status outside 0/1, a missing or stale JUnit file, a status its JUnit contradicts, a collection the JUnit does not
account for, and an expected failure that does not name its overdue obligation as a token. The controls below run REAL
pytest children in a temporary two-phase tree (the reviewer's method), never a simulated result.
"""
from __future__ import annotations

import ast
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _lane():
    spec = importlib.util.spec_from_file_location("shifted_clock_lane", ROOT / ".github" / "shifted_clock.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A, B = "tests/test_x.py::test_a", "tests/test_x.py::test_b"
OB = "ea2e1ab"


def _result(L, failures: dict, exits=(0, 0), cases=(5, 2), out=None, digests=None):
    """A SuiteResult as run_suite builds it: `failures` maps node -> failure text, all in phase 1. With `out`, each
    phase's p<n>.xml is written there and its record carries that file's sha256 (or `digests[n]`, to plant a mismatch);
    without it, a well-formed stand-in digest."""
    import hashlib
    f = {n: {"phase": 1, "text": t} for n, t in failures.items()}
    sha = {}
    for n in (1, 2):
        if out is not None:
            (out / f"p{n}.xml").write_text(f"<testsuite name='phase {n}'/>\n")
            sha[n] = hashlib.sha256((out / f"p{n}.xml").read_bytes()).hexdigest()
        else:
            sha[n] = f"{n}" * 64
        sha[n] = (digests or {}).get(n, sha[n])
    phases = [{"phase": 1, "exit": exits[0], "junit": True, "junit_sha256": sha[1], "cases": cases[0],
               "failed": len(f), "duplicates": []},
              {"phase": 2, "exit": exits[1], "junit": True, "junit_sha256": sha[2], "cases": cases[1], "failed": 0,
               "duplicates": []}]
    return L.SuiteResult(f, phases)


def _exp(*nodes, obligations=(OB,)):
    return {n: {"why": "the deadline gate", "obligations": list(obligations)} for n in nodes}


def test_the_verdict_is_green_only_when_the_failures_are_exactly_the_expected_ones():
    L = _lane()
    assert L.judge(_result(L, {}), {})["green"]
    assert L.judge(_result(L, {A: f"AssertionError: {OB} due 2026-08-07"}, exits=(1, 0)), _exp(A))["green"]


def test_an_unexpected_failure_turns_the_lane_red():
    L = _lane()
    v = L.judge(_result(L, {A: f"{OB} due", B: "boom"}, exits=(1, 0)), _exp(A))
    assert not v["green"] and v["unexpected"] == [B]


def test_an_expected_failure_that_passed_turns_the_lane_red():
    """Research's stage-1 mark: every declared expected failure must actually fail (a stale expectation is red)."""
    L = _lane()
    v = L.judge(_result(L, {}), _exp(A))
    assert not v["green"] and v["expected_but_passed"] == [A]


def test_a_bare_set_without_the_process_record_is_refused():
    """R10-03: the verdict can never rest on JUnit alone. The old interface, a plain set, is refused by name."""
    L = _lane()
    v = L.judge(set(), {})
    assert not v["green"] and v["process_problems"] == [
        "no process record: the result is not run_suite's (its exit statuses are unknown)"]


@pytest.mark.parametrize("code,word", [(2, "interrupted"), (3, "internal error"), (4, "usage error"),
                                       (5, "no tests collected"), (-9, "not a pytest result")])
def test_every_status_outside_zero_and_one_is_refused(code, word):
    L = _lane()
    v = L.judge(_result(L, {}, exits=(0, code)), {})
    assert not v["green"] and v["process_problems"] == [f"phase 2 exited {code} ({word})"]


def test_a_status_its_junit_contradicts_is_refused():
    L = _lane()
    assert L.judge(_result(L, {}, exits=(1, 0)), {})["process_problems"] == [
        "phase 1 exited 1 with no failed case in its JUnit"]
    v = L.judge(_result(L, {A: f"{OB} due"}, exits=(0, 0)), _exp(A))
    assert v["process_problems"] == ["phase 1 exited 0 with 1 failed case(s) in its JUnit"] and not v["green"]


def test_an_expected_failure_for_another_cause_is_refused():
    """R10-03: `test_every_closure_evidence_command_actually_runs` can fail for reasons other than the deadline gate.
    Its node name alone must not authorise the failure: its text must name the overdue obligation."""
    L = _lane()
    v = L.judge(_result(L, {A: "AssertionError: 0041-P3: exit 2 (a different row broke)"}, exits=(1, 0)), _exp(A))
    assert not v["green"] and v["cause_problems"] == [
        f"{A}: its failure does not name the overdue obligation(s) ['{OB}']"]


def test_the_obligation_is_matched_as_a_token_never_inside_a_longer_hex():
    L = _lane()
    for text in (f"commit 0{OB}f is unrelated", f"{OB}9 due"):
        v = L.judge(_result(L, {A: text}, exits=(1, 0)), _exp(A))
        assert v["cause_problems"] and not v["green"], text
    assert L.judge(_result(L, {A: f"['{OB} due 2026-08-07 (deferred to 2026-12-15)']"}, exits=(1, 0)), _exp(A))["green"]


def test_an_expectation_without_an_obligation_identity_is_refused():
    L = _lane()
    v = L.judge(_result(L, {A: f"{OB} due"}, exits=(1, 0)), {A: "why"})
    assert not v["green"] and v["cause_problems"] == [f"{A}: expected with no obligation identity"]


def test_the_collection_must_be_the_junit_cases_with_no_errors():
    L = _lane()
    r = _result(L, {}, cases=(5, 2))
    assert L.judge(r, {}, {1: {"exit": 0, "collected": 5, "errors": 0}, 2: {"exit": 0, "collected": 2, "errors": 0}})["green"]
    v = L.judge(r, {}, {1: {"exit": 0, "collected": 5, "errors": 0}, 2: {"exit": 0, "collected": 3, "errors": 0}})
    assert v["process_problems"] == ["phase 2: 2 JUnit cases for 3 collected"]
    v = L.judge(r, {}, {1: {"exit": 0, "collected": 5, "errors": 1}, 2: {"exit": 0, "collected": 2, "errors": 0}})
    assert v["process_problems"][0].startswith("phase 1: its collection did not complete")


def test_only_an_overdue_obligation_is_expected_and_by_its_identity():
    """The derivation is constrained to the deadline gate's own wording for an overdue obligation; any other problem
    it reports is not a wall-clock read and is never expected."""
    L = _lane()
    assert L.OBLIGATION.match("ea2e1ab due 2026-08-07 (deferred to 2026-12-15) — no `## Retrospective` section").group(1) \
        == "ea2e1ab"
    assert L.OBLIGATION.match("deferral for ea2e1ab: needs a reason") is None


# ==== real pytest children in a temporary two-phase tree (the reviewer's method) =====================================

def _needs_xdist():
    """The lane's phase 1 runs `-n`. pytest-xdist is in the [dev] extra; its absence is REFUSED here, never skipped, so
    a thin environment cannot read as a green control (research's stage 1 on round 10)."""
    try:
        import xdist  # noqa: F401
    except ImportError:
        pytest.fail("pytest-xdist is required (the [dev] extra declares it): the lane's phase 1 runs -n")


def _tree(tmp_path, monkeypatch, L, *, exit_status=None, fail_first=False, broken_second=False):
    root = tmp_path / "tree"
    (root / "tests").mkdir(parents=True)
    out = tmp_path / "out"
    out.mkdir()
    (root / "tests/test_first.py").write_text("def test_first():\n    assert " + ("False" if fail_first else "True") + "\n")
    (root / "tests/test_second.py").write_text("def test_second():\n    assert True\n"
                                               + ("import no_such_module_anywhere\n" if broken_second else ""))
    if exit_status is not None:
        (root / "conftest.py").write_text(
            f"def pytest_sessionfinish(session, exitstatus):\n    session.exitstatus = {exit_status}\n")
    monkeypatch.setattr(L, "ROOT", root)
    monkeypatch.setattr(L, "seam_files", lambda: ["tests/test_second.py"])
    return root, out


@pytest.mark.parametrize("exit_status", [2, 3])
def test_a_real_child_exiting_unsuccessfully_with_clean_junit_is_refused(tmp_path, monkeypatch, exit_status):
    _needs_xdist()
    L = _lane()
    _, out = _tree(tmp_path, monkeypatch, L, exit_status=exit_status)
    r = L.run_suite("", "+30d", out, "1")
    assert [p["exit"] for p in r.phases] == [exit_status, exit_status] and not r.failures
    v = L.judge(r, {})
    assert not v["green"] and v["process_problems"][0].startswith(f"phase 1 exited {exit_status} ")


def test_a_real_clean_run_is_green_and_its_collection_reconciles(tmp_path, monkeypatch):
    _needs_xdist()
    L = _lane()
    _, out = _tree(tmp_path, monkeypatch, L)
    r = L.run_suite("", "+30d", out, "1")
    c = L.collect("", "+30d")
    assert [p["exit"] for p in r.phases] == [0, 0] and c == {1: {"exit": 0, "collected": 1, "errors": 0},
                                                             2: {"exit": 0, "collected": 1, "errors": 0}}
    assert L.judge(r, {}, c)["green"]


def test_a_stale_junit_is_never_read_as_this_runs(tmp_path, monkeypatch):
    """Research's stage-1 control: phase 1 exits 4 (a usage error: here, xdist's -n with an unknown worker count)
    while a p1.xml from an earlier, clean run sits in out/. The old file is removed first, so nothing is read."""
    _needs_xdist()
    L = _lane()
    _, out = _tree(tmp_path, monkeypatch, L)
    L.run_suite("", "+30d", out, "1")
    assert (out / "p1.xml").exists()
    r = L.run_suite("", "+30d", out, "not-a-number")
    assert r.phases[0]["exit"] == 4 and r.phases[0]["junit"] is False
    v = L.judge(r, {})
    assert not v["green"] and "phase 1 wrote no JUnit file" in v["process_problems"]


def test_a_collection_error_at_the_shift_is_refused(tmp_path, monkeypatch):
    _needs_xdist()
    L = _lane()
    _, out = _tree(tmp_path, monkeypatch, L, broken_second=True)
    c = L.collect("", "+30d")
    assert c[2]["errors"] == 1
    r = L.run_suite("", "+30d", out, "1")
    v = L.judge(r, {}, c)
    assert not v["green"] and any(p.startswith("phase 2: its collection did not complete") for p in v["process_problems"])


def test_a_real_failure_for_the_expected_cause_is_green_and_for_another_cause_red(tmp_path, monkeypatch):
    _needs_xdist()
    L = _lane()
    root, out = _tree(tmp_path, monkeypatch, L, fail_first=True)
    node = "tests/test_first.py::test_first"
    r = L.run_suite("", "+30d", out, "1")
    assert r.phases[0]["exit"] == 1 and set(r) == {node}
    assert not L.judge(r, _exp(node))["green"]          # `assert False` does not name the obligation
    (root / "tests/test_first.py").write_text(f"def test_first():\n    assert False, '{OB} due 2026-08-07'\n")
    r = L.run_suite("", "+30d", out, "1")
    assert L.judge(r, _exp(node))["green"]


OTHER = "0041-P3: deferral row malformed (no supersession fields)"


@pytest.mark.parametrize("overdue,other", [(False, False), (True, False), (False, True), (True, True)])
def test_a_deadline_problem_other_than_an_overdue_obligation_is_refused_in_every_cell(overdue, other):
    """Round 10's stage 2 (research, nit 1): judge never read `other_problems`, so with an overdue obligation AND
    another deadline-gate problem the expected nodes failed naming the obligation and the lane read GREEN. The whole
    overdue x other matrix: green only where no other problem is reported."""
    L = _lane()
    failures = {A: f"AssertionError: ['{OB} due 2026-08-07', '{OTHER}']"} if overdue or other else {}
    r = _result(L, failures, exits=(1 if failures else 0, 0))
    v = L.judge(r, _exp(A) if overdue else {}, None, [OTHER] if other else [])
    assert v["green"] is (not other), v
    if other:
        assert f"the deadline gate reports a problem that is not an overdue obligation: {OTHER}" in v["cause_problems"]


def _main_with(L, monkeypatch, tmp_path, other, digests=None):
    """main end to end with every child stubbed: what main hands judge is what is under test."""
    monkeypatch.setattr(L, "control", lambda lib, shift: {"passed": True, "got": {}, "wanted_today": None})
    monkeypatch.setattr(L, "planted_fixture", lambda lib, shift, out: {
        "passed": True, "passes_at_plus0": True, "fails_at_shift": True})
    problems = [f"{OB} due 2026-08-07"] + ([OTHER] if other else [])
    monkeypatch.setattr(L, "expected_failures", lambda lib, shift: {
        "deadline_problems": problems, "overdue_obligations": [OB], "other_problems": problems[1:],
        "expected": _exp(A)})
    monkeypatch.setattr(L, "collect", lambda lib, shift: {1: {"exit": 0, "collected": 5, "errors": 0},
                                                          2: {"exit": 0, "collected": 2, "errors": 0}})
    monkeypatch.setattr(L, "run_suite", lambda lib, shift, out, w: _result(
        L, {A: f"AssertionError: {problems}"}, exits=(1, 0), out=out, digests=digests))
    rc = L.main(["--libfaketime", "x", "--out", str(tmp_path)])
    return rc, __import__("json").loads((tmp_path / "verdict.json").read_text())


def test_main_hands_the_other_deadline_problems_to_the_judge(tmp_path, monkeypatch):
    L = _lane()
    rc, v = _main_with(L, monkeypatch, tmp_path, other=False)
    assert rc == 0 and v["green"] is True
    rc, v = _main_with(L, monkeypatch, tmp_path, other=True)
    assert rc == 1 and v["green"] is False and v["other_problems"] == [OTHER] and any(
        OTHER in c for c in v["cause_problems"])


@pytest.mark.parametrize("field,value", [(f, v) for f in ("exit", "junit", "cases", "failed")
                                         for v in (False, True, None, "0", 0.0, "missing")
                                         if not (f == "junit" and type(v) is bool)])   # a bool is junit's own type
def test_a_phase_record_whose_values_are_not_a_processs_is_refused(field, value):
    """Round 10's stage 2 (research, nit 2): `"exit": false` passed `!= 0`, since False == 0. Every status and count
    must be an int (never a bool), JUnit presence a bool, and a missing field is refused rather than raising."""
    L = _lane()
    good = {"exit": 0, "junit": True, "junit_sha256": "1" * 64, "cases": 5, "failed": 0, "duplicates": []}
    r = _result(L, {})
    rec = dict(r.phases[0])
    if value == "missing":
        del rec[field]
    else:
        rec[field] = value
    v = L.judge(L.SuiteResult({}, [rec, r.phases[1]]), {})
    assert not v["green"] and any(p.startswith("phase 1: its record's") for p in v["process_problems"]), v
    assert good == {k: r.phases[0][k] for k in good}


@pytest.mark.parametrize("field", ["exit", "collected", "errors"])
@pytest.mark.parametrize("value", [False, None, "0", 0.0, "missing", 2])
def test_a_collection_record_that_is_not_a_clean_collection_is_refused(field, value):
    L = _lane()
    r = _result(L, {}, cases=(5, 2))
    c = {1: {"exit": 0, "collected": 5, "errors": 0}, 2: {"exit": 0, "collected": 2, "errors": 0}}
    assert L.judge(r, {}, c)["green"]
    if value == "missing":
        del c[1][field]
    else:
        c[1][field] = value
    if (field, value) == ("collected", 2):
        want = "phase 1: 5 JUnit cases for 2 collected"
    else:
        want = "phase 1: its collection did not complete"
    v = L.judge(r, {}, c)
    assert not v["green"] and any(p.startswith(want) for p in v["process_problems"]), v


def test_a_failure_set_the_phase_records_do_not_account_for_is_refused():
    L = _lane()
    ok = _result(L, {A: f"{OB} due"}, exits=(1, 0))
    assert L.judge(ok, _exp(A))["green"]
    phases = [dict(p) for p in ok.phases]
    phases[0]["failed"] = 2                                          # the record claims a failure the set lacks
    v = L.judge(L.SuiteResult(ok.failures, phases), _exp(A))
    assert not v["green"] and any(p.startswith("the failure set") for p in v["process_problems"])
    stray = {A: {"phase": 3, "text": f"{OB} due"}}                    # a failure in no phase
    v = L.judge(L.SuiteResult(stray, [dict(p) for p in ok.phases]), _exp(A))
    assert not v["green"] and any(p.startswith("the failure set") for p in v["process_problems"])


def test_the_control_fails_when_the_shift_did_not_apply():
    """Without libfaketime the date is today's, so the control refuses: nothing after it would be evidence."""
    L = _lane()
    assert L.control("", "+30d")["passed"] is False


def test_the_planted_window_fixture_fails_to_prove_a_shift_when_none_applies(tmp_path):
    """Research's control: with no shift the planted fixture passes at +0 AND at the 'shift', so the control refuses."""
    L = _lane()
    r = L.planted_fixture("", "+30d", tmp_path)
    assert r["passes_at_plus0"] is True and r["fails_at_shift"] is False and r["passed"] is False


def test_the_expected_nodes_are_real_test_functions_of_the_deadline_gate():
    L = _lane()
    tree = ast.parse((ROOT / "tests" / "test_spec_gate.py").read_text(encoding="utf-8"))
    names = {n.name for n in tree.body if isinstance(n, ast.FunctionDef)}
    for node in L.DEADLINE_NODES:
        path, name = node.split("::")
        assert path == "tests/test_spec_gate.py" and name in names, node


def test_the_phase_two_files_are_the_seam_drivers():
    L = _lane()
    seam = L.seam_files()
    assert seam and all(f.startswith("tests/test_seam_model_") or "PYTEST_XDIST_WORKER" in (ROOT / f).read_text()
                        for f in seam)


def test_the_workflow_pins_libfaketime_by_version_and_sha256_and_runs_the_lane():
    wf = (ROOT / ".github" / "workflows" / "shifted-clock.yml").read_text(encoding="utf-8")
    assert 'LIBFAKETIME_VERSION: "0.9.10"' in wf
    assert 'LIBFAKETIME_SHA256: "729ad33b9c750a50d9c68e97b90499680a74afd1568d859c574c0fe56fe7947f"' in wf
    assert "sha256sum -c -" in wf and "python .github/shifted_clock.py" in wf
    for f in ("FAKE_PTHREAD", "FAKE_STAT", "FAKE_UTIME", "FAKE_SLEEP", "FAKE_TIMERS"):
        assert f in wf, f


# ==== round 12 (round 11's verdict, its standing request: "phase XML hashes with their swap control"; Quentin
# 2026-12-05, "Carry it"): verdict.json records each phase's JUnit sha256 as its judgment read it, and verify_run (and
# `--verify DIR`) re-reads the run directory against it. The controls run REAL pytest children, then damage the run.

def _real_run(tmp_path, monkeypatch, L):
    import json
    _needs_xdist()
    _, out = _tree(tmp_path, monkeypatch, L)
    r = L.run_suite("", "+30d", out, "1")
    v = L.judge(r, {}, L.collect("", "+30d"))
    assert v["green"] and all(_SHA.fullmatch(p["junit_sha256"]) for p in v["phases"]), v["phases"]
    (out / "verdict.json").write_text(json.dumps(v, indent=1, sort_keys=True) + "\n")
    return out


_SHA = __import__("re").compile(r"[0-9a-f]{64}")


def _cli_verify(L, out):
    import subprocess
    import sys
    r = subprocess.run([sys.executable, "-I", "-B", str(ROOT / ".github" / "shifted_clock.py"), "--verify", str(out)],
                       capture_output=True, text=True)
    return r.returncode, r.stdout


def test_a_real_run_is_bound_to_its_verdict_by_each_phases_sha256(tmp_path, monkeypatch):
    import hashlib
    import json
    L = _lane()
    out = _real_run(tmp_path, monkeypatch, L)
    v = json.loads((out / "verdict.json").read_text())
    for p in v["phases"]:
        assert p["junit_sha256"] == hashlib.sha256((out / f"p{p['phase']}.xml").read_bytes()).hexdigest()
    assert L.verify_run(out) == []
    rc, text = _cli_verify(L, out)
    assert rc == 0 and "SHIFTED-CLOCK VERIFY: OK" in text, text


def _damage(out, how):
    import json
    v = json.loads((out / "verdict.json").read_text())
    p1, p2 = out / "p1.xml", out / "p2.xml"
    if how == "p1-edited":
        p1.write_bytes(p1.read_bytes() + b"\n")
    elif how == "p2-removed":
        p2.unlink()
    elif how == "p1-unreadable":        # a directory in its place: an OSError other than a missing file, as root too
        p1.unlink()
        p1.mkdir()
    elif how == "phases-swapped":
        a, b = p1.read_bytes(), p2.read_bytes()
        p1.write_bytes(b)
        p2.write_bytes(a)
    elif how == "digest-of-the-other-phase":
        v["phases"][0]["junit_sha256"] = v["phases"][1]["junit_sha256"]
    elif how == "digest-not-lowercase-hex":
        v["phases"][0]["junit_sha256"] = v["phases"][0]["junit_sha256"].upper()
    elif how == "a-file-the-verdict-did-not-read":
        v["phases"][0]["junit"], v["phases"][0]["junit_sha256"] = False, None
    elif how == "no-phase-records":
        del v["phases"]
    # round 12's stage 1 (research 536a36a7): the verdict's phase SET, not only each record's file
    elif how == "phase-2-record-removed":
        del v["phases"][1]
    elif how == "phase-1-recorded-twice":
        v["phases"][1] = dict(v["phases"][0])
    elif how == "an-unnamed-p3":
        (out / "p3.xml").write_bytes(p1.read_bytes())
    elif how in ("phase-as-string", "phase-as-bool", "phase-as-float"):
        v["phases"][0]["phase"] = {"phase-as-string": "1", "phase-as-bool": True, "phase-as-float": 1.0}[how]
    if how != "duplicate-key":
        (out / "verdict.json").write_text(json.dumps(v, indent=1, sort_keys=True) + "\n")
    else:
        (out / "verdict.json").write_text('{"phases": [], "phases": []}\n')


SWAPS = {
    "p1-edited": "phase 1: p1.xml is not the file the verdict read",
    "p2-removed": "phase 2: p2.xml is missing",
    "p1-unreadable": "phase 1: p1.xml can't be read (IsADirectoryError)",
    "phases-swapped": "phase 1: p1.xml is not the file the verdict read",
    "digest-of-the-other-phase": "phase 1: p1.xml is not the file the verdict read",
    "digest-not-lowercase-hex": "phase 1: its record's ['junit_sha256'] are not a process's values",
    "a-file-the-verdict-did-not-read": "p1.xml is in the run directory, but no phase record of the verdict read it",
    "no-phase-records": "verdict.json has no phase records",
    "duplicate-key": "verdict.json is not readable strict JSON",
    "phase-2-record-removed": "phases [1], not exactly the int phases [1, 2]",
    "phase-1-recorded-twice": "phases [1, 1], not exactly the int phases [1, 2]",
    "an-unnamed-p3": "p3.xml is in the run directory, but no phase record of the verdict read it",
    "phase-as-string": "phases ['1', 2], not exactly the int phases [1, 2]",
    "phase-as-bool": "phases [True, 2], not exactly the int phases [1, 2]",
    "phase-as-float": "phases [1.0, 2], not exactly the int phases [1, 2]",
}


@pytest.mark.parametrize("how", sorted(SWAPS))
def test_a_run_whose_files_are_not_the_verdicts_is_refused(tmp_path, monkeypatch, how):
    """The swap control: a real run, then one file edited, removed or swapped, or the verdict's record of them changed.
    Each is refused for its own reason, by the function and by the CLI."""
    L = _lane()
    out = _real_run(tmp_path, monkeypatch, L)
    _damage(out, how)
    problems = L.verify_run(out)
    assert any(p.startswith(SWAPS[how]) for p in problems), problems
    rc, text = _cli_verify(L, out)
    assert rc == 1 and "SHIFTED-CLOCK VERIFY: REFUSED" in text and SWAPS[how] in text, text


@pytest.mark.parametrize("junit,digest", [(True, None), (True, "missing"), (True, "A" * 64), (True, "1" * 63),
                                          (True, "x" * 64), (True, 5), (True, True), (False, "1" * 64),
                                          (False, "missing"), (False, "")], ids=repr)
def test_a_phase_record_whose_junit_sha256_is_not_its_files_is_refused(junit, digest):
    """A JUnit file's record carries its sha256, 64 lowercase hex; a phase with no file carries null."""
    L = _lane()
    r = _result(L, {})
    rec = dict(r.phases[0], junit=junit)
    if digest == "missing":
        del rec["junit_sha256"]
    else:
        rec["junit_sha256"] = digest
    v = L.judge(L.SuiteResult({}, [rec, r.phases[1]]), {})
    assert not v["green"] and any(p.startswith("phase 1: its record's") and "junit_sha256" in p
                                  for p in v["process_problems"]), v["process_problems"]


def test_main_refuses_a_run_whose_files_are_not_its_verdicts(tmp_path, monkeypatch, capsys):
    """main re-reads its own run directory after writing the verdict: a green judgment over files that do not hash to
    the record is no result, and the verdict is rewritten to say so (not green, with its file_problems; round 12's
    stage 1 marked a green verdict beside a non-zero exit)."""
    L = _lane()
    rc, v = _main_with(L, monkeypatch, tmp_path, other=False)
    assert rc == 0 and v["green"] is True
    rc, v = _main_with(L, monkeypatch, tmp_path, other=False, digests={1: "f" * 64})
    assert rc == 1 and v["green"] is False and v["file_problems"][0].startswith("phase 1: p1.xml is not the file")
    assert "NOT THE VERDICT'S FILES: phase 1: p1.xml" in capsys.readouterr().out


@pytest.mark.parametrize("stage", ["control", "planted_fixture", "expected_failures", "collect", "run_suite", "judge", "verify_run"])
def test_an_earlier_runs_green_verdict_never_outlives_this_run(tmp_path, monkeypatch, stage):
    """Research's read of the round-12 fixes: in a reused directory a run stopped at any stage left the last run's green."""
    import json
    L = _lane()
    (tmp_path / "verdict.json").write_text(json.dumps({"green": True}) + "\n")

    def stopped(*_a, **_k):
        raise RuntimeError(stage)
    real, main = monkeypatch.setattr, L.main
    with monkeypatch.context() as mp:
        # _main_with stubs every child; the stage under test is stopped over its stub
        mp.setattr(L, "main", lambda argv: (real(L, stage, stopped), main(argv))[1])
        with pytest.raises(RuntimeError, match=stage):
            _main_with(L, monkeypatch, tmp_path, other=False)
    assert json.loads((tmp_path / "verdict.json").read_text())["green"] is False


@pytest.mark.parametrize("stop", [PermissionError("p1.xml"), KeyboardInterrupt()], ids=["an error", "an interrupt"])
def test_a_run_stopped_while_its_files_are_checked_leaves_no_green_verdict(tmp_path, monkeypatch, stop):
    """m12-007: main wrote a green verdict.json and then checked the files, so whatever stopped the check left green:true
    on disk beside a failed job. The verdict says not green until the check has ended."""
    import json
    L = _lane()

    def stopped(out):
        assert json.loads((out / "verdict.json").read_text())["green"] is False
        raise stop
    monkeypatch.setattr(L, "verify_run", stopped)
    with pytest.raises(type(stop)):
        _main_with(L, monkeypatch, tmp_path, other=False)
    v = json.loads((tmp_path / "verdict.json").read_text())
    assert v["green"] is False and v["file_problems"] == ["the run's files were not checked against this verdict"]


@pytest.mark.parametrize("ident", [True, 1.0, "1", None], ids=repr)
def test_a_phase_id_that_only_compares_equal_to_1_is_refused(ident):
    """[True, 2] == [1, 2] in Python: the phase set is the ints 1 and 2, each once, by type as well as value."""
    L = _lane()
    r = _result(L, {})
    phases = [dict(r.phases[0], phase=ident), r.phases[1]]
    v = L.judge(L.SuiteResult({}, phases), {})
    assert not v["green"] and any(p.startswith(f"phases [{ident!r}, 2], not exactly the int phases [1, 2]")
                                  for p in v["process_problems"]), v["process_problems"]


def test_run_suite_hashes_and_parses_the_same_bytes(tmp_path, monkeypatch):
    """Round 12's stage 1: the digest and the judgment read each phase's file ONCE. read_junit is handed the bytes, and
    those bytes hash to the record's junit_sha256, so the recorded identity is of what was judged by construction."""
    import hashlib
    _needs_xdist()
    L = _lane()
    _, out = _tree(tmp_path, monkeypatch, L)
    seen, real = [], L.read_junit
    monkeypatch.setattr(L, "read_junit", lambda src, phase: (seen.append((phase, src)), real(src, phase))[1])
    r = L.run_suite("", "+30d", out, "1")
    assert [ph for ph, _ in seen] == [1, 2] and all(isinstance(src, bytes) for _, src in seen), seen
    for (ph, src), rec in zip(seen, r.phases):
        assert rec["phase"] == ph and rec["junit_sha256"] == hashlib.sha256(src).hexdigest()
