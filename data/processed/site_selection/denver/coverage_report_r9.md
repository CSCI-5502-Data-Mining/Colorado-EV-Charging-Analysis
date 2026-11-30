# Denver expanded urban pilot: H3 coverage and data-quality report (res 9)

Generated 2026-11-30T05:55:53+00:00 by `src/site_selection_study_areas.py`. Machine-readable:
`coverage_report_r9.json`. Phase 1 descriptive layers only; no scoring.

## What this report does not claim

- An H3 cell is an analysis unit, not an actual or buildable charging site.
- No household, renter, population, or EV count is estimated for any H3 cell; Census counts are kept at block (PL 94-171) or ZCTA resolution until an allocation method is documented.
- EV registrations (Milestone 3 demand component) describe where vehicles are registered; they are not public-charging utilization.
- No grid-capacity, transformer, feeder, or electrical-feasibility claim is made; no utility data are used.
- 80840 (U.S. Air Force Academy) is a special-use QA case and is not treated as a suitable public charging location.
- Station distances are straight-line (geodesic), not road-network or drive time.
- The study-area extent is an analysis frame; it is not a service area or a siting boundary.
- Household allocation, road-network accessibility, and site-level scoring are deferred to Phase 2.

## Study-area definition and geometry

- Convex hull of the 2020 ZCTA polygons of anchors ['80236', '80220', '80231', '80235']. One connected extent; its municipal and ZCTA make-up is measured, not assumed.
- Area 174.28 km2; valid True; 1 polygon part(s) (largest km2: [174.2796]);
  0 interior ring(s) (enclaves of other jurisdictions); main part holds 100.0% of the area.

- Anchor ZCTA share inside the study area: 80220 1.0, 80231 1.0, 80235 1.0, 80236 1.0.
- Unincorporated share of the study area: 9.2%. 2020 Census-urban share of block land
  inside: 100.0%.

Municipalities intersecting the study area (DOLA):

| municipality | overlap_km2 | share_of_feature | share_of_study_area |
|---|---|---|---|
| Denver | 122.7905 | 0.3064 | 0.7046 |
| Englewood | 11.7783 | 0.6839 | 0.0676 |
| Lakewood | 8.8627 | 0.0766 | 0.0509 |
| Sheridan | 5.7846 | 0.9765 | 0.0332 |
| Cherry Hills Village | 5.1973 | 0.3195 | 0.0298 |
| Aurora | 2.0059 | 0.0047 | 0.0115 |
| Glendale | 1.485 | 1.0 | 0.0085 |
| Bow Mar | 0.3925 | 0.1838 | 0.0023 |

## ZCTAs intersecting the study area (all tiers)

30 ZCTAs intersect; 27 after excluding sliver contacts
(< 0.05 km2 and < 1% of the ZCTA: ['80111', '80238', '80465']).
Non-sliver ZCTAs by frozen Milestone 3 composite tier: tier 1 15, tier 2 5, tier 3 6, tier 4 1.
Not ranked: none. Share of the study area in ranked ZCTAs:
100.0%. `municipalities` gives each ZCTA's own make-up.
Occupied units are 2020 PL 94-171 block counts (internal point in both the ZCTA and the study area), not estimates.

