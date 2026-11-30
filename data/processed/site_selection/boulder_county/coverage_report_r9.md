# Boulder County: Preliminary H3 Screening Rank and H3 coverage report (res 9)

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

- Boulder County (GEOID 08013), U.S. Census Bureau TIGER/Line Shapefiles, counties, TIGER/Line 2020 (legal boundaries as of January 1, 2020; same vintage as the 2020 Census blocks). File `data/raw/geo/tl_2020_us_county.zip`.
- Area 1917.8109 km2 (EPSG:5070; ALAND + AWATER = 1917.81 km2);
  valid True; 2 part(s) (km2: [1915.1517, 2.6592]); 1 hole(s);
  2,967 vertices; not simplified.
- Alignment with its 6,023 2020 blocks: block union 1917.8109 km2, symmetric difference
  0.0 km2.

## H3 cells and boundary handling

- 16,914 res-9 cells have their centre in the county (a cell belongs to the county holding its centre (exactly one county per cell)); duplicates
  0; centres outside 0.
- Cells cover 99.5% of the county; 8.8048 km2 of the
  county lies in 369 neighbouring cells (centre outside, not counted);
  369 county cells extend partly outside (8.3619 km2).
  Every edge cell is listed with its area share in `county_boundary_cells_r9.csv`.
- Containment sensitivity (cells): center 16914, full 16544, overlap 17295; only `center` is used.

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

- 16,914 county cells; **2,664 eligible and ranked 1 to 2,664**; ineligible:
  low_residential_catchment 14088, mostly_water 152, mostly_outside_county 10. Eligible cells with imputed equity: 18; with partial
  equity data: 0.
- Score: min 0.105, p25 0.412, median 0.492, p75 0.588, max 0.883. Top 10% = 267 cells; 42 of
  them stay in the top 10% under all 8 weight sets (`scenarios_in_top10pct`; a sensitivity result, not a
  probability of correctness).
- Priority groups (display only, quintiles of the rank; same classes as the map):
  group 1 ranks 1-532; group 2 ranks 533-1,065; group 3 ranks 1,066-1,598; group 4 ranks 1,599-2,131; group 5 ranks 2,132-2,664.
- Eligible cells under other demand floors: 100 2664, 50 3571, 200 2098 (base 100).

Top 25 cells (component scores are within-county percentiles; rank range is across all weight sets):

