"""Cross-check ground truth against the scheduler's own Level 1 MILP.

Level 1 expresses: every cargo exactly once, one cargo per vessel, and pair
exclusions via physical draft eligibility. A port restriction becomes a
discharge port whose draft limit is below the vessel's draft. Scenarios with
required pairs, budgets or exclusions that no draft ordering can express
return ``None`` (not comparable). Used only as a test oracle — never to
score a prediction, because it would silently restore omitted rules.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from crude_fleet_scheduler.domain import Cargo, Port, Region, Vessel, VesselClass
from crude_fleet_scheduler.model import solve_level1
from dispatchform.scenario import Scenario


def _drafts(s: Scenario) -> tuple[dict[str, float], dict[str, float]] | None:
    vessel_draft = {v: 10.0 + sum((v, c) in s.forbidden for c in s.cargoes) for v in s.vessels}
    port_draft = {}
    for c in s.cargoes:
        allowed = [vessel_draft[v] for v in s.vessels if (v, c) not in s.forbidden]
        port_draft[c] = max(allowed, default=9.0)
    for v in s.vessels:
        for c in s.cargoes:
            if ((v, c) in s.forbidden) != (vessel_draft[v] > port_draft[c]):
                return None
    return vessel_draft, port_draft


def level1_optimum(s: Scenario) -> int | str | None:
    """Optimal cost from Level 1, ``None`` if infeasible, ``'n/a'`` if inexpressible."""
    if s.required or s.budget is not None or s.cargo_rule != "exactly_once" or s.vessel_cap != 1:
        return "n/a"
    drafts = _drafts(s)
    if drafts is None:
        return "n/a"
    vessel_draft, port_draft = drafts
    imo = {v: 9_000_001 + i for i, v in enumerate(s.vessels)}
    ports = {
        "USLD0": Port(
            locode="USLD0",
            name="Load",
            country="US",
            latitude=0.0,
            longitude=0.0,
            max_draft_m=30.0,
            region=Region.USG,
        )
    }
    for i, c in enumerate(s.cargoes):
        code = f"NLDS{i}"
        ports[code] = Port(locode=code, name=c, country="NL", latitude=1.0, longitude=float(i),
                           max_draft_m=port_draft[c], region=Region.NWE)  # fmt: skip
    vessels = [
        Vessel(imo=imo[v], name=v, vessel_class=VesselClass.VLCC, dwt_tonnes=300_000.0,
               max_draft_m=vessel_draft[v], min_speed_knots=10.0, design_speed_knots=14.5,
               max_speed_knots=16.0, fuel_alpha=0.02, fuel_beta=8.0)
        for v in s.vessels
    ]  # fmt: skip
    start = datetime(2026, 5, 10, tzinfo=UTC)
    cargoes = [
        Cargo(cargo_id=c, grade="WTI Midland", parcel_size_bbl=1_000_000.0, load_port="USLD0",
              discharge_port=f"NLDS{i}", laycan_start=start, laycan_end=start + timedelta(days=2),
              demurrage_rate_usd_per_day=60_000.0)
        for i, c in enumerate(s.cargoes)
    ]  # fmt: skip
    name = {imo[v]: v for v in s.vessels}
    res = solve_level1(vessels, cargoes, ports, lambda v, c: float(s.cost[name[v.imo], c.cargo_id]))
    if res.status == "infeasible":
        return None
    assert res.status == "optimal", res.status
    return round(res.total_cost_usd)
