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


# --------------------------------------------------------------------------
# County study areas + Preliminary H3 Screening Rank
# --------------------------------------------------------------------------
import tempfile  # noqa: E402

from shapely.geometry import MultiPolygon  # noqa: E402

import site_selection_rank as sr  # noqa: E402

COUNTY_ZIP = sg.RAW_GEO / 'tl_2020_us_county.zip'


def write_munis(features):
    """Write a tiny DOLA-like GeoJSON (city code + first_city) to a temp file."""
    d = tempfile.mkdtemp()
    p = Path(d) / 'munis.geojson'
    gpd.GeoDataFrame({'city': [f[0] for f in features], 'first_city': [f[1] for f in features]},
                     geometry=[f[2] for f in features], crs=4326).to_file(p, driver='GeoJSON')
    return p


def screening_cfg(**kw):
    base = sg.load_study_config()['screening']
    return {**base, **kw}


def synthetic_cells(n=6, **cols):
    df = pd.DataFrame({'h3_index': [f'89268cc2{i:03d}ffff'[:15] for i in range(n)],
                       'catchment_occupied_units': np.linspace(150, 900, n), 'nearest_any_km': np.linspace(0.2, 3, n),
                       'water_share': 0.0, 'share_in_county': 1.0, 'median_income': np.linspace(120000, 50000, n),
                       'renter_share': np.linspace(0.1, 0.7, n), 'renter_cost_burden_share': np.linspace(0.3, 0.6, n)})
    for k, v in cols.items():
        df[k] = v
    return df


class StudyConfigTests(unittest.TestCase):
    def test_repo_config_is_valid(self):
        cfg = sg.load_study_config()
        self.assertEqual({k: v['county_geoid'] for k, v in cfg['study_areas'].items()},
                         {'boulder_county': '08013', 'denver_county': '08031'})
        self.assertEqual(cfg['comparison_zctas'], {'80835': 'rural_comparison', '80840': 'special_use_qa'})
        self.assertEqual(cfg['screening']['weights'], {'demand': 0.40, 'access': 0.35, 'equity': 0.25})
        self.assertIn('TIGER/Line 2020', cfg['county_boundaries']['vintage'])

    def test_invalid_configs_rejected(self):
        base = json.loads(sg.STUDY_CONFIG_PATH.read_text())
        bad = [{'study_areas': {'x': {'label': 'x', 'county_geoid': '8013', 'web_slug': 'x'}}},
               {'study_areas': {'a': {'label': 'a', 'county_geoid': '08013', 'web_slug': 'a'},
                                'b': {'label': 'b', 'county_geoid': '08013', 'web_slug': 'b'}}},
               {'study_areas': {'x': {'label': 'x', 'county_geoid': '08013', 'web_slug': 'Bad Slug'}}},
               {'comparison_zctas': {'80835': 'candidate'}},
               {'screening': {**base['screening'], 'weights': {'demand': 0.5, 'access': 0.35, 'equity': 0.25}}},
               {'screening': {**base['screening'], 'weights': {'demand': 0.65, 'access': 0.35}}},
               {'screening': {**base['screening'], 'max_water_share': 1.5}}]
        for patch in bad:
            with tempfile.TemporaryDirectory() as d:
                q = Path(d) / 'c.json'
                q.write_text(json.dumps({**base, **patch}))
                with self.assertRaises(ValueError, msg=str(patch)[:80]):
                    sg.load_study_config(q)


