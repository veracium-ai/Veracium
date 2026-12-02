"""The shifted-clock lane's own logic (.github/shifted_clock.py; 0055 round 10, the owner's ruling "Carry both").

The lane is only evidence if its verdict is exact in both directions and its control can fail. These tests hold the
judgment, the control's negative, and the expected nodes' existence. The lane itself runs in
.github/workflows/shifted-clock.yml (weekly and on demand), with libfaketime pinned by version and sha256.
"""
from __future__ import annotations

import ast
import importlib.util
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _lane():
    spec = importlib.util.spec_from_file_location("shifted_clock_lane", ROOT / ".github" / "shifted_clock.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


A, B = "tests/test_x.py::test_a", "tests/test_x.py::test_b"


def test_the_verdict_is_green_only_when_the_failures_are_exactly_the_expected_ones():
    L = _lane()
    assert L.judge(set(), {})["green"]
    assert L.judge({A}, {A: "why"})["green"]


def test_an_unexpected_failure_turns_the_lane_red():
    L = _lane()
    v = L.judge({A, B}, {A: "why"})
    assert not v["green"] and v["unexpected"] == [B]


def test_an_expected_failure_that_passed_turns_the_lane_red():
    """Research's stage-1 mark: every declared expected failure must actually fail (a stale expectation is red)."""
    L = _lane()
    v = L.judge(set(), {A: "why"})
    assert not v["green"] and v["expected_but_passed"] == [A]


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
