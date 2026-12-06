"""The 0044 campaign's two-part pin (SDLC plan B3, 2026-12-06, on Quentin's "yes, start with the speed work"; design
agreed with research). specs/evidence/0044/campaign/classify_cells.py classifies each cell file CORE or WIDE from an
audited run; obligation_map.pin_parts pins the core part narrowly and the wide part on the whole of tests/; run_campaign
runs and merges one part beside the other. These cells hold the split honest:

  * THE BOUND (research): reads are observed on UNMUTATED runs, which is sound only while no src/ module reads under
    tests/; the census refuses any non-docstring string in src/veracium naming `tests` or a `tests/` path;
  * the stored classification describes this tree (classify_cells.problems() is empty), and a moved input is caught;
  * every core cell's observed reads and its static closure are inside the core pin; every wide group has a wide cell;
  * a one-part merge keeps the other part's rows, and refuses when the other part is absent or stale."""
import ast
import importlib.util
import json
import pathlib
import re

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
CAMPAIGN = ROOT / "specs" / "evidence" / "0044" / "campaign"


def _load(path, name):
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


CC = _load(CAMPAIGN / "classify_cells.py", "split_classify_cells")
OM = _load(ROOT / "specs" / "evidence" / "0044" / "obligation_map.py", "split_obligation_map")
RC = _load(CAMPAIGN / "run_campaign.py", "split_run_campaign")
GROUPS = _load(CAMPAIGN / "defs.py", "split_defs").GROUPS


def census_tests_paths(source: str) -> list:
    """The census: non-docstring string constants naming `tests` or a path under tests/."""
    tree = ast.parse(source)
    docs = set()
    for n in ast.walk(tree):
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body:
            first = n.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                docs.add(id(first.value))
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs and (n.value == "tests" or re.search(r"(^|[^\w])tests[/\\]", n.value))]


def test_no_src_module_reads_under_tests():
    """Research's bound: a mutant changes which src branch runs, not which test files are read, only while src/ reads
    nothing under tests/."""
    hits = {str(f.relative_to(ROOT)): census_tests_paths(f.read_text(encoding="utf-8"))
            for f in sorted((ROOT / "src" / "veracium").rglob("*.py"))}
    assert not {k: v for k, v in hits.items() if v}


@pytest.mark.parametrize("planted", ['open("tests/fixtures/x.json")', 'ROOT / "tests"', "p = 'tests/test_x.py'"])
def test_the_census_refuses_a_planted_tests_path(planted):
    assert census_tests_paths(f'"""a docstring may say tests/x.py"""\n{planted}\n'), planted
    assert not census_tests_paths('"""only a docstring says tests/x.py"""\nx = "latest/value"\n')


def test_the_classification_is_current():
    assert CC.problems() == []


def test_a_moved_classification_input_is_caught(monkeypatch):
    doc = CC.load()
    monkeypatch.setattr(CC, "load", lambda: {**doc, "inputs_digest": "0" * 64})
    assert any("an input of the classification changed" in p for p in CC.problems())
    monkeypatch.setattr(CC, "load", lambda: {**doc, "inputs": doc["inputs"][1:]})
    assert any("input set changed" in p for p in CC.problems())


def test_core_cells_read_only_inside_the_core_pin_and_every_wide_group_has_a_wide_cell():
    doc = CC.load()
    parts = OM.pin_parts(GROUPS)
    core = set(parts["core"])
    wide_cells = {c for c, v in doc["cells"].items() if v["class"] == "wide"}
    core_groups, wide_groups = set(parts["groups"]["core"]), set(parts["groups"]["wide"])
    for label, cells, _m in GROUPS:
        if label in core_groups:
            for c in cells:
                if c in doc["cells"]:
                    assert set(doc["cells"][c]["reads"]) <= core, (label, c)
            assert set(c for c in cells if c.endswith(".py")) <= core, label
        else:
            assert label in wide_groups and set(cells) & wide_cells, label
    assert core_groups | wide_groups == {g[0] for g in GROUPS} and not core_groups & wide_groups
    assert {"pyproject.toml", "tests/conftest.py"} <= core and set(doc["collect_reads"]) <= core


def test_a_wide_cell_is_not_in_the_core_pin_unless_a_core_cell_depends_on_it():
    """B3's claim, by its name: an edit to a WIDE cell re-runs the wide part only. A wide cell file is in the core pin only
    when a core cell names it (its static closure) or was observed reading it; a non-cell file every worker collects
    is not enough (the unattributed sets named every cell file until 2026-12-06)."""
    doc = CC.load()
    core = set(OM.pin_parts(GROUPS)["core"])
    core_cells = [c for c, v in doc["cells"].items() if v["class"] == "core"]
    depended = set(OM.static_closure(core_cells)) | {x for c in core_cells for x in doc["cells"][c]["reads"]}
    wide_cells = {c for c, v in doc["cells"].items() if v["class"] == "wide"}
    assert wide_cells, "no wide cell to check"
    assert (core & wide_cells) <= depended, sorted((core & wide_cells) - depended)
    assert not set(doc["collect_reads"]) & set(doc["cells"])


