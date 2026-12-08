"""The solver-based verifier must agree with enumeration exactly, and scale past it."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from dispatchform import linear
from dispatchform.benchmark import load_items
from dispatchform.evaluate import ENUMERATION_LIMIT, score
from dispatchform.fixtures import FAULTS as HAND_FAULTS
from dispatchform.fixtures import equivalent_rewrite, faulty
from dispatchform.formulation import compile_model, model_accepts, parse
from dispatchform.linear import LinearRow, UndecidedError, find_disagreement
from dispatchform.prompting import extract_answer
from dispatchform.reference import reference_formulation
from dispatchform.scaling import FAULTS, faulty_text, large_scenario, reference_text
from dispatchform.scenario import Scenario
from dispatchform.verifier import all_matrices, brief_rows, ground_truth, optimum_milp
from dispatchform.verifier import satisfies_brief as brief_allows

HERE = Path(__file__).resolve().parent.parent
ITEMS = load_items(HERE / "benchmark")
SCENARIOS = list({i["scenario_id"]: Scenario.from_json(i["meta"]["facts"]) for i in ITEMS}.values())
DEV = {s.scenario_id: s for s in SCENARIOS if s.scenario_id in {n for _, n, _ in HAND_FAULTS}}
KEYS = ("parse_status", "feasible_set_equal", "true_optimum", "cost_correct", "semantic_pass")


def _same(a: object, b: object) -> bool:
    return all(getattr(a, k) == getattr(b, k) for k in KEYS)


def _genuine_witness(s: Scenario, text: str, witness: tuple[int, ...]) -> bool:
    accepted = model_accepts(compile_model(parse(text, s), s), s, witness)
    return accepted != brief_allows(s, witness)


# --- the two encodings of the brief are the same rules -----------------------


def test_linear_brief_rows_match_the_predicate_on_every_benchmark_scenario() -> None:
    for s in SCENARIOS:
        mats = np.array(list(all_matrices(s)))
        rows = brief_rows(s)
        by_rows = np.ones(len(mats), dtype=bool)
        for r in rows:
            lhs = mats @ np.array(r.coef)
            if r.lb is not None:
                by_rows &= lhs >= r.lb
            if r.ub is not None:
                by_rows &= lhs <= r.ub
        by_pred = np.array([brief_allows(s, tuple(x)) for x in mats])
        assert (by_rows == by_pred).all(), s.scenario_id


def test_milp_optimum_matches_enumeration_on_every_benchmark_scenario() -> None:
    for s in SCENARIOS:
        best = optimum_milp(s)
        assert (best[0] if best else None) == ground_truth(s).optimum, s.scenario_id


# --- same verdicts as enumeration ---------------------------------------------


@pytest.mark.parametrize("s", DEV.values(), ids=lambda s: s.scenario_id)
def test_milp_agrees_on_references_and_rewrites(s: Scenario) -> None:
    for f in (reference_formulation(s), equivalent_rewrite(s)):
        text = json.dumps(f)
        assert _same(score(s, text, method="milp"), score(s, text, method="enumerate"))
        assert score(s, text, method="milp").semantic_pass


@pytest.mark.parametrize(("name", "sid"), [(n, s) for n, s, _ in HAND_FAULTS], ids=lambda x: x)
def test_milp_agrees_on_hand_injected_faults(name: str, sid: str) -> None:
    s = DEV[sid]
    text = json.dumps(faulty(name, sid))
    m = score(s, text, method="milp")
    assert _same(m, score(s, text, method="enumerate"))
    assert not m.semantic_pass and m.verifier == "milp"
    if m.witness is not None:
        assert _genuine_witness(s, text, m.witness)


@pytest.mark.slow
def test_milp_agrees_on_every_frozen_prediction() -> None:
    by_id = {i["item_id"]: i for i in ITEMS}
    v1_splits = {"dev", "train", "val", "test"}  # v1-sized items, where enumeration is the oracle
    paths = [p for p in sorted((HERE / "predictions").glob("*.jsonl"))
             if p.stem.rsplit("_", 1)[-1] in v1_splits]  # fmt: skip
    assert paths
    for path in paths:
        for line in path.read_text().splitlines():
            r = json.loads(line)
            s = Scenario.from_json(by_id[r["item_id"]]["meta"]["facts"])
            text, _ = extract_answer(r["raw_text"])
            m = score(s, text, method="milp")
            assert _same(m, score(s, text, method="enumerate")), (path.name, r["item_id"])
            if m.witness is not None:
                assert _genuine_witness(s, text, m.witness), (path.name, r["item_id"])


def test_auto_uses_enumeration_up_to_the_limit_and_milp_beyond() -> None:
    small = DEV["port_a"]
    assert len(small.pairs) <= ENUMERATION_LIMIT
    assert score(small, json.dumps(reference_formulation(small))).verifier == "enumerate"
    big = large_scenario(4, 3)
    assert len(big.pairs) > ENUMERATION_LIMIT
    assert score(big, reference_text(big)).verifier == "milp"


# --- beyond enumeration -------------------------------------------------------


@pytest.mark.parametrize(("nv", "nc"), [(10, 15), (20, 30)])
def test_large_reference_passes_and_every_fault_is_caught(nv: int, nc: int) -> None:
    s = large_scenario(nv, nc)
    assert 2 ** len(s.pairs) > 10**40  # far past enumeration
    ref = score(s, reference_text(s))
    assert ref.semantic_pass and ref.verifier == "milp"
    for fault in FAULTS:
        text = faulty_text(s, fault)
        v = score(s, text)
        assert not v.semantic_pass and v.witness is not None, fault
        assert _genuine_witness(s, text, v.witness), fault
        assert v.witness_brief_allows == brief_allows(s, v.witness), fault


def test_undecided_query_never_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    s = large_scenario(4, 3)

    def give_up(*_: object, **__: object) -> None:
        raise UndecidedError("time limit")

    monkeypatch.setattr(linear, "find_point", give_up)
    # A formulation that differs from the brief, so the check must run a query.
    v = score(s, faulty_text(s, "drop_ban"))
    assert v.verifier == "milp_undecided" and not v.semantic_pass and not v.feasible_set_equal


# --- the query layer ----------------------------------------------------------


def test_rows_reject_non_integer_data() -> None:
    with pytest.raises(ValueError, match="non-integer"):
        LinearRow((1, 0), None, 0.5)  # type: ignore[arg-type]


def test_canonical_form_identifies_equal_rules() -> None:
    assert LinearRow((1, 0), 0, 0).canonical() == LinearRow((1, 0), None, 0).canonical()
    assert LinearRow((1, 0), 1, 1).canonical() == LinearRow((1, 0), 1, None).canonical()
    assert LinearRow((1, 1), 1, 1).canonical() != LinearRow((1, 1), None, 1).canonical()


def test_disagreement_is_found_in_both_directions() -> None:
    exactly_one = [LinearRow((1, 1), 1, 1)]
    at_most_one = [LinearRow((1, 1), None, 1)]
    x, a_accepts = find_disagreement(2, exactly_one, at_most_one)  # type: ignore[misc]
    assert x == (0, 0) and a_accepts is False
    x, a_accepts = find_disagreement(2, at_most_one, exactly_one)  # type: ignore[misc]
    assert x == (0, 0) and a_accepts is True
    assert find_disagreement(2, exactly_one, [LinearRow((1, 1), 1, None), *at_most_one]) is None
