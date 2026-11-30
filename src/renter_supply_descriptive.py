"""Supplementary DESCRIPTIVE analysis: renter share vs public charging supply.

Purpose. The Milestone 2 EDA statistic (Pearson r = 0.157, n = 283, figure 04)
was computed on the unfiltered 1,161-code union and only on rows with at least
one public port (zero-supply codes were missing there), and it includes one
non-Colorado code. It is therefore not a valid basis for a Colorado-wide
statement about charger availability. This script re-examines the question on
the frozen Milestone 3 cohort, where verified-zero supply is kept as zero.

Scope and labels. Descriptive and exploratory only. It does not fit or change
any Milestone 3 model, ranking, tier, or dataset: it reads committed files and
writes NEW supplementary outputs. It makes no causal claim and says nothing
about unmet public-charging demand, home-charging availability, or charger
utilization (none of these is measured in this project).

Sample. The 418-ZCTA cohort (``cluster_cohort`` in data/processed/
modeling_colorado.csv): Colorado working definition (80/81 prefix), ACS
households >= 100, non-missing adoption, income, renter share, and verified
public supply (no-AFDC-row codes recoded to verified zero in prepare_modeling).

Definitions.
  * renter_share      = ACS 2024 5-year B25003_003E / B25003_001E
                        (renter-occupied / occupied housing units).
  * household denominator = B25003_001E (occupied housing units).
  * ports_per_1000_households = AFDC public, existing, electric ports
                        (Level 1 + Level 2 + DC fast) / households * 1000.
  * renter-heavy      = renter_share >= the cohort median (the same rule as
                        rank_need.equity_composition); "other" = below median.
  * zero supply       = ports_per_1000_households == 0 (verified zero).
  * urban class       = 2020 Census DHC P2 urban population share, from
                        data/processed/urban_rural_affordability.csv
                        (urban-dominant >= 0.8, rural-dominant <= 0.2, mixed
                        between, unclassified = no DHC match).

Run (from the repository root; offline):
    python src/renter_supply_descriptive.py
Writes data/processed/renter_supply_descriptive.json and ..._strata.csv.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone

import numpy as np
import pandas as pd
from scipy import stats

from modeling_common import MODELING_CSV, PROCESSED, ROOT, git_commit, repo_relative

URBAN_CSV = PROCESSED / 'urban_rural_affordability.csv'
CLEAN_CSV = PROCESSED / 'colorado_ev_zcta_clean.csv'
OUT_JSON = PROCESSED / 'renter_supply_descriptive.json'
OUT_CSV = PROCESSED / 'renter_supply_descriptive_strata.csv'
SEED = 42
N_BOOT = 2000

CLAIMS_NOT_MADE = [
    'No causal claim: renter share does not cause, and charging supply does not respond to, anything here.',
    'No claim about home-charging availability or access; it was not measured.',
    'No claim about unmet public-charging demand or charger utilization; neither was measured.',
    'Renter share and public supply are both correlated with urbanicity; any association is confounded and '
    'is reported by urban class below, not as a renter effect.',
]


def flag_groups(df: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    """Add renter_heavy (>= cohort median renter share) and zero_supply flags."""
    out = df.copy()
    med = float(out['renter_share'].median())
    out['renter_heavy'] = out['renter_share'] >= med
    out['zero_supply'] = out['ports_per_1000_households'] == 0
    return out, med


def correlations(df: pd.DataFrame) -> dict:
    x, y = df['renter_share'], df['ports_per_1000_households']
    pr = stats.pearsonr(x, y)
    sr = stats.spearmanr(x, y)
    cut = y.quantile(0.95)
    t = df[y <= cut]
    return {
        'n': int(len(df)),
        'pearson_r': round(float(pr[0]), 3), 'pearson_p': float(pr[1]),
        'spearman_rho': round(float(sr.correlation), 3), 'spearman_p': float(sr.pvalue),
        'pearson_r_excluding_top5pct_supply': round(float(t['renter_share'].corr(t['ports_per_1000_households'])), 3),
        'n_excluding_top5pct_supply': int(len(t)),
    }


def group_table(df: pd.DataFrame) -> pd.DataFrame:
    """Per renter-heavy group: size, zero-supply share, supply summaries."""
    rows = []
    for name, g in (('renter_heavy', df[df['renter_heavy']]), ('other', df[~df['renter_heavy']])):
        rows.append({
            'group': name, 'n_zctas': int(len(g)),
            'households_total': int(g['households'].sum()),
            'zero_supply_n': int(g['zero_supply'].sum()),
            'zero_supply_share': round(float(g['zero_supply'].mean()), 3),
            'any_port_share': round(float((~g['zero_supply']).mean()), 3),
            'median_ports_per_1000_hh': round(float(g['ports_per_1000_households'].median()), 3),
            'mean_ports_per_1000_hh': round(float(g['ports_per_1000_households'].mean()), 3),
            'aggregate_ports_per_1000_hh': round(float(g['known_ports'].sum() / g['households'].sum() * 1000), 3),
            'median_renter_share': round(float(g['renter_share'].median()), 3),
        })
    return pd.DataFrame(rows)


def partial_spearman(df: pd.DataFrame, control: str) -> dict:
    """Rank-based partial correlation of renter share and supply given `control`.

    Rank-transform all three, regress the ranks of x and y on the rank of the
    control, correlate the residuals. Descriptive adjustment only.
    """
    d = df.dropna(subset=[control, 'renter_share', 'ports_per_1000_households'])
    rx, ry, rc = (d[c].rank() for c in ('renter_share', 'ports_per_1000_households', control))

    def resid(v):
        slope, intercept = np.polyfit(rc, v, 1)
        return v - (slope * rc + intercept)

    r = float(np.corrcoef(resid(rx), resid(ry))[0, 1])
    return {'control': control, 'n': int(len(d)), 'partial_spearman': round(r, 3),
            'spearman_renter_vs_control': round(float(stats.spearmanr(d['renter_share'], d[control]).correlation), 3),
            'spearman_supply_vs_control': round(float(stats.spearmanr(d['ports_per_1000_households'], d[control]).correlation), 3)}


def zip3_cluster_bootstrap(df: pd.DataFrame, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Spearman CI that resamples whole ZIP3 groups (respects spatial dependence).

    The project validates by ZIP3 group because neighbouring ZCTAs are not
    independent. With so few groups the interval is coarse and should be read
    as a rough indication of instability, not a confirmatory test.
    """
    rng = np.random.default_rng(seed)
    groups = {k: g for k, g in df.groupby('zip3')}
    keys = list(groups)
    vals = []
    for _ in range(n_boot):
        pick = rng.choice(len(keys), size=len(keys), replace=True)
        s = pd.concat([groups[keys[i]] for i in pick])
        if s['renter_share'].nunique() > 2 and s['ports_per_1000_households'].nunique() > 2:
            vals.append(float(stats.spearmanr(s['renter_share'], s['ports_per_1000_households']).correlation))
    lo, hi = np.percentile(vals, [2.5, 97.5])
    return {'method': f'ZIP3-cluster bootstrap, {n_boot} resamples, seed {seed}', 'n_zip3_groups': len(keys),
            'spearman_ci95': [round(float(lo), 3), round(float(hi), 3)]}


