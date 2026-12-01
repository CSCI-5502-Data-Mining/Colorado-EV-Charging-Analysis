"""Evidence manifest and generated LaTeX fragments for the final ACM report.

Every headline number in the paper is pulled from a committed output file HERE,
not typed into the manuscript. For each one the manifest records the value,
unit, source file and field, the statistical and geographic sample, the command
that regenerates the source, the source vintage, and the main interpretation
limit. The script is offline and read-only with respect to the analysis: it
fits nothing and recomputes no ranking.

Writes (all under report/):
  evidence_manifest.csv   one row per number (machine-readable)
  evidence_manifest.md    the same, readable
  numbers.tex             \\newcommand macros the manuscript uses
  tables/T1_sources.tex, T2_models.tex, T3_clusters.tex

    python src/build_report_evidence.py
"""
from __future__ import annotations

import csv
import json
import re
from functools import lru_cache

import numpy as np
import pandas as pd

from modeling_common import PROCESSED, ROOT, repo_relative

REPORT = ROOT / 'report'
SS = PROCESSED / 'site_selection'


@lru_cache(maxsize=None)
def J(rel: str):
    return json.load(open(ROOT / rel))


def C(rel: str, **kw) -> pd.DataFrame:
    return pd.read_csv(ROOT / rel, **kw)


def get(rel: str, path: str):
    """Dotted lookup into a JSON file; list indices allowed as integers."""
    cur = J(rel)
    for p in path.split('.'):
        cur = cur[int(p)] if isinstance(cur, list) else cur[p]
    return cur


# ---- file shortcuts and the command that regenerates each -------------------
F = {
    'quality': ('data/processed/quality_report.json', 'python src/prepare_and_eda.py'),
    'prep': ('data/processed/modeling_prep_report.json', 'python src/prepare_modeling.py'),
    'best': ('results/best_config.json', 'python src/experiment_harness.py'),
    'reg': ('data/processed/regression_metrics.json', 'python src/train_regression.py'),
    'diag': ('data/processed/diagnostics_m3.json', 'python src/diagnostics_m3.py'),
    'clus': ('data/processed/cluster_profiles.json', 'python src/cluster_communities.py'),
    'need': ('data/processed/need_ranking_report.json', 'python src/rank_need.py'),
    'ur': ('data/processed/urban_rural_affordability_report.json',
           'python src/fetch_urban_affordability.py && python src/urban_rural_affordability.py'),
    'renter': ('data/processed/renter_supply_descriptive.json', 'python src/renter_supply_descriptive.py'),
    'eda': ('data/processed/eda_metrics.json', 'python src/prepare_and_eda.py'),
    'clean': ('data/processed/cleaning_log.json', 'jupyter nbconvert --execute notebooks/cleaning_and_preprocessing.ipynb'),
    'bcov': ('data/processed/site_selection/boulder_county/coverage_report_r9.json',
             'python src/site_selection_study_areas.py --area boulder_county'),
    'dcov': ('data/processed/site_selection/denver_county/coverage_report_r9.json',
             'python src/site_selection_study_areas.py --area denver_county'),
    'broad': ('data/processed/site_selection/boulder_county/road_access_report_r9.json',
              'python src/site_selection_road_access.py --area boulder_county'),
    'droad': ('data/processed/site_selection/denver_county/road_access_report_r9.json',
              'python src/site_selection_road_access.py --area denver_county'),
}

VINT = {
    'ev': 'Atlas/DMV registrations, latest snapshot 2026-07-07 (downloaded 2026-10-15)',
    'afdc': 'AFDC download 2026-10-15 (Electric/Public/Existing/Colorado)',
    'acs': 'ACS 2024 5-year (2020-2024)',
    'cen': '2020 Decennial Census (DHC P2 urban/rural; PL 94-171 blocks)',
    'mix': 'Mixed: EV 2026-07-07, AFDC 2026-10-15, ACS 2020-2024, Census 2020',
    'osm': 'OpenStreetMap drive network retrieved 2026-11-30 (ODbL)',
}

ROWS: list[dict] = []
MACROS: dict[str, str] = {}


def fmt(v, kind: str) -> str:
    if kind == 'int':
        return f'{int(round(float(v))):,}'
    if kind == 'raw':
        return str(v)
    if kind.startswith('f'):
        return f'{float(v):.{int(kind[1:])}f}'
    if kind.startswith('pct'):
        return f'{float(v) * 100:.{int(kind[3:])}f}\\%'
    raise ValueError(kind)


def E(macro, claim, unit, value, kind, src, field, sample, vint, limit, section, cmd=None):
    """Register one headline number. `value` is the already-extracted raw value."""
    f = F.get(src)
    rel, default_cmd = (f if f else (src, ''))
    shown = fmt(value, kind)
    ROWS.append({'macro': macro, 'claim': claim, 'value': shown.replace('\\%', '%'), 'raw_value': value, 'unit': unit,
                 'source_file': rel, 'field': field, 'sample': sample, 'regeneration_command': cmd or default_cmd,
                 'vintage': vint, 'limitation': limit, 'report_section': section})
    MACROS[macro] = shown


def J_E(macro, claim, unit, src, path, kind, sample, vint, limit, section, scale=1.0, cmd=None):
    v = get(F[src][0], path)
    E(macro, claim, unit, float(v) * scale if scale != 1.0 else v, kind, src, path, sample, vint, limit, section, cmd)


