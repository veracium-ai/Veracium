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


def _result(L, failures: dict, exits=(0, 0), cases=(5, 2)):
    """A SuiteResult as run_suite builds it: `failures` maps node -> failure text, all in phase 1."""
    f = {n: {"phase": 1, "text": t} for n, t in failures.items()}
    phases = [{"phase": 1, "exit": exits[0], "junit": True, "cases": cases[0], "failed": len(f)},
              {"phase": 2, "exit": exits[1], "junit": True, "cases": cases[1], "failed": 0}]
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
    assert L.judge(r, {}, {1: {"collected": 5, "errors": 0}, 2: {"collected": 2, "errors": 0}})["green"]
    v = L.judge(r, {}, {1: {"collected": 5, "errors": 0}, 2: {"collected": 3, "errors": 0}})
    assert v["process_problems"] == ["phase 2: 2 JUnit cases for 3 collected"]
    v = L.judge(r, {}, {1: {"collected": 5, "errors": 1}, 2: {"collected": 2, "errors": 0}})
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
