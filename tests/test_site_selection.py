"""Tests for H3 site-selection Phase 1 (src/site_selection_geo.py + pilot outputs).

Unit tests use small synthetic polygons near Fort Collins (values are not
Colorado findings). Output tests read the committed pilot outputs in
data/processed/site_selection/ and skip if they have not been generated.
"""
import hashlib
import json
import sys
import unittest
from pathlib import Path

try:
    import geopandas as gpd
    import h3
    import numpy as np
    import pandas as pd
    from pyproj import Transformer
    from shapely.geometry import Point, Polygon, box
except ImportError as exc:  # pragma: no cover
    raise unittest.SkipTest(f'geospatial dependencies missing ({exc}); pip install -r requirements.txt')

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import site_selection_geo as sg  # noqa: E402

OUT = ROOT / 'data' / 'processed' / 'site_selection'
# SHA-256 of the frozen Milestone 3 ranking as merged to main (commit a2b77e3).
FROZEN_NEED_RANKING_SHA256 = '7119916ca6c54fd7cb61c4d947d5c2438026e7120301ae0898775ae9197e5ca6'
X0, Y0 = 493000.0, 4490000.0          # UTM 13N, near Fort Collins
BBOX = (-109.07, 36.98, -102.03, 41.01)


def utm_gdf(geoms, **cols):
    return gpd.GeoDataFrame(cols, geometry=list(geoms), crs='EPSG:26913')


def squares():
    """Three adjacent 3 km squares A|B|C (west to east) as TIGER-like ZCTAs in EPSG:4269."""
    g = [box(X0 + i * 3000, Y0, X0 + (i + 1) * 3000, Y0 + 3000) for i in range(3)]
    raw = utm_gdf(g, ZCTA5CE20=['80001', '80002', '80003'], ALAND20=[9e6] * 3, AWATER20=[0] * 3)
    z, _ = sg.standardize_zcta_polygons(raw.to_crs(4269))
    return z


def utm_to_lonlat(x, y):
    return Transformer.from_crs(26913, 4326, always_xy=True).transform(x, y)


def station_frame(rows):
    base = {'ID': '1', 'State': 'CO', 'Fuel Type Code': 'ELEC', 'Access Code': 'public', 'Status Code': 'E',
            'ZIP': '80001', 'Station Name': 'S', 'EV Level1 EVSE Num': None, 'EV Level2 EVSE Num': '2',
            'EV DC Fast Count': None}
    out = []
    for r in rows:
        rec = dict(base)
        rec.update(r)
        out.append(rec)
    return pd.DataFrame(out).astype('string')


def stations_at(points_utm, ids, dcfc=None, zctas=None):
    lonlat = [utm_to_lonlat(x, y) for x, y in points_utm]
    df = station_frame([{'ID': i, 'Longitude': str(lo), 'Latitude': str(la),
                         'EV DC Fast Count': (dcfc or {}).get(i)} for i, (lo, la) in zip(ids, lonlat)])
    st = sg.clean_station_points(df, BBOX, {})
    if zctas is not None:
        st, _ = sg.attach_polygon_zcta(st, zctas, 'station_id')
    return st


# --------------------------------------------------------------------------
class GeometryValidityTests(unittest.TestCase):
    def test_invalid_bowtie_is_repaired_and_reported(self):
        bow = Polygon([(-105.0, 40.0), (-104.99, 40.01), (-104.99, 40.0), (-105.0, 40.01)])
        g = gpd.GeoDataFrame({'zcta': ['80001']}, geometry=[bow], crs=4269)
        self.assertFalse(g.is_valid.iloc[0])
        fixed, repaired = sg.repair_geometries(g, 'zcta')
        self.assertEqual(repaired, ['80001'])
        self.assertTrue(fixed.is_valid.all())
        self.assertIn(fixed.geom_type.iloc[0], ('Polygon', 'MultiPolygon'))
        self.assertGreater(fixed.to_crs(5070).area.iloc[0], 0)

    def test_missing_or_empty_boundary_raises(self):
        for geom in (None, Polygon()):
            g = gpd.GeoDataFrame({'zcta': ['80001', '80002']}, geometry=[box(-105, 40, -104.9, 40.1), geom],
                                 crs=4269)
            with self.assertRaisesRegex(ValueError, '80002'):
                sg.repair_geometries(g, 'zcta')

    def test_duplicate_or_malformed_polygon_codes_raise(self):
        raw = gpd.GeoDataFrame({'ZCTA5CE20': ['80001', '80001']}, geometry=[box(0, 0, 1, 1), box(1, 0, 2, 1)],
                               crs=4269)
        with self.assertRaisesRegex(ValueError, 'Duplicate'):
            sg.standardize_zcta_polygons(raw)
        raw['ZCTA5CE20'] = ['8001', '80002']
        with self.assertRaisesRegex(ValueError, 'five-digit'):
            sg.standardize_zcta_polygons(raw)

    def test_geometry_audit_counts_holes_and_parts(self):
        holed = box(0, 0, 10, 10).difference(box(4, 4, 6, 6))
        multi = box(20, 0, 21, 1).union(box(30, 0, 31, 1))
        a = sg.geometry_audit(gpd.GeoDataFrame(geometry=[holed, multi], crs=4269))
        self.assertEqual((a['with_interior_rings'], a['multipart'], a['invalid']), (1, 1, 0))


