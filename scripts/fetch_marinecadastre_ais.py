"""Fetch one month of MarineCadastre AIS GeoParquet, US Gulf, crude tankers only.

Pulls daily broadcast files from the public Azure blob container, then
filters to (a) tanker AIS class (VesselType ∈ [80, 89]) and (b) the US
Gulf bounding box, using DuckDB with predicate pushdown so we never
materialise the full ~10 GB/month dataset in memory.

Source: https://marinecadastre.gov/ais/
License: CC0 1.0 (public domain).

Usage:
    python scripts/fetch_marinecadastre_ais.py --year 2024 --month 1
    python scripts/fetch_marinecadastre_ais.py --year 2024 --month 1 --force
"""

from __future__ import annotations

import argparse
import calendar
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw" / "marinecadastre_ais"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"

# Azure blob root for daily broadcast points (verified via marinecadastre.gov,
# April 2026). Pattern is `ais{YYYY}/AIS_{YYYY}_{MM}_{DD}.parquet`.
BLOB_ROOT = "https://ocmgeodatastor1.blob.core.windows.net/marinecadastre"

# US Gulf — covers LOOP, Corpus Christi, Houston Ship Channel, Beaumont/Port Arthur.
USG_BBOX = {"lon_min": -97.5, "lon_max": -82.0, "lat_min": 24.0, "lat_max": 31.0}

LICENSE = "CC0 1.0 (public domain)"


def daily_url(year: int, month: int, day: int) -> str:
    return f"{BLOB_ROOT}/ais{year}/AIS_{year}_{month:02d}_{day:02d}.parquet"


def fetch_month(year: int, month: int, force: bool = False) -> list[Path]:
    """Download every day of `year-month`. Skips files already on disk."""
    import httpx

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    days_in_month = calendar.monthrange(year, month)[1]
    paths: list[Path] = []

    for day in range(1, days_in_month + 1):
        url = daily_url(year, month, day)
        out = RAW_DIR / f"AIS_{year}_{month:02d}_{day:02d}.parquet"
        if out.exists() and not force:
            print(f"[skip] {out.name} already on disk")
            paths.append(out)
            continue

        print(f"[fetch] {url}")
        try:
            with httpx.stream("GET", url, follow_redirects=True, timeout=600.0) as r:
                r.raise_for_status()
                with out.open("wb") as f:
                    for chunk in r.iter_bytes(chunk_size=1024 * 1024):
                        f.write(chunk)
            print(f"[ok]    {out.name}  ({out.stat().st_size / 1e6:.1f} MB)")
            paths.append(out)
        except httpx.HTTPStatusError as e:
            # Some days are missing in the source. Don't fail the whole month.
            print(f"[warn] {out.name} returned {e.response.status_code}; skipping")

    return paths


def filter_to_us_gulf_tankers(year: int, month: int) -> Path:
    """Use DuckDB to scan all daily parquets and emit a filtered single file."""
    import duckdb

    out = PROCESSED_DIR / f"ais_usg_{year}_{month:02d}.parquet"
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    pattern = str(RAW_DIR / f"AIS_{year}_{month:02d}_*.parquet")
    print(f"[duck]  scanning {pattern}")

    con = duckdb.connect()
    con.execute("INSTALL spatial; LOAD spatial;")  # if needed; not for filter
    n_rows = con.execute(
        f"""
        COPY (
            SELECT *
            FROM read_parquet('{pattern}')
            WHERE VesselType BETWEEN 80 AND 89
              AND LON BETWEEN {USG_BBOX["lon_min"]} AND {USG_BBOX["lon_max"]}
              AND LAT BETWEEN {USG_BBOX["lat_min"]} AND {USG_BBOX["lat_max"]}
        )
        TO '{out}'
        (FORMAT PARQUET, COMPRESSION ZSTD)
        """
    ).fetchone()
    print(f"[write] {out}  ({out.stat().st_size / 1e6:.1f} MB)")
    if n_rows is not None:
        print(f"[rows]  {n_rows[0]:,}")
    return out


def write_meta(year: int, month: int, day_paths: list[Path]) -> None:
    meta = {
        "source": "MarineCadastre.gov AIS GeoParquet",
        "month": f"{year}-{month:02d}",
        "blob_root": BLOB_ROOT,
        "fetched_at": datetime.now(UTC).isoformat(),
        "license": LICENSE,
        "filter": {"vessel_type": [80, 89], "bbox": USG_BBOX},
        "raw_files": len(day_paths),
        "raw_bytes": sum(p.stat().st_size for p in day_paths),
    }
    out = PROCESSED_DIR / f"ais_usg_{year}_{month:02d}.meta.json"
    out.write_text(json.dumps(meta, indent=2))
    print(f"[meta]  {out}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--year", type=int, required=True)
    ap.add_argument("--month", type=int, required=True, choices=range(1, 13))
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()

    paths = fetch_month(args.year, args.month, force=args.force)
    if not paths:
        print("[error] no daily files downloaded — aborting", file=sys.stderr)
        return 1
    filter_to_us_gulf_tankers(args.year, args.month)
    write_meta(args.year, args.month, paths)
    return 0


if __name__ == "__main__":
    sys.exit(main())
