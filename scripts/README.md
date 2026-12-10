# scripts/

One-shot data-fetch scripts. Each script:

- Downloads raw artefacts from a single public source
- Writes the raw bytes (compressed where possible) to `data/raw/<source>/`
- Optionally writes a normalised parquet to `data/processed/`
- Writes a sidecar `data/processed/<source>.meta.json` recording fetch URL,
  timestamp, source response headers, and license string

Idempotent: re-running checks file mtime against a per-script freshness
threshold and skips if recent. Pass `--force` to re-fetch.

## Available scripts

| Script | What it pulls | Run frequency | Approx runtime |
|---|---|---|---|
| `fetch_wpi.py` | NGA World Port Index shapefile | Quarterly | ~10s |
| `fetch_marinecadastre_ais.py` | Monthly US AIS GeoParquet, filtered to crude tankers in US Gulf | Monthly | ~5-15 min/month depending on bandwidth |
| `fetch_eia_exports.py` | EIA crude exports by destination, monthly | Monthly | ~30s |

## Maintenance

`freeze_constraints.py` rewrites `requirements/constraints.txt` (the pinned
versions CI installs) from the current `.venv`. Run it only after a deliberate
upgrade, then run the full test suite before committing.

## Adding a new source

1. Add a section to `docs/data_sources.md` documenting the URL, license, schema.
2. Create `scripts/fetch_<source>.py` with the standard `argparse` interface
   (`--out-dir`, `--force`).
3. Write a `meta.json` sidecar at the end with `fetched_at`, `source_url`,
   `license`, and any source-supplied `Last-Modified` / `ETag`.

## Environment

API keys live in `.env` (gitignored). Scripts that need a key read it from
the environment and fail fast with a clear message if missing.

```bash
# .env (gitignored)
EIA_API_KEY=...
COMTRADE_TOKEN=...
```

`.env.example` (committed) lists which keys exist without their values.