class CRSTests(unittest.TestCase):
    def test_nad83_to_wgs84_is_a_documented_ballpark_noop(self):
        x, y = Transformer.from_crs(4269, 4326, always_xy=True).transform(-105.08, 40.58)
        self.assertAlmostEqual(x, -105.08, places=9)
        self.assertAlmostEqual(y, 40.58, places=9)

    def test_projected_round_trips(self):
        p = gpd.GeoSeries([Point(-104.08, 39.14), Point(-105.05, 39.63)], crs=4269)
        for epsg in (5070, 26913):
            back = p.to_crs(epsg).to_crs(4269)
            self.assertLess(float(np.max(np.abs(np.array([[g.x, g.y] for g in back]) -
                                                np.array([[g.x, g.y] for g in p])))), 1e-9)

    def test_equal_area_crs_reproduces_known_area(self):
        z = squares()
        areas = z.to_crs(5070).area
        for a in areas:   # 3 km x 3 km in UTM (scale ~0.9996) -> ~9 km2 true area
            self.assertAlmostEqual(a / 9e6, 1.0, delta=0.002)

    def test_missing_crs_is_rejected(self):
        g = gpd.GeoDataFrame({'zcta': ['80001'], 'pilot_role': ['pilot']}, geometry=[box(-105, 40, -104.9, 40.1)])
        with self.assertRaisesRegex(ValueError, 'no CRS'):
            sg.build_h3_cells(g, 9)
        with self.assertRaisesRegex(ValueError, 'no CRS'):
            sg.join_need_ranking(pd.DataFrame({'zcta': ['80001']}), g)

    def test_distance_crs_extent_guard(self):
        ok = gpd.GeoDataFrame(geometry=[Point(-105, 40)], crs=4326)
        sg.check_distance_crs_extent(ok, 'EPSG:26913')
        west = gpd.GeoDataFrame(geometry=[Point(-109.0, 39.1)], crs=4326)
        with self.assertRaisesRegex(ValueError, 'area of use'):
            sg.check_distance_crs_extent(west, 'EPSG:26913')

    def test_config_validation(self):
        cfg = sg.load_config()
        self.assertEqual(cfg['h3_resolution'], 9)
        self.assertEqual(sg.load_config(resolution=10)['h3_resolution'], 10)
        for bad in ({'h3_resolution': 11}, {'h3_resolution': True}, {'h3_containment': 'centroid'},
                    {'pilot_zctas': [80521]}, {'special_use_qa_zctas': ['80521']},
                    {'crs': {**cfg['crs'], 'h3_input': 'EPSG:4269'}},
                    {'crs': {**cfg['crs'], 'distance': 'EPSG:4326'}}):
            with self.assertRaises(ValueError, msg=str(bad)):
                sg.validate_config({**cfg, **bad})

    def test_geodesic_distance_agrees_with_utm(self):
        z = squares()
        cells = sg.build_h3_cells(z.iloc[[0]].assign(pilot_role='pilot'), 9)
        st = stations_at([(X0 + 7000, Y0 + 1500)], ['9'], zctas=z)
        d = sg.nearest_station_distances(cells, st, 'EPSG:26913', 'any')
        rel = (d['_any_projected_km'] - d['nearest_any_km']).abs() / d['nearest_any_km']
        self.assertLess(float(rel.max()), 0.002)


class ZctaJoinTests(unittest.TestCase):
    def ranking(self):
        return pd.DataFrame({'zcta': pd.array(['01234', '80001', '80999'], dtype='string'),
                             'tier_composite': [1, 3, 5], 'rank_composite': [1.0, 50.0, 400.0],
                             'score_composite': [0.9, 0.5, np.nan], 'special_use_flag': [False, True, False]})

    def polygons(self):
        raw = gpd.GeoDataFrame({'ZCTA5CE20': ['01234', '80001', '80002']},
                               geometry=[box(-72, 42, -71.9, 42.1), box(-105, 40, -104.9, 40.1),
                                         box(-104.9, 40, -104.8, 40.1)], crs=4269)
        return sg.standardize_zcta_polygons(raw)[0]

    def test_join_preserves_values_and_leading_zeros(self):
        r = self.ranking()
        j, unmatched = sg.join_need_ranking(r, self.polygons())
        self.assertEqual(list(j['zcta']), ['01234', '80001', '80999'])
        pd.testing.assert_frame_equal(j[list(r.columns)].reset_index(drop=True), r, check_dtype=False)
        self.assertEqual(unmatched, ['80999'])
        self.assertEqual(list(j['polygon_matched']), [True, True, False])

    def test_preservation_check_detects_altered_tier(self):
        r = self.ranking()
        changed = r.copy()
        changed.loc[1, 'tier_composite'] = 2
        with self.assertRaisesRegex(AssertionError, 'tier_composite'):
            sg.assert_ranking_preserved(r, changed)

    def test_duplicate_or_malformed_ranking_codes_raise(self):
        r = self.ranking()
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            sg.join_need_ranking(pd.concat([r, r.iloc[[1]]]), self.polygons())
        r.loc[0, 'zcta'] = '1234'
        with self.assertRaisesRegex(ValueError, 'five-digit'):
            sg.join_need_ranking(r, self.polygons())

    def test_select_missing_boundary_raises(self):
        with self.assertRaisesRegex(ValueError, '80521'):
            sg.select_zctas(self.polygons(), ['80001', '80521'])

    def test_join_audit_lists_unmatched_and_unranked(self):
        a = sg.zcta_join_audit(self.ranking(), self.polygons(), m3_codes=['80001', '80999', '80201'],
                               not_rankable=['80201'])
        row = a.set_index('zcta')
        self.assertFalse(row.loc['80999', 'polygon_matched'])
        self.assertTrue(row.loc['80002', 'polygon_matched'])
        self.assertFalse(row.loc['80002', 'in_need_ranking'])
        self.assertTrue(row.loc['80201', 'm3_not_rankable'])

    def test_adjacent_zctas(self):
        adj = sg.adjacent_zctas(squares(), ['80001'], 'EPSG:26913')
        self.assertEqual(list(adj['adjacent_zcta']), ['80002'])


