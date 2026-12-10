"""Model loading, greedy generation and LoRA fine-tuning (needs the `research` extra)."""

from __future__ import annotations

import json
import math
import platform
import random
import time
from pathlib import Path
from typing import Any

import peft
import torch
import transformers
from peft import LoraConfig, PeftModel, get_peft_model
from transformers import AutoModelForCausalLM, AutoTokenizer

from dispatchform.prompting import PROMPT_VERSION, messages, target_text

MODEL_ID = "Qwen/Qwen2.5-Coder-1.5B-Instruct"
REVISION = "2e1fd397ee46e1388853d2af2c993145b0f1098a"  # pinned Hub commit


_DEVICE: str | None = None


def set_device(name: str | None) -> None:
    """Override auto-detection. Training defaults to CPU: see clip_grad_norm."""
    global _DEVICE
    _DEVICE = name


def device() -> str:
    if _DEVICE:
        return _DEVICE
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


def dtype(on: str | None = None) -> torch.dtype:
    """fp32 on CPU (verified gradients); bf16 on accelerators."""
    return torch.float32 if (on or device()) == "cpu" else torch.bfloat16


EXPERIMENT_DIR = Path(__file__).resolve().parent.parent


def portable_path(path: Path | str | None) -> str | None:
    """A path for run metadata: relative to the experiment directory when inside it.

    Keeps machine-specific prefixes (home directories) out of committed metadata.
    """
    if path is None:
        return None
    full = (
        (EXPERIMENT_DIR / path).resolve() if not Path(path).is_absolute() else Path(path).resolve()
    )
    try:
        return str(full.relative_to(EXPERIMENT_DIR))
    except ValueError:
        return str(path)


def environment() -> dict[str, Any]:
    return {"model_id": MODEL_ID, "revision": REVISION, "dtype": str(dtype()), "device": device(),
            "machine": platform.machine(), "processor": platform.processor(),
            "torch": torch.__version__, "transformers": transformers.__version__,
            "peft": peft.__version__, "python": platform.python_version(),
            "prompt_version": PROMPT_VERSION}  # fmt: skip


def load_tokenizer() -> Any:
    tok = AutoTokenizer.from_pretrained(MODEL_ID, revision=REVISION)
    tok.padding_side = "left"
    return tok


def load_model(adapter: Path | None = None, trainable: bool = False, on: str | None = None) -> Any:
    """Base model (plus adapter) on ``on`` (default: :func:`device`), in that device's dtype."""
    model = AutoModelForCausalLM.from_pretrained(MODEL_ID, revision=REVISION, dtype=dtype(on))
    model.to(on or device())
    if adapter is not None:
        model = PeftModel.from_pretrained(model, str(adapter), is_trainable=trainable)
    if not trainable:
        model.eval()
    return model


def prompt_ids(tok: Any, item: dict[str, Any], example: dict[str, Any]) -> list[int]:
    text = tok.apply_chat_template(
        messages(item, example), add_generation_prompt=True, tokenize=False
    )
    return tok(text, add_special_tokens=False)["input_ids"]


def target_ids(tok: Any, item: dict[str, Any]) -> list[int]:
    """Completion tokens: reference JSON then the chat end-of-turn token."""
    return tok(target_text(item) + "<|im_end|>", add_special_tokens=False)["input_ids"]


@torch.no_grad()
def generate(model: Any, tok: Any, prompts: list[list[int]], max_new_tokens: int,
             batch_size: int) -> list[tuple[str, str]]:  # fmt: skip
    """Greedy decoding. Returns (text, finish_reason) per prompt, in input order."""
    eos = {tok.convert_tokens_to_ids("<|im_end|>"), tok.eos_token_id}
    order = sorted(range(len(prompts)), key=lambda i: len(prompts[i]))
    out: list[tuple[str, str]] = [("", "")] * len(prompts)
    for start in range(0, len(order), batch_size):
        idx = order[start : start + batch_size]
        width = max(len(prompts[i]) for i in idx)
        ids = torch.tensor(
            [[tok.pad_token_id] * (width - len(prompts[i])) + prompts[i] for i in idx]
        )
        mask = torch.tensor([[0] * (width - len(prompts[i])) + [1] * len(prompts[i]) for i in idx])
        gen = model.generate(input_ids=ids.to(model.device), attention_mask=mask.to(model.device),
                             do_sample=False, max_new_tokens=max_new_tokens,
                             pad_token_id=tok.pad_token_id, eos_token_id=sorted(eos))  # fmt: skip
        for row, i in zip(gen[:, width:].tolist(), idx, strict=True):
            stop = next((k for k, t in enumerate(row) if t in eos), None)
            text = tok.decode(row[:stop] if stop is not None else row, skip_special_tokens=True)
            out[i] = (text, "eos" if stop is not None else "length")
    return out