def _shard(groups, pin, part, i=0, n=1):
    labels = [g for g in groups]
    plan = [list(range(len(labels)))]
    return {"pin_digest": pin, "part": part, "shard": f"{i}/{n}",
            "groups": [{"group": g, "seconds": 1.0, "control_before": {"exit": 0}, "control_after": {"exit": 0}}
                       for g in labels],
            "rows": [{"group": g, "mutant": f"m-{g}", "outcome": "KILLED", "kill_kind": "assertion"} for g in labels],
            "assignment": {"method": "modulo", "n": n, "all_groups": labels, "plan_digest": RC.plan_digest(labels, plan),
                           "planned": labels, "weights_digest": None, "unweighted": []}}


def test_a_one_part_merge_keeps_the_other_part(tmp_path):
    now = OM.pin_digests(GROUPS)
    out = tmp_path / "result.json"
    out.write_text(json.dumps({"pin_digest": {"core": "OLD", "wide": now["wide"]},
                               "groups": [{"group": "w1", "seconds": 2.0, "control_before": {"exit": 0},
                                           "control_after": {"exit": 0}},
                                          {"group": "c1", "seconds": 2.0, "control_before": {"exit": 0},
                                           "control_after": {"exit": 0}}],
                               "rows": [{"group": "w1", "mutant": "w", "outcome": "KILLED"},
                                        {"group": "c1", "mutant": "old", "outcome": "SURVIVED"}]}))
    s = tmp_path / "s0.json"
    s.write_text(json.dumps(_shard(["c1"], {"core": now["core"]}, "core")))
    assert RC.merge(out, [s]) == 0
    r = json.loads(out.read_text())
    assert r["pin_digest"] == {"core": now["core"], "wide": now["wide"]}
    assert sorted((x["group"], x["mutant"], x["outcome"]) for x in r["rows"]) == [("c1", "m-c1", "KILLED"),
                                                                                   ("w1", "w", "KILLED")]


@pytest.mark.parametrize("base_pin, reason", [("7700", "already holds the wide part"),
                                              ({"core": "OLD"}, "already holds the wide part"),
                                              ({"core": "OLD", "wide": "STALE"}, "the wide part is stale too")])
def test_a_one_part_merge_refuses_without_a_current_other_part(tmp_path, base_pin, reason):
    now = OM.pin_digests(GROUPS)
    out = tmp_path / "result.json"
    out.write_text(json.dumps({"pin_digest": base_pin, "groups": [], "rows": []}))
    s = tmp_path / "s0.json"
    s.write_text(json.dumps(_shard(["c1"], {"core": now["core"]}, "core")))
    with pytest.raises(AssertionError, match=reason):
        RC.merge(out, [s])


# ---- the audit plugin itself, on planted cells (research's read of 40ccf6d7) ---------------------------------------
PLANTED = {
    # research's planted control: parameters from a listing of tests/ at import (collection) time
    "test_planted_collect.py": ('import os\nimport pytest\n'
                                'FILES = sorted(f for f in os.listdir("tests") if f.endswith(".py"))\n'
                                '@pytest.mark.parametrize("name", FILES)\n'
                                'def test_each(name):\n    assert os.path.isfile(os.path.join("tests", name))\n'),
    # a listing at test time, through glob (its direct caller is glob, not importlib, so it counts)
    "test_planted_glob.py": 'import glob\ndef test_g():\n    assert glob.glob("tests/*.py")\n',
    # the control: imports a sibling tests/ module (import machinery lists the directory) and lists nothing itself
    "test_planted_import.py": ('import sys, pathlib\nsys.path.insert(0, str(pathlib.Path(__file__).parent))\n'
                               'import helper_mod\ndef test_i():\n    assert helper_mod.X == 1\n'),
    "helper_mod.py": "X = 1\n",
}


def _audit(tmp_path, cell):
    import os
    import subprocess
    import sys
    (tmp_path / "tests").mkdir(exist_ok=True)
    for name, text in PLANTED.items():
        (tmp_path / "tests" / name).write_text(text)
    out = tmp_path / "audit"
    out.mkdir(exist_ok=True)
    env = {**os.environ, "CELL_AUDIT_DIR": str(out), "PYTHONPATH": str(CAMPAIGN)}
    env.pop("PYTEST_XDIST_WORKER", None)
    r = subprocess.run([sys.executable, "-B", "-m", "pytest", "-q", "-p", "_cell_audit", "-p", "no:cacheprovider",
                        "-p", "no:randomly", "-p", "no:xdist", f"tests/{cell}"], cwd=tmp_path, env=env,
                       capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stdout[-1500:] + r.stderr[-1500:]
    return json.loads((out / "main.json").read_text()).get(f"tests/{cell}", {})


def test_the_audit_sees_a_cell_listing_tests_at_import():
    """Research's planted control: a module that lists tests/ to build its parameters is WIDE (its listing recorded)."""
    import tempfile
    rec = _audit(pathlib.Path(tempfile.mkdtemp()), "test_planted_collect.py")
    assert "tests" in rec.get("lists", []), rec


def test_the_audit_sees_a_glob_at_test_time():
    import tempfile
    rec = _audit(pathlib.Path(tempfile.mkdtemp()), "test_planted_glob.py")
    assert "tests" in rec.get("lists", []), rec


def test_the_audit_ignores_the_import_machinery_listing():
    """The control: an import resolves through FileFinder, which lists the directory; that is not the cell's listing."""
    import tempfile
    rec = _audit(pathlib.Path(tempfile.mkdtemp()), "test_planted_import.py")
    assert not rec.get("lists"), rec
