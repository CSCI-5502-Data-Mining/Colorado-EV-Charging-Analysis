"""H3 site-selection Phase 1: reproducible geospatial pilot foundation.

Builds spatial layers for the pilot ZCTAs in config/site_selection_pilot.json
(80521, 80236, 80835; 80840 as a special-use QA case). It does NOT rank,
score, or recommend sites:
  * an H3 hexagon is an analysis cell, not a buildable site;
  * no household, renter, or population count is allocated to cells
    (Census counts stay at block/ZCTA resolution);
  * EV registrations are not public-charging utilization;
  * nothing here assesses grid capacity or electrical feasibility.

Inputs (see data/README.md): data/raw/geo/* from
src/fetch_site_selection_sources.py, the frozen AFDC snapshot
data/raw/alt_fuel_stations*.csv (read-only), and the frozen Milestone 3
data/processed/need_ranking.csv (read-only; its SHA-256 is checked before and
after the run).

Usage (from the repository root):

    python src/site_selection_pilot.py                  # H3 resolution 9 (default)
    python src/site_selection_pilot.py --resolution 10  # detailed run, gitignored outputs
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import pyogrio
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_selection_geo as sg  # noqa: E402
from prepare_and_eda import resolve_raw  # noqa: E402

FIGURE_DIR = sg.ROOT / 'figures'
MODELING_CSV = sg.ROOT / 'data' / 'processed' / 'modeling_colorado.csv'
# RFC 7946 GeoJSON (EPSG:4326, lon/lat); 6 decimals ~= 0.1 m, far below an H3 res-10 edge (~76 m).
GEOJSON_OPTS = {'layer_options': {'RFC7946': 'YES', 'COORDINATE_PRECISION': '6'}}
# Fixed GeoPackage metadata timestamp so reruns produce byte-identical files.
pyogrio.set_gdal_config_options({'OGR_CURRENT_DATE': '2026-01-01T00:00:00Z'})

CLAIMS_NOT_MADE = [
    'An H3 cell is an analysis unit, not an actual or buildable charging site.',
    'No household, renter, population, or EV count is estimated for any H3 cell; Census counts '
    'are kept at block (PL 94-171) or ZCTA resolution until an allocation method is documented.',
    'EV registrations (Milestone 3 demand component) describe where vehicles are registered; '
    'they are not public-charging utilization.',
    'No grid-capacity, transformer, feeder, or electrical-feasibility claim is made; no utility '
    'data are used.',
    '80840 (U.S. Air Force Academy) is a special-use QA case and is not treated as a suitable '
    'public charging location.',
    'Station distances are straight-line (geodesic), not road-network or drive time.',
]


def _now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def _require(path: Path, how: str) -> Path:
    if not path.exists():
        raise SystemExit(f'Missing input {sg.repo_relative(path)}. {how}')
    return path


def write_geojson(gdf: gpd.GeoDataFrame, path: Path) -> None:
    path.unlink(missing_ok=True)
    gdf.to_crs(4326).to_file(path, driver='GeoJSON', engine='pyogrio', **GEOJSON_OPTS)


def write_gpkg(gdf: gpd.GeoDataFrame, path: Path, layer: str) -> None:
    path.unlink(missing_ok=True)
    gdf.to_file(path, driver='GPKG', layer=layer, engine='pyogrio')


def polygon_profile(geom) -> dict:
    parts = list(getattr(geom, 'geoms', [geom]))
    return {'polygon_parts': len(parts), 'interior_rings': sum(len(p.interiors) for p in parts),
            'vertices': int(shapely.get_num_coordinates(geom)), 'valid': bool(geom.is_valid)}


def run(resolution=None, config_path=sg.CONFIG_PATH, make_map=True) -> dict:
    cfg = sg.load_config(config_path, resolution)
    res, contain, crs = cfg['h3_resolution'], cfg['h3_containment'], cfg['crs']
    sfx = f'_r{res}'
    out = sg.OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    sg.INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    fetch_hint = 'Run: python src/fetch_site_selection_sources.py (see data/README.md).'
    zcta_zip = _require(sg.RAW_GEO / 'tl_2020_us_zcta520.zip', fetch_hint)
    block_zip = _require(sg.RAW_GEO / 'tl_2020_08_tabblock20.zip', fetch_hint)
    pl_csv = _require(sg.RAW_GEO / 'pl_2020_block_co.csv', fetch_hint)
    dhc_csv = _require(sg.RAW_GEO / 'dhc_2020_zcta_housing.csv', fetch_hint)
    afdc_csv = _require(Path(resolve_raw(None, 'alt_fuel_stations*.csv', 'afdc_co_stations.csv')),
                        'Place the frozen AFDC snapshot in data/raw/ (see data/README.md).')
    frozen = {p: sg.sha256_file(p) for p in (sg.NEED_RANKING_CSV, sg.NEED_RANKING_REPORT, afdc_csv)}

    report = {'generated_utc': _now(), 'phase': 'H3 site selection - Phase 1 (pilot foundation)',
              'h3_resolution': res, 'config': {k: v for k, v in cfg.items() if not k.startswith('_')},
              'library_versions': sg.library_versions(), 'claims_not_made': CLAIMS_NOT_MADE}
    prov_path = sg.RAW_GEO / 'site_selection_sources.json'
    report['sources'] = json.loads(prov_path.read_text()).get('sources', {}) if prov_path.exists() else {}
    report['sources']['afdc_snapshot'] = {'file': sg.repo_relative(afdc_csv), 'sha256': frozen[afdc_csv],
                                          'note': 'Frozen Milestone 2/3 snapshot; read-only, not replaced.'}

    # ---- 1. ZCTA polygons + frozen need-ranking join ------------------------
    zctas, repaired = sg.load_zcta_polygons(zcta_zip, cfg['zcta_read_bbox_lonlat'])
    ranking = sg.read_need_ranking()
    joined, unmatched = sg.join_need_ranking(ranking, zctas)
    nr_report = json.loads(sg.NEED_RANKING_REPORT.read_text())
    not_rankable = nr_report['coverage_audit']['not_rankable_zctas']
    m3_codes = pd.read_csv(MODELING_CSV, dtype={'zcta': str}, usecols=['zcta'])['zcta'].tolist() \
        if MODELING_CSV.exists() else []
    audit = sg.zcta_join_audit(ranking, zctas, m3_codes, not_rankable)
    audit.to_csv(out / 'zcta_need_ranking_join_audit.csv', index=False)
    write_gpkg(joined[joined['polygon_matched']].drop(columns='polygon_matched'),
               sg.INTERIM_DIR / 'zcta_need_ranking_2020.gpkg', 'zcta_need_ranking')
    m3_unmatched = sorted(audit.loc[audit['in_m3_colorado_codes'] & ~audit['polygon_matched'], 'zcta'])
    prefix_not_m3 = sorted(audit.loc[audit['polygon_matched'] & ~audit['in_m3_colorado_codes']
                                     & ~audit['in_need_ranking'], 'zcta'])
    report['zcta_join'] = {
        'polygon_source': 'TIGER/Line 2020 ZCTA5 (tl_2020_us_zcta520), read within the Colorado bbox',
        'polygon_crs': str(zctas.crs), 'polygons_read': int(len(zctas)),
        'geometry_audit': sg.geometry_audit(zctas), 'geometries_repaired': repaired,
        'join_key': 'five-digit ZCTA code as string (leading zeros preserved)',
        'need_ranking_rows': int(len(ranking)), 'matched': int(joined['polygon_matched'].sum()),
        'unmatched_ranked_codes': unmatched,
        'm3_colorado_codes': len(m3_codes), 'm3_codes_without_2020_polygon': m3_unmatched,
        'm3_not_rankable_codes': len(not_rankable),
        'co_prefix_polygons_not_in_m3_data': prefix_not_m3,
        'ranking_values_preserved': True,
        'frozen_columns_checked': list(ranking.columns)}

    # ---- 2. Pilot + QA polygons ---------------------------------------------
    roles = {**{z: 'pilot' for z in cfg['pilot_zctas']},
             **{z: 'special_use_qa' for z in cfg.get('special_use_qa_zctas', [])}}
    sel = sg.select_zctas(zctas, roles)
    sel['pilot_role'] = sel['zcta'].map(roles)
    sg.check_distance_crs_extent(sel, crs['distance'])
    adj = sg.adjacent_zctas(zctas, list(roles), crs['distance'])
    tiers = ranking[['zcta', 'tier_composite', 'rank_composite', 'special_use_flag']].astype({'zcta': str})
    attrs = pd.DataFrame({'zcta': zctas['zcta']}).merge(tiers, on='zcta', how='left')
    attrs['zcta_in_need_ranking'] = attrs['tier_composite'].notna()
    attrs = attrs.rename(columns={'tier_composite': 'zcta_tier_composite',
                                  'rank_composite': 'zcta_rank_composite',
                                  'special_use_flag': 'zcta_special_use_flag'})
    layer_codes = sorted(set(roles) | set(adj['adjacent_zcta']))
    zlayer = zctas[zctas['zcta'].isin(layer_codes)].merge(
        ranking.astype({'zcta': str})[['zcta', 'tier_composite', 'rank_composite', 'score_composite',
                                       'tier_baseline', 'special_use_flag']], on='zcta', how='left')
    zlayer['pilot_role'] = zlayer['zcta'].map(roles).fillna('adjacent')
    zlayer['adjacent_to'] = zlayer['zcta'].map(adj.groupby('adjacent_zcta')['zcta']
                                               .apply(lambda s: ','.join(sorted(s))))
    write_gpkg(zlayer, out / 'pilot_zctas_2020.gpkg', 'pilot_zctas')

    # ---- 3. H3 cells ---------------------------------------------------------
    cells = sg.build_h3_cells(sel, res, contain, crs['area'])
    bad_centers = sg.verify_center_containment(cells, sel) if contain == 'center' else None
    lookup = sg.build_cell_zcta_lookup(cells, zctas, crs['area'], attrs)
    cells = cells.merge(sg.summarize_lookup(lookup), on='h3_index', how='left')
    sensitivity = {}
    for z in sel.itertuples():
        g = sel.loc[sel['zcta'] == z.zcta].to_crs(4326).geometry.iloc[0]
        sensitivity[z.zcta] = {m: len(sg.h3_cells_for_polygon(g, res, m)) for m in sg.CONTAINMENT_MODES}

    # ---- 4. Stations (frozen AFDC snapshot) ---------------------------------
    st_log = {}
    stations = sg.clean_station_points(pd.read_csv(afdc_csv, dtype='string', low_memory=False),
                                       cfg['colorado_bbox_lonlat'], st_log)
    stations, st_ties = sg.attach_polygon_zcta(stations, zctas, 'station_id')
    stations['mailing_zip_matches_polygon'] = stations['mailing_zip5'] == stations['zcta_polygon']
    st_log['stations_on_shared_zcta_boundary'] = st_ties
    st_log['stations_outside_all_zcta_polygons'] = int(stations['zcta_polygon'].isna().sum())
    st_log['mailing_zip_differs_from_polygon_zcta'] = int((~stations['mailing_zip_matches_polygon']).sum())
    st_log['charger_type_counts'] = stations['charger_type'].value_counts().to_dict()
    st_log['ports_total'] = {p: int(stations[p].fillna(0).sum()) for p in ('l1_ports', 'l2_ports', 'dcfc_ports')}
    write_geojson(stations, out / 'co_public_stations_afdc.geojson')

    prox = sg.station_proximity(sel, stations, cfg['station_buffers_m'], crs['distance'])
    mail = stations.groupby('mailing_zip5').size()
    prox['stations_by_mailing_zip_m3_method'] = prox['zcta'].map(mail).fillna(0).astype(int)
    near = {}
    for label, mask in [('any', slice(None)), ('dcfc', stations['dcfc_ports'].fillna(0) > 0),
                        ('l2', stations['l2_ports'].fillna(0) > 0)]:
        d = sg.nearest_station_distances(cells, stations.loc[mask], crs['distance'], label)
        near[label] = d
        cells = cells.merge(d.drop(columns=f'_{label}_projected_km'), on='h3_index', how='left')
    cells['nearest_any_outside_source_zcta'] = cells['nearest_any_zcta'] != cells['source_zcta']
    proj_err = max(float((d[f'_{k}_projected_km'] - d[f'nearest_{k}_km']).abs().max()) for k, d in near.items())

    # ---- 5. Census blocks (source resolution) -------------------------------
    blk_log = {}
    pl = sg.read_pl_blocks(pl_csv)
    attrs_all = pyogrio.read_dataframe(block_zip, read_geometry=False,
                                       columns=['GEOID20', 'HOUSING20', 'POP20'])
    chk = attrs_all.rename(columns={'GEOID20': 'block_geoid'}).merge(pl, on='block_geoid', how='outer',
                                                                    indicator=True)
    blk_log['statewide'] = {
        'tiger_blocks': int(len(attrs_all)), 'pl_blocks': int(len(pl)),
        'unmatched_geoids': int((chk['_merge'] != 'both').sum()),
        'occupied_plus_vacant_ne_total': int(((pl['H1_002N'] + pl['H1_003N']) != pl['H1_001N']).sum()),
        'pl_housing_ne_tiger_housing20': int((chk['H1_001N'] != pd.to_numeric(chk['HOUSING20'])).sum()),
        'pl_population_ne_tiger_pop20': int((chk['P1_001N'] != pd.to_numeric(chk['POP20'])).sum()),
        'blocks_with_population_but_no_occupied_units': int(((pl['P1_001N'] > 0) & (pl['H1_002N'] == 0)).sum()),
        'blocks_with_occupied_units_but_no_population': int(((pl['H1_002N'] > 0) & (pl['P1_001N'] == 0)).sum()),
        'total_population': int(pl['P1_001N'].sum()), 'total_housing_units': int(pl['H1_001N'].sum()),
        'total_occupied_units': int(pl['H1_002N'].sum())}
    ctx = sel.to_crs(crs['distance']).buffer(cfg['block_context_buffer_m']).to_crs(4269)
    raw_blocks = gpd.read_file(block_zip, mask=shapely.union_all(ctx.values), engine='pyogrio')
    blocks = sg.standardize_blocks(raw_blocks)
    blocks = sg.merge_block_counts(blocks, pl, blk_log)
    blocks = sg.assign_blocks_to_zcta(blocks, zctas)
    blocks['in_selected_zcta'] = blocks['zcta_2020'].isin(list(roles))
    blocks['pilot_role'] = blocks['zcta_2020'].map(roles)
    land_km2 = blocks['aland_m2'] / 1e6
    blocks['occupied_units_per_land_km2'] = np.where(land_km2 > 0, blocks['H1_002N'] / land_km2, np.nan).round(2)
    blk_log['context_buffer_m'] = cfg['block_context_buffer_m']
    blk_log['context_blocks'] = int(len(blocks))
    blk_log['blocks_outside_all_zctas'] = int(blocks['zcta_2020'].isna().sum())
    blk_log['nesting_check_selected_zctas'] = sg.block_nesting_check(blocks[blocks['in_selected_zcta']], zctas,
                                                                     crs['area'])
    bcols = ['block_geoid', 'county_fips', 'tract', 'zcta_2020', 'in_selected_zcta', 'pilot_role',
             'urban_rural_2020', 'aland_m2', 'awater_m2', 'pop20', 'housing20', 'P1_001N', 'H1_001N',
             'H1_002N', 'H1_003N', 'occupied_units_per_land_km2', 'intpt_lat', 'intpt_lon', 'geometry']
    write_gpkg(blocks[bcols], out / 'pilot_census_blocks_2020.gpkg', 'census_blocks_2020')

    dhc = pd.read_csv(dhc_csv, dtype=str).rename(columns={'zip code tabulation area': 'zcta'})
    for c in sg.PL_INT_COLS[:2] + ('H3_001N', 'H3_002N', 'H3_003N'):
        if c in dhc:
            dhc[c] = pd.to_numeric(dhc[c])
    bsum = (blocks[blocks['in_selected_zcta']].groupby('zcta_2020')
            .agg(blocks=('block_geoid', 'size'), counties=('county_fips', lambda s: ','.join(sorted(set(s)))),
                 pl_population=('P1_001N', 'sum'), pl_housing_units=('H1_001N', 'sum'),
                 pl_occupied_units=('H1_002N', 'sum'), pl_vacant_units=('H1_003N', 'sum'))
            .reset_index().rename(columns={'zcta_2020': 'zcta'}))

    # ---- 6. Per-ZCTA summary -------------------------------------------------
    keep_rank = ['zcta', 'tier_composite', 'rank_composite', 'score_composite', 'tier_baseline',
                 'rank_baseline', 'households', 'special_use_flag']
    summ = sel[['zcta', 'pilot_role']].merge(ranking.astype({'zcta': str})[keep_rank], on='zcta', how='left')
    summ = summ.rename(columns={'households': 'acs2024_households_m3'})
    prof = pd.DataFrame([{'zcta': z, **polygon_profile(g)} for z, g in zip(sel['zcta'], sel.geometry)])
    cov = pd.DataFrame([{'zcta': z, 'n_cells': int((cells['source_zcta'] == z).sum()),
                         **sg.zcta_cell_coverage(g, cells.loc[cells['source_zcta'] == z, 'geometry'], crs['area']),
                         **{f'cells_if_{m}': n for m, n in sensitivity[z].items()}}
                        for z, g in zip(sel['zcta'], sel.to_crs(4326).geometry)])
    dist = cells.groupby('source_zcta').agg(
        cells_crossing_zcta_boundary=('crosses_zcta_boundary', 'sum'),
        nearest_any_km_min=('nearest_any_km', 'min'), nearest_any_km_median=('nearest_any_km', 'median'),
        nearest_any_km_max=('nearest_any_km', 'max'), nearest_dcfc_km_median=('nearest_dcfc_km', 'median'),
        share_cells_nearest_station_in_other_zcta=('nearest_any_outside_source_zcta', 'mean'),
    ).reset_index().rename(columns={'source_zcta': 'zcta'})
    dcols = ['zcta', 'P1_001N', 'H1_001N', 'H3_002N']
    summ = (summ.merge(prof, on='zcta').merge(cov, on='zcta').merge(dist, on='zcta').merge(prox, on='zcta')
            .merge(bsum, on='zcta', how='left')
            .merge(dhc[dcols].rename(columns={'P1_001N': 'dhc_population', 'H1_001N': 'dhc_housing_units',
                                              'H3_002N': 'dhc_occupied_units'}), on='zcta', how='left'))
    summ['occupied_units_pl_minus_dhc'] = summ['pl_occupied_units'] - summ['dhc_occupied_units']
    summ['housing_units_pl_minus_dhc'] = summ['pl_housing_units'] - summ['dhc_housing_units']
    summ['occupied_2020_minus_acs2024_households'] = summ['pl_occupied_units'] - summ['acs2024_households_m3']
    summ = summ.round({c: 4 for c in summ.columns if summ[c].dtype == float})
    summ.to_csv(out / f'pilot_zcta_summary{sfx}.csv', index=False)

    # ---- 7. Write cells + lookup --------------------------------------------
    leaked = [c for c in cells.columns if c.lower() in sg.FORBIDDEN_CELL_COLUMNS]
    if leaked:
        raise AssertionError(f'H3 cell layer must not carry demand columns: {leaked}')
    write_geojson(cells, out / f'pilot_h3_cells{sfx}.geojson')
    lookup.insert(1, 'h3_resolution', res)
    lookup.to_csv(out / f'pilot_h3_zcta_lookup{sfx}.csv', index=False)

    # ---- 8. Report -----------------------------------------------------------
    share_sums = lookup.groupby('h3_index')['overlap_share'].sum()
    report['h3'] = {
        'library': f'h3-py {h3.__version__} (H3 v4 API)', 'resolution': res,
        'avg_edge_length_m': round(h3.average_hexagon_edge_length(res, 'm'), 1),
        'avg_cell_area_km2': round(h3.average_hexagon_area(res, 'km^2'), 5),
        'containment_method': ('center: h3.h3shape_to_cells(h3.geo_to_h3shape(polygon), res) - a cell is '
                               'selected when its centre lies inside the ZCTA polygon (holes respected); '
                               'each cell belongs to exactly one source ZCTA.'),
        'polygon_input': 'TIGER/Line 2020 ZCTA polygons, EPSG:4269 -> EPSG:4326 (lon/lat order via __geo_interface__)',
        'cells': int(len(cells)), 'duplicate_cells': int(cells['h3_index'].duplicated().sum()),
        'cells_with_center_outside_source_zcta': bad_centers,
        'cells_crossing_zcta_boundary': int(cells['crosses_zcta_boundary'].sum()),
        'lookup_rows': int(len(lookup)), 'max_lookup_share_sum': round(float(share_sums.max()), 6),
        'containment_sensitivity_cells': sensitivity}
    report['crs'] = {
        **crs, 'nad83_to_wgs84': ('PROJ ballpark (null) transform; coordinates unchanged. True NAD83/WGS84 '
                                  'offset in Colorado is ~1-2 m, below 1% of an H3 res-9 edge.'),
        'afdc_coordinates': 'Latitude/Longitude treated as WGS84 (EPSG:4326)',
        'max_projected_vs_geodesic_nearest_distance_diff_km': round(proj_err, 4)}
    report['stations'] = {**st_log, 'filter': 'State CO, Fuel Type Code ELEC, Access Code PUBLIC, Status Code E',
                          'dedup_key': 'AFDC ID (keep first, as in Milestone 2)'}
    report['census_blocks'] = {
        **blk_log, 'household_measure': ('2020 Census PL 94-171 H1_002N (occupied housing units) at block '
                                         'level; DHC equivalent is H3_002N (DHC H1 is total housing units only).'),
        'assignment': 'block -> 2020 ZCTA by Census internal point (INTPTLAT20/INTPTLON20); blocks nest in ZCTAs',
        'h3_allocation': 'none (deferred until an allocation method is documented)'}
    report['pilot_zctas'] = json.loads(summ.to_json(orient='records'))
    report['outputs'] = {p.name: {'bytes': p.stat().st_size} for p in sorted(out.glob('*'))
                         if p.is_file() and (not re.search(r'_r\d+\.', p.name) or f'{sfx}.' in p.name)
                         and not p.name.startswith('pilot_qa_report')}

    if make_map:
        import site_selection_map
        fig_name = '16_site_selection_pilot_map.png' if res == 9 else f'16_site_selection_pilot_map{sfx}.png'
        site_selection_map.draw(FIGURE_DIR / fig_name, joined, zlayer, cells, stations, blocks, sel, summ,
                                zctas_all=zctas)
        report['outputs'][f'figures/{fig_name}'] = {'bytes': (FIGURE_DIR / fig_name).stat().st_size}

    after = {p: sg.sha256_file(p) for p in frozen}
    if after != frozen:
        raise AssertionError('A frozen input changed during the run')
    report['frozen_inputs_unchanged'] = {sg.repo_relative(p): h for p, h in frozen.items()}

    (out / f'pilot_qa_report{sfx}.json').write_text(json.dumps(report, indent=2, default=str) + '\n')
    (out / f'pilot_qa_report{sfx}.md').write_text(render_markdown(report, summ))
    return report


def _md_table(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ['| ' + ' | '.join(cols) + ' |', '|' + '---|' * len(cols)]
    for r in df.itertuples(index=False):
        lines.append('| ' + ' | '.join('' if pd.isna(v) else str(v) for v in r) + ' |')
    return '\n'.join(lines)


def render_markdown(rep: dict, summ: pd.DataFrame) -> str:
    h, zj, st, cb = rep['h3'], rep['zcta_join'], rep['stations'], rep['census_blocks']
    sw = cb['statewide']
    t1 = summ[['zcta', 'pilot_role', 'tier_composite', 'rank_composite', 'special_use_flag', 'zcta_area_km2',
               'n_cells', 'share_of_zcta_covered_by_cells', 'cells_crossing_zcta_boundary', 'polygon_parts',
               'interior_rings']]
    t2 = summ[['zcta', 'stations_by_mailing_zip_m3_method', 'stations_inside_polygon',
               'stations_outside_within_1km', 'stations_outside_within_2km', 'stations_outside_within_5km',
               'other_zctas_with_stations_within_5km', 'nearest_any_km_median', 'nearest_dcfc_km_median',
               'share_cells_nearest_station_in_other_zcta']]
    t3 = summ[['zcta', 'blocks', 'counties', 'pl_population', 'pl_housing_units', 'pl_occupied_units',
               'dhc_housing_units', 'dhc_occupied_units', 'occupied_units_pl_minus_dhc', 'acs2024_households_m3',
               'occupied_2020_minus_acs2024_households']]
    sens = pd.DataFrame([{'zcta': z, **v} for z, v in h['containment_sensitivity_cells'].items()])
    v = rep['library_versions']
    return f"""# H3 site selection Phase 1: pilot data-quality and coverage report (H3 res {h['resolution']})

