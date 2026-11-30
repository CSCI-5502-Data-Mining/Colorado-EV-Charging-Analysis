"""Geospatial helpers for H3 site-selection Phase 1 (pilot foundation).

Pure, testable functions used by src/site_selection_pilot.py. Nothing here
ranks, scores, or recommends a site. Hexagons are analysis cells, not buildable
sites, and no household, renter, or population count is ever allocated to an H3
cell: Census counts stay at their source geography (block or ZCTA).

Coordinate reference systems (see config/site_selection_pilot.json):
  * EPSG:4269 (NAD83 geographic) -- native CRS of Census TIGER/Line files.
  * EPSG:4326 (WGS84 geographic) -- required by H3 and RFC 7946 GeoJSON; AFDC
    latitude/longitude are treated as WGS84. PROJ applies NAD83 -> WGS84 as a
    ballpark (null) transform: coordinates are unchanged. The real datum offset
    in Colorado is about 1-2 m, far below an H3 res-9 edge (~200 m).
  * EPSG:5070 (NAD83 / Conus Albers, equal-area) -- every area and overlap share.
  * EPSG:26913 (NAD83 / UTM 13N) -- buffers and nearest-station search
    (straight-line, not road network or drive time). Valid for longitudes
    -108..-102, which covers every pilot ZCTA; a guard raises outside that range.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

import geopandas as gpd
import h3
import numpy as np
import pandas as pd
import shapely
from pyproj import CRS, Geod
from shapely.geometry import Polygon

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_and_eda import ALIAS, pick, zips  # noqa: E402  (same AFDC field rules as Milestone 2)

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data' / 'raw'
RAW_GEO = RAW / 'geo'
OUT_DIR = ROOT / 'data' / 'processed' / 'site_selection'
INTERIM_DIR = ROOT / 'data' / 'interim' / 'site_selection'
CONFIG_PATH = ROOT / 'config' / 'site_selection_pilot.json'
NEED_RANKING_CSV = ROOT / 'data' / 'processed' / 'need_ranking.csv'
NEED_RANKING_REPORT = ROOT / 'data' / 'processed' / 'need_ranking_report.json'

CONTAINMENT_MODES = ('center', 'full', 'overlap')
# Same public/existing/electric criteria as clean_stations() in src/prepare_and_eda.py.
AFDC_FILTERS = (('state', ('CO', 'COLORADO')), ('fuel', ('ELEC',)),
                ('access', ('PUBLIC',)), ('status', ('E',)))
PORT_FIELDS = (('l1_ports', 'l1'), ('l2_ports', 'l2'), ('dcfc_ports', 'dc'))
# Column names that would imply an H3-level demand estimate. They must never
# appear on the H3 cell layer (tests enforce this).
FORBIDDEN_CELL_COLUMNS = ('households', 'occupied_units', 'occupied_housing_units',
                          'renter_households', 'renters', 'population', 'pop',
                          'ev_count', 'est_households', 'housing_units', 'demand')
GEOD = Geod(ellps='WGS84')


# --------------------------------------------------------------------------
# Config, provenance, and small utilities
# --------------------------------------------------------------------------
def load_config(path=CONFIG_PATH, resolution=None) -> dict:
    cfg = json.loads(Path(path).read_text())
    if resolution is not None:
        cfg['h3_resolution'] = resolution
    validate_config(cfg)
    return cfg


def validate_config(cfg: dict) -> None:
    validate_resolution(cfg['h3_resolution'], cfg.get('allowed_h3_resolutions', (9, 10)))
    if cfg['h3_containment'] not in CONTAINMENT_MODES:
        raise ValueError(f'h3_containment must be one of {CONTAINMENT_MODES}')
    pilots, qa = list(cfg['pilot_zctas']), list(cfg.get('special_use_qa_zctas', []))
    for code in pilots + qa:
        if not isinstance(code, str) or not re.fullmatch(r'\d{5}', code):
            raise ValueError(f'ZCTA code {code!r} must be a five-digit string')
    if set(pilots) & set(qa):
        raise ValueError('A special-use QA ZCTA must not also be a pilot ZCTA')
    crs = cfg['crs']
    if CRS.from_user_input(crs['h3_input']) != CRS.from_epsg(4326):
        raise ValueError('H3 input CRS must be EPSG:4326 (WGS84 lat/lng)')
    for k in ('area', 'distance'):
        if not CRS.from_user_input(crs[k]).is_projected:
            raise ValueError(f'{k} CRS must be projected (metres)')


def validate_resolution(res, allowed=(9, 10)) -> int:
    if isinstance(res, bool) or not isinstance(res, (int, np.integer)) or int(res) not in tuple(allowed):
        raise ValueError(f'H3 resolution {res!r} not allowed; configured options are {list(allowed)}')
    return int(res)


def sha256_file(path) -> str:
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def repo_relative(path) -> str:
    try:
        return Path(path).resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return Path(path).name


def library_versions() -> dict:
    import platform
    import pyogrio
    import pyproj
    return {'python': platform.python_version(), 'h3': h3.__version__,
            'geopandas': gpd.__version__, 'shapely': shapely.__version__,
            'geos': shapely.geos_version_string, 'pyproj': pyproj.__version__,
            'proj': pyproj.proj_version_str, 'pyogrio': pyogrio.__version__,
            'gdal': pyogrio.__gdal_version_string__, 'pandas': pd.__version__,
            'numpy': np.__version__}


def require_crs(gdf: gpd.GeoDataFrame, name: str) -> None:
    if gdf.crs is None:
        raise ValueError(f'{name} has no CRS; refusing to guess coordinates')


def check_distance_crs_extent(gdf: gpd.GeoDataFrame, distance_crs) -> None:
    """Raise if the data fall outside the longitude range of the distance CRS."""
    aou = CRS.from_user_input(distance_crs).area_of_use
    minx, _, maxx, _ = gdf.to_crs(4326).total_bounds
    if aou and (minx < aou.west - 0.5 or maxx > aou.east + 0.5):
        raise ValueError(f'Data longitude {minx:.2f}..{maxx:.2f} is outside the area of use of '
                         f'{distance_crs} ({aou.west}..{aou.east}); choose another distance CRS')


# --------------------------------------------------------------------------
# Geometry validation
# --------------------------------------------------------------------------
def _polygonal_part(geom):
    """Keep only polygonal parts (make_valid can return lines in a collection)."""
    if geom.geom_type in ('Polygon', 'MultiPolygon'):
        return geom
    polys = [g for g in getattr(geom, 'geoms', []) if g.geom_type in ('Polygon', 'MultiPolygon')]
    return shapely.union_all(polys) if polys else Polygon()


def repair_geometries(gdf: gpd.GeoDataFrame, id_col: str):
    """Missing/empty boundary -> raise; invalid -> shapely.make_valid (polygonal parts).

    Returns (gdf, repaired_ids). A missing boundary is an error rather than a
    silent drop, so no pilot can be processed without its polygon.
    """
    missing = gdf.geometry.isna() | gdf.geometry.is_empty
    if missing.any():
        raise ValueError(f'Missing or empty boundary for {id_col} '
                         f'{sorted(gdf.loc[missing, id_col].astype(str))}')
    invalid = ~gdf.geometry.is_valid
    repaired = sorted(gdf.loc[invalid, id_col].astype(str))
    if invalid.any():
        gdf = gdf.copy()
        fixed = shapely.make_valid(gdf.loc[invalid].geometry.values)
        gdf.loc[invalid, 'geometry'] = gpd.GeoSeries([_polygonal_part(g) for g in fixed],
                                                     index=gdf.index[invalid], crs=gdf.crs)
        if (~gdf.geometry.is_valid).any() or gdf.geometry.is_empty.any():
            raise ValueError(f'Could not repair geometry for {repaired}')
    return gdf, repaired


def geometry_audit(gdf: gpd.GeoDataFrame) -> dict:
    g = gdf.geometry
    return {'features': int(len(gdf)),
            'null_or_empty': int((g.isna() | g.is_empty).sum()),
            'invalid': int((~g.is_valid).sum()),
            'multipart': int((g.geom_type == 'MultiPolygon').sum()),
            'with_interior_rings': int(sum(1 for x in g if x is not None and any(
                len(p.interiors) for p in getattr(x, 'geoms', [x])))),
            'vertices': int(shapely.get_num_coordinates(g.values).sum())}


# --------------------------------------------------------------------------
# ZCTA polygons and the frozen need-ranking join
# --------------------------------------------------------------------------
def standardize_zcta_polygons(raw: gpd.GeoDataFrame):
    """TIGER ZCTA5 layer -> zcta (5-digit string), land/water area, geometry."""
    require_crs(raw, 'ZCTA polygons')
    code_col = 'ZCTA5CE20' if 'ZCTA5CE20' in raw.columns else 'zcta'
    codes = zips(raw[code_col].astype('string'))
    if codes.isna().any():
        raise ValueError(f'Non five-digit ZCTA codes in polygon source: '
                         f'{raw.loc[codes.isna(), code_col].tolist()[:10]}')
    n = len(raw)
    aland = pd.to_numeric(raw['ALAND20'], errors='coerce').to_numpy() if 'ALAND20' in raw else np.full(n, np.nan)
    awater = pd.to_numeric(raw['AWATER20'], errors='coerce').to_numpy() if 'AWATER20' in raw else np.full(n, np.nan)
    out = gpd.GeoDataFrame({'zcta': codes.astype(str).to_numpy(), 'aland_m2': aland,
                            'awater_m2': awater}, geometry=raw.geometry.to_numpy(), crs=raw.crs)
    dup = out['zcta'].duplicated(keep=False)
    if dup.any():
        raise ValueError(f'Duplicate ZCTA polygons: {sorted(out.loc[dup, "zcta"].unique())}')
    out, repaired = repair_geometries(out, 'zcta')
    return out.sort_values('zcta').reset_index(drop=True), repaired


def load_zcta_polygons(path, bbox):
    raw = gpd.read_file(path, bbox=tuple(bbox), engine='pyogrio',
                        columns=['ZCTA5CE20', 'ALAND20', 'AWATER20'])
    return standardize_zcta_polygons(raw)


def read_need_ranking(path=NEED_RANKING_CSV) -> pd.DataFrame:
    """Read the frozen ranking with codes as strings (leading zeros preserved)."""
    return pd.read_csv(path, dtype={'zcta': 'string', 'zip3': 'string'})


def assert_ranking_preserved(original: pd.DataFrame, joined: pd.DataFrame) -> None:
    """Raise unless every original row and value survives the join exactly."""
    if len(original) != len(joined):
        raise AssertionError('Join changed the number of ranking rows')
    a = original.reset_index(drop=True)
    b = joined[list(original.columns)].reset_index(drop=True)
    for col in original.columns:
        x, y = a[col], b[col]
        if pd.api.types.is_numeric_dtype(x) and pd.api.types.is_numeric_dtype(y):
            same = np.array_equal(x.to_numpy(dtype=float), y.to_numpy(dtype=float), equal_nan=True)
        else:
            same = bool((x.astype('string').fillna('<NA>') == y.astype('string').fillna('<NA>')).all())
        if not same:
            raise AssertionError(f'Join altered frozen ranking column {col!r}')


def join_need_ranking(ranking: pd.DataFrame, polygons: gpd.GeoDataFrame):
    """Left-join every ranked ZCTA to its polygon by five-digit code.

    Every ranking row and value is preserved unchanged (asserted). Rows without
    a polygon stay in the output with polygon_matched=False and are returned in
    the unmatched list.
    """
    require_crs(polygons, 'ZCTA polygons')
    codes = ranking['zcta'].astype('string').str.strip()
    bad = ~codes.str.fullmatch(r'\d{5}').fillna(False)
    if bad.any():
        raise ValueError(f'Ranking has non five-digit codes: {codes[bad].tolist()}')
    if codes.duplicated().any():
        raise ValueError(f'Ranking has duplicate ZCTA codes: {sorted(codes[codes.duplicated()])}')
    poly = pd.DataFrame(polygons[['zcta', 'aland_m2', 'awater_m2', 'geometry']])
    poly['zcta'] = poly['zcta'].astype('string')
    j = ranking.assign(zcta=codes).merge(poly, on='zcta', how='left', validate='one_to_one')
    j['polygon_matched'] = j['geometry'].notna()
    joined = gpd.GeoDataFrame(j, geometry='geometry', crs=polygons.crs)
    assert_ranking_preserved(ranking, joined)
    unmatched = sorted(joined.loc[~joined['polygon_matched'], 'zcta'].astype(str))
    return joined, unmatched


def zcta_join_audit(ranking: pd.DataFrame, polygons: gpd.GeoDataFrame,
                    m3_codes=(), not_rankable=(), prefixes=('80', '81')) -> pd.DataFrame:
    """One row per code in ranking U Milestone-3 codes U polygons with a CO prefix."""
    rk = ranking[['zcta', 'tier_composite', 'rank_composite', 'special_use_flag']].copy()
    rk['zcta'] = rk['zcta'].astype(str)
    pz = pd.DataFrame(polygons[['zcta', 'aland_m2']])
    pz = pz[pz['zcta'].str[:2].isin(prefixes) | pz['zcta'].isin(set(rk['zcta']) | set(m3_codes))]
    codes = sorted(set(rk['zcta']) | set(pz['zcta']) | set(map(str, m3_codes)))
    a = pd.DataFrame({'zcta': codes}).merge(rk, on='zcta', how='left').merge(pz, on='zcta', how='left')
    a['in_need_ranking'] = a['zcta'].isin(set(rk['zcta']))
    a['in_m3_colorado_codes'] = a['zcta'].isin(set(map(str, m3_codes)))
    a['m3_not_rankable'] = a['zcta'].isin(set(map(str, not_rankable)))
    a['polygon_matched'] = a['zcta'].isin(set(pz['zcta']))
    a['aland_km2'] = (a['aland_m2'] / 1e6).round(4)
    cols = ['zcta', 'in_need_ranking', 'in_m3_colorado_codes', 'm3_not_rankable', 'polygon_matched',
            'tier_composite', 'rank_composite', 'special_use_flag', 'aland_km2']
    return a[cols]


def select_zctas(polygons: gpd.GeoDataFrame, codes) -> gpd.GeoDataFrame:
    """Polygons for the requested codes; raise if any boundary is missing."""
    codes = [str(c) for c in codes]
    missing = sorted(set(codes) - set(polygons['zcta']))
    if missing:
        raise ValueError(f'No 2020 ZCTA boundary for requested ZCTA(s) {missing}')
    sel = polygons[polygons['zcta'].isin(codes)].copy()
    if (sel.geometry.isna() | sel.geometry.is_empty).any():
        raise ValueError('Requested ZCTA has a missing or empty boundary')
    return sel.sort_values('zcta').reset_index(drop=True)


def adjacent_zctas(polygons: gpd.GeoDataFrame, codes, distance_crs, tol_m=1.0) -> pd.DataFrame:
    """ZCTAs sharing a boundary with (within tol_m of) each requested code."""
    p = polygons[['zcta', 'geometry']].to_crs(distance_crs)
    target = p[p['zcta'].isin(codes)].copy()
    target['geometry'] = target.buffer(tol_m)
    j = gpd.sjoin(p, target, predicate='intersects', how='inner', lsuffix='n', rsuffix='t')
    j = j[j['zcta_n'] != j['zcta_t']]
    return (j[['zcta_t', 'zcta_n']].rename(columns={'zcta_t': 'zcta', 'zcta_n': 'adjacent_zcta'})
            .drop_duplicates().sort_values(['zcta', 'adjacent_zcta']).reset_index(drop=True))


# --------------------------------------------------------------------------
# H3 cells
# --------------------------------------------------------------------------
def h3_cells_for_polygon(geom, res: int, contain: str = 'center') -> list:
    """H3 cells for one (Multi)Polygon in EPSG:4326 (shapely x = lon, y = lat).

    'center' uses the stable h3.h3shape_to_cells (cell centre inside the
    polygon, holes respected). 'full'/'overlap' use the experimental
    h3.h3shape_to_cells_experimental and are only used for sensitivity counts.
    """
    res = validate_resolution(res, (9, 10))
    if contain not in CONTAINMENT_MODES:
        raise ValueError(f'Unknown containment {contain!r}')
    shape = h3.geo_to_h3shape(geom)  # reads __geo_interface__ (GeoJSON lon, lat order)
    cells = (h3.h3shape_to_cells(shape, res) if contain == 'center'
             else h3.h3shape_to_cells_experimental(shape, res, contain))
    return sorted(cells)


def cell_polygon(cell: str) -> Polygon:
    """H3 cell boundary as a shapely polygon in lon/lat (h3 returns lat, lng)."""
    return Polygon([(lng, lat) for lat, lng in h3.cell_to_boundary(cell)])


def build_h3_cells(zctas: gpd.GeoDataFrame, res: int, contain: str = 'center',
                   area_crs='EPSG:5070') -> gpd.GeoDataFrame:
    """One row per unique H3 cell selected for the given ZCTAs.

    zctas needs columns zcta, pilot_role, geometry. With 'center' containment a
    cell belongs to exactly one ZCTA. With 'full'/'overlap' a cell selected by
    two ZCTAs is kept once, assigned to the ZCTA holding the larger share.
    """
    require_crs(zctas, 'ZCTA polygons')
    z = zctas.to_crs(4326)
    rows = [(c, r.zcta, r.pilot_role) for r in z.itertuples()
            for c in h3_cells_for_polygon(r.geometry, res, contain)]
    pairs = pd.DataFrame(rows, columns=['h3_index', 'source_zcta', 'pilot_role'])
    if pairs.empty:
        raise ValueError('No H3 cells generated; check polygon CRS and resolution')
    pairs['n_selecting_zctas'] = pairs.groupby('h3_index')['source_zcta'].transform('size')
    multi = pairs[pairs['n_selecting_zctas'] > 1]
    if not multi.empty:
        za = zctas.to_crs(area_crs).set_index('zcta').geometry
        cp = gpd.GeoSeries([cell_polygon(c) for c in multi['h3_index']], crs=4326).to_crs(area_crs)
        share = [cp.iloc[i].intersection(za[zc]).area for i, zc in enumerate(multi['source_zcta'])]
        keep = (multi.assign(_share=share)
                .sort_values(['h3_index', '_share', 'source_zcta'], ascending=[True, False, True])
                .drop_duplicates('h3_index').drop(columns='_share'))
        pairs = pd.concat([pairs[pairs['n_selecting_zctas'] == 1], keep])
    pairs = pairs.sort_values(['source_zcta', 'h3_index']).reset_index(drop=True)
    centers = [h3.cell_to_latlng(c) for c in pairs['h3_index']]
    cells = gpd.GeoDataFrame(
        pairs.assign(h3_resolution=res, containment=contain,
                     center_lat=[round(c[0], 7) for c in centers],
                     center_lon=[round(c[1], 7) for c in centers],
                     cell_area_m2=[round(h3.cell_area(c, 'm^2'), 1) for c in pairs['h3_index']]),
        geometry=[cell_polygon(c) for c in pairs['h3_index']], crs='EPSG:4326')
    return cells[['h3_index', 'h3_resolution', 'source_zcta', 'pilot_role', 'containment',
                  'n_selecting_zctas', 'center_lat', 'center_lon', 'cell_area_m2', 'geometry']]


def cell_centers(cells: gpd.GeoDataFrame, extra=('source_zcta',)) -> gpd.GeoDataFrame:
    cols = ['h3_index'] + [c for c in extra if c in cells.columns]
    return gpd.GeoDataFrame(cells[cols].copy(),
                            geometry=gpd.points_from_xy(cells['center_lon'], cells['center_lat']),
                            crs='EPSG:4326')


def verify_center_containment(cells: gpd.GeoDataFrame, zctas: gpd.GeoDataFrame) -> int:
    """Count cells whose centre is NOT covered by their source ZCTA (expected 0)."""
    poly = zctas.to_crs(4326).set_index('zcta').geometry
    pts = cell_centers(cells)
    return int(sum(not poly[z].covers(p) for z, p in zip(pts['source_zcta'], pts.geometry)))


def build_cell_zcta_lookup(cells: gpd.GeoDataFrame, zctas: gpd.GeoDataFrame,
                           area_crs='EPSG:5070', zcta_attrs: pd.DataFrame = None,
                           source_col='source_zcta') -> pd.DataFrame:
    """Many-to-many lookup: every (cell, ZCTA) pair with a positive overlap.

    overlap_share is the share of the cell's equal-area (EPSG:5070) area inside
    that ZCTA; center_in_zcta marks the ZCTA holding the cell centre. Shares sum
    to < 1 where part of a cell lies outside every 2020 ZCTA. source_col=None
    (study areas, whose cells come from a study-area polygon rather than a
    ZCTA) omits the source columns; center_in_zcta then carries the assignment.
    """
    require_crs(cells, 'H3 cells')
    require_crs(zctas, 'ZCTA polygons')
    c = cells[['h3_index'] + ([source_col] if source_col else []) + ['geometry']].to_crs(area_crs)
    c['cell_area_5070_m2'] = c.area
    z = zctas[['zcta', 'geometry']].to_crs(area_crs)
    ov = gpd.overlay(c, z, how='intersection', keep_geom_type=True)
    ov['overlap_area_m2'] = ov.area
    ov = ov[ov['overlap_area_m2'] > 0.01]
    lk = pd.DataFrame(ov.drop(columns='geometry'))
    lk['overlap_share'] = lk['overlap_area_m2'] / lk['cell_area_5070_m2']
    if source_col:
        lk['is_source_zcta'] = lk['zcta'] == lk[source_col]
    centers = cell_centers(cells)
    cz = gpd.sjoin(centers, zctas[['zcta', 'geometry']].to_crs(4326), predicate='intersects', how='left')
    cz = cz.sort_values(['h3_index', 'zcta']).drop_duplicates('h3_index')
    lk = lk.merge(cz[['h3_index', 'zcta']].rename(columns={'zcta': '_center_zcta'}), on='h3_index', how='left')
    lk['center_in_zcta'] = lk['zcta'] == lk['_center_zcta']
    if zcta_attrs is not None:
        lk = lk.merge(zcta_attrs, on='zcta', how='left')
    lk['overlap_area_m2'] = lk['overlap_area_m2'].round(1)
    lk['overlap_share'] = lk['overlap_share'].round(6)
    keep = (['h3_index'] + ([source_col, 'zcta', 'is_source_zcta'] if source_col else ['zcta'])
            + ['center_in_zcta', 'overlap_area_m2', 'overlap_share']
            + ([c for c in zcta_attrs.columns if c != 'zcta'] if zcta_attrs is not None else []))
    return lk[keep].sort_values(['h3_index', 'overlap_share'], ascending=[True, False]).reset_index(drop=True)


def summarize_lookup(lookup: pd.DataFrame, flag_col='is_source_zcta',
                     share_name='share_in_source_zcta') -> pd.DataFrame:
    """Per-cell boundary attributes from the lookup."""
    g = lookup.groupby('h3_index')
    flagged = lookup.loc[lookup[flag_col]].groupby('h3_index')['overlap_share'].sum()
    s = pd.DataFrame({
        'n_overlapping_zctas': g['zcta'].nunique(),
        share_name: flagged.reindex(g.size().index, fill_value=0.0),
        'share_in_any_zcta': g['overlap_share'].sum().clip(upper=1.0),
    })
    s['share_outside_any_zcta'] = (1 - s['share_in_any_zcta']).clip(lower=0).round(6)
    s['crosses_zcta_boundary'] = s['n_overlapping_zctas'] > 1
    s[share_name] = s[share_name].round(6)
    return s.drop(columns='share_in_any_zcta').reset_index()


def zcta_cell_coverage(zcta_geom, cells_geoms, area_crs='EPSG:5070') -> dict:
    """Area accounting for one ZCTA and its cells (both GeoSeries-compatible)."""
    zg = gpd.GeoSeries([zcta_geom], crs=4326).to_crs(area_crs).iloc[0]
    cu = shapely.union_all(gpd.GeoSeries(list(cells_geoms), crs=4326).to_crs(area_crs).values)
    za = zg.area
    return {'zcta_area_km2': round(za / 1e6, 4),
            'cells_union_area_km2': round(cu.area / 1e6, 4),
            'share_of_zcta_covered_by_cells': round(cu.intersection(zg).area / za, 4),
            'zcta_area_not_covered_km2': round(zg.difference(cu).area / 1e6, 4),
            'cell_area_outside_zcta_km2': round(cu.difference(zg).area / 1e6, 4)}


# --------------------------------------------------------------------------
# AFDC stations (frozen snapshot, read-only)
# --------------------------------------------------------------------------
def _charger_type(l1, l2, dc) -> str:
    vals = [l1, l2, dc]
    if all(pd.isna(v) for v in vals):
        return 'unknown'
    parts = [name for name, v in zip(('L1', 'L2', 'DCFC'), vals) if pd.notna(v) and v > 0]
    return '+'.join(parts) if parts else 'none_reported'


def clean_station_points(df: pd.DataFrame, bbox, log: dict) -> gpd.GeoDataFrame:
    """Filter AFDC rows to public/existing/electric Colorado stations with valid points.

    Rules (match src/prepare_and_eda.py where they overlap):
      * State in {CO, COLORADO}, Fuel Type Code ELEC, Access Code PUBLIC,
        Status Code E (case-insensitive); a missing filter field raises.
      * Station ID required: blank IDs are dropped and counted; duplicate IDs
        are de-duplicated keeping the first row (as in Milestone 2), and IDs
        whose duplicate rows disagree on coordinates or ports are counted.
      * Latitude/Longitude must parse, be in range, not be 0/0, and fall in
        the Colorado bounding box; failing rows are excluded and counted.
      * Ports: negatives -> missing; if any level is reported, blank levels
        -> 0; if every level is blank, capacity stays unknown.
      * Distinct IDs at identical coordinates are kept (separate listings at
        one site) and flagged; identical normalized name + coordinates is
        flagged as a possible duplicate listing but not dropped.
    """
    df = df.copy()
    log['source_rows'] = int(len(df))
    for key, allow in AFDC_FILTERS:
        field = pick(df, ALIAS[key], False)
        if not field:
            raise ValueError(f'AFDC filter field for {key!r} missing; refusing to count '
                             f'inaccessible or non-EV stations')
        keep = df[field].astype('string').str.upper().str.strip().isin(allow)
        log[f'removed_by_{key}_filter'] = int((~keep).sum())
        df = df[keep.fillna(False)].copy()
    log['after_public_existing_electric_filter'] = int(len(df))

    sid = pick(df, ALIAS['station_id'], False)
    if not sid:
        raise ValueError('AFDC station ID field missing; cannot de-duplicate safely')
    df['station_id'] = df[sid].astype('string').str.strip().str.replace(r'\.0$', '', regex=True)
    blank_id = df['station_id'].isna() | (df['station_id'] == '')
    log['blank_station_id_rows'] = int(blank_id.sum())
    df = df[~blank_id].copy()

    lat_col = pick(df, ['Latitude', 'lat'])
    lon_col = pick(df, ['Longitude', 'lon', 'lng'])
    df['latitude'] = pd.to_numeric(df[lat_col], errors='coerce')
    df['longitude'] = pd.to_numeric(df[lon_col], errors='coerce')
    for dest, key in PORT_FIELDS:
        col = pick(df, ALIAS[key], False)
        raw = pd.to_numeric(df[col], errors='coerce') if col else pd.Series(np.nan, index=df.index)
        log[f'negative_{dest}_rows'] = int((raw < 0).sum())
        log[f'non_integer_{dest}_rows'] = int(((raw % 1) != 0).where(raw.notna(), False).sum())
        df[dest] = raw.where(raw >= 0)

    dup = df['station_id'].duplicated(keep=False)
    log['duplicate_station_id_rows'] = int(dup.sum())
    if dup.any():
        sig = df.loc[dup, ['station_id', 'latitude', 'longitude', 'l1_ports', 'l2_ports', 'dcfc_ports']]
        conflict = sig.drop_duplicates().groupby('station_id').size() > 1
        log['duplicate_station_ids_with_conflicting_values'] = sorted(conflict[conflict].index.tolist())
    else:
        log['duplicate_station_ids_with_conflicting_values'] = []
    df = df.drop_duplicates(subset=['station_id'], keep='first').copy()

    minx, miny, maxx, maxy = bbox
    lat, lon = df['latitude'], df['longitude']
    unparsable = lat.isna() | lon.isna()
    out_of_range = ~unparsable & ((lat.abs() > 90) | (lon.abs() > 180))
    zero = ~unparsable & (lat == 0) & (lon == 0)
    outside = ~unparsable & ~out_of_range & ~zero & ~(lon.between(minx, maxx) & lat.between(miny, maxy))
    log['coordinate_unparsable_rows'] = int(unparsable.sum())
    log['coordinate_out_of_range_rows'] = int(out_of_range.sum())
    log['coordinate_zero_zero_rows'] = int(zero.sum())
    log['coordinate_outside_colorado_bbox_rows'] = int(outside.sum())
    log['excluded_station_ids_bad_coordinates'] = sorted(
        df.loc[unparsable | out_of_range | zero | outside, 'station_id'].tolist())
    df = df[~(unparsable | out_of_range | zero | outside)].copy()

    ports = ['l1_ports', 'l2_ports', 'dcfc_ports']
    known = df[ports].notna().any(axis=1)
    for p in ports:
        df.loc[known & df[p].isna(), p] = 0
    df['ports_unknown'] = ~known
    df['total_ports'] = df[ports].sum(axis=1, min_count=1)
    df['charger_type'] = [_charger_type(a, b, c) for a, b, c in df[ports].itertuples(index=False)]
    log['stations_all_port_levels_unknown'] = int((~known).sum())
    log['port_blank_handling'] = ('If at least one port level is reported, blank levels -> 0; '
                                  'if all levels are blank, ports stay unknown (same as Milestone 2).')

    coord_key = df['latitude'].round(7).astype(str) + ',' + df['longitude'].round(7).astype(str)
    df['colocated_station_count'] = coord_key.map(coord_key.value_counts()).astype(int)
    name_col = pick(df, ['Station Name'], False)
    norm_name = (df[name_col].astype('string').str.lower().str.replace(r'[^a-z0-9]', '', regex=True)
                 if name_col else pd.Series('', index=df.index))
    df['possible_duplicate_listing'] = (norm_name + '|' + coord_key).duplicated(keep=False)
    log['colocated_rows_distinct_ids'] = int((df['colocated_station_count'] > 1).sum())
    log['colocated_coordinate_groups'] = int(coord_key[df['colocated_station_count'] > 1].nunique())
    log['possible_duplicate_listing_rows'] = int(df['possible_duplicate_listing'].sum())

    zip_col = pick(df, ALIAS['zip'], False)
    df['mailing_zip5'] = zips(df[zip_col]) if zip_col else pd.NA
    extra = {'station_name': 'Station Name', 'city': 'City', 'ev_network': 'EV Network',
             'ev_connector_types': 'EV Connector Types', 'facility_type': 'Facility Type',
             'restricted_access': 'Restricted Access', 'geocode_status': 'Geocode Status',
             'date_last_confirmed': 'Date Last Confirmed', 'open_date': 'Open Date'}
    for dest, src in extra.items():
        col = pick(df, [src], False)
        df[dest] = df[col].astype('string') if col else pd.NA
    for p in ports + ['total_ports']:
        df[p] = df[p].astype('Int64')
    cols = ['station_id', 'station_name', 'city', 'mailing_zip5', 'latitude', 'longitude',
            'charger_type', 'l1_ports', 'l2_ports', 'dcfc_ports', 'total_ports', 'ports_unknown',
            'ev_network', 'ev_connector_types', 'facility_type', 'restricted_access',
            'geocode_status', 'date_last_confirmed', 'open_date', 'colocated_station_count',
            'possible_duplicate_listing']
    log['clean_station_points'] = int(len(df))
    gdf = gpd.GeoDataFrame(df[cols].reset_index(drop=True),
                           geometry=gpd.points_from_xy(df['longitude'], df['latitude']), crs='EPSG:4326')
    return gdf.sort_values('station_id', key=lambda s: s.str.zfill(12)).reset_index(drop=True)


def attach_polygon_zcta(points: gpd.GeoDataFrame, zctas: gpd.GeoDataFrame, id_col: str,
                        out_col: str = 'zcta_polygon', key: str = 'zcta'):
    """Point-in-polygon ZCTA (or other polygon `key`) per point; None if outside all.

    A point exactly on a shared boundary intersects two polygons; the lowest
    code is kept and the number of such ties is returned.
    """
    require_crs(points, 'points')
    require_crs(zctas, 'ZCTA polygons')
    j = gpd.sjoin(points[[id_col, 'geometry']], zctas[[key, 'geometry']].to_crs(points.crs),
                  predicate='intersects', how='left')
    ties = int(j[id_col].duplicated().sum())
    j = j.sort_values([id_col, key]).drop_duplicates(id_col)
    out = points.merge(j[[id_col, key]].rename(columns={key: out_col}), on=id_col, how='left')
    return out, ties


def station_proximity(zctas: gpd.GeoDataFrame, stations: gpd.GeoDataFrame, buffers_m,
                      distance_crs, id_col: str = 'zcta') -> pd.DataFrame:
    """Stations inside each polygon and in rings outside it (adjacent-ZCTA access).

    Distances are straight-line in distance_crs, measured from the polygon
    boundary. ZCTA or study-area boundaries are not treated as access limits.
    """
    z = zctas[[id_col, 'geometry']].to_crs(distance_crs)
    s = stations.to_crs(distance_crs)
    rows = []
    for zc, geom in zip(z[id_col], z.geometry):
        inside = s[s.within(geom)]
        rec = {id_col: zc, 'stations_inside_polygon': int(len(inside)),
               'l2_ports_inside_polygon': int(inside['l2_ports'].fillna(0).sum()),
               'dcfc_ports_inside_polygon': int(inside['dcfc_ports'].fillna(0).sum())}
        dist = s.distance(geom)
        for b in buffers_m:
            ring = s[(dist > 0) & (dist <= b)]
            km = f'{b / 1000:g}km'
            rec[f'stations_outside_within_{km}'] = int(len(ring))
            rec[f'dcfc_stations_outside_within_{km}'] = int((ring['dcfc_ports'].fillna(0) > 0).sum())
            other = ring['zcta_polygon'].dropna() if 'zcta_polygon' in ring else pd.Series(dtype=str)
            rec[f'other_zctas_with_stations_within_{km}'] = int(other[other != zc].nunique())
        rows.append(rec)
    return pd.DataFrame(rows)


def nearest_station_distances(cells: gpd.GeoDataFrame, stations: gpd.GeoDataFrame,
                              distance_crs, label: str) -> pd.DataFrame:
    """Straight-line distance from each cell centre to the nearest station.

    The candidate is found in distance_crs (UTM 13N); the reported distance is
    the WGS84 geodesic distance for that pair, and the projected/geodesic
    discrepancy is returned for QA. Stations in any ZCTA are eligible.
    """
    cols = [f'nearest_{label}_station_id', f'nearest_{label}_km', f'nearest_{label}_zcta',
            f'_{label}_projected_km']
    if stations.empty:
        return pd.DataFrame({'h3_index': cells['h3_index'], **{c: np.nan for c in cols}})
    c = cell_centers(cells).to_crs(distance_crs)
    s = stations[['station_id', 'zcta_polygon', 'geometry']].to_crs(distance_crs)
    j = gpd.sjoin_nearest(c, s, how='left', distance_col='_d')
    j = j.sort_values(['h3_index', '_d', 'station_id']).drop_duplicates('h3_index')
    st = stations.set_index('station_id')
    cl = cells.set_index('h3_index')
    lon1, lat1 = cl.loc[j['h3_index'], 'center_lon'].to_numpy(), cl.loc[j['h3_index'], 'center_lat'].to_numpy()
    lon2, lat2 = st.loc[j['station_id'], 'longitude'].to_numpy(), st.loc[j['station_id'], 'latitude'].to_numpy()
    _, _, geo_m = GEOD.inv(lon1, lat1, lon2, lat2)
    return pd.DataFrame({'h3_index': j['h3_index'].to_numpy(),
                         cols[0]: j['station_id'].to_numpy(),
                         cols[1]: np.round(geo_m / 1000, 3),
                         cols[2]: j['zcta_polygon'].to_numpy(),
                         cols[3]: j['_d'].to_numpy() / 1000})


# --------------------------------------------------------------------------
# Census blocks (source resolution only)
# --------------------------------------------------------------------------
PL_INT_COLS = ('P1_001N', 'H1_001N', 'H1_002N', 'H1_003N')


def read_pl_blocks(path) -> pd.DataFrame:
    pl = pd.read_csv(path, dtype=str)
    pl['block_geoid'] = pl['state'] + pl['county'] + pl['tract'] + pl['block']
    if not pl['block_geoid'].str.fullmatch(r'\d{15}').all():
        raise ValueError('PL block GEOIDs are not 15 digits')
    if pl['block_geoid'].duplicated().any():
        raise ValueError('Duplicate PL block GEOIDs')
    for c in PL_INT_COLS:
        pl[c] = pd.to_numeric(pl[c], errors='raise').astype('int64')
    return pl[['block_geoid', *PL_INT_COLS]]


def merge_block_counts(blocks: gpd.GeoDataFrame, pl: pd.DataFrame, log: dict) -> gpd.GeoDataFrame:
    """Attach PL 94-171 counts to TIGER blocks one-to-one by 15-digit GEOID."""
    b = blocks.merge(pl, on='block_geoid', how='left', validate='one_to_one', indicator=True)
    log['blocks_without_pl_counts'] = int((b['_merge'] != 'both').sum())
    if log['blocks_without_pl_counts']:
        raise ValueError(f'{log["blocks_without_pl_counts"]} blocks have no PL 94-171 counts')
    b = b.drop(columns='_merge')
    log['blocks_occupied_plus_vacant_ne_total'] = int(((b['H1_002N'] + b['H1_003N']) != b['H1_001N']).sum())
    log['blocks_pl_housing_ne_tiger_housing20'] = int((b['H1_001N'] != b['housing20']).sum())
    log['blocks_pl_population_ne_tiger_pop20'] = int((b['P1_001N'] != b['pop20']).sum())
    log['blocks_population_without_occupied_units'] = int(((b['P1_001N'] > 0) & (b['H1_002N'] == 0)).sum())
    log['blocks_occupied_units_without_population'] = int(((b['H1_002N'] > 0) & (b['P1_001N'] == 0)).sum())
    return b


def standardize_blocks(raw: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    require_crs(raw, 'Census blocks')
    b = gpd.GeoDataFrame({
        'block_geoid': raw['GEOID20'].astype(str).to_numpy(),
        'county_fips': raw['COUNTYFP20'].astype(str).to_numpy(),
        'tract': raw['TRACTCE20'].astype(str).to_numpy(),
        'urban_rural_2020': raw['UR20'].astype(str).to_numpy(),
        'aland_m2': pd.to_numeric(raw['ALAND20']).to_numpy(),
        'awater_m2': pd.to_numeric(raw['AWATER20']).to_numpy(),
        'intpt_lat': pd.to_numeric(raw['INTPTLAT20']).to_numpy(),
        'intpt_lon': pd.to_numeric(raw['INTPTLON20']).to_numpy(),
        'housing20': pd.to_numeric(raw['HOUSING20']).astype('int64').to_numpy(),
        'pop20': pd.to_numeric(raw['POP20']).astype('int64').to_numpy(),
    }, geometry=raw.geometry.to_numpy(), crs=raw.crs)
    if b['block_geoid'].duplicated().any():
        raise ValueError('Duplicate block GEOIDs in TIGER layer')
    b, _ = repair_geometries(b, 'block_geoid')
    return b


def assign_blocks_to_zcta(blocks: gpd.GeoDataFrame, zctas: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Assign each block to the 2020 ZCTA containing its Census internal point.

    2020 ZCTAs are built from whole 2020 blocks, and a block's internal point
    lies inside the block, so this is the block's ZCTA rather than an
    allocation. Blocks outside every ZCTA (often unpopulated land) get NA.
    """
    pts = gpd.GeoDataFrame(blocks[['block_geoid']].copy(),
                           geometry=gpd.points_from_xy(blocks['intpt_lon'], blocks['intpt_lat']),
                           crs=blocks.crs)
    out, ties = attach_polygon_zcta(pts, zctas, 'block_geoid', 'zcta_2020')
    if ties:
        raise ValueError(f'{ties} block internal points sit on a ZCTA boundary')
    return blocks.merge(out[['block_geoid', 'zcta_2020']], on='block_geoid', how='left')


