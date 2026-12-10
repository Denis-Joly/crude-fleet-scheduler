"""Cost-function tests, including searoute integration.

The searoute distances are assertions against the real `searoute` package
(not mocked). The numeric values used in assertions are stable: searoute
1.x has not changed its core distance computation in years, and these
are major shipping lanes whose distances are well-known.
"""

from __future__ import annotations

import time

import pytest

from crude_fleet_scheduler.model import (
    great_circle_nm,
    make_naive_cost,
    make_searoute_cost,
    searoute_nm,
)
from crude_fleet_scheduler.model.cost import searoute_nm as _cached_searoute_nm

# Real port coordinates — used in multiple tests
HOUSTON = (29.76, -95.37)
ROTTERDAM = (51.95, 4.14)
CHIBA = (35.60, 140.10)
SINGAPORE = (1.30, 103.85)


# ----------------------------------------------------------- great_circle_nm


def test_great_circle_self_distance_zero() -> None:
    assert great_circle_nm(*HOUSTON, *HOUSTON) == pytest.approx(0.0, abs=0.001)


def test_great_circle_houston_rotterdam_in_range() -> None:
    """Direct great-circle distance, nominal ~4350 nm.

    Less than the searoute distance (~5000 nm) — the great circle from
    Houston to Rotterdam clips Newfoundland; ships sail around it.
    """
    nm = great_circle_nm(*HOUSTON, *ROTTERDAM)
    assert 4200 < nm < 4500


def test_great_circle_houston_chiba_misleadingly_short() -> None:
    """The great-circle from Houston to Chiba goes OVER North America.

    This is exactly why we need searoute — great-circle here is a
    geometric distance, not a navigable one.
    """
    nm = great_circle_nm(*HOUSTON, *CHIBA)
    # The great circle is ~5500 nm; sea-route via Panama is ~9300 nm.
    assert 5000 < nm < 6000


# --------------------------------------------------------------- searoute_nm


def test_searoute_houston_rotterdam_around_5000_nm() -> None:
    nm = searoute_nm(*HOUSTON, *ROTTERDAM)
    # Direct trans-Atlantic crossing — bounds chosen with margin
    assert 4700 < nm < 5400


def test_searoute_houston_chiba_via_panama() -> None:
    """Houston to Chiba via Panama Canal — typical VLCC routing for USG→Asia."""
    nm = searoute_nm(*HOUSTON, *CHIBA)
    assert 9000 < nm < 9700


def test_searoute_rotterdam_singapore_via_suez() -> None:
    """Rotterdam to Singapore via Suez — primary NWE↔EAS lane."""
    nm = searoute_nm(*ROTTERDAM, *SINGAPORE)
    assert 8000 < nm < 8800


def test_searoute_strictly_longer_than_great_circle_for_canal_route() -> None:
    """For a route requiring canal transit, sea route must exceed great circle.

    Houston→Chiba great circle goes over North America (~5500 nm). Real
    sea route via Panama is ~9300 nm. The ratio should be at least 1.5×.
    """
    gc = great_circle_nm(*HOUSTON, *CHIBA)
    sr = searoute_nm(*HOUSTON, *CHIBA)
    assert sr > gc * 1.5


def test_searoute_panama_blocked_diverts_via_other_route() -> None:
    """Forbidding Panama on Houston→Chiba should yield a longer route."""
    via_panama = searoute_nm(*HOUSTON, *CHIBA)
    panama_blocked = searoute_nm(*HOUSTON, *CHIBA, restrictions=("panama",))
    assert panama_blocked > via_panama


# ---------------------------------------------------------- caching behaviour


def test_searoute_nm_is_cached() -> None:
    """Repeated calls with identical args should hit the LRU cache.

    First call ~30-70ms, cached call <1ms. We use a generous 5ms threshold
    to absorb CI noise — the point is *orders of magnitude* faster, not
    precise timings.
    """
    # Warm the cache with a fresh route (use coords unlikely to be cached)
    coords = (35.5, -75.5, 12.5, -68.0)  # off North Carolina to off Aruba
    _cached_searoute_nm.cache_clear()

    t0 = time.perf_counter()
    first = _cached_searoute_nm(*coords)
    cold_ms = (time.perf_counter() - t0) * 1000

    t0 = time.perf_counter()
    second = _cached_searoute_nm(*coords)
    hot_ms = (time.perf_counter() - t0) * 1000

    assert first == second
    assert hot_ms < 5.0, f"cached call took {hot_ms:.1f}ms — cache miss?"
    assert cold_ms > hot_ms  # cold call must be measurably slower


def test_searoute_nm_cache_distinguishes_restrictions() -> None:
    """Same coords, different restrictions = different cache slots."""
    a = searoute_nm(*HOUSTON, *CHIBA)
    b = searoute_nm(*HOUSTON, *CHIBA, restrictions=("panama",))
    assert a != b


# ------------------------------------------------------- end-to-end cost


def test_make_searoute_cost_produces_sensible_dollar_values(vessel_factory, cargo_factory) -> None:
    """Houston→Rotterdam VLCC voyage at 14.5 knots:

    - Distance: ~5000 nm
    - Sea time: 5000 / (14.5 · 24) ≈ 14.4 days
    - Plus 3 port days = 17.4 days
    - At 50k USD/day = ~870k USD

    Allow a wide range — the point is "this is in the right ballpark".
    """
    from crude_fleet_scheduler.domain import Port, Region

    ports = {
        "USHOU": Port(
            locode="USHOU",
            name="Houston",
            country="US",
            latitude=HOUSTON[0],
            longitude=HOUSTON[1],
            max_draft_m=23.0,
            region=Region.USG,
        ),
        "NLRTM": Port(
            locode="NLRTM",
            name="Rotterdam",
            country="NL",
            latitude=ROTTERDAM[0],
            longitude=ROTTERDAM[1],
            max_draft_m=24.0,
            region=Region.NWE,
        ),
    }
    vessel = vessel_factory(daily_hire_usd=50_000)
    cargo = cargo_factory(load_port="USHOU", discharge_port="NLRTM")

    cost_fn = make_searoute_cost(ports)
    usd = cost_fn(vessel, cargo)
    assert 700_000 < usd < 1_100_000


def test_searoute_cost_higher_than_naive_on_canal_route(vessel_factory, cargo_factory) -> None:
    """For Houston→Chiba, searoute is ~70% longer than great circle, so
    the searoute-based cost must be substantially higher. This is the
    motivation for the swap: naive cost was systematically *under*-stating
    the price of trans-oceanic voyages.
    """
    from crude_fleet_scheduler.domain import Port, Region

    ports = {
        "USHOU": Port(
            locode="USHOU",
            name="Houston",
            country="US",
            latitude=HOUSTON[0],
            longitude=HOUSTON[1],
            max_draft_m=23.0,
            region=Region.USG,
        ),
        "JPCHB": Port(
            locode="JPCHB",
            name="Chiba",
            country="JP",
            latitude=CHIBA[0],
            longitude=CHIBA[1],
            max_draft_m=23.0,
            region=Region.EAS,
        ),
    }
    vessel = vessel_factory(daily_hire_usd=50_000)
    cargo = cargo_factory(load_port="USHOU", discharge_port="JPCHB")

    naive = make_naive_cost(ports)(vessel, cargo)
    real = make_searoute_cost(ports)(vessel, cargo)
    assert real > naive * 1.4  # at least 40% higher
