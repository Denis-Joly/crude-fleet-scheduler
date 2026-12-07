"""Time the solver-based verifier on scenarios far beyond enumeration.

python experiments/dispatch_formulation/bench_verifier.py            # 10x15, 20x30, 40x60
python experiments/dispatch_formulation/bench_verifier.py 80x120     # custom sizes

For each size: the reference formulation must pass, and every hand-injected
fault in dispatchform.scaling.FAULTS must fail with a witness that the
compiled model and the brief predicate independently confirm.
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dispatchform.evaluate import score
from dispatchform.formulation import compile_model, model_accepts, parse
from dispatchform.scaling import FAULTS, faulty_text, large_scenario, reference_text
from dispatchform.verifier import satisfies_brief


def main() -> None:
    sizes = [tuple(map(int, a.split("x"))) for a in sys.argv[1:]] or [(10, 15), (20, 30), (40, 60)]
    print("| vessels x cargoes | binaries | reference | faults caught | slowest check |")
    print("|---|---:|---|---:|---:|")
    for nv, nc in sizes:
        s = large_scenario(nv, nc)
        t = time.perf_counter()
        ref = score(s, reference_text(s))
        times = [time.perf_counter() - t]
        caught = 0
        for fault in FAULTS:
            text = faulty_text(s, fault)
            t = time.perf_counter()
            v = score(s, text)
            times.append(time.perf_counter() - t)
            genuine = v.witness is not None and model_accepts(
                compile_model(parse(text, s), s), s, v.witness
            ) != satisfies_brief(s, v.witness)
            caught += (not v.semantic_pass) and genuine
        verdict = f"pass ({ref.verifier})" if ref.semantic_pass else f"FAIL ({ref.verifier})"
        print(f"| {nv} x {nc} | {len(s.pairs)} | {verdict} | {caught}/{len(FAULTS)} "
              f"| {max(times):.2f} s |")  # fmt: skip


if __name__ == "__main__":
    main()
