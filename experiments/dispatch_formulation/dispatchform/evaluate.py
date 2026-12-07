"""Score one predicted formulation against the independent ground truth."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from dispatchform.formulation import FormulationError, accepted_mask, compile_model, parse, solve
from dispatchform.scenario import Scenario
from dispatchform.verifier import Matrix, all_matrices, ground_truth, plan_cost, satisfies_brief


@dataclass(frozen=True)
class Verdict:
    scenario_id: str
    parse_status: str  # "ok" | "invalid"
    parse_error: str
    objective_ok: bool
    feasible_set_equal: bool
    solver_status: str
    returned_plan: Matrix | None
    returned_cost: int | None  # recomputed from the input table, not from the solver
    plan_reference_feasible: bool
    true_optimum: int | None
    cost_correct: bool  # feasible brief: optimal plan at the true optimum cost
    witness: Matrix | None  # a matrix on which brief and prediction disagree
    witness_brief_allows: bool | None
    semantic_pass: bool

    def to_json(self) -> dict[str, object]:
        return asdict(self)


def score(s: Scenario, prediction: str, time_limit_s: float = 10.0) -> Verdict:
    truth = ground_truth(s)
    base = dict(scenario_id=s.scenario_id, true_optimum=truth.optimum)
    try:
        f = parse(prediction, s)
    except FormulationError as e:
        return Verdict(
            **base, parse_status="invalid", parse_error=str(e), objective_ok=False,
            feasible_set_equal=False, solver_status="not_run", returned_plan=None,
            returned_cost=None, plan_reference_feasible=False, cost_correct=False,
            witness=None, witness_brief_allows=None, semantic_pass=False,
        )  # fmt: skip

    m = compile_model(f, s)
    mats = list(all_matrices(s))
    accepted = accepted_mask(m, s, np.array(mats, dtype=float))
    witness = next(
        (x for x, acc in zip(mats, accepted, strict=True) if (x in truth.feasible) != acc), None
    )
    sets_equal = witness is None

    res = solve(m, s, time_limit_s)
    plan = res.plan
    cost = plan_cost(s, plan) if plan is not None else None
    plan_ok = plan is not None and satisfies_brief(s, plan)
    cost_correct = (
        truth.is_feasible and res.status == "optimal" and plan_ok and cost == truth.optimum
    )
    objective_ok = f.sense == "min"
    # Infeasible brief: require a *proven* infeasible status, not a timeout or error.
    solver_verified = cost_correct if truth.is_feasible else res.status == "infeasible"
    return Verdict(
        **base, parse_status="ok", parse_error="", objective_ok=objective_ok,
        feasible_set_equal=sets_equal, solver_status=res.status, returned_plan=plan,
        returned_cost=cost, plan_reference_feasible=plan_ok, cost_correct=cost_correct,
        witness=witness, witness_brief_allows=None if witness is None else witness in truth.feasible,
        semantic_pass=objective_ok and sets_equal and solver_verified,
    )  # fmt: skip
