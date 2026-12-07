# Benchmark v2 report (generated; do not edit)

Stress-test set for models trained on v1. **Evaluation only, never trained on.** Scenarios equivalent to any v1 scenario are excluded.

Generator version 2, seed `dispatch-formulation-v2-stress`, `stress.jsonl` sha256 `2e1a10b47bf6cea58d8c8835573033a22182301c4c616ff233d071057bc54053`.

| slice | items | sizes (vessels x cargoes) | binding | slack | infeasible |
|---|---:|---|---:|---:|---:|
| v2_wording | 120 | 2x1 (11), 2x2 (32), 2x3 (18), 3x1 (13), 3x2 (29), 3x3 (17) | 48 | 48 | 24 |
| v2_distractor | 120 | 2x1 (16), 2x2 (24), 2x3 (16), 3x1 (14), 3x2 (28), 3x3 (22) | 48 | 48 | 24 |
| v2_scale | 160 | 4x4 (40), 5x6 (40), 6x8 (40), 8x10 (40) | 64 | 64 | 32 |
| v2_written | 20 | 2x2 (4), 2x3 (4), 3x2 (5), 3x3 (4), 4x3 (1), 4x4 (1), 5x4 (1) | 9 | 8 | 3 |

`v2_written` briefs were written by Claude (AI assistant) during development and are **pending human audit**; see `dispatchform/written_v2.py`.
