"""Build or check v4: the RL prompt pool and the reserved held-out set (benchmark_v4/).

python experiments/dispatch_formulation/build_benchmark_v4.py           # write benchmark_v4/
python experiments/dispatch_formulation/build_benchmark_v4.py --check   # regenerate, compare hashes
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hashlib
import json
from collections import Counter
from typing import Any

from build_benchmark_v3 import _table, inspection
from dispatchform.benchmark_v3 import train_combos
from dispatchform.benchmark_v4 import (
    GENERATOR_VERSION,
    HELDOUT_SLICES,
    MASTER_SEED,
    POOL_SLICES,
    generate,
)
from dispatchform.briefs import TEMPLATES
from dispatchform.briefs_v2 import V2
from dispatchform.briefs_v3 import HELDOUT
from dispatchform.briefs_v4 import RESERVED
from dispatchform.evaluate import score
from dispatchform.scenario import Scenario

HERE = Path(__file__).resolve().parent
OUT = HERE / "benchmark_v4"
V1 = HERE / "benchmark"
EARLIER = [HERE / "benchmark_v2" / "stress.jsonl", HERE / "benchmark_v3" / "train.jsonl",
           HERE / "benchmark_v3" / "heldout.jsonl"]  # fmt: skip
FILES = {"rl_pool": "rl_pool.jsonl", "heldout_v4": "heldout.jsonl"}


def problems(pool: list[dict[str, Any]], heldout: list[dict[str, Any]]) -> list[str]:
    out = []
    items = pool + heldout
    out += [
        f"duplicate item {i}" for i, n in Counter(it["item_id"] for it in items).items() if n > 1
    ]
    keys = Counter(it["meta"]["equivalence_key"] for it in items)
    out += [f"equivalent scenarios repeated ({n}x)" for n in keys.values() if n > 1]
    old = {json.loads(line)["meta"]["equivalence_key"]
           for p in [*V1.glob("*.jsonl"), *EARLIER] for line in p.read_text().splitlines()}  # fmt: skip
    out += [f"{it['item_id']} repeats an earlier scenario" for it in items
            if it["meta"]["equivalence_key"] in old]  # fmt: skip
    seen = {t for kind in TEMPLATES.values() for pool_ in kind.values() for t in pool_}
    seen |= set(V2.templates()) | set(HELDOUT.templates())
    out += [f"reserved template already used: {t!r}" for t in RESERVED.templates() if t in seen]
    out += [f"pool prompt worded with reserved bank: {it['item_id']}"
            for it in pool if "v4_reserved" in it["phrasing_pool"]]  # fmt: skip
    allowed = {c.name for c in train_combos(V1)}
    out += [f"{it['item_id']}: combination {it['combo']} is held out in v1"
            for it in pool if it["combo"] not in allowed]  # fmt: skip
    for it in heldout:
        s = Scenario.from_json(it["meta"]["facts"])
        v = score(s, json.dumps(it["reference"]))
        if not v.semantic_pass:
            out.append(f"{it['item_id']}: reference fails the verifier ({v.verifier})")
        if v.true_optimum != it["meta"]["optimum"]:
            out.append(f"{it['item_id']}: stored optimum differs from the verifier's")
    return out


def report(
    pool: list[dict[str, Any]], heldout: list[dict[str, Any]], digests: dict[str, str]
) -> str:
    lines = [
        "# Benchmark v4 report (generated; do not edit)", "",
        f"Generator version {GENERATOR_VERSION}, seed `{MASTER_SEED}`.", "",
        f"- `heldout.jsonl` sha256 `{digests['heldout_v4']}`: **evaluation only**, frozen before "
        "any RL run. `r_size` uses trained wording at sizes beyond training; `r_wording` and "
        "`r_both` use only the reserved bank (`dispatchform/briefs_v4.py`).",
        f"- `rl_pool.jsonl` sha256 `{digests['rl_pool']}`: RL prompts, trained wording only, v1 "
        "training combinations only. References are stored for the matched SFT control; RL "
        "reads only the facts.",
        "- No scenario in either file is equivalent to a v1, v2 or v3 scenario or to one in the "
        "other file.", "",
        "## Held-out", "", *_table(heldout, HELDOUT_SLICES), "",
        "## RL prompt pool", "", *_table(pool, POOL_SLICES),
    ]  # fmt: skip
    return "\n".join(lines) + "\n"


def main() -> None:
    pool, heldout = generate(V1, EARLIER)
    errs = problems(pool, heldout)
    if errs:
        print("\n".join(errs[:30]))
        raise SystemExit(f"refusing to write: {len(errs)} problems")
    bodies = {"rl_pool": pool, "heldout_v4": heldout}
    text = {
        k: "".join(json.dumps(it, sort_keys=True) + "\n" for it in v) for k, v in bodies.items()
    }
    digests = {k: hashlib.sha256(t.encode()).hexdigest() for k, t in text.items()}
    if "--check" in sys.argv:
        same = json.loads((OUT / "manifest.json").read_text())["sha256"] == digests
        print("benchmark_v4:", "identical" if same else f"DIFFERS ({digests})")
        raise SystemExit(0 if same else 1)
    OUT.mkdir(exist_ok=True)
    for k, name in FILES.items():
        (OUT / name).write_text(text[k])
    manifest = {"generator_version": GENERATOR_VERSION, "master_seed": MASTER_SEED,
                "items": {k: len(v) for k, v in bodies.items()}, "sha256": digests,
                "slices": dict(Counter(it["slice"] for it in pool + heldout))}  # fmt: skip
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (OUT / "REPORT.md").write_text(report(pool, heldout, digests))
    (OUT / "inspection_sample.md").write_text(inspection(heldout, HELDOUT_SLICES))
    print(f"wrote {len(pool)} RL prompts and {len(heldout)} held-out items to {OUT}")


if __name__ == "__main__":
    main()
