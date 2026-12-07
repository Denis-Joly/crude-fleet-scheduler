"""Domain schema tests.

Covers the four core Pydantic models. The point is to lock in the
*invariants* — fields and bounds will keep shifting through Week 2
ingestion work, but these cross-field rules should hold throughout.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from crude_fleet_scheduler.domain import (
    AISRecord,
    Cargo,
    NavStatus,
    Port,
    Region,
    Vessel,
    VesselClass,
)

# --------------------------------------------------------------------- Vessel


def _vlcc_kwargs() -> dict[str, object]:
    """Realistic VLCC defaults, factored out so tests tweak only one field."""
    return dict(
        imo=9876543,
        name="Front Monarch",
        vessel_class=VesselClass.VLCC,
        dwt_tonnes=300_000,
        max_draft_m=22.5,
        min_speed_knots=10.0,
        design_speed_knots=14.5,
        max_speed_knots=16.0,
        fuel_alpha=0.02,
        fuel_beta=8.0,
    )


def test_vessel_minimal_construction() -> None:
    v = Vessel(**_vlcc_kwargs())
    assert v.imo == 9876543
    assert v.vessel_class is VesselClass.VLCC


def test_vessel_is_frozen() -> None:
    v = Vessel(**_vlcc_kwargs())
    with pytest.raises(ValidationError):
        v.dwt_tonnes = 999_999  # type: ignore[misc]


def test_vessel_imo_must_be_seven_digits() -> None:
    with pytest.raises(ValidationError):
        Vessel(**{**_vlcc_kwargs(), "imo": 999})  # too short
    with pytest.raises(ValidationError):
        Vessel(**{**_vlcc_kwargs(), "imo": 12_345_678})  # too long


def test_vessel_speed_envelope_ordering_enforced() -> None:
    # design > max — invalid
    with pytest.raises(ValidationError, match="speed envelope"):
        Vessel(**{**_vlcc_kwargs(), "design_speed_knots": 17.0})
    # min > design — invalid
    with pytest.raises(ValidationError, match="speed envelope"):
        Vessel(**{**_vlcc_kwargs(), "min_speed_knots": 15.0})


def test_vessel_negative_fuel_alpha_rejected() -> None:
    with pytest.raises(ValidationError):
        Vessel(**{**_vlcc_kwargs(), "fuel_alpha": -1.0})


# ----------------------------------------------------------------------- Port


def test_port_minimal_construction() -> None:
    p = Port(
        locode="USHOU",
        name="Houston",
        country="US",
        latitude=29.76,
        longitude=-95.37,
        max_draft_m=14.0,
        region=Region.USG,
    )
    assert p.locode == "USHOU"
    assert p.service_time_hours == 36.0  # default


def test_port_locode_format_enforced() -> None:
    bad_kwargs = dict(
        name="Bad",
        country="US",
        latitude=0.0,
        longitude=0.0,
        max_draft_m=10.0,
        region=Region.USG,
    )
    with pytest.raises(ValidationError):
        Port(locode="usho", **bad_kwargs)  # too short, lowercase
    with pytest.raises(ValidationError):
        Port(locode="USHOUSTON", **bad_kwargs)  # too long


def test_port_lat_lon_bounds() -> None:
    base = dict(
        locode="USHOU",
        name="Houston",
        country="US",
        max_draft_m=14.0,
        region=Region.USG,
    )
    with pytest.raises(ValidationError):
        Port(**base, latitude=91.0, longitude=0.0)
    with pytest.raises(ValidationError):
        Port(**base, latitude=0.0, longitude=181.0)


# --------------------------------------------------------------------- Cargo


def _cargo_kwargs() -> dict[str, object]:
    start = datetime(2026, 5, 10, tzinfo=UTC)
    return dict(
        cargo_id="SYN-0001",
        grade="WTI Midland",
        parcel_size_bbl=2_000_000,
        load_port="USHOU",
        discharge_port="NLRTM",
        laycan_start=start,
        laycan_end=start + timedelta(days=2),
        demurrage_rate_usd_per_day=60_000,
    )


def test_cargo_minimal_construction() -> None:
    c = Cargo(**_cargo_kwargs())
    assert c.cargo_id == "SYN-0001"
    assert c.freight_rate_usd_per_mt is None  # optional


def test_cargo_laycan_window_must_be_ordered() -> None:
    start = datetime(2026, 5, 10, tzinfo=UTC)
    with pytest.raises(ValidationError, match="laycan_end must be strictly after"):
        Cargo(
            **{
                **_cargo_kwargs(),
                "laycan_start": start,
                "laycan_end": start,  # equal — invalid
            }
        )
    with pytest.raises(ValidationError, match="laycan_end must be strictly after"):
        Cargo(
            **{
                **_cargo_kwargs(),
                "laycan_start": start + timedelta(days=2),
                "laycan_end": start,  # reversed
            }
        )


def test_cargo_load_and_discharge_must_differ() -> None:
    with pytest.raises(ValidationError, match="must differ"):
        Cargo(**{**_cargo_kwargs(), "discharge_port": "USHOU"})


def test_cargo_locode_format_enforced() -> None:
    with pytest.raises(ValidationError):
        Cargo(**{**_cargo_kwargs(), "load_port": "houston"})


# ------------------------------------------------------------------ AISRecord


def _ais_kwargs() -> dict[str, object]:
    return dict(
        mmsi=311_000_123,
        timestamp=datetime(2026, 4, 1, 12, 0, tzinfo=UTC),
        latitude=29.5,
        longitude=-94.5,
        sog_knots=12.3,
        cog_degrees=87.0,
        heading_degrees=89,
        draught_m=21.0,
        nav_status=NavStatus.UNDER_WAY_USING_ENGINE,
    )


def test_ais_minimal_construction() -> None:
    r = AISRecord(**_ais_kwargs())
    assert r.nav_status is NavStatus.UNDER_WAY_USING_ENGINE


def test_ais_nav_status_unknown_code_coerced_to_undefined() -> None:
    """Out-of-spec nav status codes should not break ingestion."""
    r = AISRecord(**{**_ais_kwargs(), "nav_status": 99})
    assert r.nav_status is NavStatus.UNDEFINED


def test_ais_nav_status_none_becomes_undefined() -> None:
    r = AISRecord(**{**_ais_kwargs(), "nav_status": None})
    assert r.nav_status is NavStatus.UNDEFINED


def test_ais_optional_motion_fields() -> None:
    r = AISRecord(
        **{
            **_ais_kwargs(),
            "cog_degrees": None,
            "heading_degrees": None,
            "draught_m": None,
        }
    )
    assert r.cog_degrees is None
    assert r.heading_degrees is None
    assert r.draught_m is None


def test_ais_cog_bounds() -> None:
    # 360 is excluded (lt=360 — wraps to 0)
    with pytest.raises(ValidationError):
        AISRecord(**{**_ais_kwargs(), "cog_degrees": 360.0})


def test_ais_draught_upper_bound() -> None:
    with pytest.raises(ValidationError):
        AISRecord(**{**_ais_kwargs(), "draught_m": 30.0})
