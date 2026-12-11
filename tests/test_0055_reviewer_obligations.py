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
import collections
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
    tests read the vectors there), and `.github/shifted_clock.py` (round 10's file loads the lane's controller), no
    repository metadata."""
    out = tmp_path_factory.mktemp("review-pin")
    for part in ("src", "tests", "specs/evidence/0055"):
        shutil.copytree(ROOT / part, out / part, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    (out / ".github").mkdir()
    shutil.copy2(ROOT / ".github" / "shifted_clock.py", out / ".github" / "shifted_clock.py")
    return out


def review_package(entry: dict, out: pathlib.Path) -> pathlib.Path:
    """The `REVIEW_PACKAGE` a reviewer file reads (round 10's: its I9 CI checker and one CI lane), assembled from the
    entry's `package` map: a `tree` file is THIS tree's (the checker under test), a `stored` file is the reviewer-era
    artifact kept beside the reviewer's file, byte for byte by its recorded digest."""
    for rel, src in entry["package"].items():
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        if "tree" in src:
            shutil.copy2(ROOT / src["tree"], dest)
        else:
            assert _sha256(HOME / src["stored"]) == src["sha256"], (rel, "the stored artifact is not its digest")
            shutil.copy2(HOME / src["stored"], dest)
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
    or `xfailed` where pytest said so, else the call's `passed` or `failed` (with its exception's type and message).
    A nonpassing status is never replaced by a later `passed`: a second call record for one node (a rerun) cannot erase
    a failed call, in either order (round 11's R11-01, the same shape as the I9 checker's testcase map)."""
    out = {}
    for r in records:
        node, prior = r["node"], out.get(r["node"])
        if prior and prior[0] in ("error", "skipped", "xfailed"):
            continue
        if prior and prior[0] == "failed" and r["when"] == "call" and r["outcome"] == "passed" and not r["xfail"]:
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


def repeated_phases(records: list) -> list:
    """Every (node, phase) the recorder saw more than once, as a refusal. One run of each case is the record: a rerun's
    later record never stands for an earlier one, whatever either outcome was (round 11's stage 2, research a427800a:
    outcomes() kept a `failed` only against a later `passed`, so a TypeError call then an AssertionError call read as
    the expected assertion, and failed then skipped read as the expected skip). The I9 checker and the lane refuse a
    repeated testcase the same way (v0.5.17)."""
    seen = collections.Counter((r["node"], r["when"]) for r in records)
    return [f"{node}: its {when} phase was recorded {n} times; one run of each case is the record"
            for (node, when), n in sorted(seen.items()) if n > 1]


def judge(work: pathlib.Path, entry: dict, env: dict, timeout: int = 900) -> list:
    """Run `entry["file"]` in `work` (a copy of its directory) and return every way the run differs from its record;
    an empty list accepts it. Recorded: `cases`, the number that must pass; `expected_failures`, each node that must
    FAIL in its call phase by `builtins.AssertionError`, and, where recorded, whose message starts with
    `message_prefix`; `expected_skips`, each node that must SKIP with a message starting with its `message_prefix`
    (round 10: the reviewer's R10-02 parameters are read from the defect's own shape, so the fixed tree gives pytest's
    empty-parameter-set skip). Nothing else may fail, error, skip or xfail. The verdict never reads the printed output."""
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
    records = json.loads(record.read_text(encoding="utf-8"))
    got = outcomes(records)
    expected = {node: (v if isinstance(v, dict) else {"reason": v}) for node, v in
                (entry.get("expected_failures") or {}).items()}
    problems = repeated_phases(records)
    for node, want in expected.items():
        status, typ, msg = got.get(node, ("absent", None, None))
        if status != "failed" or typ != "builtins.AssertionError":
            problems.append(f"{node}: expected an AssertionError failure, got {status} {typ}")
        elif "message_prefix" in want and not (msg or "").startswith(want["message_prefix"]):
            problems.append(f"{node}: failed by an assertion other than the recorded one: {(msg or '')[:160]!r}")
    skips = entry.get("expected_skips") or {}
    for node, want in skips.items():
        status, _typ, msg = got.get(node, ("absent", None, None))
        if status != "skipped" or not (msg or "").startswith(want["message_prefix"]):
            problems.append(f"{node}: expected a skip ({want['message_prefix']!r}), got {status} {(msg or '')[:120]!r}")
    others = {n: v for n, v in got.items() if n not in expected and n not in skips}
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
    if entry.get("needs_xdist"):
        # round 10's controller cases run the lane's phase 1 with `-n`: without pytest-xdist it exits 4 and those cases
        # fail for a reason the reviewer's file does not name. [dev] declares it; its absence is refused, never skipped.
        try:
            import xdist  # noqa: F401
        except ImportError:
            pytest.fail(f"{round_} needs pytest-xdist (the [dev] extra declares it); refusing to run it without")
    work = tmp_path / "reviewer"
    shutil.copytree(HOME / round_, work, ignore=shutil.ignore_patterns("package"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "VERACIUM_"))}
    env.update(REVIEW_PIN=str(pin), PYTHONPATH=str(pin / "src"), PYTHONDONTWRITEBYTECODE="1")
    if entry.get("package"):
        env["REVIEW_PACKAGE"] = str(review_package(entry, tmp_path / "package"))
    assert judge(work, entry, env) == [], round_



def _bw_index():
    import importlib.util
    spec = importlib.util.spec_from_file_location("gate_bw", ROOT / "specs/evidence/0055/branch_witnesses.py")
    B = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(B)
    return B, B.load(B.OUT.read_text(encoding="utf-8"))


def test_the_reviewers_22_branch_index_rows_are_rows_whose_commands_collect():
    """Round 10's R10-02 cases cannot pass after the fix (their parameters are read from the defect's own shape, so the
    fixed tree gives one empty-parameter-set skip: the entry's `expected_skips`). So the 22 keys the reviewer's
    independent.xml failed are held here instead. Research's stage-1 tightening: "collects" means it selects THAT key's
    own cases. Each key's published command, split as a shell reads it, is collected alone; it must collect at least one
    id, and every collected id must be `test_a_none_return_carries_no_stored_shape[<key>-...]`, so a command naming the
    whole function (which would exit 0) still fails."""
    import shlex
    keys = DIGESTS["files"]["round10"]["reviewer_failed_keys"]
    assert len(keys) == len(set(keys)) == 22
    B, doc = _bw_index()
    rows = {r["key"]: r for r in doc["rows"] if r["inventory"] == "return-census"}
    stem = "tests/test_0055_r5_closure.py::test_a_none_return_carries_no_stored_shape["
    for k in keys:
        assert k in rows and rows[k]["witnesses"], k
        argv = shlex.split(rows[k]["command"])
        assert argv[:4] == ["python", "-m", "pytest", "-q"] and argv[4:], k
        r = B._pytest(["--collect-only", "-q", *argv[4:]])
        got = [line.strip() for line in r.stdout.splitlines() if "::" in line and not line.startswith(" ")]
        assert r.returncode == 0 and got, (k, r.stdout[-600:])
        assert all(g.startswith(stem) and g[len(stem):].split("-", 1)[0] == k for g in got), (k, got)


def test_round_10s_expected_skip_stands_only_while_no_row_has_the_defect_shape():
    """Research's stage-1 tightening: the skip is tied to its CONDITION, not only its text. The reviewer's parameters are
    the rows whose witness carries a `[` with no closing `]`; the skip stands only while no row of the stored index has
    that shape, computed over EVERY inventory (their file reads only return-census rows, so such a row in another
    inventory would go unseen by it, not skipped)."""
    _, doc = _bw_index()
    shaped = [(r["inventory"], r["key"], w) for r in doc["rows"] for w in r["witnesses"] if "[" in w and not w.endswith("]")]
    assert shaped == [], shaped[:5]


def test_round_10s_record_with_another_skip_reason_is_refused(tmp_path, pin):
    """Research's stage-1 control on the REAL record: round 10's run, judged against its record with the expected skip's
    reason replaced, is refused (the allowance is that entry's, for that reason only). Round 10's file builds no
    served server (its cases run the I9 checker, a collection and the lane's controller), so it needs no `mcp`."""
    try:
        import xdist  # noqa: F401 - [dev] declares it; refused, never skipped (as the round-10 case above)
    except ImportError:
        pytest.fail("round 10's record needs pytest-xdist (the [dev] extra declares it)")
    import copy
    entry = copy.deepcopy(DIGESTS["files"]["round10"])
    (node,) = entry["expected_skips"]
    entry["expected_skips"][node]["message_prefix"] = "a different reason"
    work = tmp_path / "reviewer"
    shutil.copytree(HOME / "round10", work, ignore=shutil.ignore_patterns("package"))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTEST_", "VERACIUM_"))}
    env.update(REVIEW_PIN=str(pin), PYTHONPATH=str(pin / "src"), PYTHONDONTWRITEBYTECODE="1",
               REVIEW_PACKAGE=str(review_package(entry, tmp_path / "package")))
    problems = judge(work, entry, env)
    assert any(p.startswith(f"{node}: expected a skip ('a different reason'), got skipped") for p in problems), problems

# ==== R8-02's controls: the judgment at any width, and its refusals ===================================================

_LONG = "v" * 120
_EXPECTED = ("test_synthetic.py::test_an_expected_failure_whose_node_id_is_long_enough_for_pytest_to_truncate_its_"
             f"summary_line[{_LONG}]")
_EXPECTED_BODY = "    assert value == 'w'\n"
_PASSING_BODY = "    assert True\n"


def _synthetic(tmp_path, expected_body=_EXPECTED_BODY, passing_body=_PASSING_BODY, prelude="", skip_body=None,
               conftest=None):
    """A stand-in reviewer file: one case that must fail by its recorded assertion (with a node id long enough for
    pytest to truncate its summary line), and one case that must pass."""
    work = tmp_path / "reviewer"
    work.mkdir()
    (work / "test_synthetic.py").write_text(
        "import pytest\n" + prelude +
        f"@pytest.mark.parametrize('value', ['{_LONG}'], ids=['{_LONG}'])\n"     # an explicit id: kept whole by every pytest
        "def test_an_expected_failure_whose_node_id_is_long_enough_for_pytest_to_truncate_its_summary_line(value):\n"
        + expected_body +
        "def test_the_case_that_passes():\n" + passing_body
        + ("def test_the_case_that_skips():\n" + skip_body if skip_body is not None else ""))
    if conftest is not None:
        (work / "conftest.py").write_text(conftest)
    entry = {"file": "test_synthetic.py", "cases": 1,
             "expected_failures": {_EXPECTED: {"reason": "synthetic", "message_prefix": "assert 'vvvv"}}}
    if skip_body is not None:
        entry["expected_skips"] = {"test_synthetic.py::test_the_case_that_skips": {"message_prefix": "the recorded"}}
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
# A rerun, made real: ONE item's whole protocol runs twice, as a rerun plugin would, so the recorder sees two records
# for each of its phases. Nothing installed here reruns (stage 2: no rerun plugin), so the control supplies one. Only the
# case the control is about is rerun: while every item was, the always-passing case's own repeat gave the reason, and the
# control passed with its edit removed (m12-017).
def _rerun(function):
    return f"""import pytest
from _pytest.runner import runtestprotocol
@pytest.hookimpl(tryfirst=True)
def pytest_runtest_protocol(item, nextitem):
    if item.originalname != {function!r}:
        return None
    item.ihook.pytest_runtest_logstart(nodeid=item.nodeid, location=item.location)
    runtestprotocol(item, nextitem=None, log=True)
    runtestprotocol(item, nextitem=nextitem, log=True)
    item.ihook.pytest_runtest_logfinish(nodeid=item.nodeid, location=item.location)
    return True
"""


_EXPECTED_FN = _EXPECTED.split("::")[1].split("[")[0]
_SKIP_FN = "test_the_case_that_skips"
_FORGED = {
    # what is forged: (keyword edits to the synthetic file, the reason the judgment must give)
    "expected-raises-a-non-assertion": ({"expected_body": "    raise RuntimeError('not an assertion')\n"},
                                        "expected an AssertionError failure"),
    "expected-errors-in-setup": ({"prelude": _ERRORING_FIXTURE}, "expected an AssertionError failure"),
    "a-different-assertion": ({"expected_body": "    assert False, 'another'\n"},
                              "failed by an assertion other than the recorded one"),
    "an-extra-case-skips": ({"passing_body": "    pytest.skip('environment')\n"}, "skipped"),
    "an-extra-case-fails": ({"passing_body": "    assert 1 == 2\n"}, "failed"),
    # round 10's expected skip: only its node, only for its recorded reason
    "an-expected-skip-for-another-reason": ({"skip_body": "    pytest.skip('a different reason')\n"},
                                            "expected a skip ('the recorded'), got skipped"),
    "an-expected-skip-that-runs": ({"skip_body": "    assert True\n"}, "expected a skip ('the recorded'), got passed"),
    # round 11's stage 2: a case run twice (a rerun, made real by _rerun's protocol hook) is refused whatever its two
    # outcomes, in both orders: a crash then the expected assertion, the reverse, and a failure beside the expected skip
    "a-rerun-crash-then-the-assertion": ({"conftest": _rerun(_EXPECTED_FN), "prelude": "_N = [0]\n", "expected_body": (
        "    _N[0] += 1\n    if _N[0] == 1:\n        raise TypeError('the first run crashed')\n    assert value == 'w'\n")},
        "phase was recorded 2 times"),
    "a-rerun-the-assertion-then-a-crash": ({"conftest": _rerun(_EXPECTED_FN), "prelude": "_N = [0]\n", "expected_body": (
        "    _N[0] += 1\n    if _N[0] == 2:\n        raise TypeError('the second run crashed')\n    assert value == 'w'\n")},
        "phase was recorded 2 times"),
    "a-rerun-failed-then-skipped": ({"conftest": _rerun(_SKIP_FN), "prelude": "_S = [0]\n", "skip_body": (
        "    _S[0] += 1\n    assert _S[0] != 1, 'the first run failed'\n    pytest.skip('the recorded reason')\n")},
        "phase was recorded 2 times"),
    "a-rerun-skipped-then-failed": ({"conftest": _rerun(_SKIP_FN), "prelude": "_S = [0]\n", "skip_body": (
        "    _S[0] += 1\n    assert _S[0] != 2, 'the second run failed'\n    pytest.skip('the recorded reason')\n")},
        "phase was recorded 2 times"),
}


def test_an_expected_skip_with_its_recorded_reason_is_accepted(tmp_path):
    work, entry, env = _synthetic(tmp_path, skip_body=(
        "    pytest.skip('the recorded reason')\n"))   # a string the synthetic file holds: a mention, not a site
    assert judge(work, entry, env) == []


@pytest.mark.parametrize("forged", sorted(_FORGED))
def test_the_judgment_refuses_each_forged_run(tmp_path, forged):
    """Negative controls on a forged copy: the expected case failing by something other than an assertion, erroring
    in setup, or failing by an assertion other than the recorded one; and the other case skipping or failing. Each is
    refused, with that reason."""
    edits, reason = _FORGED[forged]
    work, entry, env = _synthetic(tmp_path, **edits)
    problems = judge(work, entry, env)
    assert any(reason in p for p in problems), (forged, problems)


@pytest.mark.parametrize("forged", sorted(n for n in _FORGED if n.startswith("a-rerun-")))
def test_a_rerun_control_takes_its_reason_from_the_case_it_is_about(tmp_path, monkeypatch, forged):
    """m12-017 and m12-013: the four controls above passed whatever the gate did with the expected case. Here the gate is
    broken for that case alone (its repeats are not reported), and the control's reason must be gone."""
    edits, reason = _FORGED[forged]
    target = f"test_synthetic.py::{_EXPECTED_FN if 'expected_body' in edits else _SKIP_FN}"
    work, entry, env = _synthetic(tmp_path, **edits)
    whole = repeated_phases
    monkeypatch.setitem(globals(), "repeated_phases", lambda records: [p for p in whole(records) if not p.startswith(target)])
    assert not any(reason in p for p in judge(work, entry, env))
