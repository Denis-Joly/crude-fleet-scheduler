"""Large synthetic scenarios and hand-injected faults for testing the MILP verifier.

Not part of the frozen benchmark: these exist to show that the solver-based
equivalence check stays exact and fast far beyond the 512 matrices that
enumeration can handle. Faults mirror the ones the fine-tuned model made
(a wrong cargo in a ban, a dropped requirement, a looser rule).
"""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from typing import Any

from dispatchform.reference import reference_formulation
from dispatchform.scenario import Scenario
from dispatchform.verifier import optimum_milp

Rows = list[dict[str, Any]]


def large_scenario(nv: int, nc: int, seed: int = 0, cap: int = 2) -> Scenario:
    """Feasible scenario with bans, requirements, vessel cap 2 and a budget 50 above optimum."""
    rng = random.Random(f"scale:{nv}x{nc}:{seed}")
    vessels = tuple(f"V{i:03d}" for i in range(nv))
    cargoes = tuple(f"C{j:03d}" for j in range(nc))
    cost = {(v, c): rng.randint(1, 30) for v in vessels for c in cargoes}
    pairs = list(cost)
    k_req = min(3, nv, nc - 1)  # leave at least one cargo free of requirements
    required = set(zip(rng.sample(vessels, k=k_req), rng.sample(cargoes, k=k_req), strict=True))
    req_cargoes = {c for _, c in required}
    candidates = [p for p in pairs if p[1] not in req_cargoes]
    forbidden = set(rng.sample(candidates, k=max(1, len(candidates) // 10)))
    common = dict(scenario_id=f"scale-{nv}x{nc}-{seed}", vessels=vessels, cargoes=cargoes,
                  cost=cost, brief="(synthetic scaling scenario; no brief text)",
                  cargo_rule="exactly_once", vessel_cap=cap,
                  forbidden=frozenset(forbidden), required=frozenset(required))  # fmt: skip
    best = optimum_milp(Scenario(**common))
    if best is None:
        raise ValueError("generated scenario is infeasible; try another seed")
    return Scenario(**common, budget=best[0] + 50)


def _drop(rhs: int) -> Callable[[Rows, Scenario], Rows]:
    """Delete the first ``pair`` row fixing a pair to ``rhs`` (0 = ban, 1 = requirement)."""

    def f(rows: Rows, s: Scenario) -> Rows:
        i = next(k for k, r in enumerate(rows) if r["selector"] == "pair" and r["rhs"] == rhs)
        return rows[:i] + rows[i + 1 :]

    return f


def _swap_ban_cargo(rows: Rows, s: Scenario) -> Rows:
    """A ban on the wrong cargo, like test_heldout_combo-0027-a."""
    out = [dict(r) for r in rows]
    for r in out:
        if r["selector"] == "pair" and r["rhs"] == 0:
            others = [
                c for c in s.cargoes if c != r["cargo"] and (r["vessel"], c) not in s.forbidden
            ]
            r["cargo"] = others[0]
            return out
    raise ValueError("no ban to swap")


def _change(selector: str, op: str | None = None,
            rhs: Callable[[int, Scenario], int] | None = None) -> Callable[[Rows, Scenario], Rows]:  # fmt: skip
    def f(rows: Rows, s: Scenario) -> Rows:
        out = [dict(r) for r in rows]
        r = next(r for r in out if r["selector"] == selector)
        if op is not None:
            r["op"] = op
        if rhs is not None:
            r["rhs"] = rhs(r["rhs"], s)
        return out

    return f


def _below_optimum(_: int, s: Scenario) -> int:
    best = optimum_milp(s)
    assert best is not None
    return best[0] - 1


FAULTS: dict[str, Callable[[Rows, Scenario], Rows]] = {
    "drop_ban": _drop(0),
    "drop_requirement": _drop(1),
    "ban_wrong_cargo": _swap_ban_cargo,
    "cover_at_most_once": _change("each_cargo", op="<="),
    "vessel_cap_plus_one": _change("each_vessel", rhs=lambda v, s: v + 1),
    "budget_below_optimum": _change("total_cost", rhs=_below_optimum),
}


def reference_text(s: Scenario) -> str:
    return json.dumps(reference_formulation(s))


def faulty_text(s: Scenario, fault: str) -> str:
    f = reference_formulation(s)
    f["rows"] = FAULTS[fault](f["rows"], s)
    return json.dumps(f)