class H3AssignmentTests(unittest.TestCase):
    def setUp(self):
        self.z = squares().assign(pilot_role='pilot')

    def test_center_cells_have_centres_inside_polygon(self):
        poly = self.z.to_crs(4326).geometry.iloc[0]
        cells = sg.h3_cells_for_polygon(poly, 9, 'center')
        self.assertGreater(len(cells), 50)
        self.assertEqual(len(cells), len(set(cells)))
        self.assertTrue(all(h3.get_resolution(c) == 9 for c in cells))
        self.assertTrue(all(poly.covers(Point(h3.cell_to_latlng(c)[::-1])) for c in cells))
        self.assertEqual(sorted(cells), sorted(h3.h3shape_to_cells(h3.geo_to_h3shape(poly), 9)))

    def test_lon_lat_order_not_swapped(self):
        cells = sg.build_h3_cells(self.z.iloc[[0]], 9)
        self.assertTrue(cells['center_lat'].between(40.4, 40.7).all())
        self.assertTrue(cells['center_lon'].between(-105.2, -104.9).all())
        for g, x, y in zip(cells.geometry, cells['center_lon'], cells['center_lat']):
            self.assertTrue(g.contains(Point(x, y)))   # boundary built in (lon, lat) order
        area_ratio = cells.to_crs(5070).area / cells['cell_area_m2']
        self.assertTrue(area_ratio.between(0.995, 1.005).all())

    def test_resolution_10_supported_other_resolutions_rejected(self):
        c9 = sg.build_h3_cells(self.z.iloc[[0]], 9)
        c10 = sg.build_h3_cells(self.z.iloc[[0]], 10)
        self.assertTrue((c10['h3_resolution'] == 10).all())
        self.assertTrue(all(h3.get_resolution(c) == 10 for c in c10['h3_index']))
        self.assertGreater(len(c10), 5 * len(c9))
        for bad in (8, 11, 9.0, '9'):
            with self.assertRaises(ValueError):
                sg.h3_cells_for_polygon(self.z.to_crs(4326).geometry.iloc[0], bad)

    def test_containment_modes_are_nested(self):
        poly = self.z.to_crs(4326).geometry.iloc[0]
        full, center, overlap = (set(sg.h3_cells_for_polygon(poly, 9, m)) for m in ('full', 'center', 'overlap'))
        self.assertTrue(full <= center <= overlap)
        self.assertLess(len(full), len(center))
        self.assertLess(len(center), len(overlap))

    def test_interior_hole_is_respected(self):
        holed = box(X0, Y0, X0 + 3000, Y0 + 3000).difference(box(X0 + 800, Y0 + 800, X0 + 2200, Y0 + 2200))
        hole = gpd.GeoSeries([box(X0 + 800, Y0 + 800, X0 + 2200, Y0 + 2200)], crs=26913).to_crs(4326).iloc[0]
        g = gpd.GeoSeries([holed], crs=26913).to_crs(4326).iloc[0]
        cells = sg.h3_cells_for_polygon(g, 9)
        self.assertFalse(any(hole.contains(Point(h3.cell_to_latlng(c)[::-1])) for c in cells))

    def test_adjacent_zctas_get_disjoint_cells_and_complete_lookup(self):
        z2 = self.z.iloc[:2]
        cells = sg.build_h3_cells(z2, 9)
        self.assertFalse(cells['h3_index'].duplicated().any())
        self.assertEqual(sg.verify_center_containment(cells, z2), 0)
        lk = sg.build_cell_zcta_lookup(cells, self.z)
        per = lk.groupby('h3_index')
        self.assertTrue((per['center_in_zcta'].sum() == 1).all())
        self.assertTrue(lk.loc[lk['center_in_zcta'], 'is_source_zcta'].all())
        self.assertLessEqual(float(per['overlap_share'].sum().max()), 1 + 1e-5)
        boundary = per.size()[per.size() > 1].index
        self.assertGreater(len(boundary), 0)
        # Boundary cells lying wholly inside A U B U C must have shares summing to ~1;
        # cells poking past the outer edge of the squares legitimately sum to < 1.
        union = self.z.to_crs(4326).union_all()
        inner = [h for h in boundary if union.contains(cells.set_index('h3_index').geometry[h])]
        self.assertGreater(len(inner), 0)
        sums = per['overlap_share'].sum().loc[inner]
        self.assertTrue(((sums > 0.999) & (sums < 1.00001)).all())
        summary = sg.summarize_lookup(lk).set_index('h3_index')
        self.assertTrue(summary.loc[boundary, 'crosses_zcta_boundary'].all())
        outer = [h for h in cells['h3_index'] if not union.contains(cells.set_index('h3_index').geometry[h])]
        self.assertTrue((summary.loc[outer, 'share_outside_any_zcta'] > 0).all())

    def test_overlap_mode_keeps_shared_cell_once_with_larger_share(self):
        cells = sg.build_h3_cells(self.z.iloc[:2], 9, 'overlap')
        self.assertFalse(cells['h3_index'].duplicated().any())
        shared = cells[cells['n_selecting_zctas'] == 2]
        self.assertGreater(len(shared), 0)
        lk = sg.build_cell_zcta_lookup(shared, self.z)
        best = lk.sort_values('overlap_share', ascending=False).drop_duplicates('h3_index').set_index('h3_index')
        for h, src in zip(shared['h3_index'], shared['source_zcta']):
            self.assertEqual(best.loc[h, 'zcta'], src)

    def test_cell_layer_has_no_demand_columns(self):
        cells = sg.build_h3_cells(self.z.iloc[:1], 9)
        self.assertFalse({c.lower() for c in cells.columns} & set(sg.FORBIDDEN_CELL_COLUMNS))

    def test_coverage_accounting(self):
        g = self.z.to_crs(4326)
        cells = sg.build_h3_cells(self.z.iloc[:1], 9)
        cov = sg.zcta_cell_coverage(g.geometry.iloc[0], cells.geometry)
        self.assertAlmostEqual(cov['zcta_area_km2'], 9.0, delta=0.02)
        self.assertTrue(0.85 < cov['share_of_zcta_covered_by_cells'] <= 1.0)
        self.assertGreater(cov['cell_area_outside_zcta_km2'], 0)