class MunicipalContextTests(unittest.TestCase):
    def test_nested_shell_enclave_is_excluded_not_absorbed(self):
        city, enclave = box(-105.0, 40.0, -104.9, 40.1), box(-104.97, 40.03, -104.93, 40.07)
        nested = MultiPolygon([city, enclave])            # DOLA-style nested shells
        self.assertFalse(nested.is_valid)
        munis, repaired = sg.load_municipalities(write_munis([('20000', 'Denver', nested)]))
        self.assertEqual(repaired, ['20000'])
        g = munis.geometry.iloc[0]
        self.assertTrue(g.is_valid)
        self.assertFalse(g.contains(Point(-104.95, 40.05)))
        self.assertTrue(g.contains(Point(-104.99, 40.01)))

    def test_duplicate_names_reported_and_codes_must_be_unique(self):
        munis, _ = sg.load_municipalities(write_munis([('03782', 'Hudson', box(-104.7, 40.0, -104.69, 40.01)),
                                                       ('37820', 'Hudson', box(-104.66, 40.0, -104.6, 40.05))]))
        self.assertEqual(sg.duplicate_municipal_names(munis), {'Hudson': ['03782', '37820']})
        with self.assertRaisesRegex(ValueError, 'Duplicate municipal place codes'):
            sg.load_municipalities(write_munis([('07850', 'Boulder', box(0, 0, 1, 1)),
                                                ('07850', 'Boulder', box(2, 0, 3, 1))]))

    def test_municipal_composition_sums_to_one_with_unincorporated(self):
        z = squares()
        town = gpd.GeoDataFrame({'municipality': ['Town']}, geometry=[box(X0, Y0, X0 + 4500, Y0 + 3000)], crs=26913)
        comp = sg.municipal_composition(z, 'zcta', town, 'EPSG:5070')
        self.assertTrue(np.allclose(comp.groupby('zcta')['share'].sum().to_numpy(), 1.0, atol=1e-6))
        b = comp[comp['zcta'] == '80002'].set_index('municipality')['share']
        self.assertAlmostEqual(b['Town'], 0.5, places=3)


class CountyGeometryTests(unittest.TestCase):
    """Synthetic counties: A (with a hole and a detached part) and its neighbour B."""

    def setUp(self):
        a_main = box(X0, Y0, X0 + 6000, Y0 + 6000).difference(box(X0 + 2000, Y0 + 2000, X0 + 4000, Y0 + 4000))
        a = MultiPolygon([a_main, box(X0 + 8000, Y0, X0 + 9000, Y0 + 1000)])
        b = box(X0 + 6000, Y0 + 1500, X0 + 12000, Y0 + 6000)
        self.a4 = gpd.GeoSeries([a], crs=26913).to_crs(4326).iloc[0]
        self.b4 = gpd.GeoSeries([b], crs=26913).to_crs(4326).iloc[0]
        self.hole4 = gpd.GeoSeries([box(X0 + 2000, Y0 + 2000, X0 + 4000, Y0 + 4000)], crs=26913).to_crs(4326).iloc[0]

    def test_holes_and_parts_preserved_and_cells_respect_them(self):
        self.assertEqual(self.a4.geom_type, 'MultiPolygon')
        self.assertEqual(sum(len(p.interiors) for p in self.a4.geoms), 1)
        cells = sg.build_area_cells(self.a4, 'a', 9)
        self.assertFalse(cells['h3_index'].duplicated().any())
        pts = [Point(x, y) for x, y in zip(cells['center_lon'], cells['center_lat'])]
        self.assertTrue(all(self.a4.covers(p) for p in pts))
        self.assertFalse(any(self.hole4.contains(p) for p in pts))
        detached = gpd.GeoSeries([box(X0 + 8000, Y0, X0 + 9000, Y0 + 1000)], crs=26913).to_crs(4326).iloc[0]
        self.assertTrue(any(detached.contains(p) for p in pts))

    def test_adjacent_counties_never_share_a_cell(self):
        ca, cb = sg.build_area_cells(self.a4, 'a', 9), sg.build_area_cells(self.b4, 'b', 9)
        self.assertEqual(set(ca['h3_index']) & set(cb['h3_index']), set())
        touching = set(sg.h3_cells_for_polygon(self.a4, 9, 'overlap'))
        self.assertTrue(touching & set(cb['h3_index']))   # edge cells exist but belong to B

    def test_boundary_cell_accounting_closes(self):
        import site_selection_study_areas as ssa
        cells = sg.build_area_cells(self.a4, 'a', 9)
        bc = ssa.boundary_cells(self.a4, cells, 9, 'EPSG:5070')
        self.assertTrue(set(bc['role']) <= {'county_cell_partly_outside', 'neighbour_cell_partly_inside'})
        self.assertTrue(bc['share_in_county'].between(0, 1, inclusive='neither').all())
        cov = sg.zcta_cell_coverage(self.a4, cells.geometry)
        nb = bc.loc[bc['role'] == 'neighbour_cell_partly_inside', 'area_inside_county_m2'].sum() / 1e6
        self.assertAlmostEqual(cov['zcta_area_not_covered_km2'], nb, delta=0.002)

    def test_water_share(self):
        cells = sg.build_area_cells(self.a4, 'a', 9)
        water = gpd.GeoDataFrame(geometry=[box(X0, Y0, X0 + 6000, Y0 + 6000)], crs=26913)
        w = sg.water_share(cells, water, 'EPSG:5070')
        self.assertTrue(w.between(0, 1).all())
        self.assertGreater((w > 0.99).sum(), 10)
        self.assertTrue((sg.water_share(cells, water.iloc[0:0], 'EPSG:5070') == 0).all())


