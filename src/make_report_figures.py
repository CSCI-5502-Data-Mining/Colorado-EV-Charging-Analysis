"""Publication figures F1-F3 for the final ACM report (report/figures/).

Reads ONLY committed outputs; fits nothing and recomputes no frozen ranking:
  F1  need_ranking_report.json                      equity trade-off, full priority groups
  F2  urban_rural_affordability_report.json         port density vs zero-supply prevalence
  F3  site_selection/boulder_county/*               Preliminary H3 Screening Rank map

Sized for an ACM sigconf column (3.33 in) with text >= 6 pt, vector PDF plus a
300-dpi PNG, and a colour-blind-safe palette with hatching so the figures also
read in grayscale.

    python src/make_report_figures.py            # all three
    python src/make_report_figures.py --only F1
"""
from __future__ import annotations

import argparse
import json

import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.collections import PolyCollection  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

from modeling_common import PROCESSED, ROOT, repo_relative  # noqa: E402

OUT = ROOT / 'report' / 'figures'
COL_W = 3.33            # ACM sigconf single-column width, inches
BLUE, ORANGE, GREY = '#0072B2', '#D55E00', '#555555'

plt.rcParams.update({
    'font.size': 6.5, 'axes.titlesize': 7, 'axes.labelsize': 6.5, 'xtick.labelsize': 6.2, 'ytick.labelsize': 6.2,
    'legend.fontsize': 6, 'axes.linewidth': 0.6, 'xtick.major.width': 0.5, 'ytick.major.width': 0.5,
    'pdf.fonttype': 42, 'ps.fonttype': 42, 'savefig.bbox': 'tight', 'savefig.pad_inches': 0.03,
})


def _save(fig, name: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f'{name}.pdf')
    fig.savefig(OUT / f'{name}.png', dpi=300)
    plt.close(fig)
    print('wrote', repo_relative(OUT / f'{name}.pdf'))


# ---------------------------------------------------------------------------
def figure_f1() -> None:
    """Equity trade-off: access-only zero-supply group vs composite top tier (full groups, not top-N)."""
    rep = json.load(open(PROCESSED / 'need_ranking_report.json'))
    ec, sz = rep['equity_comparison'], rep['equity_comparison']['group_sizes']
    groups = [('access_only_zero_supply_group', f"Access-only\nzero-supply group\n(n = {sz['access_zero_supply_group']})"),
              ('composite_tier1_full', f"Composite\ntop tier\n(n = {sz['composite_tier1']})")]
    ref = ec['cohort_overall']
    fig, ax = plt.subplots(figsize=(COL_W, 2.15))
    w = 0.34
    for i, (key, _) in enumerate(groups):
        for j, (field, color, hatch, lab) in enumerate((('share_lower_income', BLUE, '', 'Lower-income share'),
                                                        ('share_renter_heavy', ORANGE, '////', 'Renter-heavy share'))):
            v = ec[key][field]
            x = i + (j - 0.5) * w
            ax.bar(x, v, w * 0.92, color=color, hatch=hatch, edgecolor='white' if hatch else color, linewidth=0.0,
                   label=lab if i == 0 else None)
            ax.text(x, v + 0.015, f'{v:.0%}', ha='center', va='bottom', fontsize=6.8, fontweight='bold')
    # Both shares are 50% for the whole cohort by construction (median split).
    ax.axhline(ref['share_lower_income'], color=GREY, lw=0.7, ls=':')
    ax.text(2.02, ref['share_lower_income'] + 0.012, f"all {ref['n']} ZCTAs:\n{ref['share_lower_income']:.0%} each",
            ha='right', va='bottom', fontsize=5.6, color=GREY)
    ax.set_xticks(range(len(groups)))
    ax.set_xticklabels([g[1] for g in groups])
    ax.set_xlim(-0.55, 2.05)
    ax.set_ylim(0, 0.85)
    ax.set_ylabel('Share of ZCTAs in the group')
    ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    ax.legend(loc='upper left', frameon=False, ncol=1, bbox_to_anchor=(0.0, 1.02))
    for s in ('top', 'right'):
        ax.spines[s].set_visible(False)
    _save(fig, 'F1_equity_tradeoff')


