"""Vessel — a tanker available for assignment.

Sized for the two crude-tanker classes in scope: VLCC (~2M bbl, ~300k DWT)
and Suezmax (~1M bbl, ~160k DWT). Aframax and smaller are out of scope per
``docs/overview.md``.

The fuel-curve coefficients ``fuel_alpha`` and ``fuel_beta`` are what the
SOS2 piecewise-linear approximation in :mod:`crude_fleet_scheduler.model`
discretises:

    F(s) ≈ fuel_alpha · s³ + fuel_beta            [MT bunker / day]

with ``s`` in knots. The cubic form follows Kontovas & Psaraftis (2013) and
Stopford (*Maritime Economics*, ch 5). Real-world fits are class-specific
and laden-vs-ballast specific; for the v1 model we carry one curve per
vessel and treat it as laden-leg representative.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


class VesselClass(StrEnum):
    """Crude tanker size classes in scope.

    DWT and parcel-size bands follow standard market convention (Stopford
    ch 14; Clarksons fleet definitions). The model uses the *class* as a
    fast eligibility filter; numerical constraints (DWT vs parcel size,
    draft vs port) use the per-vessel fields.
    """

    VLCC = "VLCC"          # Very Large Crude Carrier — ~200-320k DWT, ~2M bbl parcel
    SUEZMAX = "Suezmax"    # ~120-200k DWT, ~1M bbl parcel, max for Suez Canal laden


class Vessel(BaseModel):
    """A tanker in the operator's fleet.

    Identity: the IMO number is the primary key. It is unique per hull for
    the life of the ship (unlike MMSI, which can change with re-flagging).
    """

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    # --- identity -----------------------------------------------------
    imo: Annotated[int, Field(ge=1_000_000, le=9_999_999)]
    """7-digit IMO number. Globally unique, immutable per hull."""

    name: Annotated[str, Field(min_length=1, max_length=100)]
    """Vessel name. May change over the vessel's life — display only."""

    mmsi: Annotated[int | None, Field(default=None, ge=100_000_000, le=999_999_999)]
    """9-digit MMSI for AIS join. Optional — not all fleet records have it."""

    # --- class & physical capacity ------------------------------------
    vessel_class: VesselClass

    dwt_tonnes: Annotated[float, Field(gt=0, le=400_000)]
    """Deadweight tonnage (metric tonnes). Caps the parcel size the vessel
    can lift. Suezmax range ~120-200k; VLCC ~200-320k."""

    max_draft_m: Annotated[float, Field(gt=0, le=30)]
    """Maximum laden draft (metres). Compared against port ``max_draft_m``
    for berth eligibility. VLCC laden ~22m; Suezmax laden ~17m."""

    # --- speed envelope (knots) ---------------------------------------
    min_speed_knots: Annotated[float, Field(gt=0, le=20)]
    """Slow-steaming floor. Sailing below this is operationally infeasible
    (engine load, fuel atomisation). Typical: 9-10 knots."""

    design_speed_knots: Annotated[float, Field(gt=0, le=25)]
    """Builder's design / service speed. Typical VLCC: 14.5-15 knots."""

    max_speed_knots: Annotated[float, Field(gt=0, le=25)]
    """Maximum sustained speed. Typical VLCC: 16 knots."""

    # --- fuel curve coefficients --------------------------------------
    fuel_alpha: Annotated[float, Field(gt=0)]
    """Cubic coefficient α in F(s) = α·s³ + β. Units: MT/day per knot³.
    Class-specific; fitted from sea-trial or noon-report data."""

    fuel_beta: Annotated[float, Field(ge=0)]
    """Constant offset β in F(s) = α·s³ + β. Units: MT/day. Captures
    auxiliary-engine and hotel load while underway."""

    # --- commercial ---------------------------------------------------
    daily_hire_usd: Annotated[float | None, Field(default=None, gt=0)] = None
    """Time-charter equivalent daily hire (USD/day). Optional — for the
    spot model this can be derived from Worldscale fixtures instead."""

    # --- registry metadata --------------------------------------------
    year_built: Annotated[int | None, Field(default=None, ge=1950, le=2050)] = None
    flag: Annotated[str | None, Field(default=None, min_length=2, max_length=3)] = None
    """ISO 3166 alpha-2 (or alpha-3) country code of registry."""

    # --- invariants ---------------------------------------------------
    @model_validator(mode="after")
    def _speed_envelope_ordered(self) -> Vessel:
        if not (self.min_speed_knots <= self.design_speed_knots <= self.max_speed_knots):
            raise ValueError(
                "speed envelope must satisfy "
                "min_speed_knots <= design_speed_knots <= max_speed_knots; "
                f"got {self.min_speed_knots}, {self.design_speed_knots}, {self.max_speed_knots}"
            )
        return self
