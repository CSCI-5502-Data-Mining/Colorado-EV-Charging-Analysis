# Denver County: Preliminary H3 Screening Rank and H3 coverage report (res 9)

Generated 2026-11-30T07:30:04+00:00 by `src/site_selection_study_areas.py`. Machine-readable:
`coverage_report_r9.json`. Ranked table: `h3_screening_r9.csv`.

> **Preliminary H3 Screening Rank.** A within-county screening order for further study, not a siting decision. It
> excludes road-network accessibility, traffic or utilization evidence, and site feasibility. No ranked cell is
> a confirmed or buildable site.

## What this report does not claim

- An H3 cell is an analysis unit, not an actual or buildable charging site.
- No household, renter, population, or EV count is estimated for any H3 cell; Census counts are kept at block (PL 94-171) or ZCTA resolution until an allocation method is documented.
- EV registrations (Milestone 3 demand component) describe where vehicles are registered; they are not public-charging utilization.
- No grid-capacity, transformer, feeder, or electrical-feasibility claim is made; no utility data are used.
- 80840 (U.S. Air Force Academy) is a special-use QA case and is not treated as a suitable public charging location.
- Station distances are straight-line (geodesic), not road-network or drive time.
- The Preliminary H3 Screening Rank orders cells within one county for further study only. Road-network accessibility, traffic or utilization evidence, and site feasibility (land, parking, permitting, grid capacity) are not included.
- The 40/35/25 demand/access/equity weights are initial proposed weights, not validated or tuned; see the weight sensitivity table.
- Residential demand is a catchment measure: 2020 occupied housing units in blocks whose internal point lies within the catchment radius of the cell centre. It is not an observed household count inside the cell, and overlapping catchments are never summed into county totals.
- Equity context is the assigned (centre) ZCTA ACS 2020-2024 5-year value applied to every cell in that ZCTA; it does not vary within a ZCTA and carries ACS margins of error.
- The frozen Milestone 3 ZCTA tier is shown as context only; it is not an input to the H3 score or rank.

## County boundary

- Denver County (GEOID 08031), U.S. Census Bureau TIGER/Line Shapefiles, counties, TIGER/Line 2020 (legal boundaries as of January 1, 2020; same vintage as the 2020 Census blocks). File `data/raw/geo/tl_2020_us_county.zip`.
- Area 400.739 km2 (EPSG:5070; ALAND + AWATER = 400.74 km2);
  valid True; 2 part(s) (km2: [400.6976, 0.0413]); 10 hole(s);
  3,470 vertices; not simplified.
- Alignment with its 10,149 2020 blocks: block union 400.739 km2, symmetric difference
  0.0 km2.

## H3 cells and boundary handling

- 3,509 res-9 cells have their centre in the county (a cell belongs to the county holding its centre (exactly one county per cell)); duplicates
  0; centres outside 0.
- Cells cover 97.4% of the county; 10.2861 km2 of the
  county lies in 437 neighbouring cells (centre outside, not counted);
  418 county cells extend partly outside (8.8031 km2).
  Every edge cell is listed with its area share in `county_boundary_cells_r9.csv`.
- Containment sensitivity (cells): center 3509, full 3090, overlap 3948; only `center` is used.

## Screening method

- Weights: demand 0.4, access 0.35, equity 0.25. Initial proposed weights from the project brief; not validated or tuned. See weight sensitivity.
- Normalization: within-county percentile rank over eligible cells (average ranks; (rank-1)/(n-1); same rule as the frozen Milestone 3 ranking).
- Demand (catchment): 2020 PL 94-171 H1_002N in blocks whose internal point is within 800 m (straight line) of the cell centre, including blocks outside the county.
- Access gap: geodesic distance from cell centre to the nearest existing public AFDC station (any level), stations outside the county included.
- Equity context: mean of within-county percentiles of assigned-ZCTA ACS 2020-2024: lower median income, higher renter share, higher renter cost burden (B25070 >= 30%).
- Eligibility: membership cell centre inside the county polygon, mostly_outside_county less than 50% of the cell area inside the county, mostly_water water-only 2020 blocks cover > 50% of the cell, low_residential_catchment < 100 occupied units within 800 m (low-demand rule).
- Missing data: equity ZCTA indicators are missing when ACS households < 100 or the estimate is missing; the equity score averages the available indicators, and a cell with none gets the neutral 0.5 (equity_imputed = true), access never missing (statewide station search), demand never missing (0 when no block is in the catchment).
- Ties: score desc, then demand desc, then access desc, then h3_index asc.

