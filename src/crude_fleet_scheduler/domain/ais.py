"""AIS record — one position report from the Automatic Identification System.

Source: MarineCadastre.gov GeoParquet exports (US waters, hourly-
decimated). The MILP itself does not consume AIS — these records feed
the data-validation layer that:

- estimates per-vessel speed envelopes and fuel-curve coefficients from
  observed (speed, draft) tuples,
- reconstructs historical voyage timings to validate ``searoute`` ETAs,
- detects port-stay durations to calibrate ``Port.service_time_hours``.

So the schema is loose where the source data is loose (``heading`` is
often unavailable, ``cog`` over a stationary vessel is meaningless) and
strict where the value is critical for downstream computation
(``timestamp``, ``mmsi``, ``latitude/longitude``).
"""

from __future__ import annotations

from datetime import datetime
from enum import IntEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator


class NavStatus(IntEnum):
    """ITU-R M.1371 navigational status codes (subset).

    Full table has 16 entries; we declare the ones that actually appear
    in tanker AIS streams. Other codes pass through as
    :attr:`UNDEFINED` rather than raising — AIS data is dirty and we
    don't want a single bad row to drop the parquet load.
    """

    UNDER_WAY_USING_ENGINE = 0
    AT_ANCHOR = 1
    NOT_UNDER_COMMAND = 2
    RESTRICTED_MANOEUVRABILITY = 3
    CONSTRAINED_BY_DRAFT = 4
    MOORED = 5
    AGROUND = 6
    ENGAGED_IN_FISHING = 7
    UNDER_WAY_SAILING = 8
    AIS_SART = 14
    UNDEFINED = 15


class AISRecord(BaseModel):
    """A single AIS position report.

    Models one row of a MarineCadastre GeoParquet file after type
    coercion. Bulk loading goes through ``polars`` — this Pydantic model
    is for ad-hoc validation, fixtures, and the ingestion test suite,
    not for row-by-row construction over millions of records.
    """

    model_config = ConfigDict(frozen=True)

    # --- identity -----------------------------------------------------
    mmsi: Annotated[int, Field(ge=100_000_000, le=999_999_999)]
    """9-digit Maritime Mobile Service Identity. Joins to
    ``Vessel.mmsi``. Note: MMSIs can be reassigned after re-flagging,
    so a long-running join must scope by date."""

    timestamp: datetime
    """UTC. AIS source provides epoch seconds; converter must produce
    timezone-aware datetimes."""

    # --- position -----------------------------------------------------
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]

    # --- motion -------------------------------------------------------
    sog_knots: Annotated[float, Field(ge=0, le=102.2)]
    """Speed over ground. The AIS spec reserves 102.2 as
    "not available" and 102.3 as "≥102.2". Real tanker SOG never
    exceeds ~20 knots; the wide bound is for source-fidelity, not
    realism."""

    cog_degrees: Annotated[float | None, Field(default=None, ge=0, lt=360)]
    """Course over ground, degrees clockwise from true north. Optional:
    a vessel at anchor reports SOG≈0 and COG is undefined."""

    heading_degrees: Annotated[int | None, Field(default=None, ge=0, le=359)]
    """Heading from gyrocompass. 511 in the raw stream means
    "not available" — the converter should map that to ``None``."""

    # --- physical -----------------------------------------------------
    draught_m: Annotated[float | None, Field(default=None, ge=0, le=25.5)]
    """Reported draft (metres). Master-set, not measured — known to be
    stale or wrong on a non-trivial fraction of records. The fuel-curve
    fit must filter for sensible draft transitions."""

    nav_status: NavStatus = NavStatus.UNDEFINED

    # --- robustness on dirty data -------------------------------------
    @field_validator("nav_status", mode="before")
    @classmethod
    def _coerce_unknown_nav_status(cls, value: int | NavStatus | None) -> NavStatus:
        """AIS feeds occasionally carry status codes outside the spec.

        Map anything we don't recognise to :attr:`NavStatus.UNDEFINED`
        instead of raising — one rogue row should not kill an ingestion
        of millions.
        """
        if value is None:
            return NavStatus.UNDEFINED
        try:
            return NavStatus(int(value))
        except ValueError:
            return NavStatus.UNDEFINED
