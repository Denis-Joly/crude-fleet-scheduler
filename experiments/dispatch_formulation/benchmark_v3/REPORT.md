# Benchmark v3 report (generated; do not edit)

Generator version 1, seed `dispatch-formulation-v3`.

- `heldout.jsonl` sha256 `0754771bbdcf457e80f5df6ebf9878b6330635fe213abf76618e4d55140226b2`: **evaluation only.** Worded only with the held-out bank (`dispatchform/briefs_v3.py`), which shares no sentence template with v1 or v2. Frozen before any v3 training run.
- `train.jsonl` sha256 `b01feea786e8edbaeae95e9b104e147ba360464df7260e28d1207b623070316b`: added to v1 training data. Worded with v1 training templates and the v2 bank; v1 training combinations only.
- No scenario in either file is equivalent to a v1 or v2 scenario or to one in the other file.

## Held-out

| slice | items | wording | sizes (vessels x cargoes) | binding | slack | infeasible |
|---|---:|---|---|---:|---:|---:|
| h_wording | 120 | v3_heldout (120) | 2x1 (15), 2x2 (30), 2x3 (21), 3x1 (15), 3x2 (21), 3x3 (18) | 48 | 48 | 24 |
| h_distractor | 120 | v3_heldout+distractor (120) | 2x1 (11), 2x2 (24), 2x3 (17), 3x1 (13), 3x2 (32), 3x3 (23) | 48 | 48 | 24 |
| h_scale | 120 | v3_heldout (120) | 10x12 (40), 6x8 (40), 8x10 (40) | 48 | 48 | 24 |

## Training additions

| slice | items | wording | sizes (vessels x cargoes) | binding | slack | infeasible |
|---|---:|---|---|---:|---:|---:|
| t_wording | 600 | v2_bank (600) | 2x1 (54), 2x2 (114), 2x3 (132), 3x1 (65), 3x2 (130), 3x3 (105) | 240 | 240 | 120 |
| t_distractor | 600 | v1+distractor (300), v2_bank+distractor (300) | 2x1 (55), 2x2 (139), 2x3 (117), 3x1 (56), 3x2 (140), 3x3 (93) | 240 | 240 | 120 |
| t_scale | 400 | v1 (134), v2_bank (133), v2_bank+distractor (133) | 4x4 (100), 5x6 (100), 6x8 (100), 8x10 (100) | 160 | 160 | 80 |
