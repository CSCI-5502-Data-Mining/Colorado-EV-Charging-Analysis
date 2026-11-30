"""H3 site-selection Phase 1 extension: Boulder and Denver study areas.

A configurable extension of src/site_selection_pilot.py (same helpers, H3
resolution, containment, CRS, frozen AFDC snapshot, Census blocks). Study
areas are defined in config/site_selection_study_areas.json:
  * boulder: Boulder citywide, official DOLA municipal boundary;
  * denver:  one connected urban extent around anchor ZCTAs 80236, 80220,
             80231, 80235 (convex hull of their 2020 polygons). Its municipal
             and ZCTA make-up is measured, not assumed.
80835 (rural comparison) and 80840 (special-use QA) are recomputed with the
same functions and checked against the committed pilot summary.

Out of scope (Phase 2): household allocation to cells, road-network access,
and any site-level scoring. Hexagons are analysis cells, not sites.

Usage (from the repository root, after src/fetch_site_selection_sources.py):

    python src/site_selection_study_areas.py                 # all study areas
    python src/site_selection_study_areas.py --area boulder  # one area
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import shapely

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_selection_geo as sg  # noqa: E402
import site_selection_pilot as sp  # noqa: E402  (writers, claims, frozen-input checks)
from prepare_and_eda import resolve_raw  # noqa: E402

COMPARE_FIELDS = ['n_cells', 'stations_inside_polygon', 'stations_outside_within_1km',
                  'stations_outside_within_2km', 'stations_outside_within_5km',
                  'nearest_any_km_median', 'nearest_dcfc_km_median']
RANK_FIELDS = ['tier_composite', 'rank_composite', 'score_composite', 'tier_baseline',
               'special_use_flag', 'households']


def _ranking_attrs(ranking: pd.DataFrame) -> pd.DataFrame:
    r = ranking.astype({'zcta': str})[['zcta'] + RANK_FIELDS].copy()
    return r.rename(columns={'households': 'acs2024_households_m3'})


def _geom_profile(geom) -> dict:
    parts = [p for p in getattr(geom, 'geoms', [geom]) if not p.is_empty]
    return {'valid': bool(geom.is_valid), 'polygon_parts': len(parts),
            'interior_rings': sum(len(p.interiors) for p in parts),
            'vertices': int(shapely.get_num_coordinates(geom)),
            'largest_parts_km2': [round(p.area / 1e6, 4) for p in sorted(parts, key=lambda p: -p.area)[:6]]}


def _stats(s: pd.Series) -> dict:
    s = s.dropna()
    return {'min': round(float(s.min()), 3), 'p25': round(float(s.quantile(.25)), 3),
            'median': round(float(s.median()), 3), 'p75': round(float(s.quantile(.75)), 3),
            'max': round(float(s.max()), 3)} if len(s) else {}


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


def run_area(name, spec, ctx) -> dict:
    cfg, crs, res, contain = ctx['cfg'], ctx['cfg']['crs'], ctx['cfg']['h3_resolution'], ctx['cfg']['h3_containment']
    out = sg.OUT_DIR / name
    out.mkdir(parents=True, exist_ok=True)
    sfx = f'_r{res}'
    zctas, munis, places, stations = ctx['zctas'], ctx['munis'], ctx['places'], ctx['stations']
    rep = {'study_area': name, 'label': spec['label'], 'method': spec['method'], 'h3_resolution': res,
           'containment': contain, 'claims_not_made': sp.CLAIMS_NOT_MADE + [
               'The study-area extent is an analysis frame; it is not a service area or a siting boundary.',
               'Household allocation, road-network accessibility, and site-level scoring are deferred to Phase 2.']}

    # ---- 1. Study-area geometry -------------------------------------------
    if spec['method'] == 'municipality':
        g_src = sg.municipal_study_area(munis, spec['municipality'], spec.get('place_fips'))
        area = gpd.GeoSeries([g_src], crs=munis.crs).to_crs(crs['area']).iloc[0]
        rep['definition'] = (f'{spec["municipality"]} municipal boundary (all parts), State of Colorado DOLA '
                             f'"Municipalities (Boundaries Dissolved)" snapshot')
        tig = places[places['PLACEFP'] == spec.get('place_fips')]
        if len(tig) == 1:
            t = tig.to_crs(crs['area']).geometry.iloc[0]
            rep['vintage_check_tiger2020_place'] = {
                'tiger2020_area_km2': round(t.area / 1e6, 3), 'dola_area_km2': round(area.area / 1e6, 3),
                'dola_not_in_tiger2020_km2': round(area.difference(t).area / 1e6, 3),
                'tiger2020_not_in_dola_km2': round(t.difference(area).area / 1e6, 3),
                'intersection_over_union': round(area.intersection(t).area / area.union(t).area, 4),
                'note': 'Differences are mostly post-2020 annexations plus small digitizing offsets; 2020 '
                        'blocks nest in the 2020 place, not necessarily in the current boundary.'}
    else:
        clip = spec.get('clip_to_municipality')
        clip_geom = sg.municipal_study_area(munis, clip, spec.get('clip_place_fips')) if clip else None
        area = sg.anchor_hull_study_area(zctas, spec['anchor_zctas'], crs['area'], clip_geom, munis.crs)
        rep['definition'] = (f'Convex hull of the 2020 ZCTA polygons of anchors {spec["anchor_zctas"]}'
                             + (f', clipped to the {clip} DOLA municipal boundary' if clip else '')
                             + '. One connected extent; its municipal and ZCTA make-up is measured, not assumed.')
        anc = zctas[zctas['zcta'].isin(spec['anchor_zctas'])].to_crs(crs['area'])
        rep['anchor_share_inside_study_area'] = {
            z: round(g.intersection(area).area / g.area, 4) for z, g in zip(anc['zcta'], anc.geometry)}
    if not area.is_valid:
        raise ValueError(f'{name}: study-area geometry is invalid after repair')
    area4326 = gpd.GeoSeries([area], crs=crs['area']).to_crs(4326).iloc[0]
    sg.check_distance_crs_extent(gpd.GeoDataFrame(geometry=[area4326], crs=4326), crs['distance'])
    rep['geometry'] = {'area_km2': round(area.area / 1e6, 3), **_geom_profile(area),
                       'connected_main_part_share': round(max(p.area for p in getattr(area, 'geoms', [area]))
                                                          / area.area, 4)}
    boundary = gpd.GeoDataFrame({'study_area': [name], 'label': [spec['label']], 'method': [spec['method']],
                                 'area_km2': [round(area.area / 1e6, 3)]}, geometry=[area4326], crs=4326)
    sp.write_geojson(boundary, out / 'study_area_boundary.geojson')

    # ---- 2. Municipal and ZCTA intersections --------------------------------
    mun_in = sg.polygon_intersections(area, munis, 'municipality', crs['area'])
    covered_by_munis = mun_in['overlap_km2'].sum()
    rep['municipalities_intersecting'] = json.loads(mun_in.round(4).to_json(orient='records'))
    rep['unincorporated_share_of_study_area'] = round(max(0.0, 1 - covered_by_munis / (area.area / 1e6)), 4)

    zi = sg.polygon_intersections(area, zctas, 'zcta', crs['area'])
    sl = ctx['scfg']['sliver_overlap']
    zi['sliver_overlap'] = (zi['overlap_km2'] < sl['max_km2']) & (zi['share_of_feature'] < sl['max_share_of_zcta'])
    zi = zi.merge(_ranking_attrs(ctx['ranking']), on='zcta', how='left')
    zi['in_need_ranking'] = zi['tier_composite'].notna()
    zi['m3_not_rankable'] = zi['zcta'].isin(ctx['not_rankable'])
    zi['is_anchor'] = zi['zcta'].isin(spec.get('anchor_zctas', []))
    comp = sg.municipal_composition(zctas[zctas['zcta'].isin(zi['zcta'])], 'zcta', munis, crs['area'])
    comp.round(5).to_csv(out / 'zcta_municipal_composition.csv', index=False)
    zi['municipalities'] = zi['zcta'].map(comp.groupby('zcta').apply(
        lambda d: '; '.join(f'{m} {s:.0%}' for m, s in zip(d['municipality'], d['share']) if s >= 0.005),
        include_groups=False))
    zi = zi.round({'overlap_km2': 4, 'feature_km2': 4, 'share_of_feature': 4, 'share_of_study_area': 4})
    zi.to_csv(out / 'zctas_intersecting.csv', index=False)
    zgeo = zctas.merge(zi, on='zcta')
    sp.write_gpkg(zgeo, out / 'zctas_intersecting.gpkg', 'zctas_intersecting')
    real = zi[~zi['sliver_overlap']]
    tier_ct = real['tier_composite'].fillna(0).astype(int).value_counts().sort_index()
    rep['zctas_intersecting'] = {
        'total': int(len(zi)), 'non_sliver': int(len(real)), 'sliver_overlaps': sorted(zi.loc[zi['sliver_overlap'], 'zcta']),
        'by_tier_non_sliver': {('not ranked' if t == 0 else f'tier {t}'): int(n) for t, n in tier_ct.items()},
        'not_ranked_non_sliver': sorted(real.loc[~real['in_need_ranking'], 'zcta']),
        'share_of_study_area_in_ranked_zctas': round(float(real.loc[real['in_need_ranking'], 'share_of_study_area'].sum()), 4)}

    # ---- 3. H3 cells ---------------------------------------------------------
    cells = sg.build_area_cells(area4326, name, res, contain)
    pts = sg.cell_centers(cells)
    bad = int((~pts.within(area4326) & ~pts.touches(area4326)).sum())
    attrs = ctx['zcta_attrs']
    lookup = sg.build_cell_zcta_lookup(cells, zctas, crs['area'], attrs, source_col=None)
    summ_lk = sg.summarize_lookup(lookup, flag_col='center_in_zcta', share_name='share_in_center_zcta')
    cz = lookup.loc[lookup['center_in_zcta'], ['h3_index', 'zcta', 'zcta_tier_composite', 'zcta_in_need_ranking']]
    cz = cz.rename(columns={'zcta': 'center_zcta', 'zcta_tier_composite': 'center_zcta_tier_composite',
                            'zcta_in_need_ranking': 'center_zcta_in_need_ranking'})
    cm, _ = sg.attach_polygon_zcta(pts[['h3_index', 'geometry']], munis, 'h3_index', 'center_municipality',
                                   key='municipality')
    c5 = cells[['h3_index', 'geometry']].to_crs(crs['area'])
    cells['share_in_study_area'] = (c5.intersection(area).area / c5.area).round(6).to_numpy()
    cells['crosses_study_area_boundary'] = cells['share_in_study_area'] < 0.999999
    cells = (cells.merge(cz, on='h3_index', how='left').merge(cm[['h3_index', 'center_municipality']], on='h3_index')
             .merge(summ_lk, on='h3_index', how='left'))
    cov = sg.zcta_cell_coverage(area4326, cells.geometry, crs['area'])
    sens = {m: len(sg.h3_cells_for_polygon(area4326, res, m)) for m in sg.CONTAINMENT_MODES}

    # ---- 4. Stations: inside, neighbouring, nearest ---------------------------
    st = stations.copy()
    st5 = st.to_crs(crs['distance'])
    area_d = gpd.GeoSeries([area], crs=crs['area']).to_crs(crs['distance']).iloc[0]
    st['distance_to_study_area_km'] = (st5.distance(area_d) / 1000).round(3).to_numpy()
    st['inside_study_area'] = st['distance_to_study_area_km'] == 0
    reach = max(cfg['station_buffers_m']) / 1000
    near_layer = st[st['distance_to_study_area_km'] <= reach].copy()
    near_layer, _ = sg.attach_polygon_zcta(near_layer, munis, 'station_id', 'municipality', key='municipality')
    prox = sg.station_proximity(gpd.GeoDataFrame({'study_area': [name]}, geometry=[area], crs=crs['area']),
                                st, cfg['station_buffers_m'], crs['distance'], id_col='study_area')
    inside_ids = set(st.loc[st['inside_study_area'], 'station_id'])
    near = {}
    for label, mask in [('any', slice(None)), ('dcfc', st['dcfc_ports'].fillna(0) > 0),
                        ('l2', st['l2_ports'].fillna(0) > 0)]:
        d = sg.nearest_station_distances(cells, st.loc[mask], crs['distance'], label)
        near[label] = d
        cells = cells.merge(d.drop(columns=f'_{label}_projected_km'), on='h3_index', how='left')
    cells['nearest_any_outside_study_area'] = ~cells['nearest_any_station_id'].isin(inside_ids)
    proj_err = max(float((d[f'_{k}_projected_km'] - d[f'nearest_{k}_km']).abs().max()) for k, d in near.items())
    order = ['h3_index', 'h3_resolution', 'study_area', 'containment', 'center_lat', 'center_lon', 'cell_area_m2',
             'share_in_study_area', 'crosses_study_area_boundary', 'center_municipality', 'center_zcta',
             'center_zcta_tier_composite', 'center_zcta_in_need_ranking', 'n_overlapping_zctas',
             'share_in_center_zcta', 'share_outside_any_zcta', 'crosses_zcta_boundary',
             'nearest_any_station_id', 'nearest_any_km', 'nearest_any_zcta', 'nearest_dcfc_station_id',
             'nearest_dcfc_km', 'nearest_dcfc_zcta', 'nearest_l2_station_id', 'nearest_l2_km', 'nearest_l2_zcta',
             'nearest_any_outside_study_area', 'geometry']
    cells = cells[order]
    leaked = [c for c in cells.columns if c.lower() in sg.FORBIDDEN_CELL_COLUMNS]
    if leaked:
        raise AssertionError(f'H3 cell layer must not carry demand columns: {leaked}')
    sp.write_geojson(cells, out / f'h3_cells{sfx}.geojson')
    lookup.insert(1, 'h3_resolution', res)
    lookup.to_csv(out / f'h3_zcta_lookup{sfx}.csv', index=False)
    near_layer = near_layer.sort_values('station_id', key=lambda s: s.str.zfill(12))
    sp.write_geojson(near_layer, out / 'public_stations.geojson')

    # ---- 5. Census blocks (source resolution) --------------------------------
    blk = {}
    ring = area.buffer(cfg['block_context_buffer_m'])
    mask = gpd.GeoSeries([ring], crs=crs['area']).to_crs(4269).iloc[0]
    blocks = sg.standardize_blocks(gpd.read_file(ctx['block_zip'], mask=mask, engine='pyogrio'))
    blocks = sg.merge_block_counts(blocks, ctx['pl'], blk)
    blocks = sg.assign_blocks_to_zcta(blocks, zctas)
    ip = gpd.GeoSeries(gpd.points_from_xy(blocks['intpt_lon'], blocks['intpt_lat']), crs=4269).to_crs(crs['area'])
    blocks['in_study_area'] = ip.within(area).to_numpy()
    b5 = blocks.to_crs(crs['area'])
    share = (b5.intersection(area).area / b5.area.where(b5.area > 0)).fillna(1.0)
    blocks['share_in_study_area'] = share.round(6).to_numpy()
    land = blocks['aland_m2'] / 1e6
    blocks['occupied_units_per_land_km2'] = np.where(land > 0, blocks['H1_002N'] / land, np.nan).round(2)
    inside_b = blocks[blocks['in_study_area']]
    straddle = inside_b[(inside_b['share_in_study_area'] < 0.99)]
    blk.update({'context_buffer_m': cfg['block_context_buffer_m'], 'context_blocks': int(len(blocks)),
                'blocks_in_study_area': int(len(inside_b)),
                'blocks_in_study_area_straddling_boundary': int(len(straddle)),
                'occupied_units_in_straddling_blocks': int(straddle['H1_002N'].sum()),
                'blocks_outside_all_zctas': int(blocks['zcta_2020'].isna().sum()),
                'study_area_totals_by_block_internal_point': {
                    'P1_001N_population': int(inside_b['P1_001N'].sum()),
                    'H1_001N_housing_units': int(inside_b['H1_001N'].sum()),
                    'H1_002N_occupied_units': int(inside_b['H1_002N'].sum())},
                'urban_land_share_in_study_area': round(float(
                    inside_b.loc[inside_b['urban_rural_2020'] == 'U', 'aland_m2'].sum()
                    / max(inside_b['aland_m2'].sum(), 1)), 4),
                'nesting_check_zctas': sg.block_nesting_check(blocks[blocks['zcta_2020'].isin(zi['zcta'])],
                                                              zctas, crs['area'])})
    bz = (inside_b.groupby('zcta_2020')['H1_002N'].sum().rename('occupied_units_in_study_area_blocks')
          .rename_axis('zcta').reset_index())
    zi = zi.merge(bz, on='zcta', how='left')
    full = zctas[zctas['zcta'].isin(zi['zcta'])].to_crs(crs['area'])
    full = full[full.within(ring)]
    sums = blocks[blocks['zcta_2020'].isin(full['zcta'])].groupby('zcta_2020')[['H1_001N', 'H1_002N']].sum()
    dhc = ctx['dhc'].set_index('zcta').reindex(sums.index)
    blk['dhc_reconciliation_zctas_fully_loaded'] = {
        'zctas_checked': int(len(sums)),
        'housing_units_mismatches': int((sums['H1_001N'] != dhc['H1_001N']).sum()),
        'occupied_units_mismatches': int((sums['H1_002N'] != dhc['H3_002N']).sum())}
    bcols = ['block_geoid', 'county_fips', 'tract', 'zcta_2020', 'in_study_area', 'share_in_study_area',
             'urban_rural_2020', 'aland_m2', 'awater_m2', 'pop20', 'housing20', 'P1_001N', 'H1_001N', 'H1_002N',
             'H1_003N', 'occupied_units_per_land_km2', 'intpt_lat', 'intpt_lon', 'geometry']
    sp.write_gpkg(blocks[bcols], out / 'census_blocks_2020.gpkg', 'census_blocks_2020')

    # ---- 6. Report -----------------------------------------------------------
    p = prox.iloc[0]
    rep['h3'] = {'cells': int(len(cells)), 'duplicates': int(cells['h3_index'].duplicated().sum()),
                 'centres_outside_study_area': bad, **cov,
                 'cells_crossing_study_area_boundary': int(cells['crosses_study_area_boundary'].sum()),
                 'cells_crossing_zcta_boundary': int(cells['crosses_zcta_boundary'].sum()),
                 'cells_centre_outside_any_zcta': int(cells['center_zcta'].isna().sum()),
                 'cells_by_centre_zcta_tier': {('not ranked' if pd.isna(t) else f'tier {int(t)}'): int(n) for t, n in
                                               cells['center_zcta_tier_composite'].value_counts(dropna=False)
                                               .sort_index().items()},
                 'cells_by_centre_municipality': cells['center_municipality'].fillna('unincorporated')
                 .value_counts().to_dict(),
                 'containment_sensitivity_cells': sens, 'lookup_rows': int(len(lookup)),
                 'max_lookup_share_sum': round(float(lookup.groupby('h3_index')['overlap_share'].sum().max()), 6)}
    rep['stations'] = {
        'source': 'frozen AFDC snapshot, Milestone 2 filter (public, existing, electric, Colorado)',
        'inside_study_area': int(p['stations_inside_polygon']),
        'l2_ports_inside': int(p['l2_ports_inside_polygon']), 'dcfc_ports_inside': int(p['dcfc_ports_inside_polygon']),
        **{k: int(v) for k, v in p.items() if k.startswith(('stations_outside', 'dcfc_stations_outside', 'other_zctas'))},
        'station_layer_rows': int(len(near_layer)), 'station_layer_reach_km': reach,
        'station_layer_outside_study_area': int((~near_layer['inside_study_area']).sum()),
        'nearest_any_km': _stats(cells['nearest_any_km']), 'nearest_dcfc_km': _stats(cells['nearest_dcfc_km']),
        'nearest_l2_km': _stats(cells['nearest_l2_km']),
        'cells_nearest_station_outside_study_area': int(cells['nearest_any_outside_study_area'].sum()),
        'max_projected_vs_geodesic_diff_km': round(proj_err, 4)}
    rep['census_blocks'] = blk
    rep['comparison'] = ctx['comparison_records'] + [{
        'zcta': name, 'role': 'study_area', 'n_cells': int(len(cells)),
        'stations_inside_polygon': int(p['stations_inside_polygon']),
        'stations_outside_within_1km': int(p['stations_outside_within_1km']),
        'stations_outside_within_2km': int(p['stations_outside_within_2km']),
        'stations_outside_within_5km': int(p['stations_outside_within_5km']),
        'nearest_any_km_median': float(cells['nearest_any_km'].median()),
        'nearest_dcfc_km_median': float(cells['nearest_dcfc_km'].median())}]
    zi.to_csv(out / 'zctas_intersecting.csv', index=False)
    rep['outputs'] = {f'{name}/{q.name}': q.stat().st_size for q in sorted(out.glob('*')) if q.is_file()
                      and not q.name.startswith('coverage_report')}
    if ctx['make_map']:
        import site_selection_map
        fig = sp.FIGURE_DIR / (spec['map_figure'] if res == 9 else spec['map_figure'].replace('.png', f'{sfx}.png'))
        site_selection_map.draw_study_area(fig, spec['label'], area, zgeo, munis, cells, near_layer, blocks, rep)
        rep['outputs'][f'figures/{fig.name}'] = fig.stat().st_size
    return rep, zi


def render_markdown(rep: dict, zi: pd.DataFrame, shared: dict) -> str:
    h, st, b, g = rep['h3'], rep['stations'], rep['census_blocks'], rep['geometry']
    ztab = zi[['zcta', 'is_anchor', 'tier_composite', 'rank_composite', 'special_use_flag', 'overlap_km2',
               'share_of_feature', 'share_of_study_area', 'sliver_overlap', 'municipalities',
               'occupied_units_in_study_area_blocks']].copy()
    ztab['tier_composite'] = ztab['tier_composite'].map(lambda t: 'not ranked' if pd.isna(t) else int(t))
    mtab = pd.DataFrame(rep['municipalities_intersecting'])[['municipality', 'overlap_km2', 'share_of_feature',
                                                               'share_of_study_area']]
    comp = pd.DataFrame(rep['comparison']).round(3)
    vc = rep.get('vintage_check_tiger2020_place')
    anchors = rep.get('anchor_share_inside_study_area')
    s = lambda d: ', '.join(f'{k} {v}' for k, v in d.items())  # noqa: E731
    return f"""# {rep['label']}: H3 coverage and data-quality report (res {rep['h3_resolution']})

