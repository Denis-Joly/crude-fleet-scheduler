"""Milestone 2: frozen benchmark integrity."""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from dispatchform.benchmark import (
    TEST_COMBOS,
    TRAIN_COMBOS,
    VAL_COMBOS,
    check_benchmark,
    equivalence_key,
    generate,
    load_items,
    verify_references,
)  # fmt: skip
from dispatchform.fixtures import BY_ID

BENCH = Path(__file__).resolve().parent.parent / "benchmark"


@pytest.fixture(scope="module")
def frozen() -> list[dict[str, Any]]:
    return load_items(BENCH)


def test_frozen_files_match_manifest() -> None:
    manifest = json.loads((BENCH / "manifest.json").read_text())
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((BENCH / name).read_bytes()).hexdigest() == digest, name


@pytest.mark.slow
def test_regeneration_is_identical_and_references_pass(frozen: list[dict[str, Any]]) -> None:
    fresh = generate()
    assert [json.dumps(i, sort_keys=True) for i in fresh] == [
        json.dumps(i, sort_keys=True) for i in frozen
    ]
    assert verify_references(fresh) == []


def test_frozen_benchmark_passes_split_checks(frozen: list[dict[str, Any]]) -> None:
    assert check_benchmark(frozen) == []


def test_split_sizes(frozen: list[dict[str, Any]]) -> None:
    n = {
        sp: len({i["scenario_id"] for i in frozen if i["split"] == sp})
        for sp in ("dev", "train", "val", "test")
    }
    assert n == {"dev": 32, "train": 800, "val": 100, "test": 200}
    test_slices = {sl: len({i["scenario_id"] for i in frozen if i["slice"] == sl}) for sl in
                   ("test_seen_combo_new_phrasing", "test_heldout_combo")}  # fmt: skip
    assert test_slices == {"test_seen_combo_new_phrasing": 100, "test_heldout_combo": 100}
    assert {"port_a", "port_b"} <= {i["scenario_id"] for i in frozen if i["split"] == "dev"}


def test_heldout_combos_are_disjoint_and_rules_covered() -> None:
    assert not set(TEST_COMBOS) & set(VAL_COMBOS)
    assert not (set(TEST_COMBOS) | set(VAL_COMBOS)) & set(TRAIN_COMBOS)


def test_check_detects_leaked_family(frozen: list[dict[str, Any]]) -> None:
    leaked = copy.deepcopy(next(i for i in frozen if i["split"] == "train"))
    leaked.update(split="test", slice="test_seen_combo_new_phrasing", item_id="leak/r0")
    problems = check_benchmark([*frozen, leaked])
    assert any("family" in p for p in problems)
    assert any("equivalent scenario" in p for p in problems)


def test_check_detects_missing_slice(frozen: list[dict[str, Any]]) -> None:
    problems = check_benchmark([i for i in frozen if i["slice"] != "test_heldout_combo"])
    assert "missing slice test_heldout_combo" in problems


def test_check_detects_heldout_combo_in_training(frozen: list[dict[str, Any]]) -> None:
    items = copy.deepcopy(frozen)
    next(i for i in items if i["split"] == "train")["combo"] = TEST_COMBOS[0].name
    assert any("held-out combo" in p for p in check_benchmark(items))


def test_equivalence_key_ignores_names_and_order() -> None:
    s = BY_ID["port_a"]
    ren = {"Aster": "Oak", "Birch": "Elm", "East": "Gulf", "West": "Bay"}
    renamed = dataclasses.replace(
        s,
        vessels=("Elm", "Oak"),
        cargoes=("Bay", "Gulf"),
        cost={(ren[v], ren[c]): x for (v, c), x in s.cost.items()},
        forbidden=frozenset((ren[v], ren[c]) for v, c in s.forbidden),
    )
    assert equivalence_key(renamed) == equivalence_key(s)
    assert equivalence_key(BY_ID["port_b"]) != equivalence_key(s)


def test_siblings_are_minimal_pairs(frozen: list[dict[str, Any]]) -> None:
    by_sid = {i["item_id"]: i for i in frozen}
    flips = 0
    for it in frozen:
        base_id = it["meta"]["sibling_of"]
        if base_id is None or not it["item_id"].endswith("/r0"):
            continue
        base = by_sid[f"{base_id}/r0"]
        assert base["family_id"] == it["family_id"] and base["split"] == it["split"]
        a, b = base["input"]["brief"].split(". "), it["input"]["brief"].split(". ")
        if (
            len(a) == len(b)
            and base["meta"]["facts"]["facts"]["budget"] == it["meta"]["facts"]["facts"]["budget"]
        ):
            assert sum(x != y for x, y in zip(a, b, strict=True)) == 1
            flips += 1
    assert flips > 50
