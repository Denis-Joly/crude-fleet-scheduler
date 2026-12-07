"""Build or check the frozen v2 stress-test benchmark (benchmark_v2/).

python experiments/dispatch_formulation/build_benchmark_v2.py           # write benchmark_v2/
python experiments/dispatch_formulation/build_benchmark_v2.py --check   # regenerate, compare hashes
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hashlib
import json
from collections import Counter
from typing import Any

from dispatchform.benchmark_v2 import GENERATOR_VERSION, MASTER_SEED, SLICES, generate
from dispatchform.briefs import TEMPLATES
from dispatchform.briefs_v2 import ALL_TEMPLATES, facts_of
from dispatchform.evaluate import score
from dispatchform.scenario import Scenario

HERE = Path(__file__).resolve().parent
OUT = HERE / "benchmark_v2"
V1 = HERE / "benchmark"


def problems(items: list[dict[str, Any]]) -> list[str]:
    out = []
    ids = Counter(it["item_id"] for it in items)
    out += [f"duplicate item {i}" for i, n in ids.items() if n > 1]
    keys = Counter(it["meta"]["equivalence_key"] for it in items)
    out += [f"equivalent scenarios repeated ({n}x)" for k, n in keys.items() if n > 1]
    v1_keys = {json.loads(line)["meta"]["equivalence_key"]
               for p in V1.glob("*.jsonl") for line in p.read_text().splitlines()}  # fmt: skip
    out += [f"{it['item_id']} repeats a v1 scenario" for it in items
            if it["meta"]["equivalence_key"] in v1_keys]  # fmt: skip
    v1_templates = {t for kind in TEMPLATES.values() for pool in kind.values() for t in pool}
    out += [f"v2 template reused from v1: {t!r}" for t in ALL_TEMPLATES if t in v1_templates]
    for it in items:
        s = Scenario.from_json(it["meta"]["facts"])
        v = score(s, json.dumps(it["reference"]))
        if not v.semantic_pass:
            out.append(f"{it['item_id']}: reference fails the verifier ({v.verifier})")
        if v.true_optimum != it["meta"]["optimum"]:
            out.append(
                f"{it['item_id']}: stored optimum {it['meta']['optimum']} != {v.true_optimum}"
            )
        if not facts_of(s):
            out.append(f"{it['item_id']}: no facts")
    return out


def report(items: list[dict[str, Any]], digest: str) -> str:
    lines = [
        "# Benchmark v2 report (generated; do not edit)",
        "",
        "Stress-test set for models trained on v1. **Evaluation only, never trained on.** "
        "Scenarios equivalent to any v1 scenario are excluded.",
        "",
        f"Generator version {GENERATOR_VERSION}, seed `{MASTER_SEED}`, "
        f"`stress.jsonl` sha256 `{digest}`.",
        "",
        "| slice | items | sizes (vessels x cargoes) | binding | slack | infeasible |",
        "|---|---:|---|---:|---:|---:|",
    ]
    for slice_ in [s for s, _ in SLICES] + ["v2_written"]:
        sel = [it for it in items if it["slice"] == slice_]
        eff = Counter(it["meta"]["effect"] for it in sel)
        sizes = ", ".join(
            f"{k} ({n})" for k, n in sorted(Counter(it["size"] for it in sel).items())
        )
        lines.append(f"| {slice_} | {len(sel)} | {sizes} | {eff['binding']} | {eff['slack']} "
                     f"| {eff['infeasible']} |")  # fmt: skip
    lines += [
        "",
        "`v2_written` briefs were written by Claude (AI assistant) during development and are "
        "**pending human audit**; see `dispatchform/written_v2.py`.",
    ]
    return "\n".join(lines) + "\n"


def inspection(items: list[dict[str, Any]], per_slice: int = 4) -> str:
    out = ["# Inspection sample (generated): brief next to the facts it must state", ""]
    for slice_ in [s for s, _ in SLICES] + ["v2_written"]:
        out.append(f"## {slice_}\n")
        for it in [it for it in items if it["slice"] == slice_][:per_slice]:
            f = it["meta"]["facts"]["facts"]
            out += [f"**{it['item_id']}** ({it['size']}, {it['meta']['effect']})", "",
                    f"> {it['input']['brief']}", "",
                    f"facts: cover `{f['cargo_rule']}`, cap `{f['vessel_cap']}`, "
                    f"forbidden `{f['forbidden']}`, required `{f['required']}`, "
                    f"budget `{f['budget']}`", ""]  # fmt: skip
    return "\n".join(out)


def main() -> None:
    items = generate(V1)
    errs = problems(items)
    if errs:
        print("\n".join(errs[:30]))
        raise SystemExit(f"refusing to write: {len(errs)} problems")
    body = "".join(json.dumps(it, sort_keys=True) + "\n" for it in items)
    digest = hashlib.sha256(body.encode()).hexdigest()
    if "--check" in sys.argv:
        frozen = json.loads((OUT / "manifest.json").read_text())["sha256"]
        print("stress.jsonl:", "identical" if frozen == digest else f"DIFFERS ({digest})")
        raise SystemExit(0 if frozen == digest else 1)
    OUT.mkdir(exist_ok=True)
    (OUT / "stress.jsonl").write_text(body)
    manifest = {"generator_version": GENERATOR_VERSION, "master_seed": MASTER_SEED,
                "items": len(items), "sha256": digest,
                "slices": dict(Counter(it["slice"] for it in items))}  # fmt: skip
    (OUT / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n")
    (OUT / "REPORT.md").write_text(report(items, digest))
    (OUT / "inspection_sample.md").write_text(inspection(items))
    print(f"wrote {len(items)} items to {OUT} (sha256 {digest[:12]})")


if __name__ == "__main__":
    main()
