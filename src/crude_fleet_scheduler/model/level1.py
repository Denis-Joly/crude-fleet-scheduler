"""Level 1 — vessel-cargo assignment MILP.

The smallest model that actually optimises something. No time, no speed,
no fuel curve — just: which vessel takes which cargo, minimising total
cost, subject to physical eligibility (DWT and draft).

Mathematical statement:

    Sets:
        V       — vessels (indexed by IMO)
        C       — cargoes (indexed by cargo_id)
        E ⊆ V×C — eligible pairs (capacity + draft compatible)

    Decision:
        x[v, c] ∈ {0, 1}    for (v, c) ∈ E

    Objective:
        min  Σ_{(v,c) ∈ E}  cost[v, c] · x[v, c]

    Constraints:
        Σ_{v: (v,c) ∈ E} x[v, c]  =  1     ∀ c ∈ C   (each cargo lifted once)
        Σ_{c: (v,c) ∈ E} x[v, c]  ≤  1     ∀ v ∈ V   (each vessel used at most once)

This is a classical assignment problem — equivalent to the Hungarian
algorithm if |V| = |C|. Using an MILP framework here lets Level 2 and
Level 3 inherit the same scaffolding when we add time and speed.

Solver: Pyomo APPSI HiGHS by default. HiGHS is purpose-built for fast
LP/MIP and beats SCIP on assignment by ~3-10× wall time. SCIP is held
back for Level 3 where we need native SOS2.
"""

from __future__ import annotations

from typing import Annotated, Literal

import pyomo.environ as pyo
from pydantic import BaseModel, ConfigDict, Field
from pyomo.contrib.appsi.solvers import Highs

from crude_fleet_scheduler.domain import Cargo, CrudeGrade, Port, Vessel
from crude_fleet_scheduler.model.cost import CostFn
from crude_fleet_scheduler.model.eligibility import eligible_pairs

SolveStatus = Literal["optimal", "infeasible", "unbounded", "error", "unknown"]


class Assignment(BaseModel):
    """One vessel-cargo assignment in the optimal solution."""

    model_config = ConfigDict(frozen=True)

    vessel_imo: int
    cargo_id: str
    cost_usd: Annotated[float, Field(ge=0)]


class Level1Result(BaseModel):
    """Result of solving the Level 1 assignment MILP."""

    model_config = ConfigDict(frozen=True)

    status: SolveStatus
    total_cost_usd: float
    assignments: tuple[Assignment, ...]
    n_vessels: int
    n_cargoes: int
    n_eligible_pairs: int
    solver: str
    wall_time_s: float

    @property
    def n_assigned(self) -> int:
        return len(self.assignments)

    def assignment_for(self, cargo_id: str) -> Assignment | None:
        for a in self.assignments:
            if a.cargo_id == cargo_id:
                return a
        return None


def build_level1(
    vessels: list[Vessel],
    cargoes: list[Cargo],
    ports: dict[str, Port],
    cost_fn: CostFn,
    grades: dict[str, CrudeGrade] | None = None,
) -> tuple[pyo.ConcreteModel, list[tuple[Vessel, Cargo]]]:
    """Build the Level 1 ConcreteModel.

    Returns the Pyomo model and the list of eligible pairs (the variable
    index set). Caller is responsible for solving and extracting the
    solution.
    """
    pairs = eligible_pairs(vessels, cargoes, ports, grades)
    pair_idx = [(v.imo, c.cargo_id) for v, c in pairs]
    cost_lookup = {(v.imo, c.cargo_id): cost_fn(v, c) for v, c in pairs}

    m = pyo.ConcreteModel(name="level1_assignment")

    m.V = pyo.Set(initialize=[v.imo for v in vessels], ordered=True)
    m.C = pyo.Set(initialize=[c.cargo_id for c in cargoes], ordered=True)
    m.E = pyo.Set(initialize=pair_idx, dimen=2, within=m.V * m.C)

    m.cost = pyo.Param(m.E, initialize=cost_lookup, within=pyo.NonNegativeReals)
    m.x = pyo.Var(m.E, domain=pyo.Binary)

    # Each cargo lifted exactly once
    def _cargo_rule(model: pyo.ConcreteModel, c: str) -> pyo.Expression:
        candidates = [v for v in model.V if (v, c) in model.E]
        if not candidates:
            return pyo.Constraint.Infeasible  # no eligible vessel — make MILP infeasible
        return sum(model.x[v, c] for v in candidates) == 1

    m.cargo_lifted = pyo.Constraint(m.C, rule=_cargo_rule)

    # Each vessel used at most once
    def _vessel_rule(model: pyo.ConcreteModel, v: int) -> pyo.Expression:
        cargoes_for_v = [c for c in model.C if (v, c) in model.E]
        if not cargoes_for_v:
            return pyo.Constraint.Skip  # vessel has zero eligible cargoes — drop the cons
        return sum(model.x[v, c] for c in cargoes_for_v) <= 1

    m.vessel_used = pyo.Constraint(m.V, rule=_vessel_rule)

    m.obj = pyo.Objective(
        expr=sum(m.cost[v, c] * m.x[v, c] for (v, c) in m.E),
        sense=pyo.minimize,
    )

    return m, pairs