| screening_rank | h3_index | screening_score | demand_score | access_score | equity_score | catchment_occupied_units | nearest_any_km | assigned_zcta | m3_tier_context | municipality | rank_min_across_weights | rank_max_across_weights |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 8926aa4d20bffff | 0.882595 | 0.918137 | 0.927525 | 0.762823 | 1932 | 2.495 | 80501 | 2.0 | Longmont | 1.0 | 122.0 |
| 2 | 8926aa4d263ffff | 0.881543 | 0.932595 | 0.907998 | 0.762823 | 2022 | 2.272 | 80501 | 2.0 | Longmont | 1.0 | 112.0 |
| 3 | 8926aa4d257ffff | 0.877431 | 0.888472 | 0.946677 | 0.762823 | 1775 | 2.861 | 80501 | 2.0 | Longmont | 1.0 | 151.0 |
| 4 | 8926aa4d2c3ffff | 0.872399 | 0.87852 | 0.943673 | 0.762823 | 1748 | 2.794 | 80501 | 2.0 | unincorporated | 3.0 | 163.0 |
| 5 | 8926aa4d2c7ffff | 0.870822 | 0.885092 | 0.931656 | 0.762823 | 1761 | 2.61 | 80501 | 2.0 | Longmont | 5.0 | 155.0 |
| 6 | 8926aa4d2d7ffff | 0.868419 | 0.88697 | 0.922644 | 0.762823 | 1771 | 2.43 | 80501 | 2.0 | Longmont | 6.0 | 154.0 |
| 7 | 8926aa4d2cfffff | 0.867968 | 0.860871 | 0.951183 | 0.762823 | 1677 | 2.973 | 80501 | 2.0 | Longmont | 4.0 | 193.0 |
| 8 | 8926aa4d28fffff | 0.864091 | 0.901615 | 0.893541 | 0.762823 | 1831 | 2.113 | 80501 | 2.0 | Longmont | 7.0 | 140.0 |
| 9 | 8926aa4d2d3ffff | 0.863913 | 0.866504 | 0.933158 | 0.762823 | 1699 | 2.651 | 80501 | 2.0 | Longmont | 7.0 | 182.0 |
| 10 | 8926aa4d273ffff | 0.862993 | 0.880961 | 0.914007 | 0.762823 | 1753 | 2.36 | 80501 | 2.0 | Longmont | 9.0 | 160.0 |
| 11 | 8926aa4d063ffff | 0.861603 | 0.968832 | 0.809613 | 0.762823 | 2431 | 1.589 | 80501 | 2.0 | Longmont | 3.0 | 194.0 |
| 12 | 8926aa4d66fffff | 0.859482 | 0.876455 | 0.909125 | 0.762823 | 1741 | 2.291 | 80501 | 2.0 | Longmont | 11.0 | 166.0 |
| 13 | 8926aa4d29bffff | 0.856017 | 0.887345 | 0.886782 | 0.762823 | 1773 | 2.066 | 80501 | 2.0 | Longmont | 13.0 | 153.0 |
| 14 | 8926aa4d26fffff | 0.852628 | 0.865565 | 0.90199 | 0.762823 | 1698 | 2.182 | 80501 | 2.0 | Longmont | 14.0 | 185.0 |
| 15 | 8926aa4d2b3ffff | 0.849906 | 0.91626 | 0.836275 | 0.762823 | 1918 | 1.713 | 80501 | 2.0 | Longmont | 12.0 | 158.0 |
| 16 | 8926aa4d2bbffff | 0.84938 | 0.874202 | 0.882839 | 0.762823 | 1734 | 2.036 | 80501 | 2.0 | Longmont | 16.0 | 170.0 |
| 17 | 8926aa4d21bffff | 0.84938 | 0.828201 | 0.935411 | 0.762823 | 1546 | 2.671 | 80501 | 2.0 | Longmont | 10.0 | 234.0 |
| 18 | 8926aa4d2a3ffff | 0.848216 | 0.90875 | 0.84003 | 0.762823 | 1876 | 1.739 | 80501 | 2.0 | Longmont | 16.0 | 152.0 |
| 19 | 892681b2c9bffff | 0.847784 | 0.892227 | 0.857679 | 0.762823 | 1792 | 1.821 | 80501 | 2.0 | Longmont | 19.0 | 150.0 |
| 20 | 8926aa4d217ffff | 0.847728 | 0.8543 | 0.900864 | 0.762823 | 1646 | 2.161 | 80501 | 2.0 | Longmont | 16.0 | 201.0 |
| 21 | 8926aa4d277ffff | 0.847118 | 0.872324 | 0.87852 | 0.762823 | 1725 | 2.001 | 80501 | 2.0 | Longmont | 20.0 | 173.0 |
| 22 | 8926aa4d2abffff | 0.847099 | 0.892978 | 0.854863 | 0.762823 | 1796 | 1.806 | 80501 | 2.0 | Longmont | 20.0 | 149.0 |
| 23 | 8926aa4d66bffff | 0.846263 | 0.825009 | 0.930154 | 0.762823 | 1525 | 2.549 | 80501 | 2.0 | Longmont | 12.0 | 242.0 |
| 24 | 8926aa4d20fffff | 0.845531 | 0.852422 | 0.896733 | 0.762823 | 1638 | 2.129 | 80501 | 2.0 | Longmont | 20.0 | 203.0 |
| 25 | 8926aa4d667ffff | 0.843635 | 0.869696 | 0.871573 | 0.762823 | 1717 | 1.933 | 80501 | 2.0 | Longmont | 25.0 | 176.0 |

## Weight sensitivity (eligible set fixed)

| scenario | w_demand | w_access | w_equity | spearman_vs_base | top25_overlap | top10pct_overlap_share | median_abs_rank_change | max_abs_rank_change |
|---|---|---|---|---|---|---|---|---|
| equal | 0.3333 | 0.3333 | 0.3333 | 0.9739 | 25 | 0.809 | 98.0 | 586 |
| demand_heavy | 0.55 | 0.25 | 0.2 | 0.8894 | 20 | 0.7715 | 219.5 | 1003 |
| access_heavy | 0.25 | 0.55 | 0.2 | 0.7863 | 18 | 0.6292 | 318.5 | 1300 |
| equity_heavy | 0.3 | 0.3 | 0.4 | 0.9332 | 25 | 0.7341 | 159.0 | 932 |
| no_demand | 0.0 | 0.5833 | 0.4167 | 0.5587 | 0 | 0.3371 | 556.0 | 1499 |
| no_access | 0.6154 | 0.0 | 0.3846 | 0.6915 | 0 | 0.5019 | 444.0 | 1326 |
| no_equity | 0.5333 | 0.4667 | 0.0 | 0.8573 | 14 | 0.7491 | 209.0 | 1034 |