def by_urban_class(df: pd.DataFrame) -> pd.DataFrame:
    """Renter-heavy vs other WITHIN each urban class, to separate composition from association."""
    rows = []
    for cls, g in df.groupby('urban_class', dropna=False):
        row = {'urban_class': cls, 'n_zctas': int(len(g)),
               'renter_heavy_n': int(g['renter_heavy'].sum()),
               'renter_heavy_share_of_class': round(float(g['renter_heavy'].mean()), 3)}
        for name, sub in (('renter_heavy', g[g['renter_heavy']]), ('other', g[~g['renter_heavy']])):
            row[f'{name}_n'] = int(len(sub))
            row[f'{name}_zero_supply_share'] = round(float(sub['zero_supply'].mean()), 3) if len(sub) else None
            row[f'{name}_median_ports_per_1000_hh'] = (round(float(sub['ports_per_1000_households'].median()), 3)
                                                       if len(sub) else None)
        if len(g) > 10 and g['renter_share'].nunique() > 2 and g['ports_per_1000_households'].nunique() > 2:
            row['spearman_within_class'] = round(float(stats.spearmanr(g['renter_share'],
                                                                        g['ports_per_1000_households']).correlation), 3)
        else:
            row['spearman_within_class'] = None
        rows.append(row)
    return pd.DataFrame(rows)


