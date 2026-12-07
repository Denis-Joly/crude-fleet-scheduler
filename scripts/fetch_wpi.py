"""Fetch NGA World Port Index shapefile.

The WPI is small (~5 MB), public domain, and rarely changes — quarterly
re-fetch is plenty. We download the shapefile ZIP, extract to ``data/raw/wpi/``,
and write a normalised parquet projection of the fields we actually use to
``data/processed/ports_wpi_raw.parquet``. The ``ports_wpi_raw`` parquet is
"raw" in the sense that it is *not yet* joined with UN/LOCODE — that join
happens in the data-loading layer.

Source: https://msi.nga.mil/Publications/WPI
License: US Government work, public domain (17 USC §105).

Usage:
    python scripts/fetch_wpi.py
    python scripts/fetch_wpi.py --force
"""

from __future__ import annotations

import argparse
import json
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
RAW_DIR = REPO_ROOT / "data" / "raw" / "wpi"
PROCESSED_DIR = REPO_ROOT / "data" / "processed"

WPI_ZIP_URL = (
    "https://msi.nga.mil/api/publications/download"
    "?key=16694622/SFH00000/WPI_Shapefile.zip"
)
WPI_LICENSE = "US Government work, public domain (17 USC §105)"
FRESHNESS_DAYS = 90


def _is_fresh(path: Path, days: int) -> bool:
    if not path.exists():
        return False
    age_days = (datetime.now(UTC).timestamp() - path.stat().st_mtime) / 86400
    return age_days < days


def fetch(force: bool = False) -> Path:
    import httpx  # imported lazily so `--help` works without deps

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = RAW_DIR / "WPI_Shapefile.zip"

    if not force and _is_fresh(zip_path, FRESHNESS_DAYS):
        print(f"[skip] {zip_path.name} is recent (<{FRESHNESS_DAYS} days)")
        return zip_path

    print(f"[fetch] {WPI_ZIP_URL}")
    with httpx.stream("GET", WPI_ZIP_URL, follow_redirects=True, timeout=120.0) as r:
        r.raise_for_status()
        with zip_path.open("wb") as f:
            for chunk in r.iter_bytes(chunk_size=64 * 1024):
                f.write(chunk)
    print(f"[ok]    {zip_path}  ({zip_path.stat().st_size / 1024:.0f} KB)")

    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(RAW_DIR)
    print(f"[ok]    extracted to {RAW_DIR}")

    return zip_path


def normalise() -> Path:
    """Project the columns we care about into a parquet for downstream use."""
    import geopandas as gpd

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    shp_candidates = list(RAW_DIR.glob("*.shp"))
    if not shp_candidates:
        raise FileNotFoundError(f"no .shp in {RAW_DIR}; did the fetch succeed?")
    gdf = gpd.read_file(shp_candidates[0])
    print(f"[load]  {shp_candidates[0].name}: {len(gdf)} rows, {len(gdf.columns)} cols")

    # The exact column names depend on the WPI release — keep this loose.
    # Week 2 work will tighten the projection once the schema is confirmed.
    keep_lowercased = {c.lower() for c in gdf.columns}
    print(f"[cols]  {sorted(keep_lowercased)}")

    out = PROCESSED_DIR / "ports_wpi_raw.parquet"
    gdf.to_parquet(out, index=False)
    print(f"[write] {out}  ({out.stat().st_size / 1024:.0f} KB)")
    return out


def write_meta(zip_path: Path) -> None:
    meta = {
        "source": "NGA World Port Index (WPI)",
        "url": WPI_ZIP_URL,
        "fetched_at": datetime.now(UTC).isoformat(),
        "license": WPI_LICENSE,
        "raw_size_bytes": zip_path.stat().st_size,
    }
    meta_path = PROCESSED_DIR / "ports_wpi_raw.meta.json"
    meta_path.write_text(json.dumps(meta, indent=2))
    print(f"[meta]  {meta_path}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--force", action="store_true", help="re-fetch even if recent")
    args = ap.parse_args()

    zip_path = fetch(force=args.force)
    normalise()
    write_meta(zip_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
