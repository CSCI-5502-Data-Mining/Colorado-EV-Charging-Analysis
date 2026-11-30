"""Preliminary H3 Screening Rank: pure, testable scoring functions.

Used by src/site_selection_study_areas.py for each county independently.
The rank is a preliminary SCREENING aid, not a siting decision:
  * an H3 cell is an analysis unit, never a confirmed or buildable site;
  * road-network accessibility, traffic or utilization evidence, and site
    feasibility (land, parking, grid capacity) are not yet included;
  * the weights (40% demand, 35% access gap, 25% equity) are the initial
    proposed weights from the project brief, not validated or tuned values,
    and are reported with a sensitivity analysis.

Components (all oriented so higher = higher screening priority; each is a
within-county percentile over ELIGIBLE cells only, using the same percentile
rule as the frozen Milestone 3 need ranking, src/rank_need.py):
  * demand  = 2020 PL 94-171 occupied housing units (H1_002N) in blocks whose
              Census internal point lies within the catchment radius of the
              cell centre. A CATCHMENT measure: neighbouring cells share blocks,
              so it is not a household count inside the cell and is never
              summed across cells.
  * access  = straight-line (geodesic) distance from the cell centre to the
              nearest existing public AFDC station, stations outside the county
              included. Farther = larger access gap.
  * equity  = mean of the available within-county percentiles of the cell's
              assigned-ZCTA ACS 2020-2024 indicators: lower median household
              income, higher renter share, higher renter cost burden.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

COMPONENTS = ('demand', 'access', 'equity')
REASONS = ('mostly_outside_county', 'mostly_water', 'low_residential_catchment')


def validate_weights(w: dict) -> dict:
    if set(w) != set(COMPONENTS):
        raise ValueError(f'weights must have exactly {COMPONENTS}; got {sorted(w)}')
    vals = np.array([float(w[k]) for k in COMPONENTS])
    if (vals < 0).any() or not np.isclose(vals.sum(), 1.0, atol=1e-9):
        raise ValueError(f'weights must be non-negative and sum to 1; got {w}')
    return {k: float(w[k]) for k in COMPONENTS}


def pct_rank(s: pd.Series) -> pd.Series:
    """Percentile-rank to [0, 1] over non-missing values (average ranks for ties).

    Same rule as rank_need.minmax: (rank - 1) / (n - 1); a constant series -> 0.5.
    Missing values stay missing.
    """
    s = pd.Series(s, dtype='float64')
    ok = s.notna()
    out = pd.Series(np.nan, index=s.index)
    n = int(ok.sum())
    if n == 0:
        return out
    if n == 1 or s[ok].nunique() <= 1:
        out[ok] = 0.5
        return out
    out[ok] = s[ok].rank(method='average').sub(1).div(n - 1)
    return out


def catchment_sums(cell_xy: np.ndarray, block_xy: np.ndarray, block_units: np.ndarray,
                   radius_m: float):
    """Occupied units and block counts within radius_m of each cell centre.

    cell_xy / block_xy are projected metre coordinates. Blocks are counted
    whole by internal point (no area splitting). Returns (units, n_blocks,
    neighbour index lists) so callers can form a de-duplicated union.
    """
    from sklearn.neighbors import KDTree
    if len(block_xy) == 0:
        return np.zeros(len(cell_xy)), np.zeros(len(cell_xy), dtype=int), [np.array([], int)] * len(cell_xy)
    tree = KDTree(block_xy)
    idx = tree.query_radius(cell_xy, r=radius_m)
    units = np.array([block_units[i].sum() for i in idx], dtype=float)
    counts = np.array([len(i) for i in idx], dtype=int)
    return units, counts, idx


def union_units(idx_lists, block_units: np.ndarray, mask=None) -> dict:
    """De-duplicated catchment total: each block counted once across all cells."""
    sel = idx_lists if mask is None else [i for i, m in zip(idx_lists, mask) if m]
    uniq = np.unique(np.concatenate(sel)) if len(sel) and any(len(i) for i in sel) else np.array([], int)
    return {'unique_blocks': int(len(uniq)), 'occupied_units': int(block_units[uniq].sum()) if len(uniq) else 0,
            'sum_of_cell_catchments_not_a_total': int(sum(block_units[i].sum() for i in sel))}


def eligibility(df: pd.DataFrame, min_units: float, max_water_share: float, min_share_in_county: float = 0.0):
    """Candidate eligibility for cells already inside the county (centre rule).

    Order of checks (first failing reason is recorded):
      1. mostly_outside_county: less than min_share_in_county of the cell's
         area lies in the county (the centre is inside, but most of the
         hexagon belongs to a neighbour);
      2. mostly_water: water-only 2020 blocks cover more than max_water_share
         of the cell;
      3. low_residential_catchment: fewer than min_units occupied housing
         units in the catchment. This is the low-demand rule that keeps
         remote, unpopulated (e.g. mountain or airport) cells out of the
         ranking even when they are far from chargers.
    Ineligible cells are kept in outputs with their reason but are excluded
    from every percentile and from the rank denominator.
    """
    reason = pd.Series(pd.NA, index=df.index, dtype='string')
    outside = df['share_in_county'] < min_share_in_county if 'share_in_county' in df else pd.Series(False, index=df.index)
    reason[outside] = 'mostly_outside_county'
    water = (df['water_share'] > max_water_share) & reason.isna()
    reason[water] = 'mostly_water'
    low = df['catchment_occupied_units'] < min_units
    reason[low & reason.isna()] = 'low_residential_catchment'
    return reason.isna(), reason


def equity_component(df: pd.DataFrame, indicators: dict):
    """Mean of available within-county indicator percentiles; none -> 0.5 (flagged).

    indicators maps column -> 'higher' or 'lower' (direction of higher need).
    """
    parts = {}
    for col, direction in indicators.items():
        if direction not in ('higher', 'lower'):
            raise ValueError(f'indicator direction must be higher/lower, got {direction!r}')
        p = pct_rank(df[col])
        parts[col] = p if direction == 'higher' else 1 - p
    parts = pd.DataFrame(parts, index=df.index)
    n_avail = parts.notna().sum(axis=1)
    eq = parts.mean(axis=1, skipna=True)
    imputed = n_avail == 0
    eq[imputed] = 0.5
    return eq, n_avail, imputed, parts


def score_and_rank(comp: pd.DataFrame, weights: dict, h3_index: pd.Series) -> pd.DataFrame:
    """Weighted score and a strict, deterministic rank 1..N.

    Ties on score are broken by demand (desc), then access (desc), then
    h3_index (asc), so identical inputs always yield identical ranks.
    """
    w = validate_weights(weights)
    score = sum(w[k] * comp[k] for k in COMPONENTS)
    order = pd.DataFrame({'score': score.round(12), 'demand': comp['demand'].round(12),
                          'access': comp['access'].round(12), 'h3': h3_index.astype(str)}, index=comp.index)
    order = order.sort_values(['score', 'demand', 'access', 'h3'], ascending=[False, False, False, True])
    rank = pd.Series(np.arange(1, len(order) + 1), index=order.index)
    return pd.DataFrame({'score': score, 'rank': rank.reindex(comp.index)})


PRIORITY_GROUPS = 5


def priority_group(rank, n: int, k: int = PRIORITY_GROUPS):
    """Broad screening priority group 1..k from a within-county rank 1..n.

    Equal-size rank bands (quintiles for k = 5): group 1 holds the top 1/k of
    ranked cells. A display grouping of the existing rank; it adds no new
    information and is not a separate score. NaN ranks stay NaN. Group g
    holds ranks floor((g-1)n/k)+1 .. floor(gn/k), the classes of the county
    map figures; with n < k some groups are empty.
    """
    r = pd.Series(rank, dtype='float64')
    if n < 1:
        raise ValueError('n must be >= 1')
    g = np.ceil(r / n * k).clip(1, k)
    return g.astype('Int64')


def priority_group_bands(n: int, k: int = PRIORITY_GROUPS) -> list:
    """Rank range and size of each priority group for n ranked cells."""
    g = priority_group(np.arange(1, n + 1), n, k)
    r = pd.Series(np.arange(1, n + 1))
    return [{'group': int(i), 'rank_min': int(r[g == i].min()), 'rank_max': int(r[g == i].max()),
             'n_cells': int((g == i).sum())} for i in range(1, k + 1) if (g == i).any()]


def screen(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Eligibility, components, score, and rank for ONE county's cells.

    df needs: h3_index, catchment_occupied_units, nearest_any_km, water_share,
    and the equity indicator columns. Returns df plus eligible,
    ineligibility_reason, demand_score, access_score, equity_score,
    equity_indicators_available, equity_imputed, screening_score,
    screening_rank, n_ranked.
    """
    out = df.copy()
    elig, reason = eligibility(out, cfg['min_catchment_occupied_units'], cfg['max_water_share'],
                               cfg.get('min_share_in_county', 0.0))
    out['eligible'] = elig
    out['ineligibility_reason'] = reason
    e = out[elig]
    comp = pd.DataFrame(index=e.index)
    comp['demand'] = pct_rank(e['catchment_occupied_units'])
    comp['access'] = pct_rank(e['nearest_any_km'])
    eq, n_avail, imputed, _ = equity_component(e, cfg['equity_indicators'])
    comp['equity'] = eq
    sr = score_and_rank(comp, cfg['weights'], e['h3_index'])
    for k in COMPONENTS:
        out[f'{k}_score'] = comp[k]
    out['equity_indicators_available'] = n_avail.reindex(out.index)
    out['equity_imputed'] = imputed.reindex(out.index)
    out['screening_score'] = sr['score']
    out['screening_rank'] = sr['rank'].astype('Int64')
    out['n_ranked'] = int(elig.sum())
    return out