# ---------------------------------------------------------------------------
def figure_f2() -> None:
    """Urban/rural: similar total port density, very different zero-supply prevalence."""
    rep = json.load(open(PROCESSED / 'urban_rural_affordability_report.json'))
    cb = rep['charging_by_urban_class']
    order = [('urban_dominant', 'Urban'), ('mixed', 'Mixed'), ('rural_dominant', 'Rural')]
    n_lab = [f"{lab}\n$n$={cb[k]['n_zctas_usable_supply']}" for k, lab in order]
    fig, (a, b) = plt.subplots(1, 2, figsize=(COL_W, 2.0), gridspec_kw={'wspace': 0.62})
    x = np.arange(3)
    dens = [cb[k]['ports_per_1000_hh_all'] for k, _ in order]
    a.bar(x, dens, 0.62, color=BLUE)
    for xi, v in zip(x, dens):
        a.text(xi, v + 0.06, f'{v:.2f}', ha='center', va='bottom', fontsize=6.4, fontweight='bold')
    a.set_ylim(0, 4.6)
    a.set_ylabel('Public ports per 1,000 households')
    a.set_title('(a) Port density', loc='left', fontsize=6.8)

    zero = [cb[k]['share_zero_supply'] for k, _ in order]
    b.bar(x, zero, 0.62, color=ORANGE, hatch='////', edgecolor='white', linewidth=0)
    for xi, v in zip(x, zero):
        b.text(xi, v + 0.015, f'{v:.0%}', ha='center', va='bottom', fontsize=6.4, fontweight='bold')
    floor = [cb[k]['share_zero_supply_by_household_floor']['500'] for k, _ in order]
    b.plot(x, floor, linestyle='none', marker='D', mfc='white', mec='black', mew=0.7, ms=3.3,
           label='ZCTAs with\n$\\geq$500 households')
    b.set_ylim(0, 0.86)
    b.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0, decimals=0))
    b.set_ylabel('ZCTAs with zero public ports')
    b.set_title('(b) Zero-supply prevalence', loc='left', fontsize=6.8)
    b.legend(loc='upper left', frameon=False, fontsize=5.6, handletextpad=0.2, borderaxespad=0.1)
    for ax in (a, b):
        ax.set_xticks(x)
        ax.set_xticklabels(n_lab)
        for s in ('top', 'right'):
            ax.spines[s].set_visible(False)
    _save(fig, 'F2_urban_rural')