Generated {shared['generated_utc']} by `src/site_selection_study_areas.py`. Machine-readable:
`coverage_report_r{rep['h3_resolution']}.json`. Phase 1 descriptive layers only; no scoring.

## What this report does not claim

{chr(10).join('- ' + c for c in rep['claims_not_made'])}

## Study-area definition and geometry

- {rep['definition']}
- Area {g['area_km2']} km2; valid {g['valid']}; {g['polygon_parts']} polygon part(s) (largest km2: {g['largest_parts_km2']});
  {g['interior_rings']} interior ring(s) (enclaves of other jurisdictions); main part holds {g['connected_main_part_share']:.1%} of the area.
{f"- Vintage check vs TIGER/Line 2020 place: {s(vc)}." if vc else ''}
{f"- Anchor ZCTA share inside the study area: {s(anchors)}." if anchors else ''}
- Unincorporated share of the study area: {rep['unincorporated_share_of_study_area']:.1%}. 2020 Census-urban share of block land
  inside: {b['urban_land_share_in_study_area']:.1%}.

Municipalities intersecting the study area (DOLA):

{sp._md_table(mtab.round(4))}

## ZCTAs intersecting the study area (all tiers)

{rep['zctas_intersecting']['total']} ZCTAs intersect; {rep['zctas_intersecting']['non_sliver']} after excluding sliver contacts
(< {shared['sliver']['max_km2']} km2 and < {shared['sliver']['max_share_of_zcta']:.0%} of the ZCTA: {rep['zctas_intersecting']['sliver_overlaps'] or 'none'}).
Non-sliver ZCTAs by frozen Milestone 3 composite tier: {s(rep['zctas_intersecting']['by_tier_non_sliver'])}.
Not ranked: {rep['zctas_intersecting']['not_ranked_non_sliver'] or 'none'}. Share of the study area in ranked ZCTAs:
{rep['zctas_intersecting']['share_of_study_area_in_ranked_zctas']:.1%}. `municipalities` gives each ZCTA's own make-up.
Occupied units are 2020 PL 94-171 block counts (internal point in both the ZCTA and the study area), not estimates.

