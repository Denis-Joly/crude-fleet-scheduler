"""Level 3 — speed-optimised scheduling MILP with SOS2 fuel-speed linearisation.

This is the level that justifies the project's architectural decisions:
the SOS2 piecewise-linear approximation of the cubic fuel-speed curve
F(s) = α·s³ + β is the same structural trick used in pytfa for thermodynamic
free-energy linearisation. Different domain, identical formulation.

What's new vs Level 2
---------------------

Level 2 fixed sailing speed at a single nominal value (typically 14.5 kn,
the Worldscale standard). Level 3 makes speed a decision variable and adds
fuel cost to the objective. The classical slow-steaming trade-off
(higher bunker price ↔ slower optimal speed) emerges from the optimisation
rather than being assumed.

The cubic fuel curve makes total bunker per voyage of distance D:
    B(s) = α·s²·D/24 + β·D/(s·24)         [MT bunker, with s in knots]

Both terms are nonlinear in s. We linearise via piecewise-linear
approximation with **SOS2 constraints on the breakpoint weights**.

Linearisation
-------------

Pick N speed breakpoints ``s_0 < s_1 < ... < s_{N-1}`` covering the
vessel's [min_speed_knots, max_speed_knots]. At each breakpoint, two
voyage-level constants are pre-computed (per (v, c) pair):

    T_k    = D[v,c] / (s_k · 24) + port_days       [voyage days]
    B_k    = α[v]·s_k²·D[v,c]/24 + β[v]·D[v,c]/(s_k·24)   [MT]
    cost_k = daily_hire[v]·T_k + bunker_price·B_k          [USD]

Decision: weight λ_k ≥ 0 on breakpoint k, with:
    Σ_k λ_k = x[v, c]                       (sums to 1 when assigned, 0 else)
    {λ_k} forms an SOS2 set                 (at most two ADJACENT λ's nonzero)

Then voyage_time = Σ_k λ_k·T_k and total cost = Σ_k λ_k·cost_k, both linear.

Manual SOS2 encoding
--------------------

Native SOS2 (Pyomo ``SOSConstraint(sos=2)``) is supported by SCIP, CBC,
and Gurobi but **not** by HiGHS. To stay solver-agnostic, we encode SOS2
manually with binary segment indicators z2_k (one per segment, K-1 total):

    Σ_k z2_k = x[v, c]              (exactly one segment active when assigned)
    λ_0          ≤ z2_0
    λ_k          ≤ z2_{k-1} + z2_k     for 1 ≤ k ≤ N-2
    λ_{N-1}      ≤ z2_{N-2}

Equivalent feasible region; weaker LP relaxation than native SOS2
branching, but works on any LP/MIP solver. ``docs/formulation.md`` will
document the benchmark vs. native SOS2 once we add a SCIP path.

Variables (per pair (v, c) ∈ E):
    x[v, c]      binary     assignment (Level 1)
    t[v, c]      ≥ 0        loading start time (Level 2)
    d[v, c]      ≥ 0        demurrage slack (Level 2)
    z[v, c1, c2] binary     sequencing (Level 2)
    λ[v, c, k]   ∈ [0, 1]   speed-breakpoint weight (Level 3)
    z2[v, c, k]  binary     SOS2 segment indicator (Level 3)

Objective:
    min  Σ_(v,c,k) cost_k · λ[v, c, k]   +   Σ_(v,c) rate[c] · d[v, c]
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
from crude_fleet_scheduler.model.cost import searoute_nm
from crude_fleet_scheduler.model.eligibility import eligible_pairs
from crude_fleet_scheduler.model.voyage import DistanceFn, ballast_days

SolveStatus = Literal["optimal", "infeasible", "unbounded", "error", "unknown"]


class Level3Voyage(BaseModel):
    """One laden voyage in a vessel's schedule, with realised speed and bunker."""

    model_config = ConfigDict(frozen=True)

    cargo_id: str
    load_start_day: Annotated[float, Field(ge=0)]
    discharge_complete_day: Annotated[float, Field(ge=0)]
    sailing_speed_knots: Annotated[float, Field(gt=0)]
    sea_days: Annotated[float, Field(ge=0)]
    voyage_days: Annotated[float, Field(ge=0)]
    demurrage_days: Annotated[float, Field(ge=0)]

    daily_hire_cost_usd: Annotated[float, Field(ge=0)]
    bunker_mt: Annotated[float, Field(ge=0)]
    bunker_cost_usd: Annotated[float, Field(ge=0)]
    demurrage_cost_usd: Annotated[float, Field(ge=0)]

    @property
    def total_cost_usd(self) -> float:
        return self.daily_hire_cost_usd + self.bunker_cost_usd + self.demurrage_cost_usd


