"""GRPO pieces: advantages, the policy-gradient sign, and the sampler weight copy."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from dispatchform.rl import advantages, truncate_jsonl

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")
peft = pytest.importorskip("peft")


def test_advantages_center_and_skip_uninformative_groups() -> None:
    adv = advantages([1.0, 0.0, 0.0, 1.0])
    assert adv == [0.5, -0.5, -0.5, 0.5] and sum(adv) == 0
    assert advantages([1.0, 1.0, 1.0]) is None
    assert advantages([0.0, 0.0]) is None


def _tiny(seed: int) -> object:
    torch.manual_seed(seed)
    cfg = transformers.Qwen2Config(vocab_size=32, hidden_size=16, intermediate_size=32,
                                   num_hidden_layers=1, num_attention_heads=2,
                                   num_key_value_heads=1, max_position_embeddings=64)  # fmt: skip
    base = transformers.Qwen2ForCausalLM(cfg)
    lora = peft.LoraConfig(r=2, lora_alpha=4, target_modules=["q_proj", "v_proj"],
                           init_lora_weights=False)  # fmt: skip
    return peft.get_peft_model(base, lora)


def test_policy_gradient_raises_rewarded_completion() -> None:
    from dispatchform.rl import completion_logprob, pg_loss

    model = _tiny(0)
    prompt, good, bad = [1, 2, 3], [4, 5, 6], [7, 8, 9]
    before = completion_logprob(model, prompt, [good, bad], pad=0).detach()
    opt = torch.optim.SGD([p for p in model.parameters() if p.requires_grad], lr=1.0)
    for _ in range(5):
        pg_loss(model, prompt, [good, bad], [0.5, -0.5], pad=0, n_total=2).backward()
        opt.step()
        opt.zero_grad()
    after = completion_logprob(model, prompt, [good, bad], pad=0).detach()
    assert after[0] > before[0] and after[1] < before[1]


def test_completion_logprob_matches_manual_sum() -> None:
    from dispatchform.rl import completion_logprob

    model = _tiny(1)
    prompt, comp = [1, 2, 3], [4, 5]
    got = completion_logprob(model, prompt, [comp], pad=0)[0]
    logits = model(input_ids=torch.tensor([prompt + comp])).logits[0]
    logp = torch.log_softmax(logits.float(), -1)
    want = logp[2, 4] + logp[3, 5]
    assert torch.allclose(got, want, atol=1e-5)


def test_copy_lora_makes_sampler_match_policy() -> None:
    from dispatchform.llm import copy_lora

    a, b = _tiny(2), _tiny(3)
    n = copy_lora(a, b)
    assert n > 0
    pa, pb = dict(a.named_parameters()), dict(b.named_parameters())
    assert all(torch.equal(pa[k], pb[k]) for k in pa if "lora_" in k)


def test_shared_prompt_logprob_matches_plain_values_and_gradients() -> None:
    from dispatchform.rl import completion_logprob, shared_prompt_logprob

    model = _tiny(4)
    prompt, comps = [1, 2, 3, 4], [[5, 6, 7], [8, 9], [10]]
    params = [p for p in model.parameters() if p.requires_grad]
    plain = completion_logprob(model, prompt, comps, pad=0)
    g_plain = torch.autograd.grad(plain.sum(), params)
    shared = shared_prompt_logprob(model, prompt, comps, pad=0)
    g_shared = torch.autograd.grad(shared.sum(), params)
    assert torch.allclose(plain, shared, atol=1e-5)
    assert all(torch.allclose(a, b, atol=1e-5) for a, b in zip(g_plain, g_shared, strict=True))


def test_truncate_jsonl_drops_steps_after_checkpoint(tmp_path: Path) -> None:
    path = tmp_path / "log.jsonl"
    path.write_text("".join(json.dumps({"step": k, "x": k}) + "\n" for k in (1, 2, 3, 4)))
    assert truncate_jsonl(path, max_step=2) == 2
    assert [json.loads(line)["step"] for line in path.read_text().splitlines()] == [1, 2]
    assert truncate_jsonl(tmp_path / "missing.jsonl", max_step=0) == 0


def test_portable_path_strips_machine_prefix() -> None:
    from dispatchform.llm import EXPERIMENT_DIR, portable_path

    assert portable_path(EXPERIMENT_DIR / "runs" / "v3" / "epoch2") == "runs/v3/epoch2"
    assert portable_path("runs/v3/epoch2") == "runs/v3/epoch2"
    assert portable_path(None) is None