@unittest.skipUnless(COUNTY_ZIP.exists(), 'TIGER/Line 2020 county file not downloaded')
class OfficialCountyTests(unittest.TestCase):
    def test_boulder_and_denver_counties(self):
        b = sg.load_county(COUNTY_ZIP, '08013')
        d = sg.load_county(COUNTY_ZIP, '08031')
        self.assertEqual((b['namelsad'].iloc[0], d['namelsad'].iloc[0]), ('Boulder County', 'Denver County'))
        self.assertEqual(b.crs.to_epsg(), 4269)
        for g, (aland, awater) in ((b, (1881324131, 36486613)), (d, (396463432, 4275563))):
            area = gpd.GeoSeries([g.geometry.iloc[0]], crs=g.crs).to_crs(5070).area.iloc[0]
            self.assertAlmostEqual(area / (aland + awater), 1.0, delta=0.002)
        dg = d.geometry.iloc[0]
        self.assertEqual(sum(len(p.interiors) for p in dg.geoms), 10)   # Glendale, Holly Hills, ... kept as holes
        with self.assertRaisesRegex(ValueError, 'matched 0'):
            sg.load_county(COUNTY_ZIP, '08999')
        with self.assertRaisesRegex(ValueError, 'five digits'):
            sg.load_county(COUNTY_ZIP, '8013')


class CatchmentTests(unittest.TestCase):
    def test_radius_sum_counts_blocks_whole_and_once(self):
        cells = np.array([[0.0, 0.0], [500.0, 0.0]])
        blocks = np.array([[0.0, 100.0], [700.0, 0.0], [1500.0, 0.0], [-799.0, 0.0]])
        units = np.array([10.0, 20.0, 40.0, 5.0])
        u, n, idx = sr.catchment_sums(cells, blocks, units, 800)
        # cell 0 reaches blocks at 100, 700, 799 m (10 + 20 + 5); cell 1 reaches 510 and 200 m (10 + 20).
        self.assertEqual(u.tolist(), [35.0, 30.0])
        self.assertEqual(n.tolist(), [3, 2])
        uni = sr.union_units(idx, units)
        self.assertEqual(uni['occupied_units'], 35)     # shared blocks counted once, not 35 + 30
        self.assertEqual(uni['sum_of_cell_catchments_not_a_total'], 65)
        self.assertEqual(sr.union_units(idx, units, mask=[False, True])['occupied_units'], 30)

    def test_blocks_outside_county_count_toward_catchment(self):
        # The second block lies past the county line but within 800 m: it is nearby demand.
        u, _, _ = sr.catchment_sums(np.array([[0.0, 0.0]]), np.array([[0.0, 300.0], [0.0, 700.0]]),
                                    np.array([100.0, 50.0]), 800)
        self.assertEqual(u[0], 150.0)

    def test_empty_blocks(self):
        u, n, idx = sr.catchment_sums(np.array([[0.0, 0.0]]), np.empty((0, 2)), np.empty(0), 800)
        self.assertEqual((u[0], n[0]), (0.0, 0))


