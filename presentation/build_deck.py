"""Build the CSCI 5502 Group 1 final presentation (.pptx) from the approved outline.

Text and numbers are the verified values from the approved ACM report. Images are the
presentation charts (presentation/assets/chart_*.png), website screenshots, and the H3 map.
Speaker notes carry the approved talking points and per-slide timing.

    python presentation/build_deck.py      # writes presentation/Group1_EV_Charging.pptx
"""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / 'presentation' / 'assets'
OUT = ROOT / 'presentation' / 'Group1_EV_Charging.pptx'

# 16:9
NAVY = RGBColor(0x0f, 0x2b, 0x46)
GREEN = RGBColor(0x1b, 0x7f, 0x5a)
BLUE = RGBColor(0x00, 0x72, 0xB2)
ORANGE = RGBColor(0xD5, 0x5E, 0x00)
DARK = RGBColor(0x22, 0x2a, 0x33)
GREY = RGBColor(0x55, 0x5f, 0x6b)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT = RGBColor(0xEE, 0xF3, 0xF7)

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)
BLANK = prs.slide_layouts[6]
SW, SH = prs.slide_width, prs.slide_height


def slide():
    return prs.slides.add_slide(BLANK)


def box(s, l, t, w, h):
    tb = s.shapes.add_textbox(Inches(l), Inches(t), Inches(w), Inches(h))
    tb.text_frame.word_wrap = True
    return tb.text_frame


def band(s, color=NAVY, h=1.15):
    shp = s.shapes.add_shape(1, 0, 0, SW, Inches(h))
    shp.fill.solid(); shp.fill.fore_color.rgb = color
    shp.line.fill.background()
    shp.shadow.inherit = False
    return shp


def para(tf, text, size, color=DARK, bold=False, bullet=False, align=PP_ALIGN.LEFT,
         space_after=6, first=False, italic=False):
    p = tf.paragraphs[0] if first and tf.paragraphs[0].text == '' else tf.add_paragraph()
    p.alignment = align
    p.space_after = Pt(space_after)
    run = p.add_run()
    run.text = ('• ' + text) if bullet else text
    f = run.font
    f.size = Pt(size); f.bold = bold; f.italic = italic; f.color.rgb = color
    f.name = 'Calibri'
    return p


def title_bar(s, title, kicker=None):
    band(s, NAVY, 1.15)
    tf = box(s, 0.55, 0.12, 12.2, 1.0)
    if kicker:
        para(tf, kicker, 12, RGBColor(0x9f, 0xc7, 0xe0), bold=True, first=True, space_after=2)
        para(tf, title, 26, WHITE, bold=True)
    else:
        para(tf, title, 27, WHITE, bold=True, first=True)


def notes(s, text):
    s.notes_slide.notes_text_frame.text = text


def pic_fit(s, path, l, t, w, h):
    """Place an image fit within a box (contain), centered."""
    from PIL import Image
    iw, ih = Image.open(path).size
    bw, bh = w, h
    scale = min(bw / iw, bh / ih)
    dw, dh = iw * scale, ih * scale
    s.shapes.add_picture(str(path), Inches(l + (bw - dw) / 2), Inches(t + (bh - dh) / 2),
                         Inches(dw), Inches(dh))


# =====================================================================================
# SLIDE 1 — Title
s = slide()
band(s, NAVY, 7.5)  # full navy
tf = box(s, 0.7, 0.55, 8.0, 0.6)
para(tf, 'CSCI 5502 · DATA MINING · GROUP 1', 15, RGBColor(0x9f, 0xc7, 0xe0), bold=True, first=True)
tf = box(s, 0.7, 1.15, 11.9, 2.2)
para(tf, 'Where Colorado Needs Public EV Charging', 40, WHITE, bold=True, first=True, space_after=4)
para(tf, 'An Equity-Aware, Geographically Validated Screening Analysis', 22,
     RGBColor(0xcf, 0xdd, 0xea))
