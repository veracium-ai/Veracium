"""0055 round 10's closure: R10-01, the CI I9 checker (specs/evidence/0055/i9_from_ci.py, moved into the tree).

The reviewer's round 10 (R10-01): the checker that reads I9 from CI's own record accepted a lane with a measurement row
missing, a row duplicated, a row's sizes changed to [1, 2, 3] and its wall medians to [-1, -1, -1]. Its required set was
three pytest function names, not the measurement cases, and it checked only CPU minima and ratio consistency. Research's
stage 1 added: bind the JUnit by its own key in the manifest (it was matched as a substring of the whole files map),
bind the case set to the PIN (shown by a control against a pin whose set differs), and make every refusal
reason-specific.

These tests build a lane from the tree's own definition (the same file the checker reads) and change one thing at a time,
re-binding the changed JUnit in the manifest as CI's ci_run.py does, so the change alone decides. Each damaged lane must be
refused with EXACTLY its expected reason, never merely a non-zero exit.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import io
import json
import pathlib
import tarfile
import xml.etree.ElementTree as ET

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CHECKER = ROOT / "specs" / "evidence" / "0055" / "i9_from_ci.py"
SOURCE = (ROOT / "tests" / "test_0055_recogniser.py").read_text(encoding="utf-8")
PIN = "0" * 40


def _ci():
    spec = importlib.util.spec_from_file_location("r10_i9_from_ci", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _record(d: dict) -> dict:
    """A valid record under definition `d`: every case once, at the pin's sizes, linear (4x), on the named runner."""
    rows = []
    for name in d["cases"]:
        cpu = [0.0625, 0.25, 1.0]
        row = {"case": name, "sizes_bytes": list(d["sizes"]), "median_s": [0.07, 0.27, 1.05], "cpu_min_s": cpu,
               "ratio": 4.0, "ratio_256k_1m": 4.0, "rounds": 5}
        if d["label_cases"] is not None:
            row["ratio_limit"] = d["label_ratio_limit"] if name in d["label_cases"] else d["ratio_limit"]
        rows.append(row)
    r = {"named_runner": True, "ratio_limit": d["ratio_limit"], "floor_s": d["floor_s"], "ceiling_s": d["ceiling_s"],
         "cases": rows, "cpu_model": "test", "cpus": 4, "machine": "x86_64", "python": "3.14", "ci_shard": "1/5"}
    if d["label_cases"] is not None:
        r["label_cases"], r["label_ratio_limit"] = list(d["label_cases"]), d["label_ratio_limit"]
    return r


def _lane(tmp_path: pathlib.Path, d: dict, record: dict, *, tests=None, files_key="junit.xml", name="lane") -> pathlib.Path:
    lane = tmp_path / name
    lane.mkdir()
    suite = ET.Element("testsuite")
    props = ET.SubElement(suite, "properties")
    ET.SubElement(props, "property", name="veracium_0055_i9", value=json.dumps(record))
    for t in (d["tests"] if tests is None else tests):
        ET.SubElement(suite, "testcase", classname="tests.test_0055_recogniser", name=t)
    root = ET.Element("testsuites")
    root.append(suite)
    ET.ElementTree(root).write(lane / "junit.xml", encoding="utf-8", xml_declaration=True)
    h = hashlib.sha256((lane / "junit.xml").read_bytes()).hexdigest()
    files = {files_key: h} if files_key else {"junit.xml": "0" * 64, "notes": f"see {h}"}
    (lane / "manifest.json").write_text(json.dumps({"files": files, "github_sha": PIN, "head": PIN, "exit": 0,
                                                    "job_name": "pytest (py3.14, 1/5)"}), encoding="utf-8")
    return lane


def _reasons(problems: list) -> set:
    return {p.split(":", 1)[0] for p in problems}


@pytest.fixture(scope="module")
def C():
    return _ci()


@pytest.fixture(scope="module")
def D(C):
    return C.definition(SOURCE)


def test_the_definition_is_the_trees_own(C, D):
    """The checker reads the pin's own file by its syntax tree (never importing it): the 18 named inputs, the sizes, the
    limits and the test_i9_ functions."""
    assert D["cases"] and len(D["cases"]) == len(set(D["cases"])) == 18
    assert D["sizes"] == [256 * 1024, 1024 * 1024, 4 * 1024 * 1024]
    assert (D["ratio_limit"], D["floor_s"], D["ceiling_s"], D["label_ratio_limit"]) == (6.0, 0.2, 2.0, 10.0)
    assert D["label_cases"] == ["label_repeated", "label_no_value"]
    assert "test_i9_the_recogniser_is_linear_on_the_named_inputs" in D["tests"]


def test_a_valid_lane_holds(tmp_path, C, D):
    probs, r, h, m = C.lane_problems(PIN, D, _lane(tmp_path, D, _record(D)))
    assert probs == [] and len(r["cases"]) == 18


def _first(r):
    return r["cases"][0]