class ScreeningRankTests(unittest.TestCase):
    def test_pct_rank_rule(self):
        self.assertEqual(sr.pct_rank(pd.Series([3, 1, 2])).tolist(), [1.0, 0.0, 0.5])
        self.assertEqual(sr.pct_rank(pd.Series([5, 5, 5])).tolist(), [0.5, 0.5, 0.5])
        out = sr.pct_rank(pd.Series([1, np.nan, 3]))
        self.assertTrue(np.isnan(out[1]))
        self.assertEqual((out[0], out[2]), (0.0, 1.0))

    def test_priority_groups_are_equal_rank_bands(self):
        g = sr.priority_group(pd.Series([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]), 10)
        self.assertEqual(g.tolist(), [1, 1, 2, 2, 3, 3, 4, 4, 5, 5])
        g = sr.priority_group(pd.Series([1, np.nan, 7], index=[4, 5, 6]), 7)
        self.assertEqual(g.index.tolist(), [4, 5, 6])          # aligned to the input index
        self.assertTrue(pd.isna(g[5]))                        # unranked stays unranked
        self.assertEqual((int(g[4]), int(g[6])), (1, 5))
        for n in (1, 7, 2437, 2664):
            b = sr.priority_group_bands(n)
            self.assertEqual(sum(x['n_cells'] for x in b), n)
            self.assertEqual(b[0]['rank_min'], 1)
            self.assertEqual(b[-1]['rank_max'], n)
            for lo, hi in zip(b, b[1:]):
                self.assertEqual(hi['rank_min'], lo['rank_max'] + 1)
        # Same classes as the county map legend: ranks floor((k-1)n/5)+1 .. floor(kn/5).
        self.assertEqual([(x['rank_min'], x['rank_max']) for x in sr.priority_group_bands(2664)],
                         [(int((k - 1) * 2664 / 5) + 1, int(k * 2664 / 5)) for k in range(1, 6)])

    def test_eligibility_rules_and_order(self):
        df = synthetic_cells(5, catchment_occupied_units=[50, 500, 500, 500, 99.9],
                             water_share=[0.0, 0.9, 0.0, 0.0, 0.0], share_in_county=[1, 1, 0.3, 1, 1])
        elig, reason = sr.eligibility(df, 100, 0.5, 0.5)
        self.assertEqual(elig.tolist(), [False, False, False, True, False])
        self.assertEqual(reason.tolist()[:3] + [reason.tolist()[4]],
                         ['low_residential_catchment', 'mostly_water', 'mostly_outside_county',
                          'low_residential_catchment'])

    def test_remote_low_demand_cell_cannot_rank(self):
        df = synthetic_cells(6)
        remote = df.iloc[[0]].assign(h3_index='8926aa4d2ffffff', catchment_occupied_units=12, nearest_any_km=25.0,
                                     median_income=30000, renter_share=0.9)
        out = sr.screen(pd.concat([df, remote], ignore_index=True), screening_cfg())
        row = out[out['h3_index'] == '8926aa4d2ffffff'].iloc[0]
        self.assertFalse(row['eligible'])
        self.assertTrue(pd.isna(row['screening_rank']))
        self.assertEqual(int(out['n_ranked'].iloc[0]), 6)

    def test_ranks_contiguous_and_denominator_is_eligible_only(self):
        df = synthetic_cells(8, catchment_occupied_units=[10, 150, 300, 450, 600, 750, 20, 900])
        out = sr.screen(df, screening_cfg())
        r = out.loc[out['eligible'], 'screening_rank'].astype(int)
        self.assertEqual(sorted(r), list(range(1, 7)))
        self.assertTrue(out.loc[~out['eligible'], 'screening_rank'].isna().all())
        e = out[out['eligible']]
        self.assertEqual((e['demand_score'].min(), e['demand_score'].max()), (0.0, 1.0))
        expect = 0.40 * e['demand_score'] + 0.35 * e['access_score'] + 0.25 * e['equity_score']
        self.assertTrue(np.allclose(e['screening_score'], expect))
        self.assertTrue((e.sort_values('screening_rank')['screening_score'].diff().dropna() <= 1e-12).all())

    def test_rank_is_independent_per_county(self):
        a = synthetic_cells(6)
        b = synthetic_cells(6).assign(h3_index=lambda d: d['h3_index'].str.replace('cc2', 'aa4'),
                                      catchment_occupied_units=lambda d: d['catchment_occupied_units'] * 10)
        ra = sr.screen(a, screening_cfg())
        rb = sr.screen(b, screening_cfg())
        both = sr.screen(pd.concat([a, b], ignore_index=True), screening_cfg())
        self.assertEqual(ra['screening_rank'].tolist(), rb['screening_rank'].tolist())   # scale-free percentiles
        self.assertNotEqual(sorted(both['screening_rank'].astype(int)), sorted(ra['screening_rank'].astype(int)))
        self.assertEqual(ra['screening_rank'].max(), 6)

    def test_deterministic_with_tie_break(self):
        df = synthetic_cells(4, catchment_occupied_units=500, nearest_any_km=1.0, median_income=70000,
                             renter_share=0.4, renter_cost_burden_share=0.5)
        df['h3_index'] = ['89268cc2003ffff', '89268cc2001ffff', '89268cc2004ffff', '89268cc2002ffff']
        r1 = sr.screen(df, screening_cfg())
        r2 = sr.screen(df.sample(frac=1, random_state=1), screening_cfg()).loc[df.index]
        pd.testing.assert_frame_equal(r1, r2)
        self.assertEqual(r1.sort_values('screening_rank')['h3_index'].tolist(), sorted(df['h3_index']))

    def test_equity_missing_data_rule(self):
        df = synthetic_cells(4)
        df.loc[0, ['median_income', 'renter_share', 'renter_cost_burden_share']] = np.nan
        df.loc[1, 'renter_cost_burden_share'] = np.nan
        out = sr.screen(df, screening_cfg())
        self.assertEqual(out['equity_indicators_available'].tolist(), [0, 2, 3, 3])
        self.assertTrue(out.loc[0, 'equity_imputed'])
        self.assertEqual(out.loc[0, 'equity_score'], 0.5)
        self.assertFalse(out.loc[1, 'equity_imputed'])
        self.assertTrue(0 <= out.loc[1, 'equity_score'] <= 1)

    def test_equity_directions(self):
        df = synthetic_cells(5)   # income falls, renter and burden rise down the rows -> equity rises
        out = sr.screen(df, screening_cfg())
        self.assertTrue(out['equity_score'].is_monotonic_increasing)
        self.assertEqual(out['equity_score'].iloc[-1], 1.0)

    def test_weights_validated(self):
        for w in ({'demand': 0.5, 'access': 0.5}, {'demand': 0.6, 'access': 0.6, 'equity': -0.2},
                  {'demand': 0.4, 'access': 0.4, 'equity': 0.4}):
            with self.assertRaises(ValueError):
                sr.validate_weights(w)

    def test_m3_tier_is_not_a_score_input(self):
        df = synthetic_cells(6)
        r1 = sr.screen(df.assign(m3_tier_context=1), screening_cfg())
        r2 = sr.screen(df.assign(m3_tier_context=[5, 4, 3, 2, 1, 1]), screening_cfg())
        self.assertEqual(r1['screening_rank'].tolist(), r2['screening_rank'].tolist())

    def test_weight_sensitivity(self):
        out = sr.screen(synthetic_cells(30, nearest_any_km=np.random.RandomState(0).rand(30)), screening_cfg())
        comp = out[['demand_score', 'access_score', 'equity_score']].rename(columns=lambda c: c[:-6])
        sens, rng, k10 = sr.weight_sensitivity(comp, out['h3_index'], screening_cfg()['weights'],
                                               screening_cfg()['sensitivity_weights'], 5)
        self.assertEqual(len(sens), len(screening_cfg()['sensitivity_weights']))
        self.assertTrue(sens['spearman_vs_base'].between(-1, 1).all())
        self.assertTrue((rng['rank_min_across_weights'] <= out['screening_rank'].astype(int)).all())
        self.assertTrue((rng['rank_max_across_weights'] >= out['screening_rank'].astype(int)).all())
        self.assertEqual(k10, 3)


