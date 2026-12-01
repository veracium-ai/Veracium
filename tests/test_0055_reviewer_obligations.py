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

import ast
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


# Round 8 (R8-02): the run is judged from a STRUCTURED record of the child's outcomes, never from pytest's printed
# text. The round-7 wrapper read three things from stdout (the `FAILED` lines, the final count line, and a
# ` - AssertionError` suffix that pytest truncates at an ordinary terminal width), so it failed on a correct run at
# COLUMNS=80. The child now loads this recording plugin (observation only: the reviewer's file runs unmodified), which
# writes each case's phase, outcome, exception TYPE (by class) and message to a JSON file. JUnit was the stage-1
# read's suggestion; pytest's JUnit records a failure's message but not its exception type, so a type read from JUnit
# would be text again.
_RECORDER = """import json, os
import pytest
_RECORDS = []
@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    rep = outcome.get_result()
    exc = call.excinfo.value if call.excinfo is not None else None
    _RECORDS.append({"node": item.nodeid, "when": call.when, "outcome": rep.outcome, "xfail": hasattr(rep, "wasxfail"),
                     "type": None if exc is None else type(exc).__module__ + "." + type(exc).__qualname__,
                     "message": None if exc is None else str(exc)[:4000]})
def pytest_sessionfinish(session):
    with open(os.environ["VERACIUM_REVIEWER_OUTCOMES"], "w", encoding="utf-8") as fh:
        json.dump(_RECORDS, fh)
"""


def reviewer_literal(source: str, pattern: str) -> str:
    """The string a reviewer file's program text assigns on its one line matching `pattern` (group 1). The program is
    an f-string inside the file, so the line's text is unescaped twice: once as the f-string writes it into the
    program, once as the program's own string literal. Refuses unless exactly one line matches."""
    found = re.findall(pattern, source, re.M)
    assert len(found) == 1, (pattern, len(found))
    return ast.literal_eval("'" + found[0].replace("\\\\", "\\") + "'")


def outcomes(records: list) -> dict:
    """{node: (status, type, message)} from the recorder's phases: `error` for a setup or teardown failure, `skipped`
    or `xfailed` where pytest said so, else the call's `passed` or `failed` (with its exception's type and message)."""
    out = {}
    for r in records:
        node, prior = r["node"], out.get(r["node"])
        if prior and prior[0] in ("error", "skipped", "xfailed"):
            continue
        if r["xfail"]:
            out[node] = ("xfailed", r["type"], r["message"])
        elif r["outcome"] == "skipped":
            out[node] = ("skipped", r["type"], r["message"])
        elif r["outcome"] == "failed" and r["when"] != "call":
            out[node] = ("error", r["type"], r["message"])
        elif r["when"] == "call":
            out[node] = (r["outcome"], r["type"], r["message"])
        elif node not in out:
            out[node] = ("setup-only", None, None)
    return out


def judge(work: pathlib.Path, entry: dict, env: dict, timeout: int = 900) -> list:
    """Run `entry["file"]` in `work` (a copy of its directory) and return every way the run differs from its record;
    an empty list accepts it. Recorded: `cases`, the number that must pass; `expected_failures`, each node that must
    FAIL in its call phase by `builtins.AssertionError`, and, where recorded, whose message starts with
    `message_prefix`. Nothing else may fail, error, skip or xfail. The verdict never reads the printed output."""
    plugin_dir = work.parent / (work.name + "-recorder")
    plugin_dir.mkdir()
    (plugin_dir / "veracium_reviewer_recorder.py").write_text(_RECORDER, encoding="utf-8")
    record = work.parent / (work.name + "-outcomes.json")
    env = {**env, "VERACIUM_REVIEWER_OUTCOMES": str(record),
           "PYTHONPATH": str(plugin_dir) + os.pathsep + env.get("PYTHONPATH", "")}
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "no:randomly", "-p", "no:cacheprovider",
                        "-p", "veracium_reviewer_recorder", entry["file"]],
                       cwd=work, env=env, capture_output=True, text=True, timeout=timeout)
    if not record.exists():
        return [f"no outcome record (exit {r.returncode}): {r.stderr[-600:]}"]
    got = outcomes(json.loads(record.read_text(encoding="utf-8")))
    expected = {node: (v if isinstance(v, dict) else {"reason": v}) for node, v in
                (entry.get("expected_failures") or {}).items()}
    problems = []
    for node, want in expected.items():
        status, typ, msg = got.get(node, ("absent", None, None))
        if status != "failed" or typ != "builtins.AssertionError":
            problems.append(f"{node}: expected an AssertionError failure, got {status} {typ}")
        elif "message_prefix" in want and not (msg or "").startswith(want["message_prefix"]):
            problems.append(f"{node}: failed by an assertion other than the recorded one: {(msg or '')[:160]!r}")
    others = {n: v for n, v in got.items() if n not in expected}
    for node, (status, typ, _msg) in sorted(others.items()):
        if status != "passed":
            problems.append(f"{node}: {status} {typ or ''}".rstrip())
    passed = sum(1 for v in others.values() if v[0] == "passed")
    if passed != entry["cases"]:
        problems.append(f"{passed} passed, recorded {entry['cases']}")
    if r.returncode != (1 if expected else 0):
        problems.append(f"exit {r.returncode}")
    return problems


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
    for node, want in (entry.get("expected_failures") or {}).items():
        edit = want.get("anchor_from_reviewer_file") if isinstance(want, dict) else None
        if edit:
            # the recorded REASON an expected failure fails: the reviewer's in-memory edit no longer applies here.
            # Both strings are read from the STORED reviewer file (research, 2026-12-01: never a typed copy).
            source = (HOME / round_ / entry["file"]).read_text(encoding="utf-8")
            tree = (pin / edit["path"]).read_text(encoding="utf-8")
            assert tree.count(reviewer_literal(source, edit["absent"])) == 0, (round_, node, "anchor present")
            assert tree.count(reviewer_literal(source, edit["present"])) == 1, (round_, node, "replacement absent")
    work = tmp_path / "reviewer"
    shutil.copytree(HOME / round_, work)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "VERACIUM_"))}
    env.update(REVIEW_PIN=str(pin), PYTHONPATH=str(pin / "src"), PYTHONDONTWRITEBYTECODE="1")
    assert judge(work, entry, env) == [], round_