def block_nesting_check(blocks: gpd.GeoDataFrame, zctas: gpd.GeoDataFrame, area_crs='EPSG:5070') -> dict:
    """Share of each assigned block's area inside its assigned ZCTA (expect ~1)."""
    b = blocks[blocks['zcta_2020'].notna()].to_crs(area_crs)
    z = zctas.to_crs(area_crs).set_index('zcta').geometry
    share = np.array([g.intersection(z[zc]).area / g.area if g.area > 0 else 1.0
                      for g, zc in zip(b.geometry, b['zcta_2020'])])
    return {'blocks_checked': int(len(b)), 'min_share_inside_assigned_zcta': round(float(share.min()), 6),
            'blocks_below_99pct_inside': int((share < 0.99).sum())}


# --------------------------------------------------------------------------
# County study areas (official TIGER/Line 2020 county polygons)
# --------------------------------------------------------------------------
STUDY_CONFIG_PATH = ROOT / 'config' / 'site_selection_study_areas.json'
COMPARISON_ROLES = ('rural_comparison', 'special_use_qa')


def load_study_config(path=STUDY_CONFIG_PATH) -> dict:
    """Validate the county study-area + screening configuration."""
    from site_selection_rank import validate_weights
    cfg = json.loads(Path(path).read_text())
    seen = set()
    for name, spec in cfg['study_areas'].items():
        if not re.fullmatch(r'[a-z][a-z0-9_]*', name):
            raise ValueError(f'Study-area key {name!r} must be lower_snake_case')
        geoid = spec.get('county_geoid')
        if not isinstance(geoid, str) or not re.fullmatch(r'\d{5}', geoid):
            raise ValueError(f'{name}: county_geoid must be a five-digit state+county FIPS string')
        if geoid in seen:
            raise ValueError(f'{name}: county {geoid} configured twice')
        seen.add(geoid)
        if not re.fullmatch(r'[a-z][a-z0-9-]*', spec.get('web_slug', '')):
            raise ValueError(f'{name}: web_slug must be lower-case letters, digits, or hyphens')
    for code, role in cfg.get('comparison_zctas', {}).items():
        if not re.fullmatch(r'\d{5}', code) or role not in COMPARISON_ROLES:
            raise ValueError(f'comparison ZCTA {code!r}: role must be one of {COMPARISON_ROLES}')
    sc = cfg['screening']
    validate_weights(sc['weights'])
    for w in sc['sensitivity_weights'].values():
        validate_weights(w)
    if not (sc['catchment_radius_m'] > 0 and sc['min_catchment_occupied_units'] >= 0
            and 0 <= sc['max_water_share'] <= 1 and 0 <= sc.get('min_share_in_county', 0) <= 1):
        raise ValueError('screening radius, demand floor, or water share out of range')
    return cfg


