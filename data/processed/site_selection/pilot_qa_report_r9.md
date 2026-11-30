# H3 site selection Phase 1: pilot data-quality and coverage report (H3 res 9)

Generated 2026-11-30T04:55:11+00:00 by `src/site_selection_pilot.py`. Machine-readable version:
`pilot_qa_report_r9.json`.

## What this report does not claim

- An H3 cell is an analysis unit, not an actual or buildable charging site.
- No household, renter, population, or EV count is estimated for any H3 cell; Census counts are kept at block (PL 94-171) or ZCTA resolution until an allocation method is documented.
- EV registrations (Milestone 3 demand component) describe where vehicles are registered; they are not public-charging utilization.
- No grid-capacity, transformer, feeder, or electrical-feasibility claim is made; no utility data are used.
- 80840 (U.S. Air Force Academy) is a special-use QA case and is not treated as a suitable public charging location.
- Station distances are straight-line (geodesic), not road-network or drive time.

## Versions and CRS

- h3-py 4.4.2 (H3 v4 API); geopandas 1.0.1, shapely 2.0.7 (GEOS 3.11.4), pyproj 3.6.1
  (PROJ 9.3.0), pyogrio 0.11.1 (GDAL 3.10.3), Python 3.9.6.
- Census polygons: EPSG:4269 (NAD83). H3 input and GeoJSON outputs: EPSG:4326.
  Areas: EPSG:5070. Distances and buffers: EPSG:26913.
- NAD83 to WGS84: PROJ ballpark (null) transform; coordinates unchanged. True NAD83/WGS84 offset in Colorado is ~1-2 m, below 1% of an H3 res-9 edge.
- Nearest-station distances are WGS84 geodesic; the largest difference from the UTM 13N distance used to find
  the candidate is 0.0138 km.

## ZCTA polygon join

- 612 TIGER/Line 2020 ZCTA polygons read in the Colorado bounding box; 0
  invalid, 0 empty, 24 multipart,
  29 with holes. Repaired: none.
- `need_ranking.csv`: 418 of 418 ranked ZCTAs matched by five-digit code.
  Unmatched ranked codes: none. All ranking columns are preserved unchanged
  (checked value by value).
- Of the 500 Milestone 3 Colorado codes, those without a 2020 ZCTA polygon:
  80165, 80166, 80201, 80217, 80225, 80261, 80306, 80309, 80402, 80429, 80477, 80497, 80511, 80523, 80529, 80639, 80932, 81414, 81502. These USPS ZIP codes have no 2020 ZCTA (the
  Census Bureau generally does not build ZCTAs for PO-box-only or single-organization ZIPs). None of them is in
  the ranking. 82 Milestone 3 codes were not rankable and remain unranked here.
- Colorado-prefix polygons with no Milestone 3 data: 46
  (listed in `zcta_need_ranking_join_audit.csv`).

## H3 cells

- Containment: center: h3.h3shape_to_cells(h3.geo_to_h3shape(polygon), res) - a cell is selected when its centre lies inside the ZCTA polygon (holes respected); each cell belongs to exactly one source ZCTA.
- 4025 cells at resolution 9 (average edge 200.8 m, average area
  0.10533 km2). Duplicates: 0. Cells whose centre is outside their source
  ZCTA: 0. Cells that cross a ZCTA boundary: 410.
- Spatial lookup: 4445 cell-ZCTA rows (`pilot_h3_zcta_lookup_r9.csv`), with
  equal-area overlap shares. Largest per-cell share sum: 1.000001.

| zcta | pilot_role | tier_composite | rank_composite | special_use_flag | zcta_area_km2 | n_cells | share_of_zcta_covered_by_cells | cells_crossing_zcta_boundary | polygon_parts | interior_rings |
|---|---|---|---|---|---|---|---|---|---|---|
| 80236 | pilot | 1 | 7.0 | False | 8.319 | 74 | 0.9362 | 31 | 1 | 0 |
| 80521 | pilot | 1 | 9.0 | False | 37.4697 | 336 | 0.9707 | 54 | 1 | 0 |
| 80835 | pilot | 1 | 2.0 | False | 352.4035 | 3080 | 0.9825 | 261 | 1 | 0 |
| 80840 | special_use_qa | 1 | 1.0 | True | 61.0254 | 535 | 0.9796 | 64 | 1 | 0 |