@torch.no_grad()
def sample(model: Any, tok: Any, prompt: list[int], n: int, max_new_tokens: int,
           temperature: float = 1.0) -> list[tuple[list[int], str, str]]:  # fmt: skip
    """``n`` sampled completions of one prompt: (token ids up to and including the
    end-of-turn token, decoded text, finish reason)."""
    eos = {tok.convert_tokens_to_ids("<|im_end|>"), tok.eos_token_id}
    ids = torch.tensor([prompt] * n, device=model.device)
    gen = model.generate(input_ids=ids, attention_mask=torch.ones_like(ids), do_sample=True,
                         temperature=temperature, top_p=1.0, top_k=0,
                         max_new_tokens=max_new_tokens, pad_token_id=tok.pad_token_id,
                         eos_token_id=sorted(eos))  # fmt: skip
    out = []
    for row in gen[:, len(prompt) :].tolist():
        stop = next((k for k, t in enumerate(row) if t in eos), None)
        kept = row[: stop + 1] if stop is not None else row
        text = tok.decode(row[:stop] if stop is not None else row, skip_special_tokens=True)
        out.append((kept, text, "eos" if stop is not None else "length"))
    return out


@torch.no_grad()
def copy_lora(src: Any, dst: Any) -> int:
    """Copy every LoRA tensor of ``src`` into ``dst`` (casting device and dtype)."""
    target = dict(dst.named_parameters())
    n = 0
    for name, p in src.named_parameters():
        if "lora_" in name:
            target[name].copy_(p.detach().to(target[name].device, target[name].dtype))
            n += 1
    return n


# --- training ------------------------------------------------------------------
def encode_examples(
    tok: Any, items: list[dict[str, Any]], example: dict[str, Any]
) -> list[tuple[list[int], list[int]]]:
    return [(prompt_ids(tok, it, example), target_ids(tok, it)) for it in items]


def _collate(batch: list[tuple[list[int], list[int]]], pad: int) -> dict[str, torch.Tensor]:
    width = max(len(p) + len(t) for p, t in batch)
    ids, labels, mask = [], [], []
    for p, t in batch:
        n_pad = width - len(p) - len(t)  # right padding for training
        ids.append(p + t + [pad] * n_pad)
        labels.append([-100] * len(p) + t + [-100] * n_pad)  # loss on completion only
        mask.append([1] * (len(p) + len(t)) + [0] * n_pad)
    return {
        k: torch.tensor(v)
        for k, v in (("input_ids", ids), ("labels", labels), ("attention_mask", mask))
    }


def clip_grad_norm(
    params: list[torch.nn.Parameter], max_norm: float, sane_limit: float = 1e3
) -> float:
    """Global-norm gradient clipping that refuses corrupt gradients.

    Raises if the norm is non-finite or above ``sane_limit``. On MPS (torch
    2.15, M2 Max) the LoRA backward pass nondeterministically wrote gradients
    with norm ~1e7 where CPU gave ~0.25 for the same batch (SDPA and eager
    attention, bf16 and fp32; repeated reads agreed, so not a read race).
    Clipping silently hid this by scaling updates to ~0, so a corrupt step
    must stop the run instead.
    """
    grads = [p.grad for p in params if p.grad is not None]
    norm = math.sqrt(sum(float(g.detach().float().pow(2).sum()) for g in grads))
    if not math.isfinite(norm) or norm > sane_limit:
        raise FloatingPointError(f"gradient norm {norm:.4g} > {sane_limit}; corrupt backward pass?")
    if norm > max_norm:
        coef = max_norm / (norm + 1e-6)
        for g in grads:
            g.mul_(coef)
    return norm


def _mem_gb() -> float:
    if device() == "mps":
        return torch.mps.driver_allocated_memory() / 1e9
    if device() == "cuda":
        return torch.cuda.max_memory_allocated() / 1e9
    import resource  # CPU: peak resident set size (bytes on macOS, KiB on Linux)

    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return rss / 1e9 if platform.system() == "Darwin" else rss * 1024 / 1e9


