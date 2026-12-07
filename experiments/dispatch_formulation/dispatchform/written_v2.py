"""Hand-written briefs for the ``v2_written`` slice.

Author: written by Claude (AI assistant) in the development session, not by a
dispatcher. **Pending human audit**: each brief is meant to state exactly the
facts beside it, every rule exactly once, with nothing left implicit. A
reviewer should confirm that before these results are quoted. Free-form
wording, indirect phrasing ("Reef can only be worked by Sorrel"), numbers in
words and a few distractor sentences are deliberate.
"""

from __future__ import annotations

from typing import Any

Pair = tuple[str, str]


def _w(sid: str, vessels: list[str], cargoes: list[str], costs: list[list[int]], brief: str,
       rule: str = "exactly_once", cap: int | None = 1, forbid: tuple[Pair, ...] = (),
       require: tuple[Pair, ...] = (), budget: int | None = None) -> dict[str, Any]:  # fmt: skip
    return {
        "scenario_id": f"v2_written-{sid}", "family_id": f"v2_written-{sid}",
        "vessels": vessels, "cargoes": cargoes,
        "cost_usd": {v: dict(zip(cargoes, row, strict=True))
                     for v, row in zip(vessels, costs, strict=True)},
        "brief": brief,
        "facts": {"cargo_rule": rule, "vessel_cap": cap,
                  "forbidden": sorted([list(p) for p in forbid]),
                  "required": sorted([list(p) for p in require]), "budget": budget},
    }  # fmt: skip


