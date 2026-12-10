# Dispatch brief → integer-programming formulation

Can a small language model (`Qwen2.5-Coder-1.5B-Instruct`) turn a
dispatcher's English brief plus a vessel–cargo cost table into the right
optimisation model? The evaluator compiles valid formulations in Pyomo and uses
HiGHS to solve them. It checks the permitted plans by enumeration for up to
nine vessel–cargo pairs and by MILP counterexample search for larger cases.
[Results and failure analysis](results/REPORT.md)

### 1. What must the model produce?

A versioned JSON formulation: the objective plus constraint rows over binary
`x[vessel, cargo]`. The compiler supplies the variables and costs; the model
supplies the objective and constraint rows.

```json
{"version": 1, "objective": {"sense": "min", "expression": "total_cost"},
 "rows": [{"selector": "each_cargo", "op": "==", "rhs": 1},
          {"selector": "each_vessel", "op": "<=", "rhs": 1},
          {"selector": "pair", "vessel": "Aster", "cargo": "East", "op": "==", "rhs": 0}]}
```

### 2. How often does fine-tuning help on unseen briefs?

On 200 held-out test briefs, a prediction passes when it allows exactly the
plans the brief allows and HiGHS returns a verified answer:

| semantic pass | constant rows (ignores brief) | base model, 1-shot | **LoRA fine-tune** | LoRA − base, 95% CI |
|---|---:|---:|---:|---|
| all test (200) | 5.0% | 32.5% | **99.0%** | **+66.5 pp** (+60.3, +72.4) |
| seen combinations, unseen phrasing (100) | 4.0% | 25.0% | **100%** | +75.0 pp (+66.7, +83.0) |
| held-out rule combinations (100) | 6.0% | 40.0% | **98.0%** | +58.0 pp (+49.5, +66.7) |
| feasible briefs only (156) | 1.9% | 16.0% | **98.7%** | |

The CI is a paired bootstrap over scenario families. The benchmark is
synthetic and templated (one phrasing per rule kind in test), so this is
generalisation *within* that family, not to free-form dispatcher text.