class Level3VesselSchedule(BaseModel):
    """A vessel's voyages, sorted chronologically, with cost decomposition."""

    model_config = ConfigDict(frozen=True)

    vessel_imo: int
    voyages: tuple[Level3Voyage, ...]
    total_hire_cost_usd: float
    total_bunker_cost_usd: float
    total_demurrage_cost_usd: float

    @property
    def total_cost_usd(self) -> float:
        return (
            self.total_hire_cost_usd
            + self.total_bunker_cost_usd
            + self.total_demurrage_cost_usd
        )


class Level3Result(BaseModel):
    """Result of solving the Level 3 speed-optimised scheduling MILP."""

    model_config = ConfigDict(frozen=True)

    status: SolveStatus
    total_cost_usd: float
    hire_cost_usd: float
    bunker_cost_usd: float
    demurrage_cost_usd: float
    schedules: tuple[Level3VesselSchedule, ...]

    n_vessels: int
    n_cargoes: int
    n_eligible_pairs: int
    n_assigned: int
    n_speed_breakpoints: int
    bunker_price_usd_per_mt: float
    solver: str
    wall_time_s: float

    def schedule_for(self, vessel_imo: int) -> Level3VesselSchedule | None:
        for s in self.schedules:
            if s.vessel_imo == vessel_imo:
                return s
        return None


def _linspace(lo: float, hi: float, n: int) -> list[float]:
    """N evenly-spaced points in [lo, hi] inclusive. Pure Python (no numpy)."""
    if n < 2:
        raise ValueError("need at least 2 breakpoints")
    step = (hi - lo) / (n - 1)
    return [lo + i * step for i in range(n)]