def weight_sensitivity(comp: pd.DataFrame, h3_index: pd.Series, base: dict, scenarios: dict, top_n: int):
    """Re-rank eligible cells under alternative weights; summarize stability.

    Returns (summary DataFrame, per-cell min/max rank across base + scenarios,
    per-cell count of scenarios keeping the cell in the base top decile).
    """
    base_r = score_and_rank(comp, base, h3_index)['rank']
    n = len(base_r)
    k10 = max(1, int(np.ceil(0.10 * n)))
    top_base = set(base_r[base_r <= top_n].index)
    dec_base = set(base_r[base_r <= k10].index)
    ranks = {'base': base_r}
    rows = []
    for name, w in scenarios.items():
        r = score_and_rank(comp, w, h3_index)['rank']
        ranks[name] = r
        rows.append({'scenario': name, **{f'w_{k}': round(float(w[k]), 4) for k in COMPONENTS},
                     'spearman_vs_base': round(float(pd.Series(base_r).corr(pd.Series(r), method='spearman')), 4),
                     f'top{top_n}_overlap': int(len(top_base & set(r[r <= top_n].index))),
                     'top10pct_overlap_share': round(len(dec_base & set(r[r <= k10].index)) / k10, 4),
                     'median_abs_rank_change': float(np.median(np.abs(r - base_r))),
                     'max_abs_rank_change': int(np.abs(r - base_r).max())})
    allr = pd.DataFrame(ranks)
    rng = pd.DataFrame({'rank_min_across_weights': allr.min(axis=1), 'rank_max_across_weights': allr.max(axis=1)})
    rng['scenarios_in_top10pct'] = (allr <= k10).sum(axis=1)
    return pd.DataFrame(rows), rng, k10