def solve_level1(
    vessels: list[Vessel],
    cargoes: list[Cargo],
    ports: dict[str, Port],
    cost_fn: CostFn,
    grades: dict[str, CrudeGrade] | None = None,
    *,
    time_limit_s: float | None = None,
) -> Level1Result:
    """Build and solve the Level 1 assignment MILP.

    Returns a :class:`Level1Result` regardless of solve status — the
    ``status`` field distinguishes optimal from infeasible from error.
    """
    m, pairs = build_level1(vessels, cargoes, ports, cost_fn, grades)
    n_eligible = len(pairs)

    # Provable infeasibility check: every cargo needs at least one eligible vessel.
    # Catching this here avoids spending solver time on trivially infeasible cases
    # and lets us return a stable "infeasible" status rather than relying on the
    # solver's interpretation of `Constraint.Infeasible` sentinel constraints.
    cargoes_with_candidates = {c.cargo_id for _, c in pairs}
    orphan_cargoes = {c.cargo_id for c in cargoes} - cargoes_with_candidates
    if orphan_cargoes:
        return Level1Result(
            status="infeasible",
            total_cost_usd=0.0,
            assignments=(),
            n_vessels=len(vessels),
            n_cargoes=len(cargoes),
            n_eligible_pairs=n_eligible,
            solver="appsi_highs",
            wall_time_s=0.0,
        )

    solver = Highs()
    solver.config.load_solution = False  # we load manually only on success
    if time_limit_s is not None:
        solver.config.time_limit = time_limit_s

    res = solver.solve(m)
    wall_time = float(getattr(res, "wallclock_time", getattr(res, "timer", 0.0)) or 0.0)

    # Map APPSI termination conditions to our string status
    from pyomo.contrib.appsi.base import TerminationCondition

    status_map: dict[TerminationCondition, SolveStatus] = {
        TerminationCondition.optimal: "optimal",
        TerminationCondition.infeasible: "infeasible",
        TerminationCondition.unbounded: "unbounded",
        TerminationCondition.infeasibleOrUnbounded: "infeasible",
        TerminationCondition.error: "error",
        TerminationCondition.maxTimeLimit: "unknown",
        TerminationCondition.maxIterations: "unknown",
        TerminationCondition.interrupted: "unknown",
    }
    status: SolveStatus = status_map.get(res.termination_condition, "unknown")

    if status != "optimal":
        return Level1Result(
            status=status,
            total_cost_usd=0.0,
            assignments=(),
            n_vessels=len(vessels),
            n_cargoes=len(cargoes),
            n_eligible_pairs=n_eligible,
            solver="appsi_highs",
            wall_time_s=wall_time,
        )

    # APPSI requires explicit load_vars before reading solution values
    solver.load_vars()

    assignments: list[Assignment] = []
    total = 0.0
    for v, c in m.E:
        val = pyo.value(m.x[v, c])
        if val is not None and val > 0.5:
            cost = float(pyo.value(m.cost[v, c]))
            assignments.append(Assignment(vessel_imo=v, cargo_id=c, cost_usd=cost))
            total += cost

    return Level1Result(
        status="optimal",
        total_cost_usd=total,
        assignments=tuple(assignments),
        n_vessels=len(vessels),
        n_cargoes=len(cargoes),
        n_eligible_pairs=n_eligible,
        solver="appsi_highs",
        wall_time_s=wall_time,
    )
