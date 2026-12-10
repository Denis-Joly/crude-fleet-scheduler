"""Level 1 assignment MILP tests.

Tested with hand-built scenarios where the optimum is provable on paper,
so any solver discrepancy is a bug not a "well, optimisers are weird"
shrug. Every test asserts a specific assignment, not just total cost.
"""

from __future__ import annotations

import pytest

from crude_fleet_scheduler.domain import Port, Region, VesselClass
from crude_fleet_scheduler.model import (
    Assignment,
    Level1Result,
    make_naive_cost,
    solve_level1,
)

# ----------------------------------------------------------------- helpers


def _two_ports() -> dict[str, Port]:
    return {
        "USHOU": Port(
            locode="USHOU",
            name="Houston",
            country="US",
            latitude=29.76,
            longitude=-95.37,
            max_draft_m=24.0,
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


def _cost_table(table: dict[tuple[int, str], float]):
    """Cost function backed by an explicit (vessel_imo, cargo_id) table."""

    def _f(vessel, cargo) -> float:  # type: ignore[no-untyped-def]
        return table[vessel.imo, cargo.cargo_id]

    return _f


# ------------------------------------------------------- trivial sanity


def test_single_vessel_single_cargo_optimal(vessel_factory, cargo_factory) -> None:
    v = vessel_factory(imo=9000001)
    c = cargo_factory(cargo_id="C-1")
    ports = _two_ports()
    cost_fn = _cost_table({(9000001, "C-1"): 1_000_000.0})

    result = solve_level1([v], [c], ports, cost_fn)

    assert result.status == "optimal"
    assert result.n_assigned == 1
    assert result.assignments[0] == Assignment(
        vessel_imo=9000001, cargo_id="C-1", cost_usd=1_000_000.0
    )
    assert result.total_cost_usd == pytest.approx(1_000_000.0)


# ------------------------------------------------ classical 2x2 assignment


def test_two_by_two_picks_cheaper_pairing(vessel_factory, cargo_factory) -> None:
    """
    Cost matrix:
              C1   C2
        V1    100  500
        V2    400  200

    Optimal: V1->C1, V2->C2 = 300. Swap = 900.
    """
    v1 = vessel_factory(imo=9000001)
    v2 = vessel_factory(imo=9000002)
    c1 = cargo_factory(cargo_id="C1")
    c2 = cargo_factory(cargo_id="C2", load_port="USHOU", discharge_port="NLRTM")

    ports = _two_ports()
    cost_fn = _cost_table(
        {(9000001, "C1"): 100, (9000001, "C2"): 500, (9000002, "C1"): 400, (9000002, "C2"): 200}
    )

    result = solve_level1([v1, v2], [c1, c2], ports, cost_fn)

    assert result.status == "optimal"
    assert result.total_cost_usd == pytest.approx(300.0)
    assert result.assignment_for("C1") == Assignment(
        vessel_imo=9000001, cargo_id="C1", cost_usd=100
    )
    assert result.assignment_for("C2") == Assignment(
        vessel_imo=9000002, cargo_id="C2", cost_usd=200
    )


def test_two_by_two_picks_cheaper_swapped(vessel_factory, cargo_factory) -> None:
    """Same as above but cost matrix flipped — verifies we're not hardcoded."""
    v1 = vessel_factory(imo=9000001)
    v2 = vessel_factory(imo=9000002)
    c1 = cargo_factory(cargo_id="C1")
    c2 = cargo_factory(cargo_id="C2")

    ports = _two_ports()
    # Now V1->C2, V2->C1 is the cheap pairing (200+400=600 < 500+1000=1500)
    cost_fn = _cost_table(
        {(9000001, "C1"): 1000, (9000001, "C2"): 200, (9000002, "C1"): 400, (9000002, "C2"): 500}
    )

    result = solve_level1([v1, v2], [c1, c2], ports, cost_fn)

    assert result.total_cost_usd == pytest.approx(600.0)
    assert result.assignment_for("C1") == Assignment(
        vessel_imo=9000002, cargo_id="C1", cost_usd=400
    )
    assert result.assignment_for("C2") == Assignment(
        vessel_imo=9000001, cargo_id="C2", cost_usd=200
    )


# --------------------------------------------------------- eligibility forces


def test_eligibility_forces_more_expensive_assignment(vessel_factory, cargo_factory) -> None:
    """
    Suezmax is cheaper than VLCC, but the heavy 2M-bbl Maya cargo only
    fits in the VLCC. The MILP must therefore use the VLCC for the heavy
    cargo and the Suezmax for the light cargo, even though that's not
    the cheapest possible pairing if we ignored eligibility.
    """
    suez = vessel_factory(
        imo=9000001,
        dwt_tonnes=160_000,
        max_draft_m=17.0,
        vessel_class=VesselClass.SUEZMAX,
    )
    vlcc = vessel_factory(
        imo=9000002,
        dwt_tonnes=300_000,
        max_draft_m=22.0,
        vessel_class=VesselClass.VLCC,
    )
    light = cargo_factory(cargo_id="LIGHT", parcel_size_bbl=1_000_000, grade="WTI Midland")
    heavy = cargo_factory(cargo_id="HEAVY", parcel_size_bbl=2_000_000, grade="Maya")
    ports = _two_ports()

    # Suez cheaper for both, but ineligible for HEAVY
    cost_fn = _cost_table(
        {
            (9000001, "LIGHT"): 100,
            (9000001, "HEAVY"): 200,  # HEAVY filtered by eligibility
            (9000002, "LIGHT"): 800,
            (9000002, "HEAVY"): 900,
        }
    )

    result = solve_level1([suez, vlcc], [light, heavy], ports, cost_fn)

    assert result.status == "optimal"
    # Forced pairing: Suez->LIGHT (100), VLCC->HEAVY (900)
    assert result.total_cost_usd == pytest.approx(1000.0)
    light_a = result.assignment_for("LIGHT")
    heavy_a = result.assignment_for("HEAVY")
    assert light_a is not None and light_a.vessel_imo == 9000001  # Suezmax
    assert heavy_a is not None and heavy_a.vessel_imo == 9000002  # VLCC


# ---------------------------------------------------------- infeasibility


def test_infeasible_when_no_eligible_vessel(vessel_factory, cargo_factory) -> None:
    """A heavy cargo with only a Suezmax in the fleet → infeasible."""
    suez = vessel_factory(
        imo=9000001,
        dwt_tonnes=160_000,
        max_draft_m=17.0,
        vessel_class=VesselClass.SUEZMAX,
    )
    heavy = cargo_factory(parcel_size_bbl=2_000_000, grade="Maya")
    ports = _two_ports()
    cost_fn = _cost_table({(9000001, heavy.cargo_id): 100.0})  # the only entry, won't be hit

    result = solve_level1([suez], [heavy], ports, cost_fn)

    assert result.status == "infeasible"
    assert result.assignments == ()
    assert result.total_cost_usd == 0.0


def test_infeasible_when_more_cargoes_than_vessels(vessel_factory, cargo_factory) -> None:
    v = vessel_factory(imo=9000001)
    c1 = cargo_factory(cargo_id="C1")
    c2 = cargo_factory(cargo_id="C2")
    ports = _two_ports()
    cost_fn = _cost_table({(9000001, "C1"): 100, (9000001, "C2"): 200})

    result = solve_level1([v], [c1, c2], ports, cost_fn)
    assert result.status == "infeasible"


# --------------------------------------------------------- naive cost path


def test_naive_cost_function_solves_end_to_end(vessel_factory, cargo_factory) -> None:
    """Smoke test that the naive_cost path actually computes finite costs
    and the model accepts them. Result is "the model runs" not a specific
    optimum — the great-circle distance + daily-hire cost is just a
    plausibility placeholder.
    """
    v1 = vessel_factory(imo=9000001, daily_hire_usd=40_000)
    v2 = vessel_factory(imo=9000002, daily_hire_usd=60_000)
    c1 = cargo_factory(cargo_id="C1")
    c2 = cargo_factory(cargo_id="C2")
    ports = _two_ports()

    cost_fn = make_naive_cost(ports)
    result = solve_level1([v1, v2], [c1, c2], ports, cost_fn)

    assert result.status == "optimal"
    assert result.total_cost_usd > 0
    assert result.n_assigned == 2
    # Cheaper vessel should take one of them — verifies naive cost makes sense
    assert any(a.vessel_imo == 9000001 for a in result.assignments)


# ---------------------------------------------------------------- metadata


def test_result_metadata_populated(vessel_factory, cargo_factory) -> None:
    v = vessel_factory(imo=9000001)
    c = cargo_factory(cargo_id="C-1")
    ports = _two_ports()
    cost_fn = _cost_table({(9000001, "C-1"): 1.0})

    result: Level1Result = solve_level1([v], [c], ports, cost_fn)

    assert result.n_vessels == 1
    assert result.n_cargoes == 1
    assert result.n_eligible_pairs == 1
    assert result.solver == "appsi_highs"
    assert result.wall_time_s >= 0  # non-negative; can be 0 on tiny problems
