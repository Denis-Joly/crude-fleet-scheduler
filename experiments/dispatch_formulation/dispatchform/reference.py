"""Render scenario facts into the reference v1 formulation.

Independent of brief rendering (:mod:`dispatchform.briefs`) and never read by
the verifier, which works from the facts directly.
"""

from __future__ import annotations

from typing import Any

from dispatchform.scenario import Scenario


def reference_formulation(s: Scenario) -> dict[str, Any]:
    rows: list[dict[str, Any]] = [
        {"selector": "each_cargo", "op": "==" if s.cargo_rule == "exactly_once" else "<=", "rhs": 1}
    ]
    if s.vessel_cap is not None:
        rows.append({"selector": "each_vessel", "op": "<=", "rhs": s.vessel_cap})
    for v, c in sorted(s.forbidden):
        rows.append({"selector": "pair", "vessel": v, "cargo": c, "op": "==", "rhs": 0})
    for v, c in sorted(s.required):
        rows.append({"selector": "pair", "vessel": v, "cargo": c, "op": "==", "rhs": 1})
    if s.budget is not None:
        rows.append({"selector": "total_cost", "op": "<=", "rhs": s.budget})
    return {"version": 1, "objective": {"sense": "min", "expression": "total_cost"}, "rows": rows}