COUNTY_OUT = {a: OUT / a for a in ('boulder_county', 'denver_county')}
WEB = ROOT / 'site-selection' / 'data'


@unittest.skipUnless(all((p / 'coverage_report_r9.json').exists() for p in COUNTY_OUT.values()),
                     'county outputs not generated')
class CountyOutputTests(unittest.TestCase):
    def load(self, a):
        rep = json.loads((COUNTY_OUT[a] / 'coverage_report_r9.json').read_text())
        t = pd.read_csv(COUNTY_OUT[a] / 'h3_screening_r9.csv', dtype={'assigned_zcta': str})
        return rep, t

    def test_boundary_alignment_and_cell_uniqueness(self):
        seen = set()
        for a in COUNTY_OUT:
            rep, t = self.load(a)
            al = rep['boundary']['block_alignment']
            self.assertLess(al['symmetric_difference_km2'], 0.01)
            self.assertFalse(rep['boundary']['simplified'])
            parts = rep['boundary']['largest_parts_km2']   # projected (km2), not source-CRS degrees
            self.assertEqual(len(parts), min(rep['boundary']['polygon_parts'], 6))
            self.assertGreater(parts[0], 0.9 * rep['boundary']['area_km2_epsg5070'])
            self.assertLessEqual(sum(parts), rep['boundary']['area_km2_epsg5070'] + 0.01)
            self.assertFalse(t['h3_index'].duplicated().any())
            self.assertTrue(all(h3.get_resolution(c) == 9 for c in t['h3_index']))
            self.assertEqual(rep['h3']['centres_outside_county'], 0)
            self.assertFalse(seen & set(t['h3_index']))
            seen |= set(t['h3_index'])
            self.assertTrue(t['share_in_county'].between(0, 1).all())

    def test_ranks_contiguous_within_each_county(self):
        for a in COUNTY_OUT:
            rep, t = self.load(a)
            e = t[t['eligible']]
            self.assertEqual(sorted(e['screening_rank'].astype(int)), list(range(1, len(e) + 1)))
            self.assertTrue((t['n_ranked'] == len(e)).all())
            self.assertTrue(t.loc[~t['eligible'], 'screening_rank'].isna().all())
            self.assertTrue(e['catchment_occupied_units'].ge(rep['screening']['min_catchment_occupied_units']).all())
            for c in ('demand_score', 'access_score', 'equity_score'):
                self.assertTrue(e[c].between(0, 1).all(), c)
            for c in ('demand_score', 'access_score'):   # single-indicator percentiles span the full range
                self.assertGreater(e[c].max() - e[c].min(), 0.99, c)
            exp = 0.40 * e['demand_score'] + 0.35 * e['access_score'] + 0.25 * e['equity_score']
            self.assertLess(float((exp - e['screening_score']).abs().max()), 2e-6)
            self.assertTrue((t['screening_label'] == 'Preliminary H3 Screening Rank').all())
            self.assertFalse({c.lower() for c in t.columns} & set(sg.FORBIDDEN_CELL_COLUMNS))
            # Priority group is a display of the rank (quintile bands), never a different ordering.
            self.assertTrue(t.loc[~t['eligible'], 'priority_group'].isna().all())
            g = e.sort_values('screening_rank')['priority_group'].astype(int)
            self.assertTrue(g.is_monotonic_increasing)
            self.assertEqual(g.tolist(), sr.priority_group(e.sort_values('screening_rank')['screening_rank'],
                                                           len(e)).astype(int).tolist())
            self.assertEqual(rep['screening']['priority_groups'], sr.priority_group_bands(len(e)))
            # Weight-sensitivity count: base + alternatives; base top 10% always counts at least once.
            n_sets = rep['screening']['weight_sets_tested']
            self.assertEqual(n_sets, 8)
            self.assertTrue(e['scenarios_in_top10pct'].between(0, n_sets).all())
            top = e[e['screening_rank'] <= rep['screening']['top10pct_size']]
            self.assertTrue((top['scenarios_in_top10pct'] >= 1).all())
            self.assertEqual(int((e['scenarios_in_top10pct'] == n_sets).sum()),
                             rep['screening']['top10pct_stable_under_all_weights'])

    def test_rank_differs_from_frozen_tier(self):
        _, t = self.load('denver_county')
        e = t[t['eligible'] & t['m3_tier_context'].notna()]
        # Cells in the same frozen tier span very different H3 ranks: the tier is context, not copied.
        spread = e.groupby('m3_tier_context')['screening_rank'].agg(['min', 'max'])
        self.assertTrue(((spread['max'] - spread['min']) > 500).all())

    def test_catchment_totals_not_double_counted(self):
        for a in COUNTY_OUT:
            rep, t = self.load(a)
            ct = rep['county_totals']
            u = ct['eligible_catchment_union']
            self.assertLessEqual(u['occupied_units_in_county'], ct['occupied_units_in_county_2020'])
            self.assertEqual(u['occupied_units'], u['occupied_units_in_county'] + u['occupied_units_outside_county'])
            self.assertGreater(ct['sum_of_eligible_cell_catchments_not_a_total'], u['occupied_units'])

    def test_stations_include_neighbours_and_real_coordinates(self):
        from pyproj import Geod
        g = Geod(ellps='WGS84')
        for a in COUNTY_OUT:
            rep, t = self.load(a)
            st = gpd.read_file(COUNTY_OUT[a] / 'public_stations_r9.geojson').set_index('station_id')
            self.assertGreater((~st['inside_county']).sum(), 0)
            e = t[t['eligible']].iloc[::40]
            self.assertTrue(e['nearest_any_station_id'].astype(str).isin(st.index).all())
            _, _, d = g.inv(e['center_lon'].to_numpy(), e['center_lat'].to_numpy(),
                            st.loc[e['nearest_any_station_id'].astype(str), 'longitude'].to_numpy(),
                            st.loc[e['nearest_any_station_id'].astype(str), 'latitude'].to_numpy())
            self.assertLess(float(np.abs(d / 1000 - e['nearest_any_km'].to_numpy()).max()), 0.001)
            self.assertGreater(rep['stations']['eligible_cells_nearest_station_outside_county'], 0)

    def test_frozen_inputs_and_comparisons(self):
        for a in COUNTY_OUT:
            rep, _ = self.load(a)
            self.assertEqual(rep['shared']['frozen_inputs_unchanged']['data/processed/need_ranking.csv'],
                             FROZEN_NEED_RANKING_SHA256)
            self.assertIs(rep['shared']['comparison_matches_pilot_summary'], True)
            self.assertEqual({c['zcta'] for c in rep['comparison']}, {'80835', '80840'})

    def test_web_assets_match_tables(self):
        for a, slug in (('boulder_county', 'boulder'), ('denver_county', 'denver')):
            _, t = self.load(a)
            j = json.loads((WEB / f'{slug}_r9.json').read_text())
            e = t[t['eligible']].sort_values('screening_rank')
            self.assertEqual(j['cells']['h3'], e['h3_index'].tolist())
            self.assertEqual(j['cells']['rank'], e['screening_rank'].astype(int).tolist())
            self.assertEqual(j['meta']['n_ranked'], len(e))
            self.assertEqual(j['meta']['label'], 'Preliminary H3 Screening Rank')
            self.assertEqual(j['cells']['group'], e['priority_group'].astype(int).tolist())
            self.assertEqual(j['cells']['t10'], e['scenarios_in_top10pct'].astype(int).tolist())
            self.assertEqual(j['meta']['weight_sets_tested'], len(j['meta']['weight_sensitivity']) + 1)
            self.assertEqual(len(j['meta']['priority_groups']), 5)
            inel = set()
            for grp in j['ineligible']:
                inel |= set(h3.uncompact_cells(grp['cells'], 9))
            self.assertEqual(inel, set(t.loc[~t['eligible'], 'h3_index']))
            self.assertTrue(any(not x for x in j['stations']['inside']))