# ==== R8-02's controls: the judgment at any width, and its refusals ===================================================

_LONG = "v" * 120
_EXPECTED = ("test_synthetic.py::test_an_expected_failure_whose_node_id_is_long_enough_for_pytest_to_truncate_its_"
             f"summary_line[{_LONG}]")
_EXPECTED_BODY = "    assert value == 'w'\n"
_PASSING_BODY = "    assert True\n"


def _synthetic(tmp_path, expected_body=_EXPECTED_BODY, passing_body=_PASSING_BODY, prelude=""):
    """A stand-in reviewer file: one case that must fail by its recorded assertion (with a node id long enough for
    pytest to truncate its summary line), and one case that must pass."""
    work = tmp_path / "reviewer"
    work.mkdir()
    (work / "test_synthetic.py").write_text(
        "import pytest\n" + prelude +
        f"@pytest.mark.parametrize('value', ['{_LONG}'], ids=['{_LONG}'])\n"     # an explicit id: kept whole by every pytest
        "def test_an_expected_failure_whose_node_id_is_long_enough_for_pytest_to_truncate_its_summary_line(value):\n"
        + expected_body +
        "def test_the_case_that_passes():\n" + passing_body)
    entry = {"file": "test_synthetic.py", "cases": 1,
             "expected_failures": {_EXPECTED: {"reason": "synthetic", "message_prefix": "assert 'vvvv"}}}
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "VERACIUM_"))}
    return work, entry, env


@pytest.mark.parametrize("columns", ["40", "80", "240"])
def test_the_judgment_does_not_depend_on_terminal_width(tmp_path, columns):
    """R8-02's reproduction, as a control: the same correct run is accepted at every width, including the ordinary
    one at which the round-7 wrapper's text read failed."""
    work, entry, env = _synthetic(tmp_path)
    assert judge(work, entry, {**env, "COLUMNS": columns}) == []


_ERRORING_FIXTURE = ("@pytest.fixture(autouse=True)\n"
                     "def broken(request):\n"
                     "    if 'expected_failure' in request.node.name:\n"
                     "        raise RuntimeError('setup')\n")
_FORGED = {
    # what is forged: (keyword edits to the synthetic file, the reason the judgment must give)
    "expected-raises-a-non-assertion": ({"expected_body": "    raise RuntimeError('not an assertion')\n"},
                                        "expected an AssertionError failure"),
    "expected-errors-in-setup": ({"prelude": _ERRORING_FIXTURE}, "expected an AssertionError failure"),
    "a-different-assertion": ({"expected_body": "    assert False, 'another'\n"},
                              "failed by an assertion other than the recorded one"),
    "an-extra-case-skips": ({"passing_body": "    pytest.skip('environment')\n"}, "skipped"),
    "an-extra-case-fails": ({"passing_body": "    assert 1 == 2\n"}, "failed"),
}


@pytest.mark.parametrize("forged", sorted(_FORGED))
def test_the_judgment_refuses_each_forged_run(tmp_path, forged):
    """Negative controls on a forged copy: the expected case failing by something other than an assertion, erroring
    in setup, or failing by an assertion other than the recorded one; and the other case skipping or failing. Each is
    refused, with that reason."""
    edits, reason = _FORGED[forged]
    work, entry, env = _synthetic(tmp_path, **edits)
    problems = judge(work, entry, env)
    assert any(reason in p for p in problems), (forged, problems)
