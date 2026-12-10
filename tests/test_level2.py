"""Level 2 scheduling MILP tests.

The scenarios are hand-built to make the optimum reasoning explicit:
the test docstring states what the right answer is and why, so a future
contributor (or future-me) can audit the assertion against intuition.

Distance and voyage-time are computed via searoute → caching makes this
fast, but the *first* run of a scenario can take ~50ms for the searoute
cold call. That's still fine for unit tests.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest

from crude_fleet_scheduler.domain import Cargo, Port, Region, VesselClass
from crude_fleet_scheduler.model import (
    Level2Result,
    make_searoute_cost,
    solve_level2,
)
from crude_fleet_scheduler.model.voyage import voyage_days

HORIZON_START = datetime(2026, 5, 1, tzinfo=UTC)


# -------------------------------------------------------------- helpers


def _ports() -> dict[str, Port]:
    return {
        "USHOU": Port(
            locode="USHOU",
            name="Houston",
            country="US",
            latitude=29.76,
            longitude=-95.37,
            max_draft_m=23.5,
            region=Region.USG,
        ),
        "NLRTM": Port(
            locode="NLRTM",
            name="Rotterdam",
            country="NL",
            latitude=51.95,
            longitude=4.14,
            max_draft_m=24.0,
            region=Region.NWE,
        ),
    }


def _cargo(
    cargo_factory: Callable[..., Cargo],
    cid: str,
    laycan_open_day: float,
    laycan_close_day: float,
    *,
    demurrage_rate: float = 50_000.0,
) -> Cargo:
    return cargo_factory(
        cargo_id=cid,
        load_port="USHOU",
        discharge_port="NLRTM",
        laycan_start=HORIZON_START + timedelta(days=laycan_open_day),
        laycan_end=HORIZON_START + timedelta(days=laycan_close_day),
        demurrage_rate_usd_per_day=demurrage_rate,
        parcel_size_bbl=1_000_000,
        grade="WTI Midland",
    )


# ----------------------------------------------------- single voyage


def test_single_vessel_single_cargo_loads_within_laycan(vessel_factory, cargo_factory) -> None:
    """One vessel, one cargo, generous laycan window. Optimum: load at
    t = laycan_start (anywhere in the window is feasible — solver
    typically picks the lower bound for cost-tied solutions, but the
    only guarantee is t ∈ [start, end]).
    """
    v = vessel_factory(imo=9000001)
    c = _cargo(cargo_factory, "C-1", laycan_open_day=2, laycan_close_day=5)

    ports = _ports()
    cost_fn = make_searoute_cost(ports)
    result = solve_level2(
        [v],
        [c],
        ports,
        cost_fn,
        horizon_start=HORIZON_START,
        horizon_days=45.0,
    )

    assert result.status == "optimal"
    assert result.demurrage_cost_usd == pytest.approx(0.0)
    assert result.n_assigned == 1
    sched = result.schedule_for(9000001)
    assert sched is not None and len(sched.voyages) == 1
    assert 2.0 - 1e-6 <= sched.voyages[0].load_start_day <= 5.0 + 1e-6
    assert sched.voyages[0].demurrage_days == pytest.approx(0.0, abs=1e-6)


# ---------------------------------------------- vessel reuse: 2 cargoes


def test_one_vessel_does_two_sequential_cargoes(vessel_factory, cargo_factory) -> None:
    """Cargo A loads day 0-2, cargo B loads day 30-36. USHOU→NLRTM is
    ~17 voyage days; ballast back to USHOU is ~14 sea days. So the
    vessel can do A then B with no demurrage:
        t_A ≈ 0-2, completes ≈ 18, ballast 14, ready ≈ 32 → fits B's window.
    B's window keeps a few days of slack: searoute's network changes between
    releases (USHOU→NLRTM is 5,010 nm in 1.5.0, 5,050 nm in 1.6.2), and the
    test is about sequencing, not about a knife-edge arrival.
    Expected: single vessel takes both cargoes, zero demurrage.
    """
    v = vessel_factory(imo=9000001, daily_hire_usd=50_000)
    a = _cargo(cargo_factory, "A", laycan_open_day=0, laycan_close_day=2)
    b = _cargo(cargo_factory, "B", laycan_open_day=30, laycan_close_day=36)

    ports = _ports()
    cost_fn = make_searoute_cost(ports)
    result = solve_level2(
        [v],
        [a, b],
        ports,
        cost_fn,
        horizon_start=HORIZON_START,
        horizon_days=60.0,
    )

    assert result.status == "optimal"
    sched = result.schedule_for(9000001)
    assert sched is not None
    assert len(sched.voyages) == 2
    assert {voy.cargo_id for voy in sched.voyages} == {"A", "B"}
    # Chronological order
    assert sched.voyages[0].cargo_id == "A"
    assert sched.voyages[1].cargo_id == "B"
    # No demurrage on either
    assert sched.total_demurrage_cost_usd == pytest.approx(0.0, abs=1.0)
    # B starts after A's discharge + ballast
    a_disch = sched.voyages[0].discharge_complete_day
    b_load = sched.voyages[1].load_start_day
    assert b_load >= a_disch  # at least the ballast time, but must be ≥ a_disch


# ------------------------------------------------ overlap forces 2 vessels


def test_overlap_forces_two_vessels(vessel_factory, cargo_factory) -> None:
    """Two cargoes with overlapping laycans (day 0-2 each). One vessel
    cannot pick up both within the windows — demurrage on the second
    would be ~17 days at $50k = $850k, vs. using a second vessel for
    one voyage cost ~$870k.

    Outcome depends on which is cheaper. Keep the second vessel cheap
    enough that 2-vessel solution wins. Make demurrage rate very high
    so we don't accidentally land on the demurrage path.
    """
    v1 = vessel_factory(imo=9000001, daily_hire_usd=50_000)
    v2 = vessel_factory(imo=9000002, daily_hire_usd=50_000)
    a = _cargo(cargo_factory, "A", 0, 2, demurrage_rate=500_000)
    b = _cargo(cargo_factory, "B", 0, 2, demurrage_rate=500_000)

    ports = _ports()
    cost_fn = make_searoute_cost(ports)
    result = solve_level2(
        [v1, v2],
        [a, b],
        ports,
        cost_fn,
        horizon_start=HORIZON_START,
        horizon_days=45.0,
    )

    assert result.status == "optimal"
    # Two vessels each take one cargo
    assert {len(s.voyages) for s in result.schedules} == {1}
    assert len(result.schedules) == 2
    assert result.demurrage_cost_usd == pytest.approx(0.0, abs=1.0)


# ---------------------------------------------- demurrage path


def test_late_arrival_incurs_demurrage_when_cheaper_than_extra_vessel(
    vessel_factory,
    cargo_factory,
) -> None:
    """Two cargoes, one vessel — vessel must do both, second one will be
    very late. With low demurrage rate ($1k/day) and no second vessel,
    the only feasible solution is to take the demurrage hit.
    """
    v = vessel_factory(imo=9000001, daily_hire_usd=50_000)
    a = _cargo(cargo_factory, "A", 0, 2, demurrage_rate=1_000)
    b = _cargo(cargo_factory, "B", 0, 2, demurrage_rate=1_000)

    ports = _ports()
    cost_fn = make_searoute_cost(ports)
    result = solve_level2(
        [v],
        [a, b],
        ports,
        cost_fn,
        horizon_start=HORIZON_START,
        horizon_days=60.0,
    )

    assert result.status == "optimal"
    assert result.n_assigned == 2
    sched = result.schedule_for(9000001)
    assert sched is not None and len(sched.voyages) == 2
    # The second voyage must be late
    second = max(sched.voyages, key=lambda v: v.load_start_day)
    assert second.demurrage_days > 0
    assert sched.total_demurrage_cost_usd > 0


# ------------------------------------------------------- horizon limit


def test_voyage_must_finish_within_horizon(vessel_factory, cargo_factory) -> None:
    """Two cargoes that together would push past horizon. Horizon
    forces us to need two vessels.
    """
    v1 = vessel_factory(imo=9000001, daily_hire_usd=50_000)
    v2 = vessel_factory(imo=9000002, daily_hire_usd=50_000)
    # Single-voyage USHOU<->NLRTM round trip is ~31 days. Two on one
    # vessel would need ~62 days; horizon is 45.
    a = _cargo(cargo_factory, "A", 0, 2, demurrage_rate=10_000)
    b = _cargo(cargo_factory, "B", 0, 2, demurrage_rate=10_000)

    ports = _ports()
    cost_fn = make_searoute_cost(ports)
    result = solve_level2(
        [v1, v2],
        [a, b],
        ports,
        cost_fn,
        horizon_start=HORIZON_START,
        horizon_days=45.0,
    )

    assert result.status == "optimal"
    assert len(result.schedules) == 2  # both vessels used
    for s in result.schedules:
        for voy in s.voyages:
            assert voy.discharge_complete_day <= 45.0 + 1e-6


# ------------------------------------------------------- infeasibility


def test_infeasible_when_no_eligible_vessel(vessel_factory, cargo_factory) -> None:
    """A heavy Maya cargo with only Suezmax vessels — no eligible pair."""
    suez = vessel_factory(
        imo=9000001,
        dwt_tonnes=160_000,
        max_draft_m=17.0,
        vessel_class=VesselClass.SUEZMAX,
    )
    heavy = cargo_factory(
        cargo_id="HEAVY",
        parcel_size_bbl=2_000_000,
        grade="Maya",
        load_port="USHOU",
        discharge_port="NLRTM",
        laycan_start=HORIZON_START,
        laycan_end=HORIZON_START + timedelta(days=2),
    )
    ports = _ports()
    cost_fn = make_searoute_cost(ports)
    result = solve_level2(
        [suez],
        [heavy],
        ports,
        cost_fn,
        horizon_start=HORIZON_START,
        horizon_days=45.0,
    )
    assert result.status == "infeasible"


# ------------------------------------------------------- metadata


def test_result_metadata_populated(vessel_factory, cargo_factory) -> None:
    v = vessel_factory(imo=9000001)
    c = _cargo(cargo_factory, "C-1", 0, 5)
    ports = _ports()
    cost_fn = make_searoute_cost(ports)
    result: Level2Result = solve_level2(
        [v],
        [c],
        ports,
        cost_fn,
        horizon_start=HORIZON_START,
        horizon_days=45.0,
    )
    assert result.n_vessels == 1
    assert result.n_cargoes == 1
    assert result.n_eligible_pairs == 1
    assert result.n_assigned == 1
    assert result.solver == "appsi_highs"
    assert result.wall_time_s >= 0


# ------------------------------------------------ voyage_days helper sanity


def test_voyage_days_houston_rotterdam_around_17_days() -> None:
    """USHOU→NLRTM at 14.5 knots over searoute distance ~5000 nm:
    sea time ≈ 5000 / (14.5 · 24) ≈ 14.4 days, plus 3 port days ≈ 17.4 days.
    """
    days = voyage_days(29.76, -95.37, 51.95, 4.14)
    assert 16.0 < days < 19.0