DAMAGES = {
    # the reviewer's four (R10-01)
    "missing_case": (lambda r: r.__setitem__("cases", [c for c in r["cases"] if c["case"] != "label_repeated"]),
                     {"case-missing"}),
    "duplicate_case": (lambda r: r["cases"].append(copy.deepcopy(r["cases"][0])), {"case-duplicate"}),
    "wrong_sizes": (lambda r: _first(r).__setitem__("sizes_bytes", [1, 2, 3]), {"sizes"}),
    "negative_wall": (lambda r: _first(r).__setitem__("median_s", [-1, -1, -1]), {"median"}),
    # the rest of the row and the record, each its own reason
    "extra_case": (lambda r: r["cases"].append(dict(copy.deepcopy(r["cases"][0]), case="not_a_named_input")),
                   {"case-extra"}),
    "two_walls": (lambda r: _first(r).__setitem__("median_s", [0.07, 0.27]), {"median"}),
    "cpu_zero": (lambda r: _first(r).__setitem__("cpu_min_s", [0.0625, 0.0, 1.0]), {"cpu"}),
    "few_rounds": (lambda r: _first(r).__setitem__("rounds", 3), {"rounds"}),
    "ratio_contradicts": (lambda r: _first(r).__setitem__("ratio", 3.0), {"ratio-unsound"}),
    "small_ratio_contradicts": (lambda r: _first(r).__setitem__("ratio_256k_1m", 9.0), {"ratio-unsound"}),
    "case_limit_raised": (lambda r: _first(r).__setitem__("ratio_limit", 10.0), {"case-limit"}),
    "floor_raised": (lambda r: r.__setitem__("floor_s", 5.0), {"constant"}),
    "ceiling_raised": (lambda r: r.__setitem__("ceiling_s", 9.0), {"constant"}),
    "label_cases_widened": (lambda r: r.__setitem__("label_cases", r["label_cases"] + ["bearer"]), {"constant"}),
    "not_named_runner": (lambda r: r.__setitem__("named_runner", False), {"not-named-runner"}),
    "over_its_limit": (lambda r: _first(r).update(cpu_min_s=[0.0625, 0.25, 2.0], ratio=8.0), {"over-limit"}),
    "over_the_ceiling": (lambda r: _first(r).__setitem__("median_s", [0.07, 2.5, 1.05]), {"over-ceiling"}),
}


@pytest.mark.parametrize("damage", sorted(DAMAGES))
def test_each_damaged_row_or_record_is_refused_for_its_own_reason(tmp_path, C, D, damage):
    change, want = DAMAGES[damage]
    r = _record(D)
    change(r)
    probs, *_ = C.lane_problems(PIN, D, _lane(tmp_path, D, r))
    assert _reasons(probs) == want, probs


def test_the_floor_and_the_ceiling_are_separate_refusals(tmp_path, C, D):
    r = _record(D)
    r["floor_s"] = 5.0
    floor, *_ = C.lane_problems(PIN, D, _lane(tmp_path, D, r, name="floor"))
    r = _record(D)
    r["ceiling_s"] = 9.0
    ceiling, *_ = C.lane_problems(PIN, D, _lane(tmp_path, D, r, name="ceiling"))
    assert floor == ["constant: the record's floor_s 5.0 is not the pin's 0.2"]
    assert ceiling == ["constant: the record's ceiling_s 9.0 is not the pin's 2.0"]


def test_a_non_finite_number_is_refused_by_the_reader(tmp_path, C, D):
    r = _record(D)
    r["cases"][0]["ratio"] = float("nan")                  # json.dumps writes it as the bare token NaN
    lane = _lane(tmp_path, D, r)
    prop = next(p for p in ET.parse(lane / "junit.xml").getroot().iter("property") if p.get("name") == "veracium_0055_i9")
    assert '"ratio": NaN' in prop.get("value")             # the forged record really carries it (the anchor holds)
    probs, *_ = C.lane_problems(PIN, D, lane)
    assert _reasons(probs) == {"record-invalid"}, probs


def test_the_junit_is_bound_by_its_own_key_not_as_a_substring(tmp_path, C, D):
    """Research's stage 1: `h in json.dumps(m["files"])` held when the digest sat under any key or inside any value."""
    moved, *_ = C.lane_problems(PIN, D, _lane(tmp_path, D, _record(D), files_key="other.xml", name="moved"))
    inside, *_ = C.lane_problems(PIN, D, _lane(tmp_path, D, _record(D), files_key=None, name="inside"))
    assert _reasons(moved) == {"junit-not-bound"} and _reasons(inside) == {"junit-not-bound"}


def test_the_case_set_is_bound_to_the_pin(tmp_path, C, D):
    """A lane against a pin whose case set differs by one name is refused (research's control: a lane-only edit cannot
    show the binding is to the pin). The other pin's file is the tree's with one named input renamed."""
    other = C.definition(SOURCE.replace('"prose":', '"prose_renamed":', 1))
    assert set(other["cases"]) ^ set(D["cases"]) == {"prose", "prose_renamed"}
    probs, *_ = C.lane_problems(PIN, other, _lane(tmp_path, D, _record(D)))
    assert _reasons(probs) == {"case-missing", "case-extra"}, probs