Containment sensitivity (cell counts by mode; only `center` is used for outputs):

| zcta | center | full | overlap |
|---|---|---|---|
| 80236 | 74 | 43 | 106 |
| 80521 | 336 | 282 | 385 |
| 80835 | 3080 | 2819 | 3350 |
| 80840 | 535 | 471 | 591 |

## Public charging stations (frozen AFDC snapshot)

- Filter: State CO, Fuel Type Code ELEC, Access Code PUBLIC, Status Code E. 3169 source rows; 2910 after the filter;
  2910 clean points.
- Station IDs: 0 blank, 0 duplicate rows. Coordinates:
  0 unparsable, 0 out of range,
  0 at 0/0, 0 outside the Colorado bbox.
- Ports: 0 stations with every port level blank (kept as unknown); negative
  values: L1 0, L2 0, DCFC 0.
  Totals: {'l1_ports': 55, 'l2_ports': 6161, 'dcfc_ports': 1716}.
- Duplicates: 45 stations in 20 groups share exact
  coordinates with another station ID (kept, flagged); 4 share both name and
  coordinates (kept, flagged as possible duplicate listings).
- Mailing ZIP differs from the point-in-polygon ZCTA for 151 stations;
  0 stations fall outside every ZCTA polygon. Milestone 3 counted stations
  by mailing ZIP; that frozen result is not changed.

Stations near each pilot ZCTA (straight-line rings measured from the ZCTA boundary):

| zcta | stations_by_mailing_zip_m3_method | stations_inside_polygon | stations_outside_within_1km | stations_outside_within_2km | stations_outside_within_5km | other_zctas_with_stations_within_5km | nearest_any_km_median | nearest_dcfc_km_median | share_cells_nearest_station_in_other_zcta |
|---|---|---|---|---|---|---|---|---|---|
| 80236 | 0 | 0 | 4 | 9 | 70 | 11 | 1.603 | 2.0075 | 1.0 |
| 80521 | 14 | 19 | 13 | 23 | 54 | 4 | 1.637 | 4.4375 | 0.1131 |
| 80835 | 0 | 0 | 0 | 0 | 0 | 0 | 31.272 | 33.2875 | 1.0 |
| 80840 | 0 | 0 | 19 | 26 | 33 | 7 | 3.184 | 3.789 | 1.0 |

## Census 2020 blocks and the household measure

- 2020 Census PL 94-171 H1_002N (occupied housing units) at block level; DHC equivalent is H3_002N (DHC H1 is total housing units only).
- Statewide checks (140345 PL blocks, 140345 TIGER blocks): unmatched GEOIDs
  0; occupied + vacant != total in 0 blocks; PL housing
  units != TIGER HOUSING20 in 0; PL population != TIGER POP20 in
  0. Blocks with population but no occupied units:
  6891; with occupied units but no population:
  1487 (2020 disclosure-avoidance noise and group quarters).
- block -> 2020 ZCTA by Census internal point (INTPTLAT20/INTPTLON20); blocks nest in ZCTAs. Nesting check: {'blocks_checked': 952, 'min_share_inside_assigned_zcta': 1.0, 'blocks_below_99pct_inside': 0}.
- H3 allocation: none (deferred until an allocation method is documented).

| zcta | blocks | counties | pl_population | pl_housing_units | pl_occupied_units | dhc_housing_units | dhc_occupied_units | occupied_units_pl_minus_dhc | acs2024_households_m3 | occupied_2020_minus_acs2024_households |
|---|---|---|---|---|---|---|---|---|---|---|
| 80236 | 200 | 005,031 | 16565 | 6300 | 6043 | 6300 | 6043 | 0 | 6185.0 | -142.0 |
| 80521 | 575 | 069 | 37451 | 14004 | 12987 | 14004 | 12987 | 0 | 14260.0 | -1273.0 |
| 80835 | 73 | 039,041 | 870 | 370 | 312 | 370 | 312 | 0 | 275.0 | 37.0 |
| 80840 | 104 | 041 | 6609 | 804 | 662 | 804 | 662 | 0 | 706.0 | -44.0 |

`acs2024_households_m3` is the ACS 2020-2024 household estimate used by the frozen ranking; it differs from the
2020 count by vintage and survey method and is shown for comparison only.
