"""Presentation-resolution charts for the Group 1 deck.

Reads ONLY committed outputs (results/best_config.json, urban_rural_affordability_report.json,
need_ranking_report.json); fits nothing, changes no frozen output. Writes PNGs to
presentation/assets/ at large fonts for classroom projection.

    python presentation/make_slide_charts.py
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.patches import FancyBboxPatch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
P = ROOT / 'data' / 'processed'
OUT = ROOT / 'presentation' / 'assets'
OUT.mkdir(parents=True, exist_ok=True)

BLUE, ORANGE, GREY, GREEN, PURPLE = '#0072B2', '#D55E00', '#6b7280', '#1b7f5a', '#4d004b'
plt.rcParams.update({
    'font.size': 19, 'axes.titlesize': 22, 'axes.labelsize': 19,
    'xtick.labelsize': 17, 'ytick.labelsize': 17, 'legend.fontsize': 16,
    'font.family': 'DejaVu Sans', 'axes.linewidth': 1.0,
    'savefig.bbox': 'tight', 'savefig.pad_inches': 0.15, 'savefig.dpi': 200,
})


def save(fig, name):
    fig.savefig(OUT / name)
    plt.close(fig)
    print('wrote', (OUT / name).relative_to(ROOT))


# ---------------------------------------------------------------------------
def chart_regression():
    d = json.load(open(ROOT / 'results' / 'best_config.json'))
    ex = {e['name']: e for e in d['experiments']}
    sel = d['selection']
    rows = [
        ('Mean baseline', ex['baseline_mean']['nested_outer_MAE_mean'], ex['baseline_mean']['nested_outer_MAE_std'], GREY),
        ('Income-only (linear)', ex['baseline_income_only']['nested_outer_MAE_mean'], ex['baseline_income_only']['nested_outer_MAE_std'], GREY),
        ('RF, 4 features', ex['rf_all_features']['nested_outer_MAE_mean'], ex['rf_all_features']['nested_outer_MAE_std'], BLUE),
        ('RF, 2 features (selected)', sel['selected_candidate_nested_MAE'], ex['rf_income_renter']['nested_outer_MAE_std'], ORANGE),
    ]
    proc_mae = sel['fully_nested_selection']['fully_nested_selection_MAE_mean']
    proc_sd = sel['fully_nested_selection']['fully_nested_selection_MAE_std']
    test = sel['held_out_test']

    fig, ax = plt.subplots(figsize=(12.5, 7.0))
    labels = [r[0] for r in rows] + ['Procedure-level\n(nested selection)']
    vals = [r[1] for r in rows] + [proc_mae]
    sds = [r[2] for r in rows] + [proc_sd]
    colors = [r[3] for r in rows] + [PURPLE]
    y = np.arange(len(labels))[::-1]
    ax.barh(y, vals, xerr=sds, color=colors, height=0.62, capsize=6,
            error_kw=dict(ecolor='#333', lw=1.3))
    ax.set_ylim(-0.6, len(labels) - 0.3)
    for yi, v, s in zip(y, vals, sds):
        ax.text(v + s + 0.6, yi, f'{v:.2f}', va='center', ha='left', fontsize=17, fontweight='bold')
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xlabel('Nested CV mean absolute error (EVs per 1,000 households) — lower is better')
    ax.set_xlim(0, 62)
    # divider rule separating the procedure-level bar (bottom) from the candidate bars
    ax.axhline(y[-1] - 0.5, color='#999', lw=1.0, ls='--')
    ax.set_title('Regression: income dominates; procedure-level MAE is the honest headline',
                 pad=10, fontsize=21)
    # held-out test as a boxed annotation anchored to the empty right side, below the top bar
    ax.annotate('One-time held-out test (n = 89)\nMAE 23.01   \u00b7   R\u00b2 0.134',
                xy=(0.99, 0.60), xycoords='axes fraction', ha='right', va='center', fontsize=15,
                bbox=dict(boxstyle='round,pad=0.4', fc='#eef6ff', ec=BLUE, lw=1.6))
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    fig.subplots_adjust(top=0.88, bottom=0.26)
    fig.text(0.07, 0.04, 'p = 0.68: no significant difference detected between the two forests \u2014 '
             'two-feature chosen for parsimony, not proven equivalent.',
             fontsize=13.5, color='#444', ha='left', va='bottom')
    save(fig, 'chart_regression.png')


# ---------------------------------------------------------------------------
def chart_equity():
    ec = json.load(open(P / 'need_ranking_report.json'))['equity_comparison']
    zero = ec['access_only_zero_supply_group']
    top = ec['composite_tier1_full']
    groups = [(f"Access-only\nzero-supply group\n(n = {ec['group_sizes']['access_zero_supply_group']})", zero),
              (f"Composite\ntop tier\n(n = {ec['group_sizes']['composite_tier1']})", top)]
    fig, ax = plt.subplots(figsize=(11.5, 7.0))
    w = 0.34
    for i, (lab, g) in enumerate(groups):
        for j, (field, color, hatch, leg) in enumerate(
                (('share_lower_income', BLUE, '', 'Lower-income share'),
                 ('share_renter_heavy', ORANGE, '//', 'Renter-heavy share'))):
            v = g[field]
            x = i + (j - 0.5) * w
            ax.bar(x, v, w * 0.9, color=color, hatch=hatch, edgecolor='white' if hatch else color,
                   label=leg if i == 0 else None)
            ax.text(x, v + 0.015, f'{v*100:.0f}%', ha='center', va='bottom', fontsize=20, fontweight='bold')
    ax.axhline(0.5, color=GREY, lw=1.2, ls=':')
    ax.text(-0.52, 0.5, 'cohort:\n50% each', ha='left', va='bottom', fontsize=12.5, color=GREY)
    ax.set_xticks(range(2))
    ax.set_xticklabels([g[0] for g in groups])
    ax.set_ylim(0, 0.8)
    ax.set_xlim(-0.6, 1.55)
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.set_ylabel('Share of ZCTAs in the group')
    ax.set_title('Equity weighting is a trade-off, not a uniform gain', pad=14)
    ax.legend(loc='upper left', frameon=False, bbox_to_anchor=(0.02, 1.0))
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    save(fig, 'chart_equity.png')


# ---------------------------------------------------------------------------
def chart_urban_rural():
    cb = json.load(open(P / 'urban_rural_affordability_report.json'))['charging_by_urban_class']
    order = [('urban_dominant', 'Urban'), ('mixed', 'Mixed'), ('rural_dominant', 'Rural')]
    labs = [f"{lab}\n(n={cb[k]['n_zctas_usable_supply']})" for k, lab in order]
    x = np.arange(3)
    fig, (a, b) = plt.subplots(1, 2, figsize=(13.0, 6.2), gridspec_kw={'wspace': 0.32})
    dens = [cb[k]['ports_per_1000_hh_all'] for k, _ in order]
    a.bar(x, dens, 0.6, color=BLUE)
    for xi, v in zip(x, dens):
        a.text(xi, v + 0.07, f'{v:.2f}', ha='center', va='bottom', fontsize=18, fontweight='bold')
    a.set_ylim(0, 4.4)
    a.set_title('(a) Total port density\n\u2014 similar in aggregate', fontsize=18)
    a.set_ylabel('Public ports per 1,000 households')
    zero = [cb[k]['share_zero_supply'] for k, _ in order]
    b.bar(x, zero, 0.6, color=ORANGE, hatch='//', edgecolor='white')
    for xi, v in zip(x, zero):
        b.text(xi, v + 0.015, f'{v*100:.0f}%', ha='center', va='bottom', fontsize=18, fontweight='bold')
    b.set_ylim(0, 0.8)
    b.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    b.set_title('(b) ZCTAs with zero public ports\n\u2014 coverage differs sharply', fontsize=18)
    b.set_ylabel('Share of ZCTAs')
    for ax in (a, b):
        ax.set_xticks(x)
        ax.set_xticklabels(labs)
        for s in ('top', 'right'):
            ax.spines[s].set_visible(False)
    fig.suptitle('Urban vs rural: same ports per household, very different coverage', fontsize=21, y=1.02)
    save(fig, 'chart_urban_rural.png')


if __name__ == '__main__':
    chart_regression()
    chart_equity()
    chart_urban_rural()
    print('charts done')