## Results

- 3,509 county cells; **2,437 eligible and ranked 1 to 2,437**; ineligible:
  low_residential_catchment 1035, mostly_water 22, mostly_outside_county 15. Eligible cells with imputed equity: 2; with partial
  equity data: 0.
- Score: min 0.069, p25 0.393, median 0.515, p75 0.606, max 0.904. Top 10% = 244 cells; 38 of
  them stay in the top 10% under all 8 weight sets (`scenarios_in_top10pct`; a sensitivity result, not a
  probability of correctness).
- Priority groups (display only, quintiles of the rank; same classes as the map):
  group 1 ranks 1-487; group 2 ranks 488-974; group 3 ranks 975-1,462; group 4 ranks 1,463-1,949; group 5 ranks 1,950-2,437.
- Eligible cells under other demand floors: 100 2437, 50 2454, 200 2399 (base 100).

Top 25 cells (component scores are within-county percentiles; rank range is across all weight sets):

| screening_rank | h3_index | screening_score | demand_score | access_score | equity_score | catchment_occupied_units | nearest_any_km | assigned_zcta | m3_tier_context | municipality | rank_min_across_weights | rank_max_across_weights |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 89268cc263bffff | 0.904138 | 0.910099 | 0.904762 | 0.893728 | 4074 | 1.5 | 80247 | 1.0 | Denver | 1.0 | 16.0 |
| 2 | 89268cc2293ffff | 0.887358 | 0.946634 | 0.815066 | 0.893728 | 5036 | 1.226 | 80247 | 1.0 | Denver | 2.0 | 53.0 |
| 3 | 89268cc262bffff | 0.88664 | 0.909278 | 0.855706 | 0.893728 | 4051 | 1.346 | 80247 | 1.0 | Denver | 2.0 | 34.0 |
| 4 | 89268cc262fffff | 0.880431 | 0.917282 | 0.828818 | 0.893728 | 4231 | 1.272 | 80247 | 1.0 | Denver | 4.0 | 43.0 |
| 5 | 89268cc2623ffff | 0.87764 | 0.920361 | 0.817323 | 0.893728 | 4254 | 1.23 | 80247 | 1.0 | Denver | 5.0 | 51.0 |
| 6 | 89268cc0457ffff | 0.87469 | 0.841133 | 0.938424 | 0.839154 | 3176 | 1.668 | 80231 | 1.0 | Denver | 2.0 | 89.0 |
| 7 | 89268cc2297ffff | 0.869296 | 0.895731 | 0.821634 | 0.893728 | 3724 | 1.246 | 80247 | 1.0 | Denver | 6.0 | 48.0 |
| 8 | 89268cc040bffff | 0.864366 | 0.832923 | 0.918309 | 0.839154 | 3106 | 1.556 | 80231 | 1.0 | Denver | 3.0 | 100.0 |
| 9 | 89268cc2677ffff | 0.863539 | 0.905583 | 0.793924 | 0.893728 | 3931 | 1.182 | 80247 | 1.0 | Denver | 7.0 | 64.0 |
| 10 | 89268cc2633ffff | 0.855175 | 0.85468 | 0.828202 | 0.893728 | 3290 | 1.262 | 80247 | 1.0 | Denver | 9.0 | 50.0 |
| 11 | 89268cc0097ffff | 0.854318 | 0.830255 | 0.892652 | 0.839154 | 3066 | 1.458 | 80231 | 1.0 | Denver | 7.0 | 104.0 |
| 12 | 89268cc260fffff | 0.848576 | 0.876437 | 0.784483 | 0.893728 | 3482 | 1.162 | 80247 | 1.0 | Denver | 10.0 | 74.0 |
| 13 | 89268cc227bffff | 0.848499 | 0.808703 | 0.900657 | 0.839154 | 2931 | 1.491 | 80231 | 1.0 | Denver | 8.0 | 127.0 |
| 14 | 89268cc0553ffff | 0.8419 | 0.741379 | 0.958744 | 0.839154 | 2570 | 1.808 | 80231 | 1.0 | Denver | 4.0 | 196.0 |
| 15 | 89268cc055bffff | 0.839961 | 0.737069 | 0.958128 | 0.839154 | 2550 | 1.806 | 80231 | 1.0 | Denver | 5.0 | 209.0 |
| 16 | 89268cc0447ffff | 0.835363 | 0.824713 | 0.844828 | 0.839154 | 3031 | 1.315 | 80231 | 1.0 | Denver | 16.0 | 112.0 |
| 17 | 89268cc2667ffff | 0.832514 | 0.92303 | 0.685345 | 0.893728 | 4289 | 0.981 | 80247 | 1.0 | Denver | 9.0 | 169.0 |
| 18 | 89268cc234fffff | 0.832089 | 0.838259 | 0.819992 | 0.839154 | 3145 | 1.234 | 80231 | 1.0 | Denver | 18.0 | 94.0 |
| 19 | 89268cc226bffff | 0.831474 | 0.782841 | 0.881568 | 0.839154 | 2781 | 1.417 | 80231 | 1.0 | Denver | 17.0 | 151.0 |
| 20 | 89268cc205bffff | 0.830739 | 0.901888 | 0.704433 | 0.893728 | 3821 | 1.022 | 80247 | 1.0 | Denver | 13.0 | 140.0 |
| 21 | 89268cc054bffff | 0.827778 | 0.807266 | 0.95197 | 0.68673 | 2925 | 1.761 | 80237 | 3.0 | Denver | 11.0 | 255.0 |
| 22 | 89268cc00b3ffff | 0.824115 | 0.794335 | 0.956281 | 0.68673 | 2842 | 1.786 | 80237 | 3.0 | Denver | 12.0 | 274.0 |
| 23 | 89268cc0087ffff | 0.820276 | 0.844007 | 0.888547 | 0.68673 | 3210 | 1.445 | 80237 | 3.0 | Denver | 22.0 | 182.0 |
| 24 | 89268cc2627ffff | 0.818598 | 0.91913 | 0.650041 | 0.893728 | 4241 | 0.921 | 80247 | 1.0 | Denver | 12.0 | 223.0 |
| 25 | 89268cc0093ffff | 0.818091 | 0.82266 | 0.797824 | 0.839154 | 3021 | 1.191 | 80231 | 1.0 | Denver | 24.0 | 115.0 |

