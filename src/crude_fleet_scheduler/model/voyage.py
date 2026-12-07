"""Voyage- and ballast-time helpers shared across MILP layers.

Centralised so the cost function and the scheduling MILP cannot drift on
the speed-knots / distance-function / port-days assumptions that drive
both. Anywhere these helpers are not used, the model and its costs are
likely to disagree on what "voyage time" means — which is exactly the
class of bug that produces solutions that look optimal on paper but
violate physical timing.
"""

from __future__ import annotations

from collections.abc import Callable

from crude_fleet_scheduler.model.cost import searoute_nm

DistanceFn = Callable[[float, float, float, float], float]
"""Signature: (lat1, lon1, lat2, lon2) -> nautical miles."""


def voyage_days(
    load_lat: float,
    load_lon: float,
    disch_lat: float,
    disch_lon: float,
    *,
    speed_knots: float = 14.5,
    port_days: float = 3.0,
    distance_fn: DistanceFn = searoute_nm,
) -> float:
    """Total time (days) for a single laden voyage.

    Includes both port stays (loading + discharging) summed into
    ``port_days``. Sea time uses the ``distance_fn`` — defaulting to
    :func:`searoute_nm` so the time and the cost agree on routing.
    """
    nm = distance_fn(load_lat, load_lon, disch_lat, disch_lon)
    return nm / (speed_knots * 24) + port_days


def ballast_days(
    from_lat: float,
    from_lon: float,
    to_lat: float,
    to_lon: float,
    *,
    speed_knots: float = 14.5,
    distance_fn: DistanceFn = searoute_nm,
) -> float:
    """Time (days) for a ballast (empty) leg between two ports.

    No port stay — by convention the discharge time of the prior voyage
    is already counted in :func:`voyage_days`, and the loading time of
    the next voyage starts at ``t_load[v, next]``.
    """
    nm = distance_fn(from_lat, from_lon, to_lat, to_lon)
    return nm / (speed_knots * 24)