tf = box(s, 0.7, 4.35, 6.6, 1.0)
para(tf, 'Eddie Strand', 20, WHITE, bold=True, first=True, space_after=2)
para(tf, 'Snehal Bhatnagar', 20, WHITE, bold=True, space_after=2)
para(tf, 'Abdullah Bharde', 20, WHITE, bold=True)
tf = box(s, 0.7, 5.55, 12.0, 1.3)
para(tf, 'Website:   colorado-ev-charging-analysis.vercel.app', 16, RGBColor(0xcf, 0xdd, 0xea), first=True, space_after=4)
para(tf, 'GitHub:   github.com/CSCI-5502-Data-Mining/Colorado-EV-Charging-Analysis', 16, RGBColor(0xcf, 0xdd, 0xea))
pic_fit(s, A / 'website_hero.png', 7.55, 2.95, 5.3, 2.5)
notes(s, "[0:45] Group 1 — Eddie Strand, Snehal Bhatnagar, Abdullah Bharde. Hook: public "
         "charging is usually built where EVs already are, and EVs track income, so we ask where "
         "Colorado's real gaps are. We combine four methods — regression, clustering, a transparent "
         "need ranking, and a county-level H3 screen. Website and GitHub are on the slide.")

# =====================================================================================
# SLIDE 2 — Motivation & RQs
s = slide()
title_bar(s, 'Motivation & four research questions', 'MILESTONE 1 · PROBLEM FRAMING')
tf = box(s, 0.55, 1.4, 12.2, 0.9)
para(tf, 'A demand-only rule favors affluent areas. Planners need demand, existing supply, and '
         'equity need in one view — so four questions stay central throughout.', 18, DARK, first=True)
rq = [('RQ1', 'How do income & housing relate to EV adoption and charger availability?'),
      ('RQ2', 'Which areas have high adoption relative to the number of public ports?'),
      ('RQ3', 'How does port density differ between urban and rural areas?'),
      ('RQ4', 'Which areas combine the greatest expected demand with limited access?')]
y = 2.5
for tag, text in rq:
    chip = s.shapes.add_shape(1, Inches(0.55), Inches(y), Inches(1.0), Inches(0.7))
    chip.fill.solid(); chip.fill.fore_color.rgb = GREEN; chip.line.fill.background()
    chip.shadow.inherit = False
    ctf = chip.text_frame; ctf.word_wrap = True
    cp = ctf.paragraphs[0]; cp.alignment = PP_ALIGN.CENTER
    r = cp.add_run(); r.text = tag; r.font.size = Pt(18); r.font.bold = True; r.font.color.rgb = WHITE
    tf = box(s, 1.75, y - 0.02, 11.0, 0.75)
    para(tf, text, 17, DARK, first=True)
    y += 0.92
tf = box(s, 0.55, 6.75, 12.2, 0.6)
para(tf, 'Stakeholders: Colorado Energy Office, CDOT, municipalities, utilities, and renter / '
         'lower-income / rural communities.', 13, GREY, italic=True, first=True)
notes(s, "[1:00] These four research questions stay central through every method. The risk we "
         "guard against: a demand-only rule favors wealthy areas that already have EVs. The NEVI "
         "plan motivates weighting renter share because renters may face home-charging barriers — "
         "that is a motivation, not something we measured.")

# =====================================================================================
# SLIDE 3 — Data sources
s = slide()
title_bar(s, 'Three mismatched data sources, fused on a proxy key', 'MILESTONE 2 · DATA INTEGRATION')
cards = [('EV registrations', 'Atlas EV Hub\n215,105 vehicles (latest snapshot)\nby ZIP code'),
         ('Public charging', 'U.S. DOE AFDC\n2,910 stations · 7,932 ports\nby ZIP code'),
         ('Community context', 'ACS 2020–2024 + 2020 Census\nincome, renter share, households\nby ZCTA')]
x = 0.55
for head, body in cards:
    card = s.shapes.add_shape(1, Inches(x), Inches(1.6), Inches(3.95), Inches(2.3))
    card.fill.solid(); card.fill.fore_color.rgb = LIGHT; card.line.color.rgb = BLUE
    card.line.width = Pt(1.5); card.shadow.inherit = False
    ctf = card.text_frame; ctf.word_wrap = True; ctf.vertical_anchor = MSO_ANCHOR.TOP
    ctf.margin_left = Inches(0.2); ctf.margin_top = Inches(0.18)
    para(ctf, head, 19, NAVY, bold=True, first=True, space_after=8)
    para(ctf, body, 15, DARK)
    x += 4.15
