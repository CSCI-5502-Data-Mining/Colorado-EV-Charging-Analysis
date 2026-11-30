"""Road-network accessibility for the Preliminary H3 Screening Rank (Milestone 4).

Replaces the straight-line access measure with road-network evidence and
reports how much the county screening rank changes. It reads the committed
county outputs of src/site_selection_study_areas.py and leaves them unchanged:

  * Road network: OpenStreetMap drivable roads (osmnx network_type 'drive')
    inside the county polygon buffered by road_access.buffer_m, so routes may
    leave the county and stations across the county line count. The graph is
    cut to its largest strongly connected component so every node can reach
    and be reached by every other node (no one-way dead ends).
  * Stations: every public station in the statewide AFDC layer
    (data/processed/site_selection/co_public_stations_afdc.geojson, the same
    frozen 2026-10-15 snapshot) that lies inside the buffered polygon.
  * Snapping: each hexagon centre and each station is snapped to its nearest
    graph node (straight line, UTM 13N). Snap distance is recorded and cells
    snapped farther than road_access.max_snap_m are flagged.
  * nearest_network_km: shortest drivable distance from the cell's node to the
    nearest station's node, plus both straight-line snap legs. Direction is
    cell -> station (one-way streets respected).
  * nearest_drive_min: shortest free-flow drive time between the same kinds of
    node, using OSM maxspeed where tagged, osmnx highway-type mean speeds
    otherwise, and road_access.fallback_speed_kph for road types with no tagged
    speed anywhere in the graph. Snap legs are not timed. No traffic or congestion is modelled.
  * Re-rank: demand and equity component scores are taken unchanged from
    h3_screening_r9.csv; only the access component is recomputed as the
    within-county percentile of nearest_network_km (and, as a second variant,
    nearest_drive_min) over the same eligible cells, with the same weights,
    tie-break rule, and priority groups.

Outputs per county in data/processed/site_selection/<area>/:
  road_access_r9.csv, road_access_report_r9.json, road_access_report_r9.md
The OSM graph is cached (gitignored) in data/raw/geo/osm/<area>_drive.graphml.

Usage (from the repository root; needs internet for the first run):

    pip install -r requirements.txt
    python src/site_selection_road_access.py                  # both counties
    python src/site_selection_road_access.py --area boulder_county
    python src/site_selection_road_access.py --refresh-graph  # re-download OSM
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
import site_selection_geo as sg  # noqa: E402
import site_selection_rank as sr  # noqa: E402

GRAPH_DIR = sg.RAW_GEO / 'osm'
STATIONS_GEOJSON = sg.OUT_DIR / 'co_public_stations_afdc.geojson'
DEFAULT_ROAD_CFG = {'network_type': 'drive', 'buffer_m': 15000, 'max_snap_m': 1000, 'fallback_speed_kph': 40,
                    'top_n_municipalities': 100}
CLAIMS = [
    'Road-network distance and free-flow drive time replace straight-line distance as evidence of charger '
    'proximity. They do not include traffic, congestion, parking, or charger availability.',
    'OpenStreetMap is volunteer-mapped; speeds are tagged maxspeed where present and highway-type averages '
    'otherwise (40 km/h fallback for road types with no tagged speed). Drive times are free-flow estimates, not '
    'observed travel times.',
    'Hexagon centres are snapped to the nearest drivable road node; the straight-line snap legs are added to '
    'the network distance but not to the drive time.',
    'Only the access component changes. Demand, equity, eligibility, weights, and the tie-break rule are the '
    'committed Preliminary H3 Screening Rank values; the committed rank itself is not modified.',
]


# --------------------------------------------------------------------------
# Pure functions (no network access; tested in tests/test_road_access.py)
# --------------------------------------------------------------------------
def snap(node_xy: np.ndarray, pts_xy: np.ndarray):
    """Nearest graph node index and straight-line distance (projected units) for each point."""
    from scipy.spatial import cKDTree
    d, i = cKDTree(node_xy).query(pts_xy)
    return i.astype(int), d


def multi_source_nearest(n_nodes: int, u: np.ndarray, v: np.ndarray, w: np.ndarray,
                         src_nodes: np.ndarray, src_offset: np.ndarray):
    """Cost from every node TO its nearest source, travelling along directed edges u -> v.

    Runs one Dijkstra on the reversed graph from a virtual node per source;
    the virtual node joins its source's graph node with cost src_offset, so a
    source's own snap leg is part of the cost. Parallel edges keep the minimum
    cost. Returns (cost per node, index of the nearest source per node, -1 if
    unreachable). Unreachable nodes have cost inf.
    """
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    k = len(src_nodes)
    if k == 0:
        return np.full(n_nodes, np.inf), np.full(n_nodes, -1)
    virt = n_nodes + np.arange(k)
    rows = np.concatenate([np.asarray(v, int), virt])      # reversed edge v -> u
    cols = np.concatenate([np.asarray(u, int), np.asarray(src_nodes, int)])
    # scipy drops stored zeros in some paths; a 1e-9 floor keeps zero-cost edges as edges
    data = np.maximum(np.concatenate([np.asarray(w, float), np.asarray(src_offset, float)]), 1e-9)
    e = pd.DataFrame({'r': rows, 'c': cols, 'd': data}).groupby(['r', 'c'], sort=False)['d'].min()
    r, c = e.index.get_level_values(0).to_numpy(), e.index.get_level_values(1).to_numpy()
    m = coo_matrix((e.to_numpy(), (r, c)), shape=(n_nodes + k, n_nodes + k)).tocsr()
    dist, _, src = dijkstra(m, directed=True, indices=virt, min_only=True, return_predecessors=True)
    src = np.where(src >= 0, src - n_nodes, -1)
    return dist[:n_nodes], src[:n_nodes]


def network_access(node_xy, u, v, length_m, time_s, cell_ids, cell_xy, station_ids, station_xy) -> pd.DataFrame:
    """Nearest station by road distance and by drive time for every cell (projected metre inputs)."""
    station_ids = np.asarray(station_ids)
    cnode, csnap = snap(node_xy, cell_xy)
    snode, ssnap = snap(node_xy, station_xy)
    n = len(node_xy)
    d, kd = multi_source_nearest(n, u, v, length_m, snode, ssnap)
    t, kt = multi_source_nearest(n, u, v, time_s, snode, np.zeros(len(snode)))
    dc, kdc, tc, ktc = d[cnode], kd[cnode], t[cnode], kt[cnode]
    reach = np.isfinite(dc) & (kdc >= 0)
    out = pd.DataFrame({
        'h3_index': np.asarray(cell_ids),
        'cell_snap_m': np.round(csnap, 1),
        'nearest_network_km': np.where(reach, np.round((dc + csnap) / 1000, 3), np.nan),
        'nearest_network_station_id': np.where(reach, station_ids[np.clip(kdc, 0, None)], None),
        'station_snap_m': np.where(reach, np.round(ssnap[np.clip(kdc, 0, None)], 1), np.nan),
        'nearest_drive_min': np.where(np.isfinite(tc) & (ktc >= 0), np.round(tc / 60, 2), np.nan),
        'nearest_drive_station_id': np.where(np.isfinite(tc) & (ktc >= 0), station_ids[np.clip(ktc, 0, None)], None),
    })
    out['network_unreachable'] = ~reach
    return out


def rerank(table: pd.DataFrame, access: pd.Series, weights: dict) -> pd.DataFrame:
    """Re-rank eligible cells with a new access measure; demand and equity scores unchanged.

    `access` is indexed like `table`; larger = farther = larger access gap.
    Returns access_score, screening_score, screening_rank, priority_group for eligible cells.
    """
    e = table[table['eligible'].astype(bool)]
    if access.loc[e.index].isna().any():
        raise ValueError(f'{int(access.loc[e.index].isna().sum())} eligible cells lack the new access measure')
    comp = pd.DataFrame({'demand': e['demand_score'].astype(float),
                         'access': sr.pct_rank(access.loc[e.index]),
                         'equity': e['equity_score'].astype(float)}, index=e.index)
    r = sr.score_and_rank(comp, weights, e['h3_index'])
    return pd.DataFrame({'access_score': comp['access'], 'screening_score': r['score'],
                         'screening_rank': r['rank'].astype(int),
                         'priority_group': sr.priority_group(r['rank'], len(e))}, index=e.index)


def compare_ranks(base: pd.Series, new: pd.Series, top_n: int) -> dict:
    """Agreement between two rankings of the same cells (1 = highest priority)."""
    n = len(base)
    k10 = max(1, int(np.ceil(0.10 * n)))
    ch = (new - base).abs()
    return {'n_ranked': int(n),
            'spearman': round(float(base.corr(new, method='spearman')), 4),
            f'top{top_n}_overlap': int(len(set(base[base <= top_n].index) & set(new[new <= top_n].index))),
            'top10pct_size': k10,
            'top10pct_overlap_share': round(len(set(base[base <= k10].index) & set(new[new <= k10].index)) / k10, 4),
            'median_abs_rank_change': float(np.median(ch)),
            'max_abs_rank_change': int(ch.max())}


def _q(s: pd.Series) -> dict:
    s = pd.Series(s, dtype=float).dropna()
    if s.empty:
        return {}
    return {k: round(float(x), 3) for k, x in
            zip(('min', 'p25', 'median', 'p75', 'p95', 'max'), s.quantile([0, .25, .5, .75, .95, 1]))}


# --------------------------------------------------------------------------
# OSM graph (network access needed on first run)
# --------------------------------------------------------------------------
def load_graph(area: str, boundary, rc: dict, distance_crs: str, refresh: bool = False):
    """Cached OSM drive graph for the buffered county, projected to distance_crs.

    Returns (projected graph, metadata dict).
    """
    import geopandas as gpd
    import osmnx as ox
    GRAPH_DIR.mkdir(parents=True, exist_ok=True)
    path = GRAPH_DIR / f"{area}_{rc['network_type']}.graphml"
    meta_path = path.with_suffix('.json')
    if refresh or not path.exists():
        poly = (gpd.GeoSeries([boundary], crs=4326).to_crs(distance_crs)
                .buffer(rc['buffer_m']).to_crs(4326).iloc[0])
        print(f'  downloading OSM {rc["network_type"]} network for {area} (buffer {rc["buffer_m"]} m) ...')
        g = ox.graph_from_polygon(poly, network_type=rc['network_type'], retain_all=False, truncate_by_edge=True)
        g = ox.routing.add_edge_speeds(g, fallback=rc['fallback_speed_kph'])
        g = ox.routing.add_edge_travel_times(g)
        ox.save_graphml(g, path)
        meta_path.write_text(json.dumps({
            'source': 'OpenStreetMap contributors via Overpass API (ODbL)',
            'retrieved_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'osmnx_version': ox.__version__, 'network_type': rc['network_type'],
            'buffer_m': rc['buffer_m'], 'fallback_speed_kph': rc['fallback_speed_kph'],
            'polygon_bounds_wgs84': [round(b, 5) for b in poly.bounds]}, indent=2))
    g = ox.load_graphml(path)
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {'retrieved_utc': None}
    raw_nodes, raw_edges = g.number_of_nodes(), g.number_of_edges()
    g = ox.truncate.largest_component(g, strongly=True)
    meta.update({'graph_file': str(path.relative_to(sg.ROOT)), 'nodes_downloaded': raw_nodes,
                 'edges_downloaded': raw_edges, 'nodes_largest_scc': g.number_of_nodes(),
                 'edges_largest_scc': g.number_of_edges()})
    return ox.project_graph(g, to_crs=distance_crs), meta


def graph_arrays(gp):
    """Node coordinates and edge arrays (u, v, length m, travel time s) from a projected osmnx graph."""
    nodes = list(gp.nodes)
    pos = {n: i for i, n in enumerate(nodes)}
    node_xy = np.array([[gp.nodes[n]['x'], gp.nodes[n]['y']] for n in nodes], dtype=float)
    u, v, ln, tt = [], [], [], []
    for a, b, d in gp.edges(data=True):
        u.append(pos[a]); v.append(pos[b])
        ln.append(float(d['length'])); tt.append(float(d['travel_time']))
    return node_xy, np.array(u), np.array(v), np.array(ln), np.array(tt)


# --------------------------------------------------------------------------
# Pipeline
# --------------------------------------------------------------------------
def run_area(area: str, spec: dict, cfg: dict, rc: dict, distance_crs: str, refresh: bool, res: int = 9) -> dict:
    import geopandas as gpd
    out_dir = sg.OUT_DIR / area
    table = pd.read_csv(out_dir / f'h3_screening_r{res}.csv', low_memory=False,
                        dtype={'assigned_zcta': str, 'nearest_any_station_id': 'string'})
    table['eligible'] = table['eligible'].astype(str).str.lower().eq('true')
    boundary = gpd.read_file(out_dir / 'study_area_boundary.geojson').to_crs(4326).union_all()

    gp, meta = load_graph(area, boundary, rc, distance_crs, refresh)
    node_xy, u, v, ln, tt = graph_arrays(gp)

    reach_poly = gpd.GeoSeries([boundary], crs=4326).to_crs(distance_crs).buffer(rc['buffer_m']).iloc[0]
    st = gpd.read_file(STATIONS_GEOJSON).to_crs(distance_crs)
    st = st[st.within(reach_poly)].copy()
    cells = gpd.GeoDataFrame(table[['h3_index']], crs=4326,
                             geometry=gpd.points_from_xy(table['center_lon'], table['center_lat'])).to_crs(distance_crs)
    acc = network_access(node_xy, u, v, ln, tt, cells['h3_index'].to_numpy(),
                         np.c_[cells.geometry.x, cells.geometry.y], st['station_id'].astype(str).to_numpy(),
                         np.c_[st.geometry.x, st.geometry.y])
    acc.index = table.index
    acc['nearest_any_km'] = table['nearest_any_km']
    acc['detour_ratio'] = (acc['nearest_network_km'] / acc['nearest_any_km'].replace(0, np.nan)).round(3)
    acc['same_station_as_straight_line'] = (acc['nearest_network_station_id'].astype('string')
                                            == table['nearest_any_station_id'].astype('string'))
    acc['snap_far'] = acc['cell_snap_m'] > rc['max_snap_m']
    acc['eligible'] = table['eligible']

    weights = cfg['screening']['weights']
    top_n = cfg['screening']['top_n']
    el = table['eligible']
    base_rank = table.loc[el, 'screening_rank'].astype(int)
    variants, comparisons = {'network': 'nearest_network_km', 'drive_time': 'nearest_drive_min'}, {}
    for name, col in variants.items():
        rr = rerank(table, acc[col], weights)
        for c in rr.columns:
            acc[f'{c}_{name}'] = rr[c]
        comparisons[name] = compare_ranks(base_rank, rr['screening_rank'], top_n)
    acc['rank_change_network'] = acc['screening_rank_network'] - table['screening_rank'].where(el)
    acc['screening_rank_straight_line'] = table['screening_rank'].where(el)
    for c in [c for c in acc.columns if c.startswith(('screening_rank_', 'priority_group_', 'rank_change_'))]:
        acc[c] = acc[c].astype('Int64')
    acc['rank_label'] = 'Preliminary H3 Screening Rank (road-network access variant)'

    # QA: network distance can never be shorter than the straight-line nearest distance
    # (small tolerance for projected vs geodesic metres).
    short = (acc['nearest_network_km'] < acc['nearest_any_km'] * 0.995 - 0.005) & acc['nearest_network_km'].notna()
    if short.any():
        raise AssertionError(f'{int(short.sum())} cells have network distance below straight-line distance')

    kn = rc['top_n_municipalities']
    muni = table['municipality'].fillna('unknown')
    top_muni = {'straight_line': muni[table['screening_rank'].le(kn) & el].value_counts().head(5).to_dict(),
                'network': muni[acc['screening_rank_network'].le(kn).fillna(False)].value_counts().head(5).to_dict(),
                'drive_time': muni[acc['screening_rank_drive_time'].le(kn).fillna(False)].value_counts().head(5).to_dict()}
    e = acc[el]
    rep = {
        'study_area': area, 'label': spec['label'], 'h3_resolution': res,
        'generated_utc': datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'osm_graph': meta, 'road_access_config': rc, 'distance_crs': distance_crs,
        'stations_in_buffered_area': int(len(st)),
        'cells_total': int(len(acc)), 'cells_eligible': int(el.sum()),
        'eligible_unreachable': int(e['network_unreachable'].sum()),
        'eligible_snap_far': int(e['snap_far'].sum()),
        'cell_snap_m_eligible': _q(e['cell_snap_m']),
        'nearest_any_km_eligible': _q(e['nearest_any_km']),
        'nearest_network_km_eligible': _q(e['nearest_network_km']),
        'nearest_drive_min_eligible': _q(e['nearest_drive_min']),
        'detour_ratio_eligible': _q(e['detour_ratio']),
        'eligible_nearest_station_changes': int((~e['same_station_as_straight_line']).sum()),
        'rank_comparison_vs_straight_line': comparisons,
        f'top{kn}_municipalities': top_muni,
        'claims': CLAIMS,
    }
    acc.drop(columns=['eligible']).to_csv(out_dir / f'road_access_r{res}.csv', index=False)
    (out_dir / f'road_access_report_r{res}.json').write_text(json.dumps(rep, indent=2, default=str))
    (out_dir / f'road_access_report_r{res}.md').write_text(render_markdown(rep, kn))
    return rep


def render_markdown(rep: dict, kn: int) -> str:
    g = rep['osm_graph']
    L = [f"# Road-network accessibility: {rep['label']} (H3 res {rep['h3_resolution']})", '',
         '> Preliminary screening evidence. Road distance and free-flow drive time replace straight-line distance in '
         'the access component only; the committed Preliminary H3 Screening Rank is not modified.', '',
         '## Inputs', '',
         f"- OSM drive network retrieved {g.get('retrieved_utc')} (osmnx {g.get('osmnx_version')}), county + "
         f"{rep['road_access_config']['buffer_m']} m buffer: {g['nodes_downloaded']:,} nodes downloaded, "
         f"{g['nodes_largest_scc']:,} in the largest strongly connected component.",
         f"- Public stations in the buffered area: {rep['stations_in_buffered_area']:,} (frozen AFDC snapshot).",
         f"- Eligible cells: {rep['cells_eligible']:,}; unreachable: {rep['eligible_unreachable']}; snapped farther "
         f"than {rep['road_access_config']['max_snap_m']} m: {rep['eligible_snap_far']}.", '',
         '## Distances (eligible cells)', '',
         '| measure | min | p25 | median | p75 | p95 | max |', '|---|---|---|---|---|---|---|']
    for k, lab in (('nearest_any_km_eligible', 'straight-line km'), ('nearest_network_km_eligible', 'road km'),
                   ('nearest_drive_min_eligible', 'drive min (free flow)'), ('detour_ratio_eligible', 'road / straight'),
                   ('cell_snap_m_eligible', 'cell snap m')):
        q = rep[k]
        L.append(f"| {lab} | " + ' | '.join(str(q.get(x, '')) for x in ('min', 'p25', 'median', 'p75', 'p95', 'max')) + ' |')
    L += ['', f"Eligible cells whose nearest station by road differs from the straight-line nearest: "
          f"{rep['eligible_nearest_station_changes']:,}.", '',
          '## Rank change vs the straight-line rank', '',
          '| access measure | Spearman | top-N overlap | top-10% overlap | median abs change | max abs change |',
          '|---|---|---|---|---|---|']
    for name, c in rep['rank_comparison_vs_straight_line'].items():
        tn = next(k for k in c if k.startswith('top') and k.endswith('_overlap') and k != 'top10pct_overlap_share')
        L.append(f"| {name} | {c['spearman']} | {c[tn]} ({tn[:-8]}) | {c['top10pct_overlap_share']:.1%} | "
                 f"{c['median_abs_rank_change']:g} | {c['max_abs_rank_change']} |")
    L += ['', f'## Municipalities of the top {kn} cells', '']
    for name, d in rep[f'top{kn}_municipalities'].items():
        L.append(f"- {name}: " + ', '.join(f'{k} {v}' for k, v in d.items()))
    L += ['', '## What this does and does not show', ''] + [f'- {c}' for c in rep['claims']]
    return '\n'.join(L) + '\n'


def main():
    ap = argparse.ArgumentParser(description='Road-network accessibility for the Preliminary H3 Screening Rank')
    ap.add_argument('--area', action='append', help='study area key (repeatable); default all')
    ap.add_argument('--refresh-graph', action='store_true', help='re-download the OSM graph')
    args = ap.parse_args()
    cfg = sg.load_study_config()
    rc = {**DEFAULT_ROAD_CFG, **cfg.get('road_access', {})}
    distance_crs = sg.load_config()['crs']['distance']
    areas = args.area or list(cfg['study_areas'])
    for a in areas:
        if a not in cfg['study_areas']:
            raise SystemExit(f'unknown study area {a!r}; choose from {list(cfg["study_areas"])}')
        print(f'{a}:')
        rep = run_area(a, cfg['study_areas'][a], cfg, rc, distance_crs, args.refresh_graph)
        c = rep['rank_comparison_vs_straight_line']['network']
        print(f"  road km median {rep['nearest_network_km_eligible'].get('median')} vs straight "
              f"{rep['nearest_any_km_eligible'].get('median')}; Spearman vs straight-line rank {c['spearman']}; "
              f"top-10% overlap {c['top10pct_overlap_share']:.1%}")


if __name__ == '__main__':
    main()