| zcta | is_anchor | tier_composite | rank_composite | special_use_flag | overlap_km2 | share_of_feature | share_of_study_area | sliver_overlap | municipalities | occupied_units_in_study_area_blocks |
|---|---|---|---|---|---|---|---|---|---|---|
| 80210 | False | 1 | 37.0 | False | 15.821 | 1.0 | 0.0908 | False | Denver 100% | 16926.0 |
| 80220 | True | 1 | 10.0 | False | 13.3923 | 1.0 | 0.0768 | False | Denver 100% | 16489.0 |
| 80110 | False | 3 | 220.0 | False | 13.068 | 0.7725 | 0.075 | False | Englewood 60%; Sheridan 33%; unincorporated 3%; Denver 3% | 6983.0 |
| 80231 | True | 1 | 11.0 | False | 12.6437 | 1.0 | 0.0725 | False | Denver 58%; unincorporated 41%; Aurora 1% | 17090.0 |
| 80223 | False | 3 | 242.0 | False | 11.3792 | 0.8242 | 0.0653 | False | Denver 100% | 7063.0 |
| 80227 | False | 2 | 87.0 | False | 10.7513 | 0.3707 | 0.0617 | False | Lakewood 77%; Denver 14%; unincorporated 9% | 9007.0 |
| 80219 | False | 2 | 95.0 | False | 10.5535 | 0.5458 | 0.0606 | False | Denver 100% | 10325.0 |
| 80113 | False | 1 | 28.0 | False | 10.2402 | 0.5108 | 0.0588 | False | Cherry Hills Village 66%; Englewood 33%; unincorporated 1% | 8034.0 |
| 80222 | False | 1 | 35.0 | False | 9.9063 | 1.0 | 0.0568 | False | Denver 85%; unincorporated 15% | 10675.0 |
| 80209 | False | 1 | 44.0 | False | 9.1266 | 1.0 | 0.0524 | False | Denver 100% | 14656.0 |
| 80235 | True | 1 | 12.0 | False | 8.8482 | 1.0 | 0.0508 | False | unincorporated 52%; Denver 25%; Lakewood 23% | 3882.0 |
| 80224 | False | 1 | 40.0 | False | 8.4915 | 1.0 | 0.0487 | False | Denver 98%; unincorporated 2% | 8450.0 |
| 80236 | True | 1 | 7.0 | False | 8.319 | 1.0 | 0.0477 | False | Denver 96%; Sheridan 4% | 6043.0 |
| 80230 | False | 1 | 65.0 | False | 6.188 | 0.8673 | 0.0355 | False | Denver 91%; Aurora 9% | 3905.0 |
| 80247 | False | 1 | 22.0 | False | 6.1451 | 0.8145 | 0.0353 | False | Denver 54%; Aurora 23%; unincorporated 23% | 11932.0 |
| 80206 | False | 1 | 74.0 | False | 5.4664 | 0.8519 | 0.0314 | False | Denver 100% | 10356.0 |
| 80246 | False | 3 | 184.0 | False | 4.3343 | 1.0 | 0.0249 | False | Denver 66%; Glendale 34% | 7432.0 |
| 80123 | False | 3 | 176.0 | False | 3.4868 | 0.0983 | 0.02 | False | unincorporated 42%; Denver 24%; Littleton 15%; Columbine Valley 7%; Bow Mar 6%; Lakewood 5% | 1072.0 |
| 80237 | False | 3 | 186.0 | False | 2.1923 | 0.2332 | 0.0126 | False | Denver 100% | 1820.0 |
| 80218 | False | 1 | 19.0 | False | 1.987 | 0.4847 | 0.0114 | False | Denver 100% | 3202.0 |
| 80203 | False | 4 | 303.0 | False | 0.7594 | 0.2683 | 0.0044 | False | Denver 100% | 2786.0 |
| 80232 | False | 1 | 26.0 | False | 0.3125 | 0.0297 | 0.0018 | False | Lakewood 87%; unincorporated 12%; Denver 1% | 86.0 |
| 80010 | False | 1 | 27.0 | False | 0.2653 | 0.0199 | 0.0015 | False | Aurora 100% | 327.0 |
| 80127 | False | 3 | 203.0 | False | 0.1903 | 0.0011 | 0.0011 | False | unincorporated 99%; Littleton 1% | 10.0 |
| 80014 | False | 2 | 119.0 | False | 0.1392 | 0.0075 | 0.0008 | False | Aurora 89%; Denver 10%; unincorporated 1% | 1.0 |
| 80207 | False | 2 | 124.0 | False | 0.1126 | 0.0111 | 0.0006 | False | Denver 100% | 18.0 |
| 80205 | False | 2 | 166.0 | False | 0.0866 | 0.0071 | 0.0005 | False | Denver 100% | 0.0 |
| 80465 | False | 4 | 255.0 | False | 0.037 | 0.0003 | 0.0002 | True | unincorporated 92%; Morrison 4%; Lakewood 4% |  |
| 80238 | False | 3 | 224.0 | False | 0.0341 | 0.0019 | 0.0002 | True | Denver 100% |  |
| 80111 | False | 2 | 165.0 | False | 0.0018 | 0.0001 | 0.0 | True | Greenwood Village 44%; unincorporated 27%; Centennial 22%; Cherry Hills Village 7% |  |

