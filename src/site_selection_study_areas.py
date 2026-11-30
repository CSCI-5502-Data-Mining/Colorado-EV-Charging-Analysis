"""H3 site selection: county study areas and the Preliminary H3 Screening Rank.

Extends src/site_selection_pilot.py (same helpers, H3 resolution, centre
containment, CRS, frozen AFDC snapshot, 2020 PL 94-171 blocks) to the counties
in config/site_selection_study_areas.json:
  * Boulder County (GEOID 08013) and Denver County (GEOID 08031), official
    TIGER/Line 2020 county polygons (same vintage as the 2020 blocks), used
    as published: holes, disconnected parts, and irregular edges are kept.
  * Every H3 cell whose centre lies in the county is a county cell (so a cell
    belongs to at most one county); its equal-area share inside the county
    is recorded, and cells that only touch the county are listed separately.
  * Each county is screened and ranked independently (src/site_selection_rank.py):
    eligible cells get within-county percentile components for residential
    demand (800 m catchment of 2020 occupied housing units), charging-access
    gap (distance to the nearest public station, stations outside the county
    included), and equity context (assigned-ZCTA ACS 2020-2024), combined with
    the initial proposed weights 40/35/25 and a weight-sensitivity analysis.

The result is a "Preliminary H3 Screening Rank". It is not a siting decision:
road-network accessibility, traffic or utilization evidence, and site
feasibility are not included, and no cell is a confirmed or buildable site.
The frozen Milestone 3 ZCTA tier is carried as context only and is not an
input to the H3 score.

Usage (from the repository root, after src/fetch_site_selection_sources.py):

    python src/site_selection_study_areas.py                        # both counties, res 9
    python src/site_selection_study_areas.py --area denver_county
    python src/site_selection_study_areas.py --resolution 10        # gitignored outputs
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_selection_geo as sg  # noqa: E402
import site_selection_pilot as sp  # noqa: E402  (writers, claims, frozen-input checks)
import site_selection_rank as sr  # noqa: E402
from prepare_and_eda import clean_acs, resolve_raw  # noqa: E402

COMPARE_FIELDS = ['n_cells', 'stations_inside_polygon', 'stations_outside_within_1km',
                  'stations_outside_within_2km', 'stations_outside_within_5km',
                  'nearest_any_km_median', 'nearest_dcfc_km_median']
RANK_FIELDS = ['tier_composite', 'rank_composite', 'score_composite', 'tier_baseline',
               'special_use_flag', 'households']
EQUITY_COLS = ['median_income', 'renter_share', 'renter_cost_burden_share']
WEB_DIR = sg.ROOT / 'site-selection' / 'data'
EXTRA_CLAIMS = [
    'The Preliminary H3 Screening Rank orders cells within one county for further study only. Road-network '
    'accessibility, traffic or utilization evidence, and site feasibility (land, parking, permitting, grid '
    'capacity) are not included.',
    'The 40/35/25 demand/access/equity weights are initial proposed weights, not validated or tuned; see the '
    'weight sensitivity table.',
    'Residential demand is a catchment measure: 2020 occupied housing units in blocks whose internal point lies '
    'within the catchment radius of the cell centre. It is not an observed household count inside the cell, and '
    'overlapping catchments are never summed into county totals.',
    'Equity context is the assigned (centre) ZCTA ACS 2020-2024 5-year value applied to every cell in that ZCTA; '
    'it does not vary within a ZCTA and carries ACS margins of error.',
    'The frozen Milestone 3 ZCTA tier is shown as context only; it is not an input to the H3 score or rank.',
]


def _ranking_attrs(ranking: pd.DataFrame) -> pd.DataFrame:
    r = ranking.astype({'zcta': str})[['zcta'] + RANK_FIELDS].copy()
    return r.rename(columns={'households': 'acs2024_households_m3'})


def _geom_profile(geom, geom_area) -> dict:
    """Structure of the source-CRS geometry; part areas from its equal-area (metre) projection `geom_area`."""
    parts = [p for p in getattr(geom, 'geoms', [geom]) if not p.is_empty]
    area_parts = [p for p in getattr(geom_area, 'geoms', [geom_area]) if not p.is_empty]
    return {'valid': bool(geom.is_valid), 'polygon_parts': len(parts),
            'interior_rings': sum(len(p.interiors) for p in parts),
            'vertices': int(shapely.get_num_coordinates(geom)),
            'largest_parts_km2': [round(p.area / 1e6, 4) for p in sorted(area_parts, key=lambda p: -p.area)[:6]]}


def _stats(s: pd.Series) -> dict:
    s = pd.Series(s).dropna()
    return {'min': round(float(s.min()), 3), 'p25': round(float(s.quantile(.25)), 3),
            'median': round(float(s.median()), 3), 'p75': round(float(s.quantile(.75)), 3),
            'max': round(float(s.max()), 3)} if len(s) else {}


def equity_table(acs_csv: Path, b25070: pd.DataFrame, min_hh: int) -> pd.DataFrame:
    """ZCTA-level ACS 2020-2024 equity indicators (existing Milestone 2/3 extracts).

    Indicators are set to missing where the ZCTA has fewer than min_hh ACS
    households (the Milestone 3 household floor) or the estimate is missing.
    """
    acs = clean_acs(acs_csv, {})
    t = acs[['zcta', 'households', 'median_income', 'renter_share']].merge(
        b25070[['zcta', 'renter_cost_burden_share']], on='zcta', how='left')
    t['acs_below_household_floor'] = ~(t['households'] >= min_hh)
    t.loc[t['acs_below_household_floor'], EQUITY_COLS] = np.nan
    return t.rename(columns={'households': 'acs_households'})


def comparison_metrics(zctas, codes_roles: dict, stations, res, contain, crs, buffers) -> pd.DataFrame:
    """Recompute 80835 / 80840 descriptors with the pilot functions."""
    sel = sg.select_zctas(zctas, list(codes_roles))
    sel['pilot_role'] = sel['zcta'].map(codes_roles)
    cells = sg.build_h3_cells(sel, res, contain, crs['area'])
    for label, mask in [('any', slice(None)), ('dcfc', stations['dcfc_ports'].fillna(0) > 0)]:
        d = sg.nearest_station_distances(cells, stations.loc[mask], crs['distance'], label)
        cells = cells.merge(d.drop(columns=f'_{label}_projected_km'), on='h3_index')
    prox = sg.station_proximity(sel, stations, buffers, crs['distance'])
    g = cells.groupby('source_zcta').agg(n_cells=('h3_index', 'size'),
                                         nearest_any_km_median=('nearest_any_km', 'median'),
                                         nearest_dcfc_km_median=('nearest_dcfc_km', 'median'))
    out = prox.merge(g.reset_index().rename(columns={'source_zcta': 'zcta'}), on='zcta')
    out.insert(1, 'role', out['zcta'].map(codes_roles))
    return out


def boundary_cells(county4326, cells: gpd.GeoDataFrame, res: int, area_crs) -> pd.DataFrame:
    """Every cell that crosses the county edge: county cells (centre inside) whose
    area is partly outside, plus touching cells whose centre is outside (not
    county cells; they belong to the neighbouring county)."""
    touching = set(sg.h3_cells_for_polygon(county4326, res, 'overlap'))
    inside = set(cells['h3_index'])
    cand = sorted(touching | inside)
    g = gpd.GeoDataFrame({'h3_index': cand}, geometry=[sg.cell_polygon(c) for c in cand], crs=4326).to_crs(area_crs)
    county = gpd.GeoSeries([county4326], crs=4326).to_crs(area_crs).iloc[0]
    g['share_in_county'] = (g.intersection(county).area / g.area).round(6)
    g['centre_in_county'] = g['h3_index'].isin(inside)
    g = g[(g['share_in_county'] > 0) & (g['share_in_county'] < 0.999999)]
    g['role'] = np.where(g['centre_in_county'], 'county_cell_partly_outside', 'neighbour_cell_partly_inside')
    g['area_inside_county_m2'] = (g['share_in_county'] * g.area).round(1)
    return pd.DataFrame(g.drop(columns='geometry')).reset_index(drop=True)


def run_county(name, spec, ctx):
    cfg, scfg = ctx['cfg'], ctx['scfg']
    crs, res, contain, sc = cfg['crs'], cfg['h3_resolution'], cfg['h3_containment'], scfg['screening']
    out = sg.OUT_DIR / name
    out.mkdir(parents=True, exist_ok=True)
    interim = sg.INTERIM_DIR / name
    interim.mkdir(parents=True, exist_ok=True)
    sfx = f'_r{res}'
    zctas, munis, stations = ctx['zctas'], ctx['munis'], ctx['stations']
    geoid = spec['county_geoid']
    rep = {'study_area': name, 'label': spec['label'], 'county_geoid': geoid, 'h3_resolution': res,
           'containment': contain, 'screening_label': sc['label'],
           'claims_not_made': sp.CLAIMS_NOT_MADE + EXTRA_CLAIMS}

    # ---- 1. Official county polygon ------------------------------------------
    county = sg.load_county(ctx['county_zip'], geoid)
    cg = county.geometry.iloc[0]
    c5 = gpd.GeoSeries([cg], crs=county.crs).to_crs(crs['area']).iloc[0]
    c4326 = gpd.GeoSeries([cg], crs=county.crs).to_crs(4326).iloc[0]
    sg.check_distance_crs_extent(gpd.GeoDataFrame(geometry=[c4326], crs=4326), crs['distance'])
    rep['boundary'] = {'source': scfg['county_boundaries']['source'], 'vintage': scfg['county_boundaries']['vintage'],
                       'file': scfg['county_boundaries']['file'], 'url': scfg['county_boundaries']['url'],
                       'geoid': geoid, 'name': county['namelsad'].iloc[0],
                       'aland_m2': int(county['aland'].iloc[0]), 'awater_m2': int(county['awater'].iloc[0]),
                       'area_km2_epsg5070': round(c5.area / 1e6, 4), **_geom_profile(cg, c5), 'simplified': False}
    sp.write_geojson(gpd.GeoDataFrame({'county_geoid': [geoid], 'name': [county['namelsad'].iloc[0]]},
                                      geometry=[c4326], crs=4326), out / 'study_area_boundary.geojson')

    # ---- 2. Census blocks: county + catchment ring (source resolution) -------
    radii = [sc['catchment_radius_m']] + list(sc['catchment_radius_sensitivity_m'])
    ring = c5.buffer(max(radii) + 100)
    mask = gpd.GeoSeries([ring], crs=crs['area']).to_crs(4269).iloc[0]
    blk = {}
    blocks = sg.standardize_blocks(gpd.read_file(ctx['block_zip'], mask=mask, engine='pyogrio'))
    blocks = sg.merge_block_counts(blocks, ctx['pl'], blk)
    blocks = sg.assign_blocks_to_zcta(blocks, zctas)
    blocks['in_county'] = blocks['block_geoid'].str[:5] == geoid
    in_c = blocks[blocks['in_county']]
    rep['boundary']['block_alignment'] = sg.county_block_alignment(cg, in_c, crs['area'])
    sp.write_gpkg(blocks, interim / 'census_blocks_2020.gpkg', 'census_blocks_2020')  # resolution-independent

    # ---- 3. H3 cells (centre in county) + boundary accounting -----------------
    cells = sg.build_area_cells(c4326, name, res, contain)
    g5 = cells[['h3_index', 'geometry']].to_crs(crs['area'])
    cells['share_in_county'] = (g5.intersection(c5).area / g5.area).round(6).to_numpy()
    cov = sg.zcta_cell_coverage(c4326, cells.geometry, crs['area'])
    bcells = boundary_cells(c4326, cells, res, crs['area'])
    bcells.to_csv(out / f'county_boundary_cells{sfx}.csv', index=False)
    nb = bcells[bcells['role'] == 'neighbour_cell_partly_inside']
    rep['h3'] = {'cells': int(len(cells)), 'duplicates': int(cells['h3_index'].duplicated().sum()),
                 'centres_outside_county': int(sum(not c4326.covers(shapely.Point(x, y))
                                                   for x, y in zip(cells['center_lon'], cells['center_lat']))),
                 **{k.replace('zcta', 'county'): v for k, v in cov.items()},
                 'county_cells_partly_outside': int((bcells['role'] == 'county_cell_partly_outside').sum()),
                 'neighbour_cells_partly_inside_not_counted': int(len(nb)),
                 'county_area_in_neighbour_cells_km2': round(float(nb['area_inside_county_m2'].sum()) / 1e6, 4),
                 'membership_rule': 'a cell belongs to the county holding its centre (exactly one county per cell)',
                 'containment_sensitivity_cells': {m: len(sg.h3_cells_for_polygon(c4326, res, m))
                                                   for m in sg.CONTAINMENT_MODES}}

    # ---- 4. Water share, residential catchment, station access ----------------
    cells['water_share'] = sg.water_share(cells, blocks[blocks['aland_m2'] == 0], crs['area']).round(6).to_numpy()
    cpts = sg.cell_centers(cells).to_crs(crs['distance']).geometry
    cxy = np.column_stack([cpts.x.to_numpy(), cpts.y.to_numpy()])
    bpts = gpd.GeoSeries(gpd.points_from_xy(blocks['intpt_lon'], blocks['intpt_lat']), crs=4269).to_crs(crs['distance'])
    bxy = np.column_stack([bpts.x.to_numpy(), bpts.y.to_numpy()])
    bunits = blocks['H1_002N'].to_numpy(dtype=float)
    catch = {}
    for r in radii:
        u, n, idx = sr.catchment_sums(cxy, bxy, bunits, r)
        catch[r] = (u, n, idx)
    base_r = sc['catchment_radius_m']
    cells['catchment_occupied_units'] = catch[base_r][0].astype(int)
    cells['catchment_blocks'] = catch[base_r][1]
    for r in sc['catchment_radius_sensitivity_m']:
        cells[f'catchment_occupied_units_{int(r)}m'] = catch[r][0].astype(int)
    st = stations.copy()
    st_in, _ = sg.attach_polygon_zcta(st[['station_id', 'geometry']], county.rename(columns={'geoid': 'county'}),
                                      'station_id', 'station_county', key='county')
    st = st.merge(st_in[['station_id', 'station_county']], on='station_id')
    st['inside_county'] = st['station_county'] == geoid
    for label, m in [('any', slice(None)), ('dcfc', st['dcfc_ports'].fillna(0) > 0),
                     ('l2', st['l2_ports'].fillna(0) > 0)]:
        d = sg.nearest_station_distances(cells, st.loc[m], crs['distance'], label)
        cells = cells.merge(d.drop(columns=[f'nearest_{label}_zcta', f'_{label}_projected_km']), on='h3_index',
                            how='left')
    inside_ids = set(st.loc[st['inside_county'], 'station_id'])
    cells['nearest_any_outside_county'] = ~cells['nearest_any_station_id'].isin(inside_ids)
    reach = scfg['station_layer_reach_m']
    st5 = st.to_crs(crs['distance'])
    cd = gpd.GeoSeries([c5], crs=crs['area']).to_crs(crs['distance']).iloc[0]
    st['distance_to_county_km'] = (st5.distance(cd) / 1000).round(3).to_numpy()
    nearest_ids = set(cells[['nearest_any_station_id', 'nearest_dcfc_station_id', 'nearest_l2_station_id']]
                      .stack().dropna().astype(str))
    # Stations within reach of the county, plus every station that is the nearest one for some county cell.
    layer = st[(st['distance_to_county_km'] <= reach / 1000) | st['station_id'].isin(nearest_ids)].copy()
    layer = layer.sort_values('station_id', key=lambda s: s.str.zfill(12))
    sp.write_geojson(layer.drop(columns=['station_county']), out / f'public_stations{sfx}.geojson')
    prox = sg.station_proximity(gpd.GeoDataFrame({'county': [name]}, geometry=[c5], crs=crs['area']), st,
                                cfg['station_buffers_m'], crs['distance'], id_col='county').iloc[0]

    # ---- 5. ZCTA assignment, context, equity -------------------------------
    lookup = sg.build_cell_zcta_lookup(cells, zctas, crs['area'], ctx['zcta_attrs'], source_col=None)
    cz = lookup.loc[lookup['center_in_zcta'], ['h3_index', 'zcta', 'zcta_tier_composite', 'zcta_rank_composite',
                                               'zcta_special_use_flag']]
    cz = cz.rename(columns={'zcta': 'assigned_zcta', 'zcta_tier_composite': 'm3_tier_context',
                            'zcta_rank_composite': 'm3_rank_context', 'zcta_special_use_flag': 'm3_special_use_context'})
    summ = sg.summarize_lookup(lookup, flag_col='center_in_zcta', share_name='share_in_assigned_zcta')
    cm, _ = sg.attach_polygon_zcta(sg.cell_centers(cells)[['h3_index', 'geometry']], munis, 'h3_index',
                                   'municipality', key='municipality')
    cells = (cells.merge(cz, on='h3_index', how='left').merge(summ, on='h3_index', how='left')
             .merge(cm[['h3_index', 'municipality']], on='h3_index', how='left'))
    cells['municipality'] = cells['municipality'].fillna('unincorporated')
    cells = cells.merge(ctx['equity'].rename(columns={'zcta': 'assigned_zcta'}), on='assigned_zcta', how='left')
    lookup.insert(1, 'h3_resolution', res)
    lookup.to_csv(out / f'h3_zcta_lookup{sfx}.csv', index=False)

    # ---- 6. Screening: eligibility, components, rank, sensitivity -------------
    scr = sr.screen(cells, sc)
    e = scr[scr['eligible']]
    comp = e[['demand_score', 'access_score', 'equity_score']].rename(columns=lambda c: c[:-6])
    sens, rng, k10 = sr.weight_sensitivity(comp, e['h3_index'], sc['weights'], sc['sensitivity_weights'],
                                           sc['top_n'])
    scr = scr.join(rng)
    alt_rows = []
    for r in sc['catchment_radius_sensitivity_m']:
        alt = comp.copy()
        alt['demand'] = sr.pct_rank(e[f'catchment_occupied_units_{int(r)}m'])
        ar = sr.score_and_rank(alt, sc['weights'], e['h3_index'])['rank']
        alt_rows.append({'variant': f'catchment radius {int(r)} m (eligible set fixed)', 'n_ranked': int(len(ar)),
                         'spearman_vs_base': round(float(e['screening_rank'].astype(float).corr(ar, method='spearman')), 4),
                         f'top{sc["top_n"]}_overlap': int(len(set(e.index[e['screening_rank'] <= sc['top_n']])
                                                           & set(ar.index[ar <= sc['top_n']])))})
    for floor in sc['min_catchment_sensitivity']:
        alt = sr.screen(cells, {**sc, 'min_catchment_occupied_units': floor})
        both = alt['eligible'] & scr['eligible']
        alt_rows.append({'variant': f'demand floor {floor} occupied units', 'n_ranked': int(alt['eligible'].sum()),
                         'spearman_vs_base': round(float(scr.loc[both, 'screening_rank'].astype(float)
                                                         .corr(alt.loc[both, 'screening_rank'].astype(float),
                                                               method='spearman')), 4),
                         f'top{sc["top_n"]}_overlap': int(len(set(scr.index[scr['screening_rank'] <= sc['top_n']])
                                                           & set(alt.index[alt['screening_rank'] <= sc['top_n']])))})
    sens.to_csv(out / f'weight_sensitivity{sfx}.csv', index=False)

    # ---- 7. County aggregates (no double counting) ---------------------------
    idx = catch[base_r][2]
    uni = sr.union_units(idx, bunits, mask=scr['eligible'].to_numpy())
    covered = np.unique(np.concatenate([i for i, m in zip(idx, scr['eligible']) if m])) if scr['eligible'].any() \
        else np.array([], int)
    in_cov = blocks['in_county'].to_numpy()[covered]
    rep['county_totals'] = {
        'blocks_in_county': int(len(in_c)), 'occupied_units_in_county_2020': int(in_c['H1_002N'].sum()),
        'housing_units_in_county_2020': int(in_c['H1_001N'].sum()), 'population_in_county_2020': int(in_c['P1_001N'].sum()),
        'eligible_catchment_union': {
            'unique_blocks': uni['unique_blocks'], 'occupied_units': uni['occupied_units'],
            'occupied_units_in_county': int(bunits[covered][in_cov].sum()),
            'occupied_units_outside_county': int(bunits[covered][~in_cov].sum()),
            'share_of_county_occupied_units': round(float(bunits[covered][in_cov].sum())
                                                    / max(in_c['H1_002N'].sum(), 1), 4)},
        'sum_of_eligible_cell_catchments_not_a_total': uni['sum_of_cell_catchments_not_a_total'],
        'note': 'County totals count each 2020 block once (by its county code). Cell catchments overlap, so their '
                'sum is shown only to quantify the overlap and is never used as a total.'}
    rep['blocks'] = {**blk, 'context_blocks_read': int(len(blocks)), 'blocks_outside_all_zctas':
                     int(blocks['zcta_2020'].isna().sum())}

    # ---- 8. ZCTAs intersecting the county (all tiers, context) ---------------
    zi = sg.polygon_intersections(c5, zctas, 'zcta', crs['area'])
    sl = scfg['sliver_overlap']
    zi['sliver_overlap'] = (zi['overlap_km2'] < sl['max_km2']) & (zi['share_of_feature'] < sl['max_share_of_zcta'])
    zi = zi.merge(_ranking_attrs(ctx['ranking']), on='zcta', how='left')
    zi['in_need_ranking'] = zi['tier_composite'].notna()
    zi['m3_not_rankable'] = zi['zcta'].isin(ctx['not_rankable'])
    ce = scr.groupby('assigned_zcta').agg(county_cells=('h3_index', 'size'), eligible_cells=('eligible', 'sum'),
                                          best_screening_rank=('screening_rank', 'min'))
    zi = zi.merge(ce.rename_axis('zcta').reset_index(), on='zcta', how='left')
    zi = zi.round({'overlap_km2': 4, 'feature_km2': 4, 'share_of_feature': 4, 'share_of_study_area': 4})
    zi.to_csv(out / f'zctas_intersecting{sfx}.csv', index=False)
    sp.write_gpkg(zctas.merge(zi, on='zcta'), interim / f'zctas_intersecting{sfx}.gpkg', 'zctas_intersecting')

    # ---- 9. Write screening tables -------------------------------------------
    scr['screening_label'] = sc['label']
    scr['in_top10pct'] = scr['screening_rank'] <= k10
    n_ranked = int(scr['eligible'].sum())
    scr['priority_group'] = sr.priority_group(scr['screening_rank'], n_ranked) if n_ranked else pd.NA
    order = ['h3_index', 'h3_resolution', 'screening_rank', 'n_ranked', 'priority_group', 'screening_score', 'demand_score',
             'access_score', 'equity_score', 'eligible', 'ineligibility_reason', 'catchment_occupied_units',
             'catchment_blocks'] + [f'catchment_occupied_units_{int(r)}m' for r in sc['catchment_radius_sensitivity_m']] + [
        'nearest_any_km', 'nearest_any_station_id', 'nearest_any_outside_county', 'nearest_dcfc_km',
        'nearest_dcfc_station_id', 'nearest_l2_km', 'nearest_l2_station_id', 'assigned_zcta',
        'share_in_assigned_zcta', 'n_overlapping_zctas', 'crosses_zcta_boundary', 'municipality', 'acs_households',
        'acs_below_household_floor', 'median_income', 'renter_share', 'renter_cost_burden_share',
        'equity_indicators_available', 'equity_imputed', 'm3_tier_context', 'm3_rank_context',
        'm3_special_use_context', 'rank_min_across_weights', 'rank_max_across_weights', 'scenarios_in_top10pct',
        'in_top10pct', 'share_in_county', 'water_share', 'center_lat', 'center_lon', 'cell_area_m2',
        'screening_label']
    leaked = [c for c in order if c.lower() in sg.FORBIDDEN_CELL_COLUMNS]
    if leaked:
        raise AssertionError(f'H3 table must not carry in-cell demand columns: {leaked}')
    table = pd.DataFrame(scr[order]).sort_values(['screening_rank', 'h3_index'], na_position='last')
    round_cols = {'screening_score': 6, 'demand_score': 6, 'access_score': 6, 'equity_score': 6,
                  'renter_share': 4, 'renter_cost_burden_share': 4}
    table = table.round(round_cols)
    table.to_csv(out / f'h3_screening{sfx}.csv', index=False)
    sp.write_gpkg(gpd.GeoDataFrame(table.merge(cells[['h3_index', 'geometry']], on='h3_index'), geometry='geometry',
                                   crs=4326), interim / f'h3_screening{sfx}.gpkg', 'h3_screening')

    # ---- 10. Report ------------------------------------------------------------
    eligible = scr[scr['eligible']]
    rep['screening'] = {
        'weights': sc['weights'], 'weights_status': sc['weights_status'],
        'catchment_radius_m': base_r, 'min_catchment_occupied_units': sc['min_catchment_occupied_units'],
        'normalization': 'within-county percentile rank over eligible cells (average ranks; (rank-1)/(n-1); '
                         'same rule as the frozen Milestone 3 ranking)',
        'catchment': f'2020 PL 94-171 H1_002N in blocks whose internal point is within {base_r} m (straight line) '
                     'of the cell centre, including blocks outside the county',
        'access_gap': 'geodesic distance from cell centre to the nearest existing public AFDC station (any level), '
                      'stations outside the county included',
        'equity': 'mean of within-county percentiles of assigned-ZCTA ACS 2020-2024: lower median income, higher '
                  'renter share, higher renter cost burden (B25070 >= 30%)',
        'eligibility': {'membership': 'cell centre inside the county polygon',
                        'mostly_outside_county': f'less than {sc["min_share_in_county"]:.0%} of the cell area inside the county',
                        'mostly_water': f'water-only 2020 blocks cover > {sc["max_water_share"]:.0%} of the cell',
                        'low_residential_catchment': f'< {sc["min_catchment_occupied_units"]} occupied units within '
                                                     f'{base_r} m (low-demand rule)'},
        'missing_data': {'equity': f'ZCTA indicators are missing when ACS households < {sc["equity_min_acs_households"]}'
                                   ' or the estimate is missing; the equity score averages the available indicators, '
                                   'and a cell with none gets the neutral 0.5 (equity_imputed = true)',
                         'access': 'never missing (statewide station search)',
                         'demand': 'never missing (0 when no block is in the catchment)'},
        'tie_break': 'score desc, then demand desc, then access desc, then h3_index asc',
        'cells_in_county': int(len(scr)), 'n_ranked': int(len(eligible)),
        'ineligible_by_reason': scr['ineligibility_reason'].value_counts().to_dict(),
        'equity_imputed_cells': int(eligible['equity_imputed'].sum()),
        'equity_partial_cells': int((eligible['equity_indicators_available'].between(1, 2)).sum()),
        'score_stats': _stats(eligible['screening_score']),
        'component_correlation_spearman': eligible[['demand_score', 'access_score', 'equity_score']]
        .corr(method='spearman').round(3).to_dict(),
        'top10pct_size': k10,
        'top10pct_stable_under_all_weights': int((eligible['scenarios_in_top10pct'] == len(sc['sensitivity_weights']) + 1).sum()),
        'weight_sets_tested': len(sc['sensitivity_weights']) + 1,
        'scenarios_in_top10pct_note': 'Count of the tested weight sets (base + alternatives) that place the cell in the '
                                      'county top 10%. A sensitivity result, not a probability that the cell is a '
                                      'correct or suitable location.',
        'priority_groups': sr.priority_group_bands(len(eligible)) if len(eligible) else [],
        'priority_groups_note': 'Display grouping: equal-size bands (quintiles) of the within-county rank, the same '
                                'classes as the county map figure. Not a separate score.',
        'weight_sensitivity': json.loads(sens.to_json(orient='records')),
        'other_sensitivity': alt_rows,
        'eligibility_sensitivity': {str(f): int(sr.eligibility(cells, f, sc['max_water_share'], sc['min_share_in_county'])[0].sum())
                                    for f in [sc['min_catchment_occupied_units']] + list(sc['min_catchment_sensitivity'])},
        'top_cells': json.loads(table[table['eligible']].head(sc['top_n'])[[
            'screening_rank', 'h3_index', 'screening_score', 'demand_score', 'access_score', 'equity_score',
            'catchment_occupied_units', 'nearest_any_km', 'assigned_zcta', 'm3_tier_context', 'municipality',
            'rank_min_across_weights', 'rank_max_across_weights']].to_json(orient='records'))}
    rep['stations'] = {
        'inside_county': int(prox['stations_inside_polygon']), 'l2_ports_inside': int(prox['l2_ports_inside_polygon']),
        'dcfc_ports_inside': int(prox['dcfc_ports_inside_polygon']),
        **{k: int(v) for k, v in prox.items() if k.startswith(('stations_outside', 'dcfc_stations_outside'))},
        'station_layer_rows': int(len(layer)), 'station_layer_outside_county': int((~layer['inside_county']).sum()),
        'eligible_cells_nearest_station_outside_county': int(eligible['nearest_any_outside_county'].sum()),
        'nearest_any_km_eligible': _stats(eligible['nearest_any_km'])}
    rep['zctas_intersecting'] = {
        'total': int(len(zi)), 'non_sliver': int((~zi['sliver_overlap']).sum()),
        'sliver_overlaps': sorted(zi.loc[zi['sliver_overlap'], 'zcta']),
        'by_tier_non_sliver': {('not ranked' if pd.isna(t) else f'tier {int(t)}'): int(n) for t, n in
                               zi.loc[~zi['sliver_overlap'], 'tier_composite'].value_counts(dropna=False)
                               .sort_index().items()}}
    rep['comparison'] = ctx['comparison_records']
    rep['outputs'] = {f'{name}/{q.name}': q.stat().st_size for q in sorted(out.glob('*'))
                      if q.is_file() and not q.name.startswith('coverage_report')
                      and (sfx in q.name or not any(f'_r{r}.' in q.name for r in (9, 10)))}
    if ctx['make_map']:
        import site_selection_map
        fig = sp.FIGURE_DIR / (spec['map_figure'] if res == 9 else spec['map_figure'].replace('.png', f'{sfx}.png'))
        site_selection_map.draw_county_screening(fig, spec['label'], c5, zctas.merge(zi, on='zcta'), munis,
                                                 cells[['h3_index', 'geometry']].merge(table, on='h3_index'),
                                                 layer, rep)
        rep['outputs'][f'figures/{fig.name}'] = fig.stat().st_size
    return rep, zi, table, layer, c4326, sens


def web_asset(name, spec, rep, table, layer, c4326, zi, ctx) -> dict:
    """Compact per-county JSON for site-selection.html (cell boundaries are rebuilt
    client-side from H3 IDs with h3-js; ineligible cells are H3-compacted)."""
    sc = ctx['scfg']['screening']
    e = table[table['eligible']].sort_values('screening_rank')
    col = lambda s, nd=None: [None if pd.isna(v) else (round(float(v), nd) if nd is not None else v)  # noqa: E731
                              for v in s.tolist()]
    cells = {'h3': e['h3_index'].tolist(), 'rank': e['screening_rank'].astype(int).tolist(),
             'score': col(e['screening_score'], 4), 'demand': col(e['demand_score'], 4),
             'access': col(e['access_score'], 4), 'equity': col(e['equity_score'], 4),
             'units': e['catchment_occupied_units'].astype(int).tolist(), 'km': col(e['nearest_any_km'], 3),
             'station': e['nearest_any_station_id'].tolist(),
             'outside': e['nearest_any_outside_county'].astype(bool).tolist(),
             'dcfc_km': col(e['nearest_dcfc_km'], 3), 'zcta': col(e['assigned_zcta']),
             'muni': e['municipality'].tolist(), 'eq_n': e['equity_indicators_available'].astype(int).tolist(),
             'rmin': e['rank_min_across_weights'].astype(int).tolist(),
             'rmax': e['rank_max_across_weights'].astype(int).tolist(),
             'group': e['priority_group'].astype(int).tolist(),
             't10': e['scenarios_in_top10pct'].astype(int).tolist()}
    inel = []
    for reason, g in table[~table['eligible']].groupby('ineligibility_reason'):
        inel.append({'reason': reason, 'n_cells': int(len(g)), 'cells': sorted(h3.compact_cells(g['h3_index'].tolist()))})
    zc = {}
    for z, g in table.dropna(subset=['assigned_zcta']).groupby('assigned_zcta'):
        r = g.iloc[0]
        zc[z] = {'tier': None if pd.isna(r['m3_tier_context']) else int(r['m3_tier_context']),
                 'm3_rank': None if pd.isna(r['m3_rank_context']) else int(r['m3_rank_context']),
                 'income': None if pd.isna(r['median_income']) else int(r['median_income']),
                 'renter': None if pd.isna(r['renter_share']) else round(float(r['renter_share']), 4),
                 'burden': None if pd.isna(r['renter_cost_burden_share']) else round(float(r['renter_cost_burden_share']), 4),
                 'hh': None if pd.isna(r['acs_households']) else int(r['acs_households'])}
    st = layer.sort_values('station_id', key=lambda s: s.str.zfill(12))
    stations = {'id': st['station_id'].tolist(), 'name': st['station_name'].fillna('').tolist(),
                'lat': col(st['latitude'], 6), 'lon': col(st['longitude'], 6),
                'l2': [int(v) if pd.notna(v) else None for v in st['l2_ports']],
                'dcfc': [int(v) if pd.notna(v) else None for v in st['dcfc_ports']],
                'type': st['charger_type'].tolist(), 'network': st['ev_network'].fillna('').tolist(),
                'inside': st['inside_county'].astype(bool).tolist(), 'km_out': col(st['distance_to_county_km'], 3)}
    s = rep['screening']
    meta = {'county': spec['label'], 'geoid': spec['county_geoid'], 'slug': spec['web_slug'], 'label': sc['label'],
            'h3_resolution': rep['h3_resolution'], 'n_cells': s['cells_in_county'], 'n_ranked': s['n_ranked'],
            'ineligible_by_reason': s['ineligible_by_reason'], 'weights': s['weights'],
            'weights_status': s['weights_status'], 'catchment_radius_m': sc['catchment_radius_m'],
            'min_catchment_units': sc['min_catchment_occupied_units'], 'max_water_share': sc['max_water_share'],
            'min_share_in_county': sc['min_share_in_county'],
            'top10pct_size': s['top10pct_size'], 'weight_sensitivity': s['weight_sensitivity'],
            'weight_sets_tested': s['weight_sets_tested'],
            'top10pct_stable_under_all_weights': s['top10pct_stable_under_all_weights'],
            'priority_groups': s['priority_groups'],
            'county_totals': rep['county_totals'], 'stations': rep['stations'],
            'boundary': {k: rep['boundary'][k] for k in ('source', 'vintage', 'geoid', 'name', 'polygon_parts',
                                                         'interior_rings', 'area_km2_epsg5070')},
            'vintages': {'county boundary': 'TIGER/Line 2020 county', 'residential demand': '2020 Census PL 94-171 '
                         'H1_002N (blocks)', 'equity context': 'ACS 2020-2024 5-year, ZCTA (B19013, B25003, B25070)',
                         'stations': 'AFDC snapshot 2026-10-15 (public, existing, electric)',
                         'ZCTA boundaries / M3 tier': 'TIGER/Line 2020 ZCTA5; frozen Milestone 3 tier (context only)',
                         'H3': f'h3 v4, resolution {rep["h3_resolution"]}'},
            'limitations': EXTRA_CLAIMS[:3] + [sp.CLAIMS_NOT_MADE[0], sp.CLAIMS_NOT_MADE[3], sp.CLAIMS_NOT_MADE[5]],
            'generated_from': 'src/site_selection_study_areas.py'}
    asset = {'meta': meta, 'cells': cells, 'ineligible': inel, 'zctas': zc, 'stations': stations,
             'boundary': shapely.geometry.mapping(shapely.set_precision(c4326, 1e-6))}
    WEB_DIR.mkdir(parents=True, exist_ok=True)
    path = WEB_DIR / f'{spec["web_slug"]}_r{rep["h3_resolution"]}.json'
    path.write_text(json.dumps(asset, separators=(',', ':'), allow_nan=False))
    return {'file': sg.repo_relative(path), 'bytes': path.stat().st_size}


def render_markdown(rep: dict, zi: pd.DataFrame, table: pd.DataFrame, shared: dict) -> str:
    b, h, s, st, ct = rep['boundary'], rep['h3'], rep['screening'], rep['stations'], rep['county_totals']
    sens = pd.DataFrame(s['weight_sensitivity'])
    other = pd.DataFrame(s['other_sensitivity'])
    top = pd.DataFrame(s['top_cells'])
    zt = zi[~zi['sliver_overlap']][['zcta', 'tier_composite', 'overlap_km2', 'share_of_feature', 'county_cells',
                                     'eligible_cells', 'best_screening_rank']].copy()
    zt['tier_composite'] = zt['tier_composite'].map(lambda t: 'not ranked' if pd.isna(t) else int(t))
    zt['best_screening_rank'] = zt['best_screening_rank'].map(lambda r: '' if pd.isna(r) else int(r))
    fmt = lambda d: ', '.join(f'{k} {v}' for k, v in d.items())  # noqa: E731
    al = b['block_alignment']
    return f"""# {rep['label']}: {rep['screening_label']} and H3 coverage report (res {rep['h3_resolution']})

