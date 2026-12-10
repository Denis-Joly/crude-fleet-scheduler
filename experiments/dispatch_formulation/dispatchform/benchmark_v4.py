"""v4: prompts for RL with a solver-verified reward, and a newly reserved held-out set.

The v3 adapter is weakest on fleets larger than it was trained on (45% at
10x12). RL needs only scenario facts: the reward is the verifier's verdict,
so no reference formulation is used. References are stored in the prompt
pool only for the matched SFT control.

| file | wording | sizes |
|---|---|---|
| ``rl_pool.jsonl`` | trained only: v1 training templates, :data:`briefs_v2.V2` | 8x10, 10x12, 12x14 |
| ``heldout.jsonl``, ``r_size`` | trained only | 10x12, 12x14, 14x16 |
| ``heldout.jsonl``, ``r_wording`` | :data:`briefs_v4.RESERVED` only | v1 sizes |
| ``heldout.jsonl``, ``r_both`` | :data:`briefs_v4.RESERVED` only | 10x12, 12x14 |

No scenario is equivalent to one in v1, v2, v3 or elsewhere in v4. Pool
prompts use v1 training combinations only, so v1 test stays a fair check.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from dispatchform.benchmark import ALL_COMBOS
from dispatchform.benchmark_v2 import V1_SIZES, v1_keys
from dispatchform.benchmark_v3 import BANK_NAMES, build_slices, train_combos
from dispatchform.briefs_v2 import V2
from dispatchform.briefs_v4 import RESERVED

GENERATOR_VERSION = 1
MASTER_SEED = "dispatch-formulation-v4-rl"
BANK_NAMES[id(RESERVED)] = "v4_reserved"

HELDOUT_SLICES = [
    ("r_size", 120, ((10, 12), (12, 14), (14, 16)), ("v1", "bank"), V2),
    ("r_wording", 120, V1_SIZES, ("bank", "bank+distractor"), RESERVED),
    ("r_both", 120, ((10, 12), (12, 14)), ("bank", "bank+distractor"), RESERVED),
]
POOL_SLICES = [
    ("rl_pool", 1000, ((8, 10), (10, 12), (12, 14)), ("v1", "bank", "bank+distractor"), V2),
]


def generate(
    v1_dir: Path, earlier: list[Path]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(RL prompt pool, held-out items). The held-out part is drawn first."""
    avoid = v1_keys(v1_dir)
    for path in earlier:
        avoid |= {json.loads(x)["meta"]["equivalence_key"] for x in path.read_text().splitlines()}
    heldout = build_slices("heldout_v4", HELDOUT_SLICES, V2, ALL_COMBOS, avoid, MASTER_SEED)
    pool = build_slices("rl_pool", POOL_SLICES, V2, train_combos(v1_dir), avoid, MASTER_SEED)
    return pool, heldout
