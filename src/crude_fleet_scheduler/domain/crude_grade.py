"""Crude grade properties — density, API gravity, and bbl↔MT conversions.

Why this matters for the MILP: ``Cargo.parcel_size_bbl`` is volume-denominated
but the vessel-capacity constraint ``parcel_mass_mt <= Vessel.dwt_tonnes`` is
mass-denominated. The conversion factor depends on crude grade:

- Light sweet (WTI Midland, ~39° API)  → density ≈ 830 kg/m³
- Heavy sour (Maya, ~22° API)          → density ≈ 920 kg/m³

A 2,000,000-bbl parcel of WTI weighs ~264,000 MT; the same parcel of Maya
weighs ~292,000 MT. On a 300,000-DWT VLCC the second case is feasible but
tight, the first comfortable. Hand-waving this conversion would let the
solver assign cargoes that violate physical capacity in 5-10% of cases.

References:
- API gravity definition: API MPMS Ch 11.1, ASTM D1250.
- Crude assay densities: typical values from EIA / company crude assays;
  these are *representative* not contractual values.
- Volume convention: barrels at 60°F (15.56°C), the trade standard.
"""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator

# 1 US barrel (petroleum) = 158.987294928 litres = 0.158987... m³
BBL_TO_M3: float = 0.158987294928
M3_TO_BBL: float = 1.0 / BBL_TO_M3


def api_to_density_kg_m3(api_gravity: float) -> float:
    """Convert API gravity (degrees) to density at 60°F (kg/m³).

    Definition: API = (141.5 / SG) − 131.5, where SG is specific gravity
    relative to water at 60°F (1000 kg/m³ — the small water-density
    correction is ignored, well within the model's precision).
    """
    sg = 141.5 / (api_gravity + 131.5)
    return sg * 1000.0


def density_kg_m3_to_api(density: float) -> float:
    """Inverse of :func:`api_to_density_kg_m3`."""
    sg = density / 1000.0
    return 141.5 / sg - 131.5


def bbl_to_mt(barrels: float, density_kg_m3: float) -> float:
    """Convert a parcel volume (US barrels) to mass (metric tonnes).

    Mass [MT] = volume [bbl] × ``BBL_TO_M3`` × density [kg/m³] / 1000.
    """
    if barrels < 0:
        raise ValueError(f"barrels must be non-negative, got {barrels}")
    if density_kg_m3 <= 0:
        raise ValueError(f"density must be positive, got {density_kg_m3}")
    return barrels * BBL_TO_M3 * density_kg_m3 / 1000.0


def mt_to_bbl(metric_tonnes: float, density_kg_m3: float) -> float:
    """Inverse of :func:`bbl_to_mt`."""
    if metric_tonnes < 0:
        raise ValueError(f"metric_tonnes must be non-negative, got {metric_tonnes}")
    if density_kg_m3 <= 0:
        raise ValueError(f"density must be positive, got {density_kg_m3}")
    return metric_tonnes * 1000.0 / (BBL_TO_M3 * density_kg_m3)


class CrudeGrade(BaseModel):
    """Reference properties for a named crude grade.

    Frozen value object — a registry constant, not data we mutate.
    Either ``api_gravity`` or ``density_kg_m3`` must be supplied; the
    other is derived if absent.
    """

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    name: Annotated[str, Field(min_length=1, max_length=64)]
    """Conventional grade name as used in trading (``WTI Midland``,
    ``Forties``, ``Bonny Light``, …)."""

    api_gravity: Annotated[float, Field(ge=5, le=60)]
    """Degrees API at 60°F. Range 5-60 covers everything from heavy
    bitumen-blends to ultra-light condensates; crude oil typically
    20-45."""

    density_kg_m3: Annotated[float, Field(gt=600, lt=1100)]
    """Density at 60°F (kg/m³). Derived from ``api_gravity`` if not
    supplied. Bounded loosely — petroleum spec range."""

    sulfur_pct: Annotated[float | None, Field(default=None, ge=0, le=10)] = None
    """Sulphur content (mass %). Optional — informational only.
    < 0.5% is "sweet"; > 0.5% is "sour"."""

    @model_validator(mode="before")
    @classmethod
    def _fill_density_or_api(cls, values: object) -> object:
        if not isinstance(values, dict):
            return values
        api = values.get("api_gravity")
        rho = values.get("density_kg_m3")
        if api is None and rho is None:
            raise ValueError("supply either api_gravity or density_kg_m3")
        if rho is None:
            assert api is not None  # narrowed by guard above
            values["density_kg_m3"] = api_to_density_kg_m3(float(api))
        elif api is None:
            values["api_gravity"] = density_kg_m3_to_api(float(rho))
        return values

    @model_validator(mode="after")
    def _api_density_consistent(self) -> CrudeGrade:
        """If both fields supplied, they must agree to within 1 kg/m³."""
        derived = api_to_density_kg_m3(self.api_gravity)
        if abs(derived - self.density_kg_m3) > 1.0:
            raise ValueError(
                f"api_gravity={self.api_gravity}° implies density "
                f"{derived:.1f} kg/m³, but density_kg_m3={self.density_kg_m3} "
                "— values disagree"
            )
        return self

    def parcel_mt(self, parcel_size_bbl: float) -> float:
        """Mass (MT) of a parcel of this grade with given volume (bbl)."""
        return bbl_to_mt(parcel_size_bbl, self.density_kg_m3)

    @classmethod
    def from_api(
        cls, name: str, api_gravity: float, sulfur_pct: float | None = None
    ) -> CrudeGrade:
        """Build a grade from API gravity, deriving density.

        Use this in registries where API gravity is the canonical input
        — it lets callers (and mypy) see all fields explicitly populated.
        """
        return cls(
            name=name,
            api_gravity=api_gravity,
            density_kg_m3=api_to_density_kg_m3(api_gravity),
            sulfur_pct=sulfur_pct,
        )


# ---------------------------------------------------------------------------
# Reference grades — eight benchmark crudes covering the relevant trade lanes.
# Densities sourced from publicly-available crude assays (EIA, BP statistical
# review, company assays). These are *representative*, not transactional.
# ---------------------------------------------------------------------------

REFERENCE_GRADES: dict[str, CrudeGrade] = {
    g.name: g
    for g in [
        # US Gulf exports (primary load region)
        CrudeGrade.from_api("WTI Midland",    api_gravity=42.0, sulfur_pct=0.24),
        CrudeGrade.from_api("WTS",            api_gravity=32.0, sulfur_pct=1.30),
        CrudeGrade.from_api("Mars",           api_gravity=29.5, sulfur_pct=1.85),
        # North Sea (NWE benchmark)
        CrudeGrade.from_api("Brent",          api_gravity=38.0, sulfur_pct=0.40),
        CrudeGrade.from_api("Forties",        api_gravity=40.0, sulfur_pct=0.56),
        # West Africa (cross-trades into NWE / EAS)
        CrudeGrade.from_api("Bonny Light",    api_gravity=35.0, sulfur_pct=0.16),
        # Russia / Med (Urals — pre-sanctions baseline)
        CrudeGrade.from_api("Urals",          api_gravity=31.0, sulfur_pct=1.40),
        # Heavy benchmark for eligibility-edge testing
        CrudeGrade.from_api("Maya",           api_gravity=22.0, sulfur_pct=3.40),
    ]
}