## H3 cells (resolution 9, centre containment)

- 1529 cells; duplicates 0; centres outside the study area 0.
- Study area covered by cells: 98.6%; area not covered 2.3736 km2;
  cell area outside the study area 2.2994 km2. Cells crossing the study-area edge:
  100.
- Cells crossing a ZCTA boundary: 463; cells whose centre is in no ZCTA:
  0. Lookup rows 2036; largest per-cell share sum 1.000001.
- Cells by centre-ZCTA tier: tier 1 1032, tier 2 190, tier 3 299, tier 4 8.
- Cells by centre municipality: Denver 1069, unincorporated 139, Englewood 108, Lakewood 81, Sheridan 49, Cherry Hills Village 45, Aurora 19, Glendale 16, Bow Mar 3.
- Containment sensitivity (cells): center 1529, full 1428, overlap 1636; only `center` is used.

## Existing public stations (frozen AFDC snapshot)

- Inside the study area: 115 stations (321 L2 ports, 73 DC fast ports).
- Outside the boundary (straight line from the edge): 32 within 1 km, 91
  within 2 km, 415 within 5 km, 628 within 10 km. Neighbouring
  stations are included in every distance.
- Cell centre to nearest station, km: any min 0.04, p25 0.533, median 0.864, p75 1.253, max 3.652; DC fast min 0.064, p25 0.982, median 1.504, p75 2.087, max 3.865; Level 2 min 0.04, p25 0.604, median 0.989, p75 1.446, max 3.717.
  Cells whose nearest station is outside the study area: 186.
- Station layer `public_stations.geojson`: 743 stations within 10 km
  (628 outside the study area). Distances are WGS84 geodesic from real station
  coordinates; largest gap vs the UTM 13N search distance 0.0019 km.

## Census 2020 blocks (source resolution; no H3 allocation)

- 5432 blocks have their internal point in the study area (9186 incl. the
  2000 m context ring). Totals by internal point: P1_001N_population 392173, H1_001N_housing_units 192320, H1_002N_occupied_units 178570.
- 140 of those blocks straddle the study-area edge (6367
  occupied units), so study-area totals are block-assignment counts, not exact polygon totals.
- Checks: blocks without PL counts 0; occupied + vacant != total 0;
  PL vs TIGER housing mismatches 0; ZCTA nesting {'blocks_checked': 8702, 'min_share_inside_assigned_zcta': 1.0, 'blocks_below_99pct_inside': 0};
  DHC reconciliation for fully loaded ZCTAs {'zctas_checked': 15, 'housing_units_mismatches': 0, 'occupied_units_mismatches': 0}.

## Comparison with the rural and special-use cases

80835 and 80840 are recomputed with the same functions; values match the committed pilot summary:
True. 80840 is a special-use QA case, not a candidate.

| zcta | role | n_cells | stations_inside_polygon | stations_outside_within_1km | stations_outside_within_2km | stations_outside_within_5km | nearest_any_km_median | nearest_dcfc_km_median |
|---|---|---|---|---|---|---|---|---|
| 80835 | rural_comparison | 3080 | 0 | 0 | 0 | 0 | 31.272 | 33.288 |
| 80840 | special_use_qa | 535 | 0 | 19 | 26 | 33 | 3.184 | 3.789 |
| denver | study_area | 1529 | 115 | 32 | 91 | 415 | 0.864 | 1.504 |

## Frozen inputs

- `data/processed/need_ranking.csv` SHA-256 `7119916ca6c54fd7cb61c4d947d5c2438026e7120301ae0898775ae9197e5ca6` (unchanged)
- `data/processed/need_ranking_report.json` SHA-256 `5089e9602843578bdec291169427ae5605939d8d26fd4cf2ebab2e4d0d462763` (unchanged)
- `data/raw/alt_fuel_stations (Oct 15 2026).csv` SHA-256 `634dbee7c5b5d805819ab15ac412f8cf116536351e0d966dcb08191a09c47677` (unchanged)