def test_a_missing_or_failed_i9_test_is_refused(tmp_path, C, D):
    probs, *_ = C.lane_problems(PIN, D, _lane(tmp_path, D, _record(D), tests=D["tests"][1:], name="missing"))
    assert _reasons(probs) == {"test-missing"}, probs


def test_the_manifest_must_name_the_pin_and_a_clean_exit(tmp_path, C, D):
    lane = _lane(tmp_path, D, _record(D))
    m = json.loads((lane / "manifest.json").read_text())
    m.update(head="1" * 40, exit=1)
    (lane / "manifest.json").write_text(json.dumps(m))
    probs, *_ = C.lane_problems(PIN, D, lane)
    assert _reasons(probs) == {"commit", "job-exit"}, probs


def test_a_single_limit_pin_is_read_under_its_own_versioned_rule(tmp_path, C):
    """A pin before v0.5.14 (the red lane 9db3ac4a's) has no per-case limit: its rows carry none and are held at the
    single ratio_limit; a per-case limit or label fields in such a record are refused."""
    old = SOURCE
    for name in ("I9_LABEL_RATIO", "I9_LABEL_CASES"):
        start = old.index(f"\n{name} = ")
        old = old[:start] + old[old.index("\n", start + 1):]
    d = C.definition(old)
    assert d["label_cases"] is None and d["label_ratio_limit"] is None
    r = _record(d)
    assert C.lane_problems(PIN, d, _lane(tmp_path, d, r, name="ok"))[0] == []
    r["cases"][0]["ratio_limit"] = 10.0
    probs, *_ = C.lane_problems(PIN, d, _lane(tmp_path, d, r, name="per_case"))
    assert _reasons(probs) == {"case-limit"}, probs


def _tarball(path: pathlib.Path, commit: str, text: str):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz", pax_headers={"comment": commit}, format=tarfile.PAX_FORMAT) as t:
        data = text.encode()
        info = tarfile.TarInfo("tests/test_0055_recogniser.py")
        info.size = len(data)
        t.addfile(info, io.BytesIO(data))


def _package(tmp_path, C, D):
    pkg = tmp_path / "pkg"
    here = pkg / "build" / "i9-named-runner"
    here.mkdir(parents=True)
    (here / "i9_from_ci.py").write_bytes(CHECKER.read_bytes())
    _lane(here, D, _record(D), name="floor-3")
    return pkg, here


def test_the_two_argument_form_reads_the_definition_bound_to_the_pin(tmp_path, C, D):
    """The reviewer's interface, <pin> <lane>: the package's pinned-source tarball is used only when its git-archive
    commit is the pin; a tarball for another commit is not, nor is anything when no binding exists."""
    import subprocess
    import sys
    pkg, here = _package(tmp_path, C, D)
    run = lambda: subprocess.run([sys.executable, "-I", "-B", str(here / "i9_from_ci.py"), PIN, str(here / "floor-3")],
                                 capture_output=True, text=True, cwd=tmp_path)
    nothing = run()
    assert nothing.returncode == 2 and nothing.stdout.startswith("DEFINITION REFUSED"), nothing.stdout
    _tarball(pkg / "source" / "pinned-source.tar.gz", "1" * 40, SOURCE)
    other = run()
    assert other.returncode == 2 and other.stdout.startswith("DEFINITION REFUSED"), other.stdout
    _tarball(pkg / "source" / "pinned-source.tar.gz", PIN, SOURCE)
    bound = run()
    assert bound.returncode == 0 and f"pinned-source.tar.gz (commit {PIN})" in bound.stdout, bound.stdout


def test_a_definitions_file_beside_the_checker_serves_a_git_less_copy(tmp_path, C, D):
    import subprocess
    import sys
    pkg, here = _package(tmp_path, C, D)
    (here / "definitions").mkdir()
    (here / "definitions" / f"{PIN}-test_0055_recogniser.py").write_text(SOURCE, encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", "-B", str(here / "i9_from_ci.py"), PIN, str(here / "floor-3")],
                       capture_output=True, text=True, cwd=tmp_path)
    assert r.returncode == 0 and f"definitions/{PIN}-test_0055_recogniser.py" in r.stdout, r.stdout


def test_every_refusal_reason_is_declared(C):
    """A reason the checker emits is in REASONS, so a control can name it; the DAMAGES above cover most of them."""
    covered = set().union(*(w for _, w in DAMAGES.values()))
    assert covered <= set(C.REASONS)
    assert set(C.REASONS) - covered == {"junit-not-bound", "commit", "job-exit", "record-count", "record-invalid",
                                        "test-missing", "test-not-passed",
                                        "test-duplicate",      # round 11's R11-01: tests/test_0055_r11_closure.py
                                            "lane-unreadable"}     # m12-009: the same file
