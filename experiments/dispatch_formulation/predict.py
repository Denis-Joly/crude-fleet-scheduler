"""Produce and score predictions; one JSON record per brief. Resumable.

    python experiments/dispatch_formulation/predict.py --method constant --split test
    python experiments/dispatch_formulation/predict.py --method base --split val
    python experiments/dispatch_formulation/predict.py --method lora --adapter runs/full/epoch3 --split test

Records go to predictions/<name>_<split>.jsonl (name = method or --name) with
a sidecar <name>_<split>.meta.json describing model, prompt and decoding.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dispatchform.benchmark import load_items
from dispatchform.metrics import make_record, read_records
from dispatchform.prompting import PROMPT_VERSION, pick_example

HERE = Path(__file__).resolve().parent
CONSTANT = {"version": 1, "objective": {"sense": "min", "expression": "total_cost"},
            "rows": [{"selector": "each_cargo", "op": "==", "rhs": 1},
                     {"selector": "each_vessel", "op": "<=", "rhs": 1}]}  # fmt: skip
# Evaluation sets outside the v1 benchmark: file and default token budget (> longest reference).
EXTRA_SPLITS = {
    "stress": ("benchmark_v2/stress.jsonl", 768),  # longest reference 575
    "heldout_v3": ("benchmark_v3/heldout.jsonl", 1024),  # longest reference 819
    "heldout_v4": ("benchmark_v4/heldout.jsonl", 1536),  # longest reference 1,321
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", choices=["constant", "base", "lora"], required=True)
    ap.add_argument("--split", choices=["dev", "train", "val", "test", *EXTRA_SPLITS], required=True,
                    help="'stress' = v2 stress set; 'heldout_v3'/'heldout_v4' = v3/v4 held-out sets")  # fmt: skip
    ap.add_argument("--adapter", type=Path)
    ap.add_argument("--name", help="output name (default: method)")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--batch-size", type=int, default=8)
    ap.add_argument("--max-new-tokens", type=int,
                    help="default 384 for v1 splits; see EXTRA_SPLITS for the others")  # fmt: skip
    ap.add_argument("--device", help="override auto-detected device (cuda > mps > cpu)")
    ap.add_argument("--out-dir", type=Path, default=HERE / "predictions")
    a = ap.parse_args()
    if (a.method == "lora") != (a.adapter is not None):
        ap.error("--adapter is required for, and only for, --method lora")

    if a.max_new_tokens is None:
        a.max_new_tokens = EXTRA_SPLITS[a.split][1] if a.split in EXTRA_SPLITS else 384
    items_all = load_items(HERE / "benchmark")
    if a.split in EXTRA_SPLITS:
        path = HERE / EXTRA_SPLITS[a.split][0]
        items = [json.loads(line) for line in path.read_text().splitlines()][: a.limit]
    else:
        items = [it for it in items_all if it["split"] == a.split][: a.limit]
    example = pick_example([it for it in items_all if it["split"] == "train"])  # always v1 train
    name = a.name or a.method
    a.out_dir.mkdir(parents=True, exist_ok=True)
    out = a.out_dir / f"{name}_{a.split}.jsonl"
    done = {r["item_id"] for r in read_records(out)}
    todo = [it for it in items if it["item_id"] not in done]
    print(f"{name}/{a.split}: {len(done)} done, {len(todo)} to go -> {out}")

    meta = {"method": a.method, "split": a.split, "prompt_version": PROMPT_VERSION,
            "worked_example": example["item_id"], "decoding": "greedy",
            "max_new_tokens": a.max_new_tokens, "batch_size": a.batch_size}  # fmt: skip
    t0 = time.time()
    with out.open("a") as f:
        if a.method == "constant":
            meta["model_revision"] = "constant"
            for it in todo:
                f.write(
                    json.dumps(make_record(it, name, "constant", json.dumps(CONSTANT), "n/a"))
                    + "\n"
                )
        else:
            from dispatchform import llm

            llm.set_device(a.device)

            meta |= llm.environment()
            if a.adapter:
                weights = a.adapter / "adapter_model.safetensors"
                meta |= {"adapter": str(a.adapter.resolve().relative_to(HERE)),
                         "adapter_sha256": hashlib.sha256(weights.read_bytes()).hexdigest()}  # fmt: skip
            tok = llm.load_tokenizer()
            model = llm.load_model(adapter=a.adapter)
            chunk = a.batch_size * 4  # flush records often so interrupted runs resume
            for start in range(0, len(todo), chunk):
                part = todo[start : start + chunk]
                prompts = [llm.prompt_ids(tok, it, example) for it in part]
                outs = llm.generate(model, tok, prompts, a.max_new_tokens, a.batch_size)
                for it, (text, finish) in zip(part, outs, strict=True):
                    f.write(json.dumps(make_record(it, name, llm.REVISION, text, finish)) + "\n")
                f.flush()
                print(f"  {start + len(part)}/{len(todo)}  {time.time() - t0:.0f}s", flush=True)
    meta["elapsed_s_last_run"] = round(time.time() - t0, 1)
    (a.out_dir / f"{name}_{a.split}.meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    recs = read_records(out)
    print(f"semantic pass {sum(r['semantic_pass'] for r in recs)}/{len(recs)}")


if __name__ == "__main__":
    main()