Generated {rep['generated_utc']} by `src/site_selection_pilot.py`. Machine-readable version:
`pilot_qa_report_r{h['resolution']}.json`.

## What this report does not claim

{chr(10).join('- ' + c for c in rep['claims_not_made'])}

## Versions and CRS

- {h['library']}; geopandas {v['geopandas']}, shapely {v['shapely']} (GEOS {v['geos']}), pyproj {v['pyproj']}
  (PROJ {v['proj']}), pyogrio {v['pyogrio']} (GDAL {v['gdal']}), Python {v['python']}.
- Census polygons: {rep['crs']['source_tiger']} (NAD83). H3 input and GeoJSON outputs: {rep['crs']['h3_input']}.
  Areas: {rep['crs']['area']}. Distances and buffers: {rep['crs']['distance']}.
- NAD83 to WGS84: {rep['crs']['nad83_to_wgs84']}
- Nearest-station distances are WGS84 geodesic; the largest difference from the UTM 13N distance used to find
  the candidate is {rep['crs']['max_projected_vs_geodesic_nearest_distance_diff_km']} km.

## ZCTA polygon join

- {zj['polygons_read']} TIGER/Line 2020 ZCTA polygons read in the Colorado bounding box; {zj['geometry_audit']['invalid']}
  invalid, {zj['geometry_audit']['null_or_empty']} empty, {zj['geometry_audit']['multipart']} multipart,
  {zj['geometry_audit']['with_interior_rings']} with holes. Repaired: {zj['geometries_repaired'] or 'none'}.