Generated {shared['generated_utc']} by `src/site_selection_study_areas.py`. Machine-readable:
`coverage_report_r{rep['h3_resolution']}.json`. Ranked table: `h3_screening_r{rep['h3_resolution']}.csv`.

> **{rep['screening_label']}.** A within-county screening order for further study, not a siting decision. It
> excludes road-network accessibility, traffic or utilization evidence, and site feasibility. No ranked cell is
> a confirmed or buildable site.

## What this report does not claim

{chr(10).join('- ' + c for c in rep['claims_not_made'])}

## County boundary

- {b['name']} (GEOID {b['geoid']}), {b['source']}, {b['vintage']}. File `{b['file']}`.
- Area {b['area_km2_epsg5070']} km2 (EPSG:5070; ALAND + AWATER = {(b['aland_m2'] + b['awater_m2']) / 1e6:.2f} km2);
  valid {b['valid']}; {b['polygon_parts']} part(s) (km2: {b['largest_parts_km2']}); {b['interior_rings']} hole(s);
  {b['vertices']:,} vertices; not simplified.
- Alignment with its {al['blocks']:,} 2020 blocks: block union {al['block_union_km2']} km2, symmetric difference
  {al['symmetric_difference_km2']} km2.

## H3 cells and boundary handling

- {h['cells']:,} res-{rep['h3_resolution']} cells have their centre in the county ({h['membership_rule']}); duplicates
  {h['duplicates']}; centres outside {h['centres_outside_county']}.
