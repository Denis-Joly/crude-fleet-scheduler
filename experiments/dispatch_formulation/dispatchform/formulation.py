"""Formulation language v1: parse, validate, compile to Pyomo, solve with HiGHS.

The compiler declares a binary ``x[v, c]`` for every vessel–cargo pair and
adds **exactly** the rows the prediction contains — nothing from the scenario
facts leaks in. Missing rows stay missing.

Selectors (each row is ``<lhs> <op> <rhs>``, rhs an integer):

``each_cargo``   one row per cargo c:  Σ_v x[v,c]          e.g. ``{"selector": "each_cargo", "op": "==", "rhs": 1}``
``each_vessel``  one row per vessel v: Σ_c x[v,c]          e.g. ``{"selector": "each_vessel", "op": "<=", "rhs": 1}``
``pair``         one row:              x[vessel,cargo]     e.g. ``{"selector": "pair", "vessel": "Aster", "cargo": "East", "op": "==", "rhs": 0}``
``total_cost``   one row:              Σ cost[v,c]·x[v,c]  e.g. ``{"selector": "total_cost", "op": "<=", "rhs": 12}``

Objective: ``{"sense": "min" | "max", "expression": "total_cost"}``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Literal

import numpy as np
import pyomo.environ as pyo
from pyomo.contrib.appsi.base import TerminationCondition
from pyomo.contrib.appsi.solvers import Highs
from pyomo.repn import generate_standard_repn

from dispatchform.linear import LinearRow
from dispatchform.scenario import Scenario

VERSION = 1
OPS = ("==", "<=", ">=")
SELECTORS = ("each_cargo", "each_vessel", "pair", "total_cost")
RHS_BOUND = 10**7
MAX_ROWS = 32  # floor; larger scenarios allow more, see max_rows()

SolverStatus = Literal["optimal", "infeasible", "unbounded", "timeout", "error", "not_run"]


class FormulationError(ValueError):
    """Prediction is not a valid v1 formulation for this scenario."""


@dataclass(frozen=True)
class Row:
    selector: str
    op: str
    rhs: int
    vessel: str | None = None
    cargo: str | None = None


@dataclass(frozen=True)
class Formulation:
    sense: str
    rows: tuple[Row, ...]


def _expect(cond: bool, msg: str) -> None:
    if not cond:
        raise FormulationError(msg)


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def parse(text: str, s: Scenario) -> Formulation:
    """Parse model output as data. Raises :class:`FormulationError`."""
    try:
        d = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as e:
        raise FormulationError(f"invalid JSON: {e}") from None
    return validate(d, s)


def max_rows(s: Scenario) -> int:
    """Row budget: 32 at v1 sizes (unchanged), else room for a row per pair."""
    return max(MAX_ROWS, 2 * len(s.pairs) + 4)


def validate(d: Any, s: Scenario) -> Formulation:
    _expect(isinstance(d, dict), "top level must be an object")
    _expect(
        set(d) == {"version", "objective", "rows"},
        f"top-level keys must be version/objective/rows, got {sorted(d)}",
    )
    _expect(d["version"] == VERSION and _is_int(d["version"]), f"version must be {VERSION}")
    obj = d["objective"]
    _expect(
        isinstance(obj, dict) and set(obj) == {"sense", "expression"},
        "objective must have sense and expression",
    )
    _expect(obj["sense"] in ("min", "max"), f"bad objective sense {obj['sense']!r}")
    _expect(obj["expression"] == "total_cost", f"bad objective expression {obj['expression']!r}")
    rows_in = d["rows"]
    _expect(
        isinstance(rows_in, list) and len(rows_in) <= max_rows(s),
        f"rows must be a list of at most {max_rows(s)}",
    )
    rows: list[Row] = []
    for i, r in enumerate(rows_in):
        _expect(isinstance(r, dict), f"row {i} must be an object")
        sel = r.get("selector")
        _expect(sel in SELECTORS, f"row {i}: unknown selector {sel!r}")
        allowed = {"selector", "op", "rhs"} | ({"vessel", "cargo"} if sel == "pair" else set())
        _expect(set(r) == allowed, f"row {i}: keys must be {sorted(allowed)}, got {sorted(r)}")
        _expect(r["op"] in OPS, f"row {i}: unknown op {r['op']!r}")
        _expect(
            _is_int(r["rhs"]) and abs(r["rhs"]) <= RHS_BOUND,
            f"row {i}: rhs must be an int within ±{RHS_BOUND}",
        )
        if sel == "pair":
            _expect(r["vessel"] in s.vessels, f"row {i}: unknown vessel {r['vessel']!r}")
            _expect(r["cargo"] in s.cargoes, f"row {i}: unknown cargo {r['cargo']!r}")
        rows.append(Row(sel, r["op"], r["rhs"], r.get("vessel"), r.get("cargo")))
    return Formulation(sense=obj["sense"], rows=tuple(rows))


def _relation(lhs: Any, op: str, rhs: int) -> Any:
    return {"==": lhs == rhs, "<=": lhs <= rhs, ">=": lhs >= rhs}[op]


def compile_model(f: Formulation, s: Scenario) -> pyo.ConcreteModel:
    m = pyo.ConcreteModel(name="predicted_formulation")
    m.x = pyo.Var(s.pairs, domain=pyo.Binary)
    m.rows = pyo.ConstraintList()
    total = sum(s.cost[p] * m.x[p] for p in s.pairs)
    for r in f.rows:
        if r.selector == "each_cargo":
            for c in s.cargoes:
                m.rows.add(_relation(sum(m.x[v, c] for v in s.vessels), r.op, r.rhs))
        elif r.selector == "each_vessel":
            for v in s.vessels:
                m.rows.add(_relation(sum(m.x[v, c] for c in s.cargoes), r.op, r.rhs))
        elif r.selector == "pair":
            m.rows.add(_relation(m.x[r.vessel, r.cargo], r.op, r.rhs))
        else:  # total_cost
            m.rows.add(_relation(total, r.op, r.rhs))
    m.obj = pyo.Objective(expr=total, sense=pyo.minimize if f.sense == "min" else pyo.maximize)
    return m


def model_accepts(m: pyo.ConcreteModel, s: Scenario, x: tuple[int, ...]) -> bool:
    """Evaluate the compiled Pyomo rows (not the JSON) on a fixed 0/1 matrix."""
    for p, xi in zip(s.pairs, x, strict=True):
        m.x[p].set_value(xi)
    for con in m.rows.values():
        body = pyo.value(con.body)
        if con.has_lb() and body < pyo.value(con.lower) - 1e-9:
            return False
        if con.has_ub() and body > pyo.value(con.upper) + 1e-9:
            return False
    return True


def _int(v: float) -> int:
    if not float(v).is_integer():
        raise ValueError(f"compiled row has non-integer data {v!r}")
    return int(v)


def linear_rows(m: pyo.ConcreteModel, s: Scenario) -> list[LinearRow]:
    """Read every compiled Pyomo row back as ``lb <= coef·x <= ub`` over ``s.pairs``.

    This is what the solver sees, so checks built on it test the compiled
    model, not the JSON.
    """
    col = {id(m.x[p]): k for k, p in enumerate(s.pairs)}
    out = []
    for i, con in enumerate(m.rows.values()):
        repn = generate_standard_repn(con.body, compute_values=True)
        if repn.nonlinear_vars or repn.quadratic_vars:
            raise ValueError("compiled row is not linear")
        coef = [0] * len(s.pairs)
        for var, a in zip(repn.linear_vars, repn.linear_coefs, strict=True):
            coef[col[id(var)]] += _int(a)
        k = _int(repn.constant)
        lb = _int(pyo.value(con.lower)) - k if con.has_lb() else None
        ub = _int(pyo.value(con.upper)) - k if con.has_ub() else None
        out.append(LinearRow(tuple(coef), lb, ub, f"compiled row {i}"))
    return out


def accepted_mask(m: pyo.ConcreteModel, s: Scenario, matrices: np.ndarray) -> np.ndarray:
    """Vectorised :func:`model_accepts` over an (n, |pairs|) 0/1 array."""
    ok = np.ones(len(matrices), dtype=bool)
    for r in linear_rows(m, s):
        lhs = matrices @ np.asarray(r.coef, dtype=float)
        if r.lb is not None:
            ok &= lhs >= r.lb
        if r.ub is not None:
            ok &= lhs <= r.ub
    return ok


@dataclass(frozen=True)
class SolveResult:
    status: SolverStatus
    plan: tuple[int, ...] | None = None
    detail: str = ""


_STATUS: dict[TerminationCondition, SolverStatus] = {
    TerminationCondition.optimal: "optimal",
    TerminationCondition.infeasible: "infeasible",
    TerminationCondition.unbounded: "unbounded",
    TerminationCondition.maxTimeLimit: "timeout",
}


def solve(m: pyo.ConcreteModel, s: Scenario, time_limit_s: float = 10.0) -> SolveResult:
    try:
        solver = Highs()
        solver.config.load_solution = False
        solver.config.time_limit = time_limit_s
        solver.highs_options = {
            "presolve": "off"
        }  # report infeasible, not 'infeasible or unbounded'
        res = solver.solve(m)
    except Exception as e:
        return SolveResult("error", detail=f"{type(e).__name__}: {e}")
    status = _STATUS.get(res.termination_condition, "error")
    if status != "optimal":
        return SolveResult(status, detail=str(res.termination_condition))
    solver.load_vars()
    plan = tuple(round(pyo.value(m.x[p])) for p in s.pairs)
    return SolveResult("optimal", plan=plan)