- `need_ranking.csv`: {zj['matched']} of {zj['need_ranking_rows']} ranked ZCTAs matched by five-digit code.
  Unmatched ranked codes: {zj['unmatched_ranked_codes'] or 'none'}. All ranking columns are preserved unchanged
  (checked value by value).
- Of the {zj['m3_colorado_codes']} Milestone 3 Colorado codes, those without a 2020 ZCTA polygon:
  {', '.join(zj['m3_codes_without_2020_polygon']) or 'none'}. These USPS ZIP codes have no 2020 ZCTA (the
  Census Bureau generally does not build ZCTAs for PO-box-only or single-organization ZIPs). None of them is in
  the ranking. {zj['m3_not_rankable_codes']} Milestone 3 codes were not rankable and remain unranked here.
- Colorado-prefix polygons with no Milestone 3 data: {len(zj['co_prefix_polygons_not_in_m3_data'])}
  (listed in `zcta_need_ranking_join_audit.csv`).

## H3 cells

- Containment: {h['containment_method']}
- {h['cells']} cells at resolution {h['resolution']} (average edge {h['avg_edge_length_m']} m, average area
  {h['avg_cell_area_km2']} km2). Duplicates: {h['duplicate_cells']}. Cells whose centre is outside their source
  ZCTA: {h['cells_with_center_outside_source_zcta']}. Cells that cross a ZCTA boundary: {h['cells_crossing_zcta_boundary']}.
