"""0055 round 9's RETURN (build review): R9-01 and R9-02, both evidence, with research's stage-1 additions (research
315dbf48).

R9-01: the stdio driver's nudge must never narrow what a content assertion reads. `_stdio` (tests/test_0055_r7_closure.py)
returns the RAW streams, every byte as read; a separate parsed view drops only the replies to nudges it actually
issued. The controls here drive the real driver against synthetic children (the child program is the only change),
as the reviewer's round-9 file does.

R9-02: see the label-evidence section below.
"""
from __future__ import annotations

import ast
import importlib.util
import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
TOKEN = "dev-round9-observation-value"


def _driver():
    spec = importlib.util.spec_from_file_location("r9c_driver", ROOT / "tests" / "test_0055_r7_closure.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _child(body: str) -> str:
    return "import sys, json, time\n" + body


def _reply(i, result) -> str:
    return f"print(json.dumps({{'jsonrpc': '2.0', 'id': {i!r}, 'result': {result!r}}}), flush=True)\n"


# ==== R9-01: the raw streams =============================================================================================

def _nudge_child():
    """A child that answers only once a driver-issued nudge arrives: the value in that reply, then the terminal 999."""
    return _child(
        "for line in sys.stdin:\n"
        "    msg = json.loads(line)\n"
        "    if msg.get('method') == 'ping' and msg.get('id') != 999:\n"
        "        " + _reply("__ID__", {"text": TOKEN}).replace("'__ID__'", "msg['id']") +
        "        " + _reply(999, {"nudge_reached": True}) +
        "        break\n"
        "sys.stdin.read()\n")


def _unsolicited_child(reply_id):
    return _child("sys.stdin.readline()\n" + _reply(reply_id, {"text": TOKEN}) + "time.sleep(0.1)\n"
                  + _reply(999, {}) + "sys.stdin.read()\n")


# The CONTENT obligations come first and alone: what a no-sentinel assertion reads (`.stdout`) holds every byte the child
# wrote. Each fails BY ASSERTION under the superseded driver wherever it dropped a line, and the id-42 case is the control
# that passes under both. The parsed view's interface is tested separately below.

def test_a_value_in_a_real_nudge_reply_is_in_the_raw_stdout(tmp_path):
    m = _driver()
    m._NUDGE_AFTER_S = 0.05
    m.MCP = _nudge_child()
    run = m._stdio(tmp_path, [], wait_for=())
    assert run.returncode == 0
    assert any(json.loads(x).get("result", {}).get("nudge_reached") for x in run.stdout.splitlines()), \
        "the child never saw a nudge: the case did not reach its condition"
    assert TOKEN in run.stdout, "a real nudge reply's bytes are missing from the raw stdout"


@pytest.mark.parametrize("reply_id", [42, 100001, 100002, 2 ** 40], ids=["low", "nudge-range-first", "nudge-range-second", "huge"])
def test_an_unsolicited_reply_is_in_the_raw_stdout_whatever_its_id(tmp_path, reply_id):
    """No nudge is sent (the child answers at once). A reply under any id, the old filter's range included, is in the
    raw stdout. `low` (id 42) is the control: it was never filtered."""
    m = _driver()
    m.MCP = _unsolicited_child(reply_id)
    run = m._stdio(tmp_path, [], wait_for=())
    assert run.returncode == 0
    assert TOKEN in run.stdout, f"a reply under id {reply_id} is missing from the raw stdout"


def test_the_parsed_view_drops_exactly_the_replies_to_issued_nudges(tmp_path):
    """For id matching only: `.nudge_ids` records the nudges actually sent, and `.parsed` excludes exactly their replies;
    `.raw_line_count` counts every line, the excluded one included."""
    m = _driver()
    m._NUDGE_AFTER_S = 0.05
    m.MCP = _nudge_child()
    run = m._stdio(tmp_path, [], wait_for=())
    assert run.nudge_ids, "no nudge was issued"
    nudge_replies = [x for x in run.stdout.splitlines() if json.loads(x).get("id") in run.nudge_ids]
    assert len(nudge_replies) == 1 and TOKEN in nudge_replies[0]
    assert not any(isinstance(p, dict) and p.get("id") in run.nudge_ids for p in run.parsed)
    assert any(isinstance(p, dict) and p.get("result", {}).get("nudge_reached") for p in run.parsed)
    assert run.raw_line_count == len(run.parsed) + 1


@pytest.mark.parametrize("reply_id", [42, 100001, 2 ** 40], ids=["low", "nudge-range", "huge"])
def test_the_parsed_view_keeps_an_unsolicited_reply_whatever_its_id(tmp_path, reply_id):
    """With no nudge sent, nothing is excluded from `.parsed`: only issued ids are, never a numeric range."""
    m = _driver()
    m.MCP = _unsolicited_child(reply_id)
    run = m._stdio(tmp_path, [], wait_for=())
    assert run.nudge_ids == frozenset()
    assert any(isinstance(p, dict) and p.get("id") == reply_id for p in run.parsed)


def test_a_final_unterminated_line_and_undecodable_bytes_are_kept(tmp_path):
    """Raw means bytes as read: a last line with no newline is kept, and a byte that is not UTF-8 survives decoding
    (surrogateescape) and is in `.stdout_bytes` exactly."""
    m = _driver()
    m.MCP = _child("sys.stdin.readline()\n" + _reply(999, {}) +
                   "sys.stdout.buffer.write(b'tail-\\xff-" + TOKEN + "'); sys.stdout.flush()\n"
                   "sys.stdin.read()\n")
    run = m._stdio(tmp_path, [], wait_for=())
    assert run.returncode == 0
    assert TOKEN in run.stdout, "the final unterminated line is missing from the raw stdout"
    assert run.stdout_bytes.endswith(b"tail-\xff-" + TOKEN.encode())
    assert run.stdout.encode("utf-8", "surrogateescape") == run.stdout_bytes


def test_a_child_that_prints_half_a_line_does_not_hold_the_driver(tmp_path):
    """The driver reads with os.read, never readline: a child that prints half a line and then waits for input is not
    a blocked read. The driver nudges, the child finishes the line and answers, and the run ends well inside 90 s."""
    import time
    m = _driver()
    m._NUDGE_AFTER_S = 0.2
    m.MCP = _child(
        "sys.stdin.readline(); sys.stdin.readline(); sys.stdin.readline()\n"
        "sys.stdout.write('{\"jsonrpc\": \"2.0\", \"id\": 7, '); sys.stdout.flush()\n"
        "sys.stdin.readline()\n"
        "sys.stdout.write('\"result\": {\"text\": \"" + TOKEN + "\"}}\\n'); sys.stdout.flush()\n"
        + _reply(999, {}) + "sys.stdin.read()\n")
    t = time.monotonic()
    run = m._stdio(tmp_path, [], wait_for=())
    assert time.monotonic() - t < 30
    assert run.returncode == 0 and run.nudge_ids and TOKEN in run.stdout
    assert any(isinstance(p, dict) and p.get("id") == 7 for p in run.parsed)


def test_the_driver_returns_raw_streams_by_construction():
    """The property, read from the driver's source: no line is skipped or filtered before `.stdout` is built, it reads
    with os.read, and the id filter is membership in the issued set, never a comparison with a number."""
    import ast
    import inspect
    tree = ast.parse(inspect.getsource(_driver()._stdio))
    calls = [ast.unparse(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)]
    assert not any(c.endswith(".readline") or c.endswith(".readlines") for c in calls), calls
    assert "os.read" in calls
    for node in ast.walk(tree):
        if isinstance(node, ast.Compare) and any(isinstance(o, (ast.Gt, ast.GtE)) for o in node.ops):
            text = ast.unparse(node)
            assert "_NUDGE_BASE" not in text and "id" not in text.lower(), f"a numeric id filter: {text}"


# ==== R9-02: the label-evidence record, checked down to its measurements =================================================
# Each forged record starts from the committed one and makes ONE change, keeping every identity field, then goes back
# through the checker's own reader (`load`), as the reviewer's file does. The untouched record is the control.

def _evidence():
    spec = importlib.util.spec_from_file_location("r9c_i9_label_evidence", ROOT / "specs/evidence/0055/i9_label_evidence.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _row(d, rec, case):
    return next(r for r in d[rec] if r["case"] == case)


def _nan(d):
    d["stride64"]["label_no_value"] = float("nan")


def _inf(d):
    d["stride64"]["label_no_value"] = float("inf")


def _contradict(d):
    for r in d["mutant_record"]:
        r["cpu_min_s"], r["ratio"] = [1.0, 4.0, 16.0], 4.0          # the reviewer's form: the summary is left as it was


def _drop_mutant_record(d):
    d.pop("mutant_record")


def _duplicate_row(d):
    d["mutant_record"].append(dict(_row(d, "mutant_record", "label_repeated")))


def _missing_row(d):
    d["mutant_record"] = [r for r in d["mutant_record"] if r["case"] != "label_repeated"]


def _sizes(d):
    _row(d, "mutant_record", "label_no_value")["sizes_bytes"] = [1, 2, 3]


def _nonfinite_cpu(d):
    _row(d, "mutant_record", "label_no_value")["cpu_min_s"][2] = float("inf")


def _summary_disagrees(d):
    d["stride64"]["label_repeated"] = round(d["stride64"]["label_repeated"] + 1.0, 2)


def _not_red_but_consistent(d):
    """The whole record says the mutant was linear: rows, ratio and summary agree, and none is over the limit."""
    for r in d["mutant_record"]:
        r["cpu_min_s"], r["ratio"] = [1.0, 4.0, 16.0], 4.0
        d["stride64"][r["case"]] = 4.0


def _row_disagrees(d):
    """Only one row's stored ratio contradicts its own CPU measurements; its summary figure still matches them."""
    _row(d, "product_record", "label_repeated")["ratio"] = round(_row(d, "product_record", "label_repeated")["ratio"] + 1.0, 2)


def _mutant_changed(d):
    d["inputs_sha256"]["mutant"] = "0" * 64


FORGED = [
    (_nan, "not a valid record: non-finite JSON number NaN"),
    (_inf, "not a valid record: non-finite JSON number Infinity"),
    (_contradict, "stride64 label_no_value: the summary"),
    (_drop_mutant_record, "mutant_record: absent or not a list"),
    (_duplicate_row, "mutant_record: 2 rows for label_repeated, not exactly one"),
    (_missing_row, "mutant_record: 0 rows for label_repeated, not exactly one"),
    (_sizes, "mutant_record label_no_value: sizes [1, 2, 3] are not the test's I9_SIZES"),
    (_nonfinite_cpu, "not a valid record: non-finite JSON number Infinity"),
    (_summary_disagrees, "stride64 label_repeated: the summary"),
    (_not_red_but_consistent, "not over the 10.0x limit (not RED)"),
    (_row_disagrees, "product_record label_repeated: the stored ratio"),
    (_mutant_changed, "stale"),
]


@pytest.mark.parametrize("forge,expected", FORGED, ids=[f.__name__.lstrip("_") for f, _ in FORGED])
def test_the_label_evidence_check_refuses_each_malformed_or_contradictory_record(forge, expected, tmp_path, monkeypatch):
    import copy
    E = _evidence()
    T = E._tests()
    text = E.OUT.read_text(encoding="utf-8")
    assert E.problems_of(E.load(text), T) == [], "the control: the committed record is current"
    forged = copy.deepcopy(E.load(text))
    forge(forged)
    out = tmp_path / E.OUT.name
    out.write_text(json.dumps(forged, allow_nan=True), encoding="utf-8")      # NaN/Infinity reach the reader as text
    monkeypatch.setattr(E, "OUT", out)
    probs = E.problems()
    assert any(expected in p for p in probs), (expected, probs)


def test_write_refuses_a_record_its_check_refuses(monkeypatch, tmp_path, capsys):
    """--write measures, reads the record back through the same reader and check, and writes nothing it would refuse."""
    E = _evidence()
    good = E.load(E.OUT.read_text(encoding="utf-8"))
    bad = json.loads(json.dumps(good))
    _contradict(bad)
    monkeypatch.setattr(E, "measure", lambda T: bad)
    target = tmp_path / E.OUT.name
    target.write_text("untouched", encoding="utf-8")
    monkeypatch.setattr(E, "OUT", target)
    assert E.main(["x", "--write"]) == 1
    assert target.read_text(encoding="utf-8") == "untouched"
    assert "not written" in capsys.readouterr().out


# ==== R9-01, research's sweep: every capture -> assertion transform in the 0055 tests ====================================
# Research's stage-1 read: R9-01 was the second transform between a capture and its assertion (after R8-02's printed
# summary). So every function in tests/test_0055_*.py and the stored reviewer files that captures a child's output and
# TRANSFORMS that output (a filtered comprehension, a slice, a lossy or lossless decode, strip/replace, re.sub) is found by
# data flow from the capture, an assertion's own message excepted, and each site is declared with why the content
# assertion still reads the untransformed capture. A new site refuses until it is declared.

_CAPTURE_CALLS = {"run", "Popen", "check_output", "communicate", "getoutput"}
_STREAMS = {"stdout", "stderr", "stdout_bytes", "stderr_bytes", "out", "err"}


def _call_name(c):
    return c.func.attr if isinstance(c.func, ast.Attribute) else getattr(c.func, "id", "")


def _names(t):
    if isinstance(t, ast.Name):
        return {t.id}
    if isinstance(t, (ast.Tuple, ast.List)):
        return set().union(set(), *(_names(e) for e in t.elts))
    return set()


def transform_sites(path: str, text: str) -> list:
    tree, out = ast.parse(text), []
    for fn in [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]:
        tainted = set()

        def captured(e):
            for n in ast.walk(e):
                if isinstance(n, ast.Attribute) and n.attr in _STREAMS and not (
                        isinstance(n.value, ast.Name) and n.value.id in ("sys", "self")):
                    return True
                if isinstance(n, ast.Name) and n.id in tainted:
                    return True
                if isinstance(n, ast.Call) and (_call_name(n) in _CAPTURE_CALLS or (
                        _call_name(n) == "read" and isinstance(n.func, ast.Attribute)
                        and getattr(n.func.value, "id", "") == "os")):
                    return True
            return False
        for _ in range(3):
            for n in ast.walk(fn):
                if isinstance(n, ast.Assign) and captured(n.value):
                    for t in n.targets:
                        tainted |= _names(t)
                elif isinstance(n, (ast.For, ast.comprehension)) and captured(n.iter):
                    tainted |= _names(n.target)
        in_msg = {id(x) for a in ast.walk(fn) if isinstance(a, ast.Assert) and a.msg is not None for x in ast.walk(a.msg)}
        for n in ast.walk(fn):
            if id(n) in in_msg:
                continue
            kind = None
            if isinstance(n, (ast.ListComp, ast.GeneratorExp, ast.SetComp, ast.DictComp)) and any(
                    g.ifs and captured(g.iter) for g in n.generators):
                kind = "filtered-comprehension"
            elif isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice) and captured(n.value):
                kind = "slice"
            elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and captured(n.func.value):
                a = n.func.attr
                if a == "decode" and (len(n.args) > 1 or any(k.arg == "errors" for k in n.keywords)):
                    kind = "decode-errors"
                elif a in ("strip", "rstrip", "lstrip", "replace"):
                    kind = a
            elif isinstance(n, ast.Call) and _call_name(n) == "sub" and any(captured(x) for x in n.args[2:3]):
                kind = "re.sub"
            if kind:
                out.append((path, fn.name, kind, ast.unparse(n)))
    return out


_WHITESPACE_WITNESS = "only a non-emptiness witness; the sentinel check beside it reads the untransformed capture"
DECLARED = {
    # round 10's RETURN: the stored gate's R10-02 companion reads pytest's `--collect-only -q` listing, one node id per
    # line; the ids themselves are what it checks (each must be its key's own case), not an output's content
    ("tests/test_0055_reviewer_obligations.py", "test_the_reviewers_22_branch_index_rows_are_rows_whose_commands_collect",
     "strip", "line.strip()"): "parses pytest's collected-id listing; the ids are the subject, not a content capture",
    ("tests/test_0055_reviewer_obligations.py", "test_the_reviewers_22_branch_index_rows_are_rows_whose_commands_collect",
     "filtered-comprehension", "[line.strip() for line in r.stdout.splitlines() if '::' in line and (not line.startswith(' '))]"):
        "selects the node-id lines of pytest's collected-id listing; the ids are the subject, not a content capture",
    ("tests/test_0055_reviewer_obligations.py", "test_the_reviewers_22_branch_index_rows_are_rows_whose_commands_collect",
     "slice", "g[len(stem):]"): "reads a collected id's parameter part to match it to its key; the id is the subject",
    ("tests/test_0055_carrier_sweep.py", "_sweep", "strip", "r.stdout.strip()"):
        "parses the child's verdict line; the content checks run inside the child",
    ("tests/test_0055_r5_closure.py", "test_the_cli_recall_verb_prints_no_planted_shape", "strip", "out.out.strip()"):
        _WHITESPACE_WITNESS,
    ("tests/test_0055_r6_closure.py", "test_the_cli_defect_path_withholds_every_carrier", "strip", "err.strip()"):
        _WHITESPACE_WITNESS,
    ("tests/test_0055_r6_closure.py", "test_the_cli_refusal_prints_the_exact_str_of_a_reason_or_field", "strip",
     "err.strip()"): _WHITESPACE_WITNESS,
    ("tests/test_0055_r7_closure.py", "_stdio", "decode-errors", "err_b.decode('utf-8', 'surrogateescape')"):
        "lossless (surrogateescape round-trips every byte; test_a_final_unterminated_line_and_undecodable_bytes_are_kept)",
    ("tests/test_0055_r7_closure.py", "_stdio", "decode-errors", "out_b.decode('utf-8', 'surrogateescape')"):
        "lossless (surrogateescape round-trips every byte; test_a_final_unterminated_line_and_undecodable_bytes_are_kept)",
    ("tests/test_0055_r7_closure.py", "_stdio", "slice", "buf[scanned:end]"):
        "id scanning of complete lines only; the returned .stdout is every byte read",
    ("tests/test_0055_r8_closure.py", "test_a_setup_fault_at_either_entry_is_withheld", "filtered-comprehension",
     "[ln.split()[1:] for ln in out if ln.startswith('HOOKS ')]"):
        "parses the hook-state report; the no-value assertion reads raw run.stdout and run.stderr",
    ("tests/test_0055_r8_closure.py", "test_a_setup_fault_at_either_entry_is_withheld", "slice", "ln.split()[1:]"):
        "parses the hook-state report; the no-value assertion reads raw run.stdout and run.stderr",
    ("tests/test_0055_r8_closure.py", "test_the_setup_fault_harness_installs_every_hook_without_a_fault",
     "filtered-comprehension",
     "[ln.split() for ln in run.stdout.splitlines() if ln.startswith(('NO-FAULT ', 'HOOKS '))]"):
        "the no-fault control parses its state report; it asserts no content",
    ("tests/test_0055_r8_closure.py", "test_the_setup_fault_harness_installs_every_hook_without_a_fault", "slice",
     "r[1:]"): "the no-fault control parses its state report; it asserts no content",
    ("tests/test_0055_r9_closure.py", "test_the_parsed_view_drops_exactly_the_replies_to_issued_nudges",
     "filtered-comprehension", "[x for x in run.stdout.splitlines() if json.loads(x).get('id') in run.nudge_ids]"):
        "id matching only; the content tests read raw run.stdout",
    ("tests/test_0055_reviewer_obligations.py", "judge", "slice", "r.stderr[-600:]"):
        "a diagnostic message when no outcome record exists; the judgment reads the recorded outcomes",
}


def _sweep_files():
    return (sorted((ROOT / "tests").glob("test_0055_*.py"))
            + sorted((ROOT / "specs/evidence/0055/reviewer-obligations").rglob("*.py")))


def test_every_capture_transform_in_the_0055_tests_is_declared_with_its_reason():
    found = {s: None for f in _sweep_files() for s in transform_sites(f.relative_to(ROOT).as_posix(), f.read_text())}
    assert set(found) == set(DECLARED), {"undeclared": sorted(set(found) - set(DECLARED)),
                                          "declared but gone": sorted(set(DECLARED) - set(found))}
    assert all(r.strip() for r in DECLARED.values())


PLANTS = {
    "filtered-comprehension": "lines = [x for x in r.stdout.splitlines() if 'id' not in x]",
    "slice": "lines = r.stdout[:200]",
    "decode-errors": "lines = r.stdout_bytes.decode('utf-8', 'ignore')",
    "strip": "lines = r.stdout.strip()",
    "replace": "lines = r.stdout.replace(S, '')",
    "re.sub": "lines = re.sub('x', '', r.stdout)",
}


@pytest.mark.parametrize("kind", sorted(PLANTS))
def test_the_transform_census_finds_each_planted_form(kind):
    """The census's controls: a capture helper planted with each transform is found, as that kind; and a planted
    filter before a no-sentinel assertion is refused by the declaration (it is not in DECLARED)."""
    src = ("import subprocess, re\n"
           "def helper(S):\n"
           "    r = subprocess.run(['x'], capture_output=True, text=True)\n"
           f"    {PLANTS[kind]}\n"
           "    assert S not in lines\n")
    sites = transform_sites("tests/test_0055_planted.py", src)
    assert [s[2] for s in sites] == [kind], sites
    assert not set(sites) & set(DECLARED)


def test_a_transform_inside_an_assertion_message_is_not_a_site():
    src = ("import subprocess\n"
           "def helper(S):\n"
           "    r = subprocess.run(['x'], capture_output=True, text=True)\n"
           "    assert S not in r.stdout, r.stderr[-300:]\n")
    assert transform_sites("tests/test_0055_planted.py", src) == []
