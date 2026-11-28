"""Strategy 3 of the 0055 rounds 1-6 review (2026-11-28): research's exception carrier sweep, in the gate.

`support_0055_carrier_sweep.py` (research's probe, ported under its four conditions; its header names them) runs in a
fresh `python -I` process that loads exactly its named modules, so the classes swept do not depend on what this pytest
process happens to have imported. Every exception class is built with a sentinel in every constructor argument,
writable attribute and note, raised, and put through `credentials.withheld_defect` (the rendered traceback of the object
returned) and `credentials.outward_text`. It shares nothing with the fix's own tables (strategy 9, independence).

The floors bound the sweep by its subject, so it cannot shrink silently: measured at ca6eaadd on CPython 3.14.7, 425
classes and 6,009 instances (research's run at b75620ed, in its own environment: 428 and 6,054). They sit a little
under the measured counts because the loaded class set varies with the interpreter and dependency versions.
"""
from __future__ import annotations

import json
import pathlib
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SWEEP = ROOT / "tests" / "support_0055_carrier_sweep.py"
MIN_CLASSES, MIN_INSTANCES = 400, 5600


def _sweep(*flags) -> dict:
    pytest.importorskip("mcp")      # the sweep loads the served server's modules (the pydantic-floor lane has none)
    r = subprocess.run([sys.executable, "-I", "-B", str(SWEEP), str(ROOT / "src"), *flags],
                       capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-2000:]
    return json.loads(r.stdout.strip().splitlines()[-1])


def test_no_exception_class_leaks_its_input_through_either_formatter():
    out = _sweep()
    assert out["failed_imports"] == [], out["failed_imports"]
    assert out["classes"] >= MIN_CLASSES and out["instances"] >= MIN_INSTANCES, (out["classes"], out["instances"])
    assert out["leaks"] == [], out["leaks"][:20]                  # [formatter, class, how the sentinel was placed]
    assert out["raises"] == [], out["raises"][:20]


def test_the_sweep_goes_red_when_the_formatters_echo_their_input():
    """The control: with both formatters replaced by ones that echo their input, the same sweep reports leaks."""
    out = _sweep("--plant-echo")
    assert out["classes"] >= MIN_CLASSES                          # reached: the same subject was swept
    assert len(out["leaks"]) > 1000, len(out["leaks"])
