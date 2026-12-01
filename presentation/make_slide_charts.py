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
NAVY, WHITE, DARK, LIGHT = '#0f2b46', '#ffffff', '#222a33', '#eef3f7'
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


# ---------------------------------------------------------------------------
def chart_clusters():
    """Cluster profiles: one small panel PER FEATURE (each with its own real-unit axis),
    so features with different units are never forced onto one shared numeric scale."""
    d = json.load(open(P / 'cluster_profiles.json'))
    cp = d['cluster_profiles']
    bc = d['underserved_assessment']['by_cluster']
    ks = {x['k']: x['silhouette'] for x in d['k_sweep']}
    order = ['0', '1', '2']
    clabels = ['C0\nwell-supplied\n(n=42)', 'C1\naffluent, high\nadoption (n=81)',
               'C2\nlower-income\nmajority (n=295)']
    colr = [BLUE, ORANGE, GREEN]
    feats = [('mean_ev_per_1000_households', 'Adoption\n(EVs / 1,000 hh)', '{:.0f}'),
             ('mean_median_income', 'Median income\n($)', '${:,.0f}'),
             ('mean_renter_share', 'Renter share', '{:.2f}'),
             ('mean_ports_per_1000_households', 'Public ports\n(/ 1,000 hh)', '{:.1f}')]
    fig, axes = plt.subplots(1, 4, figsize=(13.4, 4.9), gridspec_kw={'wspace': 0.55})
    x = range(3)
    for ax, (key, title, fmt) in zip(axes, feats):
        vals = [cp[k][key] for k in order]
        ax.bar(x, vals, color=colr, width=0.7)
        top = max(vals) * 1.18
        for xi, v in zip(x, vals):
            ax.text(xi, v + max(vals) * 0.02, fmt.format(v), ha='center', va='bottom',
                    fontsize=12.5, fontweight='bold')
        ax.set_ylim(0, top)
        ax.set_xlim(-1.05, 2.6)  # extra left pad so the C0 bar's value label clears the y-axis
        ax.set_title(title, fontsize=15)
        ax.set_xticks(list(x))
        ax.set_xticklabels(['C0', 'C1', 'C2'], fontsize=13)
        ax.tick_params(axis='y', labelsize=11)
        for s in ('top', 'right'):
            ax.spines[s].set_visible(False)
    legtxt = ('C0 = well-supplied (n=42)   ·   C1 = affluent, high adoption (n=81)   ·   '
              'C2 = lower-income majority (n=295)        candidate-underserved: '
              f"C1 {bc['1']['n_candidate_underserved']} ({bc['1']['n_also_equity_flagged']} equity), "
              f"C2 {bc['2']['n_candidate_underserved']} ({bc['2']['n_also_equity_flagged']} equity)")
    fig.suptitle('K-Means, k=3 by silhouette (0.40 vs %.2f at k=2, %.2f at k=4) · each feature on its '
                 'own axis' % (ks[2], ks[4]), fontsize=15.5, y=1.03)
    fig.text(0.5, -0.02, legtxt, ha='center', va='top', fontsize=12, color=DARK)
    fig.subplots_adjust(bottom=0.12)
    save(fig, 'chart_clusters.png')