**On the harder v2 stress set the same adapter drops to 67.9%** (285/420;
base 21.9%): it turns permissions ("Nothing prevents Hazel from carrying
Reef") and "Only Birch may take East" into requirements, and drops bans as
fleets grow. See [Benchmark v2](#benchmark-v2-stress-test-benchmark_v2).
**Training on those constructions fixes most of it:** on a fresh held-out
set worded in phrasings never trained on, the adapter goes from 46.9% to
69.4% (+22.5 pp, 95% CI +17.5 to +27.5) and stays at 99.5% on v1 test. See
[v3](#v3-training-on-the-new-constructions-benchmark_v3).
**RL with the verifier as reward does not beat a matched SFT control
overall** (both 63.3% on a newly reserved set, from 61.1%). However, GRPO
keeps unseen wording that SFT on the same prompts loses (+12.5 pp, 95% CI
+5.0 to +20.0). See
[v4](#v4-rl-with-a-solver-verified-reward-benchmark_v4-dispatchformrlpy).

### 3. When can the solver say "optimal" about the wrong problem?

> Lift both cargoes exactly once. Each vessel can take at most one cargo.
> Aster cannot enter the discharge port for East. Minimise total cost.

| fixture | costs (Aster E/W, Birch E/W) | correct | **hand-injected fault**: port row deleted |
|---|---|---|---|
| `port_a` | 1/4, 5/1 | Birch→East, Aster→West, **USD 9** | HiGHS "optimal" at USD 2 using Aster→East. **FAIL** |
| `port_b` | 4/1, 1/5 | Birch→East, Aster→West, **USD 2** | HiGHS "optimal" at USD 2, the right plan, still **FAIL**: it accepts Aster→East, Birch→West (USD 9) |

Whenever the formulation is wrong but still feasible: HiGHS certifies
optimality for the problem it was given, not the one in the brief. Comparing
costs catches the error only when the optimum moves (`port_a`); comparing
feasible sets catches it either way (`port_b`). The faults above were written
by hand to test the verifier. The
fine-tuned model produced **real** instances (replayed by `run_demo.py`):

- `test_heldout_combo-0027-a`: the brief bans Dahlia from **Delta**; the
  model banned Dahlia from **Bay**. HiGHS: "optimal", USD 27, which is the
  true optimum. A cost-only metric passes it; the verifier finds a plan the
  brief allows and the model forbids.
- `test_heldout_combo-0039-a-cf`: the model dropped "Kestrel must carry
  Coast". HiGHS: "optimal", USD 21, for a plan the brief forbids (true
  optimum USD 42).

Run it on CPU with no model download:
`.venv/bin/python experiments/dispatch_formulation/run_demo.py`.

---

## What the model must produce (details)

| selector | row(s) built | example |
|---|---|---|
| `each_cargo` | Σ_v x[v,c] op rhs, for every cargo | `{"selector":"each_cargo","op":"==","rhs":1}` |
| `each_vessel` | Σ_c x[v,c] op rhs, for every vessel | `{"selector":"each_vessel","op":"<=","rhs":1}` |
| `pair` | x[vessel,cargo] op rhs | `{"selector":"pair","vessel":"Aster","cargo":"East","op":"==","rhs":0}` |
| `total_cost` | Σ cost·x op rhs | `{"selector":"total_cost","op":"<=","rhs":12}` |

`op` ∈ `==`, `<=`, `>=`; `rhs` is an integer. Objective:
`{"sense":"min","expression":"total_cost"}`. Unknown keys, IDs, ops or
non-integer values are a recorded parse failure. Missing rows stay missing.

## How a prediction is scored (`dispatchform/evaluate.py`)

1. **Ground truth** (`verifier.py`) is a plain Python predicate over the
   scenario facts. It imports no compiler, Pyomo or reference JSON (a test
   enforces this). With up to nine vessel–cargo pairs it enumerates every 0/1 matrix (≤ 512),
   including incomplete plans and double-used vessels, and returns the feasible
   set and exact optimum. Larger scenarios use the solver-based check below.
2. The prediction is compiled to Pyomo (`formulation.py`). For small cases the compiled
   constraints are evaluated on the same matrices. For larger cases HiGHS
   searches for an assignment allowed by only one formulation.
3. HiGHS solves the prediction. The returned plan's cost is recomputed from the
   input table.
4. `semantic_pass` = valid output ∧ `min total_cost` ∧ identical feasible sets ∧
   (feasible brief: optimal plan at the true optimum, ties accepted; infeasible
   brief: HiGHS proves infeasibility). Timeouts and solver errors are recorded
   separately.

### Beyond enumeration: the solver-based check (`dispatchform/linear.py`)

Enumeration stops at 9 vessel–cargo pairs (512 plans). Above that,
`score` switches automatically (`ENUMERATION_LIMIT = 9`) to an exact check
that asks HiGHS questions instead of listing plans:

- The brief's rules are written a second time, from the facts, as integer
  linear rows (`verifier.brief_rows`). A test confirms these rows accept
  exactly the plans the predicate accepts on every v1 benchmark scenario.
- The compiled prediction is read back as linear rows (`formulation.linear_rows`).
- For each row on one side, one MILP looks for a 0/1 plan that satisfies
  everything on the other side but breaks that row. This is done in both
  directions. Because all data are integers, "breaks `a·x ≤ u`" is exactly
  `a·x ≥ u + 1`, so every answer is a proof, not a tolerance call. If no such
  plan exists, the feasible sets are equal. If one does, it is the witness.
- Two exact shortcuts skip queries whose answer is already known: rules that
  appear on both sides (after dropping bounds no 0/1 plan can break, so
  `x = 0` and `x ≤ 0` match), and violations that 0/1 bounds rule out.
- Every witness is re-checked against the plain predicate, so a solver bug
  cannot silently flip a verdict. If HiGHS does not settle a query in time, the
  verdict is recorded as `milp_undecided` and never counts as a pass.

On all 1,964 frozen v1-split predictions it gives the same verdict as enumeration
(`tests/test_scalable_verifier.py`). On synthetic fleets far past
enumeration (`bench_verifier.py`, six hand-injected faults modelled on the
LoRA model's real errors), each reference passes and every fault is caught
with a confirmed witness:

| vessels × cargoes | binaries | reference | faults caught | slowest check |
|---|---:|---|---:|---:|
| 10 × 15 | 150 | pass | 6/6 | 0.02 s |
| 20 × 30 | 600 | pass | 6/6 | 0.16 s |
| 40 × 60 | 2,400 | pass | 6/6 | 2.4 s |
| 80 × 120 | 9,600 | pass | 6/6 | 49 s |

(Apple M2 Max.) This is the same goal as
equivalence checkers in the literature such as EquivaMap's variable-mapping
check, but restricted to formulations over a shared set of decision
variables, where it is exact and needs no language model.

The scheduler's `solve_level1` is a **test oracle only** (`crosscheck.py`,
port bans mapped to draft limits). Using it for scoring would restore rules the
prediction left out.

## Frozen benchmark (`benchmark/`, see [REPORT.md](benchmark/REPORT.md))

| split | slice | phrasing | scenarios | items |
|---|---|---|---:|---:|
| dev | hand-written (incl. both demo fixtures) + generated | hand / train | 32 | 32 |
| train | train | train pool | 800 | 1600 (2 paraphrases each) |
| val | seen combinations, new phrasing / reserved combinations | val pool / train pool | 50 + 50 | 100 |
| test | seen combinations, unseen phrasing / held-out combinations | test pool / train pool | 100 + 100 | 200 |

The generator samples scenario facts first, labels them with the independent
verifier, and then renders the brief (`briefs.py`) and the reference
(`reference.py`) through separate functions. Entity order, names, costs,
sentence order, phrasing and rule combination all vary. About a fifth of
scenarios have a counterfactual sibling in the same family and split. A sibling
either flips one "must carry" to "cannot carry", or the reverse, changing a
single sentence; or it moves the budget across feasibility.

Each scenario carries an effect label:
- `binding`: dropping one rule changes the optimum.
- `slack`: no single rule changes it.
- `infeasible`: no plan satisfies the brief.

Three pools of hand-written templates keep validation and test phrasings out of
training. The 6 test and 2 validation combinations are declared in
`benchmark.py` and `manifest.json`. Every individual rule value still appears in
training.

`check_benchmark` fails on any of these:
- a family that crosses splits;
- two splits sharing a scenario with the same cost table and feasible set up to
  renaming or permutation;
- a missing slice;
- a held-out combination present in training;
- a rule value never seen in training.

The build refuses to write unless every reference passes the verifier. The
test set was frozen before any prompt or checkpoint was chosen. Results
describe generalisation *within* this synthetic benchmark.

## Milestone 3: baselines and LoRA fine-tune

Model: `Qwen/Qwen2.5-Coder-1.5B-Instruct`, pinned to revision `2e1fd397`
(`dispatchform/llm.py`). Every method sees the same chat prompt
(`dispatchform/prompting.py`, `PROMPT_VERSION = 1`): the schema as a system
message, one fixed worked example from train (`train-0023-a-cf/r0`), then the
scenario. Decoding is greedy with at most 384 new tokens.

| method | what it is |
|---|---|
| `constant` | Ignores the brief: always `each_cargo == 1`, `each_vessel <= 1`, `min total_cost` |
| `base` | The untuned model with the one worked example |
| `lora` | Same prompt; LoRA rank 16, alpha 32, on `q_proj`/`v_proj`; AdamW, lr 2e-4, 20 warmup steps then linear decay; effective batch 16 (4 × 4 accumulation); 3 epochs over 1,600 train items (300 steps). Loss on completion tokens only. Validation semantic pass rate selects the reported checkpoint. Epoch 1 also had an early test evaluation (see the protocol note below) |

### Baselines on test (`results/RESULTS.md`)

| semantic pass | constant | base, 1-shot |
|---|---:|---:|
| all test (200) | 5.0% | 32.5% |
| seen combinations, unseen phrasing (100) | 4.0% | 25.0% |
| held-out combinations (100) | 6.0% | 40.0% |
| feasible briefs (156) | 1.9% | 16.0% |
| infeasible briefs (44) | 15.9% | 90.9% |

On validation: constant 4/100, base 26/100.

**The base model's infeasible-brief score is inflated.** It often adds rules
the brief never states. On an infeasible brief, any contradictory formulation
has the same empty feasible set as the reference, so it passes. Read the
feasible-brief row (16%) as the honest figure. The same effect explains why
the held-out-combination slice scores above the seen one: it has more
infeasible briefs (32 vs 12). A cost-only metric would also mislead in the
other direction: the constant baseline reaches the right optimum on 16% of
feasible briefs with a wrong formulation.

### LoRA result

| epoch | val semantic pass | val feasible | val infeasible |
|---:|---:|---:|---:|
| 1 | 98/100 | 82/84 | 16/16 |
| 2 | 97/100 | 81/84 | 16/16 |
| **3 (selected)** | **99/100** | **83/84** | **16/16** |

The epochs differ by one or two validation briefs. The rule
fixed in advance (highest validation pass rate) picks epoch 3. Training took
4.7 h on CPU (300 steps, 2.18 M trainable parameters, peak RSS 39.7 GB).

| test, semantic pass | constant | base | LoRA (epoch 3) | LoRA − base, 95% CI |
|---|---:|---:|---:|---|
| all (200) | 5.0% | 32.5% | **99.0%** | +66.5 pp (+60.3, +72.4) |
| seen combinations, unseen phrasing (100) | 4.0% | 25.0% | **100%** | +75.0 pp (+66.7, +83.0) |
| held-out combinations (100) | 6.0% | 40.0% | **98.0%** | +58.0 pp (+49.5, +66.7) |
| feasible briefs (156) | 1.9% | 16.0% | **98.7%** | |
| infeasible briefs (44) | 15.9% | 90.9% | **100%** | |

Every remaining failure, on validation and test and in every epoch, is in the
`pair` rows: a rule dropped, a vessel or cargo name swapped, or a rule added.
Two epoch-2 validation outputs also emitted a `pair` row with no `cargo`; the
validator rejects those as malformed. The two test failures (epoch 3) are both
held-out combinations:
- `test_heldout_combo-0027-a`: the ban "Dahlia cannot enter … Delta" became
  Dahlia/**Bay**. The optimum is unchanged (USD 27), so a cost-only metric
  would pass it.
- `test_heldout_combo-0039-a-cf`: "Kestrel must carry Coast" was dropped;
  HiGHS returns USD 21 for a plan the brief forbids (true optimum USD 42).

**What this does and does not show.** The model learned the formulation
language and this benchmark's phrasings, and it generalises to rule
combinations it never trained on. The benchmark is templated, with one
phrasing per rule type in each of the validation and test pools, so the
result says nothing about free-form briefs written by real dispatchers.

**Protocol note.** The epoch-1 adapter was evaluated on test
(`predictions/lora_epoch1_test.jsonl`) before epochs 2–3 existed. The epoch
used for the headline result is still chosen on validation alone.

### Overfit check (passed)

Before the full run, 40 steps on 16 train items: loss 0.060 → 0.004,
gradient norms 0.08–0.28, all 16 items pass semantically, the adapter weights
changed, and reloading the saved adapter reproduces the predictions
(`runs/overfit16/overfit_report.json`).

### Why training runs on CPU

On this machine (Apple M2 Max, torch 2.15, MPS backend) the **backward pass
is unreliable**: at random steps it returns gradient norms of 1e3–1e7 for a
batch whose CPU gradient norm is about 0.2. This happens with SDPA and eager
attention and in both bf16 and fp32. Repeated reads of the same gradient
agree, so it is not a read race. Clipping hid it: loss rose during an early
MPS run while the logged (post-clip) norm looked normal. The forward pass on
MPS matches CPU, so:

- training defaults to `--device cpu`, fp32 (about 240 tokens/s, ~55 s per
  step, ~4.5 h for the full run with other jobs idle);
- inference (`predict.py`) uses MPS in bf16;
- `clip_grad_norm` computes the pre-clip norm and raises
  `FloatingPointError` if it is non-finite or above 1e3, so a corrupt step
  stops the run rather than silently training on it.

On CUDA neither workaround should be needed; pass `--device cuda`.

### Metrics and uncertainty (`dispatchform/metrics.py`, `report.py`)

Each prediction is stored as a full record (raw output, finish reason, model
revision, adapter hash, verdict). `report.py` rebuilds `results/RESULTS.md`
from `predictions/` alone. LoRA is compared with base by a **paired bootstrap
over families** (10,000 resamples, seed 0): siblings and paraphrases of one
family are resampled together, because they are not independent.

## Benchmark v2: stress test (`benchmark_v2/`)

A frozen, **evaluation-only** set for asking how far the v1-trained model
carries. Nothing in it is trained on, and no scenario repeats a v1 problem.
Built by `build_benchmark_v2.py` (`--check` regenerates and compares hashes);
details in [benchmark_v2/REPORT.md](benchmark_v2/REPORT.md).

| slice | items | what changes from v1 |
|---|---:|---|
| `v2_wording` | 120 | v1 sizes, wording v1 never used (`briefs_v2.py`): grouped bans, "only X may take C", pronouns, passives, `$64` / "64 dollars" |
| `v2_distractor` | 120 | v1 training wording plus sentences that are **not** rules: irrelevant detail, permissions ("Nothing prevents Hazel from carrying Reef"), restatements |
| `v2_scale` | 160 | 4x4, 5x6, 6x8 and 8x10 fleets in v1 training wording, scored by the solver-based verifier |
| `v2_written` | 20 | free-form briefs written by Claude during development, **pending human audit** (`dispatchform/written_v2.py`) |

The generator checks that every `v2_wording` brief states exactly the
scenario's facts, every reference passes the verifier, and no v2 template is a
v1 template. Same prompt and worked example as v1; up to 768 new tokens (the
longest v2 reference is 575).

| semantic pass ([RESULTS_v2.md](results/RESULTS_v2.md)) | constant | base, 1-shot | LoRA (v1 epoch 3) | LoRA − base, 95% CI |
|---|---:|---:|---:|---|
| v1 test, for reference (200) | 5.0% | 32.5% | 99.0% | +66.5 pp (+60.3, +72.4) |
| **all v2 (420)** | 11.0% | 21.9% | **67.9%** | +46.0 pp (+40.7, +51.2) |
| new wording (120) | 9.2% | 25.8% | 78.3% | +52.5 pp (+42.5, +62.5) |
| distractors (120) | 5.8% | 25.8% | **40.0%** | +14.2 pp (+6.7, +21.7) |
| larger fleets (160) | 16.9% | 16.9% | 82.5% | +65.6 pp (+57.5, +73.1) |
| hand-written (20) | 5.0% | 15.0% | 55.0% | +40.0 pp (+15.0, +65.0) |

Larger fleets, LoRA: 4x4 95.0%, 5x6 80.0%, 6x8 87.5%, 8x10 67.5% (40 each).
The base model is cut off at the token limit on 33% of them.

**What breaks** (LoRA failures, counted by comparing predicted rows with the
reference):

- **Permissions become requirements.** In the distractor slice, 46 of the
  extra rows are `pair == 1` for exactly the pair a permission sentence
  mentions. Briefs with a permission pass 38/107; those without pass 10/13.
  Irrelevant sentences also leak in as invented rows (cargo "Dry Dock",
  selector "early_arrival").
- **Exclusive framing is read as a requirement.** "Only Birch may take
  East" should ban every other vessel from East; the model often writes
  Birch→East = 1 instead. Wording briefs with that construction pass 15/33.
  Grouped bans (10/11) and pronouns (7/10) mostly survive. Briefs with none
  of the three constructions pass 66/72.
- **Bans are dropped as fleets grow.** In the scale slice, 34 of the
  differences are missing `pair == 0` rows.

These are failures to *ignore* or to *negate* language, not failures to
produce the format: LoRA output is valid JSON on 95.7% of v2. The obvious
next step is training data containing permissions, exclusive framing and
distractors, evaluated on a newly reserved set, because these errors have
now been read. That is what v3 does.

## v3: training on the new constructions (`benchmark_v3/`)

Built by `build_benchmark_v3.py` (`--check` regenerates and compares
hashes); details in [benchmark_v3/REPORT.md](benchmark_v3/REPORT.md). Two
files, generated together and frozen before training started:

| file | items | wording | sizes |
|---|---:|---|---|
| `train.jsonl` (added to v1 train) | 1,600 | v1 training templates and the v2 bank (`briefs_v2.V2`), with and without distractors | v1 sizes; 4x4 to 8x10 |
| `heldout.jsonl` (**evaluation only**) | 360 | only `briefs_v3.HELDOUT`: the same constructions in sentences that appear nowhere in v1, v2 or training | v1 sizes; 6x8, 8x10, 10x12 |

No scenario in either file is equivalent to one in v1, v2 or the other file
(enumeration key for small scenarios, exact facts for large ones). Training
additions use only v1 *training* rule combinations, so the v1 held-out
combinations stay unseen and v1 test remains a fair regression check. Every
held-out brief is checked to state exactly its scenario's facts, and every
held-out reference passes the verifier.

The new adapter (`runs/v3/epoch2`) uses the v1 recipe on v1 + v3 training data
(3,200 examples), with micro-batch 2 × accumulation 8 (same effective batch 16)
because sequences are now up to 2,145 tokens. The number of epochs (2) and the
checkpoint (the last) were fixed before training. Nothing was selected on held-out
data. Training took 7.1 h on CPU with a 41 GB peak.

| semantic pass ([RESULTS_v3.md](results/RESULTS_v3.md)) | constant | base, 1-shot | LoRA, v1 data | **LoRA, v1+v3 data** | v1+v3 − v1, 95% CI |
|---|---:|---:|---:|---:|---|
| **held-out, all (360)** | 10.8% | 18.3% | 46.9% | **69.4%** | **+22.5 pp** (+17.5, +27.5) |
| held-out wording (120) | 6.7% | 25.0% | 70.0% | 82.5% | +12.5 pp (+5.8, +19.2) |
| + distractors and permissions (120) | 5.8% | 23.3% | 23.3% | 68.3% | +45.0 pp (+34.2, +55.8) |
| larger fleets 6x8 to 10x12 (120) | 20.0% | 6.7% | 47.5% | 57.5% | +10.0 pp (+3.3, +16.7) |
| v1 test (200), regression check | 5.0% | 32.5% | 99.0% | 99.5% | +0.5 pp (−1.0, +2.4) |
| v2 stress (420), *not clean: shares the v2 bank with training* | 11.0% | 21.9% | 67.9% | 88.3% | +20.5 pp (+15.7, +25.2) |

By construction (held-out briefs containing it; LoRA v1 → v1+v3 data):
permission 20.2% → 67.5% (114 briefs), "only X" 39.1% → 60.9% (69), grouped
ban 36.1% → 45.8% (72), pronoun 30.4% → 47.8% (23), restated rule 20.5% →
69.9% (73), none of these 73.0% → 81.6% (141). By size: 6x8 47.5% → 65.0%,
8x10 50.0% → 62.5%, **10x12 45.0% → 45.0%** (40 each; 10x12 is larger than
any training scenario).

**What is fixed and what is not** (rows compared with the reference):

- Permissions no longer become requirements: extra `pair == 1` rows fall
  from 90 to 12.
- Two held-out ways of stating the cover rule are still misread. With "No
  cargo stays ashore, and no cargo is shared between tankers", the cover rule
  is wrong in 39 of 53 briefs. With "Cargoes can be left out of the programme,
  but a cargo that sails uses one tanker", it is wrong in 20 of 69. The other
  four cover sentences are wrong in at most 8 of 66 briefs each.
- Bans land on the wrong pairs (82 missing and 81 extra `pair == 0` rows
  across 110 failures). This mostly happens in grouped bans, and at 10x12.
- Fleets larger than any training scenario do not improve.

So the training data taught the *constructions* (a permission is not a rule, a
restatement adds nothing), not just the v2 sentences. It did not teach every
new way of saying "exactly once", nor reliable ban bookkeeping beyond the
trained sizes. This held-out set has now been read too. A further round would
need another reserved set.

## v4: RL with a solver-verified reward (`benchmark_v4/`, `dispatchform/rl.py`)

**Question.** Starting from the v3 adapter, does policy-gradient training on the
verifier's verdict beat (a) the starting adapter and (b) supervised training on
the *same prompts* with their reference formulations?

**Data, frozen before any RL code ran** (`build_benchmark_v4.py --check`; details
in [benchmark_v4/REPORT.md](benchmark_v4/REPORT.md)). No scenario is equivalent
to one in v1, v2 or v3.

| file | items | wording | sizes |
|---|---:|---|---|
| `rl_pool.jsonl` (RL prompts; references used only by the SFT control) | 1,000 | v1 training templates and the v2 bank | 8x10, 10x12, 12x14 |
| `heldout.jsonl`, slice `r_size` (**evaluation only**) | 120 | trained wording | 10x12, 12x14, 14x16 |
| `heldout.jsonl`, slice `r_wording` | 120 | `briefs_v4.RESERVED`, a fourth bank no method saw | v1 sizes |
| `heldout.jsonl`, slice `r_both` | 120 | `briefs_v4.RESERVED` | 10x12, 12x14 |

**GRPO** (`rl_train.py`, 5.3 h on this laptop). Reward is 1 if the sampled JSON
passes the exact verifier, else 0. There is no partial credit to game.

- **Sampling:** each step samples 8 completions per prompt at temperature 1 on
  MPS.
- **Dynamic sampling (DAPO):** groups where all 8 samples agree carry no
  gradient and are skipped. The loop keeps drawing fresh prompts until 4 mixed
  groups are found, with a cap of 16 draws.
- **Update:** advantage is reward minus the group mean (Dr GRPO, no std
  division). One on-policy update per batch on CPU fp32, no KL term,
  learning rate 5e-5.
- **Budget:** 60 steps, fixed in advance; the final checkpoint is evaluated.
- **Prompt log:** each prompt is used once. 837 were drawn, all recorded in
  `runs/grpo/rl_meta.json`.

**SFT control** (`train.py --data rl-prompts`, 3.1 h, peak 51 GB): the same start adapter,
trained one epoch on those 837 prompts with their references. That is 53
updates at effective batch 16, against GRPO's 60.

| semantic pass ([RESULTS_v4.md](results/RESULTS_v4.md)) | base | v3 adapter (start) | + SFT control | + GRPO | GRPO − start | GRPO − SFT |
|---|---:|---:|---:|---:|---|---|
| **reserved, all (360)** | 15.6% | 61.1% | 63.3% | **63.3%** | +2.2 pp (−1.1, +5.6) | +0.0 pp (−4.2, +4.2) |
| larger fleets, trained wording (120) | 8.3% | 61.7% | 70.0% | 65.0% | +3.3 pp (+0.0, +7.5) | −5.0 pp (−10.8, +0.8) |
| reserved wording, v1 sizes (120) | 26.7% | 70.8% | 61.7% | **74.2%** | +3.3 pp (−3.3, +10.0) | **+12.5 pp (+5.0, +20.0)** |
| reserved wording, larger fleets (120) | 11.7% | 50.8% | 58.3% | 50.8% | +0.0 pp (−6.7, +6.7) | −7.5 pp (−15.0, +0.0) |
| v1 test (200), regression | 32.5% | 99.5% | 100.0% | 99.0% | −0.5 pp (−2.4, +1.0) | |
| v3 held-out (360), regression | 18.3% | 69.4% | 65.3% | 65.0% | **−4.4 pp (−8.3, −0.6)** | |

**What happened:**

- **No overall gain over the control.** With this budget, GRPO is not better
  than SFT on the same prompts: both end at 63.3%, and neither beats the start
  adapter with confidence.
- **The two methods move the model in different directions.**
  - SFT gains on larger fleets (+8.3 pp, CI +3.3 to +14.2), mostly by
    finishing inside the token budget: truncation on `r_size` falls from
    10.8% to 2.5%. It also loses 9.2 pp (−15.8, −2.5) on the wording no
    method saw.
  - GRPO keeps and slightly improves that wording. GRPO − SFT there is
    +12.5 pp, the one difference whose interval clearly excludes zero.
  - GRPO's LoRA weights moved about half as far from the start as SFT's: a
    relative change of 4.4% against 7.7%.
- **Both lose about 4 pp on the v3 held-out set.** That set is worded in the
  v3 bank, which neither the RL pool nor the control saw.
- **The training reward did not rise.** The pass rate on fresh pool prompts
  stayed between 62% and 68% in every 10-step block. Only about 23% of drawn
  prompts gave mixed groups; the rest were all-pass (~52%) or all-fail (~25%).
  So the reward gave a gradient on a minority of prompts, and the policy
  hardly changed.

**Next for RL:** more steps or a larger learning rate, a curriculum that keeps
mixed prompts, and partial credit that is still exact, for example per-row
verification. A second seed should come before any of these. This is one run
per method, and every difference except the wording one is within noise.

## Commands (run from the repo root)

**Fresh setup.** Python ≥ 3.11; results were produced with CPython 3.13.7.
`requirements/constraints.txt` pins every package to the version that produced
them (torch 2.15.0, transformers 5.26.0, peft 0.22.0, highspy 1.14.0, pyomo 6.10.0).

```bash
git clone https://github.com/Denis-Joly/crude-fleet-scheduler.git && cd crude-fleet-scheduler
python3.13 -m venv .venv
.venv/bin/pip install -c requirements/constraints.txt -e '.[dev]'           # verifier, benchmark, demo, tests, report (CPU only)
.venv/bin/pip install -c requirements/constraints.txt -e '.[dev,research]'  # + torch, transformers, peft, accelerate for predict/train
```

**No model needed** (CPU, seconds):

```bash
.venv/bin/python experiments/dispatch_formulation/run_demo.py                    # replay faults + saved model output
.venv/bin/python experiments/dispatch_formulation/report.py                      # rebuild the v1–v4 tables from frozen predictions
.venv/bin/python experiments/dispatch_formulation/build_benchmark.py --check     # regenerate benchmark (~30 s), compare frozen hashes
.venv/bin/python experiments/dispatch_formulation/bench_verifier.py             # solver-based verifier up to 40x60 (~10 s)
.venv/bin/python experiments/dispatch_formulation/build_benchmark_v2.py --check  # regenerate v2 stress set (~10 s), compare hash
.venv/bin/python experiments/dispatch_formulation/build_benchmark_v3.py --check  # regenerate v3 train + held-out (~30 s), compare hashes
.venv/bin/python experiments/dispatch_formulation/build_benchmark_v4.py --check  # regenerate v4 RL pool + reserved set, compare hashes
.venv/bin/python -m pytest experiments/dispatch_formulation tests                 # experiment + original scheduler tests
```

`report.py` reads only `predictions/` and `benchmark/`; a second run rewrites
an identical `RESULTS.md`. `build_benchmark.py` without `--check` rewrites
`benchmark/` and changes the frozen hashes; `run_demo.py --write-fixtures`
regenerates `fixtures/`.

**Baselines and evaluation** (downloads the pinned model, ~3 GB; ~3–6 min per
200 briefs on Apple-silicon MPS):

```bash
.venv/bin/python experiments/dispatch_formulation/predict.py --method constant --split test
.venv/bin/python experiments/dispatch_formulation/predict.py --method base --split val
.venv/bin/python experiments/dispatch_formulation/predict.py --method base --split test
.venv/bin/python experiments/dispatch_formulation/predict.py --method base --split dev    # demo cases
.venv/bin/python experiments/dispatch_formulation/predict.py --method constant --split stress   # v2
.venv/bin/python experiments/dispatch_formulation/predict.py --method base --split stress
.venv/bin/python experiments/dispatch_formulation/predict.py --method lora --split stress \
  --adapter experiments/dispatch_formulation/runs/full/epoch3
.venv/bin/python experiments/dispatch_formulation/predict.py --method lora --split heldout_v3 \
  --adapter experiments/dispatch_formulation/runs/full/epoch3      # v3 held-out; also constant, base
for s in heldout_v3 test stress; do                                  # v3 adapter
  .venv/bin/python experiments/dispatch_formulation/predict.py --method lora --name lora_v3 \
    --adapter experiments/dispatch_formulation/runs/v3/epoch2 --split $s
done
for s in heldout_v4 test heldout_v3; do                              # v4: GRPO and SFT control
  .venv/bin/python experiments/dispatch_formulation/predict.py --method lora --name grpo \
    --adapter experiments/dispatch_formulation/runs/grpo/step60 --split $s
  .venv/bin/python experiments/dispatch_formulation/predict.py --method lora --name sft_control \
    --adapter experiments/dispatch_formulation/runs/sft_control/epoch1 --split $s
done                                       # heldout_v4 also: constant, base, lora_v3
```

**Training** (CPU fp32, ~4.7 h on an M2 Max; long runs go in tmux; add
`--resume` to continue after an interruption):

```bash
mkdir -p logs
.venv/bin/python experiments/dispatch_formulation/train.py --overfit-check --out runs/overfit16
tmux new -s lora_full
caffeinate -i .venv/bin/python experiments/dispatch_formulation/train.py --out runs/full --device cpu 2>&1 | tee logs/lora_full_$(date +%Y%m%d_%H%M%S).log
```

v3 adapter (v1 + v3 training data, ~7.1 h):

```bash
tmux new -s train_v3
caffeinate -i .venv/bin/python experiments/dispatch_formulation/train.py --out runs/v3 --data v1+v3 \
  --epochs 2 --micro-batch 2 --grad-accum 8 2>&1 | tee logs/train_v3_$(date +%Y%m%d_%H%M%S).log
```

v4 GRPO (~5.3 h; samples on MPS, updates on CPU; `--resume` continues from the
last checkpoint), then the matched SFT control (~3.1 h):

```bash
tmux new -s grpo
caffeinate -i .venv/bin/python experiments/dispatch_formulation/rl_train.py --out runs/grpo --steps 60 \
  2>&1 | tee logs/grpo_$(date +%Y%m%d_%H%M%S).log
caffeinate -i .venv/bin/python experiments/dispatch_formulation/train.py --out runs/sft_control \
  --data rl-prompts --rl-meta runs/grpo/rl_meta.json --init-adapter runs/v3/epoch2 --epochs 1 \
  --micro-batch 2 --grad-accum 8 --warmup-steps 3
```

**Checkpoint selection and test** (validation selects the reported checkpoint):

```bash
for k in 1 2 3; do .venv/bin/python experiments/dispatch_formulation/predict.py --method lora --split val \
  --adapter experiments/dispatch_formulation/runs/full/epoch$k --name lora_epoch$k; done
.venv/bin/python experiments/dispatch_formulation/predict.py --method lora --split test \
  --adapter experiments/dispatch_formulation/runs/full/epoch3 --name lora
.venv/bin/python experiments/dispatch_formulation/predict.py --method lora --split dev \
  --adapter experiments/dispatch_formulation/runs/full/epoch3
.venv/bin/python experiments/dispatch_formulation/report.py
```

**Adapter.** The selected adapter is committed at `runs/full/epoch3`
(8 MB, sha256 `214eec7a…`, recorded in `predictions/lora_test.meta.json`).
Epochs 1–2 and optimizer state are not committed; `train.py` with seed 0
regenerates them. Retraining was not repeated, so bitwise equality of a
retrained adapter is not claimed; compare its validation pass rate instead.

`predict.py` appends records in chunks and skips items already written, so
rerunning it resumes. The demo's faulty predictions are **hand-injected
faults** (`source: hand_injected_fault:*`), not model output.

## Milestone 1 exit tests (`tests/test_milestone1.py`)

Reference formulations pass all 7 dev fixtures: both port cases, a tied
optimum, infeasible and feasible budgets, an essential required pairing, and
the vessel-capacity case. Reordered or split rows with a redundant bound also
pass. Twelve hand-injected faults fail on their witness fixture: delete,
reverse and tighten port, vessel, required-pair and budget rows; loosen cargo
coverage; maximise. Malformed outputs are recorded as failures and do not crash.

Hashes were produced with CPython 3.13. Generation uses only the standard-library
`random` module with string seeds and `json` output.
