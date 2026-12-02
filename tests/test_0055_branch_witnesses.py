"""0055's branch-witness index (specs/evidence/0055/branch_witnesses.py; round 10, the reviewer's rounds-5/6 request,
carried on the owner's rulings). The index is derived from the inventories and the committed mutation table's own
run; these tests hold it current (its --check is in the gating suite) and prove its check refuses each planted
defect research's stage-1 read named: a missing row, an orphan row, a dead witness node, a mutant whose failed cells do
not include the node, a named mutant that fails none of the row's witnesses, a duplicate row, a blank scope limit."""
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
    return B, B.load(B.OUT.read_text(encoding="utf-8")), B.derive()


def test_the_branch_witness_index_is_current(stored_and_fresh):
    B, stored, fresh = stored_and_fresh
    assert B.problems_of(stored, fresh) == []


def test_every_inventory_row_is_indexed_and_the_summary_counts_the_rows(stored_and_fresh):
    B, stored, _ = stored_and_fresh
    for inv in B.INVENTORIES:
        n = sum(r["inventory"] == inv for r in stored["rows"])
        assert n == stored["summary"][inv]["rows"] > 0, inv
    assert "sink-index 60 rows" in B.summary_line(stored)


def test_a_row_with_no_discriminating_mutant_says_so_and_names_its_scope(stored_and_fresh):
    _, stored, _ = stored_and_fresh
    for r in stored["rows"]:
        assert (r["result"] == "no discriminating mutant") == (not r["discriminating"]), r["key"]
        assert r["scope_limit"].strip(), r["key"]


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
          (_duplicate, "duplicate row: "), (_blank_scope, "a blank scope limit")]


@pytest.mark.parametrize("plant,expected", PLANTS, ids=[p.__name__.lstrip("_") for p, _ in PLANTS])
def test_the_check_refuses_each_planted_defect(stored_and_fresh, plant, expected):
    B, stored, fresh = stored_and_fresh
    forged = copy.deepcopy(stored)
    plant(forged)
    probs = B.problems_of(forged, fresh)
    assert any(expected in p for p in probs), (expected, probs)