tf = box(s, 0.55, 4.2, 12.2, 2.9)
para(tf, 'The integration challenge', 19, GREEN, bold=True, first=True, space_after=6)
for t in ['Join on the 5-digit code — ZIP↔ZCTA is a proxy, not a spatial match (1,161 union codes).',
          'Vintages differ: EV 2026, ACS 2020–2024, Census 2020 → comparisons are descriptive.',
          'Registrations show where vehicles are registered, not where they charge.',
          'No charger-utilization data exists anywhere in the project.']:
    para(tf, t, 17, DARK, bullet=True, space_after=7)
notes(s, "[1:10] Three sources, three different keys and time bases. The hard part is fusing them "
         "honestly: ZIP-to-ZCTA is a string proxy, the vintages span 2020–2026, and registrations "
         "are where cars are registered, not charged. Crucially, we have no utilization data — that "
         "bounds every claim later.")

# =====================================================================================
# SLIDE 4 — Cleaning
s = slide()
title_bar(s, 'Two cleaning decisions shaped every result', 'MILESTONE 2 · DATA PREPARATION')
tf = box(s, 0.55, 1.4, 12.2, 2.0)
para(tf, '1.  Missing vs. zero supply', 19, GREEN, bold=True, first=True, space_after=5)
para(tf, '207 of 500 Colorado codes have no AFDC station record. Because the filter lists all '
         'public, existing electric stations, we recode these as verified-zero supply — not missing, '
         'not dropped.', 17, DARK, space_after=10)
para(tf, '2.  The modeling cohort', 19, GREEN, bold=True, space_after=5)
para(tf, 'Keep ZCTAs with households ≥ 100 and complete fields → 418 ZCTAs. The 82 excluded codes '
         'are small and mostly rural (74% have no station).', 17, DARK)
# funnel chips
labels = ['5.97M rows', '161,053\nlatest snapshot', '1,161\nunion codes', '500\nColorado', '418\ncohort']
x = 0.55
for i, lab in enumerate(labels):
    c = s.shapes.add_shape(1, Inches(x), Inches(4.5), Inches(2.0), Inches(0.95))
    c.fill.solid(); c.fill.fore_color.rgb = (NAVY if i == len(labels) - 1 else BLUE)
    c.line.fill.background(); c.shadow.inherit = False
    ctf = c.text_frame; ctf.word_wrap = True
    p = ctf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = lab; r.font.size = Pt(13); r.font.bold = True; r.font.color.rgb = WHITE
    x += 2.08
    if i < len(labels) - 1:
        ar = box(s, x - 0.17, 4.72, 0.3, 0.5)
        para(ar, '→', 20, GREY, bold=True, first=True)
tf = box(s, 0.55, 5.7, 12.2, 1.4)
para(tf, 'Why it matters: of the 418-ZCTA cohort, 146 (≈35%) end up at zero public ports. Treating '
         'those as missing instead of zero would drop ~35% of the cohort and bias every supply '
         'result toward better-served areas.', 16, DARK, first=True, italic=True)
notes(s, "[1:10] Two judgment calls drove everything. First, 207 of 500 Colorado codes had no "
         "station record — we treat that as verified zero, not missing. Second, the cohort filter "
         "gives us 418 analysis areas. Keep the two numbers distinct: 207 of 500 codes statewide "
         "have no record; separately, 146 of our 418 cohort ZCTAs sit at zero supply — that ≈35% is "
         "what we would have lost if we had called zeros 'missing.'")

# =====================================================================================
# SLIDE 5 — Methods + code
s = slide()
title_bar(s, 'Geographic validation & leakage prevention', 'MILESTONE 3 · METHODS')
tf = box(s, 0.55, 1.35, 6.0, 5.6)
para(tf, 'Validate by geography', 18, GREEN, bold=True, first=True, space_after=5)
for t in ['Nested ZIP3-grouped CV: 5 outer folds estimate error, 4 inner tune.',
          '4 ZIP3 groups held out and scored once; 13 groups for training.',
          'Random vs grouped CV differ by ~1 MAE point — spatial leakage is real.']:
    para(tf, t, 16, DARK, bullet=True, space_after=7)
para(tf, 'Prevent target leakage', 18, GREEN, bold=True, space_after=5)
for t in ['Target = EVs / 1,000 households is derived from EV counts.',
          'So ev / bev / phev counts are excluded as predictors.',
          'A guard fails loudly if any slips in (code at right).']:
    para(tf, t, 16, DARK, bullet=True, space_after=7)
