"""0055's branch-witness index (specs/evidence/0055/branch_witnesses.py; round 10, the reviewer's rounds-5/6 request,
carried on the owner's rulings). The index is derived from the inventories and the committed mutation table's own
run; these tests hold it current (its --check is in the gating suite) and prove its check refuses each planted
defect research's stage-1 read named: a missing row, an orphan row, a dead witness node, a mutant whose failed cells do
not include the node, a named mutant that fails none of the row's witnesses, a duplicate row, a blank scope limit.

Round 10 (R10-02): 22 return-census rows published `[name`-prefix selectors pytest cannot collect, and 15 sink rows a
bare `python -m pytest -q` that runs the whole suite. The plants below add each form the reviewer and research named:
a truncated prefix, a missing bracket, a renamed parameter, a command with no node argument, a command whose arguments
are not the row's witnesses, a command on a row with no witness, and a kill attributed to a node outside the row."""
from __future__ import annotations

import copy
import importlib.util
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _bw():
    spec = importlib.util.spec_from_file_location("bw_index", ROOT / "specs/evidence/0055/branch_witnesses.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def stored_and_fresh():
    B = _bw()
    ids = B.collect_ids()
    return B, B.load(B.OUT.read_text(encoding="utf-8")), B.derive(ids), ids


def test_the_branch_witness_index_is_current(stored_and_fresh):
    B, stored, fresh, ids = stored_and_fresh
    assert B.problems_of(stored, fresh, ids) == []


def test_every_published_command_collects_as_written(stored_and_fresh):
    """R10-02's own obligation, run the reviewer's way: each published command, split as a shell reads it, collects."""
    import shlex
    B, stored, _, _ = stored_and_fresh
    args = B.published_args(stored)
    r = B._pytest(["--collect-only", "-q", *args])
    assert r.returncode == 0, r.stdout[-1500:]
    for row in stored["rows"]:
        argv = shlex.split(row["command"]) if row["witnesses"] else []
        assert (argv[:4] == ["python", "-m", "pytest", "-q"] and argv[4:] == row["witnesses"]) if row["witnesses"] \
            else row["command"] == B.NO_COMMAND, row["key"]


def test_the_reviewers_22_rows_now_select_their_methods(stored_and_fresh):
    """The return-census `none` rows: each names its method's collected parametrizations exactly, never the mutation
    table's `[name` prefix (kept as `table_prefix`), and never a sibling method's (`forget` vs `forget_everything_*`)."""
    B, stored, _, ids = stored_and_fresh
    rows = [r for r in stored["rows"] if r["inventory"] == "return-census" and r.get("table_prefix")]
    assert len(rows) == 22
    for r in rows:
        assert r["witnesses"] and all(w in set(ids) for w in r["witnesses"]), r["key"]
        assert all(w.split("[", 1)[1].split("-", 1)[0] == r["key"] for w in r["witnesses"]), r["key"]


def test_a_kill_on_a_sibling_method_is_not_attributed(stored_and_fresh):
    """Research's stage-1 plant: the derivation attributes a kill only on one of the row's own collected ids."""
    B, _, _, ids = stored_and_fresh
    sibling = "tests/test_0055_r5_closure.py::test_a_none_return_carries_no_stored_shape[forget_everything_confirm-id]"
    rows = B._return_rows({sibling: ["R-PLANTED"]}, set(ids) | {sibling})
    forget = next(r for r in rows if r["key"] == "forget")
    assert forget["discriminating"] == [] and sibling not in forget["witnesses"]


def test_every_inventory_row_is_indexed_and_the_summary_counts_the_rows(stored_and_fresh):
    B, stored, _, _ = stored_and_fresh
    for inv in B.INVENTORIES:
        n = sum(r["inventory"] == inv for r in stored["rows"])
        assert n == stored["summary"][inv]["rows"] > 0, inv
    assert "sink-index 61 rows" in B.summary_line(stored)


def test_a_row_with_no_discriminating_mutant_says_so_and_names_its_scope(stored_and_fresh):
    _, stored, _, _ = stored_and_fresh
    for r in stored["rows"]:
        assert (r["result"] == "no discriminating mutant") == (not r["discriminating"]), r["key"]
        assert r["scope_limit"].strip(), r["key"]


def _none_row(rows, key):
    return next(r for r in rows if r["inventory"] == "return-census" and r["key"] == key)


def _set_witnesses(r, ws):
    import shlex
    r["witnesses"] = ws
    r["command"] = shlex.join(["python", "-m", "pytest", "-q", *ws])


def _truncated_prefix(d):
    _set_witnesses(_none_row(d["rows"], "answer"),
                   ["tests/test_0055_r5_closure.py::test_a_none_return_carries_no_stored_shape[answer"])


def _missing_bracket(d):
    _set_witnesses(_none_row(d["rows"], "answer"),
                   ["tests/test_0055_r5_closure.py::test_a_none_return_carries_no_stored_shape[answer-id"])


def _renamed_parameter(d):
    _set_witnesses(_none_row(d["rows"], "answer"),
                   ["tests/test_0055_r5_closure.py::test_a_none_return_carries_no_stored_shape[answer-identity]"])


def _no_node_argument(d):
    _none_row(d["rows"], "answer")["command"] = "python -m pytest -q"


def _command_not_witnesses(d):
    r = _none_row(d["rows"], "answer")
    r["command"] = r["command"].replace("[answer-id]", "[answer-relation]", 1)


def _command_on_no_witness_row(d):
    next(r for r in d["rows"] if not r["witnesses"])["command"] = "python -m pytest -q "


def _kill_outside_the_row(d):
    intro = _none_row(d["rows"], "introspect")
    _none_row(d["rows"], "answer")["discriminating"] = list(intro["discriminating"])


def _sink(rows, key_part):
    return next(r for r in rows if r["inventory"] == "sink-index" and key_part in r["key"])


def _missing(d):
    d["rows"].pop(0)


def _orphan(d):
    r = copy.deepcopy(d["rows"][0])
    r["key"] = "veracium.nowhere:no_such:print:1"
    d["rows"].append(r)


def _dead_node(d):
    r = _sink(d["rows"], "WithheldStderrHandler.emit")
    r["witnesses"][0] = r["witnesses"][0].replace("test_the_stdio_server", "test_no_such_function")


def _mutant_lacks_node(d):
    r = next(r for r in d["rows"] if r["discriminating"])
    r["discriminating"][0] = dict(r["discriminating"][0], node="tests/test_0055_r7_closure.py::test_not_a_failed_cell")


def _named_fails_nothing(d):
    r = _sink(d["rows"], "WithheldStderrHandler.emit")
    r["discriminating"] = [x for x in r["discriminating"] if x["mutant"] != "R7-01-log-arg-any"]


def _duplicate(d):
    d["rows"].append(copy.deepcopy(d["rows"][1]))


def _blank_scope(d):
    d["rows"][2]["scope_limit"] = "  "


PLANTS = [(_missing, "missing row: "), (_orphan, "orphan row (no such inventory row)"),
          (_dead_node, "dead witness node: "), (_mutant_lacks_node, "did not fail"),
          (_named_fails_nothing, "the named mutant R7-01-log-arg-any fails none of the row's witness nodes"),
          (_duplicate, "duplicate row: "), (_blank_scope, "a blank scope limit"),
          (_truncated_prefix, "dead witness node: "), (_missing_bracket, "dead witness node: "),
          (_renamed_parameter, "dead witness node: "), (_no_node_argument, "a command with no node argument"),
          (_command_not_witnesses, "a command whose arguments are not the row's witnesses"),
          (_command_on_no_witness_row, "a command on a row with no witness"),
          (_kill_outside_the_row, "is not one of the row's witness tests")]


@pytest.mark.parametrize("plant,expected", PLANTS, ids=[p.__name__.lstrip("_") for p, _ in PLANTS])
def test_the_check_refuses_each_planted_defect(stored_and_fresh, plant, expected):
    B, stored, fresh, ids = stored_and_fresh
    forged = copy.deepcopy(stored)
    plant(forged)
    probs = B.problems_of(forged, fresh, ids)
    assert any(expected in p for p in probs), (expected, probs)
