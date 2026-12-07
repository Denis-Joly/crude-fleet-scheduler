"""The single fixed prompt used for the base model, LoRA training and LoRA evaluation.

Chat turns: system (task + schema) → one worked example drawn from the
training split (user/assistant) → the scenario. The target completion is the
reference formulation serialised by :func:`target_text`.
"""

from __future__ import annotations

import json
import re
from typing import Any

PROMPT_VERSION = 1
EXAMPLE_COMBO = "cover=exact|cap=1|forbid|require|budget"  # shows all four selectors

SYSTEM = """You translate a crude-tanker dispatcher's brief into an integer-programming formulation.
A binary variable x[v,c] exists for every vessel v and cargo c (1 = vessel v carries cargo c). The cost table is applied automatically; never copy costs into the answer.

Reply with exactly one JSON object and nothing else:
{"version": 1, "objective": {"sense": "min" or "max", "expression": "total_cost"}, "rows": [ROW, ...]}

Each ROW states "<lhs> <op> <rhs>" where op is "==", "<=" or ">=" and rhs is an integer. The selector picks lhs:
- {"selector": "each_cargo", "op": OP, "rhs": N}: one row per cargo c, sum over vessels of x[v,c]
- {"selector": "each_vessel", "op": OP, "rhs": N}: one row per vessel v, sum over cargoes of x[v,c]
- {"selector": "pair", "vessel": V, "cargo": C, "op": OP, "rhs": N}: x[V,C]
- {"selector": "total_cost", "op": OP, "rhs": N}: sum of cost[v,c] * x[v,c]

Write one row for every rule in the brief and no row for a rule the brief does not state."""


def pick_example(train_items: list[dict[str, Any]]) -> dict[str, Any]:
    """Deterministic worked example: first feasible training rendering of EXAMPLE_COMBO."""
    return next(
        it for it in train_items
        if it["combo"] == EXAMPLE_COMBO and it["meta"]["feasible"] and it["item_id"].endswith("/r0")
    )  # fmt: skip


def user_text(item: dict[str, Any]) -> str:
    return json.dumps(item["input"])


_ROW_KEYS = ("selector", "vessel", "cargo", "op", "rhs")


def canonical_json(f: dict[str, Any]) -> str:
    """Fixed key order: version, objective, rows; each row selector-first.

    Selector-first matters for left-to-right decoding: the stored (sorted-key)
    order puts "cargo" before "selector" and primes the wrong selector.
    """
    rows = [{k: r[k] for k in _ROW_KEYS if k in r} for r in f["rows"]]
    obj = {"sense": f["objective"]["sense"], "expression": f["objective"]["expression"]}
    return json.dumps({"version": f["version"], "objective": obj, "rows": rows})


def target_text(item: dict[str, Any]) -> str:
    return canonical_json(item["reference"])


def messages(item: dict[str, Any], example: dict[str, Any]) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": SYSTEM},
        {"role": "user", "content": user_text(example)},
        {"role": "assistant", "content": target_text(example)},
        {"role": "user", "content": user_text(item)},
    ]


_FENCE = re.compile(r"\A\s*```(?:json)?\s*\n(.*?)\n?```\s*\Z", re.DOTALL)


def extract_answer(raw: str) -> tuple[str, bool]:
    """Strip one whole-output markdown fence, if present. Nothing else is repaired."""
    m = _FENCE.match(raw)
    return (m.group(1), True) if m else (raw.strip(), False)
