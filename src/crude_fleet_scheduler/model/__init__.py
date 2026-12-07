"""MILP model layer.

Three levels of increasing realism (per ``docs/overview.md``):

- :mod:`crude_fleet_scheduler.model.level1` — assignment MILP (this layer).
- ``level2`` — adds laycan windows, demurrage slack, vessel continuity.
- ``level3`` — adds continuous speed with SOS2-linearised fuel cost.

The shared submodules :mod:`eligibility` and :mod:`cost` are reused
across all three levels.
"""

from crude_fleet_scheduler.model.cost import (
    CostFn,
    great_circle_nm,
    make_naive_cost,
    make_searoute_cost,
    searoute_nm,
)
from crude_fleet_scheduler.model.eligibility import (
    cargo_mass_mt,
    eligible_pairs,
    is_eligible,
)
from crude_fleet_scheduler.model.level1 import (
    Assignment,
    Level1Result,
    SolveStatus,
    build_level1,
    solve_level1,
)
from crude_fleet_scheduler.model.level2 import (
    Level2Result,
    VesselSchedule,
    Voyage,
    solve_level2,
)
from crude_fleet_scheduler.model.level3 import (
    Level3Result,
    Level3VesselSchedule,
    Level3Voyage,
    solve_level3,
)
from crude_fleet_scheduler.model.voyage import ballast_days, voyage_days

__all__ = [
    "Assignment",
    "CostFn",
    "Level1Result",
    "Level2Result",
    "Level3Result",
    "Level3VesselSchedule",
    "Level3Voyage",
    "SolveStatus",
    "VesselSchedule",
    "Voyage",
    "ballast_days",
    "build_level1",
    "cargo_mass_mt",
    "eligible_pairs",
    "great_circle_nm",
    "is_eligible",
    "make_naive_cost",
    "make_searoute_cost",
    "searoute_nm",
    "solve_level1",
    "solve_level2",
    "solve_level3",
    "voyage_days",
]
