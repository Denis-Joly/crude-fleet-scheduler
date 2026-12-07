"""Build, verify and freeze the benchmark.

    python experiments/dispatch_formulation/build_benchmark.py            # (re)write benchmark/
    python experiments/dispatch_formulation/build_benchmark.py --check    # regenerate in memory, compare hashes

Both modes fail if a split check fails or any reference formulation does not
pass the independent verifier.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from dispatchform.benchmark import check_benchmark, generate, verify_references, write_benchmark

OUT = Path(__file__).resolve().parent / "benchmark"


def main() -> int:
    items = generate()
    problems = check_benchmark(items)
    failures = verify_references(items)
    if problems or failures:
        print("split problems:", *problems[:20], sep="\n  ")
        print("reference failures:", failures[:20])
        return 1
    print(f"{len(items)} items; split checks OK; all references pass the verifier")
    if "--check" in sys.argv:
        with tempfile.TemporaryDirectory() as tmp:
            fresh = write_benchmark(Path(tmp), items)["files"]
        frozen = json.loads((OUT / "manifest.json").read_text())["files"]
        for name in sorted(frozen):
            same = fresh.get(name) == frozen[name]
            print(f"  {name}: {'identical' if same else 'DIFFERENT'}")
        return 0 if fresh == frozen else 1
    manifest = write_benchmark(OUT, items)
    for name, h in manifest["files"].items():
        print(f"  {name}  sha256 {h}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
