"""Reserved phrasings for the v4 RL study. Never used for training or for RL prompts.

RL prompts (``benchmark_v4.rl_pool``) are worded only with trained phrasings
(v1 training templates, :data:`briefs_v2.V2`), so the ``r_wording`` and
``r_both`` held-out slices measure what RL does to wording it never saw. No
string here appears in v1, v2 or v3 (a test checks). Written once and frozen
before any RL run.
"""

from __future__ import annotations

from dispatchform.briefs_v2 import Bank

RESERVED = Bank(
    cover_exact=[
        "All cargoes are to be lifted, and each by a single carrier.",
        "Every cargo gets lifted once; none is dropped and none is split.",
        "We must move every cargo, using exactly one carrier per cargo.",
    ],
    cover_optional=[
        "Lifting a given cargo is up to us, but no cargo is lifted twice.",
        "Any cargo may be dropped from the plan; none is lifted by two carriers.",
        "We are free to leave cargoes behind, though each cargo lifted uses one carrier.",
    ],
    cap={
        1: [
            "Each carrier is limited to a single lifting.",
            "No carrier lifts more than one cargo in this plan.",
        ],
        2: [
            "A carrier may lift up to two cargoes, not more.",
            "Two cargoes per carrier is the limit.",
        ],
    },
    uncapped=[
        "A carrier can lift any number of cargoes.",
        "Carriers have no maximum number of cargoes.",
    ],
    budget=[
        "The plan's total cost has to be {b} USD or lower.",
        "We cannot spend beyond {b} US dollars overall.",
        "Total outlay is limited to {b} dollars.",
    ],
    objective=[
        "Find the valid plan that costs least.",
        "Lowest total cost wins among the plans that fit these rules.",
        "Minimise what the plan costs in total.",
    ],
    ban_one=[
        "{v} may not lift {c}.",
        "{c} is not to be lifted by {v}.",
        "Lifting {c} with {v} is ruled out.",
        "{v} is not cleared for {c}.",
    ],
    ban_vessel_many=[
        "{v} is not cleared for {cs_or}.",
        "{cs} are all ruled out for {v}.",
    ],
    ban_cargo_many=[
        "{c} may not be lifted by {vs_or}.",
        "{vs} are all ruled out for {c}.",
    ],
    only=[
        "{c} can be lifted by {vs_or}, and by no other carrier.",
        "{c} is cleared only for {vs_or}.",
    ],
    require_one=[
        "{v} lifts {c}; this is agreed.",
        "{c} has been booked on {v}.",
        "{v} is booked to lift {c}.",
    ],
    require_vessel_many=["{v} is booked to lift {cs}."],
    coref=[
        "{v} is booked to lift {c}, and it is not cleared for {c2}.",
        "{c} has been booked on {v}; {c2} may not go on it.",
    ],
    distractors=[
        "{v} reported a minor engine issue, since resolved.",
        "Tide windows at {c} are wide this week.",
        "The {c} shipper sent updated documents.",
        "Currency rates have moved little.",
        "{v} will take on fresh water before sailing.",
        "Pilots are available at short notice.",
    ],
    permission=[
        "{v} is cleared for {c}.",
        "Lifting {c} with {v} is an option.",
        "{c} could be lifted by {v}.",
    ],
    restate=["Repeating for clarity: {rule}", "Once again: {rule}"],
)