{sp._md_table(ztab)}

## H3 cells (resolution {rep['h3_resolution']}, centre containment)

- {h['cells']} cells; duplicates {h['duplicates']}; centres outside the study area {h['centres_outside_study_area']}.
- Study area covered by cells: {h['share_of_zcta_covered_by_cells']:.1%}; area not covered {h['zcta_area_not_covered_km2']} km2;
  cell area outside the study area {h['cell_area_outside_zcta_km2']} km2. Cells crossing the study-area edge:
  {h['cells_crossing_study_area_boundary']}.
- Cells crossing a ZCTA boundary: {h['cells_crossing_zcta_boundary']}; cells whose centre is in no ZCTA:
  {h['cells_centre_outside_any_zcta']}. Lookup rows {h['lookup_rows']}; largest per-cell share sum {h['max_lookup_share_sum']}.
- Cells by centre-ZCTA tier: {s(h['cells_by_centre_zcta_tier'])}.
- Cells by centre municipality: {s(h['cells_by_centre_municipality'])}.
- Containment sensitivity (cells): {s(h['containment_sensitivity_cells'])}; only `center` is used.

## Existing public stations (frozen AFDC snapshot)

- Inside the study area: {st['inside_study_area']} stations ({st['l2_ports_inside']} L2 ports, {st['dcfc_ports_inside']} DC fast ports).
- Outside the boundary (straight line from the edge): {st['stations_outside_within_1km']} within 1 km, {st['stations_outside_within_2km']}
  within 2 km, {st['stations_outside_within_5km']} within 5 km, {st['stations_outside_within_10km']} within 10 km. Neighbouring
  stations are included in every distance.
