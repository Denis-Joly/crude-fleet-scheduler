"""Port — a load or discharge terminal.

Sourced from World Port Index (NGA) for coordinates and drafts. Region tag
is used for fast filtering when building the cargo-vessel eligibility
graph; the actual MILP eligibility check is a numerical draft comparison.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class Region(StrEnum):
    """Coarse trade-region tag.

    Aligned with the project scope in ``docs/overview.md``: US Gulf primary
    load, Northwest Europe / Mediterranean / East Asia primary discharge.
    Other regions are tagged ``OTHER`` so synthetic cargoes outside the
    core trade lanes still validate.
    """

    USG = "US_Gulf"               # Houston, Corpus Christi, Beaumont, etc.
    NWE = "Northwest_Europe"      # Rotterdam, Antwerp, Le Havre, etc.
    MED = "Mediterranean"         # Trieste, Augusta, Sidi Kerir, etc.
    EAS = "East_Asia"             # Ningbo, Yeosu, Singapore, etc.
    WAF = "West_Africa"           # Bonny, Forcados — relevant cross-trades
    AG = "Arabian_Gulf"           # Ras Tanura, Mina al Ahmadi, etc.
    OTHER = "Other"


class Port(BaseModel):
    """A port or terminal capable of loading or discharging crude."""

    model_config = ConfigDict(frozen=True, str_strip_whitespace=True)

    # --- identity -----------------------------------------------------
    locode: Annotated[str, Field(pattern=r"^[A-Z]{2}[A-Z0-9]{3}$")]
    """UN/LOCODE — 5-character: ISO 3166-1 alpha-2 country + 3-char
    location. e.g. ``USHOU`` = Houston, ``NLRTM`` = Rotterdam."""

    name: Annotated[str, Field(min_length=1, max_length=100)]
    country: Annotated[str, Field(pattern=r"^[A-Z]{2}$")]
    """ISO 3166-1 alpha-2 country code. Redundant with the LOCODE prefix
    but kept explicit for downstream filters."""

    # --- geography ----------------------------------------------------
    latitude: Annotated[float, Field(ge=-90, le=90)]
    longitude: Annotated[float, Field(ge=-180, le=180)]

    # --- physical -----------------------------------------------------
    max_draft_m: Annotated[float, Field(gt=0, le=30)]
    """Maximum permitted laden draft at the deepest berth. Constrains
    vessel eligibility — a VLCC at full load (~22m) cannot enter a port
    with ``max_draft_m`` < 22."""

    service_time_hours: Annotated[float, Field(gt=0, le=240)] = 36.0
    """Mean port-stay duration including pilotage, mooring, cargo ops,
    and unmooring. Deterministic for v1; stochastic extension is a known
    limitation per ``docs/overview.md``. Default 36h is a sensible
    crude-terminal placeholder (≈ 1.5 days)."""

    # --- classification -----------------------------------------------
    region: Region

    is_load_port: bool = True
    is_discharge_port: bool = True
    """Most crude terminals can both load and discharge in principle, but
    the dataset distinguishes export-only and import-only facilities.
    Both default true; data-loader sets explicitly."""