# ---------------------------------------------------------------------------
def chart_model_matrix():
    """Table-style graphic of the actual tested regression configurations."""
    d = json.load(open(ROOT / 'results' / 'best_config.json'))
    ex = {e['name']: e for e in d['experiments']}
    sel = d['selection']['selected_candidate']
    rows = [
        ('baseline_mean', 'Mean baseline', 'DummyRegressor', 'none', 'predict training mean'),
        ('baseline_income_only', 'Income-only', 'Linear (OLS)', 'income', 'single-feature reference'),
        ('ridge_all_features', 'Ridge · 4 feat', 'Ridge (L2)', 'all 4', 'linear + regularization'),
        ('ridge_income_renter', 'Ridge · 2 feat', 'Ridge (L2)', 'income, renter', 'drop weak size features'),
        ('ridge_all_log_skewed', 'Ridge · log', 'Ridge (L2)', 'all 4 (log pop/hh)', 'tame skew in size vars'),
        ('rf_all_features', 'RF · 4 feat', 'Random Forest', 'all 4', 'nonlinear interactions'),
        ('rf_income_renter', 'RF · 2 feat  \u2605', 'Random Forest', 'income, renter', 'SELECTED \u2014 parsimony'),
        ('rf_mean_impute', 'RF · mean-impute', 'Random Forest', 'all 4', 'imputation sensitivity'),
    ]
    fig, ax = plt.subplots(figsize=(13.2, 5.6)); ax.axis('off')
    headers = ['Configuration', 'Model', 'Features', 'Why we tested it', 'Nested MAE']
    colx = [0.02, 0.26, 0.44, 0.63, 0.90]
    yrow = 0.90
    for h, cx in zip(headers, colx):
        ax.text(cx, yrow, h, fontsize=14, fontweight='bold', color=NAVY, transform=ax.transAxes)
    yrow -= 0.015
    ax.plot([0.0, 1.0], [yrow, yrow], color=NAVY, lw=1.5, transform=ax.transAxes)
    for name, cfg, model, feat, why in rows:
        yrow -= 0.108
        sel_row = name == sel
        fc = '#fdeee6' if sel_row else 'none'
        if sel_row:
            ax.add_patch(plt.Rectangle((0.0, yrow - 0.03), 1.0, 0.1, transform=ax.transAxes,
                         fc=fc, ec='none', zorder=0))
        mae = ex[name]['nested_outer_MAE_mean']; sd = ex[name]['nested_outer_MAE_std']
        bold = sel_row
        ax.text(colx[0], yrow, cfg, fontsize=12.5, fontweight='bold' if bold else 'normal',
                color=(ORANGE if sel_row else DARK), transform=ax.transAxes)
        ax.text(colx[1], yrow, model, fontsize=12, color=DARK, transform=ax.transAxes)
        ax.text(colx[2], yrow, feat, fontsize=12, color=DARK, transform=ax.transAxes)
        ax.text(colx[3], yrow, why, fontsize=12, color=DARK, transform=ax.transAxes)
        ax.text(colx[4], yrow, f'{mae:.2f} \u00b1 {sd:.2f}', fontsize=12,
                fontweight='bold' if bold else 'normal', color=DARK, transform=ax.transAxes)
    ax.text(0.02, yrow - 0.09, 'Shared fixed protocol: target = EVs/1,000 hh · median imputation by '
            'default (RF mean-impute is the one sensitivity variant) · scale for linear models (trees '
            'need none) · nested ZIP3 CV. Ridge grid: alpha \u2208 {0.1 \u2026 300}. RF grid: '
            'trees {200,400}, depth {4,6,None}, min-leaf {1,3,5}.',
            fontsize=11.5, color=GREY, transform=ax.transAxes, wrap=True)
    save(fig, 'chart_model_matrix.png')


# ---------------------------------------------------------------------------
def _fbox(ax, x, y, w, h, fc, ec='none', lw=0):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0.02',
                                fc=fc, ec=ec, lw=lw))


def _arrow(ax, x0, y0, x1, y1, color=GREY, lw=2.2):
    ax.annotate('', xy=(x1, y1), xytext=(x0, y0),
                arrowprops=dict(arrowstyle='-|>', lw=lw, color=color))