## Weight sensitivity (eligible set fixed)

| scenario | w_demand | w_access | w_equity | spearman_vs_base | top25_overlap | top10pct_overlap_share | median_abs_rank_change | max_abs_rank_change |
|---|---|---|---|---|---|---|---|---|
| equal | 0.3333 | 0.3333 | 0.3333 | 0.9858 | 22 | 0.8648 | 74.0 | 449 |
| demand_heavy | 0.55 | 0.25 | 0.2 | 0.9323 | 21 | 0.75 | 161.0 | 753 |
| access_heavy | 0.25 | 0.55 | 0.2 | 0.8645 | 19 | 0.7172 | 234.0 | 969 |
| equity_heavy | 0.3 | 0.3 | 0.4 | 0.9575 | 21 | 0.8197 | 132.0 | 690 |
| no_demand | 0.0 | 0.5833 | 0.4167 | 0.6133 | 5 | 0.4549 | 459.0 | 1319 |
| no_access | 0.6154 | 0.0 | 0.3846 | 0.7295 | 10 | 0.3402 | 387.0 | 1144 |
| no_equity | 0.5333 | 0.4667 | 0.0 | 0.9486 | 9 | 0.6926 | 166.0 | 731 |

Other sensitivity checks:

| variant | n_ranked | spearman_vs_base | top25_overlap |
|---|---|---|---|
| catchment radius 400 m (eligible set fixed) | 2437 | 0.8806 | 14 |
| catchment radius 1600 m (eligible set fixed) | 2437 | 0.8745 | 12 |
| demand floor 50 occupied units | 2454 | 1.0 | 25 |
| demand floor 200 occupied units | 2399 | 0.9999 | 25 |

