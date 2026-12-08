"""Benchmark v3: training additions and a held-out set that share no scenario and no wording."""

from __future__ import annotations

import json
import random
import subprocess
import sys
from pathlib import Path

import pytest
from dispatchform.benchmark_v3 import HELDOUT_SLICES, TRAIN_SLICES, brief_v3, train_combos
from dispatchform.briefs import TEMPLATES
from dispatchform.briefs_v2 import V2, facts_of, render_v2
from dispatchform.briefs_v3 import HELDOUT
from dispatchform.evaluate import score
from dispatchform.scenario import Scenario

HERE = Path(__file__).resolve().parent.parent
V3 = HERE / "benchmark_v3"
TRAIN = [json.loads(x) for x in (V3 / "train.jsonl").read_text().splitlines()]
HELD = [json.loads(x) for x in (V3 / "heldout.jsonl").read_text().splitlines()]
OLD = [json.loads(x) for p in [*sorted((HERE / "benchmark").glob("*.jsonl")),
                               HERE / "benchmark_v2" / "stress.jsonl"]
       for x in p.read_text().splitlines()]  # fmt: skip


def test_slice_counts() -> None:
    for items, slices in ((TRAIN, TRAIN_SLICES), (HELD, HELDOUT_SLICES)):
        assert {n: sum(it["slice"] == n for it in items) for n, *_ in slices} == {
            n: k for n, k, *_ in slices
        }


def test_no_scenario_is_shared_between_any_two_sets() -> None:
    keys = [{it["meta"]["equivalence_key"] for it in xs} for xs in (TRAIN, HELD, OLD)]
    assert len(keys[0]) == len(TRAIN) and len(keys[1]) == len(HELD)
    assert not keys[0] & keys[1] and not keys[0] & keys[2] and not keys[1] & keys[2]


def test_heldout_wording_is_new() -> None:
    v1 = {t for kind in TEMPLATES.values() for pool in kind.values() for t in pool}
    assert not set(HELDOUT.templates()) & (v1 | set(V2.templates()))
    assert {it["phrasing_pool"] for it in HELD} <= {"v3_heldout", "v3_heldout+distractor"}
    assert not {it["phrasing_pool"] for it in TRAIN} & {"v3_heldout", "v3_heldout+distractor"}


def test_heldout_states_exactly_the_facts() -> None:
    for it in HELD:
        s = Scenario.from_json(it["meta"]["facts"])
        style = "distractor" if it["slice"] == "h_distractor" else "wording"
        text, stated = render_v2(s, style, it["meta"]["seed"], HELDOUT)
        assert text == it["input"]["brief"] and stated == facts_of(s), it["item_id"]


def test_training_keeps_v1_heldout_combinations_unseen() -> None:
    allowed = {c.name for c in train_combos(HERE / "benchmark")}
    assert {it["combo"] for it in TRAIN} <= allowed


def test_training_references_pass_the_verifier_on_a_sample() -> None:
    for it in random.Random(0).sample(TRAIN, 60):
        s = Scenario.from_json(it["meta"]["facts"])
        assert score(s, json.dumps(it["reference"])).semantic_pass, it["item_id"]
        if it["phrasing_pool"].startswith("v2_bank"):
            assert brief_v3(s, it["phrasing_pool"].replace("v2_bank", "bank"), V2,
                            it["meta"]["seed"]) == it["input"]["brief"]  # fmt: skip


def test_restatements_come_after_the_rule_they_repeat() -> None:
    for it in HELD + TRAIN:
        brief = it["input"]["brief"]
        for prefix in ("Reminder: ", "Note again: ", "To repeat: ", "As already said: "):
            if prefix in brief:
                rule = brief.split(prefix, 1)[1].split(". ")[0]
                assert brief.index(rule) < brief.index(prefix), it["item_id"]


@pytest.mark.slow
def test_regeneration_is_identical() -> None:
    r = subprocess.run([sys.executable, str(HERE / "build_benchmark_v3.py"), "--check"],
                       capture_output=True, text=True, check=False)  # fmt: skip
    assert r.returncode == 0, r.stdout + r.stderr