class StationFilteringTests(unittest.TestCase):
    def frame(self):
        return station_frame([
            {'ID': '1', 'Latitude': '40.5', 'Longitude': '-105.0'},
            {'ID': '2', 'Latitude': '40.5', 'Longitude': '-105.01', 'Access Code': 'private'},
            {'ID': '3', 'Latitude': '40.5', 'Longitude': '-105.02', 'Status Code': 'P'},
            {'ID': '4', 'Latitude': '40.5', 'Longitude': '-105.03', 'Status Code': 'T'},
            {'ID': '5', 'Latitude': '40.5', 'Longitude': '-105.04', 'Fuel Type Code': 'CNG'},
            {'ID': '6', 'Latitude': '41.5', 'Longitude': '-105.05', 'State': 'WY'},
            {'ID': '', 'Latitude': '40.5', 'Longitude': '-105.06'},
            {'ID': '7', 'Latitude': '', 'Longitude': '-105.07'},
            {'ID': '8', 'Latitude': '0', 'Longitude': '0'},
            {'ID': '9', 'Latitude': '45.0', 'Longitude': '-105.0'},
            {'ID': '10', 'Latitude': '95', 'Longitude': '-105.0'},
            {'ID': '11', 'Latitude': '40.6', 'Longitude': '-105.1', 'EV Level2 EVSE Num': None},
            {'ID': '12', 'Latitude': '40.6', 'Longitude': '-105.2', 'EV Level2 EVSE Num': '-3',
             'EV DC Fast Count': '2'},
            {'ID': '13', 'Latitude': '40.7', 'Longitude': '-105.3', 'EV Level2 EVSE Num': None,
             'EV DC Fast Count': '4'},
        ])

    def test_public_existing_electric_colorado_filter(self):
        log = {}
        st = sg.clean_station_points(self.frame(), BBOX, log)
        self.assertEqual(sorted(st['station_id'], key=int), ['1', '11', '12', '13'])
        self.assertEqual(log['removed_by_access_filter'], 1)
        self.assertEqual(log['removed_by_status_filter'], 2)
        self.assertEqual(log['removed_by_fuel_filter'], 1)
        self.assertEqual(log['removed_by_state_filter'], 1)
        self.assertEqual(log['blank_station_id_rows'], 1)
        self.assertEqual(st.crs.to_epsg(), 4326)

    def test_invalid_coordinates_excluded_and_counted(self):
        log = {}
        sg.clean_station_points(self.frame(), BBOX, log)
        self.assertEqual(log['coordinate_unparsable_rows'], 1)
        self.assertEqual(log['coordinate_zero_zero_rows'], 1)
        self.assertEqual(log['coordinate_outside_colorado_bbox_rows'], 1)
        self.assertEqual(log['coordinate_out_of_range_rows'], 1)
        self.assertEqual(log['excluded_station_ids_bad_coordinates'], ['10', '7', '8', '9'])

    def test_port_rules_and_charger_type(self):
        st = sg.clean_station_points(self.frame(), BBOX, {}).set_index('station_id')
        self.assertEqual(st.loc['1', 'charger_type'], 'L2')
        self.assertEqual(int(st.loc['1', 'dcfc_ports']), 0)
        self.assertTrue(bool(st.loc['11', 'ports_unknown']))
        self.assertEqual(st.loc['11', 'charger_type'], 'unknown')
        self.assertTrue(pd.isna(st.loc['11', 'total_ports']))
        self.assertEqual(int(st.loc['12', 'l2_ports']), 0)   # negative -> missing -> 0 (DCFC reported)
        self.assertEqual(st.loc['13', 'charger_type'], 'DCFC')
        self.assertEqual(int(st.loc['13', 'total_ports']), 4)

    def test_missing_filter_or_id_field_raises(self):
        with self.assertRaisesRegex(ValueError, 'access'):
            sg.clean_station_points(self.frame().drop(columns='Access Code'), BBOX, {})
        with self.assertRaisesRegex(ValueError, 'ID'):
            sg.clean_station_points(self.frame().drop(columns='ID'), BBOX, {})


class DuplicateHandlingTests(unittest.TestCase):
    def test_duplicate_ids_deduplicated_and_conflicts_reported(self):
        df = station_frame([
            {'ID': '1', 'Latitude': '40.5', 'Longitude': '-105.0'},
            {'ID': '1', 'Latitude': '40.5', 'Longitude': '-105.0'},
            {'ID': '2', 'Latitude': '40.5', 'Longitude': '-105.1'},
            {'ID': '2', 'Latitude': '40.6', 'Longitude': '-105.1'},
        ])
        log = {}
        st = sg.clean_station_points(df, BBOX, log)
        self.assertEqual(sorted(st['station_id']), ['1', '2'])
        self.assertEqual(log['duplicate_station_id_rows'], 4)
        self.assertEqual(log['duplicate_station_ids_with_conflicting_values'], ['2'])
        self.assertEqual(float(st.set_index('station_id').loc['2', 'latitude']), 40.5)  # first kept

    def test_colocated_distinct_ids_kept_and_flagged(self):
        df = station_frame([
            {'ID': '1', 'Latitude': '40.5', 'Longitude': '-105.0', 'Station Name': 'Garage A'},
            {'ID': '2', 'Latitude': '40.5', 'Longitude': '-105.0', 'Station Name': 'Garage B'},
            {'ID': '3', 'Latitude': '40.5', 'Longitude': '-105.0', 'Station Name': 'garage-a'},
            {'ID': '4', 'Latitude': '40.6', 'Longitude': '-105.0', 'Station Name': 'Garage A'},
        ])
        log = {}
        st = sg.clean_station_points(df, BBOX, log).set_index('station_id')
        self.assertEqual(len(st), 4)
        self.assertEqual(list(st.loc[['1', '2', '3', '4'], 'colocated_station_count']), [3, 3, 3, 1])
        self.assertEqual(list(st.loc[['1', '2', '3', '4'], 'possible_duplicate_listing']),
                         [True, False, True, False])
        self.assertEqual(log['colocated_coordinate_groups'], 1)