## County totals (no double counting)

- 2020 in-county totals (each block once): 10,149 blocks, 317,326
  occupied units, 344,980 housing units, 715,522 people.
- Union of eligible-cell catchments: unique_blocks 11734, occupied_units 368265, occupied_units_in_county 317326, occupied_units_outside_county 50939, share_of_county_occupied_units 1.0.
- Sum of overlapping eligible-cell catchments (not a total): 5,404,683.

## Existing public stations (frozen AFDC snapshot)

- Inside the county: 481 stations (1386 L2 ports, 192 DC fast
  ports). Outside within 1 / 2 / 5 / 10 km: 67 / 116 /
  237 / 453.
- Eligible cells whose nearest station is outside the county: 292.
  Distance to nearest station (eligible cells, km): min 0.011, p25 0.408, median 0.714, p75 1.1, max 2.882.
- `public_stations_r9.geojson` holds 934 stations within 10 km (453
  outside the county).

## ZCTAs intersecting the county (frozen Milestone 3 tier as context)

41 non-sliver ZCTAs (tier 1 16, tier 2 8, tier 3 9, tier 4 2, tier 5 1, not ranked 5);
sliver contacts: ['80002', '80010', '80011', '80019', '80022', '80111', '80113', '80127', '80603']. `best_screening_rank` is the best H3 rank among
cells assigned to the ZCTA; the ZCTA tier is not an input to it.