def milestone2_restricted(clean: pd.DataFrame) -> dict:
    """Reproduce the restricted Milestone 2 statistic to document why it is not Colorado-wide."""
    d = clean[['zcta', 'renter_share', 'ports_per_1000_households']].replace([np.inf, -np.inf], np.nan).dropna()
    co = d[d['zcta'].astype(str).str.match(r'^(80|81)\d{3}$')]
    return {
        'source_table': 'data/processed/colorado_ev_zcta_clean.csv (1,161-code union, before the Colorado filter)',
        'n_pairs': int(len(d)), 'pearson_r': round(float(d['renter_share'].corr(d['ports_per_1000_households'])), 3),
        'n_zero_supply_in_sample': int((d['ports_per_1000_households'] == 0).sum()),
        'n_non_colorado_prefix': int(len(d) - len(co)),
        'non_colorado_codes': sorted(d.loc[~d['zcta'].astype(str).str.match(r'^(80|81)\d{3}$'), 'zcta'].astype(str)),
        'colorado_prefix_only_n': int(len(co)),
        'colorado_prefix_only_pearson_r': round(float(co['renter_share'].corr(co['ports_per_1000_households'])), 3),
        'why_restricted': 'Codes with no AFDC station row have missing (not zero) ports in this table, so every '
                          'observation has at least one public port. The statistic cannot speak to whether a '
                          'renter-heavy area is more or less likely to have ANY public port.',
    }