class WebPageTests(unittest.TestCase):
    def test_page_wiring(self):
        html = (ROOT / 'site-selection.html').read_text()
        for needle in ('id="ss-county"', 'id="ss-map"', 'id="ss-table"', 'id="ss-search"', 'id="ss-loading"',
                       'site-selection/site-selection.js', 'integrity="sha384-', 'Preliminary H3 Screening Rank',
                       'not a confirmed or buildable site'.replace('a confirmed', 'a confirmed')):
            self.assertIn(needle, html)
        js = (ROOT / 'site-selection' / 'site-selection.js').read_text()
        self.assertIn('site-selection/data/${slug}_r${RES}.json', js)   # one county file per selection
        self.assertNotIn('denver_r9.json', js)
        self.assertNotIn('boulder_r9.json', js)
        # Default view is the broad priority group; exact rank lives in the cell details.
        self.assertIn('<option value="group" selected>', html)
        self.assertIn('theme: "group"', js)
        self.assertIn('Exact Preliminary H3 Screening Rank', js)
        # Sensitivity indicator is labelled as such, never as a probability of correctness.
        self.assertIn('not a probability of correctness', js)
        import re
        for text in (js, html):
            for m in re.finditer('probabilit', text.lower()):
                self.assertIn('not', text.lower()[max(0, m.start() - 12):m.start()], text[m.start() - 40:m.end() + 20])
        # Equity source and catchment overlap are explained in the detail panel.
        self.assertIn('Equity is ZCTA-level, not hexagon-level', js)
        self.assertIn('not measured separately for each hexagon', js)
        self.assertIn('Catchments overlap', js)
        self.assertIn('same geographic opportunity', js)

    def test_shared_global_navigation(self):
        import re
        index = (ROOT / 'index.html').read_text()
        site = (ROOT / 'site-selection.html').read_text()

        def primary_nav(html):
            m = re.search(r'<nav class="nav-links" id="primary-nav"[^>]*>(.*?)</nav>', html, re.S)
            self.assertIsNotNone(m, 'primary nav not found')
            return re.findall(r'<a href="([^"]+)"[^>]*>(.*?)</a>', m.group(1), re.S)

        GLOBAL = [('index.html#top', 'Overview'), ('index.html#questions', 'Research'),
                  ('index.html#data', 'Data'), ('index.html#models', 'Models &amp; Results'),
                  ('site-selection.html', 'Site Selection'), ('index.html#about', 'About')]
        # Both pages carry the identical global nav, in the same order.
        self.assertEqual(primary_nav(index), GLOBAL)
        self.assertEqual(primary_nav(site), GLOBAL)

        # Every cross-page anchor target actually exists on index.html.
        ids = set(re.findall(r'id="([^"]+)"', index))
        for href, _ in GLOBAL:
            if '#' in href:
                self.assertIn(href.split('#', 1)[1], ids, href)

        # Brand links to the homepage on both pages.
        for html in (index, site):
            self.assertRegex(html, r'<a class="brand" href="index\.html">')

        # Exactly one active global link per page, matching the page.
        self.assertEqual(index.count('aria-current="page"'), 1)
        self.assertEqual(site.count('aria-current="page"'), 1)
        self.assertRegex(index, r'<a href="index\.html#top" aria-current="page">Overview</a>')
        self.assertRegex(site, r'<a href="site-selection\.html" aria-current="page">Site Selection</a>')

        # The four prior sections stay reachable under an About secondary nav on index.html.
        about = re.search(r'<nav class="subnav" aria-label="About this project">(.*?)</nav>', index, re.S).group(1)
        for frag in ('#background', '#proposal', '#team', '#repo'):
            self.assertIn(f'href="{frag}"', about)
        self.assertIn('id="about"', index)

        # Site-selection keeps its page-specific links in a secondary nav, not the global header.
        sub = re.search(r'<nav class="subnav" aria-label="On this page">(.*?)</nav>', site, re.S).group(1)
        for href in ('#ss-explorer', '#ss-method', '#ss-limits'):
            self.assertIn(f'href="{href}"', sub)
        for sid in ('ss-explorer', 'ss-method', 'ss-limits'):
            self.assertIn(f'id="{sid}"', site)
        self.assertNotIn('Methodology', primary_nav(site)[0][1])   # page links are not in the global nav

        # Accessible collapsible menu wiring on both pages.
        for html in (index, site):
            self.assertIn('aria-controls="primary-nav"', html)
            self.assertIn('class="menu-toggle"', html)
        shared_js = (ROOT / 'script.js').read_text()
        self.assertIn('aria-expanded', shared_js)
        self.assertIn('Escape', shared_js)

    def test_scroll_targets_clear_the_sticky_header(self):
        import re
        css = (ROOT / 'site-selection' / 'site-selection.css').read_text()
        styles = (ROOT / 'styles.css').read_text()
        header_h = int(re.search(r'\.nav-wrap\s*\{[^}]*min-height:\s*(\d+)px', styles).group(1))
        pad = int(re.search(r'html\s*\{\s*scroll-padding-top:\s*(\d+)px', css).group(1))
        self.assertGreater(pad, header_h + 8)               # header height plus a visible gap
        self.assertIn('position: sticky', re.search(r'\.site-header\s*\{[^}]*\}', styles).group(0))
        # A per-element scroll-margin would stack on the page-level padding.
        self.assertNotIn('scroll-margin-top', css)
        html = (ROOT / 'site-selection.html').read_text()
        self.assertIn('id="ss-panel" aria-live="polite" tabindex="-1"', html)   # focus target for the jump control
        js = (ROOT / 'site-selection' / 'site-selection.js').read_text()
        self.assertIn('Details ↓', js)
        self.assertIn('data-action="back-to-map"', js)
        # The jump and back controls exist only in the single-column (stacked) layout.
        media = css.split('@media (max-width: 980px)')[1].split('@media')[0]
        self.assertIn('.ss-jump', media)
        self.assertRegex(css, r'\.ss-jump, \.ss-backmap \{ display: none;')

    def test_station_markers_scale_with_zoom(self):
        import re
        js = (ROOT / 'site-selection' / 'site-selection.js').read_text()
        self.assertIn('map.on("zoomend", restyleStations)', js)
        body = js.split('function stationStyle')[1].split('function restyleStations')[0]
        m = re.search(r'\(dc \? \[([\d., ]+)\] : \[([\d., ]+)\]\)\[k\]', body)
        self.assertIsNotNone(m, 'radius tables not found in stationStyle')
        for table in m.groups():                           # DC fast radii, then Level 2 radii (smallest zoom first)
            radii = [float(x) for x in table.split(',')]
            self.assertEqual(len(radii), 5)
            self.assertEqual(radii, sorted(radii))         # never shrinks as the user zooms in
            self.assertLess(radii[0], radii[-1] / 1.5)     # clearly smaller at county-wide zoom
        # Every station stays on the map: sizing only, no clustering or hiding by zoom.
        self.assertNotIn('MarkerCluster', js)
        self.assertNotIn('removeLayer(m)', js)


if __name__ == '__main__':
    unittest.main()