def _tree(ax, cx, cy, s=0.26, color=GREEN):
    """A tiny decision-tree glyph: root splits to two children, each to two leaves."""
    root = (cx, cy + s)
    l1 = (cx - s, cy); r1 = (cx + s, cy)
    leaves = [(cx - 1.5 * s, cy - s), (cx - 0.5 * s, cy - s),
              (cx + 0.5 * s, cy - s), (cx + 1.5 * s, cy - s)]
    for a, b in [(root, l1), (root, r1), (l1, leaves[0]), (l1, leaves[1]),
                 (r1, leaves[2]), (r1, leaves[3])]:
        ax.plot([a[0], b[0]], [a[1], b[1]], color=color, lw=1.4, zorder=1)
    ax.scatter(*root, s=42, color=color, zorder=2)
    ax.scatter(*zip(l1, r1), s=30, color=color, zorder=2)
    for lf in leaves:
        ax.scatter(*lf, s=22, color=color, zorder=2)


def chart_model_workflow():
    """Slide 7 — two clearly separated workflows for the SELECTED model.

    TOP  = Prediction pipeline: features -> preprocessing -> Random Forest -> predicted adoption.
    BOTTOM = Evaluation procedure: geographic grouping -> nested CV & selection -> held-out test.
    All values verified against results/best_config.json (rf_income_renter, 400 trees,
    min_samples_leaf=5, max_depth=None; 418 cohort / 329 train (13 groups) / 89 test (4 groups);
    outer=5, inner=4)."""
    fig, ax = plt.subplots(figsize=(13.3, 7.1))
    ax.set_xlim(0, 13.3); ax.set_ylim(0, 7.1); ax.axis('off')

    # ===== TOP band: PREDICTION PIPELINE ==================================
    _fbox(ax, 0.1, 3.95, 13.1, 3.0, '#eef3f7', ec=BLUE, lw=1.6)
    ax.text(0.35, 6.66, 'PREDICTION PIPELINE  ·  the selected Random Forest', fontsize=15.5,
            fontweight='bold', color=NAVY)

    yb = 5.18  # row baseline for the pipeline boxes (raised to clear a caption lane below)
    # 1. Input features
    _fbox(ax, 0.35, yb - 0.55, 2.35, 1.5, BLUE)
    ax.text(1.525, yb + 0.5, 'INPUT FEATURES', ha='center', fontsize=11, fontweight='bold', color=WHITE)
    ax.text(1.525, yb + 0.02, 'median income\nrenter share\n(2 predictors)', ha='center', va='center',
            fontsize=11.5, color=WHITE)
    _arrow(ax, 2.75, yb + 0.2, 3.15, yb + 0.2)

    # 2. Preprocessing
    _fbox(ax, 3.2, yb - 0.55, 2.7, 1.5, '#dbe7f0', ec=BLUE, lw=1.2)
    ax.text(4.55, yb + 0.5, 'PREPROCESSING', ha='center', fontsize=11, fontweight='bold', color=NAVY)
    ax.text(4.55, yb - 0.02, 'median imputation\n(fit on training fold only)\nno scaling for trees',
            ha='center', va='center', fontsize=10.5, color=DARK)
    _arrow(ax, 5.95, yb + 0.2, 6.35, yb + 0.2)

    # 3. Random Forest (trees + averaging)
    _fbox(ax, 6.4, yb - 0.72, 3.75, 1.75, '#e7f1ec', ec=GREEN, lw=1.4)
    ax.text(8.275, yb + 0.78, 'RANDOM FOREST · 400 trees', ha='center', fontsize=11.5,
            fontweight='bold', color=GREEN)
    for k, cx in enumerate((7.15, 8.0, 8.85)):
        _tree(ax, cx, yb + 0.12, s=0.2)
    ax.text(9.75, yb + 0.12, '…', ha='center', va='center', fontsize=20, color=GREEN)
    ax.text(8.275, yb - 0.48, 'min 5 samples/leaf · depth unrestricted · predictions averaged',
            ha='center', fontsize=9.3, color=DARK)
    _arrow(ax, 10.2, yb + 0.2, 10.6, yb + 0.2)

    # 4. Output
    _fbox(ax, 10.65, yb - 0.55, 2.5, 1.5, NAVY)
    ax.text(11.9, yb + 0.56, 'PREDICTED', ha='center', fontsize=11, fontweight='bold', color=WHITE)
    ax.text(11.9, yb + 0.05, 'EV adoption rate\n(registered EVs /\n1,000 households)', ha='center',
            va='center', fontsize=10.5, color=WHITE)
    ax.text(6.7, 4.33, 'Random Forest can capture nonlinear patterns and feature interactions. '
            'Its improvement over simpler models was modest.',
            ha='center', va='center', fontsize=10, color=DARK, style='italic')
    ax.text(6.7, 4.06, 'Output = existing adoption — NOT unmet demand, utilization, or the priority score.',
            ha='center', va='center', fontsize=10, color=NAVY, style='italic', fontweight='bold')

    # ===== BOTTOM band: EVALUATION PROCEDURE ==============================
    _fbox(ax, 0.1, 0.7, 13.1, 3.0, '#fbf1ea', ec=ORANGE, lw=1.6)
    ax.text(0.35, 3.42, 'EVALUATION PROCEDURE  ·  geographic nested cross-validation', fontsize=15.5,
            fontweight='bold', color='#9c4a12')

    ye = 1.95
    # 1. Geographic grouping
    _fbox(ax, 0.35, ye - 0.55, 2.9, 1.55, '#f3ddcb', ec=ORANGE, lw=1.2)
    ax.text(1.8, ye + 0.56, 'GEOGRAPHIC GROUPING', ha='center', fontsize=10.5, fontweight='bold', color='#9c4a12')
    ax.text(1.8, ye - 0.02, '418-ZCTA cohort\ngrouped by ZIP3\n(whole groups never split)',
            ha='center', va='center', fontsize=10.5, color=DARK)
    _arrow(ax, 3.3, ye + 0.2, 3.7, ye + 0.2, color='#9c4a12')

    # 2. Split: train vs held-out test
    _fbox(ax, 3.75, ye + 0.12, 3.05, 0.78, BLUE)
    ax.text(5.275, ye + 0.5, 'TRAIN  329 ZCTAs · 13 ZIP3 groups', ha='center', va='center',
            fontsize=10, color=WHITE, fontweight='bold')
    _fbox(ax, 3.75, ye - 0.72, 3.05, 0.72, ORANGE)
    ax.text(5.275, ye - 0.36, 'Held-out TEST  89 · 4 groups\n(scored once, at the end)', ha='center',
            va='center', fontsize=9.3, color=WHITE, fontweight='bold')
    _arrow(ax, 6.85, ye + 0.5, 7.25, ye + 0.5, color='#9c4a12')

    # 3. Nested CV & selection
    _fbox(ax, 7.3, ye - 0.72, 3.55, 1.75, '#f3ddcb', ec=ORANGE, lw=1.2)
    ax.text(9.075, ye + 0.78, 'NESTED CV & SELECTION', ha='center', fontsize=10.5, fontweight='bold', color='#9c4a12')
    # outer folds glyph (5)
    for i in range(5):
        c = ORANGE if i == 0 else '#cdd9e3'
        ax.add_patch(plt.Rectangle((7.55 + i * 0.3, ye + 0.26), 0.26, 0.3, fc=c, ec='white', lw=0.6))
    ax.text(9.2, ye + 0.41, 'outer ×5 → error', ha='left', va='center', fontsize=9, color=DARK)
    # inner folds glyph (4)
    for j in range(4):
        c = GREEN if j == 0 else '#cdd9e3'
        ax.add_patch(plt.Rectangle((7.55 + j * 0.3, ye - 0.2), 0.26, 0.3, fc=c, ec='white', lw=0.6))
    ax.text(8.8, ye - 0.05, 'inner ×4 → tuning', ha='left', va='center', fontsize=9, color=DARK)
    ax.text(9.075, ye - 0.58, 'preprocess + tune INSIDE folds', ha='center', fontsize=8.8,
            color=DARK, style='italic')
    _arrow(ax, 10.85, ye + 0.2, 11.25, ye + 0.2, color='#9c4a12')

    # 4. Held-out test score
    _fbox(ax, 11.3, ye - 0.55, 1.85, 1.5, '#9c4a12')
    ax.text(12.225, ye + 0.5, 'HELD-OUT', ha='center', fontsize=10, fontweight='bold', color=WHITE)
    ax.text(12.225, ye - 0.02, 'single final\nscore\n(once)', ha='center', va='center',
            fontsize=10, color=WHITE)

    # ===== Bottom takeaway ===============================================
    ax.text(6.65, 0.28, 'Training-fold preprocessing and geographic validation reduce leakage and '
            'overly optimistic evaluation.', ha='center', fontsize=11.5, fontweight='bold', color=NAVY)

    fig.subplots_adjust(left=0.01, right=0.99, top=0.99, bottom=0.01)
    save(fig, 'chart_model_workflow.png')