| zcta | tier_composite | overlap_km2 | share_of_feature | county_cells | eligible_cells | best_screening_rank |
|---|---|---|---|---|---|---|
| 80249 | 3 | 123.5191 | 1.0 | 1086.0 | 153.0 | 563 |
| 80239 | 5 | 21.392 | 0.7969 | 190.0 | 152.0 | 261 |
| 80219 | 2 | 19.3355 | 1.0 | 170.0 | 170.0 | 51 |
| 80216 | 2 | 18.9244 | 0.7167 | 168.0 | 132.0 | 456 |
| 80238 | 3 | 17.6238 | 1.0 | 153.0 | 132.0 | 367 |
| 80210 | 1 | 15.821 | 1.0 | 138.0 | 138.0 | 514 |
| 80204 | 3 | 14.1958 | 1.0 | 126.0 | 124.0 | 81 |
| 80223 | 3 | 13.806 | 1.0 | 118.0 | 116.0 | 78 |
| 80220 | 1 | 13.3272 | 0.9951 | 117.0 | 117.0 | 47 |
| 80205 | 2 | 12.1521 | 1.0 | 107.0 | 107.0 | 317 |
| 80211 | 1 | 11.7885 | 1.0 | 103.0 | 103.0 | 94 |
| 80207 | 2 | 10.152 | 1.0 | 88.0 | 82.0 | 548 |
| 80237 | 3 | 9.3818 | 0.9978 | 79.0 | 78.0 | 21 |
| 80209 | 1 | 9.1266 | 1.0 | 80.0 | 80.0 | 207 |
| 80123 | 3 | 8.5631 | 0.2413 | 77.0 | 52.0 | 358 |
| 80222 | 1 | 8.403 | 0.8482 | 79.0 | 75.0 | 100 |
| 80224 | 1 | 8.2834 | 0.9755 | 70.0 | 70.0 | 54 |
| 80236 | 1 | 8.0187 | 0.9639 | 71.0 | 70.0 | 124 |
| 80212 | 1 | 7.7375 | 0.7479 | 68.0 | 67.0 | 126 |
| 80231 | 1 | 7.3588 | 0.582 | 62.0 | 62.0 | 6 |
| 80230 | 1 | 6.4774 | 0.9079 | 57.0 | 57.0 | 46 |
| 80206 | 1 | 6.4168 | 1.0 | 56.0 | 56.0 | 218 |
| 80218 | 1 | 4.0993 | 1.0 | 38.0 | 38.0 | 71 |
| 80247 | 1 | 4.0973 | 0.5431 | 38.0 | 37.0 | 1 |
| 80227 | 2 | 4.0228 | 0.1387 | 33.0 | 32.0 | 122 |
| 80202 | 4 | 2.9947 | 1.0 | 26.0 | 26.0 | 898 |
| 80246 | 3 | 2.857 | 0.6592 | 21.0 | 21.0 | 35 |
| 80203 | 4 | 2.8302 | 1.0 | 23.0 | 23.0 | 249 |
| 80221 | 1 | 2.7163 | 0.1122 | 23.0 | 23.0 | 320 |
| 80235 | 1 | 2.2147 | 0.2503 | 19.0 | 19.0 | 67 |
| 80014 | 2 | 1.8402 | 0.0992 | 16.0 | 16.0 | 86 |
| 80110 | 3 | 0.4224 | 0.025 | 4.0 | 4.0 | 393 |
| 80266 | not ranked | 0.3606 | 1.0 | 2.0 | 2.0 | 1596 |
| 80226 | 2 | 0.1254 | 0.0059 | 1.0 | 1.0 | 222 |
| 80214 | 2 | 0.1184 | 0.0098 | 1.0 | 1.0 | 619 |
| 80232 | 1 | 0.0864 | 0.0082 | 1.0 | 1.0 | 535 |
| 80012 | 3 | 0.0709 | 0.0036 |  |  |  |
| 80294 | not ranked | 0.0312 | 1.0 |  |  |  |
| 80290 | not ranked | 0.0195 | 1.0 |  |  |  |
| 80264 | not ranked | 0.0193 | 1.0 |  |  |  |
| 80293 | not ranked | 0.0077 | 1.0 |  |  |  |

## Blocks and data checks

- Blocks read (county + catchment ring): 14,254; without PL counts
  0; occupied + vacant != total 0;
  PL vs TIGER housing mismatches 0.

## Comparison cases

80835 (rural comparison) and 80840 (special-use QA) are recomputed with the same functions; matches committed pilot
summary: True.

| zcta | role | n_cells | stations_inside_polygon | stations_outside_within_1km | stations_outside_within_2km | stations_outside_within_5km | nearest_any_km_median | nearest_dcfc_km_median |
|---|---|---|---|---|---|---|---|---|
| 80835 | rural_comparison | 3080 | 0 | 0 | 0 | 0 | 31.272 | 33.288 |
| 80840 | special_use_qa | 535 | 0 | 19 | 26 | 33 | 3.184 | 3.789 |

## Frozen inputs

- `data/processed/need_ranking.csv` SHA-256 `7119916ca6c54fd7cb61c4d947d5c2438026e7120301ae0898775ae9197e5ca6` (unchanged)
- `data/processed/need_ranking_report.json` SHA-256 `5089e9602843578bdec291169427ae5605939d8d26fd4cf2ebab2e4d0d462763` (unchanged)
- `data/raw/alt_fuel_stations (Oct 15 2026).csv` SHA-256 `634dbee7c5b5d805819ab15ac412f8cf116536351e0d966dcb08191a09c47677` (unchanged)