WRITTEN: list[dict[str, Any]] = [
    _w(
        "01",
        ["Aster", "Birch"],
        ["East", "West"],
        [[5, 9], [7, 4]],
        "Morning team. Two parcels this week, East and West, and both have to move, each on a "
        "single ship. Aster and Birch are open and can take one parcel each at most. Birch "
        "failed the East terminal's vetting, so she can't go there. Cheapest combination please.",
        forbid=(("Birch", "East"),),
    ),
    _w(
        "02",
        ["Cedar", "Dahlia", "Elm"],
        ["Gulf", "Coast"],
        [[3, 12], [4, 8], [14, 6]],
        "Gulf and Coast are both spot cargoes: we can pass on either if the numbers don't work, "
        "but neither gets split between ships. One cargo per ship. Elm is the only one of our "
        "three cleared for the Gulf berth. Keep the whole thing at 30 dollars or less, and "
        "otherwise go as cheap as we can.",
        rule="at_most_once",
        forbid=(("Cedar", "Gulf"), ("Dahlia", "Gulf")),
        budget=30,
    ),
    _w(
        "03",
        ["Fern", "Gorse"],
        ["North", "South", "Ridge"],
        [[6, 5, 9], [4, 7, 3]],
        "All three cargoes need lifting, each by one ship. Fern and Gorse can each do up to "
        "two. The Ridge receiver insisted on Fern, so Ridge goes on Fern. Lowest total cost.",
        cap=2,
        require=(("Fern", "Ridge"),),
    ),
    _w(
        "04",
        ["Hazel", "Iris", "Juniper"],
        ["Bay", "Cape", "Inlet"],
        [[8, 6, 9], [2, 11, 12], [7, 5, 4]],
        "Three cargoes, all must ship, one vessel apiece. There is no limit on how many cargoes "
        "a vessel takes. Iris is restricted to Bay: Cape and Inlet are both outside her trading "
        "limits. Minimise cost.",
        cap=None,
        forbid=(("Iris", "Cape"), ("Iris", "Inlet")),
    ),
    _w(
        "05",
        ["Kestrel", "Larch"],
        ["Sound", "Strait"],
        [[6, 5], [7, 6]],
        "Sound and Strait both have to be lifted, one ship each, and neither ship can take "
        "both. Our budget for the pair is 10 USD all-in and that is a hard limit. Find the "
        "cheapest plan.",
        budget=10,
    ),
    _w(
        "06",
        ["Maple", "Nettle", "Oak"],
        ["Delta", "Harbour"],
        [[3, 2], [9, 4], [8, 7]],
        "We don't have to take both cargoes, but whatever we take goes on a single ship, and no "
        "ship takes two. Oak is fixed on Delta. Maple must not be used for Harbour. Go for the "
        "cheapest option.",
        rule="at_most_once",
        forbid=(("Maple", "Harbour"),),
        require=(("Oak", "Delta"),),
    ),
    _w(
        "07",
        ["Poplar", "Quince", "Rowan", "Sorrel"],
        ["Point", "Reef", "East"],
        [[4, 9, 6], [5, 8, 7], [3, 7, 8], [9, 2, 5]],
        "Three cargoes, all to be lifted, each on one vessel; no vessel takes more than one. "
        "Reef can only be worked by Sorrel. Please find the lowest-cost allocation.",
        forbid=(("Poplar", "Reef"), ("Quince", "Reef"), ("Rowan", "Reef")),
    ),
    _w(
        "08",
        ["Thistle", "Aster"],
        ["West", "Gulf", "Bay"],
        [[4, 6, 5], [3, 7, 9]],
        "None of these three cargoes is mandatory, and a cargo never goes on two ships. Either "
        "ship can take as many as needed. Spend at most 12. Cheapest plan wins.",
        rule="at_most_once",
        cap=None,
        budget=12,
    ),
    _w(
        "09",
        ["Birch", "Cedar", "Dahlia"],
        ["North", "South", "Coast"],
        [[7, 3, 8], [2, 6, 4], [1, 9, 5]],
        "All three cargoes must go, each on exactly one ship, and no ship takes more than two. "
        "North can only go on Birch. Birch also has South; that is agreed with the charterer. "
        "Minimise total freight.",
        cap=2,
        forbid=(("Cedar", "North"), ("Dahlia", "North")),
        require=(("Birch", "South"),),
    ),
    _w(
        "10",
        ["Elm", "Fern"],
        ["Cape", "Inlet"],
        [[3, 4], [6, 2]],
        "Cape and Inlet both ship, one vessel each, one cargo per vessel. Inlet is Fern's; Elm "
        "is not allowed there. Lowest cost.",
        forbid=(("Elm", "Inlet"),),
        require=(("Fern", "Inlet"),),
    ),
    _w(
        "11",
        ["Gorse", "Hazel", "Iris"],
        ["Ridge", "Bay"],
        [[5, 4], [3, 8], [6, 5]],
        "Ridge and Bay must both be covered, one ship per cargo and one cargo per ship. Hazel "
        "cannot load for Bay. Iris's owners would like her kept busy, but that is not a "
        "requirement. Total cost no more than 9. Cheapest feasible plan.",
        forbid=(("Hazel", "Bay"),),
        budget=9,
    ),
    _w(
        "12",
        ["Juniper", "Kestrel", "Larch", "Maple"],
        ["Sound", "Strait", "Delta", "Harbour"],
        [[2, 3, 6, 7], [5, 4, 1, 8], [6, 6, 5, 3], [4, 7, 8, 6]],
        "Four cargoes, all to be lifted, each by one ship; any ship may do two but not more. "
        "Juniper can do neither Sound nor Strait. Kestrel can't go to Delta. Harbour is already "
        "promised to Larch. Our ceiling is 25 for the lot. Cheapest plan within all that.",
        cap=2,
        forbid=(("Juniper", "Sound"), ("Juniper", "Strait"), ("Kestrel", "Delta")),
        require=(("Larch", "Harbour"),),
        budget=25,
    ),
    _w(
        "13",
        ["Nettle", "Oak"],
        ["Point", "Reef", "East"],
        [[2, 3, 4], [3, 2, 5]],
        "Point, Reef and East all have to ship, each on one vessel. Each vessel is limited to "
        "one cargo. Minimise cost.",
    ),
    _w(
        "14",
        ["Poplar", "Quince", "Rowan"],
        ["West", "Gulf", "Coast"],
        [[3, 4, 5], [6, 2, 7], [8, 9, 1]],
        "Cargoes are optional and none may be split across two ships; each ship takes one cargo "
        "at most. Two fixtures are already firm: Quince has Gulf, Rowan has Coast. Poplar may "
        "not be used for West. Cheapest plan please.",
        rule="at_most_once",
        forbid=(("Poplar", "West"),),
        require=(("Quince", "Gulf"), ("Rowan", "Coast")),
    ),
    _w(
        "15",
        ["Sorrel", "Thistle", "Aster"],
        ["Bay", "Cape"],
        [[2, 3], [4, 1], [5, 6]],
        "Bay and Cape both have to be lifted, each by a single ship; there is no cap on how many "
        "cargoes one ship takes. Bay is Aster-only. Aster, for her part, is not cleared for "
        "Cape. Minimise total cost.",
        cap=None,
        forbid=(("Sorrel", "Bay"), ("Thistle", "Bay"), ("Aster", "Cape")),
    ),
    _w(
        "16",
        ["Birch", "Cedar"],
        ["Inlet", "Sound"],
        [[3, 6], [5, 4]],
        "Both cargoes move, one per ship, and a ship takes one cargo only. Weather on the Inlet "
        "approach is poor this week but the berth is open. Budget 8 dollars maximum. Lowest "
        "total.",
        budget=8,
    ),
    _w(
        "17",
        ["Dahlia", "Elm", "Fern", "Gorse", "Hazel"],
        ["North", "South", "East", "West"],
        [[3, 4, 5, 6], [2, 7, 8, 3], [6, 3, 4, 5], [4, 6, 2, 1], [5, 5, 3, 7]],
        "None of the four cargoes is compulsory and none may be double-booked; one cargo per "
        "ship. Firm: Elm takes North and Gorse takes West. Dahlia and Fern are both barred from "
        "South, and Hazel cannot take East. Choose the cheapest plan.",
        rule="at_most_once",
        forbid=(("Dahlia", "South"), ("Fern", "South"), ("Hazel", "East")),
        require=(("Elm", "North"), ("Gorse", "West")),
    ),
    _w(
        "18",
        ["Iris", "Juniper", "Kestrel"],
        ["Ridge", "Delta", "Harbour"],
        [[4, 5, 6], [3, 7, 2], [6, 1, 5]],
        "Ridge, Delta and Harbour all need a ship, one ship each; a ship may combine two of them "
        "but not all three. Total budget: twelve dollars. We want the cheapest plan.",
        cap=2,
        budget=12,
    ),
    _w(
        "19",
        ["Larch", "Maple"],
        ["Strait", "Point", "Reef"],
        [[3, 4, 5], [6, 2, 4]],
        "Strait, Point and Reef must all be lifted, each by one vessel, and each vessel can "
        "take two at most. Maple is down for Strait. Larch is not permitted at Point. "
        "Cheapest plan.",
        cap=2,
        forbid=(("Larch", "Point"),),
        require=(("Maple", "Strait"),),
    ),
    _w(
        "20",
        ["Nettle", "Oak", "Poplar"],
        ["Coast", "Bay"],
        [[1, 2], [3, 4], [5, 6]],
        "Coast and Bay both have to ship, each on one vessel, one cargo per vessel. None of "
        "Nettle, Oak or Poplar can berth at Coast. Minimise cost.",
        forbid=(("Nettle", "Coast"), ("Oak", "Coast"), ("Poplar", "Coast")),
    ),
]
