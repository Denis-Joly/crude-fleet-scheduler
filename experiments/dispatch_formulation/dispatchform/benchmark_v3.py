"""v3: training data for the constructions v2 exposed, and a fresh held-out set.

v2 showed the v1 adapter fails on permissions, "only X", distractors and bans
at scale. v2 can no longer test a fix fairly: its failures were read while
designing this. v3 therefore has two parts, built together and frozen before
any v3 training run:

| split | wording | sizes | combinations |
|---|---|---|---|
| ``train_v3`` | v1 training templates and the :data:`briefs_v2.V2` bank | v1 sizes, 4x4 to 8x10 | v1 training combinations only |
| ``heldout_v3`` | :data:`briefs_v3.HELDOUT` only (never trained on) | v1 sizes, 6x8 to 10x12 | all |

Scenarios in either part are new: none is equivalent to a v1 or v2 scenario
or to one in the other part. Training is restricted to v1 training
combinations so the v1 held-out-combination test slice stays unseen.
"""

from __future__ import annotations

import json
import random
import re
from pathlib import Path
from typing import Any

from dispatchform.benchmark import ALL_COMBOS, Combo, load_items
from dispatchform.benchmark_v2 import (
    EFFECT_CYCLE,
    V1_SIZES,
    make_item,
    sample_v2,
    scenario_key,
    v1_keys,
)
from dispatchform.briefs import render_brief
from dispatchform.briefs_v2 import V2, Bank, _distractors, facts_of, render_v2
from dispatchform.briefs_v3 import HELDOUT
from dispatchform.scenario import Scenario

GENERATOR_VERSION = 1
MASTER_SEED = "dispatch-formulation-v3"
TRAIN_SCALE = ((4, 4), (5, 6), (6, 8), (8, 10))
HELDOUT_SCALE = ((6, 8), (8, 10), (10, 12))

# (slice, items, sizes, wording) per split; wording is cycled item by item.
Wording = str  # "v1" | "v1+distractor" | "bank" | "bank+distractor"
HELDOUT_SLICES: list[tuple[str, int, tuple[tuple[int, int], ...], tuple[Wording, ...]]] = [
    ("h_wording", 120, V1_SIZES, ("bank",)),
    ("h_distractor", 120, V1_SIZES, ("bank+distractor",)),
    ("h_scale", 120, HELDOUT_SCALE, ("bank",)),
]
TRAIN_SLICES: list[tuple[str, int, tuple[tuple[int, int], ...], tuple[Wording, ...]]] = [
    ("t_wording", 600, V1_SIZES, ("bank",)),
    ("t_distractor", 600, V1_SIZES, ("bank+distractor", "v1+distractor")),
    ("t_scale", 400, TRAIN_SCALE, ("v1", "bank", "bank+distractor")),
]
_SENTENCE = re.compile(r"(?<=\.)\s+")


def train_combos(v1_dir: Path) -> list[Combo]:
    names = {it["combo"] for it in load_items(v1_dir) if it["split"] == "train"}
    return [c for c in ALL_COMBOS if c.name in names]


def brief_v3(s: Scenario, wording: Wording, bank: Bank, seed: str) -> str:
    if wording.startswith("bank"):
        style = "distractor" if wording.endswith("+distractor") else "wording"
        text, stated = render_v2(s, style, seed, bank)
        if stated != facts_of(s):
            raise AssertionError(f"{s.scenario_id}: brief states {stated ^ facts_of(s)} wrongly")
        return text
    base = render_brief(s, "train", seed)
    if wording == "v1":
        return base
    rng = random.Random(seed + ":distract")
    sentences = _SENTENCE.split(base)
    prefixes = tuple(t.split("{")[0] for t in bank.restate)
    extra = _distractors(s, rng, sentences, bank)
    restated = [d for d in extra if d.startswith(prefixes)]
    for d in extra:
        if d not in restated:
            sentences.insert(rng.randrange(len(sentences) + 1), d)
    return " ".join(sentences + restated)


BANK_NAMES = {id(V2): "v2_bank", id(HELDOUT): "v3_heldout"}


def build_slices(split: str, slices: list, bank: Bank, combos: list[Combo],  # type: ignore[type-arg]
                 avoid: set[str], master_seed: str = MASTER_SEED) -> list[dict[str, Any]]:  # fmt: skip
    """Sample and word every slice; ``avoid`` grows so no scenario repeats.

    A slice is ``(name, n, sizes, wordings)`` or ``(name, n, sizes, wordings, bank)``
    to override ``bank`` for that slice. Slices named ``*_scale`` or ``*_size`` use
    equal counts per size.
    """
    items: list[dict[str, Any]] = []
    for slice_, n, sizes, wordings, *own in slices:
        b = own[0] if own else bank
        rng = random.Random(f"{master_seed}:{split}:{slice_}")
        for k in range(n):
            sid = f"{slice_}-{k:04d}"
            per_size = slice_.endswith(("_scale", "_size", "_both")) or slice_.startswith("rl_")
            size = (sizes[k % len(sizes)],) if per_size else sizes
            s = sample_v2(rng, sid, size, EFFECT_CYCLE[k % len(EFFECT_CYCLE)], avoid, combos)
            avoid.add(scenario_key(s))
            seed = f"{master_seed}:{sid}"
            wording = wordings[k % len(wordings)]
            brief = brief_v3(s, wording, b, seed)
            pool = wording.replace("bank", BANK_NAMES[id(b)])
            items.append(make_item(s, slice_, brief, pool, seed, split=split))
    return items


def generate(v1_dir: Path, v2_file: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(train_v3 items, heldout_v3 items). The held-out part is drawn first."""
    avoid = v1_keys(v1_dir)
    avoid |= {json.loads(x)["meta"]["equivalence_key"] for x in v2_file.read_text().splitlines()}
    heldout = build_slices("heldout_v3", HELDOUT_SLICES, HELDOUT, ALL_COMBOS, avoid)
    train = build_slices("train_v3", TRAIN_SLICES, V2, train_combos(v1_dir), avoid)
    return train, heldout
