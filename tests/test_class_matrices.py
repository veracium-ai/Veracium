"""Strategy 1 (and 2 and 5) of the 0055 rounds 1-6 review: every committed class matrix holds the agreed format, and the
checker refuses each way a matrix can fall short (its adversarial matrix, below). See specs/evidence/class_axes.py."""
from __future__ import annotations

import copy
import importlib.util
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("class_axes", ROOT / "specs" / "evidence" / "class_axes.py")
A = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(A)


def test_every_class_matrix_holds_the_agreed_format():
    """One cell over every committed matrix (none yet: the first is written for round 7's first category 1-3 finding),
    so an empty set is a pass of nothing to check, never an emitted skip."""
    bad = {str(p.relative_to(ROOT)): A.problems(json.loads(p.read_text(encoding="utf-8"))) for p in A.matrices()}
    assert not {k: v for k, v in bad.items() if v}, bad


def test_the_exception_display_routes_are_derived_and_include_the_adapter_bindings():
    """Research's routes: the adapter binding and both framework wrappers, beside the CLI and the served formatter."""
    r = A.routes("exception-display")
    for must in ("veracium.cli:main", "veracium.mcp_server:_served.wrapped", "veracium.adapters._surface:Binding.call",
                 "veracium.adapters.langchain:_tool.run", "veracium.adapters.pydantic_ai:_tool.run"):
        assert must in r, (must, r)


def _good():
    """A complete matrix over a real killed row: one witness cell, every other cell, state and sink an N/A."""
    rows = json.loads((ROOT / "specs/evidence/0055/implementation/mutation-table.json").read_text())["rows"]
    row = next(r for r in rows if r["id"] == "R6-S2D-start-earlier-4k")
    w = {"node": row["cells_failed"][0], "mutant": row["id"]}
    routes = A.routes("diagnostic-tail")
    cells = [{"route": r, "input": i, "na": "not this fixture's subject"} for r in routes for i in A.INPUTS]
    cells[0] = {"route": routes[0], "input": A.INPUTS[0], "witness": w}
    return {"spec": "0055", "finding": "FIXTURE", "category": 1, "boundary": "diagnostic-tail", "routes": routes,
            "cells": cells, "states": {s: {"na": "fixture"} for s in A.STATES},
            "sinks": {s: (w if s == "diagnostic-log" else {"na": "fixture"}) for s in A.SINKS}}


def test_the_fixture_matrix_holds():
    """The control for every refusal below: the unbroken matrix passes, so each refusal comes from its one change."""
    assert A.problems(_good()) == []


def _drop(m):
    m["cells"].pop()


def _dup(m):
    m["cells"].append(dict(m["cells"][1]))


def _unknown_input(m):
    m["cells"][1]["input"] = "a-hand-typed-dimension"


def _routes_typed(m):
    m["routes"] = m["routes"][:-1] + ["veracium.somewhere:hand_typed"]


def _empty_na(m):
    m["cells"][1]["na"] = "  "


def _mutant_not_killing(m):
    m["cells"][0]["witness"]["mutant"] = "R6-01-title-kept"         # killed, but on other cells than this node


def _no_such_node(m):
    m["cells"][0]["witness"]["node"] = "tests/test_0055_r5_closure.py::test_no_such_function"


def _no_such_mutant(m):
    m["cells"][0]["witness"]["mutant"] = "NOT-A-ROW"


def _state_missing(m):
    m["states"].pop("replay")


def _sink_extra(m):
    m["sinks"]["a-new-sink"] = {"na": "x"}


def _category_5(m):
    m["category"] = 5


def _unknown_boundary(m):
    m["boundary"] = "a-new-boundary"


REFUSALS = [
    (_drop, "is missing"), (_dup, "appears twice"), (_unknown_input, "is not in the registry"),
    (_routes_typed, "routes are not the derived set"), (_empty_na, "non-empty reason"),
    (_mutant_not_killing, "does not witness"), (_no_such_node, "no test function"),
    (_no_such_mutant, "is not a row"), (_state_missing, "states: 'replay' is missing"),
    (_sink_extra, "sinks: 'a-new-sink' is not in the registry"), (_category_5, "category must be"),
    (_unknown_boundary, "is not in the registry"),
]


@pytest.mark.parametrize("change,expected", REFUSALS, ids=[c.__name__.lstrip("_") for c, _ in REFUSALS])
def test_the_checker_refuses_each_way_a_matrix_falls_short(change, expected):
    m = copy.deepcopy(_good())
    change(m)
    found = A.problems(m)
    assert any(expected in p for p in found), (expected, found)
