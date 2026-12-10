"""Policy-gradient fine-tuning with the verifier as the reward (GRPO-style).

Each step takes a few prompts from the RL pool, samples ``group`` completions
per prompt with the current adapter, and scores each with the same verifier
used for evaluation: reward 1 for a semantic pass, else 0. Exact equivalence
gives no partial credit to exploit.

Choices, following Dr GRPO and DAPO:

- advantage = reward − group mean (no division by the group's std, which
  inflates rare successes);
- groups whose samples all get the same reward carry no signal and are
  skipped (no backward pass);
- one gradient step per batch of samples (fully on-policy, so no ratio
  clipping) and no KL penalty;
- the loss sums token log-probabilities and divides by a fixed constant, not
  by each sample's length, so long wrong answers are not under-penalised.

Sampling runs in bf16 on an accelerator; the update runs in fp32 on CPU
(MPS backward is unreliable, see :func:`llm.clip_grad_norm`). LoRA weights are
copied to the sampler after every step, so the policy that samples is the
policy being trained, up to bf16 rounding.
"""

from __future__ import annotations

import json
import random
import time
from pathlib import Path
from typing import Any

import torch

from dispatchform import llm
from dispatchform.metrics import make_record

LOSS_NORM = 512.0  # fixed token normaliser (Dr GRPO): ~2x the mean reference length


def advantages(rewards: list[float]) -> list[float] | None:
    """Reward minus the group mean, or ``None`` if every reward is the same."""
    if max(rewards) == min(rewards):
        return None
    mean = sum(rewards) / len(rewards)
    return [r - mean for r in rewards]


def completion_logprob(model: Any, prompt: list[int], completions: list[list[int]],
                       pad: int) -> torch.Tensor:  # fmt: skip
    """Summed log-probability of each completion given the prompt (shape: [n])."""
    batch = llm._collate([(prompt, c) for c in completions], pad)
    batch = {k: v.to(model.device) for k, v in batch.items()}
    logits = model(input_ids=batch["input_ids"], attention_mask=batch["attention_mask"]).logits
    logp = torch.log_softmax(logits[:, :-1].float(), dim=-1)
    labels = batch["labels"][:, 1:]
    mask = labels != -100
    tok_logp = logp.gather(-1, labels.clamp(min=0).unsqueeze(-1)).squeeze(-1)
    return (tok_logp * mask).sum(dim=1)


def shared_prompt_logprob(model: Any, prompt: list[int], completions: list[list[int]],
                          pad: int) -> torch.Tensor:  # fmt: skip
    """Same values and gradients as :func:`completion_logprob`, but the prompt runs once.

    The prompt's keys and values (computed with gradient) are repeated across the
    completions, so a group of n samples costs one prompt pass instead of n.
    Completions are right-padded; padding sits after every real token, so it
    cannot affect them under the causal mask.
    """
    dev = model.device
    n = len(completions)
    first = model(input_ids=torch.tensor([prompt], device=dev), use_cache=True)
    cache = first.past_key_values
    cache.batch_repeat_interleave(n)
    width = max(len(c) for c in completions)
    ids = torch.tensor([c + [pad] * (width - len(c)) for c in completions], device=dev)
    mask = torch.tensor([[1] * len(c) + [0] * (width - len(c)) for c in completions], device=dev)
    attn = torch.cat([torch.ones(n, len(prompt), dtype=mask.dtype, device=dev), mask], dim=1)
    rest = model(input_ids=ids, attention_mask=attn, cache=cache, use_cache=True).logits
    # logits predicting completion token t: last prompt position for t = 0, then rest[:, t - 1]
    logits = torch.cat([first.logits[:, -1:].expand(n, -1, -1), rest[:, :-1]], dim=1)
    logp = torch.log_softmax(logits.float(), dim=-1)
    tok_logp = logp.gather(-1, ids.unsqueeze(-1)).squeeze(-1)
    return (tok_logp * mask).sum(dim=1)


def pg_loss(model: Any, prompt: list[int], completions: list[list[int]], adv: list[float],
            pad: int, n_total: int) -> torch.Tensor:  # fmt: skip
    """−Σ advantage · log π(completion), normalised by a constant and the batch size."""
    lp = shared_prompt_logprob(model, prompt, completions, pad)
    a = torch.tensor(adv, dtype=lp.dtype, device=lp.device)
    return -(a * lp).sum() / (LOSS_NORM * n_total)


def truncate_jsonl(path: Path, max_step: int) -> int:
    """Keep only records with ``step <= max_step``; return how many were dropped.

    A run stopped between checkpoints has logged steps its saved state does not
    contain; on resume they would be logged again and counted twice.
    """
    if not path.exists():
        return 0
    lines = path.read_text().splitlines()
    kept = [line for line in lines if json.loads(line)["step"] <= max_step]
    path.write_text("".join(line + "\n" for line in kept))
    return len(lines) - len(kept)


