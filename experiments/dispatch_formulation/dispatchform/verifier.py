"""Independent ground truth over scenario facts.

Deliberately imports nothing from :mod:`dispatchform.formulation` and never
reads a reference formulation. Two encodings of the dispatcher's rules, written
separately and cross-checked by tests on every benchmark scenario:

- :func:`satisfies_brief`, a plain Python predicate on a 0/1 matrix, used to
  enumerate *every* matrix (512 at most at v1 sizes), including incomplete
  assignments and vessels used more than once;
- :func:`brief_rows`, the same rules as integer linear rows, used by the
  solver-based check when enumeration is too large.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from itertools import product

from dispatchform.linear import LinearRow, minimise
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


def brief_rows(s: Scenario) -> list[LinearRow]:
    """The brief's rules as ``lb <= coef·x <= ub`` rows over ``s.pairs``, from facts only."""
    idx = {p: k for k, p in enumerate(s.pairs)}
    n = len(s.pairs)

    def unit(ps: list[tuple[str, str]]) -> tuple[int, ...]:
        coef = [0] * n
        for p in ps:
            coef[idx[p]] = 1
        return tuple(coef)

    rows = []
    for c in s.cargoes:
        lo = 1 if s.cargo_rule == "exactly_once" else None
        rows.append(LinearRow(unit([(v, c) for v in s.vessels]), lo, 1, f"cargo {c}"))
    if s.vessel_cap is not None:
        for v in s.vessels:
            rows.append(LinearRow(unit([(v, c) for c in s.cargoes]), None, s.vessel_cap,
                                  f"vessel {v} cap"))  # fmt: skip
    for p in sorted(s.forbidden):
        rows.append(LinearRow(unit([p]), None, 0, f"forbid {p}"))
    for p in sorted(s.required):
        rows.append(LinearRow(unit([p]), 1, None, f"require {p}"))
    if s.budget is not None:
        rows.append(LinearRow(tuple(s.cost[p] for p in s.pairs), None, s.budget, "budget"))
    return rows


def optimum_milp(s: Scenario, time_limit_s: float = 10.0) -> tuple[int, Matrix] | None:
    """True optimum (and one optimal plan) without enumeration; ``None`` if infeasible."""
    return minimise(len(s.pairs), brief_rows(s), [s.cost[p] for p in s.pairs], time_limit_s)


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
