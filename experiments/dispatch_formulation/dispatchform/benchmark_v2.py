"""Benchmark v2: a frozen stress-test set. Evaluation only; nothing here is trained on.

v1 stays frozen and unchanged. v2 asks how far a model trained on v1 carries:

| slice | facts | wording | question |
|---|---|---|---|
| ``v2_wording`` | v1 sizes | :mod:`briefs_v2` (new constructions) | unseen *ways of saying* rules |
| ``v2_distractor`` | v1 sizes | v1 training wording + non-rules | can it ignore what is not a rule? |
| ``v2_scale`` | 4x4 to 8x10 | v1 training wording | larger fleets, familiar wording |
| ``v2_written`` | hand-made | free-form, hand-written | realistic prose (pending human audit) |

Facts are sampled first and labelled with the solver-based ground truth
(:func:`verifier.optimum_milp`), which works at every size. v1-sized scenarios
equivalent to any v1 scenario (same costs and feasible set up to renaming) are
rejected, so nothing in v2 repeats a v1 problem.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import random
import re
from pathlib import Path
from typing import Any

from dispatchform.benchmark import (
    ALL_COMBOS,
    CARGO_NAMES,
    MAX_COST,
    VESSEL_NAMES,
    Combo,
    combo_of,
    equivalence_key,
)
from dispatchform.briefs import render_brief
from dispatchform.briefs_v2 import RESTATE, _distractors, facts_of, render_v2
from dispatchform.linear import minimise
from dispatchform.reference import reference_formulation
from dispatchform.scenario import Scenario
from dispatchform.verifier import brief_rows, optimum_milp
from dispatchform.written_v2 import WRITTEN

GENERATOR_VERSION = 2
MASTER_SEED = "dispatch-formulation-v2-stress"
SPLIT = "stress"
V1_SIZES = ((2, 1), (2, 2), (2, 3), (3, 1), (3, 2), (3, 3))
SCALE_SIZES = ((4, 4), (5, 6), (6, 8), (8, 10))
SLICES: list[tuple[str, int]] = [("v2_wording", 120), ("v2_distractor", 120), ("v2_scale", 160)]
EFFECT_CYCLE = ("binding", "slack", "binding", "slack", "infeasible")
EXTRA_NAMES_C = [*CARGO_NAMES, "Bight", "Fjord", "Haven", "Isle", "Lagoon", "Mouth", "Narrows",
                 "Quay", "Roads", "Shoal"]  # fmt: skip


# --- labels at any size -------------------------------------------------------
def _without(s: Scenario) -> dict[str, Scenario]:
    out: dict[str, Scenario] = {}
    if s.vessel_cap is not None:
        out["cap"] = dataclasses.replace(s, vessel_cap=None)
    for p in sorted(s.forbidden):
        out[f"forbid:{p[0]}>{p[1]}"] = dataclasses.replace(s, forbidden=s.forbidden - {p})
    for p in sorted(s.required):
        out[f"require:{p[0]}>{p[1]}"] = dataclasses.replace(s, required=s.required - {p})
    if s.budget is not None:
        out["budget"] = dataclasses.replace(s, budget=None)
    return out


def _opt(s: Scenario) -> int | None:
    best = optimum_milp(s)
    return None if best is None else best[0]


def label_v2(s: Scenario) -> dict[str, Any]:
    opt = _opt(s)
    binding = [k for k, r in _without(s).items() if _opt(r) != opt]
    effect = "infeasible" if opt is None else ("binding" if binding else "slack")
    return {"optimum": opt, "feasible": opt is not None, "effect": effect, "binding_rules": binding}


def _budget(s: Scenario, rng: random.Random) -> int:
    lo = _opt(s)
    if lo is None:
        return rng.randint(1, sum(s.cost.values()))
    worst = minimise(len(s.pairs), brief_rows(s), [-s.cost[p] for p in s.pairs])
    hi = -worst[0] if worst else lo
    return rng.randint(max(1, lo - 8), hi + 2)


# --- facts --------------------------------------------------------------------
def sample_v2(rng: random.Random, sid: str, sizes: tuple[tuple[int, int], ...], target: str,
              avoid: set[str], combos: list[Combo] = ALL_COMBOS) -> Scenario:  # fmt: skip
    """Facts with more bans than v1 (to exercise grouping), biased toward ``target``."""
    best: Scenario | None = None
    for _ in range(80):
        combo: Combo = rng.choice(combos)
        nv, nc = rng.choice(sizes)
        if combo.cap == 2 and nc == 1:
            nc = 2
        vessels = tuple(rng.sample(VESSEL_NAMES, nv))
        cargoes = tuple(rng.sample(EXTRA_NAMES_C if nc > 3 else CARGO_NAMES, nc))
        cost = {(v, c): rng.randint(1, MAX_COST) for v in vessels for c in cargoes}
        pairs = list(cost)
        forbidden: set[tuple[str, str]] = set()
        if combo.forbid:
            if rng.random() < 0.35:  # all but one or two vessels banned from one cargo
                c = rng.choice(cargoes)
                keep = set(rng.sample(vessels, rng.choice((1, 2)) if nv > 2 else 1))
                forbidden |= {(v, c) for v in vessels if v not in keep}
            n_more = rng.randint(1, max(2, len(pairs) // 8))
            forbidden |= set(rng.sample(pairs, n_more))
        free = [p for p in pairs if p not in forbidden]
        n_req = (rng.randint(1, 2) if nv > 3 else 1) if combo.require else 0
        required = set(rng.sample(free, min(n_req, len(free))))
        s = Scenario(
            sid, vessels, cargoes, cost, brief="",
            cargo_rule="exactly_once" if combo.cover == "exact" else "at_most_once",
            vessel_cap=combo.cap or None, forbidden=frozenset(forbidden),
            required=frozenset(required), family_id=sid,
        )  # fmt: skip
        if combo.budget:
            s = dataclasses.replace(s, budget=_budget(s, rng))
        if scenario_key(s) in avoid or combo_of(s) not in combos:  # realised combination
            continue
        best = s
        if label_v2(s)["effect"] == target:
            break
    assert best is not None, "no scenario sampled"
    return best


# --- wording ------------------------------------------------------------------
_SENTENCE = re.compile(r"(?<=\.)\s+")
RESTATE_PREFIXES = tuple(t.split("{")[0] for t in RESTATE)


def brief_for(s: Scenario, slice_: str, seed: str) -> tuple[str, str]:
    """(brief, phrasing label) for a generated slice."""
    if slice_ == "v2_wording":
        text, stated = render_v2(s, "wording", seed)
        if stated != facts_of(s):
            raise AssertionError(f"{s.scenario_id}: brief states {stated ^ facts_of(s)} wrongly")
        return text, "v2"
    base = render_brief(s, "train", seed)
    if slice_ == "v2_scale":
        return base, "train"
    rng = random.Random(seed + ":distract")
    sentences = _SENTENCE.split(base)
    extra = _distractors(s, rng, sentences)
    restated = [d for d in extra if d.startswith(RESTATE_PREFIXES)]
    for d in extra:
        if d not in restated:
            sentences.insert(rng.randrange(len(sentences) + 1), d)
    return " ".join(sentences + restated), "train+distractor"  # restatements come last


def _sha16(s: Scenario) -> str:
    return hashlib.sha256(json.dumps(s.to_json(), sort_keys=True).encode()).hexdigest()[:16]


def scenario_key(s: Scenario) -> str:
    """Equivalence key up to renaming where enumeration is cheap, else the exact facts."""
    return equivalence_key(s) if len(s.pairs) <= 9 else "facts:" + _sha16(s)


def make_item(s: Scenario, slice_: str, brief: str, phrasing: str, seed: str,
              split: str = SPLIT) -> dict[str, Any]:  # fmt: skip
    r = dataclasses.replace(s, brief=brief)
    key = scenario_key(s)
    return {
        "item_id": f"{s.scenario_id}/r0", "scenario_id": s.scenario_id,
        "family_id": s.family_id or s.scenario_id, "split": split, "slice": slice_,
        "combo": combo_of(s).name, "phrasing_pool": phrasing,
        "size": f"{len(s.vessels)}x{len(s.cargoes)}",
        "input": r.model_input(), "reference": reference_formulation(s),
        "meta": {"seed": seed, "facts": r.to_json(), "sibling_of": None,
                 "equivalence_key": key, **label_v2(s)},
    }  # fmt: skip


def v1_keys(v1_dir: Path) -> set[str]:
    keys = set()
    for path in sorted(v1_dir.glob("*.jsonl")):
        for line in path.read_text().splitlines():
            keys.add(json.loads(line)["meta"]["equivalence_key"])
    return keys


def generate(v1_dir: Path) -> list[dict[str, Any]]:
    avoid = v1_keys(v1_dir)
    items: list[dict[str, Any]] = []
    for slice_, n in SLICES:
        sizes = SCALE_SIZES if slice_ == "v2_scale" else V1_SIZES
        rng = random.Random(f"{MASTER_SEED}:{slice_}")
        for k in range(n):
            sid = f"{slice_}-{k:04d}"
            if slice_ == "v2_scale":  # equal counts per size, balanced effects within each
                sizes = (SCALE_SIZES[k % len(SCALE_SIZES)],)
            target = EFFECT_CYCLE[k % len(EFFECT_CYCLE)]
            s = sample_v2(rng, sid, sizes, target, avoid)
            avoid.add(scenario_key(s))
            seed = f"{MASTER_SEED}:{sid}"
            brief, phrasing = brief_for(s, slice_, seed)
            items.append(make_item(s, slice_, brief, phrasing, seed))
    for w in WRITTEN:
        s = Scenario.from_json(w)
        items.append(make_item(s, "v2_written", s.brief, "hand", "hand"))
    return items