- Cells cover {h['share_of_county_covered_by_cells']:.1%} of the county; {h['county_area_not_covered_km2']} km2 of the
  county lies in {h['neighbour_cells_partly_inside_not_counted']} neighbouring cells (centre outside, not counted);
  {h['county_cells_partly_outside']} county cells extend partly outside ({h['cell_area_outside_county_km2']} km2).
  Every edge cell is listed with its area share in `county_boundary_cells_r{rep['h3_resolution']}.csv`.
- Containment sensitivity (cells): {fmt(h['containment_sensitivity_cells'])}; only `center` is used.

## Screening method

- Weights: {fmt(s['weights'])}. {s['weights_status']}
- Normalization: {s['normalization']}.
- Demand (catchment): {s['catchment']}.
- Access gap: {s['access_gap']}.
- Equity context: {s['equity']}.
- Eligibility: {fmt(s['eligibility'])}.
- Missing data: {fmt(s['missing_data'])}.
- Ties: {s['tie_break']}.

## Results

- {s['cells_in_county']:,} county cells; **{s['n_ranked']:,} eligible and ranked 1 to {s['n_ranked']:,}**; ineligible:
  {fmt(s['ineligible_by_reason'])}. Eligible cells with imputed equity: {s['equity_imputed_cells']}; with partial
  equity data: {s['equity_partial_cells']}.