def grpo(pool: list[dict[str, Any]], example: dict[str, Any], init_adapter: Path, out: Path, *,
         steps: int, prompts_per_step: int = 4, group: int = 8, lr: float = 5e-5,
         micro_batch: int = 4, max_new_tokens: int = 1280, temperature: float = 1.0,
         max_draws: int = 16, seed: int = 0, save_every: int = 10,
         sampler_device: str = "mps", shuffle: bool = True,
         resume: bool = False) -> dict[str, Any]:  # fmt: skip
    """GRPO from ``init_adapter`` with dynamic sampling; writes adapters, a log and all samples.

    Each step draws prompts in a fixed shuffled order, never reusing one, until
    ``prompts_per_step`` groups have mixed rewards (or ``max_draws`` prompts were
    drawn). Groups with equal rewards are logged and skipped, as in DAPO.
    """
    out.mkdir(parents=True, exist_ok=True)
    tok = llm.load_tokenizer()
    pad = tok.pad_token_id
    start, cursor, adapter, state = 0, 0, init_adapter, None
    if resume and (out / "state.pt").exists():
        state = torch.load(out / "state.pt", weights_only=False)
        start, cursor = state["step"], state["cursor"]
        adapter = out / f"step{start}"
    elif (out / "log.jsonl").exists():
        raise FileExistsError(f"{out} already holds a run: pass resume=True or use a new directory")
    for name in ("log.jsonl", "samples.jsonl"):  # drop steps logged after the last checkpoint
        truncate_jsonl(out / name, max_step=start)
    policy = llm.load_model(adapter=adapter, trainable=True, on="cpu")
    policy.train()
    sampler = llm.load_model(adapter=adapter, on=sampler_device)
    params = [p for p in policy.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    if state is not None:
        opt.load_state_dict(state["opt"])

    order = list(range(len(pool)))
    if shuffle:
        random.Random(f"{seed}:rl").shuffle(order)
    log = (out / "log.jsonl").open("a")
    samples_f = (out / "samples.jsonl").open("a")
    t0, tokens, step = time.time(), 0, start
    while step < steps and cursor < len(order):
        torch.manual_seed(seed * 100_003 + step)
        t_s = time.time()
        groups, kept, drawn = [], [], []
        while len(kept) < prompts_per_step and len(drawn) < max_draws and cursor < len(order):
            it = pool[order[cursor]]
            cursor += 1
            drawn.append(it["item_id"])
            prompt = llm.prompt_ids(tok, it, example)
            outs = llm.sample(sampler, tok, prompt, group, max_new_tokens, temperature)
            recs = [make_record(it, "grpo", llm.REVISION, text, fin) for _, text, fin in outs]
            rewards = [float(r["semantic_pass"]) for r in recs]
            for (ids, _, _), r in zip(outs, recs, strict=True):
                samples_f.write(json.dumps({"step": step + 1, "item_id": it["item_id"],
                                            "reward": float(r["semantic_pass"]),
                                            "finish": r["finish_reason"], "n_tokens": len(ids),
                                            "parse_status": r["parse_status"],
                                            "raw_text": r["raw_text"]}) + "\n")  # fmt: skip
            comps = [ids for ids, _, _ in outs]
            groups.append((prompt, comps, rewards))
            if (adv := advantages(rewards)) is not None:
                kept.append((prompt, comps, adv))
        samples_f.flush()
        t_gen = time.time() - t_s

        n_total = sum(len(c) for _, c, _ in kept)
        grad_norm, loss_sum = 0.0, 0.0
        if kept:
            for prompt, comps, adv in kept:
                for k in range(0, len(comps), micro_batch):
                    loss = pg_loss(policy, prompt, comps[k : k + micro_batch],
                                   adv[k : k + micro_batch], pad, n_total)  # fmt: skip
                    loss.backward()
                    loss_sum += loss.item()
                    tokens += len(prompt) + sum(len(c) for c in comps[k : k + micro_batch])
            grad_norm = llm.clip_grad_norm(params, 1.0)
            opt.step()
            opt.zero_grad(set_to_none=True)
            llm.copy_lora(policy, sampler)
        step += 1
        all_r = [x for _, _, r in groups for x in r]
        rec = {"step": step, "prompts_drawn": drawn, "reward_mean": round(sum(all_r) / len(all_r), 4),
               "group_pass_rates": [round(sum(r) / len(r), 3) for _, _, r in groups],
               "groups_kept": len(kept), "loss": round(loss_sum, 6), "grad_norm": round(grad_norm, 4),
               "mean_completion_tokens": round(sum(len(x) for _, c, _ in groups for x in c) / len(all_r), 1),
               "gen_s": round(t_gen, 1), "elapsed_s": round(time.time() - t0, 1),
               "update_tokens_per_s": round(tokens / max(time.time() - t0, 1e-9), 1)}  # fmt: skip
        log.write(json.dumps(rec) + "\n")
        log.flush()
        print({k: v for k, v in rec.items() if k != "prompts_drawn"}, flush=True)
        if step % save_every == 0 or step == steps or cursor >= len(order):
            policy.save_pretrained(str(out / f"step{step}"))
            torch.save({"step": step, "cursor": cursor, "opt": opt.state_dict()}, out / "state.pt")
    drawn_all = [i for line in (out / "log.jsonl").read_text().splitlines()
                 for i in json.loads(line)["prompts_drawn"]]  # fmt: skip
    meta = {**llm.environment(), "algorithm": "GRPO: Dr GRPO advantages, DAPO dynamic sampling, "
            "on-policy (one update per batch), no KL",
            "init_adapter": llm.portable_path(init_adapter), "steps_planned": steps, "steps_done": step,
            "final_adapter": f"step{step}", "prompts_per_step": prompts_per_step, "group": group,
            "lr": lr, "micro_batch": micro_batch, "max_new_tokens": max_new_tokens,
            "temperature": temperature, "max_draws": max_draws, "loss_norm": LOSS_NORM,
            "seed": seed, "sampler_device": sampler_device, "update_device": "cpu",
            "prompts_used": drawn_all}  # fmt: skip
    (out / "rl_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return meta
