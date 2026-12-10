# Results of translating dispatch briefs into integer programs

The original LoRA adapter passed 198 of 200 briefs on the first synthetic test
and 285 of 420 on the harder stress test. On a separate set of 360 reserved
briefs, GRPO and the matched supervised control each passed 228. All four
tables can be rebuilt from frozen predictions and run records.
[V1 test](RESULTS.md) · [V2 stress test](RESULTS_v2.md) · [V3 training-data comparison](RESULTS_v3.md) · [V4 reinforcement-learning comparison](RESULTS_v4.md)

## Question and answer

Can `Qwen2.5-Coder-1.5B-Instruct` turn an English dispatch brief plus a cost
table into a formulation that allows exactly the plans the brief allows?
**On this synthetic benchmark, after LoRA fine-tuning, it almost always does:
99.0% of test briefs (198/200), against 32.5% for the same model with one
worked example.** The difference is +66.5 percentage points (95% CI +60.3 to
+72.4).

| test, semantic pass | constant rows | base, 1-shot | LoRA (epoch 3) | LoRA − base, 95% CI |
|---|---:|---:|---:|---|
| all (200) | 10 (5.0%) | 65 (32.5%) | **198 (99.0%)** | +66.5 pp (+60.3, +72.4) |
| seen combinations, unseen phrasing (100) | 4 | 25 | **100** | +75.0 pp (+66.7, +83.0) |
| held-out combinations, training phrasing (100) | 6 | 40 | **98** | +58.0 pp (+49.5, +66.7) |
| feasible briefs (156) | 3 | 25 | **154** | |
| infeasible briefs (44) | 7 | 40 | **44** | |
| right optimal cost, wrong formulation (of 156 feasible) | 25 | 6 | 1 | |

## Original benchmark (v1)

- **Size.** The 1,932 briefs represent 1,132 scenarios. The split contains
  32 development, 800 training, 100 validation and 200 test scenarios. Each
  training scenario has two phrasings. Counterfactual siblings share a split.
  [Generated split counts](../benchmark/REPORT.md)
- **Scenarios:** 2–3 vessels, 1–3 cargoes, integer costs USD 1–30.
  Rules: cargo coverage (exactly once or at most once), vessel capacity
  (1, 2 or none), port bans, required pairings and a budget. So every
  scenario has at most 2⁹ = 512 candidate plans, which is what lets the
  verifier enumerate them all.
- **Wording:** generated from hand-written templates. The training pool has
  4 templates per rule kind. The validation and test pools have **one each**.
  The "held-out combinations" slices reuse training phrasing on 6 test
  (2 validation) rule combinations that never appear in training.
- **Test balance.** The 200 scenarios include 80 binding, 76 slack and 44
  infeasible cases. Twelve infeasible cases use familiar rule combinations
  and 32 use held-out combinations.

Because the wording is templated, these results measure generalisation
**within this synthetic family**. They do not measure robustness to
free-form briefs written by dispatchers, to larger fleets, or to rule types
outside the v1 language.

## Protocol

- Test was frozen before any prompt or checkpoint choice.
- The prompt (schema, selector-first key order, one fixed worked example)
  was developed on validation only.
- The checkpoint rule was fixed in advance: the epoch with the highest
  validation semantic pass rate. Validation scores were 98, 97 and 99 out of
  100 for epochs 1–3, so epoch 3 was selected. The differences are 1–2
  briefs, within noise.
- **Protocol deviation.** Epoch 1 was also run on test before
  epochs 2–3 existed (`predictions/lora_epoch1_test.jsonl`). It also scored
  198/200 and did not influence the choice of epoch.

## Uncertainty

- Each confidence interval comes from a paired bootstrap over scenario
  families: 10,000 resamples with seed 0. Siblings and paraphrases are
  resampled together because they are not independent.
- With 156 feasible test briefs, one brief is worth 0.64 pp. The LoRA
  slices sit near the ceiling, so the intervals for the difference are
  dominated by the base model's variance.
- There is one training seed (0). Seed-to-seed variation of the fine-tune
  was not measured.
- The 1–2 brief differences between epochs, or between epoch 1 and
  epoch 3 on test, are not evidence that one is better.
- Decoding is greedy and fully deterministic given the weights. Inference
  runs on MPS in bf16. Re-scoring the saved raw outputs reproduces every
  stored verdict (`tests/test_metrics.py`).