- Score: {fmt(s['score_stats'])}. Top 10% = {s['top10pct_size']} cells; {s['top10pct_stable_under_all_weights']} of
  them stay in the top 10% under all {len(sens) + 1} weight sets (`scenarios_in_top10pct`; a sensitivity result, not a
  probability of correctness).
- Priority groups (display only, quintiles of the rank; same classes as the map):
  {'; '.join(f"group {g['group']} ranks {g['rank_min']:,}-{g['rank_max']:,}" for g in s['priority_groups'])}.
- Eligible cells under other demand floors: {fmt(s['eligibility_sensitivity'])} (base {list(s['eligibility_sensitivity'])[0]}).

Top {len(top)} cells (component scores are within-county percentiles; rank range is across all weight sets):

{sp._md_table(top)}

## Weight sensitivity (eligible set fixed)

{sp._md_table(sens)}

Other sensitivity checks:

{sp._md_table(other)}

## County totals (no double counting)

- 2020 in-county totals (each block once): {ct['blocks_in_county']:,} blocks, {ct['occupied_units_in_county_2020']:,}
  occupied units, {ct['housing_units_in_county_2020']:,} housing units, {ct['population_in_county_2020']:,} people.
- Union of eligible-cell catchments: {fmt(ct['eligible_catchment_union'])}.
- Sum of overlapping eligible-cell catchments (not a total): {ct['sum_of_eligible_cell_catchments_not_a_total']:,}.

