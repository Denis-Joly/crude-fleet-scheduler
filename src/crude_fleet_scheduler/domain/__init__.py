"""Domain types — Pydantic models for the four core entities of the scheduler.

These are *value objects*: frozen, validated on construction, equality by content.
They are deliberately solver-agnostic — nothing here imports Pyomo. Pyomo
variables and constraints are built *over* collections of these objects in
:mod:`crude_fleet_scheduler.model`.

Phase 0 sketch — fields and invariants will be revised once Week 2 data
ingestion exposes the real shape of the source data.
"""

from crude_fleet_scheduler.domain.ais import AISRecord, NavStatus
from crude_fleet_scheduler.domain.cargo import Cargo
from crude_fleet_scheduler.domain.crude_grade import (
    REFERENCE_GRADES,
    CrudeGrade,
    api_to_density_kg_m3,
    bbl_to_mt,
    density_kg_m3_to_api,
    mt_to_bbl,
)
from crude_fleet_scheduler.domain.port import Port, Region
from crude_fleet_scheduler.domain.vessel import Vessel, VesselClass

__all__ = [
    "REFERENCE_GRADES",
    "AISRecord",
    "Cargo",
    "CrudeGrade",
    "NavStatus",
    "Port",
    "Region",
    "Vessel",
    "VesselClass",
    "api_to_density_kg_m3",
    "bbl_to_mt",
    "density_kg_m3_to_api",
    "mt_to_bbl",
]