def train_lora(data: list[tuple[list[int], list[int]]], out: Path, *, epochs: int = 3,
               lr: float = 2e-4, rank: int = 16, alpha: int = 32, micro_batch: int = 4,
               grad_accum: int = 4, seed: int = 0, warmup_steps: int = 20,
               max_steps: int | None = None, log_every: int = 10,
               resume: bool = False, init_adapter: Path | None = None) -> dict[str, Any]:  # fmt: skip
    """Supervised LoRA on (prompt, completion) token pairs; saves an adapter per epoch."""
    out.mkdir(parents=True, exist_ok=True)
    random.seed(seed)
    torch.manual_seed(seed)
    tok = load_tokenizer()
    base = load_model()
    base.config.use_cache = False
    cfg = LoraConfig(r=rank, lora_alpha=alpha, lora_dropout=0.0, target_modules=["q_proj", "v_proj"],
                     task_type="CAUSAL_LM")  # fmt: skip
    start_epoch = 0
    if resume and (out / "state.pt").exists():
        state = torch.load(out / "state.pt", weights_only=False)
        start_epoch = state["epoch"]
        model = PeftModel.from_pretrained(base, str(out / f"epoch{start_epoch}"), is_trainable=True)
    elif init_adapter is not None:  # continue training an existing adapter
        model = PeftModel.from_pretrained(base, str(init_adapter), is_trainable=True)
        state = None
    else:
        model = get_peft_model(base, cfg)
        state = None
    model.train()
    params = [p for p in model.parameters() if p.requires_grad]
    n_trainable = sum(p.numel() for p in params)
    n_total = sum(p.numel() for p in model.parameters())
    steps_per_epoch = math.ceil(len(data) / (micro_batch * grad_accum))
    total_steps = max_steps or steps_per_epoch * epochs
    opt = torch.optim.AdamW(params, lr=lr, weight_decay=0.0)
    sched = torch.optim.lr_scheduler.LambdaLR(
        opt, lambda s: min(1.0, (s + 1) / warmup_steps) * max(0.0, 1 - s / total_steps)
    )
    if state is not None:
        opt.load_state_dict(state["opt"])
        sched.load_state_dict(state["sched"])
    log = (out / "log.jsonl").open("a")
    t0, step, peak, tokens = time.time(), (state or {}).get("step", 0), 0.0, 0
    pad = tok.pad_token_id
    done = False
    for epoch in range(start_epoch, epochs):
        order = list(range(len(data)))
        random.Random(f"{seed}:{epoch}").shuffle(order)
        micro = [order[i : i + micro_batch] for i in range(0, len(order), micro_batch)]
        for k in range(0, len(micro), grad_accum):
            group = micro[k : k + grad_accum]
            n_tgt = sum(len(data[i][1]) for mb in group for i in mb)
            loss_sum = 0.0
            for mb in group:
                batch = {
                    key: v.to(model.device)
                    for key, v in _collate([data[i] for i in mb], pad).items()
                }
                logits = model(
                    input_ids=batch["input_ids"], attention_mask=batch["attention_mask"]
                ).logits
                loss = (
                    torch.nn.functional.cross_entropy(
                        logits[:, :-1].float().reshape(-1, logits.size(-1)),
                        batch["labels"][:, 1:].reshape(-1),
                        ignore_index=-100,
                        reduction="sum",
                    )
                    / n_tgt
                )
                loss.backward()
                loss_sum += loss.item()
                tokens += int(batch["attention_mask"].sum())
            grad_norm = clip_grad_norm(params, 1.0)
            opt.step()
            sched.step()
            opt.zero_grad(set_to_none=True)
            step += 1
            peak = max(peak, _mem_gb())
            if step % log_every == 0 or step == 1:
                rec = {"step": step, "epoch": epoch + 1, "loss": round(loss_sum, 5), "grad_norm": round(grad_norm, 4),
                       "lr": sched.get_last_lr()[0], "elapsed_s": round(time.time() - t0, 1),
                       "tokens_per_s": round(tokens / (time.time() - t0), 1)}  # fmt: skip
                log.write(json.dumps(rec) + "\n")
                log.flush()
                print(rec, flush=True)
            if max_steps and step >= max_steps:
                done = True
                break
        tag = f"epoch{epoch + 1}" if not done else "final"
        model.save_pretrained(str(out / tag))
        torch.save({"epoch": epoch + 1, "step": step, "opt": opt.state_dict(),
                    "sched": sched.state_dict()}, out / "state.pt")  # fmt: skip
        if done:
            break
    meta = {**environment(), "epochs": epochs, "lr": lr, "rank": rank, "alpha": alpha,
            "target_modules": ["q_proj", "v_proj"], "micro_batch": micro_batch,
            "grad_accum": grad_accum, "effective_batch": micro_batch * grad_accum, "seed": seed,
            "warmup_steps": warmup_steps, "steps": step, "n_examples": len(data),
            "trainable_params": n_trainable, "total_params": n_total,
            "peak_memory_gb": round(peak, 2), "elapsed_s": round(time.time() - t0, 1),
            "train_tokens_per_s": round(tokens / (time.time() - t0), 1),
            "max_sequence_tokens": max(len(p) + len(t) for p, t in data),
            "context_window": base.config.max_position_embeddings}  # fmt: skip
    (out / "train_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    return {"model": model, "tokenizer": tok, "meta": meta}