class AdjacentZctaStationTests(unittest.TestCase):
    def setUp(self):
        self.z = squares()
        # s1: in B, 500 m east of the A|B boundary. s2: in C, 4.5 km east of A. s3: on the B|C edge.
        self.st = stations_at([(X0 + 3500, Y0 + 1500), (X0 + 7500, Y0 + 1500), (X0 + 6000, Y0 + 2500)],
                              ['1', '2', '3'], dcfc={'2': '2'}, zctas=self.z)

    def test_stations_outside_the_zcta_are_counted_in_rings(self):
        p = sg.station_proximity(self.z.iloc[[0]], self.st, [1000, 5000], 'EPSG:26913').iloc[0]
        self.assertEqual(p['stations_inside_polygon'], 0)
        self.assertEqual(p['stations_outside_within_1km'], 1)
        self.assertEqual(p['stations_outside_within_5km'], 3)
        self.assertEqual(p['dcfc_stations_outside_within_5km'], 1)
        self.assertEqual(p['other_zctas_with_stations_within_5km'], 2)

    def test_nearest_station_may_lie_in_a_neighbouring_zcta(self):
        cells = sg.build_h3_cells(self.z.iloc[[0]].assign(pilot_role='pilot'), 9)
        d = sg.nearest_station_distances(cells, self.st, 'EPSG:26913', 'any').set_index('h3_index')
        east = cells.sort_values('center_lon').iloc[-1]['h3_index']
        self.assertEqual(d.loc[east, 'nearest_any_zcta'], '80002')
        self.assertLess(d.loc[east, 'nearest_any_km'], 1.0)
        dc = sg.nearest_station_distances(cells, self.st[self.st['dcfc_ports'] > 0], 'EPSG:26913', 'dcfc')
        self.assertTrue((dc['nearest_dcfc_station_id'] == '2').all())

    def test_point_on_shared_boundary_is_a_counted_tie(self):
        # Two ZCTAs sharing the meridian -105.0 exactly; one station sits on that edge.
        raw = gpd.GeoDataFrame({'ZCTA5CE20': ['80012', '80011']},
                               geometry=[box(-105.0, 40.0, -104.9, 40.1), box(-105.1, 40.0, -105.0, 40.1)],
                               crs=4269)
        z, _ = sg.standardize_zcta_polygons(raw)
        df = station_frame([{'ID': '3', 'Longitude': '-105.0', 'Latitude': '40.05'},
                            {'ID': '4', 'Longitude': '-104.95', 'Latitude': '40.05'}])
        st, ties = sg.attach_polygon_zcta(sg.clean_station_points(df, BBOX, {}), z, 'station_id')
        self.assertEqual(ties, 1)
        st = st.set_index('station_id')
        self.assertEqual(st.loc['3', 'zcta_polygon'], '80011')  # lowest code kept, not dropped
        self.assertEqual(st.loc['4', 'zcta_polygon'], '80012')

    def test_mailing_zip_can_differ_from_polygon(self):
        self.assertEqual(set(self.st['mailing_zip5']), {'80001'})
        self.assertFalse((self.st['mailing_zip5'] == self.st['zcta_polygon']).any())


class CensusBlockTests(unittest.TestCase):
    def blocks(self):
        g = [box(X0 + 100, Y0 + 100, X0 + 400, Y0 + 400), box(X0 + 3100, Y0 + 100, X0 + 3400, Y0 + 400),
             box(X0 + 20000, Y0, X0 + 20300, Y0 + 300)]
        pts = gpd.GeoSeries([x.centroid for x in g], crs=26913).to_crs(4269)
        raw = utm_gdf(g, GEOID20=['080690001001000', '080690001001001', '080690001001002'],
                      COUNTYFP20=['069'] * 3, TRACTCE20=['000100'] * 3, UR20=['U'] * 3,
                      ALAND20=[9e4] * 3, AWATER20=[0] * 3, INTPTLAT20=[p.y for p in pts],
                      INTPTLON20=[p.x for p in pts], HOUSING20=[10, 5, 0], POP20=[20, 0, 0]).to_crs(4269)
        return sg.standardize_blocks(raw)

    def pl(self, occupied=(8, 5, 0)):
        return pd.DataFrame({'block_geoid': ['080690001001000', '080690001001001', '080690001001002'],
                             'P1_001N': [20, 0, 0], 'H1_001N': [10, 5, 0], 'H1_002N': list(occupied),
                             'H1_003N': [1, 0, 0]})

    def test_blocks_assigned_by_internal_point_and_unassigned_kept(self):
        b = sg.assign_blocks_to_zcta(self.blocks(), squares()).set_index('block_geoid')
        self.assertEqual(b.loc['080690001001000', 'zcta_2020'], '80001')
        self.assertEqual(b.loc['080690001001001', 'zcta_2020'], '80002')
        self.assertTrue(pd.isna(b.loc['080690001001002', 'zcta_2020']))

    def test_pl_merge_checks(self):
        log = {}
        b = sg.merge_block_counts(self.blocks(), self.pl(), log)
        self.assertEqual(len(b), 3)
        self.assertEqual(log['blocks_occupied_plus_vacant_ne_total'], 1)   # block 0: 8 + 1 != 10
        self.assertEqual(log['blocks_occupied_units_without_population'], 1)  # block 1: 5 occupied, 0 people
        self.assertEqual(log['blocks_pl_housing_ne_tiger_housing20'], 0)
        with self.assertRaisesRegex(ValueError, 'no PL'):
            sg.merge_block_counts(self.blocks(), self.pl().iloc[:2], {})

    def test_read_pl_blocks_builds_geoid_and_rejects_duplicates(self):
        import tempfile
        rows = 'P1_001N,H1_001N,H1_002N,H1_003N,state,county,tract,block\n1,1,1,0,08,069,000100,1000\n'
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'pl.csv'
            p.write_text(rows)
            self.assertEqual(sg.read_pl_blocks(p)['block_geoid'].tolist(), ['080690001001000'])
            p.write_text(rows + rows.splitlines()[1] + '\n')
            with self.assertRaisesRegex(ValueError, 'Duplicate'):
                sg.read_pl_blocks(p)


