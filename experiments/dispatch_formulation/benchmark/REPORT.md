# Benchmark report (generated; do not edit)
Synthetic vessel–cargo assignment briefs: 2–3 vessels, 1–3 cargoes, integer USD costs 1–30. Results on this benchmark measure generalisation *within* this synthetic family, not to real dispatch text.
## Split sizes
| split | slice | phrasing | families | scenarios | items (renderings) |
|---|---|---|---|---|---|
| dev | dev_hand | hand | 5 | 7 | 7 |
| dev | dev_generated | train | 16 | 25 | 25 |
| train | train | train | 648 | 800 | 1600 |
| val | val_seen_combo_new_phrasing | val | 38 | 50 | 50 |
| val | val_heldout_combo | train | 44 | 50 | 50 |
| test | test_seen_combo_new_phrasing | test | 83 | 100 | 100 |
| test | test_heldout_combo | train | 81 | 100 | 100 |

## Held-out rule combinations (predeclared)
Validation only: `cover=exact|cap=2|require`, `cover=optional|cap=1|require|budget`

Test only: `cover=exact|cap=2|forbid|require|budget`, `cover=exact|cap=none|forbid|budget`, `cover=exact|cap=1|require|budget`, `cover=optional|cap=1|forbid|require`, `cover=optional|cap=none|require|budget`, `cover=optional|cap=2|forbid|budget`

## Wording sources
Hand-written template pools in `dispatchform/briefs.py` (no external text). Templates per rule kind and pool:

| rule kind | train | val | test |
|---|---|---|---|
| cover_exact | 4 | 1 | 1 |
| cover_optional | 4 | 1 | 1 |
| cap | 4 | 1 | 1 |
| uncapped | 4 | 1 | 1 |
| forbid | 4 | 1 | 1 |
| require | 4 | 1 | 1 |
| budget | 4 | 1 | 1 |
| objective | 4 | 1 | 1 |

The 7 `dev_hand` briefs, including both demo port fixtures, are hand-written.

## Balance (scenarios, not renderings)

### Effect of the rules on the optimum

`binding`: dropping some single rule changes the optimum. `slack`: no single rule changes it. `infeasible`: no plan satisfies the brief.

| slice | binding | slack | infeasible |
|---|---|---|---|
| dev_hand | 4 | 2 | 1 |
| dev_generated | 15 | 6 | 4 |
| train | 277 | 370 | 153 |
| val_seen_combo_new_phrasing | 29 | 17 | 4 |
| val_heldout_combo | 26 | 12 | 12 |
| test_seen_combo_new_phrasing | 39 | 49 | 12 |
| test_heldout_combo | 41 | 27 | 32 |

### Rule kinds present

| slice | cover=exact | cover=optional | cap=1 | cap=2 | cap=none | forbid | require | budget |
|---|---|---|---|---|---|---|---|---|
| dev_hand | 7 | 0 | 7 | 0 | 0 | 4 | 1 | 2 |
| dev_generated | 13 | 12 | 6 | 7 | 12 | 12 | 15 | 11 |
| train | 413 | 387 | 259 | 261 | 280 | 415 | 361 | 357 |
| val_seen_combo_new_phrasing | 24 | 26 | 14 | 17 | 19 | 26 | 21 | 23 |
| val_heldout_combo | 22 | 28 | 28 | 22 | 0 | 0 | 50 | 28 |
| test_seen_combo_new_phrasing | 53 | 47 | 33 | 32 | 35 | 51 | 43 | 49 |
| test_heldout_combo | 51 | 49 | 32 | 30 | 38 | 63 | 68 | 85 |

### Counterfactual siblings (minimal pairs, same split as their base)

| slice | siblings |
|---|---|
| dev_hand | 0 |
| dev_generated | 9 |
| train | 152 |
| val_seen_combo_new_phrasing | 12 |
| val_heldout_combo | 6 |
| test_seen_combo_new_phrasing | 17 |
| test_heldout_combo | 19 |

## Files

| file | sha256 |
|---|---|
| dev.jsonl | `4e655dfdc847adcdb008ab1626872624dd2c94def13f782a8a62862c92485d3b` |
| train.jsonl | `d8726b8c725d309fa45116c02d6d0337c952c02ecc92b84a7b5e3b689e299858` |
| val.jsonl | `610cb0459ee6cc1439e4b7dd88174dc525922b18e83252b01dc4a5ae4da438bc` |
| test.jsonl | `e14c8281e766e20e5c248b02d58bcd501200958220a126c34e7ef350ccbbb4f2` |
