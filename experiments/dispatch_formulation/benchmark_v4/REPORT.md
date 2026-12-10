# Benchmark v4 report (generated; do not edit)

Generator version 1, seed `dispatch-formulation-v4-rl`.

- `heldout.jsonl` sha256 `319829447817d5f36b091ff7cd08daf062e80dea8a16cea1d846630c63b64311`: **evaluation only**, frozen before any RL run. `r_size` uses trained wording at sizes beyond training; `r_wording` and `r_both` use only the reserved bank (`dispatchform/briefs_v4.py`).
- `rl_pool.jsonl` sha256 `1f8cfd63ffbb79214fe24b7fa0eb6e17af255a115ede416866542d75ceebe321`: RL prompts, trained wording only, v1 training combinations only. References are stored for the matched SFT control; RL reads only the facts.
- No scenario in either file is equivalent to a v1, v2 or v3 scenario or to one in the other file.

## Held-out

| slice | items | wording | sizes (vessels x cargoes) | binding | slack | infeasible |
|---|---:|---|---|---:|---:|---:|
| r_size | 120 | v1 (60), v2_bank (60) | 10x12 (40), 12x14 (40), 14x16 (40) | 48 | 48 | 24 |
| r_wording | 120 | v4_reserved (60), v4_reserved+distractor (60) | 2x1 (7), 2x2 (28), 2x3 (19), 3x1 (15), 3x2 (30), 3x3 (21) | 48 | 48 | 24 |
| r_both | 120 | v4_reserved (60), v4_reserved+distractor (60) | 10x12 (60), 12x14 (60) | 48 | 48 | 24 |

## RL prompt pool

| slice | items | wording | sizes (vessels x cargoes) | binding | slack | infeasible |
|---|---:|---|---|---:|---:|---:|
| rl_pool | 1000 | v1 (334), v2_bank (333), v2_bank+distractor (333) | 10x12 (333), 12x14 (333), 8x10 (334) | 400 | 400 | 200 |
