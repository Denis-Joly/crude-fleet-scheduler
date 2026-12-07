"""Hand-written development fixtures, reference formulations and verifier faults.

Briefs here are written by hand; reference formulations come from
:mod:`dispatchform.reference`, which the verifier never reads. ``FAULTS`` are **hand-injected** errors used only to test that the
evaluator catches them; they are not model outputs.

Regenerate the JSON copies with::

    python experiments/dispatch_formulation/run_demo.py --write-fixtures
"""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from dispatchform.reference import reference_formulation
from dispatchform.scenario import Scenario

__all__ = ["reference_formulation"]

FIXTURE_DIR = Path(__file__).resolve().parent.parent / "fixtures"
DEV_FIXTURES = FIXTURE_DIR / "dev_fixtures.json"
DEMO_PREDICTIONS = FIXTURE_DIR / "demo_predictions.jsonl"


def _cost(table: dict[str, list[int]], cargoes: tuple[str, ...]) -> dict[tuple[str, str], int]:
    return {(v, c): x for v, row in table.items() for c, x in zip(cargoes, row, strict=True)}


AB, EW = ("Aster", "Birch"), ("East", "West")
BASE = "Lift both cargoes exactly once. Each vessel can take at most one cargo."
PORT = " Aster cannot enter the discharge port for East."
MIN = " Minimise total cost."

DEV: list[Scenario] = [
    Scenario("port_a", AB, EW, _cost({"Aster": [1, 4], "Birch": [5, 1]}, EW),
             BASE + PORT + MIN, forbidden=frozenset({("Aster", "East")}), family_id="demo-port"),
    Scenario("port_b", AB, EW, _cost({"Aster": [4, 1], "Birch": [1, 5]}, EW),
             BASE + PORT + MIN, forbidden=frozenset({("Aster", "East")}), family_id="demo-port"),
    Scenario("tied", AB, ("East",), _cost({"Aster": [3], "Birch": [3]}, ("East",)),
             "Lift East exactly once. Each vessel can take at most one cargo. Minimise total cost.",
             family_id="dev-tie"),
    Scenario("budget_infeasible", AB, EW, _cost({"Aster": [1, 4], "Birch": [5, 1]}, EW),
             BASE + PORT + " Total spend must not exceed USD 8." + MIN,
             forbidden=frozenset({("Aster", "East")}), budget=8, family_id="dev-budget"),
    Scenario("budget_feasible", AB, EW, _cost({"Aster": [1, 4], "Birch": [5, 1]}, EW),
             BASE + PORT + " Total spend must not exceed USD 10." + MIN,
             forbidden=frozenset({("Aster", "East")}), budget=10, family_id="dev-budget"),
    Scenario("required_pair", AB, EW, _cost({"Aster": [1, 4], "Birch": [5, 1]}, EW),
             BASE + " Birch must carry East." + MIN,
             required=frozenset({("Birch", "East")}), family_id="dev-required"),
    Scenario("vessel_cap", AB, EW, _cost({"Aster": [1, 1], "Birch": [5, 5]}, EW),
             BASE + MIN, family_id="dev-cap"),
]  # fmt: skip
BY_ID = {s.scenario_id: s for s in DEV}


# --- hand-injected faults: (name, scenario_id, edit) ------------------------
def _drop(pred: Callable[[dict[str, Any]], bool]) -> Callable[[dict[str, Any]], None]:
    def edit(f: dict[str, Any]) -> None:
        f["rows"] = [r for r in f["rows"] if not pred(r)]

    return edit


def _patch(sel: str, **kw: Any) -> Callable[[dict[str, Any]], None]:
    def edit(f: dict[str, Any]) -> None:
        for r in f["rows"]:
            if r["selector"] == sel:
                r.update(kw)

    return edit


def _sel(name: str) -> Callable[[dict[str, Any]], bool]:
    return lambda r: r["selector"] == name


FAULTS: list[tuple[str, str, Callable[[dict[str, Any]], None]]] = [
    ("delete_port_row", "port_a", _drop(_sel("pair"))),
    ("delete_port_row", "port_b", _drop(_sel("pair"))),
    ("reverse_port_row", "port_a", _patch("pair", rhs=1)),
    ("delete_vessel_row", "vessel_cap", _drop(_sel("each_vessel"))),
    ("tighten_vessel_row", "vessel_cap", _patch("each_vessel", rhs=0)),
    ("delete_required_row", "required_pair", _drop(_sel("pair"))),
    ("reverse_required_row", "required_pair", _patch("pair", rhs=0)),
    ("delete_budget_row", "budget_infeasible", _drop(_sel("total_cost"))),
    ("reverse_budget_row", "budget_infeasible", _patch("total_cost", op=">=")),
    ("tighten_budget_row", "budget_feasible", _patch("total_cost", rhs=8)),
    ("loosen_cargo_row", "port_a", _patch("each_cargo", op="<=")),
    ("maximise", "port_a", lambda f: f["objective"].update(sense="max")),
]


def faulty(name: str, scenario_id: str) -> dict[str, Any]:
    for n, sid, edit in FAULTS:
        if (n, sid) == (name, scenario_id):
            f = copy.deepcopy(reference_formulation(BY_ID[sid]))
            edit(f)
            return f
    raise KeyError((name, scenario_id))


def equivalent_rewrite(s: Scenario) -> dict[str, Any]:
    """Reordered rows, `==` split into `>=`/`<=`, plus a redundant bound."""
    f = reference_formulation(s)
    rows: list[dict[str, Any]] = []
    for r in reversed(f["rows"]):
        if r["op"] == "==":
            rows += [{**r, "op": ">="}, {**r, "op": "<="}]
        else:
            rows.append(r)
    rows.append(
        {"selector": "pair", "vessel": s.vessels[0], "cargo": s.cargoes[0], "op": "<=", "rhs": 1}
    )
    return {"objective": f["objective"], "rows": rows, "version": 1}


def demo_predictions() -> list[dict[str, Any]]:
    """Replayable predictions for the CPU demo. `source` marks provenance."""
    out = []
    for sid in ("port_a", "port_b"):
        out.append(
            {
                "scenario_id": sid,
                "source": "reference",
                "text": json.dumps(reference_formulation(BY_ID[sid])),
            }
        )
        out.append({"scenario_id": sid, "source": "hand_injected_fault:delete_port_row",
                    "text": json.dumps(faulty("delete_port_row", sid))})  # fmt: skip
    return out


def write_fixture_files() -> None:
    FIXTURE_DIR.mkdir(exist_ok=True)
    DEV_FIXTURES.write_text(json.dumps([s.to_json() for s in DEV], indent=1) + "\n")
    DEMO_PREDICTIONS.write_text("".join(json.dumps(p) + "\n" for p in demo_predictions()))