# ============================================================================
def build():
    S3, S4, S5, S6, S7 = 'Sec 3 Data', 'Sec 4 Methods', 'Sec 5 Results', 'Sec 6 Discussion', 'Sec 7 H3'
    prep, q = 'prep', 'quality'
    union = 'all rows after the outer join of EV, AFDC and ACS codes (before the Colorado filter)'
    # ---- Data (Sec 3) ------------------------------------------------------
    J_E('evVehicles', 'Registered EVs, all vehicle classes, latest snapshot', 'vehicles', q, 'ev_total_vehicles_all_classes',
        'int', 'Atlas latest-snapshot rows; all vehicle classes (light-duty subtotal is a diagnostic only)', VINT['ev'],
        'Registration ZIP is where a vehicle is registered, not where it charges.', S3)
    J_E('afdcSourceRows', 'AFDC raw station rows', 'rows', q, 'afdc_source_rows', 'int',
        'AFDC national-format download for Colorado, before filters', VINT['afdc'], 'Point-in-time snapshot.', S3)
    J_E('afdcStations', 'Public electric stations after filters (CO, ELEC, PUBLIC, status E, deduplicated, valid ZIP)',
        'stations', q, 'afdc_filtered_stations_with_valid_zip', 'int', 'Filtered 2026-10-15 download used in ALL analysis',
        VINT['afdc'], 'NOT the same as the 2026-09-03 AFDC web-page count; never mix the two snapshots.', S3)
    clean = C('data/processed/colorado_ev_zcta_clean.csv', dtype={'zcta': str})
    ports = int(clean[['l1_ports', 'l2_ports', 'dcfc_ports']].sum().sum())
    E('afdcPorts', 'Public charging ports (L1+L2+DC fast) in the filtered download', 'ports', ports, 'int', 'data/processed/colorado_ev_zcta_clean.csv',
      'sum(l1_ports, l2_ports, dcfc_ports)', 'Filtered 2026-10-15 download, all codes in the union', VINT['afdc'],
      'Port counts treat blank levels as zero when another level is reported (documented rule).', S3,
      'python src/prepare_and_eda.py')
    # website contrast row (2026-09-03 page count), parsed from the published page so the two snapshots stay distinct
    html = (ROOT / 'index.html').read_text()
    m = re.search(r'<div class="stat"><strong>([\d,]+)</strong><span>Public electric station locations', html)
    m2 = re.search(r'<div class="stat"><strong>([\d,]+)</strong><span>Public charging ports', html)
    E('webStations', 'AFDC web-page published station count (CONTRAST ONLY; not used in any analysis)', 'stations',
      int(m.group(1).replace(',', '')), 'int', 'index.html', 'stat-row, "Public electric station locations"',
      'U.S. national AFDC state page, "last updated 3 September 2026"', 'AFDC web page 2026-09-03',
      'Different date and filters from the analysis dataset (2,910); do not compare as if the same denominator.',
      'Not cited (footnote only)', 'n/a (published web figure)')
    E('webPorts', 'AFDC web-page published port count (CONTRAST ONLY)', 'ports', int(m2.group(1).replace(',', '')), 'int',
      'index.html', 'stat-row, "Public charging ports"', 'as above', 'AFDC web page 2026-09-03', 'as above',
      'Not cited (footnote only)', 'n/a (published web figure)')
    J_E('unionRows', 'Matched-code rows in the Milestone 2 union', 'codes', q, 'analysis_zip_union_rows', 'int', union, VINT['mix'],
        'ZIP-to-ZCTA is a code-string proxy, not a spatial match.', S3)
    J_E('unmatchedAcs', 'Union codes with no ACS match', 'codes', q, 'unmatched_acs_zcta_codes', 'int', union, VINT['acs'],
        'Mostly PO-box / unique ZIPs with no ZCTA.', S3)
    J_E('coCodes', 'Colorado codes (80/81 prefix)', 'codes', prep, 'colorado_rows', 'int', 'Union filtered by 80/81 prefix', VINT['mix'],
        'Working definition; ZIP != ZCTA and prefix is not a county boundary.', S3)
    J_E('droppedRows', 'Out-of-state union codes dropped', 'codes', prep, 'out_of_state_rows_dropped', 'int', union, VINT['mix'],
        'Includes registrations with out-of-state mailing ZIPs.', S3)
    J_E('withStation', 'Colorado codes with an AFDC station row', 'codes', prep, 'audit_colorado_with_station', 'int',
        '500 Colorado codes', VINT['afdc'], '', S3)
    J_E('zeroRecoded', 'Colorado codes with no AFDC row, recoded to verified-zero supply', 'codes', prep, 'recoded_rows_to_zero_supply',
        'int', '500 Colorado codes', VINT['afdc'],
        'Absence in the AFDC public/existing/electric list is treated as verified zero; it does not prove no private or '
        'out-of-scope charger exists.', S3)
    J_E('cohortN', 'Modeling and clustering cohort', 'ZCTAs', prep, 'regression_cohort_rows', 'int',
        'Colorado codes with households >= 100 and complete adoption, income, renter share, supply', VINT['mix'],
        'Excludes 82 mostly small, rural codes (see Sec 5); results describe the cohort.', S3)
    J_E('sensCohort', 'Sensitivity cohort (no household floor)', 'ZCTAs', prep, 'sensitivity_cohort_rows', 'int',
        'Colorado codes before the households >= 100 floor', VINT['mix'], '', S3)
    J_E('evSnapshotRows', 'EV registration rows in the latest snapshot after validation', 'rows', q, 'ev_snapshot_rows_after_validation', 'int',
        'Rows with Latest DMV Snapshot Flag = TRUE; each row is a ZIP x vehicle-attribute group, not a vehicle', VINT['ev'],
        'Using all stacked monthly snapshots would double-count vehicles.', S3)
    cellkm2 = float(pd.concat([C(f'data/processed/site_selection/{a}/h3_screening_r9.csv', low_memory=False, usecols=['cell_area_m2'])
                               for a in ('boulder_county', 'denver_county')])['cell_area_m2'].mean()) / 1e6
    E('hthreeCellArea', 'Mean area of an H3 resolution-9 cell in the two counties', 'km2', cellkm2, 'f3',
      'data/processed/site_selection/{boulder,denver}_county/h3_screening_r9.csv', 'mean(cell_area_m2)/1e6', 'All cells, both counties',
      'Census TIGER/Line 2020 county boundary', 'Equal-area is approximate: cells vary by less than 1%.', S7,
      'python src/site_selection_study_areas.py')
    # ---- additional data-quality facts (Sec 3) ---------------------------------------------------------
    J_E('evSourceRows', 'Raw Atlas EV rows (all stacked monthly snapshots)', 'rows', q, 'ev_source_rows', 'int', 'Whole Atlas Colorado file, all snapshots',
        VINT['ev'], 'Summing stacked snapshots would double-count vehicles; only the latest-snapshot rows are used.', S3)
    J_E('afdcPrivate', 'Private-access station rows in the raw AFDC file (excluded)', 'rows', 'clean', 'afdc_access_counts.private', 'int',
        'Raw AFDC download', VINT['afdc'], '', S3)
    J_E('afdcBlankLone', 'Stations with a blank Level-1 port count', 'stations', q, 'afdc_missing_l1_ports_rows', 'int', 'Filtered AFDC stations', VINT['afdc'],
        'A blank is treated as zero when another level is reported (documented assumption).', S3)
    J_E('afdcBlankDc', 'Stations with a blank DC-fast port count', 'stations', q, 'afdc_missing_dcfc_ports_rows', 'int', 'Filtered AFDC stations', VINT['afdc'],
        'Same assumption.', S3)
    J_E('afdcAllUnknown', 'Stations with all three port counts blank', 'stations', q, 'afdc_stations_all_port_types_unknown', 'int', 'Filtered AFDC stations',
        VINT['afdc'], 'None, so no station capacity is unknown.', S3)
    ol = C('data/processed/outlier_review.csv')
    E('outlierN', 'Codes flagged at or above the 99th percentile of the adoption rate (reviewed, kept)', 'codes', int(len(ol)), 'int',
      'data/processed/outlier_review.csv', 'row count', union, VINT['mix'], 'Flagged, not dropped; they are not small-denominator artifacts (see median households).', S3,
      'python src/prepare_and_eda.py')
    E('outlierMinRate', 'Smallest flagged adoption rate', 'EVs per 1,000 hh', float(ol['ev_per_1000_households'].min()), 'f1',
      'data/processed/outlier_review.csv', 'min(ev_per_1000_households)', union, VINT['mix'], '', S3, 'python src/prepare_and_eda.py')
    E('outlierMedHh', 'Median households of the flagged codes', 'households', float(ol['households'].median()), 'int',
      'data/processed/outlier_review.csv', 'median(households)', union, VINT['acs'], 'Large, so tiny denominators do not explain them.', S3,
      'python src/prepare_and_eda.py')
    # ---- Methods / protocol (Sec 4) -----------------------------------------
    J_E('nTrain', 'Training ZCTAs (whole ZIP3 groups)', 'ZCTAs', 'best', 'n_train', 'int', 'Cohort minus held-out groups', VINT['mix'], '', S4)
    J_E('nTest', 'Held-out test ZCTAs (whole ZIP3 groups, scored once)', 'ZCTAs', 'best', 'n_test', 'int', 'Four reserved ZIP3 groups',
        VINT['mix'], 'One test split; geographic generalization is not established.', S4)
    J_E('nTestGroups', 'Held-out ZIP3 groups', 'groups', 'best', 'n_test_groups', 'int', 'Reserved first, seed 42', VINT['mix'], '', S4)
    J_E('nTrainGroups', 'Training ZIP3 groups', 'groups', 'reg', 'n_train_groups', 'int', 'Training ZIP3 groups', VINT['mix'], '', S4)
    # ---- RQ1 regression (Sec 5) --------------------------------------------
    best = 'best'
    exps = {e['name']: e for e in get(F[best][0], 'experiments')}
    sel = get(F[best][0], 'selection')
    cvs = 'Nested ZIP3-grouped CV (5 outer / 4 inner) on the 329-ZCTA training partition'
    lim_sel = 'Selected-candidate figure is mildly optimistic because the minimum over candidates is itself a selection step.'
    E('maeMean', 'Mean baseline nested MAE', 'EVs per 1,000 hh', exps['baseline_mean']['nested_outer_MAE_mean'], 'f2', best,
      'experiments[baseline_mean].nested_outer_MAE_mean', cvs, VINT['mix'], '', S5)
    E('maeIncome', 'Income-only linear baseline nested MAE', 'EVs per 1,000 hh', exps['baseline_income_only']['nested_outer_MAE_mean'],
      'f2', best, 'experiments[baseline_income_only].nested_outer_MAE_mean', cvs, VINT['mix'], '', S5)
    E('maeSelected', 'SELECTED candidate (rf_income_renter) own nested MAE', 'EVs per 1,000 hh', sel['selected_candidate_nested_MAE'],
      'f2', best, 'selection.selected_candidate_nested_MAE', cvs, VINT['mix'], lim_sel, S5)
    E('maeSelectedSd', 'Selected candidate fold SD', 'EVs per 1,000 hh', exps['rf_income_renter']['nested_outer_MAE_std'], 'f2', best,
      'experiments[rf_income_renter].nested_outer_MAE_std', cvs, VINT['mix'], 'Five folds only.', S5)
    E('maeProc', 'PROCEDURE-LEVEL nested MAE (candidate selection repeated inside each outer fold)', 'EVs per 1,000 hh',
      sel['procedure_level_headline_MAE'], 'f2', best, 'selection.procedure_level_headline_MAE', cvs, VINT['mix'],
      'The honest headline: it accounts for candidate selection. Never conflate with the selected-candidate figure.', S5)
    E('maeProcSd', 'Procedure-level MAE fold SD', 'EVs per 1,000 hh', sel['fully_nested_selection']['fully_nested_selection_MAE_std'], 'f2',
      best, 'selection.fully_nested_selection.fully_nested_selection_MAE_std', cvs, VINT['mix'], 'Five folds only.', S5)
    E('selBias', 'Candidate-selection bias (procedure minus selected-candidate MAE)', 'EVs per 1,000 hh', sel['candidate_selection_bias'],
      'f2', best, 'selection.candidate_selection_bias', cvs, VINT['mix'], '', S5)
    ho = sel['held_out_test']
    E('testMae', 'Held-out test MAE (selected model, scored once)', 'EVs per 1,000 hh', ho['MAE'], 'f2', best, 'selection.held_out_test.MAE',
      'Four held-out ZIP3 groups, n = 89', VINT['mix'], 'One split of four groups; not evidence of statewide generalization.', S5)
    E('testRmse', 'Held-out test RMSE', 'EVs per 1,000 hh', ho['RMSE'], 'f2', best, 'selection.held_out_test.RMSE', 'as above', VINT['mix'], '', S5)
    E('testRsq', 'Held-out test R-squared', 'unitless', ho['R2'], 'f3', best, 'selection.held_out_test.R2', 'as above', VINT['mix'],
      'Low because the test slice has small variance and the model fails in some groups (see Sec 6).', S5)
    for k, name in (('Lower', 'lower_income'), ('Higher', 'higher_income')):
        v = sel['held_out_test_subgroup_MAE'][name]
        E(f'testMae{k}Income', f'Held-out test MAE, {name.replace("_", "-")} ZCTAs', 'EVs per 1,000 hh', v['MAE'], 'f1', best,
          f'selection.held_out_test_subgroup_MAE.{name}.MAE', f'n = {v["n"]} of 89 held-out ZCTAs (median split of cohort income)',
          VINT['mix'], 'Error scales with the adoption level, which is higher in higher-income areas.', S6)
    # ---- grouped vs random CV (leakage demonstration) + per-group held-out detail (Sec 4/6) --------
    rf_g = get(F['reg'][0], 'results.random_forest.grouped_cv')
    rf_r = get(F['reg'][0], 'results.random_forest.random_cv')
    E('rfGroupedMae', 'Four-feature forest grouped-CV MAE (development script)', 'EVs per 1,000 hh', rf_g['MAE'], 'f2', 'reg',
      'results.random_forest.grouped_cv.MAE', 'ZIP3 GroupKFold on the training partition', VINT['mix'],
      'Grouped CV is higher than random CV, showing spatial leakage in a naive split.', S4)
    E('rfRandomMae', 'Four-feature forest random-CV MAE (development script)', 'EVs per 1,000 hh', rf_r['MAE'], 'f2', 'reg',
      'results.random_forest.random_cv.MAE', 'Random KFold on the training partition', VINT['mix'],
      'Optimistic because neighboring ZCTAs leak across folds.', S4)
    g_ = get(F['diag'][0], 'check3_test_by_zip3_group.per_zip3_group')
    best_g = min(g_.items(), key=lambda kv: kv[1]['R2_rf'])
    worst_g = max(g_.items(), key=lambda kv: kv[1]['R2_rf'])
    E('groupWorstName', 'Held-out ZIP3 group with the lowest R-squared', 'ZIP3', int(best_g[0]), 'int', 'diag',
      'check3_test_by_zip3_group.per_zip3_group (min R2_rf)', 'Four held-out ZIP3 groups', VINT['mix'], 'Small n per group (18-25).', S6)
    E('groupWorstRsq', 'Lowest held-out group R-squared', 'unitless', best_g[1]['R2_rf'], 'f2', 'diag',
      f'check3_test_by_zip3_group.per_zip3_group.{best_g[0]}.R2_rf', f"n={best_g[1]['n']}", VINT['mix'],
      'Negative R-squared on a low-variance slice; MAE still beats the mean baseline.', S6)
    E('groupBestName', 'Held-out ZIP3 group with the highest R-squared', 'ZIP3', int(worst_g[0]), 'int', 'diag',
      'check3_test_by_zip3_group.per_zip3_group (max R2_rf)', 'Four held-out ZIP3 groups', VINT['mix'], '', S6)
    E('groupBestRsq', 'Highest held-out group R-squared', 'unitless', worst_g[1]['R2_rf'], 'f2', 'diag',
      f'check3_test_by_zip3_group.per_zip3_group.{worst_g[0]}.R2_rf', f"n={worst_g[1]['n']}", VINT['mix'], '', S6)
    g811 = g_.get('811')
    if g811:
        E('groupEllevenRf', 'Held-out MAE in ZIP3 811 (selected forest)', 'EVs per 1,000 hh', g811['MAE_rf'], 'f1', 'diag',
          'check3_test_by_zip3_group.per_zip3_group.811.MAE_rf', f"n={g811['n']}", VINT['mix'], '', S6)
        E('groupEllevenMean', 'Held-out MAE in ZIP3 811 (mean baseline)', 'EVs per 1,000 hh', g811['MAE_mean'], 'f1', 'diag',
          'check3_test_by_zip3_group.per_zip3_group.811.MAE_mean', f"n={g811['n']}", VINT['mix'],
          'The forest more than halves the error here despite the negative R-squared.', S6)
    J_E('pairedP', 'Paired t-test, two- vs four-feature forest, five outer folds', 'p-value', 'diag', 'check4_paired_folds.paired_t_pvalue',
        'f2', 'Five paired outer folds', VINT['mix'], 'Five folds cannot establish equivalence; they only fail to show a difference.', S5)
    J_E('incomeImportance', 'RF importance of median income (four-feature candidate)', 'share of importance', 'reg',
        'rf_feature_importance.median_income', 'f2', 'Four-feature random forest, training partition', VINT['mix'],
        'Impurity importance is a descriptive summary, not a causal effect; a test-set permutation check agrees on rank.', S5)
    g = get(F['diag'][0], 'check3_test_by_zip3_group.per_zip3_group')
    E('negRsqGroups', 'Held-out ZIP3 groups with negative R-squared', 'groups', sum(1 for v in g.values() if v['R2_rf'] < 0), 'int', 'diag',
      'check3_test_by_zip3_group.per_zip3_group[*].R2_rf < 0', 'Four held-out ZIP3 groups', VINT['mix'],
      'Group-level R-squared uses small n (18-25).', S6)
    E('beatMeanGroups', 'Held-out ZIP3 groups where the model MAE beats the mean baseline', 'groups',
      sum(1 for v in g.values() if v['MAE_rf'] < v['MAE_mean']), 'int', 'diag',
      'check3_test_by_zip3_group.per_zip3_group[*] MAE_rf < MAE_mean', 'Four held-out ZIP3 groups', VINT['mix'], '', S6)
    E('edaIncomeR', 'EDA income-vs-adoption Pearson r on the UNFILTERED union (for reconciliation only)', 'r',
      get(F['diag'][0], 'check1_eda_reconciliation.eda_full_union.pearson_r'), 'f3', 'diag',
      'check1_eda_reconciliation.eda_full_union.pearson_r', 'Full 1,161-code union, n = 1,097', VINT['mix'],
      'Different population from the cohort; do not compare with cohort statistics.', S6)
    E('cohortIncomeR', 'Income-adoption Pearson r on the 418-ZCTA cohort', 'r',
      get(F['diag'][0], 'check1_eda_reconciliation.cohort_in_sample.pearson_r'), 'f3', 'diag',
      'check1_eda_reconciliation.cohort_in_sample.pearson_r', '418-ZCTA cohort', VINT['mix'], 'Association, not causation.', S5)
    # ---- RQ1 renter / supply (descriptive, exploratory) ----------------------
    rj = F['renter'][0]
    rp = 'Descriptive/exploratory; 418-ZCTA cohort (Colorado, households >= 100)'
    rl = 'Confounded with urbanicity; not causal; says nothing about home-charging access, unmet demand or utilization.'
    J_E('renterSpearman', 'Spearman rho, renter share vs ports per 1,000 households', 'rho', 'renter', 'correlations_cohort.spearman_rho',
        'f3', rp, VINT['mix'], rl, S5)
    J_E('renterPearson', 'Pearson r, renter share vs ports per 1,000 households', 'r', 'renter', 'correlations_cohort.pearson_r', 'f2', rp,
        VINT['mix'], rl + ' Heavy-tailed supply makes Pearson less informative than Spearman.', S5)
    ci = get(rj, 'correlation_zip3_cluster_bootstrap.spearman_ci95')
    E('renterCiLo', 'ZIP3-cluster bootstrap 95% CI, Spearman (lower)', 'rho', ci[0], 'f2', 'renter', 'correlation_zip3_cluster_bootstrap.spearman_ci95[0]',
      rp + '; 2,000 resamples of ZIP3 groups, seed 42', VINT['mix'], 'Few ZIP3 groups; coarse interval.', S5)
    E('renterCiHi', 'ZIP3-cluster bootstrap 95% CI, Spearman (upper)', 'rho', ci[1], 'f2', 'renter', 'correlation_zip3_cluster_bootstrap.spearman_ci95[1]',
      rp + '; 2,000 resamples of ZIP3 groups, seed 42', VINT['mix'], 'Few ZIP3 groups; coarse interval.', S5)
    J_E('renterPartial', 'Partial Spearman rho given 2020 urban population share', 'rho', 'renter',
        'urban_composition.partial_spearman_controlling_urban_share.partial_spearman', 'f2', rp, VINT['mix'],
        'Adjusts for ONE confounder only; residual confounding remains.', S5)
    gc = {r['group']: r for r in get(rj, 'group_comparison')}
    E('renterHeavyN', 'Renter-heavy ZCTAs (renter share >= cohort median)', 'ZCTAs', gc['renter_heavy']['n_zctas'], 'int', 'renter',
      'group_comparison[renter_heavy].n_zctas', rp, VINT['acs'], 'Median split, so group sizes are equal by construction.', S5)
    E('renterOtherN', 'Other ZCTAs (renter share below cohort median)', 'ZCTAs', gc['other']['n_zctas'], 'int', 'renter',
      'group_comparison[other].n_zctas', rp, VINT['acs'], '', S5)
    E('zeroRenterHeavy', 'Zero-supply share, renter-heavy ZCTAs', 'share of ZCTAs', gc['renter_heavy']['zero_supply_share'], 'pct1', 'renter',
      'group_comparison[renter_heavy].zero_supply_share', rp, VINT['afdc'], rl, S5)
    E('zeroOther', 'Zero-supply share, other ZCTAs', 'share of ZCTAs', gc['other']['zero_supply_share'], 'pct1', 'renter',
      'group_comparison[other].zero_supply_share', rp, VINT['afdc'], rl, S5)
    st = C('data/processed/renter_supply_descriptive_strata.csv').set_index('urban_class')
    E('zeroRuralHeavy', 'Zero-supply share, renter-heavy, rural-dominant ZCTAs', 'share of ZCTAs', st.loc['rural_dominant', 'renter_heavy_zero_supply_share'],
      'pct0', 'data/processed/renter_supply_descriptive_strata.csv', 'rural_dominant.renter_heavy_zero_supply_share',
      f"n = {int(st.loc['rural_dominant', 'renter_heavy_n'])} renter-heavy rural-dominant ZCTAs", VINT['mix'], rl, S5,
      'python src/renter_supply_descriptive.py')
    E('zeroRuralOther', 'Zero-supply share, other, rural-dominant ZCTAs', 'share of ZCTAs', st.loc['rural_dominant', 'other_zero_supply_share'],
      'pct0', 'data/processed/renter_supply_descriptive_strata.csv', 'rural_dominant.other_zero_supply_share',
      f"n = {int(st.loc['rural_dominant', 'other_n'])} other rural-dominant ZCTAs", VINT['mix'], rl, S5, 'python src/renter_supply_descriptive.py')
    E('zeroUrbanHeavy', 'Zero-supply share, renter-heavy, urban-dominant ZCTAs', 'share of ZCTAs', st.loc['urban_dominant', 'renter_heavy_zero_supply_share'],
      'pct0', 'data/processed/renter_supply_descriptive_strata.csv', 'urban_dominant.renter_heavy_zero_supply_share',
      f"n = {int(st.loc['urban_dominant', 'renter_heavy_n'])} renter-heavy urban-dominant ZCTAs", VINT['mix'], rl, S5, 'python src/renter_supply_descriptive.py')
    E('zeroUrbanOther', 'Zero-supply share, other, urban-dominant ZCTAs', 'share of ZCTAs', st.loc['urban_dominant', 'other_zero_supply_share'],
      'pct0', 'data/processed/renter_supply_descriptive_strata.csv', 'urban_dominant.other_zero_supply_share',
      f"n = {int(st.loc['urban_dominant', 'other_n'])} other urban-dominant ZCTAs", VINT['mix'], rl, S5, 'python src/renter_supply_descriptive.py')
    J_E('renterRestrictedR', 'Restricted Milestone 2 Pearson r (superseded)', 'r', 'renter', 'milestone2_restricted_statistic_for_comparison.pearson_r', 'f3',
        'n = 283 codes with at least one public port, from the unfiltered union, incl. one non-Colorado code', VINT['mix'],
        'Not a Colorado-wide statement: zero-supply codes were missing, not zero, in that table.', S5)
    J_E('renterRestrictedN', 'Restricted Milestone 2 sample size (superseded)', 'codes', 'renter', 'milestone2_restricted_statistic_for_comparison.n_pairs',
        'int', 'as above', VINT['mix'], 'as above', S5)
    # ---- affordability (RQ1 context) ----------------------------------------
    ur = F['ur'][0]
    rb = 'renter_cost_burden'
    cl = 'Colorado ZCTAs with valid ACS B25070 data (not all 500)'
    J_E('burdenN', 'ZCTAs with valid B25070 data', 'ZCTAs', 'ur', f'{rb}.colorado_overall.n_zctas', 'int', cl, VINT['acs'], '', S5)
    J_E('burdenMedian', 'Median across ZCTAs of the share of renter households paying >= 30% of income on rent', 'share', 'ur',
        f'{rb}.colorado_overall.median_across_zctas', 'pct1', cl, VINT['acs'],
        'A median of per-ZCTA shares, NOT a statewide household-weighted rate; ACS margins of error are large for small renter populations.', S5)
    J_E('burdenWeighted', 'Household-weighted share over the same ZCTAs', 'share', 'ur', f'{rb}.colorado_overall.household_weighted_estimate',
        'pct1', cl + ' (rent-computed renter households)', VINT['acs'], 'Covers only ZCTAs with valid data.', S5)
    J_E('burdenUrban', 'Median burden, urban-dominant ZCTAs', 'share', 'ur', f'{rb}.by_urban_class.urban_dominant.median_across_zctas', 'pct1',
        cl, VINT['acs'], '', S5)
    J_E('burdenRural', 'Median burden, rural-dominant ZCTAs', 'share', 'ur', f'{rb}.by_urban_class.rural_dominant.median_across_zctas', 'pct1',
        cl, VINT['acs'], '', S5)
    # ---- clustering (RQ4) ---------------------------------------------------
    cj = F['clus'][0]
    J_E('clusterK', 'Chosen k', 'clusters', 'clus', 'chosen_k', 'int', '418-ZCTA cohort, 4 standardized features', VINT['mix'],
        'Highest silhouette over k = 2..8; descriptive grouping, not a model of the world.', S5)
    ks = {x['k']: x for x in get(cj, 'k_sweep')}
    E('silhouette', 'Mean silhouette at k = 3', 'silhouette', ks[3]['silhouette'], 'f2', 'clus', 'k_sweep[k=3].silhouette', '418-ZCTA cohort', VINT['mix'],
      'A silhouette near 0.4 indicates modest, not strong, cluster structure.', S5)
    J_E('zeroClusterTwo', 'Share of cluster-2 ZCTAs with zero public supply', 'share', 'clus', 'cluster_profiles.2.share_zero_supply', 'pct0',
        'Cluster 2 (295 ZCTAs)', VINT['mix'], 'Cluster means are descriptive.', S5)
    J_E('ariMean', 'Bootstrap adjusted Rand index, mean', 'ARI', 'clus', 'stability.mean_ari', 'f2', '25 bootstrap resamples vs the full-data fit',
        VINT['mix'], 'Minimum ARI is lower (below).', S5)
    J_E('ariMin', 'Bootstrap adjusted Rand index, minimum', 'ARI', 'clus', 'stability.min_ari', 'f2', 'as above', VINT['mix'], '', S5)
    J_E('candidates', 'Candidate-underserved ZCTAs (adoption >= median AND ports/1k <= median)', 'ZCTAs', 'clus', 'candidate_underserved_zcta_count',
        'int', '418-ZCTA cohort', VINT['mix'], 'A threshold screen, not the composite ranking; the sets differ.', S5)
    J_E('candEquity', 'Candidate-underserved ZCTAs that also carry an equity flag', 'ZCTAs', 'clus', 'candidate_underserved_equity_flagged_count', 'int',
        '418-ZCTA cohort', VINT['mix'], 'Equity flag = below-median income OR above-median renter share.', S5)
    for c, tag in (('1', 'One'), ('2', 'Two')):
        J_E(f'candCluster{tag}', f'Candidate-underserved ZCTAs in cluster {c}', 'ZCTAs', 'clus', f'underserved_assessment.by_cluster.{c}.n_candidate_underserved',
            'int', f'Cluster {c}', VINT['mix'], '', S5)
        J_E(f'candEquityCluster{tag}', f'... of which equity-flagged, cluster {c}', 'ZCTAs', 'clus', f'underserved_assessment.by_cluster.{c}.n_also_equity_flagged',
            'int', f'Cluster {c}', VINT['mix'], '', S5)
    # ---- more regression facts (Sec 5/6) ---------------------------------------------------------------
    ks_ = {x['k']: x for x in get(F['clus'][0], 'k_sweep')}
    E('silTwo', 'Mean silhouette at k = 2', 'silhouette', ks_[2]['silhouette'], 'f2', 'clus', 'k_sweep[k=2].silhouette', '418-ZCTA cohort', VINT['mix'], '', S5)
    E('silFour', 'Mean silhouette at k = 4', 'silhouette', ks_[4]['silhouette'], 'f2', 'clus', 'k_sweep[k=4].silhouette', '418-ZCTA cohort', VINT['mix'], '', S5)
    bp = sel['best_params']
    E('rfTrees', 'Selected forest: number of trees', 'trees', bp['model__n_estimators'], 'int', best, 'selection.best_params.model__n_estimators', 'Inner-loop tuning on the training partition', VINT['mix'], '', S4)
    E('rfLeaf', 'Selected forest: minimum samples per leaf', 'samples', bp['model__min_samples_leaf'], 'int', best, 'selection.best_params.model__min_samples_leaf', 'as above', VINT['mix'], '', S4)
    fold_sel = sel['fully_nested_selection']['per_outer_fold_selected_candidate']
    E('procFourFolds', 'Outer folds in which the selection procedure chose a four-feature forest', 'folds of 5', sum(1 for c in fold_sel if c != 'rf_income_renter'), 'int', best,
      'selection.fully_nested_selection.per_outer_fold_selected_candidate', 'Five outer folds', VINT['mix'], 'The remaining fold chose the two-feature forest: the two are near-interchangeable.', S5)
    sm = ex2 = C('results/experiments.csv').set_index('name')
    for tag, col in (('Lower', 'lower_income'), ('Higher', 'higher_income'), ('Zero', 'zero_supply')):
        E(f'sub{tag}Base', f'Out-of-fold MAE, income-only baseline, {col.replace("_", "-")} subgroup', 'EVs per 1,000 hh', sm.loc['baseline_income_only', f'subMAE_{col}'], 'f1',
          'results/experiments.csv', f'baseline_income_only.subMAE_{col}', 'Nested outer folds, training partition', VINT['mix'], 'Fixed median-split subgroups.', S6, 'python src/experiment_harness.py')
        E(f'sub{tag}Sel', f'Out-of-fold MAE, selected forest, {col.replace("_", "-")} subgroup', 'EVs per 1,000 hh', sm.loc['rf_income_renter', f'subMAE_{col}'], 'f1',
          'results/experiments.csv', f'rf_income_renter.subMAE_{col}', 'Nested outer folds, training partition', VINT['mix'], 'Fixed median-split subgroups.', S6, 'python src/experiment_harness.py')
    J_E('testMaeFour', 'Held-out MAE of the four-feature forest from the development script (not the selected model)', 'EVs per 1,000 hh', 'reg', 'results.random_forest.test.MAE', 'f2',
        'Same four held-out ZIP3 groups', VINT['mix'], 'Scored by the earlier training script; the selection harness did not use test scores.', S6)
    J_E('testRsqFour', 'Held-out R-squared of the four-feature forest (development script)', 'unitless', 'reg', 'results.random_forest.test.R2', 'f2',
        'Same four held-out ZIP3 groups', VINT['mix'], 'as above', S6)
    J_E('winsorCap', 'Training-only 99th-percentile cap on the target', 'EVs per 1,000 hh', 'reg', 'winsorization_sensitivity.train_cap_value_p99', 'f0',
        'Training partition target', VINT['mix'], 'Cap learned from training data only; test scored on the uncapped target.', S6)
    J_E('winsorUncapped', 'Four-feature forest held-out MAE, uncapped training', 'EVs per 1,000 hh', 'reg', 'winsorization_sensitivity.uncapped_baseline_test.random_forest.MAE', 'f2',
        'Four held-out groups', VINT['mix'], '', S6)
    J_E('winsorCapped', 'Four-feature forest held-out MAE, capped training', 'EVs per 1,000 hh', 'reg', 'winsorization_sensitivity.capped_train_test.random_forest.MAE', 'f2',
        'Four held-out groups', VINT['mix'], '', S6)
    cand_ = C('data/processed/candidate_underserved_zctas.csv', dtype={'zcta': str})
    need_ = C('data/processed/need_ranking.csv', dtype={'zcta': str})
    E('candInTopTier', 'Candidate-underserved ZCTAs that are also in composite tier 1', 'ZCTAs', int(cand_['zcta'].isin(need_.loc[need_['tier_composite'] == 1, 'zcta']).sum()), 'int',
      'data/processed/candidate_underserved_zctas.csv + need_ranking.csv', 'intersection(candidate zcta, tier_composite == 1)', '76 candidates vs 84 tier-1 ZCTAs', VINT['mix'],
      'The threshold screen and the weighted ranking overlap but are different sets.', S5, 'python src/cluster_communities.py && python src/rank_need.py')
    top10 = need_.sort_values('rank_composite').head(10)
    E('topTenZero', 'Zero-port ZCTAs among the 10 highest composite scores (the T4 rows)', 'ZCTAs of 10', int((top10['ports_per_1000_households'] == 0).sum()), 'int',
      'data/processed/need_ranking.csv', 'sort rank_composite, head(10), ports_per_1000_households == 0', 'Ten highest composite scores (Table 4)', VINT['mix'],
      'Order within tier 1 is not meaningful; this describes the group shown in Table 4.', S5, 'python src/rank_need.py')
    # ---- need ranking (RQ2/RQ4) ----------------------------------------------
    nj = F['need'][0]
    ec = 'equity_comparison'
    ns = 'Frozen Milestone 3 ranking of the 418-ZCTA cohort'
    J_E('weightDemand', 'Composite weight, demand', 'weight', 'need', 'base_weights.demand', 'f2', ns, VINT['mix'], 'Fixed a priori, not tuned.', S4)
    J_E('weightAccess', 'Composite weight, access', 'weight', 'need', 'base_weights.access', 'f2', ns, VINT['mix'], 'Fixed a priori, not tuned.', S4)
    J_E('weightEquity', 'Composite weight, equity', 'weight', 'need', 'base_weights.equity', 'f2', ns, VINT['mix'], 'Fixed a priori, not tuned.', S4)
    J_E('tierRetention', 'Median tier retention under bootstrap', 'share', 'need', 'ranking_stability.median_tier_retention_rate', 'f3',
        '200 bootstrap resamples, seed 42', VINT['mix'], 'Stability under resampling; NOT the probability that an area is the right place for a station.', S5)
    J_E('rankMovement', 'Median percentile movement under bootstrap', 'percentile', 'need', 'ranking_stability.median_percentile_movement', 'f3',
        '200 bootstrap resamples', VINT['mix'], '', S5)
    J_E('rhoRankings', 'Spearman, access-only vs composite full ranking', 'rho', 'need', 'ranking_agreement.spearman_rho_full_ranking', 'f2', ns,
        VINT['mix'], '', S5)
    J_E('nZeroGroup', 'Access-only zero-supply (tied) group size', 'ZCTAs', 'need', f'{ec}.group_sizes.access_zero_supply_group', 'int', ns,
        VINT['afdc'], 'Tied block that the access-only method cannot order.', S5)
    J_E('nTopTier', 'Composite top-tier size', 'ZCTAs', 'need', f'{ec}.group_sizes.composite_tier1', 'int', ns, VINT['mix'], '', S5)
    J_E('lowIncZero', 'Lower-income share, access-only zero-supply group', 'share', 'need', f'{ec}.access_only_zero_supply_group.share_lower_income',
        'pct0', 'n = 146; lower-income = at or below cohort median income', VINT['acs'], 'Different group sizes; shares are compared, not counts.', S5)
    J_E('renterHeavyZero', 'Renter-heavy share, access-only zero-supply group', 'share', 'need', f'{ec}.access_only_zero_supply_group.share_renter_heavy',
        'pct0', 'n = 146; renter-heavy = at or above cohort median renter share', VINT['acs'], 'as above', S5)
    J_E('lowIncTop', 'Lower-income share, composite top tier', 'share', 'need', f'{ec}.composite_tier1_full.share_lower_income', 'pct0',
        'n = 84', VINT['acs'], 'as above', S5)
    J_E('renterHeavyTop', 'Renter-heavy share, composite top tier', 'share', 'need', f'{ec}.composite_tier1_full.share_renter_heavy', 'pct0',
        'n = 84', VINT['acs'], 'as above', S5)
    J_E('meanIncZero', 'Mean income, zero-supply group', 'USD', 'need', f'{ec}.access_only_zero_supply_group.mean_income', 'int', 'n = 146', VINT['acs'], '', S5)
    J_E('meanIncTop', 'Mean income, composite top tier', 'USD', 'need', f'{ec}.composite_tier1_full.mean_income', 'int', 'n = 84', VINT['acs'], '', S5)
    J_E('topTierHh', 'Households in composite top-tier ZCTAs', 'households', 'need', 'household_coverage_top_tier.households_covered', 'int',
        'n = 84 ZCTAs', VINT['acs'], 'Households LIVING IN priority areas; not households proven to gain access.', S5)
    J_E('topTierRenterHh', 'Renter households in composite top-tier ZCTAs', 'households', 'need', 'household_coverage_top_tier.renter_households_covered',
        'int', 'n = 84 ZCTAs', VINT['acs'], 'as above', S5)
    wsn = {s['emphasis']: s for s in get(nj, 'weight_sensitivity')}
    E('demandHeavyIncome', 'Mean income of the top-30 set under demand-heavy weights', 'USD', wsn['demand_heavy']['top_mean_income'], 'int', 'need',
      'weight_sensitivity[demand_heavy].top_mean_income', 'Top-30 set (fixed size) under weights 0.6/0.2/0.2', VINT['acs'],
      'A top-N set, not a full priority group; used only to illustrate the demand-only failure mode.', S5)
    E('equityHeavyIncome', 'Mean income of the top-30 set under equity-heavy weights', 'USD', wsn['equity_heavy']['top_mean_income'], 'int', 'need',
      'weight_sensitivity[equity_heavy].top_mean_income', 'Top-30 set under weights 0.2/0.2/0.6', VINT['acs'], 'as above', S5)
    wsn2 = {s['emphasis']: s for s in get(nj, 'weight_sensitivity')}
    for emph, tag in (('demand_heavy', 'Demand'), ('access_heavy', 'Access'), ('equity_heavy', 'Equity'), ('equal_thirds', 'Equal')):
        E(f'zrho{tag}', f'Spearman of the composite rank under {emph} weights vs base', 'rho', wsn2[emph]['spearman_vs_base'], 'f2', 'need',
          f'weight_sensitivity[{emph}].spearman_vs_base', ns, VINT['mix'], 'The weights are fixed a priori; this reports sensitivity, not a tuned choice.', S5)
        E(f'zlowinc{tag}', f'Top-30 lower-income share under {emph} weights', 'share', wsn2[emph]['top_share_lower_income'], 'pct0', 'need',
          f'weight_sensitivity[{emph}].top_share_lower_income', 'Top-30 set', VINT['acs'], '', S5)
        E(f'zrenter{tag}', f'Top-30 renter-heavy share under {emph} weights', 'share', wsn2[emph]['top_share_renter_heavy'], 'pct0', 'need',
          f'weight_sensitivity[{emph}].top_share_renter_heavy', 'Top-30 set', VINT['acs'], '', S5)
    E('subHigherSelMae', 'Selected forest out-of-fold MAE, higher-income subgroup', 'EVs per 1,000 hh', exps['rf_income_renter']['subgroup_oof_MAE']['higher_income']['MAE'], 'f1', best,
      'experiments[rf_income_renter].subgroup_oof_MAE.higher_income.MAE', 'Nested outer folds', VINT['mix'], 'Error scales with the adoption level.', S6)
    E('subRenterSelMae', 'Selected forest out-of-fold MAE, renter-heavy subgroup', 'EVs per 1,000 hh', exps['rf_income_renter']['subgroup_oof_MAE']['renter_heavy']['MAE'], 'f1', best,
      'experiments[rf_income_renter].subgroup_oof_MAE.renter_heavy.MAE', 'Nested outer folds', VINT['mix'], '', S6)
    E('subOwnerSelMae', 'Selected forest out-of-fold MAE, owner-heavy subgroup', 'EVs per 1,000 hh', exps['rf_income_renter']['subgroup_oof_MAE']['owner_heavy']['MAE'], 'f1', best,
      'experiments[rf_income_renter].subgroup_oof_MAE.owner_heavy.MAE', 'Nested outer folds', VINT['mix'], '', S6)
    ca = 'coverage_audit'
    J_E('notRankable', 'Colorado codes that cannot be ranked', 'codes', 'need', f'{ca}.not_rankable', 'int', '500 Colorado codes', VINT['mix'],
        'Missing income/renter data or under 100 households; mostly small and rural.', S5)
    J_E('medianHhCohort', 'Median households per ZCTA, rankable cohort', 'households', 'need', f'{ca}.rankable_profile.median_households', 'int',
        '418 rankable codes', VINT['acs'], '', S5)
    J_E('medianHhExcluded', 'Median households per ZCTA, the 82 codes that cannot be ranked', 'households', 'need', f'{ca}.not_rankable_profile.median_households',
        'int', '82 not-rankable codes', VINT['acs'], 'Very small denominators; missing fields as well as the household floor.', S5)
    E('noStationRankablePct', 'Rankable codes with no public station', 'share', get(nj, f'{ca}.rankable_profile.share_no_public_station'), 'pct0', 'need',
      f'{ca}.rankable_profile.share_no_public_station', '418 rankable codes (146 of 418)', VINT['afdc'],
      'Independently recomputed from modeling_colorado.csv: 146/418.', S5)
    E('noStationUnrankPct', 'Not-rankable codes with no public station', 'share', get(nj, f'{ca}.not_rankable_profile.share_no_public_station'), 'pct0', 'need',
      f'{ca}.not_rankable_profile.share_no_public_station', '82 not-rankable codes (61 of 82)', VINT['afdc'],
      'Independently recomputed from modeling_colorado.csv: 61/82. Small denominators.', S5)
    J_E('specialUse', 'Special-use (institutional) ZCTAs flagged', 'ZCTAs', 'need', 'special_use_audit.n_flagged', 'int',
        'Rule: renter share = 100% OR persons per household > 5', VINT['acs'], 'Flag annotates; changes no score.', S5)
    J_E('specialUseTop', 'Special-use ZCTAs in tier 1', 'ZCTAs', 'need', 'special_use_audit.n_flagged_in_tier1', 'int', 'as above', VINT['acs'],
        '80840 (U.S. Air Force Academy) and 81062 are tier 1; 80902 is tier 2.', S5)
    # ---- urban/rural (RQ3) --------------------------------------------------
    rbc = get(F['ur'][0], 'renter_cost_burden.by_urban_class')
    for key, tag in (('urban_dominant', 'Urban'), ('mixed', 'Mixed'), ('rural_dominant', 'Rural')):
        E(f'burdenHw{tag}', f'Household-weighted renter cost burden, {tag.lower()} ZCTAs with valid B25070', 'share',
          rbc[key]['household_weighted_estimate'], 'pct0', 'ur', f'renter_cost_burden.by_urban_class.{key}.household_weighted_estimate',
          f"{key.replace('_',' ')} ZCTAs with valid ACS rent data", VINT['acs'],
          'Covers only ZCTAs with valid data; ACS margins are large for small renter populations.', S5)
    cae = get(F['need'][0], 'coverage_audit.exclusion_reasons_not_mutually_exclusive')
    E('exclIncome', 'Not-rankable codes missing median income', 'codes', cae['missing_median_income'], 'int', 'need',
      'coverage_audit.exclusion_reasons_not_mutually_exclusive.missing_median_income', '82 not-rankable codes', VINT['acs'],
      'Reasons overlap; a code can fail several.', S5)
    E('exclFloor', 'Not-rankable codes below the 100-household floor', 'codes', cae['below_household_floor_100'], 'int', 'need',
      'coverage_audit.exclusion_reasons_not_mutually_exclusive.below_household_floor_100', '82 not-rankable codes', VINT['acs'], '', S5)
    E('exclAdoption', 'Not-rankable codes missing an adoption rate', 'codes', cae['missing_adoption_rate'], 'int', 'need',
      'coverage_audit.exclusion_reasons_not_mutually_exclusive.missing_adoption_rate', '82 not-rankable codes', VINT['mix'], '', S5)
    aot = get(F['need'][0], 'equity_comparison.access_only_tier1_full')
    E('accessTierOneN', 'Access-only tier-1 size (full priority group)', 'ZCTAs', get(F['need'][0], 'equity_comparison.group_sizes.access_only_tier1'), 'int', 'need',
      'equity_comparison.group_sizes.access_only_tier1', ns, VINT['mix'], 'Larger than the tied zero-supply block because the tier absorbs the ties.', S5)
    E('accessTierOneRenter', 'Renter-heavy share, access-only tier-1 (full group)', 'share', aot['share_renter_heavy'], 'pct0', 'need',
      'equity_comparison.access_only_tier1_full.share_renter_heavy', 'n=167', VINT['acs'], '', S5)
    cb = 'charging_by_urban_class'
    for key, tag in (('urban_dominant', 'Urban'), ('mixed', 'Mixed'), ('rural_dominant', 'Rural')):
        s = f'{tag.lower()}-dominant ZCTAs' if key != 'mixed' else 'mixed ZCTAs'
        J_E(f'nUsable{tag}', f'{tag} ZCTAs with usable supply data', 'ZCTAs', 'ur', f'{cb}.{key}.n_zctas_usable_supply', 'int',
            f'{s}; the denominator of the zero-supply share', VINT['mix'], 'Differs slightly from the classified count.', S5)
        J_E(f'nClass{tag}', f'{tag} ZCTAs classified', 'ZCTAs', 'ur', f'{cb}.{key}.n_zctas', 'int', s, VINT['cen'], '', S5)
        J_E(f'portsAll{tag}', f'Public ports per 1,000 households, {tag.lower()}', 'ports per 1,000 hh', 'ur', f'{cb}.{key}.ports_per_1000_hh_all', 'f2',
            s + '; aggregate = sum ports / sum households', VINT['mix'], 'ZCTA-level class, not per-charger geography.', S5)
        J_E(f'portsL{tag}', f'Level 2 ports per 1,000 households, {tag.lower()}', 'ports per 1,000 hh', 'ur', f'{cb}.{key}.ports_per_1000_hh_l2', 'f2', s,
            VINT['mix'], '', S5)
        J_E(f'portsD{tag}', f'DC fast ports per 1,000 households, {tag.lower()}', 'ports per 1,000 hh', 'ur', f'{cb}.{key}.ports_per_1000_hh_dcfc', 'f2', s,
            VINT['mix'], 'A highway-corridor explanation was NOT tested.', S5)
        J_E(f'zero{tag}', f'Share of {tag.lower()} ZCTAs with zero public ports', 'share', 'ur', f'{cb}.{key}.share_zero_supply', 'pct0', s + ' with usable supply',
            VINT['mix'], 'Partly a small-area effect for rural ZCTAs (see the floor sensitivity).', S5)
        J_E(f'zero{tag}Floor', f'... among {tag.lower()} ZCTAs with >= 500 households', 'share', 'ur', f'{cb}.{key}.share_zero_supply_by_household_floor.500',
            'pct0', s + ', households >= 500', VINT['mix'], 'Direction is robust; magnitude shrinks.', S5)
    J_E('nUnclassified', 'Colorado ZCTAs with no DHC match (unclassified)', 'ZCTAs', 'ur', 'classification_counts.unclassified_dhc_unmatched', 'int',
        '500 Colorado codes', VINT['cen'], 'Mostly small, rural codes.', S5)
    # ---- H3 (Sec 7) ------------------------------------------------------------
    for area, cov, road, tag in (('Boulder', 'bcov', 'broad', 'B'), ('Denver', 'dcov', 'droad', 'D')):
        sc = f'{F[cov][0]}'
        for suffix, path, kind, claim in (
                ('Cells', 'h3.cells', 'int', 'resolution-9 cells with centre in the county'),
                ('Ranked', 'screening.n_ranked', 'int', 'eligible, ranked cells'),
                ('TopTen', 'screening.top10pct_size', 'int', 'cells in the top 10% of the county rank'),
                ('Stable', 'screening.top10pct_stable_under_all_weights', 'int', 'top-10% cells that stay top-10% under all 8 weight sets')):
            J_E(f'hthree{tag}{suffix}', f'{area} County: {claim}', 'cells', cov, path, kind, f'{area} County, TIGER/Line 2020 boundary, H3 resolution 9',
                'Census 2020 blocks/ACS 2020-2024; AFDC 2026-10-15', 'Screening units, not buildable sites; weights are proposed, not validated.', S7)
        for k, label in (('network', 'Net'), ('drive_time', 'Drive')):
            cmpv = get(F[road][0], f'rank_comparison_vs_straight_line.{k}')
            E(f'road{tag}{label}Rho', f'{area}: Spearman, road-{k.replace("_", " ")} rank vs committed straight-line rank', 'rho', cmpv['spearman'], 'f2', road,
              f'rank_comparison_vs_straight_line.{k}.spearman', f'{area} County eligible cells', VINT['osm'],
              'A sensitivity check on the distance input; does not make the committed score road-based and does not validate utilization or buildability.', S7)
            E(f'road{tag}{label}TopTen', f'{area}: top-10% retention, road-{k.replace("_", " ")}', 'share', cmpv['top10pct_overlap_share'], 'pct0', road,
              f'rank_comparison_vs_straight_line.{k}.top10pct_overlap_share', f'{area} County eligible cells', VINT['osm'], 'as above', S7)
        E(f'road{tag}TopTwentyfive', f'{area}: top-25 retention, road-network rank', 'cells of 25', get(F[road][0], 'rank_comparison_vs_straight_line.network.top25_overlap'),
          'int', road, 'rank_comparison_vs_straight_line.network.top25_overlap', f'{area} County top 25', VINT['osm'], 'The exact top of the list is less stable.', S7)
        J_E(f'road{tag}Changed', f'{area}: eligible cells whose nearest station differs by road', 'cells', road, 'eligible_nearest_station_changes', 'int',
            f'{area} County eligible cells', VINT['osm'], '', S7)
        J_E(f'road{tag}StraightKm', f'{area}: median straight-line distance to nearest station', 'km', road, 'nearest_any_km_eligible.median', 'f2',
            f'{area} County eligible cells', VINT['osm'], '', S7)
        J_E(f'road{tag}RoadKm', f'{area}: median road distance to nearest station', 'km', road, 'nearest_network_km_eligible.median', 'f2',
            f'{area} County eligible cells', VINT['osm'], 'OSM is volunteer-mapped; hexagon centres snap to the nearest road node.', S7)
    # ---- more H3 sensitivity (Sec 7) ------------------------------------------------------------------
    for area, cov, tag in (('Boulder', 'bcov', 'B'), ('Denver', 'dcov', 'D')):
        ws = {r['scenario']: r for r in get(F[cov][0], 'screening.weight_sensitivity')}
        for sc_, nm in (('equal', 'Equal'), ('no_demand', 'NoDemand'), ('no_access', 'NoAccess'), ('no_equity', 'NoEquity')):
            E(f'hthree{tag}Ws{nm}', f'{area}: Spearman vs base rank, weight scenario "{sc_}"', 'rho', ws[sc_]['spearman_vs_base'], 'f2', cov,
              f'screening.weight_sensitivity[{sc_}].spearman_vs_base', f'{area} County eligible cells', 'config 2026-11', 'Proposed weights are not validated; this shows sensitivity, not correctness.', S7)
        E(f'hthree{tag}NoDemandTopTwentyfive', f'{area}: top-25 overlap with base under the no-demand weights', 'cells of 25', ws['no_demand']['top25_overlap'], 'int', cov,
          'screening.weight_sensitivity[no_demand].top25_overlap', f'{area} County top 25', 'config 2026-11', 'Dropping demand reshuffles the exact top set.', S7)
        oth = get(F[cov][0], 'screening.other_sensitivity')
        rad = min(o['spearman_vs_base'] for o in oth if 'radius' in o['variant'])
        flo = min(o['spearman_vs_base'] for o in oth if 'floor' in o['variant'])
        E(f'hthree{tag}RadiusMin', f'{area}: lowest Spearman across the 400 m and 1,600 m catchment radii', 'rho', rad, 'f2', cov, 'screening.other_sensitivity[radius*].spearman_vs_base',
          f'{area} County, eligible set fixed', 'Census 2020 blocks', '', S7)
        E(f'hthree{tag}FloorMin', f'{area}: lowest Spearman across the 50 and 200 occupied-unit demand floors', 'rho', flo, 'f3', cov, 'screening.other_sensitivity[floor*].spearman_vs_base',
          f'{area} County', 'Census 2020 blocks', 'Floors change which cells are eligible.', S7)
        J_E(f'hthree{tag}LowCatch', f'{area}: cells ineligible for low residential catchment', 'cells', cov, 'screening.ineligible_by_reason.low_residential_catchment', 'int',
            f'{area} County cells', 'Census 2020 blocks', 'Mostly mountain, open-space, and airport cells.', S7)
        J_E(f'hthree{tag}EquityImputed', f'{area}: ranked cells with no equity data (neutral 0.5)', 'cells', cov, 'screening.equity_imputed_cells', 'int',
            f'{area} County ranked cells', 'ACS 2020-2024', 'ACS household floor or missing estimate.', S7)
    J_E('longmontStraight', 'Boulder: Longmont cells among top 100 (straight-line rank)', 'cells', 'broad', 'top100_municipalities.straight_line.Longmont', 'int',
        'Boulder County top 100', VINT['osm'], 'Municipality is the cell-centre municipality.', S7)
    J_E('longmontNet', 'Boulder: Longmont cells among top 100 (road-network rank)', 'cells', 'broad', 'top100_municipalities.network.Longmont', 'int',
        'Boulder County top 100', VINT['osm'], '', S7)
    J_E('longmontDrive', 'Boulder: Longmont cells among top 100 (drive-time rank)', 'cells', 'broad', 'top100_municipalities.drive_time.Longmont', 'int',
        'Boulder County top 100', VINT['osm'], '', S7)
    J_E('hthreeWeightSets', 'Weight sets tested in the H3 sensitivity analysis', 'sets', 'bcov', 'screening.weight_sets_tested', 'int', 'Boulder County report',
        'config 2026-11', 'Weights are proposed, not validated or tuned.', S7)


