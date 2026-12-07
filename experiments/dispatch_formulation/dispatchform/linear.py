"""Exact queries over 0/1 points satisfying integer linear rows, solved with HiGHS.

Knows nothing about scenarios, briefs or formulations: callers hand it
:class:`LinearRow` lists. Every coefficient and bound must be an integer, so
on a 0/1 point every row's left-hand side is an integer and "violates
``a·x <= u``" is exactly "``a·x >= u + 1``". That makes each query below an
exact MILP feasibility question rather than a tolerance judgement.

Used by the scalable verifier: two formulations have the same feasible set
iff no point satisfies all rows of one while violating some row of the other,
checked in both directions (:func:`find_disagreement`).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import highspy
import numpy as np

Point = tuple[int, ...]


class UndecidedError(RuntimeError):
    """HiGHS stopped (time limit or error) before proving the answer."""


@dataclass(frozen=True)
class LinearRow:
    """``lb <= coef · x <= ub`` over binary ``x``; ``None`` means unbounded."""

    coef: tuple[int, ...]
    lb: int | None
    ub: int | None
    label: str = ""

    def __post_init__(self) -> None:
        for v in (*self.coef, self.lb, self.ub):
            if v is not None and (not float(v).is_integer()):
                raise ValueError(f"non-integer data in row {self.label!r}: {v!r}")

    @property
    def reach(self) -> tuple[int, int]:
        """Smallest and largest ``coef · x`` over 0/1 points."""
        return sum(a for a in self.coef if a < 0), sum(a for a in self.coef if a > 0)

    def canonical(self) -> tuple[tuple[int, ...], int | None, int | None]:
        """Key with bounds no 0/1 point can break dropped: ``x == 0`` and ``x <= 0`` match."""
        lo, hi = self.reach
        lb = None if self.lb is None or self.lb <= lo else self.lb
        ub = None if self.ub is None or self.ub >= hi else self.ub
        return self.coef, lb, ub

    def holds(self, x: Sequence[int]) -> bool:
        lhs = int(np.dot(self.coef, x))
        return (self.lb is None or lhs >= self.lb) and (self.ub is None or lhs <= self.ub)

    def violations(self) -> list[LinearRow]:
        """Rows whose 0/1 solutions are exactly the points violating this row."""
        out = []
        if self.ub is not None:
            out.append(LinearRow(self.coef, self.ub + 1, None, f"violate ub of {self.label}"))
        if self.lb is not None:
            out.append(LinearRow(self.coef, None, self.lb - 1, f"violate lb of {self.label}"))
        return out


def _model(n: int, rows: Sequence[LinearRow], cost: Sequence[int] | None,
           time_limit_s: float) -> highspy.Highs:  # fmt: skip
    h = highspy.Highs()
    h.setOptionValue("output_flag", False)
    h.setOptionValue("time_limit", float(time_limit_s))
    h.setOptionValue("mip_rel_gap", 0.0)
    h.setOptionValue("mip_abs_gap", 0.0)
    inf = highspy.kHighsInf
    lp = highspy.HighsLp()
    lp.num_col_ = n
    lp.col_cost_ = np.asarray(cost if cost is not None else np.zeros(n), dtype=float)
    lp.col_lower_ = np.zeros(n)
    lp.col_upper_ = np.ones(n)
    lp.integrality_ = [highspy.HighsVarType.kInteger] * n
    starts, index, value, lower, upper = [0], [], [], [], []
    for r in rows:
        nz = [(j, a) for j, a in enumerate(r.coef) if a != 0]
        index += [j for j, _ in nz]
        value += [float(a) for _, a in nz]
        starts.append(len(index))
        lower.append(-inf if r.lb is None else float(r.lb))
        upper.append(inf if r.ub is None else float(r.ub))
    lp.num_row_ = len(rows)
    lp.row_lower_ = np.asarray(lower, dtype=float)
    lp.row_upper_ = np.asarray(upper, dtype=float)
    lp.a_matrix_.format_ = highspy.MatrixFormat.kRowwise
    lp.a_matrix_.start_ = np.asarray(starts, dtype=np.int32)
    lp.a_matrix_.index_ = np.asarray(index, dtype=np.int32)
    lp.a_matrix_.value_ = np.asarray(value, dtype=float)
    lp.a_matrix_.num_col_ = n
    lp.a_matrix_.num_row_ = len(rows)
    h.passModel(lp)
    return h


def _run(h: highspy.Highs, n: int, rows: Sequence[LinearRow]) -> Point | None:
    h.run()
    status = h.getModelStatus()
    if status == highspy.HighsModelStatus.kInfeasible:
        return None
    if status != highspy.HighsModelStatus.kOptimal:
        raise UndecidedError(h.modelStatusToString(status))
    x = tuple(round(v) for v in h.getSolution().col_value[:n])
    # Never trust a returned point blindly: re-check it in exact integer arithmetic.
    if not all(r.holds(x) for r in rows):
        raise UndecidedError("solver point fails exact re-check")
    return x


def find_point(n: int, rows: Sequence[LinearRow], time_limit_s: float = 10.0) -> Point | None:
    """A 0/1 point satisfying every row, or ``None`` if HiGHS proves there is none."""
    return _run(_model(n, rows, None, time_limit_s), n, rows)


def minimise(n: int, rows: Sequence[LinearRow], cost: Sequence[int],
             time_limit_s: float = 10.0) -> tuple[int, Point] | None:  # fmt: skip
    """Exact integer minimum of ``cost · x`` over the rows, or ``None`` if infeasible."""
    x = _run(_model(n, rows, cost, time_limit_s), n, rows)
    return None if x is None else (int(np.dot(cost, x)), x)


def _possible(row: LinearRow) -> bool:
    """False if no 0/1 point can satisfy ``row``, judged from its coefficient signs alone."""
    lo, hi = row.reach
    return (row.lb is None or row.lb <= hi) and (row.ub is None or row.ub >= lo)


def find_disagreement(n: int, a: Sequence[LinearRow], b: Sequence[LinearRow],
                      time_limit_s: float = 10.0) -> tuple[Point, bool] | None:  # fmt: skip
    """A point accepted by exactly one row set, or ``None`` if their 0/1 sets are equal.

    Returns ``(point, a_accepts)``. One MILP per (row, violated side): for each
    row of ``b`` look for a point satisfying all of ``a`` but violating it, then
    the same with the roles swapped. Two exact shortcuts skip queries whose
    answer is known: a row present in both sets (in canonical form) cannot be violated by a point
    satisfying its own set, and a violation no 0/1 point can reach is skipped.
    Raises :class:`UndecidedError` if a query is not settled within ``time_limit_s``.
    """
    for keep, other, keep_is_a in ((a, b, True), (b, a, False)):
        kept = {r.canonical() for r in keep}
        for row in other:
            if row.canonical() in kept:
                continue
            for bad in row.violations():
                if not _possible(bad):
                    continue
                x = find_point(n, [*keep, bad], time_limit_s)
                if x is not None:
                    return x, keep_is_a
    return None
