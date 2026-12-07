"""Score one predicted formulation against the independent ground truth.

Two exact ways to compare feasible sets, chosen per scenario:

- ``enumerate``: evaluate the compiled rows and the brief predicate on every
  0/1 matrix (used up to ``ENUMERATION_LIMIT`` pairs, i.e. 512 matrices);
- ``milp``: ask HiGHS, row by row and in both directions, for a matrix that
  one side accepts and the other rejects (:func:`linear.find_disagreement`).
  Scales to fleets far beyond enumeration. Every witness is re-checked against
  the plain predicate, so a solver bug cannot silently flip a verdict.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

import numpy as np

from dispatchform.formulation import (
    FormulationError,
    accepted_mask,
    compile_model,
    linear_rows,
    parse,
    solve,
)
from dispatchform.linear import UndecidedError, find_disagreement
from dispatchform.scenario import Scenario
from dispatchform.verifier import (
    Matrix,
    all_matrices,
    brief_rows,
    ground_truth,
    optimum_milp,
    plan_cost,
    satisfies_brief,
)

ENUMERATION_LIMIT = 9  # pairs; 2**9 = 512 matrices
Method = Literal["auto", "enumerate", "milp"]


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
    verifier: str  # "enumerate" | "milp" | "milp_undecided" (no proof either way)

    def to_json(self) -> dict[str, object]:
        return asdict(self)


def _disagreement_by_enumeration(s: Scenario, m: object) -> tuple[Matrix | None, bool | None]:
    truth = ground_truth(s)
    mats = list(all_matrices(s))
    accepted = accepted_mask(m, s, np.array(mats, dtype=float))  # type: ignore[arg-type]
    witness = next(
        (x for x, acc in zip(mats, accepted, strict=True) if (x in truth.feasible) != acc), None
    )
    return witness, None if witness is None else witness in truth.feasible


def _disagreement_by_milp(s: Scenario, m: object,
                          time_limit_s: float) -> tuple[Matrix | None, bool | None]:  # fmt: skip
    found = find_disagreement(len(s.pairs), brief_rows(s), linear_rows(m, s), time_limit_s)  # type: ignore[arg-type]
    if found is None:
        return None, None
    witness, brief_allows = found
    if brief_allows != satisfies_brief(s, witness):
        raise AssertionError(f"linear brief rows disagree with the predicate on {witness}")
    return witness, brief_allows


def _optimum(s: Scenario, use_enum: bool, time_limit_s: float) -> int | None:
    if use_enum:
        return ground_truth(s).optimum
    best = optimum_milp(s, time_limit_s)
    return None if best is None else best[0]


def score(s: Scenario, prediction: str, time_limit_s: float = 10.0,
          method: Method = "auto") -> Verdict:  # fmt: skip
    use_enum = method == "enumerate" or (method == "auto" and len(s.pairs) <= ENUMERATION_LIMIT)
    verifier = "enumerate" if use_enum else "milp"
    try:
        optimum = _optimum(s, use_enum, time_limit_s)
    except UndecidedError:
        optimum, verifier = None, "milp_undecided"
    base = dict(scenario_id=s.scenario_id, true_optimum=optimum)
    try:
        f = parse(prediction, s)
    except FormulationError as e:
        return Verdict(
            **base, parse_status="invalid", parse_error=str(e), objective_ok=False,
            feasible_set_equal=False, solver_status="not_run", returned_plan=None,
            returned_cost=None, plan_reference_feasible=False, cost_correct=False,
            witness=None, witness_brief_allows=None, semantic_pass=False, verifier=verifier,
        )  # fmt: skip

    m = compile_model(f, s)
    if use_enum:
        witness, brief_allows = _disagreement_by_enumeration(s, m)
        decided = True
    else:
        try:
            witness, brief_allows = _disagreement_by_milp(s, m, time_limit_s)
            decided = verifier == "milp"
        except UndecidedError:
            witness, brief_allows, decided, verifier = None, None, False, "milp_undecided"
    sets_equal = decided and witness is None
    brief_feasible = optimum is not None

    res = solve(m, s, time_limit_s)
    plan = res.plan
    cost = plan_cost(s, plan) if plan is not None else None
    plan_ok = plan is not None and satisfies_brief(s, plan)
    cost_correct = brief_feasible and res.status == "optimal" and plan_ok and cost == optimum
    objective_ok = f.sense == "min"
    # Infeasible brief: require a *proven* infeasible status, not a timeout or error.
    solver_verified = cost_correct if brief_feasible else res.status == "infeasible"
    return Verdict(
        **base, parse_status="ok", parse_error="", objective_ok=objective_ok,
        feasible_set_equal=sets_equal, solver_status=res.status, returned_plan=plan,
        returned_cost=cost, plan_reference_feasible=plan_ok, cost_correct=cost_correct,
        witness=witness, witness_brief_allows=brief_allows,
        semantic_pass=decided and objective_ok and sets_equal and solver_verified,
        verifier=verifier,
    )  # fmt: skip
