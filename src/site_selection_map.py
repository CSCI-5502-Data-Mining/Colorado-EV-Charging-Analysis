"""Static inspection map for H3 site-selection Phase 1 (figure 16).

Panels: (a) frozen Milestone 3 priority tiers around the pilots, then one panel
per pilot / QA ZCTA with 2020 Census block context (occupied housing units per
km2 of land, block level), H3 cell outlines, neighbouring ZCTA boundaries, and
existing public AFDC stations. Plotted in EPSG:26913 (UTM 13N, metres).

The block shading is Census context at block resolution; it is not an H3
estimate, and no panel ranks or recommends a site.
"""
from __future__ import annotations

import sys
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.colors import BoundaryNorm, ListedColormap  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plot_style import apply_web_style  # noqa: E402

PLOT_CRS = 'EPSG:26913'
TIER_COLORS = {1: '#7a0177', 2: '#c51b8a', 3: '#f768a1', 4: '#fbb4b9', 5: '#feebe2'}
DENSITY_BINS = [0, 1, 50, 250, 1000, 2500, 1e9]
DENSITY_COLORS = ['#ffffff', '#f0f0f0', '#d9d9d9', '#bdbdbd', '#969696', '#636363']
DENSITY_LABELS = ['0', '1-50', '50-250', '250-1,000', '1,000-2,500', '2,500+']


def _extent(geom, pad_frac=0.12, min_pad=1500):
    minx, miny, maxx, maxy = geom.bounds
    pad = max(min_pad, pad_frac * max(maxx - minx, maxy - miny))
    return minx - pad, maxx + pad, miny - pad, maxy + pad


def _stations(ax, st, ext):
    x0, x1, y0, y1 = ext
    s = st.cx[x0:x1, y0:y1]
    dc = s[s['dcfc_ports'].fillna(0) > 0]
    l2 = s[(s['dcfc_ports'].fillna(0) == 0) & (s['l2_ports'].fillna(0) > 0)]
    other = s[~s.index.isin(dc.index) & ~s.index.isin(l2.index)]
    if len(l2):
        l2.plot(ax=ax, marker='o', color='#1b9e77', markersize=26, edgecolor='black', linewidth=0.5, zorder=6)
    if len(dc):
        dc.plot(ax=ax, marker='^', color='#d95f02', markersize=60, edgecolor='black', linewidth=0.6, zorder=7)
    if len(other):
        other.plot(ax=ax, marker='x', color='black', markersize=24, linewidth=1, zorder=6)
    return len(s)