## Existing public stations (frozen AFDC snapshot)

- Inside the county: {st['inside_county']} stations ({st['l2_ports_inside']} L2 ports, {st['dcfc_ports_inside']} DC fast
  ports). Outside within 1 / 2 / 5 / 10 km: {st['stations_outside_within_1km']} / {st['stations_outside_within_2km']} /
  {st['stations_outside_within_5km']} / {st['stations_outside_within_10km']}.
- Eligible cells whose nearest station is outside the county: {st['eligible_cells_nearest_station_outside_county']}.
  Distance to nearest station (eligible cells, km): {fmt(st['nearest_any_km_eligible'])}.
- `public_stations_r{rep['h3_resolution']}.geojson` holds {st['station_layer_rows']} stations within 10 km ({st['station_layer_outside_county']}
  outside the county).

## ZCTAs intersecting the county (frozen Milestone 3 tier as context)

{rep['zctas_intersecting']['non_sliver']} non-sliver ZCTAs ({fmt(rep['zctas_intersecting']['by_tier_non_sliver'])});
sliver contacts: {rep['zctas_intersecting']['sliver_overlaps'] or 'none'}. `best_screening_rank` is the best H3 rank among
cells assigned to the ZCTA; the ZCTA tier is not an input to it.

{sp._md_table(zt)}