def load_county(path, geoid: str):
    """One official TIGER/Line county polygon by GEOID, validated, never simplified.

    Holes (enclaves of other counties) and disconnected parts are kept as
    published. Returns a one-row GeoDataFrame in the source CRS (EPSG:4269).
    """
    if not re.fullmatch(r'\d{5}', str(geoid)):
        raise ValueError(f'County GEOID {geoid!r} must be five digits')
    raw = gpd.read_file(path, where=f"GEOID = '{geoid}'", engine='pyogrio',
                        columns=['GEOID', 'STATEFP', 'COUNTYFP', 'NAME', 'NAMELSAD', 'ALAND', 'AWATER'])
    require_crs(raw, 'county boundaries')
    if len(raw) != 1:
        raise ValueError(f'County {geoid} matched {len(raw)} TIGER/Line features (expected 1)')
    out, repaired = repair_geometries(raw.rename(columns=str.lower).set_geometry(raw.geometry.name), 'geoid')
    if repaired:
        raise ValueError(f'Official county {geoid} geometry is invalid; refusing to alter it')
    return out


def load_municipalities(path, name_col='first_city', code_col='city'):
    """DOLA municipal polygons -> municipality, place_fips, geometry (repaired).

    Context only (municipality name of each cell centre); county polygons
    define the study areas. The DOLA service encodes some enclaves as nested
    shells (invalid OGC geometry), e.g. Glendale and Holly Hills inside Denver.
    shapely.make_valid treats a nested shell as a hole, which excludes those
    enclaves (matching the TIGER 2020 place); buffer(0) would wrongly absorb
    them. Names are not unique (two 'Hudson' features), so place codes key it.
    """
    raw = gpd.read_file(path, engine='pyogrio')
    require_crs(raw, 'municipal boundaries')
    out = gpd.GeoDataFrame({'municipality': raw[name_col].astype(str).str.strip().to_numpy(),
                            'place_fips': raw[code_col].astype(str).str.zfill(5).to_numpy()},
                           geometry=raw.geometry.to_numpy(), crs=raw.crs)
    if not out['place_fips'].str.fullmatch(r'\d{5}').all():
        raise ValueError('Municipal place codes must be five digits')
    if out['place_fips'].duplicated().any():
        raise ValueError(f'Duplicate municipal place codes: {sorted(out.loc[out["place_fips"].duplicated(), "place_fips"])}')
    out, repaired = repair_geometries(out, 'place_fips')
    return out.sort_values(['municipality', 'place_fips']).reset_index(drop=True), repaired


