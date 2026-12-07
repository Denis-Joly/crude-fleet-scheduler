"""Deterministic benchmark generator: facts first, then brief and reference.

Pipeline per family: sample scenario facts → label them with the independent
verifier → optional counterfactual sibling → render brief(s) and reference
formulation through separate functions. A family (base, sibling, paraphrases)
lives in exactly one split. Scenarios equivalent up to renaming and
vessel/cargo permutation (same cost table and same feasible set) are never
generated twice anywhere in the benchmark.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import random
from collections import Counter
from dataclasses import dataclass
from itertools import permutations, product
from pathlib import Path
from typing import Any

from dispatchform.briefs import TEMPLATES, Pool, render_brief
from dispatchform.evaluate import score
from dispatchform.fixtures import DEV as HAND_FIXTURES
from dispatchform.reference import reference_formulation
from dispatchform.scenario import Scenario
from dispatchform.verifier import ground_truth

GENERATOR_VERSION = 1
MASTER_SEED = "dispatch-formulation-v1"
VESSEL_NAMES = ["Aster", "Birch", "Cedar", "Dahlia", "Elm", "Fern", "Gorse", "Hazel", "Iris",
                "Juniper", "Kestrel", "Larch", "Maple", "Nettle", "Oak", "Poplar", "Quince",
                "Rowan", "Sorrel", "Thistle"]  # fmt: skip
CARGO_NAMES = ["East", "West", "North", "South", "Gulf", "Coast", "Ridge", "Bay", "Cape",
               "Inlet", "Sound", "Strait", "Delta", "Harbour", "Point", "Reef"]  # fmt: skip
MAX_COST = 30
EFFECTS = ("binding", "slack", "infeasible")


@dataclass(frozen=True, order=True)
class Combo:
    """A rule combination: which kinds of rule a brief contains."""

    cover: str  # "exact" | "optional"
    cap: int  # 1, 2, or 0 for "no vessel limit"
    forbid: bool
    require: bool
    budget: bool

    @property
    def name(self) -> str:
        parts = [f"cover={self.cover}", f"cap={self.cap or 'none'}"]
        parts += [k for k in ("forbid", "require", "budget") if getattr(self, k)]
        return "|".join(parts)


ALL_COMBOS = [Combo(*t) for t in product(("exact", "optional"), (1, 2, 0), (False, True),
                                         (False, True), (False, True))]  # fmt: skip
# Predeclared held-out combinations. Every individual rule value still occurs in training.
TEST_COMBOS = [
    Combo("exact", 2, True, True, True),
    Combo("exact", 0, True, False, True),
    Combo("exact", 1, False, True, True),
    Combo("optional", 1, True, True, False),
    Combo("optional", 0, False, True, True),
    Combo("optional", 2, True, False, True),
]
VAL_COMBOS = [Combo("exact", 2, False, True, False), Combo("optional", 1, False, True, True)]
TRAIN_COMBOS = [c for c in ALL_COMBOS if c not in TEST_COMBOS and c not in VAL_COMBOS]

# (split, slice, combos, phrasing pool, scenario quota, renderings per scenario)
SLICES: list[tuple[str, str, list[Combo], Pool, int, int]] = [
    ("dev", "dev_generated", TRAIN_COMBOS, "train", 32 - len(HAND_FIXTURES), 1),
    ("train", "train", TRAIN_COMBOS, "train", 800, 2),
    ("val", "val_seen_combo_new_phrasing", TRAIN_COMBOS, "val", 50, 1),
    ("val", "val_heldout_combo", VAL_COMBOS, "train", 50, 1),
    ("test", "test_seen_combo_new_phrasing", TRAIN_COMBOS, "test", 100, 1),
    ("test", "test_heldout_combo", TEST_COMBOS, "train", 100, 1),
]
REQUIRED_SLICES = {s[1] for s in SLICES} | {"dev_hand"}
SIBLING_RATE = 0.35


# --- labels -------------------------------------------------------------------
def droppable_rules(s: Scenario) -> dict[str, Scenario]:
    """Scenario with each single non-coverage rule removed, keyed by rule name."""
    out = {}
    if s.vessel_cap is not None:
        out["cap"] = dataclasses.replace(s, vessel_cap=None)
    for p in sorted(s.forbidden):
        out[f"forbid:{p[0]}>{p[1]}"] = dataclasses.replace(s, forbidden=s.forbidden - {p})
    for p in sorted(s.required):
        out[f"require:{p[0]}>{p[1]}"] = dataclasses.replace(s, required=s.required - {p})
    if s.budget is not None:
        out["budget"] = dataclasses.replace(s, budget=None)
    return out


def label(s: Scenario) -> dict[str, Any]:
    opt = ground_truth(s).optimum
    binding = [k for k, r in droppable_rules(s).items() if ground_truth(r).optimum != opt]
    effect = "infeasible" if opt is None else ("binding" if binding else "slack")
    return {"optimum": opt, "feasible": opt is not None, "effect": effect, "binding_rules": binding}


def equivalence_key(s: Scenario) -> str:
    """Same cost table and feasible set up to renaming/permuting vessels and cargoes."""
    feas = ground_truth(s).feasible
    nv, nc = len(s.vessels), len(s.cargoes)
    best = None
    for vp in permutations(range(nv)):
        for cp in permutations(range(nc)):
            order = [i * nc + j for i in vp for j in cp]
            costs = tuple(s.cost[s.vessels[i], s.cargoes[j]] for i in vp for j in cp)
            fs = tuple(sorted(tuple(x[k] for k in order) for x in feas))
            cand = (nv, nc, costs, fs)
            best = cand if best is None or cand < best else best
    return hashlib.sha256(repr(best).encode()).hexdigest()[:16]


# --- facts --------------------------------------------------------------------
def sample_facts(combo: Combo, rng: random.Random, sid: str, fid: str, target: str) -> Scenario:
    best: Scenario | None = None
    for _ in range(60):
        nv = rng.choice((2, 3))
        nc = rng.choice((2, 3) if combo.cap == 2 else (1, 2, 3))
        vessels = tuple(rng.sample(VESSEL_NAMES, nv))
        cargoes = tuple(rng.sample(CARGO_NAMES, nc))
        cost = {(v, c): rng.randint(1, MAX_COST) for v in vessels for c in cargoes}
        pairs = [(v, c) for v in vessels for c in cargoes]
        n_forbid = (rng.choice((1, 2)) if len(pairs) >= 4 else 1) if combo.forbid else 0
        chosen = rng.sample(pairs, n_forbid + combo.require)
        s = Scenario(
            sid, vessels, cargoes, cost, brief="",
            cargo_rule="exactly_once" if combo.cover == "exact" else "at_most_once",
            vessel_cap=combo.cap or None,
            forbidden=frozenset(chosen[:n_forbid]), required=frozenset(chosen[n_forbid:]),
            family_id=fid,
        )  # fmt: skip
        if combo.budget:
            s = dataclasses.replace(s, budget=_sample_budget(s, rng))
        best = s
        if label(s)["effect"] == target:
            break
    assert best is not None
    return best


def _sample_budget(s: Scenario, rng: random.Random) -> int:
    from dispatchform.verifier import plan_cost

    costs = [plan_cost(s, x) for x in ground_truth(s).feasible]
    if not costs:
        return rng.randint(1, sum(s.cost.values()))
    lo, hi = min(costs), max(costs)
    return rng.randint(max(1, lo - 8), hi + 2)


def make_sibling(s: Scenario, allowed: list[Combo], rng: random.Random) -> Scenario | None:
    """Counterfactual minimal pair: flip one must/cannot rule, else move the budget."""
    for p in sorted(s.forbidden | s.required):
        if p in s.forbidden:
            sib = dataclasses.replace(s, forbidden=s.forbidden - {p}, required=s.required | {p})
        else:
            sib = dataclasses.replace(s, required=s.required - {p}, forbidden=s.forbidden | {p})
        if combo_of(sib) in allowed:
            return dataclasses.replace(sib, scenario_id=s.scenario_id + "-cf")
    if s.budget is not None:
        effect = label(s)["effect"]
        for _ in range(20):
            sib = dataclasses.replace(
                s, budget=_sample_budget(s, rng), scenario_id=s.scenario_id + "-cf"
            )
            if label(sib)["effect"] != effect:
                return sib
    return None


def combo_of(s: Scenario) -> Combo:
    return Combo("exact" if s.cargo_rule == "exactly_once" else "optional", s.vessel_cap or 0,
                 bool(s.forbidden), bool(s.required), s.budget is not None)  # fmt: skip


# --- items --------------------------------------------------------------------
def make_items(s: Scenario, split: str, slice_: str, pool: Pool, seed: str, n_render: int,
               sibling_of: str | None) -> list[dict[str, Any]]:  # fmt: skip
    lab = label(s)
    ref = reference_formulation(s)
    items = []
    for k in range(n_render):
        brief = s.brief if slice_ == "dev_hand" else render_brief(s, pool, f"{seed}:r{k}")
        r = dataclasses.replace(s, brief=brief)
        items.append({
            "item_id": f"{s.scenario_id}/r{k}", "scenario_id": s.scenario_id,
            "family_id": s.family_id, "split": split, "slice": slice_,
            "combo": combo_of(s).name, "phrasing_pool": pool if slice_ != "dev_hand" else "hand",
            "input": r.model_input(), "reference": ref,
            "meta": {"seed": seed, "facts": r.to_json(), "sibling_of": sibling_of,
                     "equivalence_key": equivalence_key(s), **lab},
        })  # fmt: skip
    return items


def generate() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    seen: dict[str, str] = {}  # equivalence key -> split

    def admit(s: Scenario) -> bool:
        k = equivalence_key(s)
        if k in seen:
            return False
        seen[k] = s.scenario_id
        return True

    for s in HAND_FIXTURES:  # may be equivalent to each other (all dev); register only
        seen.setdefault(equivalence_key(s), s.scenario_id)
        items += make_items(
            s, "dev", "dev_hand", "train", f"{MASTER_SEED}:hand:{s.scenario_id}", 1, None
        )

    for split, slice_, combos, pool, quota, n_render in SLICES:
        combos = sorted(combos)
        random.Random(f"{MASTER_SEED}:{slice_}:order").shuffle(combos)
        n, i = 0, 0
        while n < quota:
            combo = combos[i % len(combos)]
            target = EFFECTS[(i // len(combos)) % len(EFFECTS)]
            seed = f"{MASTER_SEED}:{slice_}:{i}"
            rng = random.Random(seed)
            fid = f"{slice_}-{i:04d}"
            i += 1
            s = sample_facts(combo, rng, f"{fid}-a", fid, target)
            if not admit(s):
                continue
            items += make_items(s, split, slice_, pool, seed, n_render, None)
            n += 1
            if n < quota and rng.random() < SIBLING_RATE:
                sib = make_sibling(s, combos, rng)
                if sib is not None and admit(sib):
                    items += make_items(sib, split, slice_, pool, seed, n_render, s.scenario_id)
                    n += 1
    return items


# --- integrity checks ----------------------------------------------------------
def check_benchmark(items: list[dict[str, Any]]) -> list[str]:
    """Problems that would invalidate the split design. Empty list = OK."""
    problems = []
    fam_split: dict[str, set[str]] = {}
    key_split: dict[str, set[str]] = {}
    for it in items:
        fam_split.setdefault(it["family_id"], set()).add(it["split"])
        key_split.setdefault(it["meta"]["equivalence_key"], set()).add(it["split"])
    problems += [f"family {f} in splits {sorted(s)}" for f, s in fam_split.items() if len(s) > 1]
    problems += [
        f"equivalent scenario in splits {sorted(s)}" for s in key_split.values() if len(s) > 1
    ]
    for it in items:
        facts = it["meta"]["facts"]
        nv, nc = len(facts["vessels"]), len(facts["cargoes"])
        if not (2 <= nv <= 3 and 1 <= nc <= 3):
            problems.append(f"{it['item_id']}: {nv} vessels x {nc} cargoes outside v1 range")
    present = {it["slice"] for it in items}
    problems += [f"missing slice {s}" for s in sorted(REQUIRED_SLICES - present)]
    train_combos = {it["combo"] for it in items if it["split"] == "train"}
    for it in items:
        if it["slice"].endswith("heldout_combo") and it["combo"] in train_combos:
            problems.append(f"{it['item_id']}: held-out combo {it['combo']} seen in training")
    heldout = {c.name for c in TEST_COMBOS + VAL_COMBOS}
    leaked = heldout & train_combos
    problems += [f"held-out combo {c} in training" for c in sorted(leaked)]
    pools = {it["phrasing_pool"] for it in items if it["split"] == "train"}
    if pools - {"train"}:
        problems.append(f"training uses phrasing pools {sorted(pools)}")
    for feature in ("cover=exact", "cover=optional", "cap=1", "cap=2", "cap=none", "forbid",
                    "require", "budget"):  # fmt: skip
        if not any(feature in c.split("|") for c in train_combos):
            problems.append(f"rule {feature} never seen in training")
    return problems


def verify_references(items: list[dict[str, Any]]) -> list[str]:
    """Score every distinct scenario's reference with the independent verifier."""
    failures, done = [], set()
    for it in items:
        if it["scenario_id"] in done:
            continue
        done.add(it["scenario_id"])
        s = Scenario.from_json(it["meta"]["facts"])
        v = score(s, json.dumps(it["reference"]))
        if not v.semantic_pass:
            failures.append(it["scenario_id"])
    return failures


