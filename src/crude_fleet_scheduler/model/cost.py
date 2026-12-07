"""Cost-coefficient utilities for the assignment objective.

Level 1 needs a single number per (vessel, cargo) pair: how much it costs
to use vessel *v* to lift cargo *c*. The cleanest decomposition is:

    total_cost = freight_revenue_loss + fuel_cost + demurrage_risk

But for Level 1 we collapse all of this into a *single* placeholder
function so the model code stays focused on the optimisation structure.
Level 3 replaces this with the full Worldscale-equivalent calculation
(see ``docs/data_sources.md`` §8 for the methodology).

The module exposes:

- :class:`CostFn` protocol — anything callable ``(Vessel, Cargo) -> float``
  satisfies it; tests can pass a hand-built dict-lookup, production code
  passes a richer computation.
- :func:`great_circle_nm` — fast haversine, no canal awareness. Useful as
  a sanity bound and for tests where the optimum should be canal-agnostic.
- :func:`searoute_nm` — real sea-route distance via the ``searoute`` package,
  including canal routing. Cached: repeated calls with the same coordinates
  hit the LRU instead of re-invoking searoute.
- :func:`make_naive_cost` — Level 1 placeholder using great-circle distance.
- :func:`make_searoute_cost` — same shape, using real sea distances. This is
  the production-quality cost for Levels 1 and 2.
"""

from __future__ import annotations

import functools
import math
from collections.abc import Mapping
from typing import Protocol

import searoute as _sr

from crude_fleet_scheduler.domain import Cargo, Port, Vessel


class CostFn(Protocol):
    """Callable signature: ``(vessel, cargo) -> cost in USD``."""

    def __call__(self, vessel: Vessel, cargo: Cargo) -> float: ...


# Earth radius in nautical miles
_EARTH_NM: float = 3440.065


def great_circle_nm(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in nautical miles.

    Cheap, deterministic, no canal awareness. Useful as a *lower bound* on
    real sea distance — for any route that doesn't cross land, the great
    circle is the geodesic. For routes that *do* cross land (Houston to
    East Asia going west across North America, Rotterdam to Singapore
    cutting through the African continent), this number is meaningless.

    Use :func:`searoute_nm` for production cost computation; this stays
    around as a sanity-check baseline and as a fallback when ``searoute``
    is unavailable in a constrained environment.
    """
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlon / 2) ** 2
    )
    return 2 * _EARTH_NM * math.asin(math.sqrt(a))


@functools.lru_cache(maxsize=10_000)
def searoute_nm(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float,
    restrictions: tuple[str, ...] = (),
) -> float:
    """Sea-route distance in nautical miles, computed by ``searoute``.

    Cached at module level: the same (origin, destination, restrictions)
    triple is computed exactly once per process. Build phase typically
    asks for the same port-pair distance many times (once per eligible
    vessel for that cargo); without the cache the build would scale
    O(|V| · |C|) instead of O(|unique pairs|).

    Args:
        lat1, lon1: origin latitude and longitude (decimal degrees).
        lat2, lon2: destination latitude and longitude.
        restrictions: passages forbidden on this voyage. Use the
            ``searoute`` keys: ``"suez"``, ``"panama"``, ``"bosporus"``,
            ``"babalmandab"``, ``"gibraltar"``, ``"ormuz"``, ``"malacca"``,
            ``"sunda"``, ``"chili"``, ``"south_africa"``, ``"northwest"``.
            Empty tuple = upstream defaults (currently only Northwest
            Passage forbidden). Tuple form is required for caching.

    Note: ``searoute`` takes ``[lon, lat]`` order, but this wrapper takes
    ``lat`` first to match :func:`great_circle_nm` and avoid the
    longitude-first footgun.
    """
    route = _sr.searoute(
        [lon1, lat1],
        [lon2, lat2],
        units="naut",
        restrictions=list(restrictions),
    )
    length = route["properties"]["length"]
    return float(length)


def make_naive_cost(
    ports: Mapping[str, Port],
    default_daily_hire_usd: float = 50_000.0,
    speed_knots: float = 14.5,
    port_days: float = 3.0,
) -> CostFn:
    """Build a Level 1 cost function using great-circle distance.

    Kept primarily for tests where the cost should not depend on canal
    routing. For realistic numbers, prefer :func:`make_searoute_cost`.
    """

    def _cost(vessel: Vessel, cargo: Cargo) -> float:
        load = ports[cargo.load_port]
        disch = ports[cargo.discharge_port]
        nm = great_circle_nm(load.latitude, load.longitude, disch.latitude, disch.longitude)
        sea_days = nm / (speed_knots * 24)
        daily = vessel.daily_hire_usd or default_daily_hire_usd
        return (sea_days + port_days) * daily

    return _cost


def make_searoute_cost(
    ports: Mapping[str, Port],
    default_daily_hire_usd: float = 50_000.0,
    speed_knots: float = 14.5,
    port_days: float = 3.0,
    restrictions: tuple[str, ...] = (),
) -> CostFn:
    """Build a Level 1 cost function using real sea-route distance.

    Cost model — same shape as :func:`make_naive_cost`:

        sea_days  = searoute_nm / (speed_knots * 24)
        cost_usd  = (sea_days + port_days) * daily_hire

    Same caveats apply: no fuel curve, no demurrage. Level 3 replaces
    this with the full Worldscale-equivalent calculation, which adds:

    - bunker fuel cost = price · F(speed) · sea_days  (SOS2-linearised)
    - demurrage slack penalty
    - port disbursement costs

    Args:
        ports: registry of ports keyed by UN/LOCODE.
        default_daily_hire_usd: used when vessel has no daily_hire_usd set.
        speed_knots: nominal sailing speed (Worldscale standard is 14.5).
        port_days: total time in port, per voyage. Used for both ends.
        restrictions: canals/passages forbidden for the cost calculation.
            Affects every vessel uniformly — per-vessel restrictions
            (e.g. Suezmax cannot transit Panama laden) are out of scope
            for v1 and live in eligibility, not cost.
    """

    def _cost(vessel: Vessel, cargo: Cargo) -> float:
        load = ports[cargo.load_port]
        disch = ports[cargo.discharge_port]
        nm = searoute_nm(
            load.latitude, load.longitude,
            disch.latitude, disch.longitude,
            restrictions=restrictions,
        )
        sea_days = nm / (speed_knots * 24)
        daily = vessel.daily_hire_usd or default_daily_hire_usd
        return (sea_days + port_days) * daily

    return _cost