- Cell centre to nearest station, km: any {s(st['nearest_any_km'])}; DC fast {s(st['nearest_dcfc_km'])}; Level 2 {s(st['nearest_l2_km'])}.
  Cells whose nearest station is outside the study area: {st['cells_nearest_station_outside_study_area']}.
- Station layer `public_stations.geojson`: {st['station_layer_rows']} stations within {st['station_layer_reach_km']:g} km
  ({st['station_layer_outside_study_area']} outside the study area). Distances are WGS84 geodesic from real station
  coordinates; largest gap vs the UTM 13N search distance {st['max_projected_vs_geodesic_diff_km']} km.

## Census 2020 blocks (source resolution; no H3 allocation)

- {b['blocks_in_study_area']} blocks have their internal point in the study area ({b['context_blocks']} incl. the
  {b['context_buffer_m']} m context ring). Totals by internal point: {s(b['study_area_totals_by_block_internal_point'])}.
- {b['blocks_in_study_area_straddling_boundary']} of those blocks straddle the study-area edge ({b['occupied_units_in_straddling_blocks']}
  occupied units), so study-area totals are block-assignment counts, not exact polygon totals.
- Checks: blocks without PL counts {b['blocks_without_pl_counts']}; occupied + vacant != total {b['blocks_occupied_plus_vacant_ne_total']};
  PL vs TIGER housing mismatches {b['blocks_pl_housing_ne_tiger_housing20']}; ZCTA nesting {b['nesting_check_zctas']};
  DHC reconciliation for fully loaded ZCTAs {b['dhc_reconciliation_zctas_fully_loaded']}.

