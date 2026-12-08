"""Stress-test wording for benchmark v2: the same rules, said in ways v1 never trained on.

Every operative fact is stated exactly once, possibly *grouped* with others:

- grouped bans: "Aster can call at neither East nor West", "Neither Aster nor
  Birch may take East";
- exclusive framing: "Only Birch may take East" (= every other vessel banned
  from East);
- coreference: "Aster must carry East, and it must stay away from West";
- passives and reordering: "East must not be loaded onto Aster";
- new money formats: "$64", "64 dollars", "a ceiling of 64 USD".

The ``distractor`` style adds sentences that must *not* become constraints:
irrelevant operational detail, permissions ("Birch is allowed to take East"
when it is not banned) and restatements of rules already given.

:func:`render_v2` returns the brief and the set of facts it states, and the
builder refuses any brief whose stated facts differ from the scenario's. No
template string here appears in :mod:`dispatchform.briefs` (a test checks).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, fields
from typing import Literal

from dispatchform.scenario import Pair, Scenario

Style = Literal["wording", "distractor"]

COVER_EXACT = [
    "Each cargo has to go out, on one ship and one ship only.",
    "Nothing may be left behind: every cargo is loaded onto precisely one vessel.",
    "All cargoes ship, and no cargo is split across two vessels.",
    "Every cargo requires a vessel, and a single vessel suffices for each.",
]
COVER_OPTIONAL = [
    "Shipping any given cargo is optional, though no cargo can go on two vessels.",
    "We may drop cargoes if that helps; a cargo that ships goes on one vessel only.",
    "Some cargoes can stay ashore. None may be double-booked onto two vessels.",
    "Leaving a cargo unshipped is fine, but each cargo ships at most once.",
]
CAP = {
    1: [
        "Each ship does a single cargo at most.",
        "No vessel gets a second cargo.",
        "One cargo per vessel is the most any ship can handle.",
    ],
    2: [
        "A ship can handle two cargoes but never three.",
        "No vessel is to be loaded with more than a pair of cargoes.",
        "Each vessel has room for up to two cargoes.",
    ],
}
UNCAPPED = [
    "Ships have no cargo limit; one vessel could in principle take everything.",
    "How many cargoes a single vessel takes is not restricted.",
    "There is no per-ship cap on cargoes.",
]
BUDGET = [
    "The total must stay within ${b}.",
    "We have {b} dollars in total and cannot exceed it.",
    "Finance has set a ceiling of {b} USD for the whole plan.",
    "Overall cost may reach {b} USD but not a dollar more.",
]
OBJECTIVE = [
    "Among the acceptable plans, take the cheapest one.",
    "We want the lowest-cost plan that respects all of this.",
    "Cost is what matters: pick the least expensive valid plan.",
]
BAN_ONE = [
    "{c} must not be loaded onto {v}.",
    "It is not acceptable for {v} to carry {c}.",
    "{v} has to stay away from {c}.",
    "Under no circumstances does {c} go on {v}.",
]
BAN_VESSEL_MANY = [
    "{v} can take neither {cs_nor}.",
    "{v} is excluded from {cs}.",
]
BAN_CARGO_MANY = [
    "Neither {vs_nor} may take {c}.",
    "{c} is closed to {vs}.",
]
ONLY = [
    "Only {vs_or} may take {c}.",
    "{c} can go on {vs_or} and on no other vessel.",
]
REQUIRE_ONE = [
    "{c} is to be loaded onto {v}.",
    "We have committed {v} to {c}.",
    "{v} definitely takes {c}.",
]
REQUIRE_VESSEL_MANY = ["{v} has to take {cs}."]
COREF = [
    "{v} definitely takes {c}, and it must stay away from {c2}.",
    "We have committed {v} to {c}; it may not carry {c2}.",
]
DISTRACTORS = [
    "Weather at the load port is fine this week.",
    "{v} came out of dry dock last month.",
    "The {c} receiver has asked for an early arrival, if possible.",
    "Bunker prices are already included in the costs shown.",
    "{v}'s crew change is planned after this programme.",
    "Please reply before noon with the plan.",
]
PERMISSION = [
    "{v} is allowed to take {c}.",
    "{c} may go on {v} if that turns out cheapest.",
    "Nothing prevents {v} from carrying {c}.",
]
RESTATE = ["To repeat: {rule}", "As already said: {rule}"]


@dataclass(frozen=True)
class Bank:
    """One set of phrasings per construction. List placeholders: ``{cs}``/``{vs}``
    (joined with "and"), ``{cs_or}``/``{vs_or}`` ("or") and ``{cs_nor}``/``{vs_nor}`` ("nor")."""

    cover_exact: list[str]
    cover_optional: list[str]
    cap: dict[int, list[str]]
    uncapped: list[str]
    budget: list[str]
    objective: list[str]
    ban_one: list[str]
    ban_vessel_many: list[str]
    ban_cargo_many: list[str]
    only: list[str]
    require_one: list[str]
    require_vessel_many: list[str]
    coref: list[str]
    distractors: list[str]
    permission: list[str]
    restate: list[str]

    def templates(self) -> list[str]:
        return [t for f in fields(self) for t in _flat(getattr(self, f.name))]


def _flat(x: list[str] | dict[int, list[str]]) -> list[str]:
    return [t for xs in x.values() for t in xs] if isinstance(x, dict) else list(x)


V2 = Bank(COVER_EXACT, COVER_OPTIONAL, CAP, UNCAPPED, BUDGET, OBJECTIVE, BAN_ONE, BAN_VESSEL_MANY,
          BAN_CARGO_MANY, ONLY, REQUIRE_ONE, REQUIRE_VESSEL_MANY, COREF, DISTRACTORS, PERMISSION,
          RESTATE)  # fmt: skip

Fact = tuple[str, ...]  # ("ban", v, c) | ("require", v, c) | ("cover", rule) | ...


def _and(xs: list[str], word: str = "and") -> str:
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + f" {word} " + xs[-1]


def _nor(xs: list[str]) -> str:
    return " nor ".join(xs) if len(xs) == 2 else ", ".join(xs[:-1]) + " nor " + xs[-1]


def _lists(key: str, xs: list[str]) -> dict[str, str]:
    return {key: _and(xs), f"{key}_or": _and(xs, "or"), f"{key}_nor": _nor(xs)}


def facts_of(s: Scenario) -> set[Fact]:
    """The operative facts a faithful brief must state, independent of wording."""
    out: set[Fact] = {("cover", s.cargo_rule), ("cap", str(s.vessel_cap))}
    out |= {("ban", v, c) for v, c in s.forbidden}
    out |= {("require", v, c) for v, c in s.required}
    if s.budget is not None:
        out.add(("budget", str(s.budget)))
    return out


def render_v2(s: Scenario, style: Style, seed: str, bank: Bank = V2) -> tuple[str, set[Fact]]:
    """Brief for ``s`` and the facts it states (must equal :func:`facts_of`)."""
    rng = random.Random(seed)
    pick = lambda xs: xs[rng.randrange(len(xs))]  # noqa: E731
    stated: set[Fact] = set()
    rules: list[str] = []

    rules.append(pick(bank.cover_exact if s.cargo_rule == "exactly_once" else bank.cover_optional))
    stated.add(("cover", s.cargo_rule))
    rules.append(pick(bank.cap[s.vessel_cap]) if s.vessel_cap else pick(bank.uncapped))
    stated.add(("cap", str(s.vessel_cap)))

    bans: set[Pair] = set(s.forbidden)
    reqs: set[Pair] = set(s.required)

    # Exclusive framing: a cargo banned for every vessel but a non-empty subset.
    for c in s.cargoes:
        banned = sorted(v for v in s.vessels if (v, c) in bans)
        allowed = [v for v in s.vessels if (v, c) not in s.forbidden]
        if banned and allowed and len(allowed) <= 2 and rng.random() < 0.5:
            rules.append(pick(bank.only).format(c=c, **_lists("vs", allowed)))
            stated |= {("ban", v, c) for v in banned}
            bans -= {(v, c) for v in banned}

    # Coreference: a vessel with a requirement and a ban.
    for v in s.vessels:
        r = sorted(c for vv, c in reqs if vv == v)
        b = sorted(c for vv, c in bans if vv == v)
        if r and b and rng.random() < 0.7:
            rules.append(pick(bank.coref).format(v=v, c=r[0], c2=b[0]))
            stated |= {("require", v, r[0]), ("ban", v, b[0])}
            reqs.discard((v, r[0]))
            bans.discard((v, b[0]))

    # Grouped bans by vessel, then by cargo; the rest one at a time.
    for v in s.vessels:
        cs = sorted(c for vv, c in bans if vv == v)
        if len(cs) >= 2 and rng.random() < 0.7:
            rules.append(pick(bank.ban_vessel_many).format(v=v, **_lists("cs", cs)))
            stated |= {("ban", v, c) for c in cs}
            bans -= {(v, c) for c in cs}
    for c in s.cargoes:
        vs = sorted(v for v, cc in bans if cc == c)
        if len(vs) >= 2 and rng.random() < 0.7:
            rules.append(pick(bank.ban_cargo_many).format(c=c, **_lists("vs", vs)))
            stated |= {("ban", v, c) for v in vs}
            bans -= {(v, c) for v in vs}
    for v, c in sorted(bans):
        rules.append(pick(bank.ban_one).format(v=v, c=c))
        stated.add(("ban", v, c))
    for v in s.vessels:
        cs = sorted(c for vv, c in reqs if vv == v)
        if len(cs) >= 2:
            rules.append(pick(bank.require_vessel_many).format(v=v, **_lists("cs", cs)))
            stated |= {("require", v, c) for c in cs}
            reqs -= {(v, c) for c in cs}
    for v, c in sorted(reqs):
        rules.append(pick(bank.require_one).format(v=v, c=c))
        stated.add(("require", v, c))

    if s.budget is not None:
        rules.append(pick(bank.budget).format(b=s.budget))
        stated.add(("budget", str(s.budget)))

    restated: list[str] = []
    if style == "distractor":
        extra = _distractors(s, rng, rules, bank)
        prefixes = tuple(t.split("{")[0] for t in bank.restate)
        restated = [d for d in extra if d.startswith(prefixes)]
        rules += [d for d in extra if d not in restated]

    rng.shuffle(rules)
    rules += restated  # a restatement never precedes the rule it repeats
    objective = pick(bank.objective)
    text = " ".join([objective, *rules] if rng.random() < 0.3 else [*rules, objective])
    return text, stated


def _distractors(s: Scenario, rng: random.Random, rules: list[str], bank: Bank = V2) -> list[str]:
    """Two to four sentences that change no rule."""
    out = []
    v, c = rng.choice(s.vessels), rng.choice(s.cargoes)
    out.append(bank.distractors[rng.randrange(len(bank.distractors))].format(v=v, c=c))
    free = [(v, c) for v in s.vessels for c in s.cargoes
            if (v, c) not in s.forbidden and (v, c) not in s.required]  # fmt: skip
    if free:
        pv, pc = rng.choice(free)
        out.append(bank.permission[rng.randrange(len(bank.permission))].format(v=pv, c=pc))
    if rng.random() < 0.6:
        rule = rng.choice(rules)
        tpl = bank.restate[rng.randrange(len(bank.restate))]
        out.append(tpl.format(rule=rule))
    if rng.random() < 0.4:
        v, c = rng.choice(s.vessels), rng.choice(s.cargoes)
        out.append(bank.distractors[rng.randrange(len(bank.distractors))].format(v=v, c=c))
    return out


ALL_TEMPLATES = V2.templates()
