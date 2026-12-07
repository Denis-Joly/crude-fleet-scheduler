"""Fetch EIA monthly US crude oil exports by destination country.

Source: https://www.eia.gov/opendata/
License: US Government work, public domain. Attribution courtesy.

Endpoint: /v2/petroleum/move/expc/data
The series is monthly, by destination country, in thousand barrels.

Usage:
    EIA_API_KEY=... python scripts/fetch_eia_exports.py
    python scripts/fetch_eia_exports.py --start 2022-01 --end 2026-03

Pagination: the API caps JSON responses at 5,000 rows; we page via offset.
Practical safe rate: ~5 req/s.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
PROCESSED_DIR = REPO_ROOT / "data" / "processed"

BASE_URL = "https://api.eia.gov/v2/petroleum/move/expc/data/"
PAGE_SIZE = 5000
LICENSE = "US Government work, public domain"


def fetch_all(api_key: str, start: str, end: str) -> list[dict]:
    """Page through the API and return the flat list of records."""
    import httpx
    from tenacity import retry, stop_after_attempt, wait_exponential

    @retry(stop=stop_after_attempt(4), wait=wait_exponential(min=1, max=30))
    def _page(offset: int) -> dict:
        params = {
            "api_key": api_key,
            "frequency": "monthly",
            "data[0]": "value",
            "start": start,
            "end": end,
            "offset": offset,
            "length": PAGE_SIZE,
            "sort[0][column]": "period",
            "sort[0][direction]": "asc",
        }
        with httpx.Client(timeout=60.0) as c:
            r = c.get(BASE_URL, params=params)
            r.raise_for_status()
            return r.json()

    records: list[dict] = []
    offset = 0
    while True:
        payload = _page(offset)
        page = payload.get("response", {}).get("data", [])
        if not page:
            break
        records.extend(page)
        print(f"[page]  offset={offset:>5}  +{len(page):>4}  total={len(records):,}")
        if len(page) < PAGE_SIZE:
            break
        offset += PAGE_SIZE
    return records


def write_outputs(records: list[dict], start: str, end: str) -> None:
    import polars as pl

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df = pl.DataFrame(records)
    out_pq = PROCESSED_DIR / "exports_eia.parquet"
    df.write_parquet(out_pq, compression="zstd")
    print(f"[write] {out_pq}  ({out_pq.stat().st_size / 1024:.0f} KB, {len(df)} rows)")

    meta = {
        "source": "EIA Open Data — petroleum exports (move/expc)",
        "url": BASE_URL,
        "fetched_at": datetime.now(UTC).isoformat(),
        "license": LICENSE,
        "range": {"start": start, "end": end},
        "rows": len(df),
    }
    (PROCESSED_DIR / "exports_eia.meta.json").write_text(json.dumps(meta, indent=2))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--start", default="2022-01", help="YYYY-MM (inclusive)")
    ap.add_argument("--end", default=None, help="YYYY-MM (inclusive). Default: current month.")
    args = ap.parse_args()

    api_key = os.environ.get("EIA_API_KEY")
    if not api_key:
        print(
            "EIA_API_KEY is not set. Register at https://www.eia.gov/opendata/ "
            "and put the key in .env.",
            file=sys.stderr,
        )
        return 2

    end = args.end or datetime.now(UTC).strftime("%Y-%m")
    records = fetch_all(api_key, args.start, end)
    if not records:
        print("[error] EIA returned zero rows — check filters", file=sys.stderr)
        return 1
    write_outputs(records, args.start, end)
    return 0


if __name__ == "__main__":
    sys.exit(main())