## Comparison with the rural and special-use cases

80835 and 80840 are recomputed with the same functions; values match the committed pilot summary:
{shared['comparison_matches_pilot_summary']}. 80840 is a special-use QA case, not a candidate.

{sp._md_table(comp)}

## Frozen inputs

{chr(10).join(f'- `{k}` SHA-256 `{v}` (unchanged)' for k, v in shared['frozen_inputs_unchanged'].items())}
"""


def main():
    ap = argparse.ArgumentParser(description='H3 Phase 1 study areas (Boulder, Denver)')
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
        ('dhc', 'dhc_2020_zcta_housing.csv'), ('place', 'tl_2020_08_place.zip'), ('dola', 'dola_municipalities.geojson')]}
    afdc = sp._require(Path(resolve_raw(None, 'alt_fuel_stations*.csv', 'afdc_co_stations.csv')),
                       'Place the frozen AFDC snapshot in data/raw/ (see data/README.md).')
    frozen = {q: sg.sha256_file(q) for q in (sg.NEED_RANKING_CSV, sg.NEED_RANKING_REPORT, afdc)}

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
    dhc = pd.read_csv(req['dhc'], dtype=str).rename(columns={'zip code tabulation area': 'zcta'})
    for c in ('H1_001N', 'H3_002N'):
        dhc[c] = pd.to_numeric(dhc[c])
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
    ctx = {'cfg': cfg, 'scfg': scfg, 'zctas': zctas, 'ranking': ranking, 'munis': munis,
           'places': gpd.read_file(req['place'], engine='pyogrio'), 'stations': stations, 'zcta_attrs': attrs,
           'pl': sg.read_pl_blocks(req['pl']), 'block_zip': req['block'], 'dhc': dhc,
           'not_rankable': set(nr['coverage_audit']['not_rankable_zctas']), 'make_map': not a.no_map,
           'comparison_records': json.loads(comp[['zcta', 'role'] + COMPARE_FIELDS].to_json(orient='records'))}
    results = {name: run_area(name, scfg['study_areas'][name], ctx) for name in areas}

    after = {q: sg.sha256_file(q) for q in frozen}
    if after != frozen:
        raise AssertionError('A frozen input changed during the run')
    shared = {'generated_utc': sp._now(), 'library_versions': sg.library_versions(),
              'municipal_boundary_source': sg.load_study_config()['municipal_boundaries'],
              'municipal_geometries_repaired_with_make_valid': repaired,
              'municipal_names_on_several_place_codes': sg.duplicate_municipal_names(munis),
              'sources': json.loads((sg.RAW_GEO / 'site_selection_sources.json').read_text())['sources'],
              'station_validation': st_log, 'sliver': scfg['sliver_overlap'],
              'comparison_matches_pilot_summary': matches,
              'frozen_inputs_unchanged': {sg.repo_relative(q): h for q, h in frozen.items()}}
    for name, (rep, zi) in results.items():
        out = sg.OUT_DIR / name
        res = rep['h3_resolution']
        (out / f'coverage_report_r{res}.json').write_text(json.dumps({**rep, 'shared': shared}, indent=2,
                                                                     default=str) + '\n')
        (out / f'coverage_report_r{res}.md').write_text(render_markdown(rep, zi, shared))
        print(f"{rep['label']}: {rep['geometry']['area_km2']} km2, {rep['h3']['cells']} cells, "
              f"{rep['zctas_intersecting']['non_sliver']} ZCTAs, {rep['stations']['inside_study_area']} stations "
              f"inside; outputs in {sg.repo_relative(out)}/")


if __name__ == '__main__':
    main()