- Spatial lookup: {h['lookup_rows']} cell-ZCTA rows (`pilot_h3_zcta_lookup_r{h['resolution']}.csv`), with
  equal-area overlap shares. Largest per-cell share sum: {h['max_lookup_share_sum']}.

{_md_table(t1)}

Containment sensitivity (cell counts by mode; only `center` is used for outputs):

{_md_table(sens)}

## Public charging stations (frozen AFDC snapshot)

- Filter: {st['filter']}. {st['source_rows']} source rows; {st['after_public_existing_electric_filter']} after the filter;
  {st['clean_station_points']} clean points.
- Station IDs: {st['blank_station_id_rows']} blank, {st['duplicate_station_id_rows']} duplicate rows. Coordinates:
  {st['coordinate_unparsable_rows']} unparsable, {st['coordinate_out_of_range_rows']} out of range,
  {st['coordinate_zero_zero_rows']} at 0/0, {st['coordinate_outside_colorado_bbox_rows']} outside the Colorado bbox.
- Ports: {st['stations_all_port_levels_unknown']} stations with every port level blank (kept as unknown); negative
  values: L1 {st['negative_l1_ports_rows']}, L2 {st['negative_l2_ports_rows']}, DCFC {st['negative_dcfc_ports_rows']}.
  Totals: {st['ports_total']}.