# code panel
code = s.shapes.add_shape(1, Inches(6.85), Inches(1.45), Inches(6.1), Inches(4.55))
code.fill.solid(); code.fill.fore_color.rgb = RGBColor(0x1e, 0x24, 0x2b); code.line.fill.background()
code.shadow.inherit = False
ctf = code.text_frame; ctf.word_wrap = False; ctf.margin_left = Inches(0.22); ctf.margin_top = Inches(0.14)
codelines = [
    "def assert_no_leakage(feature_columns) -> None:",
    '    """Fail loudly if any known target-derived',
    '    column slips into the features."""',
    "    leaked = sorted(set(feature_columns)",
    "                    & set(LEAKAGE_COLUMNS))",
    "    if leaked:",
    "        raise ValueError(",
    "            f'Target-leaking columns present '",
    "            f'in features: {leaked}. The target '",
    "            f'{TARGET!r} is derived from ev_count, '",
    "            f'so ev/bev/phev counts and the target '",
    "            f'itself must not be predictors.')",
]
first = True
for ln in codelines:
    p = ctf.paragraphs[0] if first else ctf.add_paragraph()
    first = False
    p.space_after = Pt(2); p.alignment = PP_ALIGN.LEFT
    r = p.add_run(); r.text = ln
    r.font.name = 'DejaVu Sans Mono'; r.font.size = Pt(12.5); r.font.color.rgb = RGBColor(0xe6, 0xe6, 0xe6)
cap = box(s, 6.85, 6.05, 6.1, 0.7)
para(cap, 'src/modeling_common.py, lines 111–118', 13, GREY, italic=True, first=True)
notes(s, "[1:25] Two defenses. Geography: neighboring ZCTAs are not independent, so we validate by "
         "whole ZIP3 groups; a random split would look about one MAE point better by letting "
         "adjacent areas leak across folds. Leakage: the target is computed from EV counts, so those "
         "counts can never be predictors — this 8-line guard fails loudly if one slips in.")

# =====================================================================================
# SLIDE 6 — Regression
s = slide()
title_bar(s, 'Regression results, reported honestly', 'MILESTONE 3 · EVALUATION')
pic_fit(s, A / 'chart_regression.png', 0.4, 1.3, 8.9, 5.9)
tf = box(s, 9.4, 1.5, 3.6, 5.4)
para(tf, 'Takeaways', 18, GREEN, bold=True, first=True, space_after=6)
for t in ['Income dominates: 48.95 → 27.78 with income alone.',
          'Honest headline = procedure-level 26.84 (selection included), not the 26.25 candidate.',
          'Held-out test 23.01, R² 0.134 → generalization is limited.',
          'p = 0.68: no significant difference detected between the forests — simpler one chosen for parsimony.']:
    para(tf, t, 14.5, DARK, bullet=True, space_after=9)
notes(s, "[1:25] Income does most of the work — mean baseline 48.95 drops to 27.78 with income "
         "alone. We separate two numbers people conflate: the selected model's own nested MAE is "
         "26.25, but the honest, procedure-level MAE that includes model selection is 26.84 — that's "
         "the headline bar, set apart. The one-time held-out test is 23.01 with R² 0.134; R² is "
         "negative in 3 of 4 held-out groups, so generalization is limited. On p = 0.68: say 'no "
         "significant difference detected,' not 'equivalent' — we chose the two-feature model for "
         "parsimony.")

# =====================================================================================
# SLIDE 7 — Clustering & equity trade-off
s = slide()
title_bar(s, 'Clustering & the equity-priority trade-off', 'MILESTONE 3 · STRONGEST FINDING #1')
pic_fit(s, A / 'chart_equity.png', 0.4, 1.3, 8.4, 5.9)
tf = box(s, 8.95, 1.5, 4.05, 5.5)
para(tf, 'Three different sets', 18, GREEN, bold=True, first=True, space_after=6)
for t in ['76 candidate-underserved ZCTAs — a threshold screen (adoption ≥ median AND ports ≤ median).',
          '84 composite top-tier ZCTAs — the weighted demand+access+equity ranking.',
          '146 access-only zero-supply group — the tied comparison set.']:
    para(tf, t, 14.5, DARK, bullet=True, space_after=9)
para(tf, 'The trade-off: the composite tier is more renter-heavy (31%→64%) but less lower-income '
         '(64%→49%) than the scarcity-only group.', 14.5, NAVY, bold=True, space_after=4)
