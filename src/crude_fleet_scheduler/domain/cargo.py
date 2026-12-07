"""Cargo — a parcel of crude that needs to be lifted within a laycan window.

Cargoes are the *demand* side of the assignment problem. Each cargo
binds a load port, a discharge port, a parcel size, and a time window
(``laycan_start`` / ``laycan_end``) within which the nominated vessel
must tender Notice of Readiness at the load port.

Time semantics:

- **Laycan** = "laydays cancelling". The window in which the vessel must
  arrive at the load port. Arrival before ``laycan_start`` means the
  vessel waits (typically at owner's expense). Arrival after
  ``laycan_end`` gives the charterer the right to cancel — modelled in
  the MILP as a hard upper bound on arrival time.
- **Demurrage** = compensation owed by the charterer if cargo operations
  exceed the agreed laytime. In the v1 model we represent it as a
  per-day penalty multiplied by a continuous slack variable; see
  ``docs/formulation.md``.

Cargoes are synthesised from EIA petroleum trade-flow data following
industry parcel conventions — real chartering fixtures are confidential.
The model handles real fixtures identically.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Cargo(BaseModel):
    """A single crude parcel awaiting vessel nomination."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    # --- identity -----------------------------------------------------
    cargo_id: Annotated[str, Field(min_length=1, max_length=64)]
    """Stable identifier. For synthetic cargoes: ``SYN-<seq>``. For real
    fixtures: charterer's reference (e.g. ``TRAFI-2026-04-USG-NWE-01``)."""

    grade: Annotated[str, Field(min_length=1, max_length=64)]
    """Crude grade name, free-form (``WTI Midland``, ``Mars``, ``Forties``,
    ``Bonny Light``, …). Affects vessel compatibility marginally (sour vs
    sweet coating, heating coils for waxy grades) — captured in v2 if at
    all. v1 ignores grade in eligibility checks."""

    # --- physical -----------------------------------------------------
    parcel_size_bbl: Annotated[float, Field(gt=0, le=2_500_000)]
    """Parcel size in barrels. Standard parcels: VLCC ≈ 2,000,000 bbl;
    Suezmax ≈ 1,000,000 bbl. Vessel eligibility requires
    ``parcel_size_bbl <= dwt_to_bbl(vessel.dwt_tonnes, grade_density)``.
    The conversion factor lives in the data layer, not here."""

    # --- routing ------------------------------------------------------
    load_port: Annotated[str, Field(pattern=r"^[A-Z]{2}[A-Z0-9]{3}$")]
    discharge_port: Annotated[str, Field(pattern=r"^[A-Z]{2}[A-Z0-9]{3}$")]
    """UN/LOCODEs. Resolved against the ``Port`` registry at model-build
    time; no FK enforcement at the schema level."""

    # --- time window --------------------------------------------------
    laycan_start: datetime
    laycan_end: datetime
    """Inclusive window for arrival at the load port. UTC. The MILP
    treats early arrival as feasible (with waiting cost) and late
    arrival as infeasible."""

    # --- commercial ---------------------------------------------------
    demurrage_rate_usd_per_day: Annotated[float, Field(ge=0)]
    """Penalty rate applied per day of demurrage slack. Typical 2026
    market: ~30-50k USD/day for Suezmax, ~50-80k for VLCC."""

    freight_rate_usd_per_mt: Annotated[float | None, Field(default=None, gt=0)] = None
    """Realised freight rate in USD per metric tonne. Optional — when
    absent, the data layer derives it from Worldscale points and the
    flat rate for the trade route."""

    worldscale_points: Annotated[float | None, Field(default=None, gt=0)] = None
    """Worldscale percentage (e.g. ``WS 75`` -> 75.0). Optional sibling
    of ``freight_rate_usd_per_mt`` — at least one of the two should be
    supplied when the cargo is used in cost-minimising scenarios."""

    # --- invariants ---------------------------------------------------
    @model_validator(mode="after")
    def _laycan_window_ordered(self) -> Cargo:
        if self.laycan_end <= self.laycan_start:
            raise ValueError(
                "laycan_end must be strictly after laycan_start; "
                f"got start={self.laycan_start.isoformat()}, end={self.laycan_end.isoformat()}"
            )
        return self

    @model_validator(mode="after")
    def _load_and_discharge_distinct(self) -> Cargo:
        if self.load_port == self.discharge_port:
            raise ValueError(
                f"load_port and discharge_port must differ; both = {self.load_port}"
            )
        return self
