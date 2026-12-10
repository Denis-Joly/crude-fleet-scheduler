"""Eligibility predicate tests.

The model never sees these — it just consumes the (vessel, cargo) pairs
that pass — so any bug here silently produces wrong assignments. Tested
with a deliberate over-emphasis on edge cases.
"""

from __future__ import annotations

import pytest

from crude_fleet_scheduler.domain import REFERENCE_GRADES, Region, VesselClass
from crude_fleet_scheduler.model import (
    cargo_mass_mt,
    eligible_pairs,
    is_eligible,
)

# ---------------------------------------------------------------- helpers


def _ports(houston_draft: float = 14.0, rotterdam_draft: float = 24.0) -> dict:
    from crude_fleet_scheduler.domain import Port

    return {
        "USHOU": Port(
            locode="USHOU",
            name="Houston",
            country="US",
            latitude=29.76,
            longitude=-95.37,
            max_draft_m=houston_draft,
            region=Region.USG,
        ),
        "NLRTM": Port(
            locode="NLRTM",
            name="Rotterdam",
            country="NL",
            latitude=51.95,
            longitude=4.14,
            max_draft_m=rotterdam_draft,
            region=Region.NWE,
        ),
    }


# ----------------------------------------------------------- cargo_mass_mt


def test_cargo_mass_mt_uses_grade_density(cargo_factory) -> None:
    light_cargo = cargo_factory(parcel_size_bbl=1_000_000, grade="WTI Midland")
    heavy_cargo = cargo_factory(parcel_size_bbl=1_000_000, grade="Maya")
    light_mt = cargo_mass_mt(light_cargo, REFERENCE_GRADES["WTI Midland"])
    heavy_mt = cargo_mass_mt(heavy_cargo, REFERENCE_GRADES["Maya"])
    # Same volume; heavy crude is materially heavier
    assert heavy_mt > light_mt
    assert heavy_mt - light_mt == pytest.approx(15_000, abs=2_000)


# ------------------------------------------------------------- is_eligible


def test_eligible_pair_passes_all_checks(vessel_factory, cargo_factory) -> None:
    vessel = vessel_factory(dwt_tonnes=300_000, max_draft_m=22.5)
    cargo = cargo_factory(parcel_size_bbl=2_000_000, grade="WTI Midland")
    ports = _ports(houston_draft=23.0, rotterdam_draft=24.0)
    assert is_eligible(vessel, cargo, ports) is True


def test_dwt_too_small_rejected(vessel_factory, cargo_factory) -> None:
    """Suezmax-sized vessel cannot lift a VLCC parcel of heavy crude."""
    vessel = vessel_factory(
        dwt_tonnes=160_000,
        max_draft_m=17.0,
        vessel_class=VesselClass.SUEZMAX,
    )
    cargo = cargo_factory(parcel_size_bbl=2_000_000, grade="Maya")  # ~290k MT
    ports = _ports(houston_draft=20.0, rotterdam_draft=20.0)
    assert is_eligible(vessel, cargo, ports) is False


def test_load_port_too_shallow_rejected(vessel_factory, cargo_factory) -> None:
    vessel = vessel_factory(dwt_tonnes=300_000, max_draft_m=22.5)
    cargo = cargo_factory(parcel_size_bbl=1_500_000, grade="WTI Midland")
    ports = _ports(houston_draft=14.0, rotterdam_draft=24.0)  # Houston too shallow
    assert is_eligible(vessel, cargo, ports) is False


def test_discharge_port_too_shallow_rejected(vessel_factory, cargo_factory) -> None:
    vessel = vessel_factory(dwt_tonnes=300_000, max_draft_m=22.5)
    cargo = cargo_factory(parcel_size_bbl=1_500_000, grade="WTI Midland")
    ports = _ports(houston_draft=24.0, rotterdam_draft=14.0)  # Rotterdam too shallow
    assert is_eligible(vessel, cargo, ports) is False


def test_capacity_at_exact_boundary(vessel_factory, cargo_factory) -> None:
    """A vessel whose DWT equals the cargo mass exactly is eligible."""
    grade = REFERENCE_GRADES["WTI Midland"]
    # Pick a parcel that yields a mass we can compute
    parcel_bbl = 2_000_000.0
    cargo_mt = cargo_mass_mt(cargo_factory(parcel_size_bbl=parcel_bbl), grade)

    vessel = vessel_factory(dwt_tonnes=cargo_mt, max_draft_m=22.0)
    cargo = cargo_factory(parcel_size_bbl=parcel_bbl, grade="WTI Midland")
    ports = _ports(houston_draft=24.0, rotterdam_draft=24.0)
    assert is_eligible(vessel, cargo, ports) is True


def test_unknown_grade_raises(vessel_factory, cargo_factory) -> None:
    vessel = vessel_factory()
    cargo = cargo_factory(grade="Mystery")
    ports = _ports(houston_draft=24.0, rotterdam_draft=24.0)
    with pytest.raises(KeyError):
        is_eligible(vessel, cargo, ports)


def test_unknown_port_raises(vessel_factory, cargo_factory) -> None:
    vessel = vessel_factory()
    cargo = cargo_factory(load_port="ZZUNK")
    ports = _ports()
    with pytest.raises(KeyError):
        is_eligible(vessel, cargo, ports)


# --------------------------------------------------------- eligible_pairs


def test_eligible_pairs_filters_inelligible(vessel_factory, cargo_factory) -> None:
    suez = vessel_factory(
        imo=9000001,
        dwt_tonnes=160_000,
        max_draft_m=17.0,
        vessel_class=VesselClass.SUEZMAX,
    )
    vlcc = vessel_factory(
        imo=9000002,
        dwt_tonnes=300_000,
        max_draft_m=22.5,
        vessel_class=VesselClass.VLCC,
    )
    light = cargo_factory(cargo_id="C-LIGHT", parcel_size_bbl=1_000_000, grade="WTI Midland")
    heavy = cargo_factory(cargo_id="C-HEAVY", parcel_size_bbl=2_000_000, grade="Maya")
    ports = _ports(houston_draft=23.0, rotterdam_draft=24.0)

    pairs = eligible_pairs([suez, vlcc], [light, heavy], ports)

    # Suezmax can carry the light cargo, not the heavy
    # VLCC can carry both
    pair_keys = {(v.imo, c.cargo_id) for v, c in pairs}
    assert (9000001, "C-LIGHT") in pair_keys
    assert (9000001, "C-HEAVY") not in pair_keys
    assert (9000002, "C-LIGHT") in pair_keys
    assert (9000002, "C-HEAVY") in pair_keys