notes(s, "[1:30] Name three different sets clearly. The 76 candidate-underserved ZCTAs are a simple "
         "threshold screen — and they split across two very different clusters, Cluster 1 (37 "
         "candidates, only 3 equity-flagged) and Cluster 2 (39 candidates, 22 equity-flagged); total "
         "76, 25 equity-flagged. The 84 composite top-tier is the weighted ranking's output. The 146 "
         "is the access-only tied zero-supply group. The chart compares the 146 vs the 84: weighting "
         "equity raises renter-heavy share 31%→64% but lowers lower-income share 64%→49% — a "
         "trade-off between definitions of need, not a free win. (Clustering detail: k=3, silhouette "
         "0.40, bootstrap ARI 0.74; normalization is percentile-rank, not raw min-max.)")

# =====================================================================================
# SLIDE 8 — Urban/rural
s = slide()
title_bar(s, 'Urban vs. rural: coverage, not total ports', 'MILESTONE 3 · STRONGEST FINDING #2 · RQ3')
pic_fit(s, A / 'chart_urban_rural.png', 0.4, 1.3, 9.0, 5.5)
tf = box(s, 9.5, 1.5, 3.5, 5.4)
para(tf, 'What differs', 18, GREEN, bold=True, first=True, space_after=6)
for t in ['Total ports per 1,000 hh are similar in aggregate (3.36 vs 3.15).',
          'But zero-supply prevalence is 10% urban vs 64% rural.',
          'Level 2 density falls 2.68 → 1.96 from urban to rural.',
          'Renter-heavy areas are not under-supplied (ρ 0.345; 0.21 given urbanicity).']:
    para(tf, t, 14.5, DARK, bullet=True, space_after=9)
notes(s, "[1:10] The careful wording matters. Rural Colorado has a similar number of total ports per "
         "household in aggregate (3.36 urban vs 3.15 rural). The real gap is coverage: 10% of urban "
         "ZCTAs have no public port versus 64% of rural ones, and local Level 2 density falls from "
         "2.68 to 1.96. So don't say 'rural has fewer chargers' — say 'rural has far more areas with "
         "none.' Renter-heavy areas turn out not to be under-supplied once you account for "
         "urbanicity.")

# =====================================================================================
# SLIDE 9 — H3 extension
s = slide()
title_bar(s, 'Preliminary H3 screening + road-network check', 'MILESTONE 4 · PRELIMINARY EXTENSION')
pic_fit(s, A / 'site_selection_map.png', 0.4, 1.35, 7.4, 5.8)
tf = box(s, 8.0, 1.5, 5.0, 5.6)
para(tf, 'A finer, county-level screen', 18, GREEN, bold=True, first=True, space_after=6)
for t in ['H3 res-9 hexagons: Boulder 2,664 ranked cells, Denver 2,437.',
          'Weights 40/35/25 are proposed — not validated or tuned.',
          'Road-network check: broad rank agreement (Spearman 0.93 / 0.95)…',
          '…but individual top cells move (top-25 retention 21/25 Boulder, 12/25 Denver).']:
    para(tf, t, 15, DARK, bullet=True, space_after=8)
para(tf, 'Preliminary, not a siting result: hexagons are analysis units, not confirmed or buildable '
         'sites; we report priority groups, not exact cell ranks.', 14.5, ORANGE, bold=True, space_after=4)
notes(s, "[1:10] This is the Milestone 4 extension — clearly distinguished from the statewide ZCTA "
         "findings. It refines the picture to H3 hexagons within two counties: Boulder 2,664 ranked "
         "cells, Denver 2,437. The 40/35/25 weights are proposed, not validated. We added a "
         "road-network robustness check: the committed score stays straight-line, and road distance "
         "keeps broad rank agreement (Spearman 0.93 and 0.95) but individual top cells move "
         "(top-25 retention 21 of 25 in Boulder, 12 of 25 in Denver). So we report priority groups, "
         "not exact cell ranks — and hexagons are analysis units, never confirmed buildable sites.")