# --- files, manifest, report ---------------------------------------------------
def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_benchmark(out: Path, items: list[dict[str, Any]]) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    files = {}
    for split in ("dev", "train", "val", "test"):
        path = out / f"{split}.jsonl"
        rows = [it for it in items if it["split"] == split]
        path.write_text("".join(json.dumps(r, sort_keys=True) + "\n" for r in rows))
        files[path.name] = _sha(path)
    manifest = {
        "generator_version": GENERATOR_VERSION,
        "master_seed": MASTER_SEED,
        "template_sha256": hashlib.sha256(json.dumps(TEMPLATES, sort_keys=True).encode()).hexdigest(),
        "combos": {"train": [c.name for c in TRAIN_COMBOS], "val_heldout": [c.name for c in VAL_COMBOS],
                   "test_heldout": [c.name for c in TEST_COMBOS]},
        "slices": {
            sl: {"split": sp, "phrasing_pool": pool, "renderings_per_scenario": nr,
                 "scenarios": len({it["scenario_id"] for it in items if it["slice"] == sl}),
                 "items": sum(it["slice"] == sl for it in items),
                 "families": len({it["family_id"] for it in items if it["slice"] == sl})}
            for sp, sl, _, pool, _, nr in [("dev", "dev_hand", None, "hand", 0, 1), *SLICES]
        },
        "files": files,
    }  # fmt: skip
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    (out / "REPORT.md").write_text(report(items, manifest))
    (out / "inspection_sample.md").write_text(inspection_sample(items))
    return manifest