## Failure modes

**Base model, 1-shot.** It mostly fails by adding constraints the brief does
not state. On the two port fixtures it forces every pair to 1, which makes
a feasible brief infeasible. This inflates its infeasible-brief score
(40/44): any contradictory formulation shares the empty feasible set with
the reference. Its honest score is on **feasible briefs: 16.0%**. Also,
5 of 200 outputs were not valid JSON and 1 was cut off at the token limit.

**LoRA.** Every failure across validation and test, in all three epochs,
is in the `pair` rows. The model reads the rule *types* correctly but
sometimes binds the wrong entity:

| item | brief says | model wrote | consequence |
|---|---|---|---|
| `test_heldout_combo-0027-a` | Dahlia banned from **Delta** | Dahlia banned from **Bay** | HiGHS "optimal" at USD 27, **the true optimum**. A cost-only metric would pass it. |
| `test_heldout_combo-0039-a-cf` | Kestrel must carry Coast | (row missing) | HiGHS "optimal" at USD 21 for a plan the brief forbids (true optimum USD 42) |
| `tied` (dev, hand-written) | nothing about which vessel | forces Aster→East | right cost (USD 3), but the formulation forbids the tied plan Birch→East |
| `val_seen_combo_new_phrasing-0029-a` (epochs 1–3) | Aster banned from **Point** | Aster banned from **Harbour** | USD 28 instead of USD 22 |
| two epoch-2 validation items | port bans | `pair` row with no `cargo` key | rejected by the validator as malformed |

Two of these LoRA failures are the case the benchmark was built to catch:
the solver reports "optimal" and the cost is right, but the formulation
describes a different problem. That holds for 0027 on test and `tied` on
dev. A metric that only compared optimal cost would have missed both.

## Compute

All runs used one Apple M2 Max laptop (12 CPU cores, 64 GB), shared with
other jobs.

| step | device | time |
|---|---|---|
| benchmark generation and check | CPU | ~30 s |
| overfit check (16 items, 40 steps) | CPU, fp32 | 13 min (171 tokens/s with other jobs running) |
| full LoRA run (1,600 items × 3 epochs, 300 steps) | CPU, fp32 | **4.7 h** (236 tokens/s, peak RSS 39.7 GB) |
| inference, 200 test briefs | MPS, bf16 | ~3–4 min per method |
| v3 LoRA run (3,200 items × 2 epochs) | CPU, fp32 | 7.1 h (peak 41 GB) |
| GRPO, 60 steps (sampling 8 × ~14 prompts per step) | MPS bf16 sampling, CPU fp32 updates | **5.3 h** |
| matched SFT control (837 items × 1 epoch, 53 steps) | CPU, fp32 | 3.1 h (peak 51 GB) |
| scoring and report | CPU | seconds |

Training ran on CPU because the MPS backward pass on this machine (torch
2.15) returned corrupt gradients at random steps. The README explains this.
The adapter has 2.18 M trainable parameters (0.14% of the model) and is
8 MB on disk.

## Harder benchmark (v2 stress test)

A second frozen set, evaluation only, asks how far the v1-trained adapter
carries (README, "Benchmark v2"). On 420 items it passes **67.9%** (base
21.9%; LoRA − base +46.0 pp, 95% CI +40.7 to +51.2), against 99.0% on v1
test. By slice: new wording 78.3%, distractors 40.0%, larger fleets 82.5%
(95.0% at 4x4 down to 67.5% at 8x10), hand-written 55.0% (20 briefs,
pending human audit).

