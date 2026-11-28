"""Strategy 10 of the 0055 rounds 1-6 review (research's addition, 2026-11-28): every obligations file an external
reviewer supplied stays in the gate permanently, BYTE FOR BYTE, run in its own environment through this wrapper and
never edited. Each file is a free regression oracle for its round's class.

The files live under `specs/evidence/0055/reviewer-obligations/` (outside `tests/`, so pytest never collects them
directly: each reads `REVIEW_PIN` at import). `DIGESTS.json` records each file's sha256 and the results archive it was
taken from. Here each is checked against its digest, then run, unmodified, by a separate pytest process from a copy of
its own directory, with `REVIEW_PIN` pointing at a git-less export of this tree (`src/`, `tests/` and `specs/evidence/0055/`, which
the 0055 tests read), and must pass
exactly the case count recorded for it.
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
    work = tmp_path / "reviewer"
    shutil.copytree(HOME / round_, work)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "VERACIUM_"))}
    env.update(REVIEW_PIN=str(pin), PYTHONDONTWRITEBYTECODE="1")
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:randomly", "-p", "no:cacheprovider",
                        entry["file"]], cwd=work, env=env, capture_output=True, text=True, timeout=900)
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:]
    assert r.returncode == 0, (round_, last, r.stdout[-2000:])
    m = re.fullmatch(r"(\d+) passed in [0-9.]+s(?: \(.*\))?", last)
    assert m and int(m.group(1)) == entry["cases"], (round_, last)                # reached: every recorded case ran