def draw(path, joined, zlayer, cells, stations, blocks, sel, summ, zctas_all=None):
    apply_web_style()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    zr = joined[joined['polygon_matched']].to_crs(PLOT_CRS)
    zl = zlayer.to_crs(PLOT_CRS)
    sl = sel.to_crs(PLOT_CRS)
    ce = cells.to_crs(PLOT_CRS)
    st = stations.to_crs(PLOT_CRS)
    bl = blocks.to_crs(PLOT_CRS)
    order = list(sel.loc[sel['pilot_role'] == 'pilot', 'zcta']) + \
        list(sel.loc[sel['pilot_role'] != 'pilot', 'zcta'])

    fig, axes = plt.subplots(2, 3, figsize=(20, 14.5))
    axes = axes.ravel()

    # (a) overview of frozen tiers
    ax = axes[0]
    ext = _extent(shapely_union(sl.geometry), pad_frac=0.08, min_pad=12000)
    if zctas_all is not None:
        za = zctas_all.to_crs(PLOT_CRS).cx[ext[0]:ext[1], ext[2]:ext[3]]
        za.simplify(80).plot(ax=ax, facecolor='white', edgecolor='#bbb', linewidth=0.3)
    view = zr.cx[ext[0]:ext[1], ext[2]:ext[3]].copy()
    view['geometry'] = view.simplify(80)
    for t, c in TIER_COLORS.items():
        part = view[view['tier_composite'] == t]
        if len(part):
            part.plot(ax=ax, color=c, edgecolor='white', linewidth=0.3)
    for r in sl.itertuples():
        style = dict(edgecolor='#00bfff', linewidth=2.6) if r.pilot_role == 'pilot' else \
            dict(edgecolor='#ff7f00', linewidth=2.2, linestyle='--')
        sl[sl['zcta'] == r.zcta].plot(ax=ax, facecolor='none', **style)
        c = r.geometry.representative_point()
        ax.annotate(r.zcta, (c.x, c.y), xytext=(8, 8), textcoords='offset points', fontsize=12,
                    weight='bold', bbox=dict(boxstyle='round,pad=0.2', fc='white', alpha=0.85))
    ax.set_xlim(ext[0], ext[1])
    ax.set_ylim(ext[2], ext[3])
    ax.set_title('(a) Frozen M3 composite tiers (ranked ZCTAs)')
    ax.legend(handles=[Patch(color=c, label=f'Tier {t}') for t, c in TIER_COLORS.items()] +
              [Patch(facecolor='white', edgecolor='#bbb', label='not ranked'),
               Line2D([], [], color='#00bfff', lw=2.6, label='pilot ZCTA'),
               Line2D([], [], color='#ff7f00', lw=2.2, ls='--', label='special-use QA')],
              loc='upper right', fontsize=10, framealpha=0.92)

    # (b..e) per-ZCTA panels
    cmap = ListedColormap(DENSITY_COLORS)
    norm = BoundaryNorm(DENSITY_BINS, cmap.N)
    s_idx = summ.set_index('zcta')
    for i, z in enumerate(order, start=1):
        ax = axes[i]
        geom = sl.loc[sl['zcta'] == z].geometry.iloc[0]
        ext = _extent(geom)
        b = bl.cx[ext[0]:ext[1], ext[2]:ext[3]]
        b.plot(ax=ax, column='occupied_units_per_land_km2', cmap=cmap, norm=norm, edgecolor='none',
               missing_kwds={'color': '#e8f1fa'})
        zl.cx[ext[0]:ext[1], ext[2]:ext[3]].boundary.plot(ax=ax, color='#555', linewidth=0.9)
        ce[ce['source_zcta'] == z].boundary.plot(ax=ax, color='#3182bd', linewidth=0.35, alpha=0.9)
        role = sl.loc[sl['zcta'] == z, 'pilot_role'].iloc[0]
        gpd_edge = '#ff7f00' if role != 'pilot' else 'black'
        sl[sl['zcta'] == z].boundary.plot(ax=ax, color=gpd_edge, linewidth=2.2,
                                         linestyle='--' if role != 'pilot' else '-')
        for n in zl.cx[ext[0]:ext[1], ext[2]:ext[3]].itertuples():
            if n.zcta == z:
                continue
            p = n.geometry.intersection(_box(ext)).representative_point()
            tier = '' if n.tier_composite != n.tier_composite else f'\nT{int(n.tier_composite)}'
            ax.annotate(f'{n.zcta}{tier}', (p.x, p.y), ha='center', fontsize=9, color='#333')
        _stations(ax, st, ext)
        r = s_idx.loc[z]
        head = f'({chr(97 + i)}) {z}'
        if role == 'pilot':
            head += f' pilot, M3 tier {int(r.tier_composite)} (rank {int(r.rank_composite)})'
        else:
            head += ' special-use QA, not a candidate'
        ax.set_title(f'{head}\n{int(r.n_cells)} H3 cells; stations inside {int(r.stations_inside_polygon)}, '
                     f'<=2 km outside {int(r.stations_outside_within_2km)}\n'
                     f'median distance to nearest station {r.nearest_any_km_median:.1f} km', fontsize=12)
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])

    # (f) legend + caveats
    ax = axes[5]
    ax.axis('off')
    handles = [Patch(facecolor=c, edgecolor='#999', label=f'{lab} occupied units / km2')
               for c, lab in zip(DENSITY_COLORS, DENSITY_LABELS)] + [
        Patch(facecolor='#e8f1fa', edgecolor='#999', label='no land area (water)'),
        Line2D([], [], color='#3182bd', lw=1, label='H3 res-9 cell outline (centre in ZCTA)'),
        Line2D([], [], color='black', lw=2.2, label='pilot ZCTA (2020 TIGER/Line)'),
        Line2D([], [], color='#555', lw=0.9, label='adjacent ZCTA (T = frozen M3 tier)'),
        Line2D([], [], marker='o', color='w', markerfacecolor='#1b9e77', markeredgecolor='k', ms=8,
               label='public station, Level 2 only'),
        Line2D([], [], marker='^', color='w', markerfacecolor='#d95f02', markeredgecolor='k', ms=10,
               label='public station with DC fast'),
        Line2D([], [], marker='x', color='k', ls='none', ms=8, label='public station, ports unknown/L1')]
    ax.legend(handles=handles, loc='upper left', fontsize=11, frameon=False,
              title='Census 2020 block context (PL 94-171 H1_002N)')
    ax.text(0, 0.02, 'H3 cells are analysis units, not buildable sites.\n'
            'No household counts are allocated to cells.\n'
            'Stations: AFDC 2026-10-15 snapshot (public, existing, electric).\n'
            'Distances are straight-line, not drive time.\n'
            'No grid-capacity or electrical-feasibility information.\n'
            'Tiers are the frozen Milestone 3 composite ranking.',
            transform=ax.transAxes, fontsize=11, va='bottom')
    for a in axes[:5]:
        a.set_xticks([])
        a.set_yticks([])
        a.set_aspect('equal')
    fig.suptitle('H3 site selection Phase 1 pilot: priority ZCTAs, H3 cells, Census context, public stations',
                 fontsize=17)
    fig.tight_layout(rect=(0, 0, 1, 0.97))
    fig.savefig(path, dpi=150)
    plt.close(fig)


