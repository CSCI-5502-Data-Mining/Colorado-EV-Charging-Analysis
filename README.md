# Colorado EV Charging Access & Adoption

CSCI 5502 Data Mining semester group project.

**Team:** Eddie Strand, Snehal Bhatnagar, Abdullah Bharde

**Repository:** https://github.com/CSCI-5502-Data-Mining/Colorado-EV-Charging-Analysis

**Website:** https://colorado-ev-charging-analysis.vercel.app

## Project goal

Identify the socioeconomic and geographic factors associated with EV adoption in Colorado and determine where additional public charging infrastructure could best balance demand and equity.

Approved Milestone 0 question: *What factors are associated with EV adoption in Colorado, and which areas appear underserved by the existing charging network?*

## Current research questions

1. How do income and housing characteristics (including affordability and renter share, as data allow) relate to EV adoption and public charger availability across Colorado? *(relationship / pattern)*
2. Which Colorado areas have high EV adoption relative to the number of available public charging ports? *(comparative)*
3. How does charging-port density differ between urban and rural areas of Colorado? *(comparative)*
4. Which Colorado areas show the greatest combination of expected charging demand and limited existing charging access? *(descriptive / identification)*

## Data-source references

- Atlas EV Hub / Colorado Energy Office - [State EV registration data](https://www.atlasevhub.com/market-data/state-ev-registration-data/)
- U.S. DOE Alternative Fuels Data Center - [Data downloads](https://afdc.energy.gov/data_download)
- Atlas Public Policy / Colorado Energy Office - [EValuateCO](https://atlaspolicy.com/evaluateco/)
- Colorado Information Marketplace - [Charging station map](https://data.colorado.gov/Energy/Map-of-Alternative-Fuels-and-Electric-Vehicle-Char/fwyp-a5y7)
- U.S. Census Bureau ACS 5-year estimates - added after Milestone 0 for income/housing context; tables used: `B01003_001E` (population), `B19013_001E` (median household income), `B25003_001E` (occupied households), `B25003_003E` (renter-occupied) - [ACS 5-year](https://www.census.gov/data/developers/data-sets/acs-5year.html)

The four sources above are the **original Milestone 2 source list**. The Milestone 3 supporting analysis (urban/rural + affordability) added two more official Census tables, fetched from the Census APIs on **2026-11-08** at national ZCTA geography (filtered to Colorado):

- U.S. Census Bureau **2020 Decennial DHC, Table P2 (urban/rural population)** - variables `P2_001N`/`P2_002N`/`P2_003N`; endpoint `https://api.census.gov/data/2020/dec/dhc`; 33,774 ZCTA rows (477 of 500 Colorado codes matched)
- U.S. Census Bureau **ACS 2024 5-year, Table B25070 (gross rent as % of household income)** - variables `B25070_001E` + `007E`–`010E` (with `011E` "not computed" excluded from the denominator); endpoint `https://api.census.gov/data/2024/acs/acs5`; 33,772 ZCTA rows (437 of 500 Colorado codes matched)

**Join limitation:** both match on the 5-digit ZCTA code (ZIP↔ZCTA proxy), and the vintages differ (2020 Census vs 2020–2024 ACS vs 2026 EV/station snapshots), so comparisons are descriptive. Full provenance in [`docs/provenance.csv`](docs/provenance.csv); raw-fetch record in `data/raw/urban_affordability_provenance.json`.

H3 site selection Phase 1 adds four official Census sources, retrieved **2026-11-29** (all public domain; SHA-256 and byte sizes in `docs/provenance.csv` and the QA report):

- **TIGER/Line 2020 ZCTA5 polygons**: `tl_2020_us_zcta520.zip` (national, 33,791 polygons)
- **TIGER/Line 2020 tabulation blocks, Colorado**: `tl_2020_08_tabblock20.zip` (140,345 blocks)
- **2020 PL 94-171 Redistricting Data, block level**: `P1_001N`, `H1_001N`, `H1_002N` (occupied housing units), `H1_003N`; endpoint `https://api.census.gov/data/2020/dec/pl`
- **2020 DHC, ZCTA level**: `P1_001N`, `H1_001N`, `H3_001N`-`H3_003N`, used to cross-check block sums; endpoint `https://api.census.gov/data/2020/dec/dhc`

Acquisition instructions: [`data/README.md`](data/README.md). Do not commit secrets, credentials, or restricted raw extracts.

## Reproduce the Milestone 2 analysis

Raw data files are **not** in the repository (large / licensed). Follow [`data/README.md`](data/README.md) to place them in `data/raw/`, then:

Run these from the repository root, one at a time:

```bash
# 1. Create and activate a repo-local virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows PowerShell: .venv\Scripts\Activate.ps1

# 2. Install pinned dependencies
pip install -r requirements.txt

# 3. Add your Census API key (free: https://api.census.gov/data/key_signup.html)
cp .env.example .env             # Windows PowerShell: copy .env.example .env
#    then edit .env and set CENSUS_API_KEY=your_key  (.env is git-ignored)

# 4. (optional) Fetch the national Census ACS ZCTA estimates.
#    python-dotenv auto-loads CENSUS_API_KEY from .env, so no manual export is needed.
#    Skip this if data/raw/acs_zcta_2024.csv is already present - the pipeline runs without it.
python src/fetch_acs.py
#    (An exported env var still works and overrides .env:
#     export CENSUS_API_KEY="YOUR_KEY"  / PowerShell: $env:CENSUS_API_KEY="YOUR_KEY")

# 5. Clean, join, and generate the processed dataset + five EDA charts
python src/prepare_and_eda.py

# 6. (optional) Run the offline cleaning-rule tests
python -m unittest discover -s tests   # or: pytest tests
```

View the results after step 5:
- Processed tables and reports are in `data/processed/` (open the `.csv`/`.json` files).
- The five EDA charts are PNGs in `figures/` - open `figures/01_ev_rate_distribution.png` through `figures/05_missingness.png`.

Outputs (regenerated, not committed as raw data):
- `data/processed/colorado_ev_zcta_clean.csv` - analysis-ready, one row per matched code
- `data/processed/{quality_report,eda_metrics}.json`, `join_audit.csv`, `outlier_review.csv`
- `figures/01_ev_rate_distribution.png` … `figures/05_missingness.png`

The narrative walkthrough (acquisition → cleaning → join → EDA, with inline charts and interpretations) is in [`notebooks/cleaning_and_preprocessing.ipynb`](notebooks/cleaning_and_preprocessing.ipynb). Documentation of provenance, the data dictionary, and limitations is in [`docs/`](docs/). All paths resolve relative to the repository root, so no machine-specific absolute paths are needed.

## Reproduce the Milestone 3 modeling & evaluation

Milestone 3 builds on the Milestone 2 output (`data/processed/colorado_ev_zcta_clean.csv`). After running the Milestone 2 pipeline above, run these from the repository root, one at a time (all use a fixed seed = 42, so results are deterministic):

```bash
# 0. (one-time) scikit-learn is pinned in requirements.txt; reinstall if needed
pip install -r requirements.txt

# 1. Build the Colorado modeling table: filter to CO (80/81), audit AFDC
#    station matching and recode verified zero supply, build features/target
#    and cohorts. Writes data/processed/modeling_colorado.csv + prep report.
python src/prepare_modeling.py

# 2. Regression: mean baseline + income-only baseline + Ridge + Random Forest.
#    Headline evaluation is NESTED ZIP3-grouped CV (unbiased); single-level
#    grouped CV and a random split are kept as labelled comparisons. Includes
#    training-only tuning and winsorization sensitivity. Writes
#    regression_metrics.json and figures 06-09.
python src/train_regression.py

# 2b. Bounded, seeded experiment harness: a predeclared search over feature
#     subsets, preprocessing strategies, and hyperparameters, each scored by the
#     same nested protocol, with MAE-first + equity/stability model selection
#     and a one-time held-out test evaluation of the selected model. Logs every
#     experiment (config, seed, git commit, nested + subgroup metrics,
#     selected/rejected) to results/. The held-out test set is untouched during
#     the search.
python src/experiment_harness.py

# 3. K-Means community clustering: k sweep (silhouette + elbow), bootstrap
#    stability, cluster profiles, and the candidate-underserved screen. Writes
#    cluster_assignments.csv, cluster_profiles.json, candidate_underserved_zctas.csv,
#    and figures 10-11.
python src/cluster_communities.py

# 3b. ZCTA charging-NEED ranking (planning track): access-only baseline vs a
#     demand + equity + access composite (demand = OBSERVED adoption, not the
#     model prediction). Reports 5 broad priority TIERS (exact ranks are
#     unstable), a 500->418 coverage audit of who cannot be ranked, an
#     access-score tie audit (zero-supply codes tie), weight sensitivity, rank +
#     tier stability, and a top-tier household-reach measure. Writes
#     need_ranking.csv, need_ranking_report.json, and figures 12-13.
python src/rank_need.py

# 3d. Supporting descriptive analysis (urban/rural + renter affordability).
#     Separate from the frozen models. First fetch two official Census tables
#     (needs a free CENSUS_API_KEY in .env; never printed/committed):
#       - 2020 DHC P2 urban/rural population, ACS 2024 B25070 renter cost burden
python src/fetch_urban_affordability.py
#     Then classify CO ZCTAs (urban-dominant/mixed/rural-dominant by Census 2020
#     urban share) and compare ports/1,000 hh (all/L2/DCFC) + renter cost
#     burden. Writes urban_rural_affordability.csv + report and figures 14-15.
python src/urban_rural_affordability.py
#     Redraw figures without refitting or a Census API key (reads the committed
#     processed outputs; text sizing for all figures lives in src/plot_style.py):
#       python src/train_regression.py --figures-only        # figures 06 and 09
#       python src/urban_rural_affordability.py --figures-only  # figures 14-15

# 3c. (optional) Pre-freeze diagnostics: reconcile the EDA correlation with the
#     regression R2, audit nested-CV selection bias, held-out test by ZIP3
#     group, and paired-fold comparison of the two Random Forests. Read-only;
#     writes data/processed/diagnostics_m3.json.
python src/diagnostics_m3.py

# 4. (optional) Offline checks for leakage guards, CO filter, supply recoding,
#    cohort logic, grouped-split holdout, nested-CV + selection-bias logic, the
#    fixed equity subgroups, and the need-ranking components
python -m unittest discover -s tests   # or: pytest tests
```

Milestone 3 outputs (regenerated, not committed as raw data):
- `data/processed/modeling_colorado.csv` - Colorado modeling table with cohorts and ZIP3 groups
- `data/processed/modeling_prep_report.json` - CO filter + supply-audit + cohort counts
- `data/processed/regression_metrics.json` - nested + single-level comparison, tuning, winsorization sensitivity, feature importance, subgroup errors
- `data/processed/cluster_assignments.csv`, `cluster_profiles.json`, `candidate_underserved_zctas.csv`
- `data/processed/need_ranking.csv`, `need_ranking_report.json` - ZCTA need ranking (both approaches), priority tiers, weights, sensitivity, scale-invariant percentile + tier stability, the 500→418 coverage audit, the access-tie audit, a tie-aware full-priority-group comparison, and household coverage of the top tier
- `data/processed/diagnostics_m3.json` - the four pre-freeze diagnostic checks
- `data/processed/urban_rural_affordability.csv`, `…_report.json` - supporting analysis: Census-2020 urban/rural classification, ports/1,000 hh (all/L2/DCFC) by class, and ACS B25070 renter cost burden (raw Census extracts are gitignored under `data/raw/`; provenance in `data/raw/urban_affordability_provenance.json`)
- `figures/14_urban_rural_ports.png`, `figures/15_renter_cost_burden.png`
- `results/experiments.csv`, `results/best_config.json`, `results/figures/*.png` - the experiment log, run summary (incl. the fully-nested procedure MAE), and harness figures (see [`results/README.md`](results/README.md))
- `figures/06_model_comparison.png` … `figures/13_need_ranking_equity.png`

The modeling scripts share `src/modeling_common.py` (repo-root paths, the Colorado working definition, the feature/target contract, the leakage guard, and the fixed equity-subgroup definitions). The fixed evaluation protocol - nested ZIP3-grouped CV, the held-out test split, metrics, subgroup scoring - lives in `src/experiment_eval.py` and is shared by both `train_regression.py` and `experiment_harness.py`, so no experiment can change the evaluation rules. The Models & Evaluation write-up is the `#models` section of `index.html` and [`docs/website_models_section.md`](docs/website_models_section.md).

**Milestone 3 - two objectives.** *Primary (planning):* which Colorado communities may benefit most from new public charging - answered by K-Means profiles + the ZCTA need ranking. *Supporting:* how socioeconomic factors relate to *existing* adoption - answered by regression, treated as demand evidence, not the objective.

**Design choices (short):** target `ev_per_1000_households`; predictors exclude `ev_count`/`bev_count`/`phev_count` (leakage); Colorado scoped by 80/81 prefix (working definition, ZIP ≠ ZCTA); no-AFDC-match codes recoded to *verified zero* supply after an audit, not treated as missing; `households ≥ 100` primary cohort with a training-only winsorized sensitivity run; held-out ZIP3 test set reserved first and scored once, then **nested** ZIP3-grouped CV (outer=5, inner=4) with all preprocessing/feature-selection/tuning inside folds. The **fully-nested procedure MAE (26.84)** - which also accounts for candidate selection - is the reported headline; the selected candidate's own nested MAE (26.25) and single-level grouped CV are kept only as labelled comparisons. The two Random Forests are statistically indistinguishable (paired-fold t p = 0.68), so the two-feature model is chosen on parsimony, not a proven edge. Model selection is MAE-first with geographic-consistency and equity-subgroup tie-breakers; the six equity subgroups (income, renter, zero-supply vs. infrastructure) are fixed. The **need ranking** keeps demand (observed, not predicted), access, and equity as separate percentile-normalized components with fixed, un-tuned weights; the equity-weighted ranking shifts the top set toward renter-heavy, lower-income communities. At Milestone 3, H3, roads, substations, and land use were future site-level work. Milestone 4 adds H3 cells and straight-line proximity to existing chargers (see the county screening rank below), plus a road-network robustness check (OSM drive distance and free-flow drive time) that recomputes only the access component and confirms the county priority groups largely hold (Spearman 0.93 Boulder, 0.95 Denver). The committed H3 score still uses straight-line distance. Substations, land use, charger usability, and observed utilization are still not included.

**Scope:** the analysis counts all vehicle classes (215,105 EVs in the 2026-07-07 snapshot), summing `Vehicle Count`. The light-duty subtotal (202,639) is reported as a diagnostic only.

## H3 site selection: Phase 1 pilot foundation

Phase 1 builds a reproducible geospatial base for later site-level work. The three-ZCTA pilot does **not** rank, score, or recommend sites (the county screening rank below is a separate, later step), and it leaves every frozen Milestone 3 metric, ranking, tier, and weight unchanged (the pipeline checks the SHA-256 of `need_ranking.csv`, `need_ranking_report.json`, and the AFDC snapshot before and after each run).

- **Pilot ZCTAs:** `80521` (Fort Collins), `80236` (southwest Denver), `80835` (Simla). `80840` (U.S. Air Force Academy) is processed only as a special-use QA case and is not treated as a suitable public charging location. Configured in [`config/site_selection_pilot.json`](config/site_selection_pilot.json).
- **H3:** h3-py 4.x (v4 API), resolution 9 by default (`--resolution 10` for detailed runs). Containment is **cell centre inside the ZCTA polygon** (`h3.h3shape_to_cells`), so each cell has exactly one source ZCTA. A many-to-many lookup records equal-area overlap with every ZCTA a cell touches.
- **CRS:** Census TIGER/Line polygons are EPSG:4269 (NAD83). They are converted to EPSG:4326 for H3 and GeoJSON; PROJ applies this as a no-op ballpark transform, and the true ~1-2 m datum offset is negligible at H3 res 9. Areas use EPSG:5070 (Conus Albers). Buffers and nearest-station search use EPSG:26913 (UTM 13N), and reported distances are WGS84 geodesic.
- **Stations:** the frozen AFDC 2026-10-15 snapshot (read-only), filtered with the Milestone 2 rules (CO / ELEC / PUBLIC / status E, deduplicated on `ID`). Coordinates, IDs, and port counts are validated, and co-located listings are flagged rather than dropped. Stations in neighbouring ZCTAs count toward access.
- **Census context:** 2020 blocks with PL 94-171 `P1_001N`, `H1_001N`, `H1_002N` (occupied housing units), `H1_003N`, kept at block resolution. Blocks are assigned to ZCTAs by internal point, and block sums are cross-checked against the 2020 DHC ZCTA counts (`H3_002N` is the DHC occupied-units variable). **No counts are allocated to H3 cells.**

```bash
pip install -r requirements.txt               # adds geopandas, shapely, pyproj, pyogrio, h3
# 1. Download official Census sources into data/raw/geo/ (gitignored, ~750 MB).
#    TIGER/Line files need no key; the PL/DHC tables use CENSUS_API_KEY from .env.
python src/fetch_site_selection_sources.py
# 2. Build the pilot layers, map, and QA report (deterministic; ~15 s).
python src/site_selection_pilot.py            # H3 res 9
python src/site_selection_pilot.py --resolution 10   # optional; outputs gitignored
# 3. Tests (synthetic geometry tests + checks on the generated outputs)
python -m pytest tests/test_site_selection.py
```

Outputs in `data/processed/site_selection/` (field definitions in [`docs/site_selection_data_dictionary.csv`](docs/site_selection_data_dictionary.csv)):
- `pilot_h3_cells_r9.geojson`: H3 cell IDs and boundaries with source ZCTA, boundary-crossing shares, and straight-line distance to the nearest public / DC fast / Level 2 station
- `pilot_h3_zcta_lookup_r9.csv`: cell-to-ZCTA spatial lookup with equal-area overlap shares and frozen tiers of each overlapping ZCTA
- `co_public_stations_afdc.geojson`: clean statewide public station points with charger type, port counts, duplicate flags, mailing ZIP vs polygon ZCTA
- `pilot_census_blocks_2020.gpkg`: 2020 blocks within 2 km of the pilots, with PL 94-171 counts at block resolution
- `pilot_zctas_2020.gpkg`: pilot/QA ZCTA polygons and their neighbours, with the frozen ranking fields
- `pilot_zcta_summary_r9.csv`, `pilot_qa_report_r9.md` / `.json`: data-quality and coverage report (versions, CRS, containment sensitivity, join audit, station validation, block/DHC reconciliation)
- `zcta_need_ranking_join_audit.csv`: 418 of 418 ranked ZCTAs matched to 2020 polygons. The 19 Milestone 3 codes with no 2020 ZCTA (PO-box/unique ZIPs) are all unranked.
- `figures/16_site_selection_pilot_map.png`: frozen tiers, H3 cells, block context, and public stations for each pilot

### County study areas and the Preliminary H3 Screening Rank

`src/site_selection_study_areas.py` extends the same pipeline to two counties defined in [`config/site_selection_study_areas.json`](config/site_selection_study_areas.json). It reuses the H3 res-9 centre-containment helpers, CRS, frozen AFDC snapshot, and 2020 PL 94-171 blocks.

- **Boundaries:** the official U.S. Census TIGER/Line 2020 county polygons for **Boulder County (08013)** and **Denver County (08031)**. This is the same vintage as the 2020 blocks, and each county matches the union of its blocks exactly. Holes (10 in Denver), detached parts, and irregular edges are kept unsimplified.
- **Cells:** a hexagon belongs to the county holding its centre, so a cell is never in two counties. Its equal-area share inside the county is recorded. Edge cells are listed in `county_boundary_cells_r9.csv`. Resolution 10 is available with `--resolution 10`.
- **Preliminary H3 Screening Rank:** computed independently within each county over eligible cells, giving ranks 1-2,664 in Boulder County and 1-2,437 in Denver County. Each component is a within-county percentile, using the same rule as the frozen Milestone 3 ranking:
  - **demand (40%):** 2020 occupied housing units in blocks whose internal point lies within 800 m of the cell centre. This is a catchment measure, not households in the cell, and overlapping catchments are never summed into totals.
  - **access gap (35%):** straight-line distance to the nearest existing public station, with stations outside the county included.
  - **equity (25%):** assigned-ZCTA ACS 2020-2024 median income (inverted), renter share, and renter cost burden.
  - **eligibility:** a cell needs at least 50% of its area in the county, at most 50% water, and at least 100 occupied units in its catchment. The last rule keeps remote mountain, open-space, and airport cells out of the ranking.
  - **missing equity data:** the score averages the available indicators, and a cell with none gets a neutral 0.5 (flagged).
  - **sensitivity:** the weights are proposed, not validated. Seven alternative weight sets, two catchment radii, and two demand floors are reported. The frozen Milestone 3 ZCTA tier is carried as context only.
- **Web page:** [`site-selection.html`](site-selection.html) is the interactive map and ranked table. It loads one county's JSON (`site-selection/data/{boulder,denver}_r9.json`, about 0.5 MB each) and rebuilds hexagons with h3-js. The default map shows five priority groups (quintiles of the within-county rank, the same classes as figures 17/18). Each hexagon's details show its exact rank and a weight-sensitivity count: how many of the 8 tested weight sets keep it in the county top 10%. That count is a sensitivity result, not a probability of correctness. The details also note that the equity component is ZCTA-level ACS data shared by every hexagon in the ZCTA, and that neighbouring hexagons' 800 m catchments overlap, so adjacent top-ranked hexagons may be one opportunity.

```bash
python src/fetch_site_selection_sources.py     # adds the TIGER 2020 county file (+ DOLA municipal names, context only)
python src/site_selection_study_areas.py       # both counties; --area denver_county for one; --resolution 10
python -m http.server                          # then open http://localhost:8000/site-selection.html
```

Outputs go to `data/processed/site_selection/{boulder_county,denver_county}/`: `h3_screening_r9.csv` (every county cell, with eligibility, the three component scores, the final score, the rank, and its rank range across weight sets), `weight_sensitivity_r9.csv`, `h3_zcta_lookup_r9.csv`, `county_boundary_cells_r9.csv`, `zctas_intersecting_r9.csv`, `public_stations_r9.geojson` (stations inside the county and within 10 km of it), `study_area_boundary.geojson`, and `coverage_report_r9.md/.json`. The maps are `figures/17_site_selection_boulder_county_map.png` and `figures/18_site_selection_denver_county_map.png`. Large layers (cell and block GeoPackages) are written to `data/interim/` and not committed. Limitations are listed in [`docs/limitations.md`](docs/limitations.md) items 18-24; item 24 compares this rank with the Milestone 3 need ranking. The rank is a screening aid for further study: no ranked hexagon is a confirmed or buildable site, its access component is straight-line (a road-network check follows), and traffic or utilization evidence and site feasibility are not included.

### Road-network accessibility (Milestone 4)

`src/site_selection_road_access.py` tests whether the screening rank holds up when access is measured along roads instead of in a straight line. It reads the committed county outputs above and does not modify them.

- **Network:** OpenStreetMap drivable roads (osmnx, `network_type="drive"`) inside each county buffered by 15 km, so routes can leave the county and stations across the line count. The graph is cut to its largest strongly connected component, so one-way streets are respected and every node can reach a station. It is cached in `data/raw/geo/osm/` (gitignored), with its retrieval time recorded.
- **Measures:** `nearest_network_km` is the shortest drivable distance from the hexagon centre to the nearest public station (frozen AFDC snapshot), including the straight-line legs from each point to its snapped road node. `nearest_drive_min` is free-flow drive time from OSM `maxspeed`, osmnx highway-type averages, or a 40 km/h fallback. No traffic is modelled.
- **Re-rank:** only the access component changes. Demand, equity, eligibility, the 40/35/25 weights, the tie-break rule, and the priority groups are the committed values. The report compares each variant with the straight-line rank (Spearman, top-25 and top-10% overlap, rank change) and lists the municipalities of the top 100 hexagons.
- **Settings:** the `road_access` block of `config/site_selection_study_areas.json`.

```bash
pip install -r requirements.txt                       # adds osmnx
python src/site_selection_road_access.py              # both counties; first run downloads OSM (needs internet)
python src/site_selection_road_access.py --area boulder_county --refresh-graph
python -m pytest tests/test_road_access.py            # offline tests on synthetic graphs
```

**Result (OSM retrieved 2026-11-30):** Road distance is longer than straight-line distance (median 1.50 vs 0.83 km in Boulder County, 1.17 vs 0.71 km in Denver County), and for 40% of eligible hexagons in Boulder County (1,062) and 37% in Denver County (893) the nearest station by road is a different station. The rank still largely holds: Spearman with the straight-line rank is 0.93 (Boulder) and 0.95 (Denver), and 80% and 82% of the top-10% hexagons stay in the top 10%. The exact top of the list is less stable (21 and 12 of the top 25 stay in the top 25), which supports reporting priority groups rather than exact ranks. Longmont's share of Boulder County's top 100 falls from 98 to 88 by road distance and 79 by drive time.

Outputs per county: `road_access_r9.csv` (straight-line, road, and drive-time distances, nearest station IDs, snap distances, detour ratio, and the re-ranked access score, final score, rank, and priority group for both variants) and `road_access_report_r9.md/.json`.

The full 418-ZCTA polygon join (`data/interim/site_selection/zcta_need_ranking_2020.gpkg`, ~15 MB) and resolution-10 outputs are regenerated locally and not committed. Phase 1 limitations are items 11-17 in [`docs/limitations.md`](docs/limitations.md). In short, hexagons are not buildable sites, distances are straight-line, 2020 block counts carry disclosure-avoidance noise, EV registrations are not utilization, and no grid-capacity data are used.

## Repository structure

```text
.
├── index.html          # project website (site-selection.html + site-selection/ for the H3 screening page)
├── styles.css
├── script.js
├── requirements.txt    # Python dependencies
├── config/             # site_selection_pilot.json + site_selection_study_areas.json (H3 Phase 1)
├── data/               # acquisition instructions + processed outputs (raw gitignored)
│   └── processed/site_selection/  # H3 Phase 1 pilot layers + QA report; boulder_county/, denver_county/ screening
├── notebooks/          # cleaning_and_preprocessing.ipynb (narrative)
├── src/                # pipelines; site_selection_*.py + fetch_site_selection_sources.py for H3 Phase 1
├── tests/              # offline cleaning-rule checks
├── figures/            # 18 figures: 01-05 EDA, 06-13 modeling/ranking, 14-15 urban-rural/affordability, 16 H3 pilot, 17-18 county H3 screening maps
├── docs/               # provenance, data dictionary, limitations, website section
├── references/
└── team/               # team photos for the website
```

## Milestone roadmap

- Milestone 0 - Idea approval and initial feasibility
- Milestone 1 - Project framing, literature/context, repository, and website
- Later milestones - Data preparation, exploratory analysis, modeling (only if justified), evaluation, and final communication

