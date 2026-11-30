"""Offline tests for src/site_selection_road_access.py (synthetic graphs; no OSM download)."""
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
try:
    import scipy  # noqa: F401
    import site_selection_road_access as ra
except ImportError as exc:  # pragma: no cover
    raise unittest.SkipTest(f'road access deps missing: {exc}')


def line_graph(n=5, step=100.0, one_way=()):
    """Nodes 0..n-1 on a line; two-way edges except pairs listed in one_way (kept a->b only)."""
    xy = np.c_[np.arange(n) * step, np.zeros(n)]
    u, v = [], []
    for a in range(n - 1):
        u.append(a); v.append(a + 1)
        if (a, a + 1) not in one_way:
            u.append(a + 1); v.append(a)
    u, v = np.array(u), np.array(v)
    w = np.full(len(u), step)
    return xy, u, v, w


class MultiSourceTests(unittest.TestCase):
    def test_nearest_source_and_offset(self):
        xy, u, v, w = line_graph()
        d, k = ra.multi_source_nearest(5, u, v, w, np.array([0, 4]), np.array([0.0, 50.0]))
        np.testing.assert_allclose(d, [0, 100, 200, 150, 50], atol=1e-6)
        self.assertEqual(k.tolist(), [0, 0, 0, 1, 1])

    def test_direction_is_node_to_source(self):
        # Only 2 -> 3 exists between 2 and 3: node 3 cannot drive to station at 0, node 2 can reach 4.
        xy, u, v, w = line_graph(one_way={(2, 3)})
        d, k = ra.multi_source_nearest(5, u, v, w, np.array([0]), np.array([0.0]))
        self.assertTrue(np.isinf(d[3]) and np.isinf(d[4]))
        self.assertEqual(k[3], -1)
        d, k = ra.multi_source_nearest(5, u, v, w, np.array([4]), np.array([0.0]))
        np.testing.assert_allclose(d, [400, 300, 200, 100, 0], atol=1e-6)

    def test_parallel_edges_keep_minimum(self):
        u, v = np.array([0, 1, 0, 1]), np.array([1, 0, 1, 0])
        w = np.array([500.0, 500.0, 120.0, 120.0])
        d, _ = ra.multi_source_nearest(2, u, v, w, np.array([1]), np.array([0.0]))
        self.assertAlmostEqual(d[0], 120.0, places=5)

    def test_no_sources(self):
        xy, u, v, w = line_graph()
        d, k = ra.multi_source_nearest(5, u, v, w, np.array([], int), np.array([]))
        self.assertTrue(np.isinf(d).all() and (k == -1).all())


class NetworkAccessTests(unittest.TestCase):
    def test_snap_legs_and_station_ids(self):
        xy, u, v, w = line_graph()
        t = w / 10.0  # 10 m/s
        cells = np.array([[100.0, 30.0], [390.0, 0.0]])
        stations = np.array([[0.0, 40.0], [400.0, -10.0]])
        out = ra.network_access(xy, u, v, w, t, ['a', 'b'], cells, ['S0', 'S4'], stations)
        # cell a: 30 m snap + 100 m road + 40 m station snap
        self.assertAlmostEqual(out.loc[0, 'nearest_network_km'], 0.170, places=3)
        self.assertEqual(out.loc[0, 'nearest_network_station_id'], 'S0')
        self.assertEqual(out.loc[1, 'nearest_network_station_id'], 'S4')
        self.assertAlmostEqual(out.loc[0, 'nearest_drive_min'], 10 / 60, places=2)
        self.assertFalse(out['network_unreachable'].any())

    def test_network_never_shorter_than_straight_line(self):
        rng = np.random.default_rng(0)
        g = 12
        xs, ys = np.meshgrid(np.arange(g) * 100.0, np.arange(g) * 100.0)
        xy = np.c_[xs.ravel(), ys.ravel()]
        u, v = [], []
        for i in range(g):
            for j in range(g):
                a = i * g + j
                for b in ([a + 1] if j < g - 1 else []) + ([a + g] if i < g - 1 else []):
                    u += [a, b]; v += [b, a]
        u, v = np.array(u), np.array(v)
        w = np.hypot(*(xy[u] - xy[v]).T) * rng.uniform(1.0, 1.5, len(u))
        cells = rng.uniform(0, 1100, (200, 2))
        st = rng.uniform(0, 1100, (6, 2))
        out = ra.network_access(xy, u, v, w, w / 10, np.arange(200), cells, np.arange(6), st)
        straight = np.min(np.hypot(cells[:, None, 0] - st[None, :, 0], cells[:, None, 1] - st[None, :, 1]), axis=1)
        self.assertTrue((out['nearest_network_km'].to_numpy() * 1000 >= straight - 1.0).all())


class RerankTests(unittest.TestCase):
    def table(self):
        return pd.DataFrame({'h3_index': list('abcdef'), 'eligible': [True] * 5 + [False],
                             'demand_score': [0.0, 0.25, 0.5, 0.75, 1.0, np.nan],
                             'equity_score': [0.5] * 5 + [np.nan]})

    def test_only_access_changes_and_ineligible_ignored(self):
        t = self.table()
        acc = pd.Series([5.0, 4.0, 3.0, 2.0, 1.0, np.nan], index=t.index)
        r = ra.rerank(t, acc, {'demand': 0.4, 'access': 0.35, 'equity': 0.25})
        self.assertEqual(len(r), 5)
        self.assertEqual(sorted(r['screening_rank'].tolist()), [1, 2, 3, 4, 5])
        np.testing.assert_allclose(r['access_score'], [1, .75, .5, .25, 0])

    def test_missing_access_for_eligible_cell_raises(self):
        t = self.table()
        with self.assertRaises(ValueError):
            ra.rerank(t, pd.Series([1, 2, np.nan, 4, 5, 6.0], index=t.index), {'demand': .4, 'access': .35, 'equity': .25})

    def test_compare_identical_ranks(self):
        r = pd.Series([1, 2, 3, 4, 5], index=list('abcde'))
        c = ra.compare_ranks(r, r, top_n=2)
        self.assertEqual((c['spearman'], c['top2_overlap'], c['top10pct_overlap_share'], c['max_abs_rank_change']),
                         (1.0, 2, 1.0, 0))


if __name__ == '__main__':
    unittest.main()