# --------------------------------------------------------------------------
@unittest.skipUnless((OUT / 'pilot_qa_report_r9.json').exists(), 'pilot outputs not generated')
class PilotOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((OUT / 'pilot_qa_report_r9.json').read_text())
        cls.cfg = sg.load_config()

    def test_frozen_ranking_unchanged(self):
        digest = hashlib.sha256(sg.NEED_RANKING_CSV.read_bytes()).hexdigest()
        self.assertEqual(digest, FROZEN_NEED_RANKING_SHA256)
        self.assertEqual(self.report['frozen_inputs_unchanged']['data/processed/need_ranking.csv'], digest)

    def test_all_ranked_zctas_matched_to_polygons(self):
        audit = pd.read_csv(OUT / 'zcta_need_ranking_join_audit.csv', dtype={'zcta': str})
        ranked = audit[audit['in_need_ranking']]
        self.assertEqual(len(ranked), 418)
        self.assertTrue(ranked['polygon_matched'].all())
        self.assertEqual(self.report['zcta_join']['unmatched_ranked_codes'], [])

    def test_cell_layer_integrity(self):
        cells = gpd.read_file(OUT / 'pilot_h3_cells_r9.geojson')
        self.assertEqual(cells.crs.to_epsg(), 4326)
        self.assertTrue(cells.is_valid.all())
        self.assertFalse(cells['h3_index'].duplicated().any())
        self.assertTrue(all(h3.is_valid_cell(c) and h3.get_resolution(c) == 9 for c in cells['h3_index']))
        expected = set(self.cfg['pilot_zctas']) | set(self.cfg['special_use_qa_zctas'])
        self.assertEqual(set(cells['source_zcta']), expected)
        qa = cells['source_zcta'].isin(self.cfg['special_use_qa_zctas'])
        self.assertTrue((cells.loc[qa, 'pilot_role'] == 'special_use_qa').all())
        self.assertTrue((cells.loc[~qa, 'pilot_role'] == 'pilot').all())
        self.assertFalse({c.lower() for c in cells.columns} & set(sg.FORBIDDEN_CELL_COLUMNS))
        self.assertEqual(self.report['h3']['cells_with_center_outside_source_zcta'], 0)

    def test_lookup_integrity(self):
        lk = pd.read_csv(OUT / 'pilot_h3_zcta_lookup_r9.csv', dtype={'zcta': str, 'source_zcta': str})
        per = lk.groupby('h3_index')
        self.assertTrue((per['center_in_zcta'].sum() == 1).all())
        self.assertTrue((lk.loc[lk['center_in_zcta'], 'zcta'] == lk.loc[lk['center_in_zcta'], 'source_zcta']).all())
        self.assertLessEqual(float(per['overlap_share'].sum().max()), 1 + 1e-5)
        self.assertTrue(lk['overlap_share'].between(0, 1 + 1e-6).all())

    def test_station_layer_integrity(self):
        st = gpd.read_file(OUT / 'co_public_stations_afdc.geojson')
        self.assertFalse(st['station_id'].duplicated().any())
        minx, miny, maxx, maxy = self.cfg['colorado_bbox_lonlat']
        self.assertTrue(st['longitude'].between(minx, maxx).all() and st['latitude'].between(miny, maxy).all())
        for p in ('l1_ports', 'l2_ports', 'dcfc_ports'):
            self.assertTrue((st[p].dropna() >= 0).all())
        self.assertEqual(len(st), self.report['stations']['clean_station_points'])

    def test_block_counts_reconcile_with_dhc_zcta_tabulation(self):
        s = pd.read_csv(OUT / 'pilot_zcta_summary_r9.csv', dtype={'zcta': str})
        self.assertTrue((s['housing_units_pl_minus_dhc'] == 0).all())
        self.assertEqual(self.report['census_blocks']['nesting_check_selected_zctas']['blocks_below_99pct_inside'], 0)


if __name__ == '__main__':
    unittest.main()


# --------------------------------------------------------------------------
# Study-area extension (Boulder / Denver)
# --------------------------------------------------------------------------
import tempfile  # noqa: E402

from shapely.geometry import MultiPolygon  # noqa: E402


def write_munis(features):
    """Write a tiny DOLA-like GeoJSON (city code + first_city) to a temp file."""
    d = tempfile.mkdtemp()
    p = Path(d) / 'munis.geojson'
    gpd.GeoDataFrame({'city': [f[0] for f in features], 'first_city': [f[1] for f in features]},
                     geometry=[f[2] for f in features], crs=4326).to_file(p, driver='GeoJSON')
    return p


class StudyAreaConfigTests(unittest.TestCase):
    def test_repo_config_is_valid(self):
        cfg = sg.load_study_config()
        self.assertEqual(set(cfg['study_areas']), {'boulder', 'denver'})
        self.assertEqual(cfg['comparison_zctas'], {'80835': 'rural_comparison', '80840': 'special_use_qa'})
        self.assertEqual(cfg['study_areas']['denver']['anchor_zctas'], ['80236', '80220', '80231', '80235'])

    def test_invalid_specs_rejected(self):
        base = json.loads(sg.STUDY_CONFIG_PATH.read_text())
        bad_specs = [{'method': 'buffer'}, {'method': 'municipality'},
                     {'method': 'anchor_hull', 'anchor_zctas': ['80236']},
                     {'method': 'anchor_hull', 'anchor_zctas': ['80236', 80220]},
                     {'method': 'municipality', 'municipality': 'Boulder', 'place_fips': '7850'}]
        for spec in bad_specs:
            cfg = {**base, 'study_areas': {'x': {'label': 'x', **spec}}}
            with tempfile.TemporaryDirectory() as d:
                p = Path(d) / 'c.json'
                p.write_text(json.dumps(cfg))
                with self.assertRaises(ValueError, msg=str(spec)):
                    sg.load_study_config(p)
        cfg = {**base, 'comparison_zctas': {'80835': 'candidate'}}
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'c.json'
            p.write_text(json.dumps(cfg))
            with self.assertRaisesRegex(ValueError, 'role'):
                sg.load_study_config(p)