Other sensitivity checks:

| variant | n_ranked | spearman_vs_base | top25_overlap |
|---|---|---|---|
| catchment radius 400 m (eligible set fixed) | 2664 | 0.8557 | 13 |
| catchment radius 1600 m (eligible set fixed) | 2664 | 0.9094 | 18 |
| demand floor 50 occupied units | 3571 | 0.9851 | 23 |
| demand floor 200 occupied units | 2098 | 0.9914 | 22 |

## County totals (no double counting)

- 2020 in-county totals (each block once): 6,023 blocks, 132,551
  occupied units, 140,848 housing units, 330,758 people.
- Union of eligible-cell catchments: unique_blocks 5472, occupied_units 134075, occupied_units_in_county 127539, occupied_units_outside_county 6536, share_of_county_occupied_units 0.9622.
- Sum of overlapping eligible-cell catchments (not a total): 2,201,538.

## Existing public stations (frozen AFDC snapshot)

- Inside the county: 358 stations (715 L2 ports, 114 DC fast
  ports). Outside within 1 / 2 / 5 / 10 km: 47 / 59 /
  135 / 248.
- Eligible cells whose nearest station is outside the county: 84.
  Distance to nearest station (eligible cells, km): min 0.015, p25 0.449, median 0.827, p75 1.368, max 12.095.
- `public_stations_r9.geojson` holds 608 stations within 10 km (250
  outside the county).

## ZCTAs intersecting the county (frozen Milestone 3 tier as context)

23 non-sliver ZCTAs (tier 1 8, tier 2 3, tier 3 2, tier 4 5, tier 5 1, not ranked 4);
sliver contacts: ['80007', '80023', '80422', '80446', '80447', '80474', '80482', '80517']. `best_screening_rank` is the best H3 rank among
cells assigned to the ZCTA; the ZCTA tier is not an input to it.

| zcta | tier_composite | overlap_km2 | share_of_feature | county_cells | eligible_cells | best_screening_rank |
|---|---|---|---|---|---|---|
| 80466 | 4 | 305.8819 | 1.0 | 2689.0 | 52.0 | 1407 |
| 80540 | 4 | 259.5907 | 0.654 | 2291.0 | 41.0 | 1681 |
| 80302 | 1 | 243.6776 | 1.0 | 2148.0 | 188.0 | 109 |
| 80503 | 1 | 240.5149 | 0.9801 | 2129.0 | 350.0 | 33 |
| 80510 | 1 | 171.7782 | 1.0 | 1522.0 | 0.0 |  |
| 80481 | 1 | 114.4964 | 1.0 | 1009.0 | 1.0 | 1492 |
| 80504 | 3 | 105.3077 | 0.4081 | 931.0 | 206.0 | 141 |
| 80455 | 1 | 83.6971 | 1.0 | 733.0 | 0.0 |  |
| 80301 | 2 | 81.7241 | 1.0 | 720.0 | 289.0 | 112 |
| 80026 | 3 | 59.3963 | 0.9956 | 529.0 | 325.0 | 269 |
| 80303 | 1 | 59.0917 | 1.0 | 515.0 | 197.0 | 84 |
| 80027 | 4 | 48.7404 | 1.0 | 429.0 | 261.0 | 585 |
| 80501 | 2 | 33.2804 | 1.0 | 292.0 | 265.0 | 1 |
| 80304 | 1 | 23.4942 | 1.0 | 208.0 | 182.0 | 352 |
| 80403 | 2 | 20.0517 | 0.0543 | 177.0 | 25.0 | 1460 |
| 80516 | 4 | 15.2308 | 0.1446 | 132.0 | 110.0 | 855 |
| 80305 | 1 | 15.1983 | 1.0 | 142.0 | 113.0 | 449 |
| 80020 | 4 | 12.9545 | 0.2498 | 110.0 | 41.0 | 789 |
| 80025 | not ranked | 10.5013 | 1.0 | 92.0 | 3.0 | 1340 |
| 80513 | 5 | 9.7628 | 0.0497 | 85.0 | 0.0 |  |
| 80471 | not ranked | 1.8753 | 1.0 | 16.0 | 0.0 |  |
| 80310 | not ranked | 1.4202 | 1.0 | 13.0 | 13.0 | 600 |
| 80544 | not ranked | 0.1443 | 1.0 | 2.0 | 2.0 | 2259 |

## Blocks and data checks

- Blocks read (county + catchment ring): 7,036; without PL counts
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
