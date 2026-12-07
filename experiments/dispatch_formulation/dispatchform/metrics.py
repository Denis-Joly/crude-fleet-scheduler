"""Prediction records, aggregate metrics and the paired family bootstrap."""

from __future__ import annotations

import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from dispatchform.evaluate import score
from dispatchform.prompting import extract_answer
from dispatchform.scenario import Scenario


def make_record(item: dict[str, Any], method: str, model_revision: str, raw: str,
                finish_reason: str) -> dict[str, Any]:  # fmt: skip
    s = Scenario.from_json(item["meta"]["facts"])
    text, fenced = extract_answer(raw)
    v = score(s, text)
    return {
        "item_id": item["item_id"], "scenario_id": item["scenario_id"],
        "family_id": item["family_id"], "split": item["split"], "slice": item["slice"],
        "method": method, "model_revision": model_revision, "raw_text": raw,
        "finish_reason": finish_reason, "fenced": fenced,
        "parse_status": v.parse_status, "parse_error": v.parse_error,
        "solver_status": v.solver_status, "returned_plan": v.returned_plan,
        "returned_cost": v.returned_cost, "true_optimum": v.true_optimum,
        "brief_feasible": v.true_optimum is not None, "objective_ok": v.objective_ok,
        "feasible_set_equal": v.feasible_set_equal,
        "plan_reference_feasible": v.plan_reference_feasible, "cost_correct": v.cost_correct,
        "witness": v.witness, "semantic_pass": v.semantic_pass, "verifier": v.verifier,
    }  # fmt: skip


def read_records(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def summarize(recs: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """Metric -> (count, denominator). Malformed outputs stay in every denominator."""
    feas = [r for r in recs if r["brief_feasible"]]
    infeas = [r for r in recs if not r["brief_feasible"]]

    def c(rs: list[dict[str, Any]], key: str) -> tuple[int, int]:
        return sum(bool(r[key]) for r in rs), len(rs)

    return {
        "semantic_pass": c(recs, "semantic_pass"),
        "semantic_pass_feasible": c(feas, "semantic_pass"),
        "semantic_pass_infeasible": c(infeas, "semantic_pass"),
        "json_valid": (sum(r["parse_status"] == "ok" for r in recs), len(recs)),
        "plan_reference_feasible": c(feas, "plan_reference_feasible"),
        "cost_correct_feasible": c(feas, "cost_correct"),
        "right_cost_wrong_formulation": (
            sum(r["cost_correct"] and not r["semantic_pass"] for r in feas), len(feas)),
        "truncated": (sum(r["finish_reason"] == "length" for r in recs), len(recs)),
    }  # fmt: skip


def paired_bootstrap(a: list[dict[str, Any]], b: list[dict[str, Any]], n: int = 10_000,
                     seed: int = 0) -> tuple[float, float, float]:  # fmt: skip
    """Pass-rate difference b − a in percentage points, 95% CI resampling families."""
    pa = {r["item_id"]: r["semantic_pass"] for r in a}
    pb = {r["item_id"]: r["semantic_pass"] for r in b}
    if set(pa) != set(pb):
        raise ValueError("methods were not scored on the same items")
    fam: dict[str, list[str]] = defaultdict(list)
    for r in a:
        fam[r["family_id"]].append(r["item_id"])
    fams = sorted(fam)

    def diff(sample: list[str]) -> float:
        ids = [i for f in sample for i in fam[f]]
        return 100.0 * sum(pb[i] - pa[i] for i in ids) / len(ids)

    rng = random.Random(seed)
    boots = sorted(diff([rng.choice(fams) for _ in fams]) for _ in range(n))
    return diff(fams), boots[int(0.025 * n)], boots[int(0.975 * n) - 1]