def shapely_union(geoms):
    import shapely
    return shapely.union_all(list(geoms))


def _box(ext):
    from shapely.geometry import box
    return box(ext[0], ext[2], ext[1], ext[3])



DIST_BINS = [0, 0.5, 1, 2, 3, 5, 100]
DIST_COLORS = ['#eff3ff', '#c6dbef', '#9ecae1', '#6baed6', '#3182bd', '#08519c']
DIST_LABELS = ['< 0.5 km', '0.5-1 km', '1-2 km', '2-3 km', '3-5 km', '> 5 km']
RANK_COLORS = ['#7a0177', '#c51b8a', '#f768a1', '#fbb4b9', '#feebe2']
UNIT_BINS = [0, 100, 250, 500, 1000, 2000, 1e9]
UNIT_COLORS = ['#f7f7f7', '#d9f0d3', '#a6dba0', '#5aae61', '#1b7837', '#00441b']
UNIT_LABELS = ['< 100 (ineligible)', '100-250', '250-500', '500-1,000', '1,000-2,000', '2,000+']
EQ_BINS = [0, 0.2, 0.4, 0.6, 0.8, 1.0001]
EQ_COLORS = ['#fef0d9', '#fdcc8a', '#fc8d59', '#e34a33', '#b30000']


def draw_county_screening(path, label, county5070, zctas, munis, cells, stations, rep):
    """2x2 county map: (a) Preliminary H3 Screening Rank (quintiles of the
    within-county rank), (b) residential catchment, (c) distance to nearest
    existing public station with stations inside and just outside the county,
    (d) equity context with frozen Milestone 3 ZCTA tiers as labels."""
    import geopandas as gpd
    import numpy as np
    apply_web_style()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    cty = gpd.GeoSeries([county5070], crs='EPSG:5070').to_crs(PLOT_CRS)
    ext = _extent(cty.iloc[0], pad_frac=0.04, min_pad=1500)
    dx, dy = ext[1] - ext[0], ext[3] - ext[2]
    pw = 23 / 2 - 0.6
    ph = pw * dy / dx
    # Vertical layout in inches: figure title, two-line panel titles, legends below each panel, footer.
    top_in, gap_in, bottom_in = 1.45, 1.9, 1.6
    fig, axes = plt.subplots(2, 2, figsize=(23, 2 * ph + top_in + gap_in + bottom_in))
    axes = axes.ravel()
    ce = cells.to_crs(PLOT_CRS)
    el = ce[ce['eligible']]
    ne = ce[~ce['eligible']]
    st = stations.to_crs(PLOT_CRS).cx[ext[0]:ext[1], ext[2]:ext[3]]
    zl = zctas.to_crs(PLOT_CRS)
    ml = munis.to_crs(PLOT_CRS).cx[ext[0]:ext[1], ext[2]:ext[3]]
    s = rep['screening']
    n = s['n_ranked']
    below = dict(loc='upper center', bbox_to_anchor=(0.5, -0.01), ncol=3, framealpha=0.95, fontsize=10.5)

    def base(ax, show_inel=True):
        if show_inel and len(ne):
            ne.plot(ax=ax, color='#e6e6e6', edgecolor='none')
        cty.boundary.plot(ax=ax, color='black', linewidth=1.6)

    # (a) screening rank quintiles
    ax = axes[0]
    base(ax)
    import site_selection_rank as sr
    q = sr.priority_group(el['screening_rank'].to_numpy(), n).to_numpy(dtype=int)
    for k in range(1, sr.PRIORITY_GROUPS + 1):
        part = el[q == k]
        if len(part):
            part.plot(ax=ax, color=RANK_COLORS[k - 1], edgecolor='none')
    top = el[el['screening_rank'] <= 10]
    top.boundary.plot(ax=ax, color='black', linewidth=1.2)
    ax.set_title(f'(a) {rep["screening_label"]}: {n:,} eligible cells ranked within the county', fontsize=13.5)
    lab = [f'ranks {int((k - 1) * n / 5) + 1:,}-{int(k * n / 5):,}' for k in range(1, 6)]
    ax.legend(handles=[Patch(color=c, label=f'Q{k + 1}: {lab[k]}') for k, c in enumerate(RANK_COLORS)] +
              [Patch(facecolor='#e6e6e6', label='ineligible (low catchment / water)'),
               Patch(facecolor='none', edgecolor='black', label='top 10 cells')], **below)

    # (b) residential catchment
    ax = axes[1]
    cmap = ListedColormap(UNIT_COLORS)
    ubins = [0, s['min_catchment_occupied_units']] + UNIT_BINS[2:]
    ce.plot(ax=ax, column='catchment_occupied_units', cmap=cmap, norm=BoundaryNorm(ubins, cmap.N),
            edgecolor='none')
    cty.boundary.plot(ax=ax, color='black', linewidth=1.6)
    ml.boundary.plot(ax=ax, color='#2b8cbe', linewidth=0.6, linestyle=(0, (3, 2)))
    ax.set_title(f'(b) Residential catchment: 2020 occupied units within {s["catchment_radius_m"]} m of the cell '
                 f'centre\n(catchment measure; not households inside the cell)', fontsize=13)
    labels = [f'< {s["min_catchment_occupied_units"]} (ineligible)'] + UNIT_LABELS[1:]
    ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(UNIT_COLORS, labels)] +
              [Line2D([], [], color='#2b8cbe', lw=0.8, ls=(0, (3, 2)), label='municipal boundary (DOLA, context)')],
              **below)

    # (c) access gap
    ax = axes[2]
    base(ax)
    dmap = ListedColormap(DIST_COLORS)
    el.plot(ax=ax, column='nearest_any_km', cmap=dmap, norm=BoundaryNorm(DIST_BINS, dmap.N), edgecolor='none')
    _stations(ax, st, ext)
    sr_ = rep['stations']
    ax.set_title(f'(c) Distance from eligible cells to the nearest public station\n{sr_["inside_county"]} stations inside, '
                 f'{sr_["station_layer_outside_county"]} within 10 km outside (all counted)', fontsize=13)
    ax.legend(handles=[Patch(color=c, label=l) for c, l in zip(DIST_COLORS, DIST_LABELS)] +
              [Line2D([], [], marker='o', color='w', markerfacecolor='#1b9e77', markeredgecolor='k', ms=7,
                      label='Level 2 only'),
               Line2D([], [], marker='^', color='w', markerfacecolor='#d95f02', markeredgecolor='k', ms=9,
                      label='with DC fast')], **below)

    # (d) equity context + M3 tier labels
    ax = axes[3]
    base(ax)
    emap = ListedColormap(EQ_COLORS)
    el.plot(ax=ax, column='equity_score', cmap=emap, norm=BoundaryNorm(EQ_BINS, emap.N), edgecolor='none')
    zr = zl[~zl['sliver_overlap'].fillna(False).astype(bool)]
    zr.boundary.plot(ax=ax, color='#555', linewidth=0.6)
    box = _box(ext)
    for r in zr.itertuples():
        inside = r.geometry.intersection(cty.iloc[0])
        if inside.area < 4e6:
            continue
        p = inside.representative_point()
        t = 'NR' if r.tier_composite != r.tier_composite else f'T{int(r.tier_composite)}'
        ax.annotate(f'{r.zcta} {t}', (p.x, p.y), ha='center', va='center', fontsize=8.5,
                    bbox=dict(boxstyle='round,pad=0.1', fc='white', alpha=0.7, lw=0))
    ax.set_title('(d) Equity context score (assigned-ZCTA ACS 2020-2024)\nlabels: ZCTA and frozen M3 tier '
                 '(context only, not a score input)', fontsize=13)
    ax.legend(handles=[Patch(color=c, label=f'{EQ_BINS[i]:.1f}-{min(EQ_BINS[i + 1], 1):.1f}')
                       for i, c in enumerate(EQ_COLORS)], title='within-county percentile', **below)

    for ax in axes:
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_aspect('equal')
    w = s['weights']
    fig.suptitle(f'{label}: {rep["screening_label"]} (res {rep["h3_resolution"]}; weights demand {w["demand"]:.0%}, '
                 f'access gap {w["access"]:.0%}, equity {w["equity"]:.0%}, proposed, not validated)', fontsize=16,
                 y=1 - 0.3 / fig.get_figheight(), va='top')
    fig.text(0.5, 0.006, 'Preliminary screening for further study. H3 cells are analysis units, not confirmed or '
             'buildable sites. No road-network access, traffic or utilization evidence, or site/grid feasibility. '
             'County: TIGER/Line 2020. Stations: AFDC 2026-10-15.', ha='center', fontsize=10.5)
    H = fig.get_figheight()
    fig.subplots_adjust(left=0.008, right=0.992, top=1 - top_in / H, bottom=bottom_in / H, wspace=0.03,
                        hspace=gap_in / ph)
    fig.savefig(path, dpi=150)
    plt.close(fig)
