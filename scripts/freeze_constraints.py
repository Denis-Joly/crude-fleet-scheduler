"""Rewrite requirements/constraints.txt from the current environment, keeping its header.

Run with the project's interpreter after a deliberate upgrade, then the full test suite:

    .venv/bin/python scripts/freeze_constraints.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parent.parent / "requirements" / "constraints.txt"


def main() -> None:
    lines = PATH.read_text().splitlines()
    header = [
        line for line in lines[: next(i for i, x in enumerate(lines) if not x.startswith("#"))]
    ]
    frozen = subprocess.run(
        [sys.executable, "-m", "pip", "freeze", "--exclude-editable"],
        check=True, capture_output=True, text=True,
    ).stdout.splitlines()  # fmt: skip
    pins = sorted((x for x in frozen if x and not x.startswith("#")), key=str.lower)
    bad = [x for x in pins if "==" not in x or " @ " in x]
    if bad:
        raise SystemExit(f"not plain version pins, fix the environment first: {bad}")
    PATH.write_text("\n".join(header + pins) + "\n")
    print(f"wrote {len(pins)} pins to {PATH}")


if __name__ == "__main__":
    main()
