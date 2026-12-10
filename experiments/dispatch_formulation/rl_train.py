"""GRPO with the verifier as reward, starting from an SFT adapter. Run long jobs in tmux.

python experiments/dispatch_formulation/rl_train.py --out runs/grpo_smoke --steps 3   # plumbing and timing
python experiments/dispatch_formulation/rl_train.py --out runs/grpo --steps 60        # add --resume to continue
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dispatchform import rl
from dispatchform.benchmark import load_items
from dispatchform.prompting import pick_example

HERE = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--init-adapter", type=Path, default=HERE / "runs" / "v3" / "epoch2")
    ap.add_argument("--steps", type=int, default=60)
    ap.add_argument("--prompts-per-step", type=int, default=4)
    ap.add_argument("--group", type=int, default=8)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--max-draws", type=int, default=16)
    ap.add_argument("--max-new-tokens", type=int, default=1280)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--save-every", type=int, default=10)
    ap.add_argument("--sampler-device", default="mps")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()
    out = a.out if a.out.is_absolute() else HERE / a.out
    pool = [
        json.loads(x) for x in (HERE / "benchmark_v4" / "rl_pool.jsonl").read_text().splitlines()
    ]
    example = pick_example([it for it in load_items(HERE / "benchmark") if it["split"] == "train"])
    rl.grpo(pool, example, a.init_adapter, out, steps=a.steps, prompts_per_step=a.prompts_per_step,
            group=a.group, lr=a.lr, max_new_tokens=a.max_new_tokens, seed=a.seed,
            save_every=a.save_every, sampler_device=a.sampler_device, max_draws=a.max_draws,
            resume=a.resume)  # fmt: skip


if __name__ == "__main__":
    main()