## Blocks and data checks

- Blocks read (county + catchment ring): {rep['blocks']['context_blocks_read']:,}; without PL counts
  {rep['blocks']['blocks_without_pl_counts']}; occupied + vacant != total {rep['blocks']['blocks_occupied_plus_vacant_ne_total']};
  PL vs TIGER housing mismatches {rep['blocks']['blocks_pl_housing_ne_tiger_housing20']}.

## Comparison cases

80835 (rural comparison) and 80840 (special-use QA) are recomputed with the same functions; matches committed pilot
summary: {shared['comparison_matches_pilot_summary']}.

{sp._md_table(pd.DataFrame(rep['comparison']).round(3))}

## Frozen inputs

{chr(10).join(f'- `{k}` SHA-256 `{v}` (unchanged)' for k, v in shared['frozen_inputs_unchanged'].items())}
"""


def main():
    ap = argparse.ArgumentParser(description='H3 county study areas + Preliminary H3 Screening Rank')
    ap.add_argument('--area', action='append', help='study area key (repeatable); default all')
    ap.add_argument('--resolution', type=int, default=None, help='H3 resolution (9 default, or 10)')
    ap.add_argument('--no-map', action='store_true')
    a = ap.parse_args()
    cfg = sg.load_config(resolution=a.resolution)
    scfg = sg.load_study_config()
    areas = a.area or list(scfg['study_areas'])
    unknown = sorted(set(areas) - set(scfg['study_areas']))
    if unknown:
        raise SystemExit(f'Unknown study area(s) {unknown}; configured: {list(scfg["study_areas"])}')
    hint = 'Run: python src/fetch_site_selection_sources.py (see data/README.md).'
    req = {k: sp._require(sg.RAW_GEO / f, hint) for k, f in [
        ('zcta', 'tl_2020_us_zcta520.zip'), ('block', 'tl_2020_08_tabblock20.zip'), ('pl', 'pl_2020_block_co.csv'),
        ('county', 'tl_2020_us_county.zip'), ('dola', 'dola_municipalities.geojson')]}
    acs_csv = sp._require(sg.RAW / 'acs_zcta_2024.csv', 'Run: python src/fetch_acs.py (see data/README.md).')
    sp._require(sg.RAW / 'acs_b25070_zcta_2024.csv', 'Run: python src/fetch_urban_affordability.py.')
    afdc = sp._require(Path(resolve_raw(None, 'alt_fuel_stations*.csv', 'afdc_co_stations.csv')),
                       'Place the frozen AFDC snapshot in data/raw/ (see data/README.md).')
    frozen = {q: sg.sha256_file(q) for q in (sg.NEED_RANKING_CSV, sg.NEED_RANKING_REPORT, afdc)}

    import urban_rural_affordability as ura
    zctas, _ = sg.load_zcta_polygons(req['zcta'], cfg['zcta_read_bbox_lonlat'])
    ranking = sg.read_need_ranking()
    sg.join_need_ranking(ranking, zctas)  # asserts every ranking value is preserved
    munis, repaired = sg.load_municipalities(req['dola'])
    st_log = {}
    stations = sg.clean_station_points(pd.read_csv(afdc, dtype='string', low_memory=False),
                                       cfg['colorado_bbox_lonlat'], st_log)
    stations, _ = sg.attach_polygon_zcta(stations, zctas, 'station_id')
    attrs = pd.DataFrame({'zcta': zctas['zcta']}).merge(
        ranking.astype({'zcta': str})[['zcta', 'tier_composite', 'rank_composite', 'special_use_flag']],
        on='zcta', how='left')
    attrs['zcta_in_need_ranking'] = attrs['tier_composite'].notna()
    attrs = attrs.rename(columns={'tier_composite': 'zcta_tier_composite', 'rank_composite': 'zcta_rank_composite',
                                  'special_use_flag': 'zcta_special_use_flag'})
    comp = comparison_metrics(zctas, scfg['comparison_zctas'], stations, cfg['h3_resolution'], cfg['h3_containment'],
                              cfg['crs'], cfg['station_buffers_m'])
    pilot_summary = sg.OUT_DIR / f'pilot_zcta_summary_r{cfg["h3_resolution"]}.csv'
    if pilot_summary.exists():
        ps = pd.read_csv(pilot_summary, dtype={'zcta': str}).set_index('zcta')
        matches = all(np.isclose(float(ps.loc[r.zcta, f]), float(getattr(r, f)), atol=1e-9)
                      for r in comp.itertuples() for f in COMPARE_FIELDS)
    else:
        matches = 'pilot summary not generated (run src/site_selection_pilot.py)'
    if matches is False:
        raise AssertionError('Comparison ZCTA metrics differ from the committed pilot summary')
    nr = json.loads(sg.NEED_RANKING_REPORT.read_text())
    ctx = {'cfg': cfg, 'scfg': scfg, 'zctas': zctas, 'ranking': ranking, 'munis': munis, 'stations': stations,
           'zcta_attrs': attrs, 'pl': sg.read_pl_blocks(req['pl']), 'block_zip': req['block'],
           'county_zip': req['county'],
           'equity': equity_table(acs_csv, ura.load_b25070(), scfg['screening']['equity_min_acs_households']),
           'not_rankable': set(nr['coverage_audit']['not_rankable_zctas']), 'make_map': not a.no_map,
           'comparison_records': json.loads(comp[['zcta', 'role'] + COMPARE_FIELDS].to_json(orient='records'))}
    results = {}
    for name in areas:
        rep, zi, table, layer, c4326, _ = run_county(name, scfg['study_areas'][name], ctx)
        rep['web_asset'] = web_asset(name, scfg['study_areas'][name], rep, table, layer, c4326, zi, ctx)
        results[name] = (rep, zi, table)

    after = {q: sg.sha256_file(q) for q in frozen}
    if after != frozen:
        raise AssertionError('A frozen input changed during the run')
    shared = {'generated_utc': sp._now(), 'library_versions': sg.library_versions(),
              'county_boundary_source': scfg['county_boundaries'],
              'municipal_context_source': 'DOLA municipal boundaries snapshot (context only, not a study area)',
              'municipal_geometries_repaired_with_make_valid': repaired,
              'sources': json.loads((sg.RAW_GEO / 'site_selection_sources.json').read_text())['sources'],
              'station_validation': st_log, 'comparison_matches_pilot_summary': matches,
              'frozen_inputs_unchanged': {sg.repo_relative(q): h for q, h in frozen.items()}}
    for name, (rep, zi, table) in results.items():
        out = sg.OUT_DIR / name
        res = rep['h3_resolution']
        (out / f'coverage_report_r{res}.json').write_text(json.dumps({**rep, 'shared': shared}, indent=2,
                                                                     default=str) + '\n')
        (out / f'coverage_report_r{res}.md').write_text(render_markdown(rep, zi, table, shared))
        s = rep['screening']
        print(f"{rep['label']}: {rep['h3']['cells']:,} cells, {s['n_ranked']:,} ranked "
              f"({fmt_reasons(s['ineligible_by_reason'])}); web asset {rep['web_asset']['bytes'] / 1e6:.2f} MB; "
              f"outputs in {sg.repo_relative(out)}/")


def fmt_reasons(d):
    return ', '.join(f'{v:,} {k}' for k, v in d.items())


if __name__ == '__main__':
    main()