class MunicipalBoundaryTests(unittest.TestCase):
    def test_nested_shell_enclave_is_excluded_not_absorbed(self):
        city = box(-105.0, 40.0, -104.9, 40.1)
        enclave = box(-104.97, 40.03, -104.93, 40.07)
        nested = MultiPolygon([city, enclave])            # DOLA-style nested shells
        self.assertFalse(nested.is_valid)
        munis, repaired = sg.load_municipalities(write_munis([('20000', 'Denver', nested)]))
        self.assertEqual(repaired, ['20000'])
        g = munis.geometry.iloc[0]
        self.assertTrue(g.is_valid)
        self.assertFalse(g.contains(Point(-104.95, 40.05)))   # enclave stays outside the city
        self.assertTrue(g.contains(Point(-104.99, 40.01)))
        area = gpd.GeoSeries([g], crs=4326).to_crs(5070).area.iloc[0]
        expect = gpd.GeoSeries([city.difference(enclave)], crs=4326).to_crs(5070).area.iloc[0]
        self.assertAlmostEqual(area / expect, 1.0, places=6)

    def test_selection_by_place_code_and_name_checks(self):
        p = write_munis([('03782', 'Hudson', box(-104.7, 40.0, -104.69, 40.01)),
                         ('37820', 'Hudson', box(-104.66, 40.0, -104.6, 40.05)),
                         ('07850', 'Boulder', box(-105.3, 40.0, -105.2, 40.1))])
        munis, _ = sg.load_municipalities(p)
        self.assertEqual(sg.duplicate_municipal_names(munis), {'Hudson': ['03782', '37820']})
        with self.assertRaisesRegex(ValueError, 'matched 2'):
            sg.municipal_study_area(munis, 'Hudson')
        self.assertTrue(sg.municipal_study_area(munis, 'Hudson', '37820').equals(box(-104.66, 40.0, -104.6, 40.05)))
        with self.assertRaisesRegex(ValueError, 'not'):
            sg.municipal_study_area(munis, 'Denver', '07850')
        with self.assertRaisesRegex(ValueError, 'matched 0'):
            sg.municipal_study_area(munis, 'Boulder', '99999')

    def test_duplicate_place_codes_raise(self):
        p = write_munis([('07850', 'Boulder', box(0, 0, 1, 1)), ('07850', 'Boulder', box(2, 0, 3, 1))])
        with self.assertRaisesRegex(ValueError, 'Duplicate municipal place codes'):
            sg.load_municipalities(p)

    def test_municipal_composition_sums_to_one_with_unincorporated(self):
        z = squares()
        city = gpd.GeoDataFrame({'municipality': ['Town']},
                                geometry=[box(X0, Y0, X0 + 4500, Y0 + 3000)], crs=26913)  # all of A, half of B
        comp = sg.municipal_composition(z, 'zcta', city, 'EPSG:5070')
        tot = comp.groupby('zcta')['share'].sum()
        self.assertTrue(np.allclose(tot.to_numpy(), 1.0, atol=1e-6))
        b = comp[comp['zcta'] == '80002'].set_index('municipality')['share']
        self.assertAlmostEqual(b['Town'], 0.5, places=3)
        self.assertAlmostEqual(b['unincorporated'], 0.5, places=3)
        self.assertEqual(list(comp.loc[comp['zcta'] == '80003', 'municipality']), ['unincorporated'])


class AnchorHullTests(unittest.TestCase):
    def setUp(self):
        # A and C are separated by B; anchors A and C must still yield one connected extent.
        self.z = squares()

    def test_hull_is_connected_and_contains_anchors(self):
        hull = sg.anchor_hull_study_area(self.z, ['80001', '80003'], 'EPSG:5070')
        self.assertEqual(hull.geom_type, 'Polygon')
        za = self.z.to_crs(5070).set_index('zcta').geometry
        for code in ('80001', '80002', '80003'):
            self.assertAlmostEqual(za[code].intersection(hull).area / za[code].area, 1.0, places=6)

    def test_clip_and_missing_anchor(self):
        clip = gpd.GeoSeries([box(X0, Y0, X0 + 6000, Y0 + 3000)], crs=26913).to_crs(4326).iloc[0]
        hull = sg.anchor_hull_study_area(self.z, ['80001', '80003'], 'EPSG:5070', clip, 'EPSG:4326')
        self.assertAlmostEqual(hull.area / 18e6, 1.0, delta=0.002)
        with self.assertRaisesRegex(ValueError, '80999'):
            sg.anchor_hull_study_area(self.z, ['80001', '80999'], 'EPSG:5070')

    def test_intersections_report_shares(self):
        area = gpd.GeoSeries([box(X0 + 1500, Y0, X0 + 4500, Y0 + 3000)], crs=26913).to_crs(5070).iloc[0]
        zi = sg.polygon_intersections(area, self.z, 'zcta', 'EPSG:5070').set_index('zcta')
        self.assertEqual(sorted(zi.index), ['80001', '80002'])
        self.assertAlmostEqual(zi.loc['80001', 'share_of_feature'], 0.5, places=3)
        # The test boxes reach EPSG:5070 by different routes (UTM vs NAD83), so edges differ by ~mm.
        self.assertAlmostEqual(zi['share_of_study_area'].sum(), 1.0, places=4)

    def test_area_cells_and_lookup_without_source_zcta(self):
        area = sg.anchor_hull_study_area(self.z, ['80001', '80002'], 'EPSG:5070')
        a4 = gpd.GeoSeries([area], crs=5070).to_crs(4326).iloc[0]
        cells = sg.build_area_cells(a4, 'test', 9)
        self.assertFalse(cells['h3_index'].duplicated().any())
        self.assertTrue(all(a4.covers(Point(x, y)) for x, y in zip(cells['center_lon'], cells['center_lat'])))
        lk = sg.build_cell_zcta_lookup(cells, self.z, source_col=None)
        self.assertNotIn('source_zcta', lk.columns)
        self.assertTrue((lk.groupby('h3_index')['center_in_zcta'].sum() == 1).all())
        s = sg.summarize_lookup(lk, flag_col='center_in_zcta', share_name='share_in_center_zcta')
        self.assertTrue(s['share_in_center_zcta'].between(0, 1 + 1e-6).all())
        self.assertFalse({c.lower() for c in cells.columns} & set(sg.FORBIDDEN_CELL_COLUMNS))

    def test_neighbouring_stations_counted_for_study_area(self):
        area = gpd.GeoDataFrame({'study_area': ['t']}, geometry=[box(X0, Y0, X0 + 3000, Y0 + 3000)], crs=26913)
        st = stations_at([(X0 + 1500, Y0 + 1500), (X0 + 3800, Y0 + 1500)], ['1', '2'], zctas=self.z)
        p = sg.station_proximity(area, st, [1000], 'EPSG:26913', id_col='study_area').iloc[0]
        self.assertEqual((p['stations_inside_polygon'], p['stations_outside_within_1km']), (1, 1))


