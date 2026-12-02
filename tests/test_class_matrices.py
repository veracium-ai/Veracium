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
    """Research's routes: the adapter binding and both framework wrappers, beside the CLI and the served formatter.
    Since 0055 round 7 the CLI's body is `cli._main`: `cli.main` only hands it to the entry boundary (run_entry)."""
    r = A.routes("exception-display")
    for must in ("veracium.cli:_main", "veracium.mcp_server:_served.wrapped", "veracium.adapters._surface:Binding.call",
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


def _good_display():
    """A complete exception-display matrix with no witness: every cell, state and sink an N/A, and every derived display
    site outside the routes listed as a bypass. It holds, so the bypass refusals below come from their one change."""
    routes = A.routes("exception-display")
    return {"spec": "0055", "finding": "FIXTURE-DISPLAY", "category": 1, "boundary": "exception-display",
            "routes": routes, "cells": [{"route": r, "input": i, "na": "fixture"} for r in routes for i in A.INPUTS],
            "states": {s: {"na": "fixture"} for s in A.STATES}, "sinks": {s: {"na": "fixture"} for s in A.SINKS},
            "bypasses": {s: "fixture: a reason stage 1 would check" for s in A.display_sites() if s not in routes}}


def test_the_display_fixture_holds_and_names_research_s_three_bypassing_sites():
    m = _good_display()
    assert A.problems(m) == []
    # since 0055 round 7 the start's display is in mcp_server._main (main only hands it to the entry boundary)
    assert {"veracium.cli:_migrate_walk", "veracium.mcp_server:_main"} <= set(m["bypasses"]), m["bypasses"]


def test_the_registry_holds_round_7s_axes():
    """0055 round 7's findings' axes, queued at round 8 and carried into round 9 on the owner's ruling: R7-02's input
    (the terminating exception's kind) and the two sinks R7-01 and R7-02 found (the interpreter's own display of a
    leaving exception or text exit code, and a logging handler's line on a process stream). Each is a registry value,
    so every matrix's full product now has to cover it."""
    assert "terminating-kind" in A.INPUTS
    assert {"process-exit-display", "log-line"} <= set(A.SINKS)
    assert len(set(A.INPUTS)) == len(A.INPUTS) and len(set(A.SINKS)) == len(A.SINKS)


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


def _other_boundary_witness(m):
    """G1-1: a node and mutant that are KILLED and good, but whose mutant edits the exception boundary, not this one."""
    rows = json.loads((ROOT / "specs/evidence/0055/implementation/mutation-table.json").read_text())["rows"]
    row = next(r for r in rows if r["id"] == "R6-01-title-kept")
    m["cells"][1] = {"route": m["cells"][1]["route"], "input": m["cells"][1]["input"],
                     "witness": {"node": row["cells_failed"][0], "mutant": row["id"]}}


def _one_node_two_cells(m):
    m["cells"][1] = {"route": m["cells"][1]["route"], "input": m["cells"][1]["input"],
                     "witness": dict(m["cells"][0]["witness"])}


def _planned_at_final(m):
    m["cells"][1] = {"route": m["cells"][1]["route"], "input": m["cells"][1]["input"],
                     "planned": "tests/test_0055_r6_closure.py::test_not_written_yet"}
    m["_final"] = True


REFUSALS = [
    (_drop, "is missing"), (_dup, "appears twice"), (_unknown_input, "is not in the registry"),
    (_routes_typed, "routes are not the derived set"), (_empty_na, "non-empty reason"),
    (_mutant_not_killing, "does not witness"), (_no_such_node, "no test function"),
    (_no_such_mutant, "is not a row"), (_state_missing, "states: 'replay' is missing"),
    (_sink_extra, "sinks: 'a-new-sink' is not in the registry"), (_category_5, "category must be"),
    (_unknown_boundary, "is not in the registry"),
    (_other_boundary_witness, "outside this boundary's code"), (_one_node_two_cells, "witnesses 2 cells"),
    (_planned_at_final, "still planned at the final check"),
]


@pytest.mark.parametrize("change,expected", REFUSALS, ids=[c.__name__.lstrip("_") for c, _ in REFUSALS])
def test_the_checker_refuses_each_way_a_matrix_falls_short(change, expected):
    m = copy.deepcopy(_good())
    change(m)
    final = m.pop("_final", False)
    found = A.problems(m, final=final)
    assert any(expected in p for p in found), (expected, found)


def test_a_planned_cell_holds_before_the_final_check():
    """G1-2: a matrix committed before the fix may name the node it plans; only the final check refuses it."""
    m = copy.deepcopy(_good())
    _planned_at_final(m)
    m.pop("_final")
    assert A.problems(m) == [] and A.problems(m, final=True)


@pytest.mark.parametrize("change,expected", [
    (lambda m: m["bypasses"].pop("veracium.cli:_migrate_walk"), "outside every derived route"),
    (lambda m: m["bypasses"].__setitem__("veracium.somewhere:hand_typed", "x"), "not a derived display site"),
    (lambda m: m["bypasses"].__setitem__("veracium.mcp_server:_main", "  "), "outside every derived route"),
], ids=["bypass-missing", "bypass-hand-typed", "bypass-empty-reason"])
def test_the_checker_refuses_an_unaccounted_display_site(change, expected):
    """G1-3: a display of an exception's own text outside every derived route must be listed, with a reason."""
    m = copy.deepcopy(_good_display())
    change(m)
    found = A.problems(m)
    assert any(expected in p for p in found), (expected, found)
