"""CPU demo: replay saved predictions through the verifier. No model download.

Three parts:
  1. hand-injected faults on the two port fixtures (written to test the verifier,
     not model output);
  2. saved base and LoRA model output on the hand-written dev fixtures;
  3. every saved LoRA failure on the test split.

python experiments/dispatch_formulation/run_demo.py
python experiments/dispatch_formulation/run_demo.py --write-fixtures   # regenerate JSON fixtures
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dispatchform.evaluate import score
from dispatchform.fixtures import DEMO_PREDICTIONS, DEV_FIXTURES, write_fixture_files
from dispatchform.metrics import read_records
from dispatchform.scenario import Scenario, load_scenarios
from dispatchform.verifier import describe, ground_truth

HERE = Path(__file__).resolve().parent
PREDICTIONS = HERE / "predictions"
BENCHMARK = HERE / "benchmark"
DEV_MODEL_CASES = ("port_a/r0", "port_b/r0", "tied/r0")


def show(s: Scenario, text: str, source: str) -> None:
    truth = ground_truth(s)
    v = score(s, text)
    print("=" * 78)
    print(f"[{s.scenario_id}] prediction source: {source}")
    print(f"brief: {s.brief}")
    print("cost:  " + "; ".join(
        f"{a}: " + ", ".join(f"{c}={s.cost[a, c]}" for c in s.cargoes) for a in s.vessels))  # fmt: skip
    try:
        rows = json.loads(text)["rows"]
    except (ValueError, KeyError, TypeError):
        rows = text[:300]
    print(f"rows:  {rows}")
    if truth.optimum is None:
        print("truth: brief is infeasible")
    else:
        print(f"truth: optimum USD {truth.optimum}; optimal plans: "
              + " | ".join(describe(s, x) for x in sorted(truth.optimal_plans(s))))  # fmt: skip
    if v.parse_status != "ok":
        print(f"parse: {v.parse_status}: {v.parse_error}")
    plan = describe(s, v.returned_plan) if v.returned_plan else "-"
    print(f"HiGHS: {v.solver_status}; plan {plan}; plan obeys brief: {v.plan_reference_feasible}")
    if v.witness is not None:
        who = ("brief allows, prediction forbids" if v.witness_brief_allows
               else "prediction allows, brief forbids")  # fmt: skip
        print(f"witness ({who}): {describe(s, v.witness)}")
    print(f"VERDICT: {'PASS' if v.semantic_pass else 'FAIL'}"
          f"  (cost correct: {v.cost_correct}, feasible sets equal: {v.feasible_set_equal})")  # fmt: skip


def section(title: str) -> None:
    print("\n" + "#" * 78 + f"\n# {title}\n" + "#" * 78)


def items(split: str) -> dict[str, dict]:
    path = BENCHMARK / f"{split}.jsonl"
    return {it["item_id"]: it for it in map(json.loads, path.read_text().splitlines())}


def main() -> None:
    if "--write-fixtures" in sys.argv:
        write_fixture_files()
        print(f"wrote {DEV_FIXTURES} and {DEMO_PREDICTIONS}")
        return

    section("1. Hand-injected faults (written to test the verifier; NOT model output)")
    scenarios = {s.scenario_id: s for s in load_scenarios(DEV_FIXTURES)}
    for line in DEMO_PREDICTIONS.read_text().splitlines():
        p = json.loads(line)
        show(scenarios[p["scenario_id"]], p["text"], p["source"])

    dev = items("dev")
    section("2. Saved model output on hand-written dev fixtures")
    for method in ("base", "lora"):
        path = PREDICTIONS / f"{method}_dev.jsonl"
        if not path.exists():
            print(f"(missing {path.name}; run predict.py --method {method} --split dev)")
            continue
        recs = {r["item_id"]: r for r in read_records(path)}
        for item_id in DEV_MODEL_CASES:
            s = Scenario.from_json(dev[item_id]["meta"]["facts"])
            show(s, recs[item_id]["raw_text"], f"model output: {method} ({item_id})")

    section("3. Every saved LoRA failure on the test split")
    test = items("test")
    path = PREDICTIONS / "lora_test.jsonl"
    fails = [r for r in read_records(path) if not r["semantic_pass"]] if path.exists() else []
    for r in fails:
        s = Scenario.from_json(test[r["item_id"]]["meta"]["facts"])
        show(s, r["raw_text"], f"model output: lora ({r['item_id']})")
    if not fails:
        print("(none)")


if __name__ == "__main__":
    main()
