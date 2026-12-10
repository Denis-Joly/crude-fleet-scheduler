"""Benchmark v4: RL prompts in trained wording only; a reserved held-out set in new wording."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from dispatchform.benchmark_v3 import train_combos
from dispatchform.benchmark_v4 import HELDOUT_SLICES, POOL_SLICES
from dispatchform.briefs import TEMPLATES
from dispatchform.briefs_v2 import V2, facts_of, render_v2
from dispatchform.briefs_v3 import HELDOUT
from dispatchform.briefs_v4 import RESERVED
from dispatchform.scenario import Scenario

HERE = Path(__file__).resolve().parent.parent
V4 = HERE / "benchmark_v4"
POOL = [json.loads(x) for x in (V4 / "rl_pool.jsonl").read_text().splitlines()]
HELD = [json.loads(x) for x in (V4 / "heldout.jsonl").read_text().splitlines()]
EARLIER = [*sorted((HERE / "benchmark").glob("*.jsonl")), HERE / "benchmark_v2" / "stress.jsonl",
           HERE / "benchmark_v3" / "train.jsonl", HERE / "benchmark_v3" / "heldout.jsonl"]  # fmt: skip
OLD = [json.loads(x) for p in EARLIER for x in p.read_text().splitlines()]


def test_slice_counts() -> None:
    for items, slices in ((POOL, POOL_SLICES), (HELD, HELDOUT_SLICES)):
        got = {n: sum(it["slice"] == n for it in items) for n, *_ in slices}
        assert got == {n: k for n, k, *_ in slices}


def test_no_scenario_is_shared_with_anything_earlier_or_across_files() -> None:
    pool, held = ({it["meta"]["equivalence_key"] for it in xs} for xs in (POOL, HELD))
    old = {it["meta"]["equivalence_key"] for it in OLD}
    assert len(pool) == len(POOL) and len(held) == len(HELD)
    assert not pool & held and not pool & old and not held & old


def test_reserved_wording_is_new_and_never_in_rl_prompts() -> None:
    v1 = {t for kind in TEMPLATES.values() for pool in kind.values() for t in pool}
    assert not set(RESERVED.templates()) & (v1 | set(V2.templates()) | set(HELDOUT.templates()))
    assert not any("v4_reserved" in it["phrasing_pool"] for it in POOL)
    assert {it["phrasing_pool"] for it in HELD if it["slice"] != "r_size"} <= {
        "v4_reserved", "v4_reserved+distractor"}  # fmt: skip


def test_reserved_briefs_state_exactly_the_facts() -> None:
    for it in HELD:
        if not it["phrasing_pool"].startswith("v4_reserved"):
            continue
        s = Scenario.from_json(it["meta"]["facts"])
        style = "distractor" if it["phrasing_pool"].endswith("+distractor") else "wording"
        text, stated = render_v2(s, style, it["meta"]["seed"], RESERVED)
        assert text == it["input"]["brief"] and stated == facts_of(s), it["item_id"]


def test_rl_prompts_use_v1_training_combinations_only() -> None:
    allowed = {c.name for c in train_combos(HERE / "benchmark")}
    assert {it["combo"] for it in POOL} <= allowed


def test_sizes() -> None:
    assert {it["size"] for it in POOL} == {"8x10", "10x12", "12x14"}
    by = {n: {it["size"] for it in HELD if it["slice"] == n} for n, *_ in HELDOUT_SLICES}
    assert by["r_size"] == {"10x12", "12x14", "14x16"} and by["r_both"] == {"10x12", "12x14"}


@pytest.mark.slow
def test_regeneration_is_identical() -> None:
    r = subprocess.run([sys.executable, str(HERE / "build_benchmark_v4.py"), "--check"],
                       capture_output=True, text=True, check=False)  # fmt: skip
    assert r.returncode == 0, r.stdout + r.stderr