def _table(rows: list[list[Any]], header: list[str]) -> str:
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines) + "\n"


def report(items: list[dict[str, Any]], manifest: dict[str, Any]) -> str:
    scen = {it["scenario_id"]: it for it in items}.values()  # one row per scenario
    slices = [sl for sl in manifest["slices"]]
    out = ["# Benchmark report (generated; do not edit)\n",
           "Synthetic vessel–cargo assignment briefs: 2–3 vessels, 1–3 cargoes, integer USD costs "
           f"1–{MAX_COST}. Results on this benchmark measure generalisation *within* this synthetic "
           "family, not to real dispatch text.\n",
           "## Split sizes\n"]  # fmt: skip
    out.append(_table([[m["split"], sl, m["phrasing_pool"], m["families"], m["scenarios"], m["items"]]
                       for sl, m in manifest["slices"].items()],
                      ["split", "slice", "phrasing", "families", "scenarios", "items (renderings)"]))  # fmt: skip
    out.append("\n## Held-out rule combinations (predeclared)\n")
    out.append(
        "Validation only: "
        + ", ".join(f"`{c}`" for c in manifest["combos"]["val_heldout"])
        + "\n\n"
    )
    out.append(
        "Test only: " + ", ".join(f"`{c}`" for c in manifest["combos"]["test_heldout"]) + "\n"
    )
    out.append("\n## Wording sources\n")
    out.append("Hand-written template pools in `dispatchform/briefs.py` (no external text). "
               "Templates per rule kind and pool:\n\n")  # fmt: skip
    out.append(_table([[k, *(len(v[p]) for p in ("train", "val", "test"))] for k, v in TEMPLATES.items()],
                      ["rule kind", "train", "val", "test"]))  # fmt: skip
    out.append("\nThe 7 `dev_hand` briefs, including both demo port fixtures, are hand-written.\n")
    out.append(
        "\n## Balance (scenarios, not renderings)\n\n### Effect of the rules on the optimum\n\n"
    )
    out.append("`binding`: dropping some single rule changes the optimum. `slack`: no single rule "
               "changes it. `infeasible`: no plan satisfies the brief.\n\n")  # fmt: skip
    cnt = Counter((it["slice"], it["meta"]["effect"]) for it in scen)
    out.append(_table([[sl, *(cnt[sl, e] for e in EFFECTS)] for sl in slices], ["slice", *EFFECTS]))
    out.append("\n### Rule kinds present\n\n")
    feats = [
        "cover=exact",
        "cover=optional",
        "cap=1",
        "cap=2",
        "cap=none",
        "forbid",
        "require",
        "budget",
    ]
    fc = Counter((it["slice"], f) for it in scen for f in it["combo"].split("|") if f in feats)
    out.append(_table([[sl, *(fc[sl, f] for f in feats)] for sl in slices], ["slice", *feats]))
    sib = Counter(it["slice"] for it in scen if it["meta"]["sibling_of"])
    out.append("\n### Counterfactual siblings (minimal pairs, same split as their base)\n\n")
    out.append(_table([[sl, sib[sl]] for sl in slices], ["slice", "siblings"]))
    out.append("\n## Files\n\n")
    out.append(_table([[f, f"`{h}`"] for f, h in manifest["files"].items()], ["file", "sha256"]))
    return "".join(out)


