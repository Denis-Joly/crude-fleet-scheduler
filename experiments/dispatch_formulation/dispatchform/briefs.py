"""Render scenario facts into an English dispatcher brief.

Every operative rule is stated, including "no vessel limit". Phrasings come
from three disjoint pools: ``train`` (training, held-out-combination slices),
``val`` and ``test`` (the unseen-phrasing slices). ``forbid`` and ``require``
templates are index-aligned minimal pairs ("cannot carry" ↔ "must carry"), so
a counterfactual sibling rendered with the same seed differs in one phrase.
"""

from __future__ import annotations

import random
from typing import Literal

from dispatchform.scenario import Scenario

Pool = Literal["train", "val", "test"]

TEMPLATES: dict[str, dict[Pool, list[str]]] = {
    "cover_exact": {
        "train": [
            "Lift every cargo exactly once.",
            "Each cargo must be carried by exactly one vessel.",
            "Every cargo has to be lifted, and by one vessel only.",
            "All cargoes must be covered, each by a single vessel.",
        ],
        "val": ["Each cargo gets exactly one vessel; none may be skipped."],
        "test": ["Every parcel needs one ship assigned to it, no more and no fewer."],
    },
    "cover_optional": {
        "train": [
            "Each cargo may be lifted at most once; cargoes may be left unassigned.",
            "Cargoes are optional: lift each one at most once.",
            "A cargo can be skipped, but never carried by two vessels.",
            "No cargo should be carried more than once, and none is mandatory.",
        ],
        "val": ["Lifting a cargo is optional, and no cargo goes on more than one vessel."],
        "test": ["Any parcel may stay unassigned, but none can be shared between two ships."],
    },
    "cap": {
        "train": [
            "Each vessel can take at most {limit}.",
            "No vessel may carry more than {limit}.",
            "A vessel lifts {limit} at most.",
            "Vessels are limited to {limit} each.",
        ],
        "val": ["No ship may be given more than {limit}."],
        "test": ["Every ship handles no more than {limit_parcel}."],
    },
    "uncapped": {
        "train": [
            "A vessel may carry any number of cargoes.",
            "There is no limit on how many cargoes one vessel can take.",
            "Vessels can be reused for several cargoes without limit.",
            "Any vessel may lift more than one cargo, with no upper limit.",
        ],
        "val": ["One ship may take on any number of cargoes."],
        "test": ["Ships are uncapped: a single ship may handle every parcel."],
    },
    "forbid": {
        "train": [
            "{v} cannot carry {c}.",
            "{v} must not be assigned {c}.",
            "{v} cannot enter the discharge port for {c}.",
            "Do not put {c} on {v}.",
        ],
        "val": ["{c} is off-limits for {v}."],
        "test": ["{v} is barred from taking the {c} parcel."],
    },
    "require": {
        "train": [
            "{v} must carry {c}.",
            "{v} must be assigned {c}.",
            "{v} has to take the cargo for {c}.",
            "Put {c} on {v}.",
        ],
        "val": ["{c} is reserved for {v}."],
        "test": ["{v} is committed to taking the {c} parcel."],
    },
    "budget": {
        "train": [
            "Total spend must not exceed USD {b}.",
            "Keep total cost at or below USD {b}.",
            "The total budget is USD {b}; do not go over it.",
            "Spend no more than USD {b} overall.",
        ],
        "val": ["Total cost is capped at USD {b}."],
        "test": ["The whole programme must cost USD {b} or less."],
    },
    "objective": {
        "train": [
            "Minimise total cost.",
            "Find the cheapest plan.",
            "Choose the plan with the lowest total cost.",
            "Keep total cost as low as possible.",
        ],
        "val": ["Aim for the least expensive assignment."],
        "test": ["Pick whichever assignment costs least overall."],
    },
}

_LIMIT = {1: ("one cargo", "one parcel"), 2: ("two cargoes", "two parcels")}


def render_brief(s: Scenario, pool: Pool, seed: str) -> str:
    """Deterministic brief for ``s`` from phrasing ``pool`` and ``seed``.

    Random draws depend only on the rule *structure* (not on whether a pair
    rule is forbid or require), keeping counterfactual siblings aligned.
    """
    rng = random.Random(seed)

    def pick(kind: str) -> str:
        options = TEMPLATES[kind][pool]
        return options[rng.randrange(len(options))]

    def pick_pair(kind: str, v: str, c: str) -> str:
        i = rng.randrange(len(TEMPLATES["forbid"][pool]))
        return TEMPLATES[kind][pool][i].format(v=v, c=c)

    rules: list[str] = [pick("cover_exact" if s.cargo_rule == "exactly_once" else "cover_optional")]
    if s.vessel_cap is None:
        rules.append(pick("uncapped"))
    else:
        limit, parcel = _LIMIT[s.vessel_cap]
        rules.append(pick("cap").format(limit=limit, limit_parcel=parcel))
    pair_rules = sorted([(p, "forbid") for p in s.forbidden] + [(p, "require") for p in s.required])
    for (v, c), kind in pair_rules:
        rules.append(pick_pair(kind, v, c))
    if s.budget is not None:
        rules.append(pick("budget").format(b=s.budget))
    rng.shuffle(rules)
    objective = pick("objective")
    return " ".join([objective, *rules] if rng.random() < 0.25 else [*rules, objective])