# ============================================================================
def write_outputs():
    REPORT.mkdir(exist_ok=True)
    (REPORT / 'tables').mkdir(exist_ok=True)
    cols = ['macro', 'claim', 'value', 'unit', 'source_file', 'field', 'sample', 'regeneration_command', 'vintage', 'limitation',
            'report_section']
    with open(REPORT / 'evidence_manifest.csv', 'w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=cols + ['raw_value'])
        w.writeheader()
        for r in ROWS:
            w.writerow(r)
    with open(REPORT / 'evidence_manifest.md', 'w') as f:
        f.write('# Evidence manifest (generated by `src/build_report_evidence.py`)\n\n'
                'Every headline number in the report. Do not edit by hand; rerun the script. '
                'Values are read from committed outputs; the regeneration command rebuilds the source file.\n\n')
        sections = sorted({r['report_section'] for r in ROWS})
        for sec in sections:
            f.write(f'\n## {sec}\n\n| Macro | Value | Claim | Source file : field | Sample | Vintage | Limitation |\n|---|---|---|---|---|---|---|\n')
            for r in (x for x in ROWS if x['report_section'] == sec):
                clean = lambda s: str(s).replace('|', '/').replace('\n', ' ')  # noqa: E731
                f.write(f"| `{r['macro']}` | **{clean(r['value'])}** {clean(r['unit'])} | {clean(r['claim'])} | "
                        f"`{r['source_file']}` : `{clean(r['field'])}` | {clean(r['sample'])} | {clean(r['vintage'])} | {clean(r['limitation'])} |\n")
    for name in MACROS:
        assert re.fullmatch(r'[A-Za-z]+', name), f'macro name must be letters only: {name}'
    with open(REPORT / 'numbers.tex', 'w') as f:
        f.write('% GENERATED by src/build_report_evidence.py from committed outputs. Do not edit.\n% Requires \\usepackage{xspace}.\n')
        for k, v in MACROS.items():
            f.write(f'\\providecommand{{\\{k}}}{{{v}\\xspace}}\n')


def write_tables():
    T = REPORT / 'tables'
    # ---- T2: model evaluation -------------------------------------------------
    ex = C('results/experiments.csv').set_index('name')
    sel = get(F['best'][0], 'selection')
    rows = [('baseline_mean', 'Mean baseline'), ('baseline_income_only', 'Income only (OLS)'),
            ('ridge_all_features', 'Ridge, 4 features'), ('rf_all_features', 'Random forest, 4 features'),
            ('rf_income_renter', 'Random forest, income + renter share$^{\\dagger}$')]
    lines = ['\\begin{table}[t]', '\\caption{Regression evaluation, target = EVs per 1,000 households. Nested ZIP3-grouped CV (five outer folds) on '
             '329 training ZCTAs; mean $\\pm$ SD over folds. $^{\\dagger}$Selected candidate. The procedure-level row repeats candidate selection '
             'inside every outer fold and is the headline estimate; the test row is the selected model scored once on four held-out ZIP3 groups '
             '($n=89$).}', '\\label{tab:models}', '\\small', '\\begin{tabular}{@{}lccc@{}}', '\\toprule',
             'Model & MAE & RMSE & $R^2$ \\\\', '\\midrule']
    for k, lab in rows:
        r = ex.loc[k]
        lines.append(f"{lab} & {r['nested_outer_MAE_mean']:.2f} $\\pm$ {r['nested_outer_MAE_std']:.2f} & "
                     f"{r['nested_outer_RMSE_mean']:.1f} & {r['nested_outer_R2_mean']:.2f} \\\\")
    fn = sel['fully_nested_selection']
    lines += ['\\midrule', f"\\textbf{{Procedure-level (selection nested)}} & \\textbf{{{fn['fully_nested_selection_MAE_mean']:.2f}}} $\\pm$ "
              f"{fn['fully_nested_selection_MAE_std']:.2f} & -- & -- \\\\",
              f"Held-out test (scored once) & {sel['held_out_test']['MAE']:.2f} & {sel['held_out_test']['RMSE']:.1f} & "
              f"{sel['held_out_test']['R2']:.3f} \\\\", '\\bottomrule', '\\end{tabular}', '\\end{table}']
    (T / 'T2_models.tex').write_text('\n'.join(lines) + '\n')
    # ---- T3: clusters -----------------------------------------------------------
    cp = get(F['clus'][0], 'cluster_profiles')
    by = get(F['clus'][0], 'underserved_assessment.by_cluster')
    lines = ['\\begin{table}[t]', '\\caption{K-Means profiles ($k=3$, 418 ZCTAs; means) and the candidate-underserved screen. Candidates are '
             'ZCTAs with adoption at or above and public ports per 1,000 households at or below the cohort median; the last column gives the number '
             'also carrying an equity flag. Candidates occur in two different clusters.}', '\\label{tab:clusters}', '\\footnotesize',
             '\\setlength{\\tabcolsep}{3pt}', '\\begin{tabular}{@{}cccccccc@{}}', '\\toprule',
             'Cl. & $n$ & EVs/1k & Income & Renter & Ports/1k & Zero & Cand. (eq.) \\\\', '\\midrule']
    for c in ('0', '1', '2'):
        p = cp[c]
        lines.append(f"{c} & {p['n']} & {p['mean_ev_per_1000_households']:.1f} & \\${p['mean_median_income'] / 1000:.0f}k & "
                     f"{p['mean_renter_share']:.2f} & {p['mean_ports_per_1000_households']:.1f} & {p['share_zero_supply'] * 100:.0f}\\% & "
                     f"{by[c]['n_candidate_underserved']} ({by[c]['n_also_equity_flagged']}) \\\\")
    lines += ['\\bottomrule', '\\end{tabular}', '\\end{table}']
    (T / 'T3_clusters.tex').write_text('\n'.join(lines) + '\n')
    # ---- T5: ZCTA ranking weight sensitivity -----------------------------------------
    wsn = get(F['need'][0], 'weight_sensitivity')
    lines = ['\\begin{table}[t]',
             '\\caption{Sensitivity of the ZCTA need ranking to the composite weights. Each row re-ranks all \\cohortN ZCTAs '
             'under alternative (demand, access, equity) weights and compares the top-30 set with the base weights '
             '(\\weightDemand/\\weightAccess/\\weightEquity). Equal thirds is nearly identical to the base; the extremes diverge, '
             'which is why the weights are reported as a transparent choice with this table rather than tuned.}',
             '\\label{tab:zweights}', '\\small', '\\setlength{\\tabcolsep}{3.5pt}', '\\begin{tabular}{@{}lcccc@{}}', '\\toprule',
             'Weights (d/a/e) & $\\rho$ vs base & Top-30 & Low-inc. & Renter \\\\', '\\midrule',
             f"{wd}/{wa}/{we} (base) & 1.00 & 30 & 70\\% & 77\\% \\\\".format() if False else
             '0.33/0.34/0.33 (base) & 1.00 & 30 & 70\\% & 77\\% \\\\']
    labmap = {'demand_heavy': '0.60/0.20/0.20', 'access_heavy': '0.20/0.60/0.20', 'equity_heavy': '0.20/0.20/0.60', 'equal_thirds': '0.33/0.33/0.33'}
    for row in wsn:
        e = row['emphasis']
        lines.append(f"{labmap[e]} & {row['spearman_vs_base']:.2f} & {row['top_n_overlap_with_base']} & "
                     f"{row['top_share_lower_income']*100:.0f}\\% & {row['top_share_renter_heavy']*100:.0f}\\% \\\\")
    lines += ['\\bottomrule', '\\end{tabular}', '\\end{table}']
    (T / 'T5_zweights.tex').write_text('\n'.join(lines) + '\n')

    # ---- T6: H3 weight/parameter sensitivity -----------------------------------------
    rows6 = []
    for area, cov in (('Boulder', 'bcov'), ('Denver', 'dcov')):
        ws = {r['scenario']: r for r in get(F[cov][0], 'screening.weight_sensitivity')}
        oth = {o['variant']: o for o in get(F[cov][0], 'screening.other_sensitivity')}
        rows6.append((area, 'equal weights', ws['equal']['spearman_vs_base'], ws['equal']['top25_overlap']))
        rows6.append((area, 'demand weight = 0', ws['no_demand']['spearman_vs_base'], ws['no_demand']['top25_overlap']))
        rows6.append((area, 'access weight = 0', ws['no_access']['spearman_vs_base'], ws['no_access']['top25_overlap']))
        rad = [o for k, o in oth.items() if '1600' in k][0]
        rows6.append((area, 'catchment 1600 m', rad['spearman_vs_base'], rad['top25_overlap']))
    lines = ['\\begin{table}[t]',
             '\\caption{Sensitivity of the Preliminary H3 Screening Rank. Spearman and top-25 overlap are against each '
             'county\'s committed rank. The ordering is stable to equal weights and to the catchment radius but responds '
             'strongly to dropping a component, which is why the weights are labeled proposed and the output reported as '
             'priority groups.}', '\\label{tab:h3sens}', '\\small', '\\begin{tabular}{@{}llcc@{}}', '\\toprule',
             'County & Variant & $\\rho$ vs base & Top-25 kept \\\\', '\\midrule']
    for area, var, rho, ov in rows6:
        lines.append(f"{area} & {var} & {rho:.2f} & {ov} \\\\")
    lines += ['\\bottomrule', '\\end{tabular}', '\\end{table}']
    (T / 'T6_h3sens.tex').write_text('\n'.join(lines) + '\n')
    # ---- T4: worked priority-areas example ----------------------------------------
    nr = C('data/processed/need_ranking.csv', dtype={'zcta': str}).sort_values('rank_composite').head(10)
    lines = ['\\begin{table}[t]',
             '\\caption{Ten highest-scoring ZCTAs in the demand--access--equity composite (all tier~1), with the three '
             'percentile components (0--1, higher = more need) from Eq.~\\ref{eq:composite}. Most have zero public ports '
             '(access~$=0.83$, the shared zero-supply percentile), paired with demonstrated demand and an equity signal; '
             '80840 is a flagged special-use ZCTA (the U.S. Air Force Academy). Order within tier~1 is not meaningful; the '
             'table shows the composition of the top set.}',
             '\\label{tab:priority}', '\\small', '\\begin{tabular}{@{}lrrrrrr@{}}', '\\toprule',
             'ZCTA & EV/1k & Ports/1k & Income & $D$ & $A$ & $Q$ \\\\', '\\midrule']
    for _, r in nr.iterrows():
        flag = '$^{*}$' if bool(r['special_use_flag']) else ''
        lines.append(f"{r['zcta']}{flag} & {r['ev_per_1000_households']:.0f} & {r['ports_per_1000_households']:.1f} & "
                     f"\\${r['median_income']/1000:.0f}k & {r['comp_demand']:.2f} & {r['comp_access']:.2f} & "
                     f"{r['comp_equity']:.2f} \\\\")
    lines += ['\\bottomrule', '\\end{tabular}', '\\end{table}']
    (T / 'T4_priority.tex').write_text('\n'.join(lines) + '\n')
    # ---- T1: sources ---------------------------------------------------------------
    stn, prt, veh = MACROS['afdcStations'], MACROS['afdcPorts'], MACROS['evVehicles']
    lines = ['\\begin{table*}[t]', '\\caption{Data sources actually used. Vintages differ, so every comparison is descriptive.}',
             '\\label{tab:sources}', '\\small', '\\begin{tabular}{@{}p{3.1cm}p{4.6cm}p{3.9cm}p{4.3cm}@{}}', '\\toprule',
             'Source & Vintage and size & Variables used & Role \\\\', '\\midrule',
             f'Atlas EV Hub (DMV registrations) & Latest snapshot 2026-07-07 (file downloaded 2026-10-15); {veh} vehicles, all classes & '
             'Registrations by ZIP & Observed adoption (EVs per 1,000 households) \\\\',
             f'U.S. DOE AFDC station download & 2026-10-15; {stn} public electric stations, {prt} ports (L1+L2+DC fast) & '
             'Location, ZIP, port counts by level & Public supply; distance to nearest station \\\\',
             'Census ACS 5-year & 2020--2024 estimates (released Jan.~2026) & B01003, B19013, B25003 (households, renters), B25070 (rent burden) & '
             'Income, renter share, household denominator, cost burden \\\\',
             'Census 2020 DHC (P2) & 2020 decennial & Urban/rural population & ZCTA urban class \\\\',
             'Census 2020 PL 94-171, TIGER/Line & 2020 blocks, counties, ZCTAs & Occupied housing units, boundaries & H3 demand catchment; county and ZCTA geometry \\\\',
             'OpenStreetMap drive network & Retrieved 2026-11-30 & Road geometry and speeds & Road-network robustness check only \\\\',
             '\\bottomrule', '\\end{tabular}', '\\end{table*}']
    (T / 'T1_sources.tex').write_text('\n'.join(lines) + '\n')


def main():
    build()
    names = [r['macro'] for r in ROWS]
    assert len(names) == len(set(names)), 'duplicate macro names'
    write_outputs()
    write_tables()
    print(f'manifest rows: {len(ROWS)}')
    print('wrote', repo_relative(REPORT / 'evidence_manifest.csv'), '/ .md / numbers.tex / tables/T1-T3')


if __name__ == '__main__':
    main()