# ---------------------------------------------------------------------------
def figure_f3(area: str = 'boulder_county') -> None:
    """One readable county map of the committed (straight-line) Preliminary H3 Screening Rank."""
    import geopandas as gpd
    import h3

    d = PROCESSED / 'site_selection' / area
    cells = pd.read_csv(d / 'h3_screening_r9.csv', low_memory=False)
    cells['eligible'] = cells['eligible'].astype(str).str.lower().eq('true')
    e = cells[cells['eligible']].copy()
    bnd = gpd.read_file(d / 'study_area_boundary.geojson').to_crs(4326)
    stn = gpd.read_file(d / 'public_stations_r9.geojson').to_crs(4326)

    lat0, lon0 = float(e['center_lat'].mean()), float(e['center_lon'].mean())
    kx, ky = 111.32 * np.cos(np.radians(lat0)), 110.57

    def xy(lon, lat):
        return (np.asarray(lon) - lon0) * kx, (np.asarray(lat) - lat0) * ky

    polys = []
    for c in e['h3_index']:
        ring = h3.cell_to_boundary(c)                  # ((lat, lng), ...)
        ll = np.array(ring)
        px, py = xy(ll[:, 1], ll[:, 0])
        polys.append(np.c_[px, py])
    groups = e['priority_group'].astype(int).to_numpy()
    shades = {1: '#4d004b', 2: '#88419d', 3: '#8c96c6', 4: '#bfd3e6', 5: '#edf8fb'}
    fc = [shades[g] for g in groups]

    fig, ax = plt.subplots(figsize=(COL_W, 2.85))
    for geom in bnd.geometry:                         # county fill = "not ranked" (ineligible) background
        for part in (geom.geoms if geom.geom_type == 'MultiPolygon' else [geom]):
            bx, by = xy(*part.exterior.xy)
            ax.fill(bx, by, facecolor='#e6e6e6', edgecolor='none', zorder=1)
    ax.add_collection(PolyCollection(polys, facecolors=fc, edgecolors='none', linewidths=0, rasterized=True, zorder=2))
    for geom in bnd.geometry:
        for part in (geom.geoms if geom.geom_type == 'MultiPolygon' else [geom]):
            bx, by = xy(*part.exterior.xy)
            ax.plot(bx, by, color='black', lw=0.6, zorder=3)
    # Frame the WHOLE county so the large unranked (ineligible) area is visible, not cropped away.
    bxs, bys = xy(*np.array([(g.bounds[0], g.bounds[1]) for g in bnd.geometry]).T)
    bxe, bye = xy(*np.array([(g.bounds[2], g.bounds[3]) for g in bnd.geometry]).T)
    pad = 1.5
    x0, x1, y0, y1 = bxs.min() - pad, bxe.max() + pad, bys.min() - pad, bye.max() + pad
    sx, sy = xy(stn.geometry.x, stn.geometry.y)
    keep = (sx > x0) & (sx < x1) & (sy > y0) & (sy < y1)
    ax.scatter(sx[keep], sy[keep], s=3.2, c='#e69f00', edgecolors='black', linewidths=0.25, zorder=5)
    ax.set_xlim(x0, x1)
    ax.set_ylim(y0, y1)
    ax.set_aspect('equal')
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_linewidth(0.5)
    # scale bar, lower-left; the legend goes upper-left over the empty, unranked mountains
    bx0, by0 = x0 + 1.5, y0 + 1.6
    ax.plot([bx0, bx0 + 10], [by0, by0], color='black', lw=1.2, zorder=6)
    ax.text(bx0 + 5, by0 + 0.5, '10 km', ha='center', va='bottom', fontsize=6, zorder=6)

    bands = (e.groupby('priority_group')['screening_rank'].agg(['min', 'max', 'size'])
             .reset_index().astype({'priority_group': int}))
    handles = [Patch(facecolor=shades[int(r.priority_group)], edgecolor='#666666', linewidth=0.3,
                     label=f"Group {int(r.priority_group)}: ranks {int(r['min']):,}\u2013{int(r['max']):,}")
               for _, r in bands.iterrows()]
    handles.append(Patch(facecolor='#e6e6e6', edgecolor='#666666', linewidth=0.3, label='Ineligible (not ranked)'))
    handles.append(Line2D([], [], marker='o', ls='none', mfc='#e69f00', mec='black', mew=0.3, ms=3,
                          label='Existing public station'))
    ax.legend(handles=handles, loc='upper left', bbox_to_anchor=(0.0, 1.0), fontsize=5.4, frameon=True,
              framealpha=0.95, edgecolor='#999999', borderpad=0.35, labelspacing=0.25, handlelength=1.1,
              title=f"Boulder County: {len(e):,} ranked cells\n(group 1 = highest screening priority)",
              title_fontsize=5.4)
    ax.get_legend().get_frame().set_linewidth(0.4)
    _save(fig, 'F3_h3_boulder_county')
    print('  F3 cells ranked:', len(e), '| priority bands:', bands.to_dict('records'))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--only', choices=['F1', 'F2', 'F3'])
    a = ap.parse_args()
    for name, fn in (('F1', figure_f1), ('F2', figure_f2), ('F3', figure_f3)):
        if a.only in (None, name):
            fn()


if __name__ == '__main__':
    main()
