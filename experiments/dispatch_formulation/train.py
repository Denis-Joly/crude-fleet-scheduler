"""LoRA fine-tuning and the 16-example overfit check.

    python experiments/dispatch_formulation/train.py --out runs/full                 # full run (resumable: add --resume)
    python experiments/dispatch_formulation/train.py --out runs/v3 --data v1+v3 --epochs 2 --micro-batch 2 --grad-accum 8
    python experiments/dispatch_formulation/train.py --out runs/sft_control --data rl-prompts \
        --rl-meta runs/grpo/rl_meta.json --init-adapter runs/v3/epoch2 --epochs 1 \
        --micro-batch 2 --grad-accum 8 --warmup-steps 3   # matched SFT control for GRPO
    python experiments/dispatch_formulation/train.py --overfit-check --out runs/overfit16

Run long jobs inside tmux; see README.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch
from dispatchform import llm
from dispatchform.benchmark import load_items
from dispatchform.metrics import make_record
from dispatchform.prompting import pick_example

HERE = Path(__file__).resolve().parent


def overfit_check(out: Path, a: argparse.Namespace) -> None:
    items = load_items(HERE / "benchmark")
    train = [it for it in items if it["split"] == "train"]
    example = pick_example(train)
    subset = [
        it for it in train if it["item_id"].endswith("/r0") and it["item_id"] != example["item_id"]
    ][:16]
    tok = llm.load_tokenizer()
    data = llm.encode_examples(tok, subset, example)

    res = llm.train_lora(data, out, epochs=a.overfit_steps, lr=a.lr, rank=a.rank, alpha=a.alpha, micro_batch=4,
                         grad_accum=1, seed=a.seed, warmup_steps=5, max_steps=a.overfit_steps,
                         log_every=5)  # fmt: skip
    model = res["model"]
    lora_b = [
        p.detach().float().abs().max().item() for n, p in model.named_parameters() if "lora_B" in n
    ]
    losses = [json.loads(line)["loss"] for line in (out / "log.jsonl").read_text().splitlines()]

    model.eval()
    prompts = [llm.prompt_ids(tok, it, example) for it in subset]
    first = llm.generate(model, tok, prompts, a.max_new_tokens, 8)
    del model
    reloaded = llm.load_model(adapter=out / "final")
    second = llm.generate(reloaded, tok, prompts, a.max_new_tokens, 8)
    recs = [
        make_record(it, "overfit16", llm.REVISION, t, fin)
        for it, (t, fin) in zip(subset, first, strict=True)
    ]
    (out / "predictions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in recs))
    report = {
        "first_loss": losses[0], "last_loss": losses[-1],
        "lora_B_max_abs": max(lora_b), "adapter_changed": max(lora_b) > 0,
        "reload_reproduces_predictions": first == second,
        "semantic_pass_on_trained_items": f"{sum(r['semantic_pass'] for r in recs)}/{len(recs)}",
        "max_sequence_tokens": res["meta"]["max_sequence_tokens"],
        "context_window": res["meta"]["context_window"],
        "peak_memory_gb": res["meta"]["peak_memory_gb"],
        "train_tokens_per_s": res["meta"]["train_tokens_per_s"],
    }  # fmt: skip
    (out / "overfit_report.json").write_text(json.dumps(report, indent=1) + "\n")
    print(json.dumps(report, indent=1))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--overfit-check", action="store_true")
    ap.add_argument("--overfit-steps", type=int, default=40)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--lr", type=float, default=2e-4)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--alpha", type=int, default=32)
    ap.add_argument("--micro-batch", type=int, default=4)
    ap.add_argument("--grad-accum", type=int, default=4)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--max-steps", type=int)
    ap.add_argument("--max-new-tokens", type=int, default=384)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--data", choices=["v1", "v1+v3", "rl-prompts"], default="v1",
                    help="v1 training split, optionally plus benchmark_v3/train.jsonl; or exactly "
                         "the RL prompts listed in --rl-meta, with their references")  # fmt: skip
    ap.add_argument("--rl-meta", type=Path, help="rl_meta.json of the GRPO run to match")
    ap.add_argument("--init-adapter", type=Path, help="continue from this adapter")
    ap.add_argument("--warmup-steps", type=int, default=20)
    ap.add_argument(
        "--device", default="cpu", help="training device; MPS backward is unreliable here"
    )
    a = ap.parse_args()
    llm.set_device(a.device)
    out = a.out if a.out.is_absolute() else HERE / a.out
    if a.overfit_check:
        overfit_check(out, a)
        return
    items = load_items(HERE / "benchmark")
    train = [it for it in items if it["split"] == "train"]
    example = pick_example(train)
    tok = llm.load_tokenizer()
    sources = {"v1": HERE / "benchmark" / "train.jsonl"}
    if a.data == "v1+v3":
        sources["v3"] = HERE / "benchmark_v3" / "train.jsonl"
        train += [json.loads(line) for line in sources["v3"].read_text().splitlines()]
    elif a.data == "rl-prompts":
        if a.rl_meta is None:
            ap.error("--data rl-prompts needs --rl-meta")
        rl_meta = a.rl_meta if a.rl_meta.is_absolute() else HERE / a.rl_meta
        pool_path = HERE / "benchmark_v4" / "rl_pool.jsonl"
        pool = {it["item_id"]: it for it in map(json.loads, pool_path.read_text().splitlines())}
        train = [pool[i] for i in json.loads(rl_meta.read_text())["prompts_used"]]
        sources = {"rl_pool": pool_path, "rl_meta": rl_meta}
    # The worked example stays in training data; it is a training item by construction.
    data = llm.encode_examples(tok, train, example)
    llm.train_lora(data, out, epochs=a.epochs, lr=a.lr, rank=a.rank, alpha=a.alpha,
                   micro_batch=a.micro_batch, grad_accum=a.grad_accum, seed=a.seed,
                   max_steps=a.max_steps, resume=a.resume, warmup_steps=a.warmup_steps,
                   init_adapter=a.init_adapter)  # fmt: skip
    meta_path = out / "train_meta.json"
    meta = json.loads(meta_path.read_text())
    meta["data"] = {k: {"file": str(p.relative_to(HERE)),
                        "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
                    for k, p in sources.items()}  # fmt: skip
    meta["init_adapter"] = llm.portable_path(a.init_adapter)
    meta_path.write_text(json.dumps(meta, indent=1) + "\n")
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()


if __name__ == "__main__":
    main()