def duplicate_municipal_names(munis: gpd.GeoDataFrame) -> dict:
    """Names carried by more than one place code (a source-data issue to report)."""
    d = munis[munis['municipality'].str.casefold().duplicated(keep=False)]
    return {n: sorted(g['place_fips']) for n, g in d.groupby('municipality')}


def county_block_alignment(county_geom, blocks: gpd.GeoDataFrame, area_crs) -> dict:
    """Compare the county polygon with the union of its 2020 blocks (same vintage)."""
    c = gpd.GeoSeries([county_geom], crs=blocks.crs).to_crs(area_crs).iloc[0]
    u = shapely.union_all(blocks.to_crs(area_crs).geometry.values)
    return {'blocks': int(len(blocks)), 'county_km2': round(c.area / 1e6, 4),
            'block_union_km2': round(u.area / 1e6, 4),
            'symmetric_difference_km2': round(c.symmetric_difference(u).area / 1e6, 6)}


def water_share(cells: gpd.GeoDataFrame, water_blocks: gpd.GeoDataFrame, area_crs) -> pd.Series:
    """Share of each cell's area covered by water-only 2020 blocks (ALAND = 0)."""
    c = cells[['h3_index', 'geometry']].to_crs(area_crs)
    if water_blocks.empty:
        return pd.Series(0.0, index=cells.index)
    w = gpd.GeoDataFrame(geometry=[shapely.union_all(water_blocks.to_crs(area_crs).geometry.values)], crs=area_crs)
    ov = gpd.overlay(c, w, how='intersection', keep_geom_type=True)
    wa = ov.assign(a=ov.area).groupby('h3_index')['a'].sum()
    return (c['h3_index'].map(wa).fillna(0.0) / c.area).clip(0, 1).set_axis(cells.index)