def run(modeling_csv=MODELING_CSV, urban_csv=URBAN_CSV, clean_csv=CLEAN_CSV) -> tuple[dict, pd.DataFrame]:
    m = pd.read_csv(modeling_csv, dtype={'zcta': 'string', 'zip3': 'string'})
    co = m[m['zcta'].str.match(r'^(80|81)\d{3}$').fillna(False)]
    cohort = m[m['cluster_cohort'] == True].copy()  # noqa: E712
    required = ['renter_share', 'ports_per_1000_households', 'households', 'known_ports', 'median_income']
    cohort = cohort.dropna(subset=required)
    cohort, med = flag_groups(cohort)

    urb = pd.read_csv(urban_csv, dtype={'zcta': 'string'})[['zcta', 'urban_share_2020', 'urban_class']]
    cohort = cohort.merge(urb, on='zcta', how='left', validate='one_to_one')
    cohort['urban_class'] = cohort['urban_class'].fillna('unclassified')

    missing_audit = {
        'colorado_codes': int(len(co)),
        'cohort_n': int(len(cohort)),
        'not_in_cohort': int(len(co) - len(cohort)),
        'colorado_codes_missing_renter_share': int(co['renter_share'].isna().sum()),
        'colorado_codes_missing_households_or_below_100': int(((co['households'].isna()) | (co['households'] < 100)).sum()),
        'colorado_codes_missing_ports_per_1000_hh': int(co['ports_per_1000_households'].isna().sum()),
        'cohort_missing_any_required_field': 0,
        'cohort_zero_supply_is_verified_recode': int(cohort['supply_is_verified_zero'].astype(str).str.lower().isin(['true', '1']).sum()),
        'cohort_unclassified_urban': int((cohort['urban_class'] == 'unclassified').sum()),
        'note': 'The 82 Colorado codes outside the cohort lack income/renter data or have < 100 households; they '
                'are mostly small and rural, so these results describe the cohort, not all 500 codes.',
    }
    groups = group_table(cohort)
    strata = by_urban_class(cohort)
    classified = cohort[cohort['urban_class'] != 'unclassified']

    # Sensitivity: a larger household floor removes unstable small-denominator rates.
    big = cohort[cohort['households'] >= 500]
    big, med_big = flag_groups(big)
    sens = {'households_floor': 500, 'n': int(len(big)), 'renter_median_threshold': round(med_big, 3),
            **correlations(big),
            'zero_supply_share_renter_heavy': round(float(big.loc[big['renter_heavy'], 'zero_supply'].mean()), 3),
            'zero_supply_share_other': round(float(big.loc[~big['renter_heavy'], 'zero_supply'].mean()), 3)}

    result = {
        'generated_utc': datetime.now(timezone.utc).isoformat(),
        'git_commit': git_commit(),
        'label': 'DESCRIPTIVE / EXPLORATORY supplementary analysis. Not a model; changes no Milestone 3 output.',
        'inputs': [repo_relative(modeling_csv), repo_relative(urban_csv), repo_relative(clean_csv)],
        'sample': 'Milestone 3 cluster cohort: Colorado (80/81) ZCTAs, ACS households >= 100, complete adoption, '
                  'income, renter share, and verified public supply',
        'definitions': {
            'renter_share': 'ACS 2024 5-year B25003_003E / B25003_001E',
            'household_denominator': 'ACS 2024 5-year B25003_001E (occupied housing units)',
            'ports_per_1000_households': 'AFDC public existing electric ports (L1+L2+DC fast) / households * 1000; '
                                         'no-AFDC-row codes recoded to verified zero',
            'renter_heavy': f'renter_share >= cohort median ({med:.4f}); "other" = below the median',
            'zero_supply': 'ports_per_1000_households == 0',
            'urban_class': '2020 Census DHC P2 urban share: urban-dominant >= 0.8, rural-dominant <= 0.2, mixed between',
        },
        'renter_median_threshold': round(med, 4),
        'missing_value_audit': missing_audit,
        'correlations_cohort': correlations(cohort),
        'correlation_zip3_cluster_bootstrap': zip3_cluster_bootstrap(cohort),
        'group_comparison': groups.to_dict(orient='records'),
        'urban_composition': {
            'by_class': strata.to_dict(orient='records'),
            'partial_spearman_controlling_urban_share': partial_spearman(classified, 'urban_share_2020'),
            'note': 'Renter-heavy codes are over-represented among urban-dominant codes; the within-class rows '
                    'and the partial correlation show how much of the raw association remains once urbanicity is '
                    'held roughly fixed.',
        },
        'sensitivity_households_ge_500': sens,
        'milestone2_restricted_statistic_for_comparison': milestone2_restricted(
            pd.read_csv(clean_csv, dtype={'zcta': 'string'})),
        'claims_not_made': CLAIMS_NOT_MADE,
    }
    return result, strata


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=str(OUT_JSON))
    args = ap.parse_args()
    result, strata = run()
    with open(args.out, 'w') as f:
        json.dump(result, f, indent=2, default=str)
    strata.to_csv(OUT_CSV, index=False)
    c, g = result['correlations_cohort'], {r['group']: r for r in result['group_comparison']}
    print(f"cohort n={c['n']}: Pearson {c['pearson_r']}, Spearman {c['spearman_rho']} "
          f"(ZIP3-cluster 95% CI {result['correlation_zip3_cluster_bootstrap']['spearman_ci95']})")
    print(f"zero-supply share: renter-heavy {g['renter_heavy']['zero_supply_share']} (n={g['renter_heavy']['n_zctas']}) "
          f"vs other {g['other']['zero_supply_share']} (n={g['other']['n_zctas']})")
    print('partial Spearman | urban share:', result['urban_composition']['partial_spearman_controlling_urban_share'])
    print('wrote', repo_relative(args.out), 'and', repo_relative(OUT_CSV))


if __name__ == '__main__':
    main()
