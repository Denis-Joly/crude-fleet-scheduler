"""Illustrative freight quotes and loading windows for the public scheduler."""

from datetime import UTC, datetime, timedelta

from crude_fleet_scheduler.domain import Cargo, Port, Region, Vessel, VesselClass
from crude_fleet_scheduler.model.level2 import Level2Result, solve_level2

DEADLINES = (8, 26, 33)
START = datetime(2026, 1, 1, tzinfo=UTC)
LATE_FEE = 50_000
SPEED = 15
SAILING_DAYS = 14
PORT_DAYS = 2


def vessel(imo, name, size, capacity, draft):
    return Vessel(
        imo=imo,
        name=name,
        vessel_class=size,
        dwt_tonnes=capacity,
        max_draft_m=draft,
        min_speed_knots=10,
        design_speed_knots=SPEED,
        max_speed_knots=16,
        fuel_alpha=0.02,
        fuel_beta=8,
    )


DAWN = vessel(9876543, "Nordic Dawn", VesselClass.VLCC, 300_000, 22)
VOYAGER = vessel(9876555, "Atlantic Voyager", VesselClass.SUEZMAX, 160_000, 17)
FLEET = {ship.imo: ship for ship in (DAWN, VOYAGER)}
QUOTES = {DAWN.imo: 600_000, VOYAGER.imo: 900_000}

PORTS = {
    p.locode: p
    for p in (
        Port(
            locode="USGUL",
            name="Gulf terminal",
            country="US",
            latitude=28,
            longitude=-94,
            max_draft_m=25,
            region=Region.USG,
        ),
        Port(
            locode="NLSEA",
            name="North Sea terminal",
            country="NL",
            latitude=52,
            longitude=4,
            max_draft_m=25,
            region=Region.NWE,
        ),
    )
}


def cargo(label, barrels, first_day, last_day):
    return Cargo(
        cargo_id=label,
        grade="WTI Midland",
        parcel_size_bbl=barrels,
        load_port="USGUL",
        discharge_port="NLSEA",
        laycan_start=START + timedelta(days=first_day),
        laycan_end=START + timedelta(days=last_day),
        demurrage_rate_usd_per_day=LATE_FEE,
    )


def route_nm(lat1, lon1, lat2, lon2):
    return 0 if (lat1, lon1) == (lat2, lon2) else SAILING_DAYS * 24 * SPEED


def plan(deadline: int) -> Level2Result:
    return solve_level2(
        list(FLEET.values()),
        [cargo("Cargo A", 2_000_000, 0, 1), cargo("Cargo B", 900_000, deadline - 1, deadline)],
        PORTS,
        lambda ship, _: QUOTES[ship.imo],
        horizon_start=START,
        horizon_days=55,
        speed_knots=SPEED,
        port_days=PORT_DAYS,
        distance_fn=route_nm,
    )
