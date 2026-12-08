"""Held-out phrasings for the v3 construction study. Never used for training.

The v3 training data says the v2 constructions (permissions, "only X",
grouped bans, coreference, distractors, restatements) with the
:data:`briefs_v2.V2` bank. The v3 held-out set says the *same constructions*
with the bank below, so a pass there measures whether the model learned the
construction rather than the sentence. No string here appears in v1 or v2
(a test checks). Written once and frozen before any v3 training run.
"""

from __future__ import annotations

from dispatchform.briefs_v2 import Bank

HELDOUT = Bank(
    cover_exact=[
        "Every cargo is shipped, each on exactly one tanker.",
        "No cargo stays ashore, and no cargo is shared between tankers.",
        "Each cargo must be given to one tanker; skipping a cargo is not an option.",
    ],
    cover_optional=[
        "Cargoes can be left out of the programme, but a cargo that sails uses one tanker.",
        "It is acceptable not to ship a cargo; shipping one cargo on two tankers is not.",
        "Not every cargo has to sail, and none sails on more than one tanker.",
    ],
    cap={
        1: [
            "A tanker can be given one cargo, never two.",
            "Tankers run single-cargo voyages this time: at most one cargo each.",
        ],
        2: [
            "Every tanker has space for two cargoes at the very most.",
            "Three cargoes on one tanker is too many; two is fine.",
        ],
    },
    uncapped=[
        "A tanker may be loaded with as many cargoes as needed.",
        "We place no limit on the number of cargoes per tanker.",
    ],
    budget=[
        "Spending is capped at {b} US dollars.",
        "{b} USD is the most we can spend on the whole programme.",
        "Our budget for the programme is {b} USD, which cannot be exceeded.",
    ],
    objective=[
        "Of the plans that satisfy all this, choose the one with the smallest total cost.",
        "The goal is to spend as little as possible.",
        "Please find the minimum-cost assignment.",
    ],
    ban_one=[
        "{v} is not permitted to carry {c}.",
        "{c} cannot be assigned to {v}.",
        "Keep {c} off {v}.",
        "{v} is unable to take {c}.",
    ],
    ban_vessel_many=[
        "{v} must not be given {cs_or}.",
        "{cs} must all stay off {v}.",
    ],
    ban_cargo_many=[
        "{c} cannot go on {vs_or}.",
        "{vs} are each barred from {c}.",
    ],
    only=[
        "No tanker other than {vs_or} may take {c}.",
        "{c} may be carried by {vs_or} only.",
    ],
    require_one=[
        "{c} goes on {v}; that is fixed.",
        "{v} is confirmed for {c}.",
        "It has been agreed that {v} carries {c}.",
    ],
    require_vessel_many=["{v} is confirmed for each of {cs}."],
    coref=[
        "{v} is confirmed for {c}, but it cannot be given {c2}.",
        "It has been agreed that {v} carries {c}; {c2}, however, is not allowed on it.",
    ],
    distractors=[
        "{v} is due for a hull inspection in the spring.",
        "Port congestion at {c} has eased.",
        "The charterer for {c} prefers morning berthing.",
        "Freight rates are stable this month.",
        "{v} has a new master on board.",
        "The agents at {c} have confirmed berth availability.",
    ],
    permission=[
        "{v} may carry {c}.",
        "There is no objection to {v} taking {c}.",
        "{c} on {v} would be acceptable.",
    ],
    restate=["Reminder: {rule}", "Note again: {rule}"],
)
