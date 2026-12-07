"""Scenario facts: the ground truth a dispatcher brief describes.

A :class:`Scenario` is the evaluator-side record. The model never sees it;
it sees only the rendered brief, the public entity IDs and the cost table.
The independent verifier (:mod:`dispatchform.verifier`) reads these facts
directly, so nothing here may depend on the formulation language.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

CargoRule = Literal["exactly_once", "at_most_once"]
Pair = tuple[str, str]  # (vessel, cargo)


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    vessels: tuple[str, ...]
    cargoes: tuple[str, ...]
    cost: dict[Pair, int]  # positive integer USD per (vessel, cargo)
    brief: str
    cargo_rule: CargoRule = "exactly_once"
    vessel_cap: int | None = 1  # max cargoes per vessel; None = unlimited
    forbidden: frozenset[Pair] = field(default_factory=frozenset)
    required: frozenset[Pair] = field(default_factory=frozenset)
    budget: int | None = None  # total-cost ceiling, inclusive
    family_id: str = ""  # evaluator metadata, never shown to the model

    def __post_init__(self) -> None:
        # Any size is valid here; the v1 benchmark's 2-3 x 1-3 range is enforced by
        # benchmark.check_benchmark, and evaluate.score picks a verifier by size.
        if not (self.vessels and self.cargoes):
            raise ValueError("a scenario needs at least one vessel and one cargo")
        if len(set(self.vessels)) != len(self.vessels) or len(set(self.cargoes)) != len(
            self.cargoes
        ):
            raise ValueError("vessel and cargo names must be unique")
        for v in self.vessels:
            for c in self.cargoes:
                cost = self.cost.get((v, c))
                if not isinstance(cost, int) or cost <= 0:
                    raise ValueError(f"cost[{v},{c}] must be a positive int, got {cost!r}")
        for v, c in self.forbidden | self.required:
            if v not in self.vessels or c not in self.cargoes:
                raise ValueError(f"unknown pair {(v, c)}")

    @property
    def pairs(self) -> list[Pair]:
        """Row-major (vessel, cargo) order shared by verifier and compiler."""
        return [(v, c) for v in self.vessels for c in self.cargoes]

    def model_input(self) -> dict[str, object]:
        """Everything the language model is allowed to see (no answers)."""
        return {
            "vessels": list(self.vessels),
            "cargoes": list(self.cargoes),
            "cost_usd": {v: {c: self.cost[v, c] for c in self.cargoes} for v in self.vessels},
            "brief": self.brief,
        }

    # --- (de)serialisation -------------------------------------------------
    def to_json(self) -> dict[str, object]:
        return {
            "scenario_id": self.scenario_id,
            "family_id": self.family_id,
            "vessels": list(self.vessels),
            "cargoes": list(self.cargoes),
            "cost_usd": {v: {c: self.cost[v, c] for c in self.cargoes} for v in self.vessels},
            "brief": self.brief,
            "facts": {
                "cargo_rule": self.cargo_rule,
                "vessel_cap": self.vessel_cap,
                "forbidden": sorted([list(p) for p in self.forbidden]),
                "required": sorted([list(p) for p in self.required]),
                "budget": self.budget,
            },
        }

    @classmethod
    def from_json(cls, d: dict) -> Scenario:  # type: ignore[type-arg]
        f = d["facts"]
        return cls(
            scenario_id=d["scenario_id"],
            family_id=d.get("family_id", ""),
            vessels=tuple(d["vessels"]),
            cargoes=tuple(d["cargoes"]),
            cost={(v, c): int(x) for v, row in d["cost_usd"].items() for c, x in row.items()},
            brief=d["brief"],
            cargo_rule=f["cargo_rule"],
            vessel_cap=f["vessel_cap"],
            forbidden=frozenset(tuple(p) for p in f["forbidden"]),  # type: ignore[misc]
            required=frozenset(tuple(p) for p in f["required"]),  # type: ignore[misc]
            budget=f["budget"],
        )


def load_scenarios(path: Path) -> list[Scenario]:
    return [Scenario.from_json(d) for d in json.loads(path.read_text())]
