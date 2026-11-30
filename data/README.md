# Data

Raw datasets are **not** stored in this repository. Several sources are public, but files can be large, licensed, or updated frequently. Do not commit API keys, credentials, or restricted extracts.

## Planned sources (from Milestone 0)

| Dataset | Provider | Access | Geographic grain | Notes |
| --- | --- | --- | --- | --- |
| State EV registration data | Atlas EV Hub / Colorado Energy Office | Public CSV, ODbL | ZIP code | Registration ZIP is a proxy for where vehicles are driven or charged. Filter historical snapshots. [Download page](https://www.atlasevhub.com/market-data/state-ev-registration-data/) |
| Alternative Fueling Station Locator | U.S. DOE AFDC | Public download / API | Station coordinates; ZIP | Update cadence varies; listed stations may not be operational; no utilization. [Data download](https://afdc.energy.gov/data_download) |
| EValuateCO charging usage | Atlas Public Policy / Colorado Energy Office | Public dashboard; some exports may require request | Selected funded stations | Covers a subset of Colorado stations (selection bias). Use as supplementary validation. [EValuateCO](https://atlaspolicy.com/evaluateco/) |
| Map of alternative fuels and EV charging | Colorado Information Marketplace | Public open-data portal | Station-level | May overlap AFDC; check duplicates. [Portal](https://data.colorado.gov/Energy/Map-of-Alternative-Fuels-and-Electric-Vehicle-Char/fwyp-a5y7) |

## Added after Milestone 0 (resolved)

| Dataset | Provider | Why added | Status |
| --- | --- | --- | --- |
| American Community Survey 5-year estimates | U.S. Census Bureau | Milestone 0 questions require income and housing context that were not in the original data table | **Resolved.** Milestone 2 uses ACS 2024 5-year tables B01003, B19013, B25003 via `src/fetch_acs.py`; Milestone 3 adds B25070 (renter cost burden) and 2020 DHC P2 (urban/rural) via `src/fetch_urban_affordability.py`. See the acquisition table below and `docs/provenance.csv`. [ACS 5-year](https://www.census.gov/data/developers/data-sets/acs-5year.html) |

## Acquisition for Milestone 2

Raw files go in `data/raw/` (gitignored). Place them with these names (the pipeline and the notebook pick them up by glob):

| File | Source | How to obtain |
| --- | --- | --- |
| `CO_EV_Registrations_*.csv` | Atlas EV Hub / Colorado Energy Office | Download the **Colorado** CSV from the [state EV registration data page](https://www.atlasevhub.com/market-data/state-ev-registration-data/). Keep the full file with all historical snapshots so the latest-snapshot flag can be applied reproducibly. |
| `alt_fuel_stations*.csv` | U.S. DOE AFDC | Download from [afdc.energy.gov/data_download](https://afdc.energy.gov/data_download) with filters **Electric / Public / Existing / Colorado**. |
| `acs_zcta_2024.csv` | U.S. Census Bureau | Copy `.env.example` to `.env` and set `CENSUS_API_KEY=your_key`, then run `python src/fetch_acs.py` (python-dotenv auto-loads the key from `.env`; an exported `CENSUS_API_KEY` env var still works and takes precedence). Pulls **national** ZCTAs (not Colorado-only) so the ZIP/ZCTA code match can be audited. Free key: https://api.census.gov/data/key_signup.html |
| `dhc_p2_zcta_2020.csv` and `acs_b25070_zcta_2024.csv` | U.S. Census Bureau | **Milestone 3 supporting analysis.** With `CENSUS_API_KEY` set in `.env`, run `python src/fetch_urban_affordability.py`. It fetches both tables - 2020 DHC P2 (urban/rural population) from `https://api.census.gov/data/2020/dec/dhc` and ACS 2024 5-year B25070 (renter cost burden) from `https://api.census.gov/data/2024/acs/acs5` - at national ZCTA geography, and writes a provenance record to `data/raw/urban_affordability_provenance.json`. The key is never printed or committed; if a fetch fails the script raises rather than writing placeholder data. |

## Acquisition for H3 site selection Phase 1
Run `python src/fetch_site_selection_sources.py` from the repository root. It writes to `data/raw/geo/` (gitignored, about 750 MB) and records URLs, byte sizes, SHA-256, server Last-Modified dates, and retrieval times in `data/raw/geo/site_selection_sources.json`. Existing files are verified by size and not re-downloaded unless you pass `--force`. Use `--skip-api` to fetch only the TIGER/Line files, which need no key.
| File | Source | Notes |
| --- | --- | --- |
| `tl_2020_us_zcta520.zip` | [TIGER/Line 2020 ZCTA5](https://www2.census.gov/geo/tiger/TIGER2020/ZCTA520/) | National ZCTA polygons, EPSG:4269, ~528 MB. Read within the Colorado bounding box. |
| `tl_2020_08_tabblock20.zip` | [TIGER/Line 2020 TABBLOCK20](https://www2.census.gov/geo/tiger/TIGER2020/TABBLOCK20/) | Colorado 2020 blocks with `POP20` / `HOUSING20`, ~219 MB. |
| `pl_2020_block_co.csv` | [2020 PL 94-171 API](https://api.census.gov/data/2020/dec/pl) | Block-level `P1_001N`, `H1_001N`, `H1_002N` (occupied), `H1_003N` for all 64 counties. Needs `CENSUS_API_KEY` in `.env`; the key is never printed or written. |
| `dhc_2020_zcta_housing.csv` | [2020 DHC API](https://api.census.gov/data/2020/dec/dhc) | ZCTA-level `P1_001N`, `H1_001N`, `H3_001N`-`H3_003N`, used to cross-check block sums. In DHC, occupancy is table H3. |
| `tl_2020_us_county.zip` | [TIGER/Line 2020 COUNTY](https://www2.census.gov/geo/tiger/TIGER2020/COUNTY/) | National 2020 county polygons (~81 MB). Boulder County (08013) and Denver County (08031) are the study areas for the Preliminary H3 Screening Rank. |
| `tl_2020_08_place.zip` | [TIGER/Line 2020 PLACE](https://www2.census.gov/geo/tiger/TIGER2020/PLACE/) | Colorado 2020 places, used as a 2020-vintage cross-check for municipal boundaries (~2.7 MB). |
| `dola_municipalities.geojson` | [DOLA Municipalities (Boundaries Dissolved)](https://geodata.colorado.gov/datasets/5649cd197e1f485595d20929487cf82f_0) | Current municipal boundaries (State of Colorado DOLA), used only for municipality names as context, snapshotted from a live ArcGIS service (274 features, ~9.7 MB). Refreshed only with `--force`; the SHA-256 and the service's last-edit time are recorded. |
The pilot pipeline (`python src/site_selection_pilot.py`) reads these files, the frozen AFDC snapshot `data/raw/alt_fuel_stations*.csv` (read-only, never replaced), and the frozen `data/processed/need_ranking.csv`. Its outputs go to `data/processed/site_selection/`. Large derived layers go to `data/interim/` (gitignored).
### Acquisition checklist (Milestone 2)

- [x] Record the exact snapshot date for Atlas Colorado EV registrations - **latest DMV snapshot 2026-07-07** (file stacks monthly snapshots back to 2010; only the latest flag is kept).
- [x] Filter AFDC stations to Colorado and document charger-type / access-type fields - **State = CO, Fuel Type Code = ELEC, Access Code = PUBLIC, Status Code = E (existing)**, deduplicated by station `ID`.
- [x] Choose a common geography and document the join rules - **5-digit USPS ZIP matched to Census ZCTA code (proxy, not point-in-polygon)**; EV and station ZIPs form the union key, ACS joined left, unmatched codes preserved, absent rows not treated as zeros. See `docs/limitations.md`.
- [ ] Decide whether EValuateCO can be exported at station level for this project.
- [ ] Compare Colorado Information Marketplace records to AFDC and note overlap.
- [ ] If a dataset cannot be redistributed, keep only a small non-sensitive sample in `data/sample/`.

### Scope decision

The analysis counts **all vehicle classes** (215,105 EVs in the latest snapshot), summing `Vehicle Count` rather than counting rows. The light-duty subtotal (202,639) is reported in the notebook as a diagnostic only.

### Vehicle totals (latest snapshot, 2026-07-07)

| Metric | Value |
| --- | ---: |
| Atlas raw rows (all snapshots) | 5,970,397 |
| Latest-snapshot rows kept | 161,053 |
| Vehicles, all classes | 215,105 |
| AFDC open + public + electric CO stations | 2,910 |
| ACS national ZCTA rows | 33,772 |
| Analysis codes after join (union) | 1,161 |

## Sample folder

`data/sample/` is reserved for a tiny, non-sensitive excerpt **after** license and privacy review. Empty until that review is complete.
