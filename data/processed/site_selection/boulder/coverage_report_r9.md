# Boulder citywide: H3 coverage and data-quality report (res 9)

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

- Boulder municipal boundary (all parts), State of Colorado DOLA "Municipalities (Boundaries Dissolved)" snapshot
- Area 72.537 km2; valid True; 6 polygon part(s) (largest km2: [60.0687, 6.6566, 3.7742, 1.9443, 0.0853, 0.0075]);
  33 interior ring(s) (enclaves of other jurisdictions); main part holds 82.8% of the area.
- Vintage check vs TIGER/Line 2020 place: tiger2020_area_km2 70.877, dola_area_km2 72.537, dola_not_in_tiger2020_km2 1.873, tiger2020_not_in_dola_km2 0.213, intersection_over_union 0.9713, note Differences are mostly post-2020 annexations plus small digitizing offsets; 2020 blocks nest in the 2020 place, not necessarily in the current boundary..

- Unincorporated share of the study area: 0.0%. 2020 Census-urban share of block land
  inside: 72.8%.

Municipalities intersecting the study area (DOLA):

| municipality | overlap_km2 | share_of_feature | share_of_study_area |
|---|---|---|---|
| Boulder | 72.5366 | 1.0 | 1.0 |

## ZCTAs intersecting the study area (all tiers)

7 ZCTAs intersect; 7 after excluding sliver contacts
(< 0.05 km2 and < 1% of the ZCTA: none).
Non-sliver ZCTAs by frozen Milestone 3 composite tier: not ranked 1, tier 1 5, tier 2 1.
Not ranked: ['80310']. Share of the study area in ranked ZCTAs:
98.0%. `municipalities` gives each ZCTA's own make-up.
Occupied units are 2020 PL 94-171 block counts (internal point in both the ZCTA and the study area), not estimates.

| zcta | is_anchor | tier_composite | rank_composite | special_use_flag | overlap_km2 | share_of_feature | share_of_study_area | sliver_overlap | municipalities | occupied_units_in_study_area_blocks |
|---|---|---|---|---|---|---|---|---|---|---|
| 80301 | False | 2 | 161.0 | False | 19.329 | 0.2365 | 0.2665 | False | unincorporated 76%; Boulder 24% | 6327 |
| 80304 | False | 1 | 73.0 | False | 15.1217 | 0.6436 | 0.2085 | False | Boulder 64%; unincorporated 36% | 11077 |
| 80302 | False | 1 | 33.0 | False | 12.7266 | 0.0522 | 0.1755 | False | unincorporated 95%; Boulder 5% | 9118 |
| 80305 | False | 1 | 78.0 | False | 11.5716 | 0.7614 | 0.1595 | False | Boulder 76%; unincorporated 24% | 7025 |
| 80303 | False | 1 | 55.0 | False | 10.6817 | 0.1808 | 0.1473 | False | unincorporated 82%; Boulder 18% | 10074 |
| 80503 | False | 1 | 29.0 | False | 1.6857 | 0.0069 | 0.0232 | False | unincorporated 90%; Longmont 9%; Boulder 1% | 0 |
| 80310 | False | not ranked |  |  | 1.4202 | 1.0 | 0.0196 | False | Boulder 100% | 26 |

## H3 cells (resolution 9, centre containment)

- 648 cells; duplicates 0; centres outside the study area 0.
- Study area covered by cells: 94.6%; area not covered 3.9457 km2;
  cell area outside the study area 4.925 km2. Cells crossing the study-area edge:
  207.
- Cells crossing a ZCTA boundary: 143; cells whose centre is in no ZCTA:
  0. Lookup rows 801; largest per-cell share sum 1.000001.
- Cells by centre-ZCTA tier: tier 1 463, tier 2 172, not ranked 13.
- Cells by centre municipality: Boulder 648.
- Containment sensitivity (cells): center 648, full 441, overlap 827; only `center` is used.

## Existing public stations (frozen AFDC snapshot)

- Inside the study area: 198 stations (411 L2 ports, 42 DC fast ports).
- Outside the boundary (straight line from the edge): 9 within 1 km, 14
  within 2 km, 35 within 5 km, 116 within 10 km. Neighbouring
  stations are included in every distance.
- Cell centre to nearest station, km: any min 0.016, p25 0.27, median 0.472, p75 0.827, max 2.708; DC fast min 0.027, p25 1.126, median 1.989, p75 3.663, max 6.834; Level 2 min 0.016, p25 0.271, median 0.485, p75 0.832, max 2.708.
  Cells whose nearest station is outside the study area: 82.
- Station layer `public_stations.geojson`: 314 stations within 10 km
  (116 outside the study area). Distances are WGS84 geodesic from real station
  coordinates; largest gap vs the UTM 13N search distance 0.0032 km.

## Census 2020 blocks (source resolution; no H3 allocation)

- 1444 blocks have their internal point in the study area (1966 incl. the
  2000 m context ring). Totals by internal point: P1_001N_population 108448, H1_001N_housing_units 46375, H1_002N_occupied_units 43647.
- 67 of those blocks straddle the study-area edge (1376
  occupied units), so study-area totals are block-assignment counts, not exact polygon totals.
- Checks: blocks without PL counts 0; occupied + vacant != total 0;
  PL vs TIGER housing mismatches 0; ZCTA nesting {'blocks_checked': 1959, 'min_share_inside_assigned_zcta': 1.0, 'blocks_below_99pct_inside': 0};
  DHC reconciliation for fully loaded ZCTAs {'zctas_checked': 3, 'housing_units_mismatches': 0, 'occupied_units_mismatches': 0}.

## Comparison with the rural and special-use cases

80835 and 80840 are recomputed with the same functions; values match the committed pilot summary:
True. 80840 is a special-use QA case, not a candidate.

| zcta | role | n_cells | stations_inside_polygon | stations_outside_within_1km | stations_outside_within_2km | stations_outside_within_5km | nearest_any_km_median | nearest_dcfc_km_median |
|---|---|---|---|---|---|---|---|---|
| 80835 | rural_comparison | 3080 | 0 | 0 | 0 | 0 | 31.272 | 33.288 |
| 80840 | special_use_qa | 535 | 0 | 19 | 26 | 33 | 3.184 | 3.789 |
| boulder | study_area | 648 | 198 | 9 | 14 | 35 | 0.472 | 1.989 |

## Frozen inputs

- `data/processed/need_ranking.csv` SHA-256 `7119916ca6c54fd7cb61c4d947d5c2438026e7120301ae0898775ae9197e5ca6` (unchanged)
- `data/processed/need_ranking_report.json` SHA-256 `5089e9602843578bdec291169427ae5605939d8d26fd4cf2ebab2e4d0d462763` (unchanged)
- `data/raw/alt_fuel_stations (Oct 15 2026).csv` SHA-256 `634dbee7c5b5d805819ab15ac412f8cf116536351e0d966dcb08191a09c47677` (unchanged)
