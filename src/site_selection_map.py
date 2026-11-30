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


def draw_study_area(path, label, area, zctas, munis, cells, stations, blocks, rep):
    """Three-panel H3 map for one study area (area geometry given in EPSG:5070).

    (a) frozen M3 tiers of every intersecting ZCTA + municipal boundaries + H3
    outlines; (b) 2020 block context + existing public stations (inside and
    neighbouring); (c) H3 cells shaded by straight-line distance to the nearest
    existing public station (descriptive, not a score).
    """
    import geopandas as gpd
    apply_web_style()
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    a = gpd.GeoSeries([area], crs='EPSG:5070').to_crs(PLOT_CRS)
    ag = a.iloc[0]
    ext = _extent(ag, pad_frac=0.06, min_pad=1500)
    dx, dy = ext[1] - ext[0], ext[3] - ext[2]
    # Wide extents (e.g. Denver) get a 2x2 grid so each true-scale panel stays legible.
    nrow, ncol = (1, 3) if dy / dx >= 0.8 else (2, 2)
    pw = 23 / ncol - 0.6
    ph = pw * dy / dx
    fig, axes = plt.subplots(nrow, ncol, figsize=(23, nrow * (ph + 2.9) + 1.3))
    axes = axes.ravel()
    if len(axes) == 4:
        axes[3].axis('off')
        zi, sr, hh = rep['zctas_intersecting'], rep['stations'], rep['h3']
        munis_txt = ', '.join(f'{m["municipality"]} {m["share_of_study_area"]:.0%}'
                              for m in rep['municipalities_intersecting'] if m['share_of_study_area'] >= 0.005)
        lines = [f'Definition: {rep["definition"]}',
                 f'Municipal make-up (DOLA): {munis_txt}; unincorporated '
                 f'{rep["unincorporated_share_of_study_area"]:.0%}.',
                 f'Intersecting ZCTAs (non-sliver): {zi["non_sliver"]}; by frozen M3 tier: '
                 + ', '.join(f'{k} {v}' for k, v in zi['by_tier_non_sliver'].items()) + '.',
                 f'H3 cells: {hh["cells"]:,}; cover {hh["share_of_zcta_covered_by_cells"]:.1%} of the area.',
                 f'Public stations inside: {sr["inside_study_area"]}; outside within 1 / 2 / 5 km: '
                 f'{sr["stations_outside_within_1km"]} / {sr["stations_outside_within_2km"]} / '
                 f'{sr["stations_outside_within_5km"]}.',
                 f'Cells whose nearest station lies outside the study area: '
                 f'{sr["cells_nearest_station_outside_study_area"]:,}.']
        import textwrap
        axes[3].text(0.02, 0.98, '\n\n'.join(textwrap.fill(t, 95) for t in lines), va='top', fontsize=12,
                     transform=axes[3].transAxes)
    below = dict(loc='upper center', bbox_to_anchor=(0.5, -0.01), ncol=2, framealpha=0.95)
    zl = zctas.to_crs(PLOT_CRS)
    ml = munis.to_crs(PLOT_CRS).cx[ext[0]:ext[1], ext[2]:ext[3]]
    ce = cells.to_crs(PLOT_CRS)
    st = stations.to_crs(PLOT_CRS).cx[ext[0]:ext[1], ext[2]:ext[3]]
    bl = blocks.to_crs(PLOT_CRS).cx[ext[0]:ext[1], ext[2]:ext[3]]

    # (a) tiers of all intersecting ZCTAs
    ax = axes[0]
    for t, c in TIER_COLORS.items():
        part = zl[zl['tier_composite'] == t]
        if len(part):
            part.plot(ax=ax, color=c, edgecolor='white', linewidth=0.6)
    nr = zl[zl['tier_composite'].isna()]
    if len(nr):
        nr.plot(ax=ax, facecolor='#f2f2f2', edgecolor='#999', hatch='//', linewidth=0.4)
    ml.boundary.plot(ax=ax, color='#2b8cbe', linewidth=0.9, linestyle=(0, (4, 2)))
    ce.boundary.plot(ax=ax, color='#444', linewidth=0.15, alpha=0.6)
    a.boundary.plot(ax=ax, color='black', linewidth=2.4)
    box = _box(ext)
    for r in zl.itertuples():
        if getattr(r, 'sliver_overlap', False):
            continue
        inside = r.geometry.intersection(ag)
        p = (inside if inside.area >= 1e6 else r.geometry.intersection(box)).representative_point()
        t = 'NR' if r.tier_composite != r.tier_composite else f'T{int(r.tier_composite)}'
        ax.annotate(f'{r.zcta}\n{t}', (p.x, p.y), ha='center', va='center', fontsize=9,
                    weight='bold' if getattr(r, 'is_anchor', False) else 'normal',
                    bbox=dict(boxstyle='round,pad=0.12', fc='white', alpha=0.7, lw=0))
    ax.set_title('(a) Frozen M3 composite tier of every intersecting ZCTA')
    ax.legend(handles=[Patch(color=c, label=f'Tier {t}') for t, c in TIER_COLORS.items()] +
              [Patch(facecolor='#f2f2f2', edgecolor='#999', hatch='//', label='not ranked (NR)'),
               Line2D([], [], color='black', lw=2.4, label='study area'),
               Line2D([], [], color='#2b8cbe', lw=0.9, ls=(0, (4, 2)), label='municipal boundary (DOLA)'),
               Line2D([], [], color='#444', lw=0.6, label='H3 res-9 cell')],
              fontsize=10, **below)

    # (b) block context + stations
    ax = axes[1]
    cmap = ListedColormap(DENSITY_COLORS)
    bl.plot(ax=ax, column='occupied_units_per_land_km2', cmap=cmap, norm=BoundaryNorm(DENSITY_BINS, cmap.N),
            edgecolor='none', missing_kwds={'color': '#e8f1fa'})
    zl.boundary.plot(ax=ax, color='#777', linewidth=0.6)
    ce.boundary.plot(ax=ax, color='#3182bd', linewidth=0.2, alpha=0.7)
    a.boundary.plot(ax=ax, color='black', linewidth=2.4)
    _stations(ax, st, ext)
    sr = rep['stations']
    ax.set_title(f'(b) 2020 block context and existing public stations\n{sr["inside_study_area"]} inside; '
                 f'{sr["stations_outside_within_2km"]} within 2 km outside', fontsize=13)
    ax.legend(handles=[Patch(facecolor=c, edgecolor='#999', label=f'{lab} occ. units/km2')
                       for c, lab in zip(DENSITY_COLORS, DENSITY_LABELS)] +
              [Line2D([], [], marker='o', color='w', markerfacecolor='#1b9e77', markeredgecolor='k', ms=8,
                      label='Level 2 only'),
               Line2D([], [], marker='^', color='w', markerfacecolor='#d95f02', markeredgecolor='k', ms=10,
                      label='with DC fast')],
              fontsize=10, title='PL 94-171 H1_002N; AFDC', title_fontsize=10, **below)

    # (c) straight-line distance to nearest station
    ax = axes[2]
    dmap = ListedColormap(DIST_COLORS)
    ce.plot(ax=ax, column='nearest_any_km', cmap=dmap, norm=BoundaryNorm(DIST_BINS, dmap.N), edgecolor='white',
            linewidth=0.1)
    ml.boundary.plot(ax=ax, color='#2b8cbe', linewidth=0.8, linestyle=(0, (4, 2)))
    a.boundary.plot(ax=ax, color='black', linewidth=2.4)
    _stations(ax, st, ext)
    nk = sr['nearest_any_km']
    ax.set_title(f'(c) Straight-line distance, cell centre to nearest public station\nmedian {nk["median"]:.2f} km, '
                 f'max {nk["max"]:.2f} km (descriptive, not a score)', fontsize=13)
    ax.legend(handles=[Patch(facecolor=c, edgecolor='#999', label=lab) for c, lab in zip(DIST_COLORS, DIST_LABELS)],
              fontsize=10, title='nearest station (any type)', title_fontsize=10, **{**below, 'ncol': 3})

    for ax in axes[:3]:
        ax.set_xlim(ext[0], ext[1])
        ax.set_ylim(ext[2], ext[3])
        ax.set_xticks([])
        ax.set_yticks([])
        ax.set_aspect('equal')
    h = rep['h3']
    fig.suptitle(f'{label}: {rep["geometry"]["area_km2"]:.1f} km2, {h["cells"]:,} H3 res-9 cells, '
                 f'{rep["zctas_intersecting"]["non_sliver"]} intersecting ZCTAs', fontsize=17)
    fig.text(0.5, 0.006, 'H3 cells are analysis units, not buildable sites. No household counts are allocated to cells. '
             'Stations: AFDC 2026-10-15 snapshot (public, existing, electric), incl. stations outside the study area. '
             'Distances are straight-line, not drive time. No grid-capacity information.',
             ha='center', fontsize=10.5)
    # Explicit margins (tight_layout cannot place legends anchored below the axes): ~1.9 in under
    # each panel row for its legend, 0.4 in for the footer, ~1.1 in for titles.
    H = fig.get_figheight()
    fig.subplots_adjust(left=0.008, right=0.992, top=1 - 1.1 / H, bottom=2.1 / H, wspace=0.03,
                        hspace=(2.0 + 0.9) / ph if nrow > 1 else 0.2)
    fig.savefig(path, dpi=150)
    plt.close(fig)
