"""Milestone 3 CPU tests: prompt, records, metrics, bootstrap (no model needed)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from dispatchform.benchmark import load_items
from dispatchform.metrics import make_record, paired_bootstrap, summarize
from dispatchform.prompting import extract_answer, messages, pick_example, target_text

ITEMS = load_items(Path(__file__).resolve().parent.parent / "benchmark")
TRAIN = [i for i in ITEMS if i["split"] == "train"]
TEST = [i for i in ITEMS if i["split"] == "test"]


def test_worked_example_is_a_fixed_training_item() -> None:
    ex = pick_example(TRAIN)
    assert ex["split"] == "train" and ex["item_id"] == "train-0023-a-cf/r0"
    msgs = messages(TEST[0], ex)
    assert [m["role"] for m in msgs] == ["system", "user", "assistant", "user"]
    assert "reference" not in msgs[-1]["content"] and "meta" not in msgs[-1]["content"]
    assert json.loads(msgs[-1]["content"]) == TEST[0]["input"]


def test_extract_answer_strips_only_a_whole_fence() -> None:
    assert extract_answer('```json\n{"a": 1}\n```') == ('{"a": 1}', True)
    assert extract_answer('{"a": 1}') == ('{"a": 1}', False)
    assert extract_answer('Here: ```json\n{"a": 1}\n```')[1] is False


def test_malformed_and_truncated_stay_in_denominators() -> None:
    recs = [make_record(TEST[0], "m", "r", target_text(TEST[0]), "eos"),
            make_record(TEST[1], "m", "r", '{"version": 1, "objec', "length")]  # fmt: skip
    s = summarize(recs)
    assert s["semantic_pass"] == (1, 2)
    assert s["json_valid"] == (1, 2)
    assert s["truncated"] == (1, 2)


def test_paired_bootstrap_zero_for_identical_methods() -> None:
    recs = [make_record(i, "m", "r", target_text(i), "eos") for i in TEST[:20]]
    d, lo, hi = paired_bootstrap(recs, recs, n=200)
    assert d == lo == hi == 0.0


PREDICTIONS = Path(__file__).resolve().parent.parent / "predictions"
EXTRA = [PREDICTIONS.parent / "benchmark_v2" / "stress.jsonl",
         PREDICTIONS.parent / "benchmark_v3" / "heldout.jsonl",
         PREDICTIONS.parent / "benchmark_v4" / "heldout.jsonl"]  # fmt: skip
BY_ID = {i["item_id"]: i for i in ITEMS} | {
    i["item_id"]: i for p in EXTRA for i in map(json.loads, p.read_text().splitlines())
}


def _rescore(patterns: tuple[str, ...]) -> None:
    files = [p for pat in patterns for p in sorted(PREDICTIONS.glob(pat))]
    assert files, f"no frozen predictions found for {patterns}"
    for path in files:
        for line in path.read_text().splitlines():
            r = json.loads(line)
            again = make_record(BY_ID[r["item_id"]], r["method"], r["model_revision"],
                                r["raw_text"], r["finish_reason"])  # fmt: skip
            for key in ("parse_status", "solver_status", "feasible_set_equal", "semantic_pass"):
                assert again[key] == r[key], (path.name, r["item_id"], key)


def test_frozen_predictions_rescore_to_their_stored_verdicts() -> None:
    """The published tables come from stored verdicts; re-scoring the raw text must agree."""
    _rescore(("*_test.jsonl", "*_dev.jsonl", "*_stress.jsonl", "*_heldout_v3.jsonl"))


@pytest.mark.slow
def test_frozen_v4_predictions_rescore_to_their_stored_verdicts() -> None:
    """Same check for the v4 reserved set (fleets up to 14x16 use the solver-based check)."""
    _rescore(("*_heldout_v4.jsonl",))


def test_clip_grad_norm_refuses_corrupt_gradients() -> None:
    torch = pytest.importorskip("torch")
    from dispatchform.llm import clip_grad_norm

    p = torch.nn.Parameter(torch.zeros(4))
    p.grad = torch.tensor([3.0, 4.0, 0.0, 0.0])
    assert abs(clip_grad_norm([p], 1.0) - 5.0) < 1e-6
    assert abs(float(p.grad.norm()) - 1.0) < 1e-5
    for bad in (torch.tensor([1e4, 0.0, 0.0, 0.0]), torch.tensor([float("nan"), 0.0, 0.0, 0.0])):
        p.grad = bad
        with pytest.raises(FloatingPointError):
            clip_grad_norm([p], 1.0)
