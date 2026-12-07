# Data sources

> **Status:** v1 audit, verified live April 2026. Pre-Week-2 — fetch scripts are stubs in `scripts/`. Schemas confirmed against [`src/crude_fleet_scheduler/domain/`](../src/crude_fleet_scheduler/domain/) and may flex as ingestion exposes the real shape of each source.

The goal of this document is to make the data layer reproducible. Anyone cloning the repo should be able to rebuild every input dataset from scratch using only the URLs and license terms listed here, with no proprietary access.

## Stack at a glance

| # | Source | Maps to | Access | Format | Size | License |
|---|---|---|---|---|---|---|
| 1 | [MarineCadastre AIS](#1-marinecadastre-ais-geoparquet) | `AISRecord` | Free, public domain | GeoParquet | ~10 GB/month US-wide | CC0 1.0 |
| 2 | [NGA World Port Index](#2-nga-world-port-index-wpi) | `Port` | Free, public domain | Shapefile / CSV / GeoJSON | ~3,700 ports, ~5 MB | US Gov work |
| 3 | [EIA Open Data](#3-eia-open-data--petroleum-exports) | `Cargo` (synth) | Free + API key | JSON | <100 MB total | Public domain |
| 4 | [searoute](#4-searoute-python) | distance(`load_port`, `discharge_port`) | Free (PyPI) | Python pkg | ~5 MB pkg | Apache-2.0 |
| 5 | [Equasis](#5-equasis-vessel-particulars) | `Vessel` (manual) | Free reg, manual only | HTML | ≤300 vessels | ToS forbids bulk |
| 6 | [IMO GISIS](#6-imo-gisis-vessel-registry) | `Vessel` (registry) | Free reg | HTML | ~60k tankers | research-OK |
| 7 | Baltic BDTI/BCTI | freight rate | Paid (£8k+/yr) | feed | — | restricted |
| 7' | [BDTI scraped proxy](#7-baltic-exchange-bdti--bcti-paid-with-free-proxies) | freight rate (proxy) | Free scrape | HTML | <1 MB | research-only |
| 8 | Worldscale | flat rate per route | Paid (~£2k/yr) | book + web | — | restricted |
| 8' | [Self-built Worldscale-equivalent](#8-worldscale-paid-with-build-your-own-alternative) | flat rate | Free, computed | derived | — | n/a |
| 9 | [Bunker Index / MABUX](#9-bunker-prices) | bunker $/MT | Free tier | API/HTML | <10 MB | terms-of-use |
| 10 | [UN Comtrade](#10-un-comtrade--bilateral-trade-flows) | trade-flow validation | Free + token | JSON | <100 MB | UN open |
| 11 | [ERA5 / Open-Meteo](#11-era5--open-meteo-weather) | speed adjustment | Free + reg | NetCDF / JSON | varies | Copernicus |
| 12 | [OSM port geometry](#12-openstreetmap-port-geometry) | `Port` enrichment | Free (Overpass) | GeoJSON | <50 MB | ODbL |

**Recommended v1 stack:** sources 1, 2, 3, 4, 7' (scraped BDTI proxy), 8' (self-built Worldscale-equivalent), 9 (free tier). Sources 5, 6, 10, 11, 12 are *enrichment* — folded in if and when they earn their integration cost.

---

## Primary sources

### 1. MarineCadastre AIS GeoParquet

US Coast Guard AIS broadcasts in US waters, hosted by NOAA / BOEM, redistributed as analysis-ready GeoParquet.

- **Landing:** <https://marinecadastre.gov/ais/>
- **Index repo:** <https://github.com/ocm-marinecadastre/ais-vessel-traffic>
- **Daily broadcast points (2024+):** `https://ocmgeodatastor1.blob.core.windows.net/marinecadastre/ais2024/`
- **Monthly vessel tracks:** `https://ocmgeodatastor1.blob.core.windows.net/marinecadastre/aistrack/`
- **Format:** GeoParquet. Validated with GeoPandas, DuckDB (`spatial` extension), Arrow.
- **Naming:** `AIS_YYYY_MM_DD.parquet` (broadcast points), `vessel_tracks_YYYY_MM.parquet` (track-level).
- **Schema (broadcast):** `MMSI int64`, `BaseDateTime timestamp`, `LAT float64`, `LON float64`, `SOG float32`, `COG float32`, `Heading float32`, `VesselName string`, `IMO string`, `CallSign string`, `VesselType int32`, `Status int32`, `Length`/`Width`/`Draft float32`, `Cargo int32`, `TransceiverClass string`, `geometry POINT`.
- **Maps to:** [`AISRecord`](../src/crude_fleet_scheduler/domain/ais.py). The `Status` column maps directly to our `NavStatus` enum (with the lenient coercion); `Draft` → `draught_m`; `BaseDateTime` → `timestamp` (must be UTC-stamped on read).
- **Filter for crude tankers in the US Gulf:**
  - `VesselType` between 80 and 89 (oil tanker AIS class)
  - Bounding box `LON ∈ [-97.5, -82]`, `LAT ∈ [24, 31]` covers LOOP, Corpus Christi, Houston Ship Channel, Beaumont/Port Arthur — the four crude-export hubs.
- **Size at scale:** Daily files are 200-600 MB compressed; one month US-wide is ~10 GB; full year is ~120 GB and several billion rows. **Do not load into memory.** Use DuckDB with predicate pushdown: filter on `VesselType` and bounding box at scan time, materialise only the result.
- **License:** CC0 1.0 (public domain). NOAA / BOEM Marine Cadastre attribution is courtesy.
- **Cadence:** Monthly drops with ~30-60 day lag.

### 2. NGA World Port Index (WPI)

Pub. 150 — global port directory maintained by the US National Geospatial-Intelligence Agency. Source of port coordinates and depths.

- **Portal:** <https://msi.nga.mil/Publications/WPI>
- **Direct shapefile (verified working):** [`https://msi.nga.mil/api/publications/download?key=16694622/SFH00000/WPI_Shapefile.zip`](https://msi.nga.mil/api/publications/download?key=16694622/SFH00000/WPI_Shapefile.zip)
- **Field reference:** [WPI Explanation of Data Fields](https://msi.nga.mil/api/publications/download?key=16920959/SFH00000/WPI_Explanation_of_Data_Fields.pdf&type=view)
- **Format:** Shapefile, CSV, GeoJSON, GeoPackage, KMZ — pick one from the WPI viewer. Geopandas reads any of these.
- **Maps to:** [`Port`](../src/crude_fleet_scheduler/domain/port.py).
  - `PORT_NAME` → `name`
  - `LATITUDE`, `LONGITUDE` → `latitude`, `longitude`
  - **`OIL_DEPTH` (preferred for crude terminals) or `CHAN_DEPTH` (channel) → `max_draft_m`** — but note the encoding caveat below.
  - WPI does **not** carry UN/LOCODEs. We resolve `locode` via a side-table (UN/LOCODE official CSV — small, free) joined on `PORT_NAME` + `COUNTRY`.
  - Region tag (`USG`/`NWE`/...) is computed from the country code at load time.
- **Critical schema detail (verified by live fetch April 2026):** all depth and size fields (`CHAN_DEPTH`, `OIL_DEPTH`, `CARGODEPTH`, `ANCH_DEPTH`, `MAX_VESSEL`) are **letter codes**, not numeric depths in metres. The encoding is documented in the [WPI Field Reference PDF](https://msi.nga.mil/api/publications/download?key=16920959/SFH00000/WPI_Explanation_of_Data_Fields.pdf&type=view) — typically `a` is the deepest bucket (>76 ft / ~23 m, suitable for fully-laden VLCCs) and lower letters are progressively shallower. Spot check matches: LOOP=`A`, Houston=`J`, Beaumont=`L`. The data layer must decode these to numeric `max_draft_m` via a code→range table; we use the **upper bound** of each range (conservative — over-states draft tolerance, but matches how port authorities advertise capacity).
- **Size:** 3,630 ports worldwide (verified April 2026), full ZIP ~1.1 MB extracted to a 269 KB parquet. Tiny — ship the processed file in a fixture.
- **License:** US Government work, public domain (17 USC §105).
- **Cadence:** Continuously updated since the 2020 modernisation; the 2019 PDF "edition" is no longer canonical.

### 3. EIA Open Data — petroleum exports

US Energy Information Administration. Source of historical US crude oil exports by destination country, used to seed synthetic cargoes that match real trade-flow shapes.

- **Portal:** <https://www.eia.gov/opendata/> (free API key on registration; emailed instantly)
- **API base:** `https://api.eia.gov/v2/`
- **Crude exports browser:** <https://www.eia.gov/opendata/browser/petroleum/move/expc>
- **Endpoint:** `https://api.eia.gov/v2/petroleum/move/expc/data?api_key=...&facets[destination][]=...`
- **Format:** JSON (default) or XML.
- **Pagination:** 5,000 rows max per JSON response — paginate via `offset`. Practical safe rate ~5 req/s.
- **Maps to:** seeds the synthetic `Cargo` generator. We do not store EIA data as `Cargo` directly — we sample (load_region, discharge_country, monthly volume) tuples from EIA and synthesise individual parcels at standard sizes (Suezmax ≈ 1M bbl, VLCC ≈ 2M bbl).
- **License:** US Government work — public domain. Attribution courtesy.
- **Cadence:** Monthly, ~6-8 week lag.
- **Cross-check view:** <https://www.eia.gov/dnav/pet/pet_move_expc_a_ep00_eex_mbbl_m.htm>

### 4. searoute (Python)

Sea-distance calculator with canal routing.

- **Package:** `searoute` on PyPI — <https://pypi.org/project/searoute/>
- **Latest:** v1.5.0 (March 2026). Maintainer: Gent Halili. License: Apache-2.0.
- **Canals:** Suez, Panama, Bosphorus, Bab-el-Mandeb, Gibraltar, Hormuz, Malacca, Sunda, Cape (South Africa), Northwest Passage (default forbidden).
- **Usage:** `searoute.searoute([lon1, lat1], [lon2, lat2])` → GeoJSON LineString + total distance in nautical miles.
- **Caveat from upstream:** "Not for routing purposes" — meaning, do not use the linestring for actual navigation. Distance estimates are sufficient for MILP transit-time computation; expect ±3-8% error vs. AIS-derived voyage actuals.
- **Calls per route:** ~10ms warm — fast enough to compute the full all-pairs port distance matrix at model build time, then memoise.

---

## Vessel particulars

### 5. Equasis — vessel particulars

Free public registry of ship particulars maintained by a consortium of maritime authorities.

- **URL:** <https://www.equasis.org/>
- **Conditions of registration:** <https://www.equasis.org/EquasisWeb/public/ConditionsRegistration?fs=HomePage>
- **Access:** Free user registration. **No API.** Web UI only.
- **Fields per vessel:** Name, IMO, flag, callsign, MMSI, GT, DWT, year built, ship type, status, registered owner, ISM manager, ship manager, P&I club, classification society, partial location history, inspection records.
- **Important constraint:** the conditions of registration **explicitly prohibit bulk download** "to be used in another system." Equasis can permanently block accounts on suspicion of bulk usage.
- **How we use it:** **manually**, for ~30-100 named vessels, to populate the per-vessel fields in the `vessels.csv` fixture. Not a programmatic feed. For automated registry data, see GISIS below.

### 6. IMO GISIS — vessel registry

Global Integrated Shipping Information System, run by the International Maritime Organization.

- **URL:** <https://gisis.imo.org/Public/>
- **Access:** Free registration. HTML interface, no public API. Modest scraping for research is tolerated; bulk extraction is not.
- **Useful modules:** `Ships`, `Companies`, `Casualties & Incidents`, `Marine Casualty Records`.
- **How we use it:** complement Equasis lookups for vessels not yet in our fixture.

---

## Freight rate references

### 7. Baltic Exchange BDTI / BCTI (paid; with free proxies)

Baltic Dirty Tanker Index (dirty cargoes — crude) and Baltic Clean Tanker Index (clean — products). Daily composite indices over 17 dirty + 11 clean routes.

- **Official:** <https://www.balticexchange.com/en/data-services/market-information0/tankers-services.html>
- **Cost:** Institutional licence — typically £8k-£25k/year depending on use case. Not feasible for a research portfolio.

**Free proxies, ranked by quality:**

1. **Investing.com BDTI** — <https://www.investing.com/indices/baltic-dirty-tanker> — daily close, multi-year history. Personal/research use only per their ToS.
2. **StockQ.org BDTI / BCTI** — <https://en.stockq.org/index/BDTI.php>, [BCTI](https://en.stockq.org/index/BCTI.php) — simple HTML, easy to parse.
3. **MacroMicro free charts** — <https://en.macromicro.me/series/3659/baltic-dirty-tanker-index> — recent series free; deep history paywalled.
4. **Hellenic Shipping News** — weekly editorial summaries quoting BDTI/BCTI levels.

We use Investing.com as the primary source, falling back to StockQ.org if blocked. Daily close only — sufficient resolution for a 45-day MILP horizon.

### 8. Worldscale (paid; with build-your-own alternative)

The annual New Worldwide Tanker Nominal Freight Scale. Each route gets a flat rate ($/tonne) that is recomputed every January from a *standard ship* (75 kt DWT, 14.5 kn, fixed port time) and standard bunker assumption. Spot fixtures are then quoted as "WS X" — X% of the flat rate.

- **URL:** <https://www.worldscale.co.uk/>
- **Cost:** Annual web licence ~£1,500-£3,500. Public pricing not posted.
- **2025+ note:** flat rates exclude EU ETS costs ([Argus](https://www.argusmedia.com/en/news-and-insights/latest-market-news/2486627-worldscale-to-exclude-ets-costs-from-flat-rates), [Baltic Circular 39/24](https://www.balticexchange.com/en/data-services/Circulars/market-announcements-/category-a/2024/circular--39-24-announcement--update---flat-rate-excluding-carbo.html)).

**Build-your-own equivalent.** The methodology is openly documented:

```
flat_rate_$/tonne = (
    daily_hire * (sea_days + port_days)
  + bunker_price * fuel_consumption_at_14.5kn * sea_days
  + port_costs_in + port_costs_out
) / cargo_size_tonnes
```

with `sea_days = searoute_distance_nm / (14.5 * 24)`. Reproduces published flat rates within ~5-10%. Inputs we already have (or will have): distance from `searoute`, bunker prices from #9, port costs from a small public-tariff side-table, cargo size from `Vessel.dwt_tonnes`. Standard hire is a scenario parameter.

This is the v1 path. Real Worldscale is a stretch goal.

---

## Bunker prices

### 9. Bunker prices

Daily VLSFO (Very Low Sulphur Fuel Oil — the post-IMO-2020 standard) prices in major ports. Critical input for the speed-fuel objective term.

- **Ship & Bunker** (most-cited source) — <https://shipandbunker.com/prices>. ToS prohibits programmatic scraping; manual lookup only.

**Free programmatic alternatives:**

1. **Bunker Index** — <https://www.bunkerindex.com/>. Daily VLSFO/HSFO/MGO across ~150 ports. [Documented API](https://www.bunkerindex.com/about/prices-we-publish.php) with paid full feed; free tier covers limited ports.
2. **MABUX** — <https://www.mabux.com/>. 400+ ports, web view free, API paid.
3. **OilPriceAPI maritime** — <https://www.oilpriceapi.com/solutions/maritime-bunker-fuel>. Free tier ~100 req/day.
4. **Hellenic Shipping News daily report** — <https://www.hellenicshippingnews.com/category/report-analysis/daily-bunker-report/>. Narrative + table; attribution required.
5. **IMO DCS / EU MRV** — annual aggregated *consumption* per ship (not daily prices), but useful for back-calibrating fuel-curve coefficients on real fleet data.

We use Bunker Index free tier for the four ports that matter (Houston, Rotterdam, Singapore, Fujairah) and back-fill missing days by linear interpolation on EIA bunker price benchmarks.

---

## Enrichment / context

These are not in the v1 critical path but are folded in as the model matures.

### 10. UN Comtrade — bilateral trade flows

Crude oil bilateral trade volumes by reporter / partner / month — used to validate that synthesised cargo trade lanes match actual physical flows.

- **Portal:** <https://comtradeplus.un.org/>
- **Developer:** <https://comtradedeveloper.un.org/>
- **Access:** Free with token (registration required).
- **Limits:** 500 calls/day, up to 100,000 records per call.
- **Filter:** HS code 2709 (crude petroleum), monthly, reporter = USA, partner = each destination country.
- **Cadence:** Monthly, ~2-6 month lag.

### 11. ERA5 / Open-Meteo — weather

For voyage-time correction. v1 uses nominal sailing times; v2 may add a wind/wave adjustment factor on transit speed.

- **ERA5 reanalysis** via [Copernicus CDS](https://cds.climate.copernicus.eu/) — free with registration; hourly, 1940-present, ~30 km grid; 10 m winds + significant wave height.
- **Open-Meteo Marine API** — <https://open-meteo.com/en/docs/marine-weather-api>. Free for non-commercial; easy JSON API; rate-limited.

### 12. OpenStreetMap port geometry

More granular berth- and terminal-level geometry than WPI's single-point-per-port representation. Useful for visualisation and for distinguishing a 30 m crude berth from a 12 m chemical berth at the same port.

- **Overpass API:** <https://overpass-turbo.eu/>
- **Tags:** `harbour=yes`, `landuse=industrial` + `industrial=port`, `man_made=pier`, `seamark:type=harbour`.
- **License:** Open Database License (ODbL) — attribution + share-alike.

---

## Recommended v1 starter stack

Concrete plan for Week 2 ingestion:

1. **Pull WPI shapefile** → load via `geopandas` → filter to oil-capable ports → resolve LOCODEs → write `data/processed/ports.parquet`. Should produce ~300-500 ports relevant to the trade lanes in scope. **Time:** 1 day.
2. **Pull one month of MarineCadastre AIS** (e.g. Jan 2024) for the US Gulf bounding box → DuckDB query → write `data/processed/ais_usg_2024_01.parquet`. **Time:** 1 day.
3. **Pull EIA monthly crude exports** → 24 months by destination country → write `data/processed/exports_eia.parquet` → seed the synthetic `Cargo` generator. **Time:** 0.5 day.
4. **Pull `searoute` distance matrix** for all (load_port, discharge_port) pairs in the active scope → cache as `data/processed/distances.parquet`. **Time:** 0.5 day.
5. **Build a tiny vessel fixture** of ~30 named VLCC/Suezmax (manual Equasis lookup) → `data/processed/vessels.parquet`. **Time:** 0.5 day.
6. **Scrape BDTI daily close** → `data/processed/bdti.parquet` (Jan 2024 onwards). **Time:** 0.5 day.
7. **Bunker Index pull** for Houston / Rotterdam / Singapore / Fujairah → `data/processed/bunker_prices.parquet`. **Time:** 0.5 day.

Total Week 2 budget: ~5 days. Aligns with the project plan.

## Cadence and reproducibility

Every fetch produces a parquet under `data/processed/`. The fetch scripts in `scripts/` are idempotent — re-running re-downloads only stale data based on file mtime + a per-source freshness threshold. Source URLs and fetch dates are written to a sidecar `data/processed/<dataset>.meta.json` for provenance.

## License compatibility

The strict-free stack (sources 1, 2, 3, 4, 9 free tier, 10, 11) is all public domain or compatible permissive — redistributable in the repo if file sizes permit. Sources with research-only / non-redistributable terms (Investing.com BDTI scrape, OSM-ODbL) are fetched at runtime and **not committed**; only the fetch scripts and the derived processed files (which are transformed enough not to constitute redistribution of the original) live in the repo.
