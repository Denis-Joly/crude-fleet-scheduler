"""Shared pytest fixtures.

Factory fixtures for the four core domain types, returning *callables* —
this lets each test override only the fields it cares about while
inheriting realistic defaults. Pattern is "factory_boy lite", without the
dependency.

Example:
    def test_something(vessel_factory):
        big_vlcc = vessel_factory(dwt_tonnes=320_000)
        small_vlcc = vessel_factory(dwt_tonnes=200_000, name="Eagle II")
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from crude_fleet_scheduler.domain import (
    AISRecord,
    Cargo,
    NavStatus,
    Port,
    Region,
    Vessel,
    VesselClass,
)


@pytest.fixture
def vessel_factory() -> Callable[..., Vessel]:
    def _make(**overrides: Any) -> Vessel:
        defaults: dict[str, Any] = dict(
            imo=9876543,
            name="Front Monarch",
            vessel_class=VesselClass.VLCC,
            dwt_tonnes=300_000.0,
            max_draft_m=22.5,
            min_speed_knots=10.0,
            design_speed_knots=14.5,
            max_speed_knots=16.0,
            fuel_alpha=0.02,
            fuel_beta=8.0,
        )
        return Vessel(**(defaults | overrides))

    return _make


@pytest.fixture
def port_factory() -> Callable[..., Port]:
    def _make(**overrides: Any) -> Port:
        defaults: dict[str, Any] = dict(
            locode="USHOU",
            name="Houston",
            country="US",
            latitude=29.76,
            longitude=-95.37,
            max_draft_m=14.0,
            region=Region.USG,
        )
        return Port(**(defaults | overrides))

    return _make


@pytest.fixture
def cargo_factory() -> Callable[..., Cargo]:
    def _make(**overrides: Any) -> Cargo:
        start = datetime(2026, 5, 10, tzinfo=UTC)
        defaults: dict[str, Any] = dict(
            cargo_id="SYN-0001",
            grade="WTI Midland",
            parcel_size_bbl=2_000_000.0,
            load_port="USHOU",
            discharge_port="NLRTM",
            laycan_start=start,
            laycan_end=start + timedelta(days=2),
            demurrage_rate_usd_per_day=60_000.0,
        )
        return Cargo(**(defaults | overrides))

    return _make


@pytest.fixture
def ais_factory() -> Callable[..., AISRecord]:
    def _make(**overrides: Any) -> AISRecord:
        defaults: dict[str, Any] = dict(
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
        return AISRecord(**(defaults | overrides))

    return _make
