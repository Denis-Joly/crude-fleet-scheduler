"""Vessel-cargo eligibility predicates.

A vessel is eligible to lift a cargo iff three physical constraints hold:

1. **Capacity:** the cargo's mass (derived from volume × density) does not
   exceed the vessel's deadweight tonnage.
2. **Load-port draft:** the vessel's laden draft does not exceed the load
   port's maximum permissible draft.
3. **Discharge-port draft:** same, at the discharge port.

This module is pure Python — no solver imports — so it is fast,
deterministic, and unit-testable in isolation. The MILP build phase
calls :func:`eligible_pairs` to enumerate the variable index set; the
model itself never knows what "eligible" means.

Out of scope for v1:
- Grade-vessel coatings (sour-grade compatibility, heating coils).
- Charter-party clauses (laycan width, vessel age caps).
- Operational constraints (last cargo, tank wash time).

These are layered in via additional predicates as the model matures.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping

from crude_fleet_scheduler.domain import Cargo, CrudeGrade, Port, Vessel
from crude_fleet_scheduler.domain.crude_grade import REFERENCE_GRADES, bbl_to_mt


def cargo_mass_mt(cargo: Cargo, grade: CrudeGrade) -> float:
    """Mass (metric tonnes) of a cargo, given its grade's density."""
    return bbl_to_mt(cargo.parcel_size_bbl, grade.density_kg_m3)


def is_eligible(
    vessel: Vessel,
    cargo: Cargo,
    ports: Mapping[str, Port],
    grades: Mapping[str, CrudeGrade] | None = None,
) -> bool:
    """True iff ``vessel`` can physically lift ``cargo``.

    Args:
        vessel: candidate vessel.
        cargo: cargo to lift.
        ports: registry of ports keyed by UN/LOCODE. Must contain both
            ``cargo.load_port`` and ``cargo.discharge_port``.
        grades: registry of crude grades keyed by name. Defaults to
            :data:`REFERENCE_GRADES`. Must contain ``cargo.grade``.

    Raises:
        KeyError: if a required port or grade is not in the registry.
            Eligibility is a *physical* check; missing reference data
            is a programmer error, not an "ineligible" answer.
    """
    grades = grades or REFERENCE_GRADES
    grade = grades[cargo.grade]
    load_port = ports[cargo.load_port]
    discharge_port = ports[cargo.discharge_port]

    # 1. Capacity
    if cargo_mass_mt(cargo, grade) > vessel.dwt_tonnes:
        return False

    # 2. Load-port draft
    if vessel.max_draft_m > load_port.max_draft_m:
        return False

    # 3. Discharge-port draft
    return vessel.max_draft_m <= discharge_port.max_draft_m


def eligible_pairs(
    vessels: Iterable[Vessel],
    cargoes: Iterable[Cargo],
    ports: Mapping[str, Port],
    grades: Mapping[str, CrudeGrade] | None = None,
) -> list[tuple[Vessel, Cargo]]:
    """Enumerate every (vessel, cargo) pair satisfying :func:`is_eligible`."""
    return [
        (v, c)
        for v in vessels
        for c in cargoes
        if is_eligible(v, c, ports, grades)
    ]
