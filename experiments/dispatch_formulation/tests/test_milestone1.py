"""Milestone 1 exit tests: verifier, compiler and hand-injected faults."""

from __future__ import annotations

import ast
import json
from pathlib import Path

import pytest
from dispatchform.evaluate import score
from dispatchform.fixtures import (
    BY_ID,
    DEMO_PREDICTIONS,
    DEV,
    DEV_FIXTURES,
    FAULTS,
    demo_predictions,
    equivalent_rewrite,
    faulty,
    reference_formulation,
)  # fmt: skip
from dispatchform.formulation import FormulationError, parse
from dispatchform.scenario import Scenario, load_scenarios
from dispatchform.verifier import ground_truth

PKG = Path(__file__).resolve().parent.parent / "dispatchform"


def _score(sid: str, f: dict) -> object:  # type: ignore[type-arg]
    return score(BY_ID[sid], json.dumps(f))


# --- ground truth -----------------------------------------------------------
@pytest.mark.parametrize(
    ("sid", "optimum", "n_optimal"),
    [("port_a", 9, 1), ("port_b", 2, 1), ("tied", 3, 2), ("budget_infeasible", None, 0),
     ("budget_feasible", 9, 1), ("required_pair", 9, 1), ("vessel_cap", 6, 2)],
)  # fmt: skip
def test_ground_truth(sid: str, optimum: int | None, n_optimal: int) -> None:
    s = BY_ID[sid]
    t = ground_truth(s)
    assert t.optimum == optimum
    assert len(t.optimal_plans(s)) == n_optimal


def test_enumeration_covers_every_matrix() -> None:
    s = Scenario("big", ("A", "B", "C"), ("X", "Y", "Z"),
                 {(v, c): 1 for v in "ABC" for c in "XYZ"}, "b")  # fmt: skip
    from dispatchform.verifier import all_matrices

    assert len(set(all_matrices(s))) == 512


def test_verifier_is_independent_of_compiler() -> None:
    tree = ast.parse((PKG / "verifier.py").read_text())
    imported = {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    imported |= {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    assert not any("formulation" in m or "fixtures" in m or "pyomo" in m for m in imported if m)


@pytest.mark.parametrize("s", [s for s in DEV], ids=lambda s: s.scenario_id)
def test_level1_crosscheck(s: Scenario) -> None:
    from dispatchform.crosscheck import level1_optimum

    got = level1_optimum(s)
    if got != "n/a":
        assert got == ground_truth(s).optimum


def test_level1_crosscheck_covers_port_fixtures() -> None:
    from dispatchform.crosscheck import level1_optimum

    assert level1_optimum(BY_ID["port_a"]) == 9
    assert level1_optimum(BY_ID["port_b"]) == 2


# --- references and equivalents pass ---------------------------------------
@pytest.mark.parametrize("s", DEV, ids=lambda s: s.scenario_id)
def test_reference_passes(s: Scenario) -> None:
    v = score(s, json.dumps(reference_formulation(s)))
    assert v.semantic_pass, v
    if ground_truth(s).is_feasible:
        assert v.solver_status == "optimal" and v.cost_correct
    else:
        assert v.solver_status == "infeasible"


@pytest.mark.parametrize("s", DEV, ids=lambda s: s.scenario_id)
def test_reordered_equivalent_passes(s: Scenario) -> None:
    assert score(s, json.dumps(equivalent_rewrite(s))).semantic_pass


# --- hand-injected faults fail on their witness fixture --------------------
@pytest.mark.parametrize(("name", "sid"), [(n, s) for n, s, _ in FAULTS], ids=lambda x: x)
def test_fault_fails(name: str, sid: str) -> None:
    v = _score(sid, faulty(name, sid))
    assert not v.semantic_pass
    if name != "maximise":
        assert v.witness is not None and not v.feasible_set_equal


def test_dropped_port_row_reaches_right_cost_with_wrong_formulation() -> None:
    v = _score("port_b", faulty("delete_port_row", "port_b"))
    assert v.cost_correct and not v.semantic_pass
    assert v.witness_brief_allows is False  # Aster→East is allowed by the prediction only


def test_vessel_cap_omission_allows_double_use() -> None:
    v = _score("vessel_cap", faulty("delete_vessel_row", "vessel_cap"))
    assert v.returned_plan == (1, 1, 0, 0) and v.returned_cost == 2


# --- validation: invalid outputs are recorded, not crashed on --------------
@pytest.mark.parametrize(
    "text",
    ["", "not json", "[]", '{"version": 1}', "{\"version\": 2, \"objective\": {}, \"rows\": []}",
     json.dumps({"version": 1, "objective": {"sense": "min", "expression": "total_cost"},
                 "rows": [{"selector": "pair", "vessel": "Zed", "cargo": "East", "op": "==", "rhs": 0}]}),
     json.dumps({"version": 1, "objective": {"sense": "min", "expression": "total_cost"},
                 "rows": [{"selector": "each_cargo", "op": "!=", "rhs": 1}]}),
     json.dumps({"version": 1, "objective": {"sense": "min", "expression": "total_cost"},
                 "rows": [{"selector": "each_cargo", "op": "==", "rhs": True}]}),
     json.dumps({"version": 1, "objective": {"sense": "min", "expression": "total_cost"},
                 "rows": [{"selector": "each_cargo", "op": "==", "rhs": 1.5}]}),
     json.dumps({"version": 1, "objective": {"sense": "min", "expression": "total_cost"},
                 "rows": [{"selector": "each_cargo", "op": "==", "rhs": 1, "vessel": "Aster"}]})],
)  # fmt: skip
def test_invalid_output_is_recorded(text: str) -> None:
    with pytest.raises(FormulationError):
        parse(text, BY_ID["port_a"])
    v = score(BY_ID["port_a"], text)
    assert v.parse_status == "invalid" and v.solver_status == "not_run" and not v.semantic_pass


# --- saved fixtures match their sources ------------------------------------
def test_saved_fixtures_are_current() -> None:
    assert [s.to_json() for s in load_scenarios(DEV_FIXTURES)] == [s.to_json() for s in DEV]
    saved = [json.loads(line) for line in DEMO_PREDICTIONS.read_text().splitlines()]
    assert saved == demo_predictions()
