"""Offline checks for the supplementary renter-share vs public-supply descriptive analysis.

Synthetic frames test the logic; one class checks the committed output against the
frozen Milestone 3 cohort so the supplementary numbers cannot drift from it.
"""
import json
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import renter_supply_descriptive as rs  # noqa: E402


def _frame():
    return pd.DataFrame({
        'zcta': ['80001', '80002', '80003', '80004', '80005', '80006'],
        'zip3': ['800'] * 6,
        'renter_share': [0.10, 0.20, 0.30, 0.40, 0.50, 0.60],
        'ports_per_1000_households': [0.0, 0.0, 1.0, 2.0, 3.0, 9.0],
        'households': [100, 200, 300, 400, 500, 600],
        'known_ports': [0, 0, 0.3, 0.8, 1.5, 5.4],
    })


class LogicTests(unittest.TestCase):
    def test_renter_heavy_uses_median_with_ties_going_to_heavy(self):
        out, med = rs.flag_groups(_frame())
        self.assertAlmostEqual(med, 0.35)
        self.assertEqual(out['renter_heavy'].tolist(), [False, False, False, True, True, True])
        df = _frame()
        df['renter_share'] = 0.3                      # all tied at the median
        out, med = rs.flag_groups(df)
        self.assertTrue(out['renter_heavy'].all())    # >= median, as in rank_need.equity_composition

    def test_zero_supply_flag_is_exact_zero_only(self):
        out, _ = rs.flag_groups(_frame())
        self.assertEqual(out['zero_supply'].tolist(), [True, True, False, False, False, False])

    def test_correlation_of_monotone_data(self):
        c = rs.correlations(_frame())
        self.assertEqual(c['n'], 6)
        self.assertGreater(c['spearman_rho'], 0.95)   # two tied zeros keep it just below 1.0
        self.assertGreater(c['pearson_r'], 0.7)

    def test_group_table_counts_and_zero_share(self):
        out, _ = rs.flag_groups(_frame())
        g = rs.group_table(out).set_index('group')
        self.assertEqual(g.loc['renter_heavy', 'n_zctas'], 3)
        self.assertEqual(g.loc['other', 'n_zctas'], 3)
        self.assertAlmostEqual(g.loc['other', 'zero_supply_share'], 2 / 3, places=3)
        self.assertEqual(g.loc['renter_heavy', 'zero_supply_n'], 0)

    def test_restricted_statistic_documents_missing_zero_and_non_colorado(self):
        clean = pd.DataFrame({
            'zcta': ['80001', '80002', '84024', '80003'],
            'renter_share': [0.1, 0.3, 0.5, 0.4],
            'ports_per_1000_households': [1.0, 3.0, 2.0, np.nan],   # NaN = no AFDC row, dropped like the M2 plot
        })
        r = rs.milestone2_restricted(clean)
        self.assertEqual(r['n_pairs'], 3)
        self.assertEqual(r['n_zero_supply_in_sample'], 0)
        self.assertEqual(r['non_colorado_codes'], ['84024'])
        self.assertEqual(r['colorado_prefix_only_n'], 2)

    def test_partial_spearman_removes_a_pure_confounder(self):
        rng = np.random.default_rng(0)
        z = rng.normal(size=400)                       # urbanicity
        df = pd.DataFrame({'renter_share': z + rng.normal(scale=.3, size=400),
                           'ports_per_1000_households': z + rng.normal(scale=.3, size=400),
                           'urban_share_2020': z})
        self.assertGreater(abs(rs.correlations(df)['spearman_rho']), 0.8)
        self.assertLess(abs(rs.partial_spearman(df, 'urban_share_2020')['partial_spearman']), 0.2)


class CommittedOutputTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.out = json.loads((ROOT / 'data' / 'processed' / 'renter_supply_descriptive.json').read_text())

    def test_sample_is_the_frozen_418_cohort(self):
        m = pd.read_csv(ROOT / 'data' / 'processed' / 'modeling_colorado.csv', dtype={'zcta': str})
        self.assertEqual(self.out['correlations_cohort']['n'], int((m['cluster_cohort'] == True).sum()))  # noqa: E712
        need = pd.read_csv(ROOT / 'data' / 'processed' / 'need_ranking.csv')
        self.assertEqual(self.out['correlations_cohort']['n'], len(need))

    def test_zero_supply_groups_partition_the_frozen_zero_supply_set(self):
        g = {r['group']: r for r in self.out['group_comparison']}
        self.assertEqual(g['renter_heavy']['n_zctas'] + g['other']['n_zctas'], 418)
        rep = json.loads((ROOT / 'data' / 'processed' / 'need_ranking_report.json').read_text())
        self.assertEqual(g['renter_heavy']['zero_supply_n'] + g['other']['zero_supply_n'],
                         rep['access_tie_audit']['n_zero_supply_codes'])

    def test_restricted_statistic_reproduces_the_milestone2_number(self):
        eda = json.loads((ROOT / 'data' / 'processed' / 'eda_metrics.json').read_text())['renter_vs_ports']
        r = self.out['milestone2_restricted_statistic_for_comparison']
        self.assertEqual((r['n_pairs'], r['pearson_r']), (eda['n'], eda['pearson_r']))
        self.assertEqual(r['n_zero_supply_in_sample'], 0)

    def test_claims_not_made_are_recorded(self):
        text = ' '.join(self.out['claims_not_made']).lower()
        for term in ('causal', 'home-charging', 'utilization'):
            self.assertIn(term, text)


if __name__ == '__main__':
    unittest.main()
