"""Independent ground truth over scenario facts.

Deliberately imports nothing from :mod:`dispatchform.formulation` and never
reads a reference formulation. It evaluates the dispatcher's rules as a plain
Python predicate on a candidate 0/1 matrix and enumerates *every* matrix
(at most 2**9 = 512 at v1 sizes), including incomplete assignments and
vessels used more than once.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product

from dispatchform.scenario import Scenario

Matrix = tuple[int, ...]  # row-major over Scenario.pairs


def all_matrices(s: Scenario) -> Iterator[Matrix]:
    yield from product((0, 1), repeat=len(s.pairs))


def plan_cost(s: Scenario, x: Matrix) -> int:
    return sum(s.cost[p] * xi for p, xi in zip(s.pairs, x, strict=True))


def satisfies_brief(s: Scenario, x: Matrix) -> bool:
    """Direct reading of the scenario facts. No Pyomo, no JSON."""
    a = dict(zip(s.pairs, x, strict=True))
    for c in s.cargoes:
        lifted = sum(a[v, c] for v in s.vessels)
        if s.cargo_rule == "exactly_once" and lifted != 1:
            return False
        if s.cargo_rule == "at_most_once" and lifted > 1:
            return False
    if s.vessel_cap is not None:
        for v in s.vessels:
            if sum(a[v, c] for c in s.cargoes) > s.vessel_cap:
                return False
    if any(a[p] for p in s.forbidden):
        return False
    if not all(a[p] for p in s.required):
        return False
    return not (s.budget is not None and plan_cost(s, x) > s.budget)


@dataclass(frozen=True)
class GroundTruth:
    feasible: frozenset[Matrix]
    optimum: int | None  # None iff infeasible

    @property
    def is_feasible(self) -> bool:
        return self.optimum is not None

    def optimal_plans(self, s: Scenario) -> frozenset[Matrix]:
        return frozenset(x for x in self.feasible if plan_cost(s, x) == self.optimum)


def ground_truth(s: Scenario) -> GroundTruth:
    feas = frozenset(x for x in all_matrices(s) if satisfies_brief(s, x))
    opt = min((plan_cost(s, x) for x in feas), default=None)
    return GroundTruth(feasible=feas, optimum=opt)


def describe(s: Scenario, x: Matrix) -> str:
    """Human-readable plan, e.g. 'Aster→West, Birch→East (USD 9)'."""
    legs = [f"{v}→{c}" for (v, c), xi in zip(s.pairs, x, strict=True) if xi]
    return f"{', '.join(legs) or 'nothing assigned'} (USD {plan_cost(s, x)})"