# ---------------------------------------------------------------------------
def chart_ranking_formula():
    """Composite need-ranking methodology: three percentile components -> weighted score -> tiers."""
    fig, ax = plt.subplots(figsize=(13.0, 5.0))
    ax.set_xlim(0, 10); ax.set_ylim(0, 6); ax.axis('off')
    comps = [('DEMAND', 'observed EV adoption\nper 1,000 households', '0.33', BLUE),
             ('ACCESS', 'public-charging scarcity\n1 \u2212 pctile_rank(ports/1,000 hh)', '0.34', ORANGE),
             ('EQUITY', 'mean of renter-share rank\n& (1 \u2212 income rank)', '0.33', GREEN)]
    y = 4.3
    for i, (name, desc, w, col) in enumerate(comps):
        x = 0.4 + i * 3.25
        b = FancyBboxPatch((x, y), 2.9, 1.3, boxstyle='round,pad=0.05', fc=col, ec='none')
        ax.add_patch(b)
        ax.text(x + 1.45, y + 0.95, name, ha='center', va='center', fontsize=17, fontweight='bold', color=WHITE)
        ax.text(x + 1.45, y + 0.45, desc, ha='center', va='center', fontsize=12.5, color=WHITE)
        ax.text(x + 1.45, y - 0.3, f'weight {w}', ha='center', va='center', fontsize=13, fontweight='bold', color=DARK)
    ax.annotate('', xy=(5.0, 3.1), xytext=(5.0, 3.9), arrowprops=dict(arrowstyle='-|>', lw=2, color=GREY))
    ax.text(5.15, 3.5, 'each component = percentile-rank over the 418-ZCTA cohort (0\u20131)',
            ha='left', va='center', fontsize=12.5, color=DARK)
    sb = FancyBboxPatch((1.4, 1.5), 7.2, 1.1, boxstyle='round,pad=0.05', fc=NAVY, ec='none')
    ax.add_patch(sb)
    ax.text(5.0, 2.25, 'Composite score   S = 0.33\u00b7D + 0.34\u00b7A + 0.33\u00b7E', ha='center', va='center',
            fontsize=16, fontweight='bold', color=WHITE)
    ax.text(5.0, 1.75, 'ranked into 5 priority tiers  \u2192  tier 1 = 84 ZCTAs', ha='center', va='center',
            fontsize=13.5, color='#d8e2ec')
    ax.text(5.0, 0.7, 'Statewide ZCTA weights 0.33 / 0.34 / 0.33  \u2014  distinct from the H3 screening '
            'weights 0.40 / 0.35 / 0.25', ha='center', va='center', fontsize=12.5, color=ORANGE, style='italic')
    save(fig, 'chart_ranking.png')


if __name__ == '__main__':
    chart_regression()
    chart_equity()
    chart_urban_rural()
    chart_clusters()
    chart_ranking_formula()
    chart_model_matrix()
    chart_model_workflow()
    print('charts done')
