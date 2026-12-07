"""Crude grade tests — conversion math, grade registry, parcel-mass helper.

The conversions here will be invoked inside the MILP eligibility check, so
the math needs to be right. Cross-check against published assay data:
- WTI ~39.6° API → ~825 kg/m³ at 60°F (EIA assay table)
- Maya ~22° API → ~922 kg/m³ (Pemex assay)
- 1 bbl WTI ≈ 0.131 MT (industry rule of thumb 7.6 bbl/MT)
"""

from __future__ import annotations

from itertools import pairwise

import pytest
from pydantic import ValidationError

from crude_fleet_scheduler.domain import (
    REFERENCE_GRADES,
    CrudeGrade,
    api_to_density_kg_m3,
    bbl_to_mt,
    density_kg_m3_to_api,
    mt_to_bbl,
)

# ----------------------------------------------------------- API ↔ density


def test_api_to_density_known_values() -> None:
    # Pure water at 10° API: SG = 141.5/(10+131.5) = 1.0 -> 1000 kg/m³
    assert api_to_density_kg_m3(10.0) == pytest.approx(1000.0, abs=0.5)
    # WTI ≈ 42° API
    assert api_to_density_kg_m3(42.0) == pytest.approx(815.4, abs=2.0)
    # Maya ≈ 22° API
    assert api_to_density_kg_m3(22.0) == pytest.approx(922.0, abs=2.0)


def test_api_density_round_trip() -> None:
    for api in (15.0, 25.0, 35.0, 45.0):
        rho = api_to_density_kg_m3(api)
        assert density_kg_m3_to_api(rho) == pytest.approx(api, abs=0.01)


# ---------------------------------------------------------- bbl ↔ MT helpers


def test_bbl_to_mt_industry_rule_of_thumb() -> None:
    """7.6 bbl/MT for WTI is the trade rule-of-thumb. Check we're close."""
    rho_wti = api_to_density_kg_m3(42.0)
    mt_per_bbl = bbl_to_mt(1.0, rho_wti)
    bbl_per_mt = 1.0 / mt_per_bbl
    assert bbl_per_mt == pytest.approx(7.7, abs=0.2)


def test_bbl_to_mt_two_million_bbl_vlcc_parcel() -> None:
    """A 2M bbl VLCC parcel:
    - WTI (~830 kg/m³): ~264k MT — fits comfortably in a 300k DWT VLCC
    - Maya (~922 kg/m³): ~293k MT — tight on the same vessel
    """
    rho_wti = REFERENCE_GRADES["WTI Midland"].density_kg_m3
    rho_maya = REFERENCE_GRADES["Maya"].density_kg_m3
    assert bbl_to_mt(2_000_000, rho_wti) == pytest.approx(259_000, abs=5_000)
    assert bbl_to_mt(2_000_000, rho_maya) == pytest.approx(293_000, abs=5_000)


def test_mt_to_bbl_round_trip() -> None:
    rho = 850.0
    for bbl in (100.0, 1_000_000.0, 2_000_000.0):
        mt = bbl_to_mt(bbl, rho)
        assert mt_to_bbl(mt, rho) == pytest.approx(bbl, rel=1e-9)


def test_bbl_to_mt_rejects_negative_volume() -> None:
    with pytest.raises(ValueError):
        bbl_to_mt(-1.0, 850.0)


def test_bbl_to_mt_rejects_zero_density() -> None:
    with pytest.raises(ValueError):
        bbl_to_mt(1000.0, 0.0)


# -------------------------------------------------------------- CrudeGrade


def test_crude_grade_supplies_density_from_api() -> None:
    g = CrudeGrade(name="Test Light", api_gravity=40.0)
    assert g.density_kg_m3 == pytest.approx(api_to_density_kg_m3(40.0), abs=0.5)


def test_crude_grade_supplies_api_from_density() -> None:
    g = CrudeGrade(name="Test", density_kg_m3=850.0)
    assert g.api_gravity == pytest.approx(density_kg_m3_to_api(850.0), abs=0.01)


def test_crude_grade_requires_one_of_api_or_density() -> None:
    with pytest.raises(ValidationError, match="api_gravity or density_kg_m3"):
        CrudeGrade(name="Mystery")  # type: ignore[call-arg]


def test_crude_grade_inconsistent_api_and_density_rejected() -> None:
    # 40° API ≈ 825 kg/m³; supplying 950 should fail
    with pytest.raises(ValidationError, match="disagree"):
        CrudeGrade(name="Wrong", api_gravity=40.0, density_kg_m3=950.0)


def test_crude_grade_parcel_mt_helper() -> None:
    wti = REFERENCE_GRADES["WTI Midland"]
    assert wti.parcel_mt(1_000_000) == pytest.approx(132_000, abs=3_000)


# ---------------------------------------------------------- registry sanity


def test_reference_grades_cover_main_benchmarks() -> None:
    expected = {"WTI Midland", "Brent", "Mars", "Bonny Light", "Maya"}
    assert expected.issubset(REFERENCE_GRADES.keys())


def test_reference_grades_density_ordering_matches_api() -> None:
    """Within the registry, lower API → higher density. Lock it in."""
    grades = sorted(REFERENCE_GRADES.values(), key=lambda g: g.api_gravity)
    for prev, curr in pairwise(grades):
        # Lower API → higher density
        assert prev.density_kg_m3 >= curr.density_kg_m3 - 1.0