def polygon_intersections(area_geom, layer: gpd.GeoDataFrame, key: str, area_crs) -> pd.DataFrame:
    """Every feature of `layer` that overlaps the study area (area_geom in area_crs).

    Returns key, overlap_km2, feature_km2, share_of_feature, share_of_study_area.
    """
    lay = layer[[key, 'geometry']].to_crs(area_crs)
    lay = lay[lay.intersects(area_geom)].copy()
    lay['feature_km2'] = lay.area / 1e6
    lay['overlap_km2'] = lay.intersection(area_geom).area / 1e6
    lay = lay[lay['overlap_km2'] > 0]
    lay['share_of_feature'] = lay['overlap_km2'] / lay['feature_km2']
    lay['share_of_study_area'] = lay['overlap_km2'] / (area_geom.area / 1e6)
    return (pd.DataFrame(lay.drop(columns='geometry'))
            .sort_values('overlap_km2', ascending=False).reset_index(drop=True))


def municipal_composition(geoms: gpd.GeoDataFrame, key: str, munis: gpd.GeoDataFrame, area_crs) -> pd.DataFrame:
    """Area of each feature by municipality, with an 'unincorporated' remainder row."""
    g = geoms[[key, 'geometry']].to_crs(area_crs)
    g['_total'] = g.area
    ov = gpd.overlay(g, munis[['municipality', 'geometry']].to_crs(area_crs), how='intersection',
                     keep_geom_type=True)
    ov['km2'] = ov.area / 1e6
    rows = pd.DataFrame(ov[[key, 'municipality', 'km2']])
    tot = g.set_index(key)['_total'] / 1e6
    rest = (tot - rows.groupby(key)['km2'].sum().reindex(tot.index, fill_value=0)).clip(lower=0)
    rows = pd.concat([rows, pd.DataFrame({key: rest.index, 'municipality': 'unincorporated',
                                          'km2': rest.to_numpy()})])
    rows = rows[rows['km2'] > 1e-6].copy()
    rows['share'] = rows['km2'] / rows[key].map(tot)
    return rows.sort_values([key, 'km2'], ascending=[True, False]).reset_index(drop=True)


def build_area_cells(area_geom_4326, area_name: str, res: int, contain: str = 'center') -> gpd.GeoDataFrame:
    """H3 cells for a study-area polygon (EPSG:4326), same columns as build_h3_cells
    but keyed by study_area instead of a source ZCTA."""
    cells = h3_cells_for_polygon(area_geom_4326, res, contain)
    if not cells:
        raise ValueError(f'No H3 cells generated for {area_name}')
    centers = [h3.cell_to_latlng(c) for c in cells]
    return gpd.GeoDataFrame({
        'h3_index': cells, 'h3_resolution': res, 'study_area': area_name, 'containment': contain,
        'center_lat': [round(c[0], 7) for c in centers], 'center_lon': [round(c[1], 7) for c in centers],
        'cell_area_m2': [round(h3.cell_area(c, 'm^2'), 1) for c in cells]},
        geometry=[cell_polygon(c) for c in cells], crs='EPSG:4326')