# =====================================================================================
# SLIDE 10 — Established vs uncertain
s = slide()
title_bar(s, 'What we established — and what we did not', 'LIMITATIONS & LESSONS')
# two columns
estc = s.shapes.add_shape(1, Inches(0.55), Inches(1.45), Inches(6.0), Inches(5.3))
estc.fill.solid(); estc.fill.fore_color.rgb = RGBColor(0xe8, 0xf3, 0xee); estc.line.color.rgb = GREEN
estc.line.width = Pt(1.5); estc.shadow.inherit = False
etf = estc.text_frame; etf.word_wrap = True; etf.margin_left = Inches(0.25); etf.margin_top = Inches(0.2)
para(etf, 'Established', 20, GREEN, bold=True, first=True, space_after=7)
for t in ['Income is the dominant correlate of adoption.',
          'Underserved areas span multiple community types.',
          'Equity weighting trades renter-heavy for lower-income representation.',
          'Rural gap is coverage, not total ports.',
          'County screen stable under a road-network check.']:
    para(etf, t, 15.5, DARK, bullet=True, space_after=7)
notc = s.shapes.add_shape(1, Inches(6.8), Inches(1.45), Inches(6.0), Inches(5.3))
notc.fill.solid(); notc.fill.fore_color.rgb = RGBColor(0xfb, 0xee, 0xe6); notc.line.color.rgb = ORANGE
notc.line.width = Pt(1.5); notc.shadow.inherit = False
ntf = notc.text_frame; ntf.word_wrap = True; ntf.margin_left = Inches(0.25); ntf.margin_top = Inches(0.2)
para(ntf, 'Not established', 20, ORANGE, bold=True, first=True, space_after=7)
for t in ['No causal effects.',
          'No charger utilization or usability.',
          'No home-charging access measured.',
          'No confirmed or buildable sites.',
          'Limited generalization (13 train / 4 test ZIP3 groups).']:
    para(ntf, t, 15.5, DARK, bullet=True, space_after=7)
tf = box(s, 0.55, 6.85, 12.2, 0.55)
para(tf, 'Lessons: geographic leakage is real and measurable · "zero vs missing" is a defining '
         'decision · transparent components beat an opaque score.', 13.5, GREY, italic=True, first=True)
notes(s, "[1:10] Be explicit about the boundary. Established: income is the dominant correlate; "
         "underserved areas span multiple community types; equity weighting is a trade-off; the rural "
         "gap is coverage; the county screen holds under the road check. Not established: no "
         "causality, no utilization, no home-charging access, no buildable sites, and limited "
         "generalization from just 13 training and 4 test groups. Lessons: geographic leakage is "
         "real, zero-vs-missing is defining, and transparent components beat an opaque score.")

# =====================================================================================
# SLIDE 11 — Conclusion
s = slide()
title_bar(s, 'Conclusion & next steps', 'GROUP 1 · CONCLUSION')
tf = box(s, 0.55, 1.5, 12.2, 2.2)
para(tf, 'The project narrows where to look next — a defensible, equity-aware planning shortlist, '
         'with every component visible and auditable.', 20, DARK, first=True, space_after=10)
para(tf, 'All four research questions answered descriptively. Reproducible pipeline: 137 tests, '
         'frozen outputs, fixed seed 42.', 17, DARK)
tf = box(s, 0.55, 3.7, 12.2, 2.2)
para(tf, 'Most useful next steps', 18, GREEN, bold=True, first=True, space_after=6)
for t in ['Improve travel-time / accessibility evaluation beyond the completed road-network check.',
          'Obtain actual charger utilization and usability data.',
          'Assess site feasibility (land, parking, permitting, grid capacity).']:
    para(tf, t, 17, DARK, bullet=True, space_after=7)
tf = box(s, 0.55, 6.25, 12.2, 1.0)
para(tf, 'colorado-ev-charging-analysis.vercel.app   ·   '
         'github.com/CSCI-5502-Data-Mining/Colorado-EV-Charging-Analysis', 15, BLUE, bold=True, first=True)
para(tf, 'CSCI 5502 Group 1 — Eddie Strand · Snehal Bhatnagar · Abdullah Bharde', 14, GREY)
notes(s, "[0:50] To close: the project narrows where a planner should look next — a defensible, "
         "equity-aware shortlist statewide and a preliminary screen in two counties, all reproducible "
         "(137 tests, frozen outputs, seed 42). Because the road-network robustness check is already "
         "done, future work is improving travel-time/accessibility evaluation, obtaining real charger "
         "utilization and usability data, and assessing site feasibility — land, parking, permitting, "
         "grid capacity. Thank you — questions?")

prs.save(str(OUT))
print('saved', OUT.relative_to(ROOT), 'with', len(prs.slides._sldIdLst), 'slides')
