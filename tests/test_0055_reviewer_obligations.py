"""Strategy 10 of the 0055 rounds 1-6 review (research's addition, 2026-11-28): every obligations file an external
reviewer supplied stays in the gate permanently, BYTE FOR BYTE, run in its own environment through this wrapper and
never edited. Each file is a free regression oracle for its round's class.

The files live under `specs/evidence/0055/reviewer-obligations/` (outside `tests/`, so pytest never collects them
directly: each reads `REVIEW_PIN` at import). `DIGESTS.json` records each file's sha256 and the results archive it was
taken from. Here each is checked against its digest, then run, unmodified, by a separate pytest process from a copy of
its own directory, with `REVIEW_PIN` pointing at a git-less export of this tree (`src/`, `tests/` and `specs/evidence/0055/`, which
the 0055 tests read), and must pass
exactly the case count recorded for it. `PYTHONPATH` is the export's `src/`, as each reviewer's README states, so a
file's own child processes import the exported tree. A case recorded under `expected_failures` must FAIL, by
assertion, with nothing else failing (round 7's R7-03 case applies the stage-2 mutant itself: its failure is the kill).
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
HOME = ROOT / "specs" / "evidence" / "0055" / "reviewer-obligations"
DIGESTS = json.loads((HOME / "DIGESTS.json").read_text(encoding="utf-8"))
ROUNDS = sorted(DIGESTS["files"])


def _sha256(p: pathlib.Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def test_every_reviewer_file_is_byte_for_byte_its_recorded_digest():
    """Never edited: each stored file hashes to the digest recorded from the reviewer's own results archive, and the
    directory holds no other test file (a new one is added with its digest, or it is not in the gate)."""
    seen = sorted(str(p.relative_to(HOME)) for p in HOME.rglob("*.py"))
    recorded = sorted(f for r in ROUNDS for f in DIGESTS["files"][r]["members"])
    assert seen == recorded, (seen, recorded)
    for r in ROUNDS:
        for rel, digest in DIGESTS["files"][r]["members"].items():
            assert _sha256(HOME / rel) == digest, (r, rel)


@pytest.fixture(scope="module")
def pin(tmp_path_factory):
    """A git-less export of this tree, as the reviewer ran it: `src/`, `tests/` and `specs/evidence/0055/` (the 0055
    tests read the vectors there), no repository metadata."""
    out = tmp_path_factory.mktemp("review-pin")
    for part in ("src", "tests", "specs/evidence/0055"):
        shutil.copytree(ROOT / part, out / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return out


@pytest.mark.parametrize("round_", ROUNDS)
def test_the_reviewer_file_passes_unmodified_in_its_own_environment(tmp_path, pin, round_):
    pytest.importorskip("mcp")      # every 0055 reviewer file builds the served server (the pydantic-floor lane has none)
    entry = DIGESTS["files"][round_]
    if "anthropic" in entry.get("requires", ()):
        # round 7's README: its startup cases construct the reference provider. CI's reviewer-files job installs the
        # extra and refuses this skip; elsewhere the round is skipped by name.
        if os.environ.get("VERACIUM_REVIEWER_EXTRAS_REQUIRED") == "1":
            import anthropic  # noqa: F401 - required in that job: an ImportError fails it
        pytest.importorskip("anthropic")
    assert set(entry.get("requires", ())) <= {"anthropic"}, entry.get("requires")
    work = tmp_path / "reviewer"
    shutil.copytree(HOME / round_, work)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "VERACIUM_"))}
    env.update(REVIEW_PIN=str(pin), PYTHONPATH=str(pin / "src"), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-rf", "-p", "no:randomly", "-p", "no:cacheprovider",
                        entry["file"]], cwd=work, env=env, capture_output=True, text=True, timeout=900)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:]
    expected = set(entry.get("expected_failures") or {})
    failed = {ln.split(" ", 1)[1].split(" - ", 1)[0] for ln in r.stdout.splitlines() if ln.startswith("FAILED ")}
    assert failed == expected, (round_, sorted(failed ^ expected), r.stdout[-2000:])
    assert r.returncode == (1 if expected else 0), (round_, last, r.stdout[-2000:])
    m = re.fullmatch(r"(?:(\d+) failed, )?(\d+) passed(?:, \d+ warnings?)? in [0-9.]+s(?: \(.*\))?", last)
    assert m and int(m.group(2)) == entry["cases"] and int(m.group(1) or 0) == len(expected), (round_, last)
    for node in expected:                                                         # each fails by its assertion
        assert re.search(rf"^FAILED {re.escape(node)} - AssertionError", r.stdout, re.M), (round_, node)
