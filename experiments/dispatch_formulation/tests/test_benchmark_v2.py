"""Benchmark v2 (stress-test set): frozen, faithful, disjoint from v1 and from training."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from dispatchform.benchmark_v2 import SLICES
from dispatchform.briefs import TEMPLATES
from dispatchform.briefs_v2 import ALL_TEMPLATES, facts_of, render_v2
from dispatchform.scenario import Scenario
from dispatchform.written_v2 import WRITTEN

HERE = Path(__file__).resolve().parent.parent
ITEMS = [
    json.loads(line) for line in (HERE / "benchmark_v2" / "stress.jsonl").read_text().splitlines()
]
V1 = [json.loads(line) for p in sorted((HERE / "benchmark").glob("*.jsonl"))
      for line in p.read_text().splitlines()]  # fmt: skip


def test_slices_and_sizes() -> None:
    counts = {s: sum(it["slice"] == s for it in ITEMS) for s, _ in SLICES}
    assert counts == dict(SLICES)
    assert sum(it["slice"] == "v2_written" for it in ITEMS) == len(WRITTEN)
    big = {it["size"] for it in ITEMS if it["slice"] == "v2_scale"}
    assert big == {"4x4", "5x6", "6x8", "8x10"}
    for it in ITEMS:
        if it["slice"] in ("v2_wording", "v2_distractor"):
            nv, nc = map(int, it["size"].split("x"))
            assert 2 <= nv <= 3 and 1 <= nc <= 3


def test_every_effect_is_represented_in_every_generated_slice() -> None:
    for s, _ in SLICES:
        effects = {it["meta"]["effect"] for it in ITEMS if it["slice"] == s}
        assert effects == {"binding", "slack", "infeasible"}, s


def test_nothing_repeats_v1() -> None:
    v1_keys = {it["meta"]["equivalence_key"] for it in V1}
    assert not v1_keys & {it["meta"]["equivalence_key"] for it in ITEMS}
    # A bare rule set can share its wording with v1 ("lift every cargo exactly once ...")
    # while the fleet and costs differ; what must never repeat is the whole model input.
    v1_inputs = {json.dumps(it["input"], sort_keys=True) for it in V1}
    assert not v1_inputs & {json.dumps(it["input"], sort_keys=True) for it in ITEMS}
    v1_briefs = {it["input"]["brief"] for it in V1}
    new_wording = [it for it in ITEMS if it["slice"] in ("v2_wording", "v2_written")]
    assert not v1_briefs & {it["input"]["brief"] for it in new_wording}


def test_v2_wording_never_reuses_a_v1_template() -> None:
    v1 = {t for kind in TEMPLATES.values() for pool in kind.values() for t in pool}
    assert not v1 & set(ALL_TEMPLATES)


def test_wording_slice_states_exactly_the_facts() -> None:
    for it in ITEMS:
        if it["slice"] != "v2_wording":
            continue
        s = Scenario.from_json(it["meta"]["facts"])
        text, stated = render_v2(s, "wording", it["meta"]["seed"])
        assert text == it["input"]["brief"]
        assert stated == facts_of(s), it["item_id"]


def test_model_input_hides_answers() -> None:
    for it in ITEMS:
        assert set(it["input"]) == {"vessels", "cargoes", "cost_usd", "brief"}


@pytest.mark.slow
def test_regeneration_is_identical() -> None:
    r = subprocess.run([sys.executable, str(HERE / "build_benchmark_v2.py"), "--check"],
                       capture_output=True, text=True, check=False)  # fmt: skip
    assert r.returncode == 0, r.stdout + r.stderr
