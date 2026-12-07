"""Level 2 — time-aware scheduling MILP.

Adds three things on top of Level 1:

1. **Time variables** for when each cargo is loaded.
2. **Laycan windows** with demurrage slack on the late side.
3. **Vessel continuity:** a vessel can take multiple cargoes if voyage +
   ballast time fits between their laycan windows.

Mathematical statement
----------------------

Sets:
    V              vessels (indexed by IMO)
    C              cargoes (indexed by cargo_id)
    E ⊆ V × C      eligible pairs (capacity + draft compatible)
    P[v] ⊆ C × C   ordered cargo pairs eligible-for-the-same v with c1 < c2 lex

Decision variables:
    x[v, c] ∈ {0, 1}             v assigned to c
    t[v, c] ≥ 0                  time loading c starts, days from horizon start
    z[v, c1, c2] ∈ {0, 1}        c1 precedes c2 in v's schedule (defined for c1<c2 only)
    d[v, c] ≥ 0                  demurrage slack: days late beyond laycan_end

Parameters:
    base[v, c]                   voyage cost from cost_fn
    voyage_days[v, c]            laden voyage duration including both port stays
    ballast_days[v, c1→c2]       sea time on the empty leg
    laycan_start[c], end[c]      target loading window, days from horizon start
    rate[c]                      demurrage USD/day
    H                            horizon length in days
    M                            Big-M ≥ 2H + max(voyage) + max(ballast)

Constraints:
  C1 (assign):    Σ_v x[v,c] = 1                          ∀ c ∈ C
  C2 (laycan-):   t[v,c] ≥ laycan_start[c] − M(1 − x[v,c])      ∀ (v,c) ∈ E
  C3 (laycan+):   t[v,c] ≤ laycan_end[c] + d[v,c] + M(1 − x[v,c])
                                                                 ∀ (v,c) ∈ E
  C4 (horizon):   t[v,c] + voyage[v,c] ≤ H + M(1 − x[v,c])      ∀ (v,c) ∈ E
  C5 (seq c1→c2): t[v,c2] ≥ t[v,c1] + voyage[v,c1] + ballast[v,c1→c2]
                          − M(3 − x[v,c1] − x[v,c2] − z[v,c1,c2])  ∀ (v,c1,c2) ∈ P[v]
  C6 (seq c2→c1): t[v,c1] ≥ t[v,c2] + voyage[v,c2] + ballast[v,c2→c1]
                          − M(2 − x[v,c1] − x[v,c2] + z[v,c1,c2])  ∀ (v,c1,c2) ∈ P[v]

Objective:
    min  Σ_(v,c) base[v,c] · x[v,c]   +   Σ_(v,c) rate[c] · d[v,c]

C5 and C6 are the disjunctive sequencing pair. When both x's are 1:
- if z = 1: C5 active (c1 before c2), C6 slack
- if z = 0: C6 active (c2 before c1), C5 slack
When either x is 0, both constraints are slack via the Big-M term.

This is the classical Christiansen-Fagerholt formulation for ship
routing and scheduling (SR&S), specialised to a homogeneous fleet of
crude tankers without time-charter constraints.
"""

from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime, timedelta
from itertools import combinations
from typing import Annotated, Literal

import pyomo.environ as pyo
from pydantic import BaseModel, ConfigDict, Field
from pyomo.contrib.appsi.solvers import Highs

from crude_fleet_scheduler.domain import Cargo, CrudeGrade, Port, Vessel
from crude_fleet_scheduler.model.cost import CostFn, searoute_nm
from crude_fleet_scheduler.model.eligibility import eligible_pairs
from crude_fleet_scheduler.model.voyage import DistanceFn, ballast_days, voyage_days

SolveStatus = Literal["optimal", "infeasible", "unbounded", "error", "unknown"]


class Voyage(BaseModel):
    """One laden voyage in a vessel's schedule."""

    model_config = ConfigDict(frozen=True)

    cargo_id: str
    load_start_day: Annotated[float, Field(ge=0)]
    discharge_complete_day: Annotated[float, Field(ge=0)]
    demurrage_days: Annotated[float, Field(ge=0)]
    voyage_cost_usd: Annotated[float, Field(ge=0)]
    demurrage_cost_usd: Annotated[float, Field(ge=0)]


