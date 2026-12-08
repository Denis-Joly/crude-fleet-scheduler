"""Build or check v3: construction training data and the fresh held-out set (benchmark_v3/).

python experiments/dispatch_formulation/build_benchmark_v3.py           # write benchmark_v3/
python experiments/dispatch_formulation/build_benchmark_v3.py --check   # regenerate, compare hashes
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hashlib
import json
from collections import Counter
from typing import Any

from dispatchform.benchmark_v3 import (
    GENERATOR_VERSION,
    HELDOUT_SLICES,
    MASTER_SEED,
    TRAIN_SLICES,
    generate,
    train_combos,
)
from dispatchform.briefs import TEMPLATES
from dispatchform.briefs_v2 import V2
from dispatchform.briefs_v3 import HELDOUT
from dispatchform.evaluate import score
from dispatchform.scenario import Scenario

HERE = Path(__file__).resolve().parent
OUT = HERE / "benchmark_v3"
V1 = HERE / "benchmark"
V2_FILE = HERE / "benchmark_v2" / "stress.jsonl"
FILES = {"train_v3": "train.jsonl", "heldout_v3": "heldout.jsonl"}


def problems(train: list[dict[str, Any]], heldout: list[dict[str, Any]]) -> list[str]:
    out = []
    items = train + heldout
    ids = Counter(it["item_id"] for it in items)
    out += [f"duplicate item {i}" for i, n in ids.items() if n > 1]
    keys = Counter(it["meta"]["equivalence_key"] for it in items)
    out += [f"equivalent scenarios repeated ({n}x)" for k, n in keys.items() if n > 1]
    old = {json.loads(line)["meta"]["equivalence_key"]
           for p in [*V1.glob("*.jsonl"), V2_FILE] for line in p.read_text().splitlines()}  # fmt: skip
    out += [f"{it['item_id']} repeats a v1/v2 scenario" for it in items
            if it["meta"]["equivalence_key"] in old]  # fmt: skip
    seen = {t for kind in TEMPLATES.values() for pool in kind.values() for t in pool}
    seen |= set(V2.templates())
    out += [f"held-out template already used: {t!r}" for t in HELDOUT.templates() if t in seen]
    allowed = {c.name for c in train_combos(V1)}
    out += [f"{it['item_id']}: combination {it['combo']} is held out in v1"
            for it in train if it["combo"] not in allowed]  # fmt: skip
    for it in heldout:  # training references are the same function; checked in tests on a sample
        s = Scenario.from_json(it["meta"]["facts"])
        v = score(s, json.dumps(it["reference"]))
        if not v.semantic_pass:
            out.append(f"{it['item_id']}: reference fails the verifier ({v.verifier})")
        if v.true_optimum != it["meta"]["optimum"]:
            out.append(f"{it['item_id']}: stored optimum differs from the verifier's")
    return out


def _table(items: list[dict[str, Any]], slices: list) -> list[str]:  # type: ignore[type-arg]
    rows = ["| slice | items | wording | sizes (vessels x cargoes) | binding | slack | infeasible |",
            "|---|---:|---|---|---:|---:|---:|"]  # fmt: skip
    for name, *_ in slices:
        sel = [it for it in items if it["slice"] == name]
        eff = Counter(it["meta"]["effect"] for it in sel)
        pools = ", ".join(
            f"{k} ({n})" for k, n in sorted(Counter(it["phrasing_pool"] for it in sel).items())
        )
        sizes = ", ".join(
            f"{k} ({n})" for k, n in sorted(Counter(it["size"] for it in sel).items())
        )
        rows.append(f"| {name} | {len(sel)} | {pools} | {sizes} | {eff['binding']} | "
                    f"{eff['slack']} | {eff['infeasible']} |")  # fmt: skip
    return rows


def report(
    train: list[dict[str, Any]], heldout: list[dict[str, Any]], digests: dict[str, str]
) -> str:
    lines = [
        "# Benchmark v3 report (generated; do not edit)", "",
        f"Generator version {GENERATOR_VERSION}, seed `{MASTER_SEED}`.", "",
        f"- `heldout.jsonl` sha256 `{digests['heldout_v3']}`: **evaluation only.** Worded only "
        "with the held-out bank (`dispatchform/briefs_v3.py`), which shares no sentence template "
        "with v1 or v2. Frozen before any v3 training run.",
        f"- `train.jsonl` sha256 `{digests['train_v3']}`: added to v1 training data. Worded with "
        "v1 training templates and the v2 bank; v1 training combinations only.",
        "- No scenario in either file is equivalent to a v1 or v2 scenario or to one in the other "
        "file.", "",
        "## Held-out", "", *_table(heldout, HELDOUT_SLICES), "",
        "## Training additions", "", *_table(train, TRAIN_SLICES),
    ]  # fmt: skip
    return "\n".join(lines) + "\n"


def inspection(items: list[dict[str, Any]], slices: list, per_slice: int = 3) -> str:  # type: ignore[type-arg]
    out = ["# Held-out inspection sample (generated): brief next to the facts it must state", ""]
    for name, *_ in slices:
        out.append(f"## {name}\n")
        for it in [it for it in items if it["slice"] == name][:per_slice]:
            f = it["meta"]["facts"]["facts"]
            out += [f"**{it['item_id']}** ({it['size']}, {it['meta']['effect']})", "",
                    f"> {it['input']['brief']}", "",
                    f"facts: cover `{f['cargo_rule']}`, cap `{f['vessel_cap']}`, "
                    f"forbidden `{f['forbidden']}`, required `{f['required']}`, "
                    f"budget `{f['budget']}`", ""]  # fmt: skip
    return "\n".join(out)


def main() -> None:
    train, heldout = generate(V1, V2_FILE)
    errs = problems(train, heldout)
    if errs:
        print("\n".join(errs[:30]))
        raise SystemExit(f"refusing to write: {len(errs)} problems")
    bodies = {"train_v3": train, "heldout_v3": heldout}
    text = {
        k: "".join(json.dumps(it, sort_keys=True) + "\n" for it in v) for k, v in bodies.items()
    }
    digests = {k: hashlib.sha256(t.encode()).hexdigest() for k, t in text.items()}
    if "--check" in sys.argv:
        frozen = json.loads((OUT / "manifest.json").read_text())["sha256"]
        same = frozen == digests
        print("benchmark_v3:", "identical" if same else f"DIFFERS ({digests})")
        raise SystemExit(0 if same else 1)
    OUT.mkdir(exist_ok=True)
    for k, name in FILES.items():
        (OUT / name).write_text(text[k])
    manifest = {"generator_version": GENERATOR_VERSION, "master_seed": MASTER_SEED,
                "items": {k: len(v) for k, v in bodies.items()}, "sha256": digests,
                "slices": dict(Counter(it["slice"] for it in train + heldout))}  # fmt: skip
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (OUT / "REPORT.md").write_text(report(train, heldout, digests))
    (OUT / "inspection_sample.md").write_text(inspection(heldout, HELDOUT_SLICES))
    print(f"wrote {len(train)} training and {len(heldout)} held-out items to {OUT}")


if __name__ == "__main__":
    main()
