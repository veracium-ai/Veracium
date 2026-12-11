"""0055 round 11's closure: R11-01 and R11-02, both in the CI I9 checker (specs/evidence/0055/i9_from_ci.py), and their
class wherever it lives (research's stage-1 read, bbf1ad90).

R11-01 (MEDIUM): the checker kept each I9 testcase's outcome in a dict keyed by its name, so a later clean duplicate
replaced an earlier failure and a lane carrying a failed I9 testcase read OK. R11-02 (LOW): `m.get("exit") != 0`
accepted JSON `false` and `0.0`, since Python compares both equal to 0.

The class, each held below by a damaged copy that must be refused for its OWN reason (never merely a non-zero exit):
  - every I9 testcase occurrence counts, keyed by its identity (classname, name): a repeated identity is refused
    (`test-duplicate`) and a nonpassing occurrence is reported (`test-not-passed`) in either order and for each of
    failure, error and skip;
  - the manifest's exit is the integer 0 (`job-exit`), never missing, null, a bool, a string or a float;
  - the record's constants, each row's sizes and each row's limit are the pin's values AS THE PIN WRITES THEM
    (research: sizes as floats and a per-row limit as a float were accepted);
  - a row's case is a string, else `record-invalid` (research: a list crashed the checker with a TypeError), and a
    record or manifest that is not a JSON object is refused the same way rather than raising;
  - the shifted-clock lane's `read_junit` had the same keyed-by-node shape (a second failure's text replaced the
    first's), and the stored gate's `outcomes()` read a failed call followed by a passed call as `passed`;
  - research's stage 2 (a427800a): `outcomes()` still let a later NONPASSING record stand for an earlier one (a crash
    then the expected assertion; a failure beside the expected skip), so the gate now refuses any repeated phase
    record outright (`repeated_phases`), as the checker and the lane refuse a repeated testcase.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import json
import pathlib
import re
import xml.etree.ElementTree as ET

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER = ROOT / "specs" / "evidence" / "0055" / "i9_from_ci.py"
SOURCE = (ROOT / "tests" / "test_0055_recogniser.py").read_text(encoding="utf-8")
PIN = "0" * 40
I9 = "tests.test_0055_recogniser"


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def C():
    return _load("r11_i9_from_ci", CHECKER)


@pytest.fixture(scope="module")
def D(C):
    return C.definition(SOURCE)


def _record(d: dict) -> dict:
    """A valid record under definition `d` (round 10's closure builds the same): every case once, linear (4x)."""
    rows = []
    for name in d["cases"]:
        row = {"case": name, "sizes_bytes": list(d["sizes"]), "median_s": [0.07, 0.27, 1.05],
               "cpu_min_s": [0.0625, 0.25, 1.0], "ratio": 4.0, "ratio_256k_1m": 4.0, "rounds": 5}
        if d["label_cases"] is not None:
            row["ratio_limit"] = d["label_ratio_limit"] if name in d["label_cases"] else d["ratio_limit"]
        rows.append(row)
    r = {"named_runner": True, "ratio_limit": d["ratio_limit"], "floor_s": d["floor_s"], "ceiling_s": d["ceiling_s"],
         "cases": rows, "cpu_model": "test", "cpus": 4, "machine": "x86_64", "python": "3.14", "ci_shard": "1/5"}
    if d["label_cases"] is not None:
        r["label_cases"], r["label_ratio_limit"] = list(d["label_cases"]), d["label_ratio_limit"]
    return r


def _lane(tmp_path, d, record, *, cases=None, manifest=None, value=None):
    """A lane CI would write: the JUnit (with the record as its testsuite property) bound in the manifest by its own
    key. `cases` is a list of (classname, name, child tag or None), in document order; `value` replaces the property's
    text verbatim (None keeps json.dumps(record)); `manifest` updates the manifest's fields AFTER binding."""
    lane = tmp_path / f"lane-{len(list(tmp_path.iterdir()))}"         # one test may build more than one lane
    lane.mkdir()
    suite = ET.Element("testsuite")
    props = ET.SubElement(suite, "properties")
    prop = ET.SubElement(props, "property", name="veracium_0055_i9")
    if value is not ...:
        prop.set("value", json.dumps(record) if value is None else value)
    for cls, name, tag in (cases if cases is not None else [(I9, t, None) for t in d["tests"]]):
        tc = ET.SubElement(suite, "testcase", classname=cls, name=name)
        if tag:
            ET.SubElement(tc, tag, message="planted").text = "planted"
    root = ET.Element("testsuites")
    root.append(suite)
    ET.ElementTree(root).write(lane / "junit.xml", encoding="utf-8", xml_declaration=True)
    m = {"files": {"junit.xml": hashlib.sha256((lane / "junit.xml").read_bytes()).hexdigest()},
         "github_sha": PIN, "head": PIN, "exit": 0, "job_name": "pytest (py3.14, 1/5)"}
    m.update(manifest or {})
    (lane / "manifest.json").write_text(json.dumps(m), encoding="utf-8")
    return lane


def _reasons(problems):
    return {p.split(":", 1)[0] for p in problems}


def _judged(C, D, lane):
    """lane_problems' reasons, and report() run on the same lane (it must never raise on what lane_problems refuses)."""
    probs, *_ = C.lane_problems(PIN, D, lane)
    C.report(PIN, D, lane)
    return _reasons(probs)


def test_the_valid_lane_holds(tmp_path, C, D):
    assert _judged(C, D, _lane(tmp_path, D, _record(D))) == set()


# ==== R11-01: every occurrence of an I9 testcase counts ==============================================================

@pytest.mark.parametrize("order", ["nonpassing_then_passed", "passed_then_nonpassing"])
@pytest.mark.parametrize("tag", ["failure", "error", "skipped"])
def test_a_repeated_i9_testcase_never_hides_a_nonpassing_occurrence(tmp_path, C, D, order, tag):
    """The reviewer's `failed_then_passed`, in both orders and for every nonpassing tag: refused as a duplicate AND as
    not passed, whichever occurrence comes last."""
    t = D["tests"][0]
    pair = [(I9, t, tag), (I9, t, None)] if order == "nonpassing_then_passed" else [(I9, t, None), (I9, t, tag)]
    cases = [(I9, n, None) for n in D["tests"][1:]] + pair
    assert _judged(C, D, _lane(tmp_path, D, _record(D), cases=cases)) == {"test-duplicate", "test-not-passed"}


def test_a_repeated_i9_testcase_is_refused_even_when_both_pass(tmp_path, C, D):
    cases = [(I9, n, None) for n in D["tests"]] + [(I9, D["tests"][0], None)]
    assert _judged(C, D, _lane(tmp_path, D, _record(D), cases=cases)) == {"test-duplicate"}


def test_a_single_nonpassing_i9_testcase_is_not_passed(tmp_path, C, D):
    cases = [(I9, n, "failure" if i == 0 else None) for i, n in enumerate(D["tests"])]
    assert _judged(C, D, _lane(tmp_path, D, _record(D), cases=cases)) == {"test-not-passed"}


def test_the_identity_is_classname_and_name(tmp_path, C, D):
    """Research's stage-1 item 3: the identity is (classname, name). A case of the same name in another module is not
    an I9 occurrence, so it neither repeats one nor stands for one."""
    cases = [(I9, n, None) for n in D["tests"]] + [("tests.test_other", D["tests"][0], "failure")]
    assert _judged(C, D, _lane(tmp_path, D, _record(D), cases=cases)) == set()
    missing = [(I9, n, None) for n in D["tests"][1:]] + [("tests.test_other", D["tests"][0], None)]
    assert _judged(C, D, _lane(tmp_path, D, _record(D), cases=missing)) == {"test-missing"}


# ==== R11-02 and its class: values as the pin writes them ============================================================

@pytest.mark.parametrize("exit_", [False, True, 0.0, "0", None, "missing", 1, -1, 2, [0], {"exit": 0}],
                         ids=lambda v: repr(v))
def test_the_manifest_exit_is_the_integer_zero(tmp_path, C, D, exit_):
    lane = _lane(tmp_path, D, _record(D), manifest={"exit": exit_})
    if exit_ == "missing":
        m = json.loads((lane / "manifest.json").read_text())
        del m["exit"]
        (lane / "manifest.json").write_text(json.dumps(m))
    assert _judged(C, D, lane) == {"job-exit"}


def _set(path, value):
    def apply(r):
        target = r
        for k in path[:-1]:
            target = target[k]
        target[path[-1]] = value(target[path[-1]]) if callable(value) else value
    return apply


TYPED = {
    # the record's constants, each the pin's float written as an int (6.0 -> 6) or as another type
    "ratio_limit-int": (_set(["ratio_limit"], int), {"constant"}),
    "floor_s-string": (_set(["floor_s"], str), {"constant"}),
    "ceiling_s-int": (_set(["ceiling_s"], int), {"constant"}),
    "label_ratio_limit-int": (_set(["label_ratio_limit"], int), {"constant"}),
    "label_cases-one-more": (_set(["label_cases"], lambda v: v + [v[0]]), {"constant"}),
    # each row's sizes and limit (research: floats were accepted)
    "sizes-floats": (_set(["cases", 0, "sizes_bytes"], lambda v: [float(x) for x in v]), {"sizes"}),
    "sizes-strings": (_set(["cases", 0, "sizes_bytes"], lambda v: [str(x) for x in v]), {"sizes"}),
    "sizes-nested": (_set(["cases", 0, "sizes_bytes"], lambda v: [v]), {"sizes"}),
    "row-limit-int": (_set(["cases", 0, "ratio_limit"], int), {"case-limit"}),
    "row-limit-bool": (_set(["cases", 0, "ratio_limit"], True), {"case-limit"}),
}


@pytest.mark.parametrize("damage", sorted(TYPED))
def test_a_value_not_written_as_the_pin_writes_it_is_refused(tmp_path, C, D, damage):
    fn, want = TYPED[damage]
    r = _record(D)
    fn(r)
    assert _judged(C, D, _lane(tmp_path, D, r)) == want


@pytest.mark.parametrize("case", [["label_repeated"], 7, None, {"case": "x"}, True], ids=repr)
def test_a_row_whose_case_is_not_a_string_is_record_invalid_and_never_raises(tmp_path, C, D, case):
    r = _record(D)
    r["cases"][0]["case"] = case
    assert _judged(C, D, _lane(tmp_path, D, r)) == {"record-invalid"}


@pytest.mark.parametrize("value", ['["a list"]', '"a string"', "7", "null", "", "{not json"], ids=repr)
def test_a_record_that_is_not_a_json_object_is_record_invalid(tmp_path, C, D, value):
    assert "record-invalid" in _judged(C, D, _lane(tmp_path, D, _record(D), value=value))


def test_a_property_with_no_value_is_record_invalid(tmp_path, C, D):
    assert "record-invalid" in _judged(C, D, _lane(tmp_path, D, _record(D), value=...))


@pytest.mark.parametrize("text", ["[1, 2]", "{not json", '{"exit": 0, "exit": 0}'], ids=repr)
def test_a_manifest_that_is_not_a_strict_json_object_is_record_invalid(tmp_path, C, D, text):
    lane = _lane(tmp_path, D, _record(D))
    (lane / "manifest.json").write_text(text)
    assert "record-invalid" in _judged(C, D, lane)


def _no_manifest(lane):
    (lane / "manifest.json").unlink()


def _no_junit(lane):
    (lane / "junit.xml").unlink()


def _rebound(lane, data):
    """The JUnit replaced by `data`, with the manifest bound to it: only the bytes' own fault is left."""
    (lane / "junit.xml").write_bytes(data)
    m = json.loads((lane / "manifest.json").read_text(encoding="utf-8"))
    m["files"]["junit.xml"] = hashlib.sha256(data).hexdigest()
    (lane / "manifest.json").write_text(json.dumps(m), encoding="utf-8")


UNREADABLE = {
    "no manifest": (_no_manifest, {"lane-unreadable", "junit-not-bound", "commit", "job-exit"}),
    "no junit": (_no_junit, {"lane-unreadable", "junit-not-bound"}),
    "neither": (lambda lane: (_no_manifest(lane), _no_junit(lane)), {"lane-unreadable", "junit-not-bound", "commit", "job-exit"}),
    "a junit cut short": (lambda lane: _rebound(lane, (lane / "junit.xml").read_bytes()[:-20]), {"lane-unreadable"}),
    "an empty junit": (lambda lane: _rebound(lane, b""), {"lane-unreadable"}),
    "a junit in an unknown encoding": (lambda lane: _rebound(lane, b"<?xml version='1.0' encoding='klingon'?><a/>"), {"lane-unreadable"}),
    "a manifest that is a directory": (lambda lane: (_no_manifest(lane), (lane / "manifest.json").mkdir()),
                                       {"lane-unreadable", "junit-not-bound", "commit", "job-exit"}),
}


@pytest.mark.parametrize("how", sorted(UNREADABLE))
def test_a_lane_whose_files_cannot_be_read_is_refused_by_name_and_the_next_one_is_reported(tmp_path, C, D, capsys, how):
    """m12-009 and m12-012: a missing manifest or a JUnit cut short raised, so the lane had no reason and the lanes after
    it no report. Each is a problem with its reason, and the valid lane after it is still read."""
    damage, want = UNREADABLE[how]
    bad, good = _lane(tmp_path, D, _record(D)), _lane(tmp_path, D, _record(D))
    damage(bad)
    assert _judged(C, D, bad) == want
    definition = tmp_path / "definition.py"
    definition.write_text(SOURCE, encoding="utf-8")
    assert C.main([PIN, str(definition), str(bad), str(good)]) == 1
    out = capsys.readouterr().out
    assert re.search(rf"^== {bad.name}:.*; FAIL$", out, re.M) and "PROBLEM lane-unreadable: " in out
    assert re.search(rf"^== {good.name}:.*; OK$", out, re.M), out


@pytest.mark.parametrize("where", ["the manifest", "the I9 record"])
def test_json_the_parser_gives_up_on_is_record_invalid(tmp_path, C, D, monkeypatch, where):
    """Research's read of the round-12 fixes: RecursionError isn't a ValueError, so a text nested too deep left the lane
    without a reason. How deep is too deep depends on the interpreter and the machine's stack, so the reader is made to
    give up on one marked text instead."""
    lane, real = _lane(tmp_path, D, _record(D), value='"deep"' if where == "the I9 record" else None), C.strict_loads
    if where == "the manifest":
        (lane / "manifest.json").write_text('"deep"', encoding="utf-8")

    def gives_up(text):
        if text == '"deep"':
            raise RecursionError("maximum recursion depth exceeded")
        return real(text)
    monkeypatch.setattr(C, "strict_loads", gives_up)
    problems, *_ = C.lane_problems(PIN, D, lane)
    assert any(p.startswith("record-invalid: ") and "recursion" in p for p in problems), problems


def test_the_junit_hashed_is_the_junit_parsed(tmp_path, C, D, monkeypatch):
    """m12-010 and m12-011: the file was read twice, once to hash it and once to parse it. It is read once."""
    lane, reads, real = _lane(tmp_path, D, _record(D)), [], pathlib.Path.read_bytes
    monkeypatch.setattr(pathlib.Path, "read_bytes", lambda self: (reads.append(self.name), real(self))[1])
    monkeypatch.setattr(C.ET, "parse", lambda *a, **k: pytest.fail("the JUnit was opened a second time"))
    assert C.lane_problems(PIN, D, lane)[0] == [] and reads == ["junit.xml"]


def test_every_reason_the_checker_prints_is_declared(C):
    assert "test-duplicate" in C.REASONS and len(C.REASONS) == len(set(C.REASONS))


# ==== the class elsewhere: the lane's read_junit, the stored gate's outcomes() =======================================

@pytest.fixture(scope="module")
def L():
    return _load("r11_shifted_clock", ROOT / ".github" / "shifted_clock.py")


NODE = "tests/test_x.py::test_a"
OB = "ea2e1ab"


def _junit(tmp_path, occurrences):
    """A phase's JUnit with `occurrences` of tests.test_x::test_a in order: each None (passed) or a failure text."""
    suite = ET.Element("testsuite")
    for text in occurrences:
        tc = ET.SubElement(suite, "testcase", classname="tests.test_x", name="test_a")
        if text is not None:
            ET.SubElement(tc, "failure", message=text).text = text
    ET.SubElement(suite, "testcase", classname="tests.test_x", name="test_b")
    path = tmp_path / "p1.xml"
    ET.ElementTree(suite).write(path, encoding="utf-8", xml_declaration=True)
    return path


def _phases(failures, cases, dups):
    return [{"phase": 1, "exit": 1 if failures else 0, "junit": True, "junit_sha256": "1" * 64, "cases": cases,
             "failed": len(failures), "duplicates": dups},
            {"phase": 2, "exit": 0, "junit": True, "junit_sha256": "2" * 64, "cases": 1, "failed": 0, "duplicates": []}]


@pytest.mark.parametrize("occurrences", [
    [f"{OB} due", None], [None, f"{OB} due"], ["another cause", f"{OB} due"], [f"{OB} due", "another cause"], [None, None]],
    ids=["failed-then-passed", "passed-then-failed", "other-cause-then-token", "token-then-other-cause", "passed-twice"])
def test_the_lane_refuses_a_repeated_node_in_its_junit(tmp_path, L, occurrences):
    """read_junit keyed failures by node, so a node's second failure replaced the first's text: an expected node that
    failed twice could pass the token check on one cause while the other carried another. Every repeat is returned and
    judge refuses it, whatever the outcomes."""
    failures, cases, dups = L.read_junit(_junit(tmp_path, occurrences), 1)
    assert cases == 3 and dups == [NODE]
    v = L.judge(L.SuiteResult(failures, _phases(failures, cases, dups)),
                {NODE: {"why": "the deadline gate", "obligations": [OB]}} if failures else {})
    assert not v["green"] and any("repeats test case(s)" in p for p in v["process_problems"]), v


def test_the_lane_keeps_the_first_failure_text_of_a_node(tmp_path, L):
    failures, _, _ = L.read_junit(_junit(tmp_path, ["first cause", "second cause"]), 1)
    assert failures[NODE]["text"].startswith("first cause")


def test_a_once_only_junit_reports_no_repeat_and_judges_green(tmp_path, L):
    failures, cases, dups = L.read_junit(_junit(tmp_path, [f"{OB} due"]), 1)
    assert dups == [] and cases == 2
    v = L.judge(L.SuiteResult(failures, _phases(failures, cases, dups)), {NODE: {"why": "x", "obligations": [OB]}})
    assert v["green"], v


@pytest.mark.parametrize("value", [None, "missing", "tests/x.py::t", [1], [None], True], ids=repr)
def test_a_phase_record_whose_duplicates_are_not_a_list_of_node_ids_is_refused(L, value):
    phases = _phases({}, 2, [])
    if value == "missing":
        del phases[0]["duplicates"]
    else:
        phases[0]["duplicates"] = value
    v = L.judge(L.SuiteResult({}, phases), {})
    assert not v["green"] and any(p.startswith("phase 1: its record's") and "duplicates" in p
                                  for p in v["process_problems"]), v


@pytest.fixture(scope="module")
def G():
    return _load("r11_reviewer_gate", ROOT / "tests" / "test_0055_reviewer_obligations.py")


def _call(outcome, when="call", xfail=False):
    return {"node": "t.py::a", "when": when, "outcome": outcome, "xfail": xfail,
            "type": None if outcome == "passed" else "builtins.AssertionError",
            "message": None if outcome == "passed" else "boom"}


@pytest.mark.parametrize("records,want", [
    ([_call("failed"), _call("passed")], "failed"),
    ([_call("passed"), _call("failed")], "failed"),
    ([_call("passed", "setup"), _call("failed"), _call("passed", "teardown"), _call("passed")], "failed"),
    ([_call("failed", "setup"), _call("passed")], "error"),
    ([_call("passed"), _call("passed")], "passed"),
], ids=["failed-then-passed", "passed-then-failed", "rerun-after-teardown", "setup-error-then-passed", "passed-twice"])
def test_the_gates_outcomes_never_let_a_later_pass_erase_a_failed_call(G, records, want):
    """Research's stage-1 item 4: outcomes() kept error, skipped and xfailed against a later record, but not failed."""
    assert G.outcomes(records)["t.py::a"][0] == want


# round 11's stage 2 (research a427800a): the gate refuses a repeated phase record whatever its outcomes, as the
# checker and the lane refuse a repeated testcase (v0.5.17's "the same rule")
@pytest.mark.parametrize("records", [
    [dict(_call("failed"), type="builtins.TypeError"), _call("failed")],
    [_call("failed"), dict(_call("failed"), type="builtins.TypeError")],
    [_call("failed"), _call("skipped")],
    [_call("skipped"), _call("failed")],
    [_call("failed"), _call("passed")],
    [_call("passed", "setup"), _call("passed", "setup"), _call("passed")],
], ids=["crash-then-assertion", "assertion-then-crash", "failed-then-skipped", "skipped-then-failed",
        "failed-then-passed", "setup-twice"])
def test_the_gate_refuses_any_repeated_phase_record(G, records):
    probs = G.repeated_phases(records)
    assert len(probs) == 1 and "recorded 2 times" in probs[0], probs


def test_one_record_per_phase_is_not_a_repeat(G):
    assert G.repeated_phases([_call("passed", "setup"), _call("failed"), _call("passed", "teardown")]) == []