class VesselSchedule(BaseModel):
    """A single vessel's voyages, sorted chronologically."""

    model_config = ConfigDict(frozen=True)

    vessel_imo: int
    voyages: tuple[Voyage, ...]
    total_voyage_cost_usd: float
    total_demurrage_cost_usd: float

    @property
    def total_cost_usd(self) -> float:
        return self.total_voyage_cost_usd + self.total_demurrage_cost_usd


class Level2Result(BaseModel):
    """Result of solving the Level 2 scheduling MILP."""

    model_config = ConfigDict(frozen=True)

    status: SolveStatus
    total_cost_usd: float
    voyage_cost_usd: float
    demurrage_cost_usd: float
    schedules: tuple[VesselSchedule, ...]
    n_vessels: int
    n_cargoes: int
    n_eligible_pairs: int
    n_assigned: int
    solver: str
    wall_time_s: float

    def schedule_for(self, vessel_imo: int) -> VesselSchedule | None:
        for s in self.schedules:
            if s.vessel_imo == vessel_imo:
                return s
        return None


def solve_level2(
    vessels: list[Vessel],
    cargoes: list[Cargo],
    ports: Mapping[str, Port],
    cost_fn: CostFn,
    *,
    horizon_start: datetime,
    horizon_days: float = 45.0,
    speed_knots: float = 14.5,
    port_days: float = 3.0,
    grades: Mapping[str, CrudeGrade] | None = None,
    distance_fn: DistanceFn = searoute_nm,
    big_m: float | None = None,
    time_limit_s: float | None = None,
) -> Level2Result:
    """Build and solve the Level 2 scheduling MILP.

    Args:
        vessels: fleet.
        cargoes: cargoes to lift within the horizon.
        ports: registry keyed by UN/LOCODE; must contain every port
            referenced by ``cargoes``.
        cost_fn: voyage-cost function (Level 1 protocol). Demurrage is
            added separately by this function — do *not* fold demurrage
            into ``cost_fn``.
        horizon_start: t = 0 anchor.
        horizon_days: length of the planning horizon.
        speed_knots: nominal sailing speed (Level 3 makes this variable).
        port_days: total port stay per voyage (load + discharge).
        grades: crude-grade registry; defaults to ``REFERENCE_GRADES``.
        distance_fn: callable for sea distance; defaults to ``searoute_nm``.
        big_m: override for the Big-M constant. Default is computed from
            problem data; supply explicitly only to debug numerical issues.
        time_limit_s: solver wall-time budget.

    Returns:
        :class:`Level2Result` with full per-vessel schedules. Even on
        infeasibility the result has populated metadata so the caller
        can introspect why (which cargo had no eligible vessel, etc.).
    """
    pairs = eligible_pairs(vessels, cargoes, ports, grades)
    n_eligible = len(pairs)

    # Trivial infeasibility: a cargo with zero eligible vessels.
    cargoes_with_candidates = {c.cargo_id for _, c in pairs}
    orphan = {c.cargo_id for c in cargoes} - cargoes_with_candidates
    if orphan:
        return _infeasible_result(vessels, cargoes, n_eligible)

    # ---------------- pre-compute time data ---------------------------
    base_costs: dict[tuple[int, str], float] = {}
    voyage_dur: dict[tuple[int, str], float] = {}
    laycan_start_d: dict[str, float] = {}
    laycan_end_d: dict[str, float] = {}
    demurrage_rate: dict[str, float] = {}

    for v, c in pairs:
        load = ports[c.load_port]
        disch = ports[c.discharge_port]
        base_costs[v.imo, c.cargo_id] = cost_fn(v, c)
        voyage_dur[v.imo, c.cargo_id] = voyage_days(
            load.latitude, load.longitude,
            disch.latitude, disch.longitude,
            speed_knots=speed_knots, port_days=port_days, distance_fn=distance_fn,
        )

    for c in cargoes:
        laycan_start_d[c.cargo_id] = (
            c.laycan_start - horizon_start
        ).total_seconds() / timedelta(days=1).total_seconds()
        laycan_end_d[c.cargo_id] = (
            c.laycan_end - horizon_start
        ).total_seconds() / timedelta(days=1).total_seconds()
        demurrage_rate[c.cargo_id] = c.demurrage_rate_usd_per_day

    # cargoes_by_vessel: list of cargoes each vessel is eligible for
    cargoes_by_vessel: dict[int, list[Cargo]] = {}
    for v, c in pairs:
        cargoes_by_vessel.setdefault(v.imo, []).append(c)

    # Ballast times for both directions on every same-vessel cargo pair
    ballast: dict[tuple[int, str, str], float] = {}
    for v_imo, cs in cargoes_by_vessel.items():
        for c1, c2 in combinations(cs, 2):
            for src, dst in [(c1, c2), (c2, c1)]:
                p_from = ports[src.discharge_port]
                p_to = ports[dst.load_port]
                ballast[v_imo, src.cargo_id, dst.cargo_id] = ballast_days(
                    p_from.latitude, p_from.longitude,
                    p_to.latitude, p_to.longitude,
                    speed_knots=speed_knots, distance_fn=distance_fn,
                )

    # Big-M default — generous, doesn't hurt correctness, mildly hurts LP relaxation
    if big_m is None:
        max_voyage = max(voyage_dur.values(), default=0.0)
        max_ballast = max(ballast.values(), default=0.0)
        big_m = 2.0 * horizon_days + max_voyage + max_ballast + 1.0

    # ---------------- build the model ---------------------------------
    m = pyo.ConcreteModel(name="level2_scheduling")

    pair_idx = [(v.imo, c.cargo_id) for v, c in pairs]
    m.E = pyo.Set(initialize=pair_idx, dimen=2)

    # Lex-ordered cargo pairs per vessel — one z per unordered pair
    ordered_triples = [
        (v_imo, c1.cargo_id, c2.cargo_id)
        for v_imo, cs in cargoes_by_vessel.items()
        for c1, c2 in combinations(sorted(cs, key=lambda c: c.cargo_id), 2)
    ]
    m.P = pyo.Set(initialize=ordered_triples, dimen=3)

    m.x = pyo.Var(m.E, domain=pyo.Binary)
    m.t = pyo.Var(m.E, domain=pyo.NonNegativeReals)
    m.d = pyo.Var(m.E, domain=pyo.NonNegativeReals)
    m.z = pyo.Var(m.P, domain=pyo.Binary)

    # C1: each cargo lifted exactly once
    cargo_ids = [c.cargo_id for c in cargoes]

    def _cargo_rule(model: pyo.ConcreteModel, c: str) -> pyo.Expression:
        candidates = [v for (v, cc) in model.E if cc == c]
        return sum(model.x[v, c] for v in candidates) == 1

    m.cargo_lifted = pyo.Constraint(cargo_ids, rule=_cargo_rule)

    # C2: laycan-start lower bound (only when assigned)
    def _laycan_start_rule(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return model.t[v, c] >= laycan_start_d[c] - big_m * (1 - model.x[v, c])

    m.laycan_start_cons = pyo.Constraint(m.E, rule=_laycan_start_rule)

    # C3: laycan-end upper bound with demurrage slack (only when assigned)
    def _laycan_end_rule(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return (
            model.t[v, c]
            <= laycan_end_d[c] + model.d[v, c] + big_m * (1 - model.x[v, c])
        )

    m.laycan_end_cons = pyo.Constraint(m.E, rule=_laycan_end_rule)

    # C4: voyage must finish within horizon
    def _horizon_rule(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return (
            model.t[v, c] + voyage_dur[v, c]
            <= horizon_days + big_m * (1 - model.x[v, c])
        )

    m.horizon_cons = pyo.Constraint(m.E, rule=_horizon_rule)

    # C5: c1 before c2 (active when z=1, both x=1)
    def _seq_c1_first(model: pyo.ConcreteModel, v: int, c1: str, c2: str) -> pyo.Expression:
        return (
            model.t[v, c2]
            >= model.t[v, c1] + voyage_dur[v, c1] + ballast[v, c1, c2]
            - big_m * (3 - model.x[v, c1] - model.x[v, c2] - model.z[v, c1, c2])
        )

    m.seq_c1_first = pyo.Constraint(m.P, rule=_seq_c1_first)

    # C6: c2 before c1 (active when z=0, both x=1)
    def _seq_c2_first(model: pyo.ConcreteModel, v: int, c1: str, c2: str) -> pyo.Expression:
        return (
            model.t[v, c1]
            >= model.t[v, c2] + voyage_dur[v, c2] + ballast[v, c2, c1]
            - big_m * (2 - model.x[v, c1] - model.x[v, c2] + model.z[v, c1, c2])
        )

    m.seq_c2_first = pyo.Constraint(m.P, rule=_seq_c2_first)

    # Objective: voyage costs + demurrage
    m.obj = pyo.Objective(
        expr=(
            sum(base_costs[v, c] * m.x[v, c] for (v, c) in m.E)
            + sum(demurrage_rate[c] * m.d[v, c] for (v, c) in m.E)
        ),
        sense=pyo.minimize,
    )

    # ---------------- solve and extract -------------------------------
    solver = Highs()
    solver.config.load_solution = False
    if time_limit_s is not None:
        solver.config.time_limit = time_limit_s

    res = solver.solve(m)
    wall_time = float(getattr(res, "wallclock_time", getattr(res, "timer", 0.0)) or 0.0)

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
        return Level2Result(
            status=status,
            total_cost_usd=0.0,
            voyage_cost_usd=0.0,
            demurrage_cost_usd=0.0,
            schedules=(),
            n_vessels=len(vessels),
            n_cargoes=len(cargoes),
            n_eligible_pairs=n_eligible,
            n_assigned=0,
            solver="appsi_highs",
            wall_time_s=wall_time,
        )

    solver.load_vars()

    # Group voyages by vessel; sort chronologically within each
    by_vessel: dict[int, list[Voyage]] = {}
    voyage_total = 0.0
    demurrage_total = 0.0

    for v, c in m.E:
        if (pyo.value(m.x[v, c]) or 0.0) > 0.5:
            t_load = float(pyo.value(m.t[v, c]) or 0.0)
            dem_days = float(pyo.value(m.d[v, c]) or 0.0)
            voyage_cost = base_costs[v, c]
            demurrage_cost = demurrage_rate[c] * dem_days
            voyage_total += voyage_cost
            demurrage_total += demurrage_cost
            by_vessel.setdefault(v, []).append(
                Voyage(
                    cargo_id=c,
                    load_start_day=t_load,
                    discharge_complete_day=t_load + voyage_dur[v, c],
                    demurrage_days=dem_days,
                    voyage_cost_usd=voyage_cost,
                    demurrage_cost_usd=demurrage_cost,
                )
            )

    schedules = tuple(
        VesselSchedule(
            vessel_imo=v_imo,
            voyages=tuple(sorted(vs, key=lambda v: v.load_start_day)),
            total_voyage_cost_usd=sum(v.voyage_cost_usd for v in vs),
            total_demurrage_cost_usd=sum(v.demurrage_cost_usd for v in vs),
        )
        for v_imo, vs in sorted(by_vessel.items())
    )

    return Level2Result(
        status="optimal",
        total_cost_usd=voyage_total + demurrage_total,
        voyage_cost_usd=voyage_total,
        demurrage_cost_usd=demurrage_total,
        schedules=schedules,
        n_vessels=len(vessels),
        n_cargoes=len(cargoes),
        n_eligible_pairs=n_eligible,
        n_assigned=sum(len(s.voyages) for s in schedules),
        solver="appsi_highs",
        wall_time_s=wall_time,
    )


def _infeasible_result(
    vessels: list[Vessel], cargoes: list[Cargo], n_eligible: int
) -> Level2Result:
    return Level2Result(
        status="infeasible",
        total_cost_usd=0.0,
        voyage_cost_usd=0.0,
        demurrage_cost_usd=0.0,
        schedules=(),
        n_vessels=len(vessels),
        n_cargoes=len(cargoes),
        n_eligible_pairs=n_eligible,
        n_assigned=0,
        solver="appsi_highs",
        wall_time_s=0.0,
    )