def solve_level3(
    vessels: list[Vessel],
    cargoes: list[Cargo],
    ports: Mapping[str, Port],
    *,
    horizon_start: datetime,
    horizon_days: float = 45.0,
    bunker_price_usd_per_mt: float = 600.0,
    n_speed_breakpoints: int = 5,
    port_days: float = 3.0,
    default_daily_hire_usd: float = 50_000.0,
    grades: Mapping[str, CrudeGrade] | None = None,
    distance_fn: DistanceFn = searoute_nm,
    big_m: float | None = None,
    time_limit_s: float | None = None,
) -> Level3Result:
    """Build and solve the Level 3 MILP with SOS2 fuel-speed linearisation.

    Unlike :func:`solve_level2`, no ``cost_fn`` is accepted: cost is
    intrinsically tied to the chosen speed via daily-hire and bunker
    components, both pre-computed at the breakpoints. This is by design
    — Level 3's whole point is to make speed a decision variable.

    Args:
        vessels: fleet.
        cargoes: cargoes to lift within the horizon.
        ports: registry keyed by UN/LOCODE.
        horizon_start: t = 0 anchor.
        horizon_days: planning horizon length.
        bunker_price_usd_per_mt: VLSFO price. April 2026 typical: ~600 USD/MT.
        n_speed_breakpoints: speed-axis discretisation. 5 captures the
            cubic well; 9 is overkill for typical speed envelopes.
        port_days: total port stay per voyage.
        default_daily_hire_usd: used when ``vessel.daily_hire_usd`` is None.
        grades: crude-grade registry; defaults to ``REFERENCE_GRADES``.
        distance_fn: callable for sea distance; defaults to ``searoute_nm``.
        big_m: override for the Big-M constant.
        time_limit_s: solver wall-time budget.

    Returns:
        :class:`Level3Result` with full per-vessel schedules, including
        the realised sailing speed and bunker tonnes for each voyage.
    """
    pairs = eligible_pairs(vessels, cargoes, ports, grades)
    n_eligible = len(pairs)

    # Trivial infeasibility check
    cargoes_with_candidates = {c.cargo_id for _, c in pairs}
    orphan = {c.cargo_id for c in cargoes} - cargoes_with_candidates
    if orphan:
        return _infeasible_result(
            vessels, cargoes, n_eligible,
            n_speed_breakpoints, bunker_price_usd_per_mt,
        )

    # --- pre-compute breakpoint constants per (v, c, k) -----------------
    K = n_speed_breakpoints
    bp_speeds: dict[tuple[int, str, int], float] = {}
    bp_T: dict[tuple[int, str, int], float] = {}
    bp_bunker: dict[tuple[int, str, int], float] = {}
    bp_hire_cost: dict[tuple[int, str, int], float] = {}
    bp_bunker_cost: dict[tuple[int, str, int], float] = {}
    bp_total_cost: dict[tuple[int, str, int], float] = {}

    laycan_start_d: dict[str, float] = {}
    laycan_end_d: dict[str, float] = {}
    demurrage_rate: dict[str, float] = {}

    for v, c in pairs:
        load = ports[c.load_port]
        disch = ports[c.discharge_port]
        D_nm = distance_fn(load.latitude, load.longitude, disch.latitude, disch.longitude)
        daily = v.daily_hire_usd or default_daily_hire_usd
        speeds = _linspace(v.min_speed_knots, v.max_speed_knots, K)

        for k, s_k in enumerate(speeds):
            sea_days = D_nm / (s_k * 24)
            T_k = sea_days + port_days
            B_k = (
                v.fuel_alpha * s_k * s_k * D_nm / 24.0
                + v.fuel_beta * D_nm / (s_k * 24.0)
            )
            hire_cost_k = daily * T_k
            bunker_cost_k = bunker_price_usd_per_mt * B_k

            bp_speeds[v.imo, c.cargo_id, k] = s_k
            bp_T[v.imo, c.cargo_id, k] = T_k
            bp_bunker[v.imo, c.cargo_id, k] = B_k
            bp_hire_cost[v.imo, c.cargo_id, k] = hire_cost_k
            bp_bunker_cost[v.imo, c.cargo_id, k] = bunker_cost_k
            bp_total_cost[v.imo, c.cargo_id, k] = hire_cost_k + bunker_cost_k

    for c in cargoes:
        laycan_start_d[c.cargo_id] = (
            c.laycan_start - horizon_start
        ).total_seconds() / timedelta(days=1).total_seconds()
        laycan_end_d[c.cargo_id] = (
            c.laycan_end - horizon_start
        ).total_seconds() / timedelta(days=1).total_seconds()
        demurrage_rate[c.cargo_id] = c.demurrage_rate_usd_per_day

    # Same-vessel cargo pairs and ballast times (Level 2 logic)
    cargoes_by_vessel: dict[int, list[Cargo]] = {}
    for v, c in pairs:
        cargoes_by_vessel.setdefault(v.imo, []).append(c)

    ballast: dict[tuple[int, str, str], float] = {}
    for v_imo, cs in cargoes_by_vessel.items():
        for c1, c2 in combinations(cs, 2):
            for src, dst in [(c1, c2), (c2, c1)]:
                p_from = ports[src.discharge_port]
                p_to = ports[dst.load_port]
                ballast[v_imo, src.cargo_id, dst.cargo_id] = ballast_days(
                    p_from.latitude, p_from.longitude,
                    p_to.latitude, p_to.longitude,
                    distance_fn=distance_fn,  # default speed = 14.5 for ballast
                )

    if big_m is None:
        max_T = max(bp_T.values(), default=0.0)
        max_ballast = max(ballast.values(), default=0.0)
        big_m = 2.0 * horizon_days + max_T + max_ballast + 1.0

    # --- build the Pyomo model ------------------------------------------
    m = pyo.ConcreteModel(name="level3_speed_optimised")

    pair_idx = [(v.imo, c.cargo_id) for v, c in pairs]
    m.E = pyo.Set(initialize=pair_idx, dimen=2)

    # Breakpoint indices per pair
    bp_idx = [(v_imo, c_id, k) for (v_imo, c_id) in pair_idx for k in range(K)]
    seg_idx = [(v_imo, c_id, k) for (v_imo, c_id) in pair_idx for k in range(K - 1)]
    m.BP = pyo.Set(initialize=bp_idx, dimen=3)
    m.SEG = pyo.Set(initialize=seg_idx, dimen=3)

    # Sequencing pairs (lex-ordered, like Level 2)
    ordered_triples = [
        (v_imo, c1.cargo_id, c2.cargo_id)
        for v_imo, cs in cargoes_by_vessel.items()
        for c1, c2 in combinations(sorted(cs, key=lambda c: c.cargo_id), 2)
    ]
    m.P = pyo.Set(initialize=ordered_triples, dimen=3)

    # Variables
    m.x = pyo.Var(m.E, domain=pyo.Binary)
    m.t = pyo.Var(m.E, domain=pyo.NonNegativeReals)
    m.d = pyo.Var(m.E, domain=pyo.NonNegativeReals)
    m.z = pyo.Var(m.P, domain=pyo.Binary)
    m.lam = pyo.Var(m.BP, domain=pyo.NonNegativeReals, bounds=(0.0, 1.0))
    m.z2 = pyo.Var(m.SEG, domain=pyo.Binary)

    # Voyage-time expression as a callable — substituted into time-coupling cons
    def voyage_time_expr(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return sum(model.lam[v, c, k] * bp_T[v, c, k] for k in range(K))

    # ---------------- constraints --------------------------------------

    # C1: each cargo lifted exactly once
    cargo_ids = [c.cargo_id for c in cargoes]

    def _cargo_rule(model: pyo.ConcreteModel, c: str) -> pyo.Expression:
        candidates = [v for (v, cc) in model.E if cc == c]
        return sum(model.x[v, c] for v in candidates) == 1

    m.cargo_lifted = pyo.Constraint(cargo_ids, rule=_cargo_rule)

    # C2: laycan-start lower bound
    def _laycan_start_rule(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return model.t[v, c] >= laycan_start_d[c] - big_m * (1 - model.x[v, c])

    m.laycan_start_cons = pyo.Constraint(m.E, rule=_laycan_start_rule)

    # C3: laycan-end upper bound with demurrage slack
    def _laycan_end_rule(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return (
            model.t[v, c]
            <= laycan_end_d[c] + model.d[v, c] + big_m * (1 - model.x[v, c])
        )

    m.laycan_end_cons = pyo.Constraint(m.E, rule=_laycan_end_rule)

    # C4: voyage finishes within horizon
    def _horizon_rule(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return (
            model.t[v, c] + voyage_time_expr(model, v, c)
            <= horizon_days + big_m * (1 - model.x[v, c])
        )

    m.horizon_cons = pyo.Constraint(m.E, rule=_horizon_rule)

    # C5: c1 before c2
    def _seq_c1_first(model: pyo.ConcreteModel, v: int, c1: str, c2: str) -> pyo.Expression:
        return (
            model.t[v, c2]
            >= model.t[v, c1]
            + voyage_time_expr(model, v, c1)
            + ballast[v, c1, c2]
            - big_m * (3 - model.x[v, c1] - model.x[v, c2] - model.z[v, c1, c2])
        )

    m.seq_c1_first = pyo.Constraint(m.P, rule=_seq_c1_first)

    # C6: c2 before c1
    def _seq_c2_first(model: pyo.ConcreteModel, v: int, c1: str, c2: str) -> pyo.Expression:
        return (
            model.t[v, c1]
            >= model.t[v, c2]
            + voyage_time_expr(model, v, c2)
            + ballast[v, c2, c1]
            - big_m * (2 - model.x[v, c1] - model.x[v, c2] + model.z[v, c1, c2])
        )

    m.seq_c2_first = pyo.Constraint(m.P, rule=_seq_c2_first)

    # ---------------- SOS2 manual encoding -----------------------------

    # Σ_k λ_k = x  (sums to 1 if assigned, 0 else)
    def _lam_sum_rule(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return sum(model.lam[v, c, k] for k in range(K)) == model.x[v, c]

    m.lam_sum_cons = pyo.Constraint(m.E, rule=_lam_sum_rule)

    # Σ_k z2_k = x  (one segment active when assigned)
    def _z2_sum_rule(model: pyo.ConcreteModel, v: int, c: str) -> pyo.Expression:
        return sum(model.z2[v, c, k] for k in range(K - 1)) == model.x[v, c]

    m.z2_sum_cons = pyo.Constraint(m.E, rule=_z2_sum_rule)

    # Adjacency: λ_k ≤ z2_{k-1} + z2_k (with edge cases at k=0 and k=K-1)
    def _adjacency_rule(
        model: pyo.ConcreteModel, v: int, c: str, k: int
    ) -> pyo.Expression:
        if k == 0:
            return model.lam[v, c, 0] <= model.z2[v, c, 0]
        if k == K - 1:
            return model.lam[v, c, K - 1] <= model.z2[v, c, K - 2]
        return model.lam[v, c, k] <= model.z2[v, c, k - 1] + model.z2[v, c, k]

    m.adjacency_cons = pyo.Constraint(m.BP, rule=_adjacency_rule)

    # ---------------- objective ----------------------------------------
    m.obj = pyo.Objective(
        expr=(
            sum(bp_total_cost[v, c, k] * m.lam[v, c, k] for (v, c, k) in m.BP)
            + sum(demurrage_rate[c] * m.d[v, c] for (v, c) in m.E)
        ),
        sense=pyo.minimize,
    )

    # ---------------- solve --------------------------------------------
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
        return _infeasible_result(
            vessels, cargoes, n_eligible,
            n_speed_breakpoints, bunker_price_usd_per_mt,
            status=status, wall_time_s=wall_time,
        )

    solver.load_vars()

    # ---------------- extract solution ---------------------------------
    by_vessel: dict[int, list[Level3Voyage]] = {}
    hire_total = 0.0
    bunker_total_cost = 0.0
    demurrage_total = 0.0

    for v_imo, c_id in m.E:
        if (pyo.value(m.x[v_imo, c_id]) or 0.0) <= 0.5:
            continue

        # Realise the SOS2 weighted average across breakpoints
        lams = [float(pyo.value(m.lam[v_imo, c_id, k]) or 0.0) for k in range(K)]
        # Defensive: clip tiny negatives from LP slack
        lams = [max(0.0, x) for x in lams]
        s_realised = sum(lams[k] * bp_speeds[v_imo, c_id, k] for k in range(K))
        T_realised = sum(lams[k] * bp_T[v_imo, c_id, k] for k in range(K))
        bunker_mt_realised = sum(lams[k] * bp_bunker[v_imo, c_id, k] for k in range(K))
        hire_cost_realised = sum(lams[k] * bp_hire_cost[v_imo, c_id, k] for k in range(K))
        bunker_cost_realised = sum(
            lams[k] * bp_bunker_cost[v_imo, c_id, k] for k in range(K)
        )

        sea_days = T_realised - port_days
        t_load = float(pyo.value(m.t[v_imo, c_id]) or 0.0)
        dem_days = float(pyo.value(m.d[v_imo, c_id]) or 0.0)
        dem_cost = demurrage_rate[c_id] * dem_days

        hire_total += hire_cost_realised
        bunker_total_cost += bunker_cost_realised
        demurrage_total += dem_cost

        by_vessel.setdefault(v_imo, []).append(
            Level3Voyage(
                cargo_id=c_id,
                load_start_day=t_load,
                discharge_complete_day=t_load + T_realised,
                sailing_speed_knots=s_realised,
                sea_days=max(0.0, sea_days),
                voyage_days=T_realised,
                demurrage_days=dem_days,
                daily_hire_cost_usd=hire_cost_realised,
                bunker_mt=bunker_mt_realised,
                bunker_cost_usd=bunker_cost_realised,
                demurrage_cost_usd=dem_cost,
            )
        )

    schedules = tuple(
        Level3VesselSchedule(
            vessel_imo=v_imo,
            voyages=tuple(sorted(vs, key=lambda voy: voy.load_start_day)),
            total_hire_cost_usd=sum(v.daily_hire_cost_usd for v in vs),
            total_bunker_cost_usd=sum(v.bunker_cost_usd for v in vs),
            total_demurrage_cost_usd=sum(v.demurrage_cost_usd for v in vs),
        )
        for v_imo, vs in sorted(by_vessel.items())
    )

    return Level3Result(
        status="optimal",
        total_cost_usd=hire_total + bunker_total_cost + demurrage_total,
        hire_cost_usd=hire_total,
        bunker_cost_usd=bunker_total_cost,
        demurrage_cost_usd=demurrage_total,
        schedules=schedules,
        n_vessels=len(vessels),
        n_cargoes=len(cargoes),
        n_eligible_pairs=n_eligible,
        n_assigned=sum(len(s.voyages) for s in schedules),
        n_speed_breakpoints=K,
        bunker_price_usd_per_mt=bunker_price_usd_per_mt,
        solver="appsi_highs",
        wall_time_s=wall_time,
    )


def _infeasible_result(
    vessels: list[Vessel],
    cargoes: list[Cargo],
    n_eligible: int,
    n_speed_breakpoints: int,
    bunker_price_usd_per_mt: float,
    *,
    status: SolveStatus = "infeasible",
    wall_time_s: float = 0.0,
) -> Level3Result:
    return Level3Result(
        status=status,
        total_cost_usd=0.0,
        hire_cost_usd=0.0,
        bunker_cost_usd=0.0,
        demurrage_cost_usd=0.0,
        schedules=(),
        n_vessels=len(vessels),
        n_cargoes=len(cargoes),
        n_eligible_pairs=n_eligible,
        n_assigned=0,
        n_speed_breakpoints=n_speed_breakpoints,
        bunker_price_usd_per_mt=bunker_price_usd_per_mt,
        solver="appsi_highs",
        wall_time_s=wall_time_s,
    )
