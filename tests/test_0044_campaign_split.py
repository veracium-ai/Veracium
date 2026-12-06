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