def inspection_sample(items: list[dict[str, Any]], per_cell: int = 2) -> str:
    """Stratified sample (slice × effect) for reading by hand."""
    out = [
        "# Inspection sample (generated)\n\nTwo scenarios per slice × effect, first rendering.\n"
    ]
    seen: Counter[tuple[str, str]] = Counter()
    for it in items:
        cell = (it["slice"], it["meta"]["effect"])
        if not it["item_id"].endswith("/r0") or seen[cell] >= per_cell:
            continue
        seen[cell] += 1
        inp = it["input"]
        table = "; ".join(f"{v}: " + ", ".join(f"{c}={x}" for c, x in row.items())
                          for v, row in inp["cost_usd"].items())  # fmt: skip
        rows = "; ".join(_row_text(r) for r in it["reference"]["rows"])
        out.append(f"\n**{it['item_id']}** · {it['slice']} · `{it['combo']}` · {cell[1]} · "
                   f"optimum {it['meta']['optimum']} · binding {it['meta']['binding_rules']}\n\n"
                   f"> {inp['brief']}\n\ncost: {table}\n\nreference: {rows}\n")  # fmt: skip
    return "".join(out)


def _row_text(r: dict[str, Any]) -> str:
    lhs = f"x[{r['vessel']},{r['cargo']}]" if r["selector"] == "pair" else r["selector"]
    return f"{lhs} {r['op']} {r['rhs']}"


def load_items(out: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for sp in ("dev", "train", "val", "test")
            for line in (out / f"{sp}.jsonl").read_text().splitlines()]  # fmt: skip