- Duplicates: {st['colocated_rows_distinct_ids']} stations in {st['colocated_coordinate_groups']} groups share exact
  coordinates with another station ID (kept, flagged); {st['possible_duplicate_listing_rows']} share both name and
  coordinates (kept, flagged as possible duplicate listings).
- Mailing ZIP differs from the point-in-polygon ZCTA for {st['mailing_zip_differs_from_polygon_zcta']} stations;
  {st['stations_outside_all_zcta_polygons']} stations fall outside every ZCTA polygon. Milestone 3 counted stations
  by mailing ZIP; that frozen result is not changed.

Stations near each pilot ZCTA (straight-line rings measured from the ZCTA boundary):

{_md_table(t2)}

## Census 2020 blocks and the household measure

- {cb['household_measure']}
- Statewide checks ({sw['pl_blocks']} PL blocks, {sw['tiger_blocks']} TIGER blocks): unmatched GEOIDs
  {sw['unmatched_geoids']}; occupied + vacant != total in {sw['occupied_plus_vacant_ne_total']} blocks; PL housing
  units != TIGER HOUSING20 in {sw['pl_housing_ne_tiger_housing20']}; PL population != TIGER POP20 in
  {sw['pl_population_ne_tiger_pop20']}. Blocks with population but no occupied units:
  {sw['blocks_with_population_but_no_occupied_units']}; with occupied units but no population:
  {sw['blocks_with_occupied_units_but_no_population']} (2020 disclosure-avoidance noise and group quarters).
- {cb['assignment']}. Nesting check: {cb['nesting_check_selected_zctas']}.
- H3 allocation: {cb['h3_allocation']}.

{_md_table(t3)}

`acs2024_households_m3` is the ACS 2020-2024 household estimate used by the frozen ranking; it differs from the
2020 count by vintage and survey method and is shown for comparison only.
"""


def main():
    p = argparse.ArgumentParser(description='H3 site-selection Phase 1 pilot pipeline')
    p.add_argument('--resolution', type=int, default=None, help='H3 resolution (9 default, or 10)')
    p.add_argument('--config', default=str(sg.CONFIG_PATH))
    p.add_argument('--no-map', action='store_true', help='skip the PNG map')
    a = p.parse_args()
    rep = run(a.resolution, a.config, not a.no_map)
    h = rep['h3']
    print(f"H3 res {h['resolution']}: {h['cells']} cells, {h['lookup_rows']} lookup rows; "
          f"{rep['zcta_join']['matched']}/{rep['zcta_join']['need_ranking_rows']} ranked ZCTAs matched; "
          f"{rep['stations']['clean_station_points']} clean stations. Outputs in "
          f"{sg.repo_relative(sg.OUT_DIR)}/")


if __name__ == '__main__':
    main()