The drop is concentrated in three behaviours: permissions ("Nothing
prevents Hazel from carrying Reef") turned into requirements, "Only X may
take C" turned into a requirement instead of bans on the other vessels, and
bans dropped as the number of rules grows. The v1 result therefore reflects
the training templates more than it reflects reading dispatch language.

## Training on the new constructions (v3)

New training data (1,600 items) says the v2 constructions with v1 training
templates and the v2 sentence bank, and adds fleets up to 8x10. A fresh
held-out set (360 items) says the same constructions only in sentences no
training item uses, with new scenarios and fleets up to 10x12. Both were
frozen before training. The epoch count and the checkpoint were fixed in
advance (README, "v3").

On the held-out set the adapter trained on v1 + v3 data passes **69.4%**,
against 46.9% for the v1 adapter (+22.5 pp, 95% CI +17.5 to +27.5; base
18.3%). The gain is largest where v2 found the damage: briefs with
distractors and permissions go from 23.3% to 68.3%, and extra requirement
rows from 90 to 12. On v1 test it scores 99.5%, so nothing was lost there.

Not fixed:
- Two held-out ways of saying how often each cargo ships are still misread.
  One of them is wrong in 39 of 53 briefs.
- Bans are attached to the wrong pairs in grouped bans.
- Fleets of 10x12, larger than any training scenario, stay at 45.0%.

The model learned the constructions it was shown, not language in general.

## RL with the verifier as reward (v4)

**Question.** Does GRPO with the exact verifier as a binary reward improve
the v3 adapter beyond (a) where it starts and (b) a matched SFT control,
i.e. the same 837 prompts trained with their references? Both use a newly
reserved set of 360 items, frozen before any RL code ran (README, "v4").

**Answer: not overall, and not with this budget.** On the full reserved set,
GRPO and the SFT control both pass **63.3%**, against 61.1% at the start.
GRPO − start is +2.2 pp (95% CI −1.1 to +5.6); GRPO − SFT is +0.0 pp
(−4.2 to +4.2).

The two methods differ in *where* they move the model:

| slice (120 each) | start | SFT control | GRPO | GRPO − SFT, 95% CI |
|---|---:|---:|---:|---|
| larger fleets, trained wording | 61.7% | **70.0%** | 65.0% | −5.0 pp (−10.8, +0.8) |
| reserved wording, v1 sizes | 70.8% | 61.7% | **74.2%** | **+12.5 pp (+5.0, +20.0)** |
| reserved wording, larger fleets | 50.8% | 58.3% | 50.8% | −7.5 pp (−15.0, +0.0) |

- **SFT learns the trained wording at larger sizes**, partly by ending its
  output in time: truncation on the size slice falls from 10.8% to 2.5%.
  It pays for this on wording no method saw (−9.2 pp, CI −15.8 to −2.5).
- **GRPO keeps that wording.** Its LoRA weights moved about half as far from
  the start as the control's (relative change 4.4% against 7.7%).
- **Both lose about 4 pp on the v3 held-out set:** GRPO −4.4 pp (−8.3,
  −0.6), SFT −4.2 pp (−7.8, −0.6). On v1 test both stay at 99–100%.

**Why GRPO moved so little.** The pass rate on fresh pool prompts stayed at
62–68% in every 10-step block (RESULTS_v4.md). With 8 samples per prompt,
about 52% of drawn prompts were solved by every sample and about 25% by
none. Only about 23% gave a gradient. A binary, exact reward is hard to game
but sparse for a model that is either right or confidently wrong. Steps that
would test this:
- a pool filtered to prompts with mixed outcomes;
- more steps or a larger learning rate;
- partial credit that stays exact, such as per-row verification.

**Caveats.** One seed per method and a fixed budget. The +12.5 pp wording
difference is the only GRPO − SFT difference whose interval excludes zero.

## Verifier at scale

For up to nine vessel–cargo pairs, including every v1 scenario, the scorer
can enumerate all 512 or fewer binary assignments. Above nine pairs, HiGHS
searches in both directions for a schedule that only one formulation permits.
The scorer checks each counterexample against the independent brief predicate.
On v4, 120 reserved briefs use the enumeration path and 240 use the MILP path.
[Verifier implementation](../dispatchform/evaluate.py)

Both methods agree on the 1,964 saved v1-split predictions. In a separate
scaling test on synthetic fleets up to 80 vessels × 120 cargoes (9,600 binary
variables), the verifier accepted each reference and caught all six injected
faults at every tested size. The slowest check took 49 seconds on an M2 Max.
[Verifier tests](../tests/test_scalable_verifier.py) · [Scaling benchmark](../bench_verifier.py)

## Not done

- One RL configuration only (60 GRPO steps, learning rate 5e-5, binary
  reward). There is no sweep, curriculum or partial-credit reward. The v4
  reserved set has now been read too.
- No second seed and no larger model.
- No evaluation on briefs outside the template family.
- The solver-based check compares formulations over the same decision
  variables. Formulations that add their own variables (slacks, auxiliary
  indicators) would need a mapping step, as in EquivaMap.