STUDY_OUT = {a: OUT / a for a in ('boulder', 'denver')}


@unittest.skipUnless(all((p / 'coverage_report_r9.json').exists() for p in STUDY_OUT.values()),
                     'study-area outputs not generated')
class StudyAreaOutputTests(unittest.TestCase):
    def load(self, a):
        return (json.loads((STUDY_OUT[a] / 'coverage_report_r9.json').read_text()),
                gpd.read_file(STUDY_OUT[a] / 'study_area_boundary.geojson').geometry.iloc[0],
                gpd.read_file(STUDY_OUT[a] / 'h3_cells_r9.geojson'),
                pd.read_csv(STUDY_OUT[a] / 'zctas_intersecting.csv', dtype={'zcta': str}))

    def test_geometry_cells_and_coverage(self):
        for a in STUDY_OUT:
            rep, area, cells, zi = self.load(a)
            self.assertTrue(area.is_valid, a)
            self.assertTrue(cells.is_valid.all(), a)
            self.assertFalse(cells['h3_index'].duplicated().any(), a)
            self.assertTrue(all(h3.get_resolution(c) == 9 for c in cells['h3_index']), a)
            self.assertTrue(all(area.covers(Point(x, y)) for x, y in zip(cells['center_lon'], cells['center_lat'])), a)
            self.assertFalse({c.lower() for c in cells.columns} & set(sg.FORBIDDEN_CELL_COLUMNS), a)
            self.assertGreater(rep['h3']['share_of_zcta_covered_by_cells'], 0.93, a)
            self.assertTrue(set(cells['center_zcta']) <= set(zi['zcta']), a)
            self.assertEqual(rep['shared']['comparison_matches_pilot_summary'], True)
            self.assertEqual(rep['shared']['frozen_inputs_unchanged']['data/processed/need_ranking.csv'],
                             FROZEN_NEED_RANKING_SHA256)

    def test_boulder_is_the_official_municipal_boundary(self):
        rep, area, _, zi = self.load('boulder')
        m = pd.DataFrame(rep['municipalities_intersecting']).set_index('municipality')
        self.assertAlmostEqual(m.loc['Boulder', 'share_of_study_area'], 1.0, places=3)
        self.assertGreater(rep['vintage_check_tiger2020_place']['intersection_over_union'], 0.95)

    def test_denver_includes_all_tiers_and_anchors(self):
        rep, _, cells, zi = self.load('denver')
        real = zi[~zi['sliver_overlap']]
        self.assertGreater(set(real['tier_composite'].dropna().astype(int)), {1})
        anchors = zi[zi['is_anchor']].set_index('zcta')
        self.assertEqual(sorted(anchors.index), ['80220', '80231', '80235', '80236'])
        self.assertTrue((anchors['share_of_feature'] > 0.999).all())
        self.assertGreater(len({m['municipality'] for m in rep['municipalities_intersecting']}), 1)
        rk = sg.read_need_ranking().astype({'zcta': str}).set_index('zcta')
        z = zi[zi['in_need_ranking']].set_index('zcta')
        self.assertTrue((rk.loc[z.index, 'tier_composite'].to_numpy() == z['tier_composite'].to_numpy()).all())

    def test_station_layers_use_real_coordinates_and_include_neighbours(self):
        from pyproj import Geod
        g = Geod(ellps='WGS84')
        for a in STUDY_OUT:
            rep, _, cells, _ = self.load(a)
            st = gpd.read_file(STUDY_OUT[a] / 'public_stations.geojson').set_index('station_id')
            self.assertFalse(st.index.duplicated().any(), a)
            self.assertGreater((~st['inside_study_area']).sum(), 0, a)
            self.assertLess(float(np.abs(st.geometry.x - st['longitude']).max()), 1e-6, a)
            near = cells.dropna(subset=['nearest_any_station_id']).iloc[::50]
            far = near[~near['nearest_any_station_id'].isin(st.index)]
            self.assertTrue(far.empty, f'{a}: nearest station missing from layer')
            _, _, d = g.inv(near['center_lon'].to_numpy(), near['center_lat'].to_numpy(),
                            st.loc[near['nearest_any_station_id'], 'longitude'].to_numpy(),
                            st.loc[near['nearest_any_station_id'], 'latitude'].to_numpy())
            self.assertLess(float(np.abs(d / 1000 - near['nearest_any_km'].to_numpy()).max()), 0.001, a)
