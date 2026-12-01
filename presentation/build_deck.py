"""Build the CSCI 5502 Group 1 final presentation (.pptx) — 12-slide data-mining story.

Narrative arc: Problem -> Data -> Preprocessing -> EDA -> Modeling -> Evaluation ->
Clustering -> Ranking -> Urban/Rural -> H3 extension -> Lessons.

Text and numbers are verified values from the approved ACM report / committed outputs.
Images: presentation charts (make_slide_charts.py), a real EDA figure, website + H3 screenshots,
and the actual assert_no_leakage() code. Speaker notes carry a continuous narrative with
transitions and per-slide timing (~14 min total).

    python presentation/build_deck.py
"""
from __future__ import annotations

from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
A = ROOT / 'presentation' / 'assets'
FIG = ROOT / 'figures'
OUT = ROOT / 'presentation' / 'Group1_EV_Charging.pptx'

NAVY = RGBColor(0x0f, 0x2b, 0x46)
GREEN = RGBColor(0x1b, 0x7f, 0x5a)
BLUE = RGBColor(0x00, 0x72, 0xB2)
ORANGE = RGBColor(0xD5, 0x5E, 0x00)
DARK = RGBColor(0x22, 0x2a, 0x33)
GREY = RGBColor(0x55, 0x5f, 0x6b)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
LIGHT = RGBColor(0xEE, 0xF3, 0xF7)
SKY = RGBColor(0x9f, 0xc7, 0xe0)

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
    shp.line.fill.background(); shp.shadow.inherit = False
    return shp


def para(tf, text, size, color=DARK, bold=False, bullet=False, align=PP_ALIGN.LEFT,
         space_after=6, first=False, italic=False):
    p = tf.paragraphs[0] if first and tf.paragraphs[0].text == '' else tf.add_paragraph()
    p.alignment = align; p.space_after = Pt(space_after)
    run = p.add_run(); run.text = ('•  ' + text) if bullet else text
    f = run.font
    f.size = Pt(size); f.bold = bold; f.italic = italic; f.color.rgb = color; f.name = 'Calibri'
    return p


def title_bar(s, title, kicker=None):
    band(s, NAVY, 1.1)
    tf = box(s, 0.55, 0.1, 12.3, 0.95)
    if kicker:
        para(tf, kicker, 12, SKY, bold=True, first=True, space_after=2)
        para(tf, title, 25, WHITE, bold=True)
    else:
        para(tf, title, 27, WHITE, bold=True, first=True)


def notes(s, text):
    s.notes_slide.notes_text_frame.text = text


def pic_fit(s, path, l, t, w, h):
    from PIL import Image
    iw, ih = Image.open(path).size
    scale = min(w / iw, h / ih)
    dw, dh = iw * scale, ih * scale
    s.shapes.add_picture(str(path), Inches(l + (w - dw) / 2), Inches(t + (h - dh) / 2),
                         Inches(dw), Inches(dh))


def panel(s, l, t, w, h, head, bullets, fc=LIGHT, ec=BLUE, headcolor=NAVY, bsize=14.5):
    card = s.shapes.add_shape(1, Inches(l), Inches(t), Inches(w), Inches(h))
    card.fill.solid(); card.fill.fore_color.rgb = fc
    card.line.color.rgb = ec; card.line.width = Pt(1.4); card.shadow.inherit = False
    tf = card.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.TOP
    tf.margin_left = Inches(0.2); tf.margin_top = Inches(0.16); tf.margin_right = Inches(0.15)
    if head:
        para(tf, head, 17, headcolor, bold=True, first=True, space_after=6)
    for b in bullets:
        para(tf, b, bsize, DARK, bullet=True, space_after=7)
    return card


# =====================================================================================
# SLIDE 1 — Title
s = slide()
# Navy background via the slide's own background fill (no full-slide autoshape that would
# sit exactly on the slide boundary and trip a shape-out-of-bounds / shadow warning).
bg = s.background
bg.fill.solid(); bg.fill.fore_color.rgb = NAVY
tf = box(s, 0.7, 0.5, 8.0, 0.6)
para(tf, 'CSCI 5502 · DATA MINING · GROUP 1', 15, SKY, bold=True, first=True)
tf = box(s, 0.7, 1.1, 11.9, 2.2)
para(tf, 'Where Colorado Needs Public EV Charging', 40, WHITE, bold=True, first=True, space_after=4)
para(tf, 'An Equity-Aware, Geographically Validated Screening Analysis', 22, RGBColor(0xcf, 0xdd, 0xea))
tf = box(s, 0.7, 4.35, 6.6, 1.0)
para(tf, 'Eddie Strand', 20, WHITE, bold=True, first=True, space_after=2)
para(tf, 'Snehal Bhatnagar', 20, WHITE, bold=True, space_after=2)
para(tf, 'Abdullah Bharde', 20, WHITE, bold=True)
tf = box(s, 0.7, 5.55, 12.0, 1.3)
para(tf, 'Website:   colorado-ev-charging-analysis.vercel.app', 16, RGBColor(0xcf, 0xdd, 0xea), first=True, space_after=4)
para(tf, 'GitHub:   github.com/CSCI-5502-Data-Mining/Colorado-EV-Charging-Analysis', 16, RGBColor(0xcf, 0xdd, 0xea))
pic_fit(s, A / 'website_hero.png', 7.55, 2.95, 5.3, 2.5)
notes(s, "[0:45] We're Group 1 — Eddie, Snehal, and Abdullah. Our question: public charging is "
         "usually built where EVs already are, and EV ownership tracks income — so where are "
         "Colorado's real charging gaps? Over the next ~14 minutes we'll walk the whole pipeline: "
         "the data we pulled together, how we cleaned it, what exploration told us, the models we "
         "chose and how we validated them, and what we can and cannot conclude. Let's start with the "
         "problem.")

# =====================================================================================
# SLIDE 2 — Problem & RQs
s = slide()
title_bar(s, 'The problem and four research questions', 'MILESTONE 1 · FRAMING')
tf = box(s, 0.55, 1.3, 12.3, 0.9)
para(tf, 'A demand-only "build where EVs are" rule favors affluent areas. We frame charging as a '
         'demand + supply + equity question, and keep four questions central throughout.', 17, DARK, first=True)
rq = [('RQ1', 'How do income & housing relate to EV adoption and charger availability?'),
      ('RQ2', 'Which areas have high adoption relative to the number of public ports?'),
      ('RQ3', 'How does port density differ between urban and rural areas?'),
      ('RQ4', 'Which areas combine the greatest expected demand with limited access?')]
y = 2.45
for tag, text in rq:
    chip = s.shapes.add_shape(1, Inches(0.55), Inches(y), Inches(1.0), Inches(0.68))
    chip.fill.solid(); chip.fill.fore_color.rgb = GREEN; chip.line.fill.background(); chip.shadow.inherit = False
    cp = chip.text_frame.paragraphs[0]; cp.alignment = PP_ALIGN.CENTER
    r = cp.add_run(); r.text = tag; r.font.size = Pt(18); r.font.bold = True; r.font.color.rgb = WHITE
    tf = box(s, 1.75, y - 0.02, 11.0, 0.72)
    para(tf, text, 16.5, DARK, first=True)
    y += 0.88
tf = box(s, 0.55, 6.5, 12.3, 0.7)
para(tf, 'Stakeholders: Colorado Energy Office, CDOT, municipalities, utilities, and renter / '
         'lower-income / rural communities.', 13, GREY, italic=True, first=True)
notes(s, "[0:55] Milestone 1 was framing. The failure mode to avoid: a demand-only rule that chases "
         "existing EV owners and widens gaps. So we pose four questions — income and housing versus "
         "adoption and availability, high adoption relative to ports, urban versus rural density, and "
         "demand combined with limited access. Every method that follows maps back to one of these "
         "four. Next: what data could actually answer them.")

# =====================================================================================
# SLIDE 3 — Data sources & integration
s = slide()
title_bar(s, 'Data: three sources, three keys, three time bases', 'MILESTONE 2 · INTEGRATION')
cards = [('EV registrations', 'Atlas EV Hub\n215,105 vehicles\n(latest snapshot)\nkeyed by ZIP'),
         ('Public charging', 'U.S. DOE AFDC\n2,910 stations\n7,932 ports\nkeyed by ZIP'),
         ('Community context', 'ACS 2020–2024\n+ 2020 Census\nincome, renters, households\nkeyed by ZCTA')]
x = 0.55
for head, body in cards:
    panel(s, x, 1.55, 3.95, 2.35, head, [], fc=LIGHT, ec=BLUE)
    tf = box(s, x + 0.12, 2.05, 3.7, 1.8)
    para(tf, body, 15, DARK, first=True)
    x += 4.15
tf = box(s, 0.55, 4.25, 12.3, 2.9)
para(tf, 'The integration challenge', 18, GREEN, bold=True, first=True, space_after=6)
for t in ['Registrations & stations use USPS ZIP; Census uses ZCTA — we join on the 5-digit code, '
          'a proxy, not a spatial match (1,161 union codes).',
          'Vintages differ (EV 2026, ACS 2020–2024, Census 2020) → every comparison is descriptive.',
          'Registrations are where a vehicle is registered, not where it charges.',
          'No charger-utilization data exists anywhere — this bounds every later claim.']:
    para(tf, t, 16, DARK, bullet=True, space_after=7)
notes(s, "[1:00] Milestone 2. Three sources: EV registrations from Atlas, stations from the DOE AFDC, "
         "and context from the Census. The hard part isn't downloading them — they don't line up. Two "
         "use USPS ZIP codes, one uses Census ZCTAs, so we join on the 5-digit code as a proxy. "
         "Vintages span 2020 to 2026, so comparisons are descriptive. And we never get utilization — "
         "we know where chargers are, not how much they're used. Now the cleaning.")

# =====================================================================================
# SLIDE 4 — Preprocessing pipeline
s = slide()
title_bar(s, 'Preprocessing: the decisions that shaped the analysis', 'MILESTONE 2 · PIPELINE')
steps = [('Latest snapshot', 'Atlas stacks monthly snapshots.\nKeep only the latest flag:\n5.97M rows → 161,053.\nAvoids double-counting vehicles.'),
         ('Filter & dedupe\nstations', 'AFDC → Colorado, electric,\npublic, existing; drop 196\nprivate rows; dedupe on\nstation ID → 2,910 stations.'),
         ('Missing vs\nverified-zero', '207 of 500 CO codes have no\nstation record. The filter is\nexhaustive, so recode as\nverified-zero, not missing.'),
         ('Household floor\n& cohort', 'Rates need a stable denominator:\nkeep households ≥ 100 →\n418-ZCTA cohort (82 small/rural\ncodes set aside).')]
x = 0.5
for i, (head, body) in enumerate(steps):
    c = s.shapes.add_shape(1, Inches(x), Inches(1.5), Inches(2.85), Inches(3.05))
    c.fill.solid(); c.fill.fore_color.rgb = (NAVY if i == 3 else BLUE); c.line.fill.background(); c.shadow.inherit = False
    tf = c.text_frame; tf.word_wrap = True; tf.margin_left = Inches(0.16); tf.margin_top = Inches(0.14)
    para(tf, f'{i+1}.  {head}', 15, WHITE, bold=True, first=True, space_after=6)
    para(tf, body, 12.5, RGBColor(0xe8, 0xf0, 0xf6))
    x += 3.08
    if i < 3:
        ar = box(s, x - 0.22, 2.75, 0.3, 0.5)
        para(ar, '→', 20, GREY, bold=True, first=True)
# Left: why it matters.  Right: a real preprocessing-decision code excerpt.
tf = box(s, 0.55, 4.75, 7.45, 2.4)
para(tf, 'Why these decisions matter', 16, GREEN, bold=True, first=True, space_after=5)
for t in ['ZIP↔ZCTA is a string proxy, so 20 union codes never match ACS — a documented limitation.',
          'Verified-zero is pivotal: of the 418 cohort, 146 (≈35%) sit at zero ports. Calling those '
          '"missing" would delete ~35% of the cohort and bias every supply result toward well-served areas.']:
    para(tf, t, 14, DARK, bullet=True, space_after=6)
# Real code excerpt — verified-zero recoding (src/prepare_modeling.py, lines 83, 100, 102).
code = s.shapes.add_shape(1, Inches(8.1), Inches(4.5), Inches(4.95), Inches(2.1))
code.fill.solid(); code.fill.fore_color.rgb = RGBColor(0x1e, 0x24, 0x2b); code.line.fill.background(); code.shadow.inherit = False
ctf = code.text_frame; ctf.word_wrap = False; ctf.margin_left = Inches(0.16); ctf.margin_top = Inches(0.13); ctf.margin_bottom = Inches(0.13)
codelines = [
    "confirmed_absence = (",
    "    ~afdc_present & station_missing)",
    "df['supply_is_verified_zero'] = \\",
    "    confirmed_absence",
    "df.loc[confirmed_absence,",
    "    ['l1_ports', 'l2_ports',",
    "     'dcfc_ports']] = 0.0  # +...",
]
first = True
for ln in codelines:
    p = ctf.paragraphs[0] if first else ctf.add_paragraph(); first = False
    p.space_after = Pt(2); p.alignment = PP_ALIGN.LEFT
    r = p.add_run(); r.text = ln
    r.font.name = 'DejaVu Sans Mono'; r.font.size = Pt(16); r.font.color.rgb = RGBColor(0xe6, 0xe6, 0xe6)
tf = box(s, 8.1, 6.66, 5.0, 0.7)
para(tf, 'src/prepare_modeling.py L83, 100, 102 (source excerpt, reformatted with omissions marked; '
         '"+..." = station_count / known_ports zeroed too).',
     10.5, GREY, italic=True, first=True)
notes(s, "[1:10] Each preprocessing step is a judgment call. One: Atlas stacks monthly snapshots, so "
         "we keep only the latest — otherwise we double-count cars; 5.97M rows collapse to 161K. Two: "
         "filter AFDC to Colorado public existing electric and dedupe on ID. Three, the pivotal one: "
         "207 of 500 codes have no station record, and because the filter is exhaustive that's a "
         "verified zero, not missing. Four: require 100+ households for a stable rate, giving the "
         "418-ZCTA cohort. Why it matters: 146 of those 418 are at zero supply — calling zeros "
         "'missing' would have deleted a third of the cohort and biased everything toward well-served "
         "areas. The code box is the actual recoding: a confirmed absence sets verified-zero and "
         "writes zero ports, straight from prepare_modeling.py. So what did exploration show?")

# =====================================================================================
# SLIDE 5 — EDA
s = slide()
title_bar(s, 'Exploration: income is the signal that shaped modeling', 'MILESTONE 2 · EDA')
pic_fit(s, FIG / '02_income_vs_ev.png', 0.5, 1.35, 7.4, 5.8)
panel(s, 8.15, 1.5, 4.8, 5.4, 'What we looked at — and learned', [
    'Relationship: median household income vs EV adoption (EVs per 1,000 households).',
    'The figure shows a positive but noisy climb — higher-income areas trend to higher adoption, with wide scatter.',
    'It shaped modeling: lead with income, keep renter share, treat supply as an outcome not a driver.',
    'Sample matters: of the 1,161-code union, 1,097 have a usable income–adoption pair (plotted here), r = 0.24; on the cleaned 418-ZCTA cohort the relationship is far stronger (r ≈ 0.72).',
    'The flat row of zeros is exactly why the cohort filter exists.'], bsize=13.5)
notes(s, "[1:10] Our actual EDA figure: income on the x-axis, EV adoption per 1,000 households on "
         "the y. A positive but noisy climb — income matters but isn't deterministic — plus a dense "
         "flat row of near-zero adoption. That shaped modeling: income leads, renter share stays, "
         "supply is an outcome not a driver. The subtle point is sample definition: of the 1,161-code "
         "union, 1,097 codes have a usable income-and-adoption pair — those are what's plotted — and "
         "there the correlation is only 0.24, but on the cleaned 418-ZCTA cohort it's "
         "about 0.72 — same relationship, very different strength, which is why we scope every claim "
         "to the cohort. That motivates the modeling setup.")

# =====================================================================================
# SLIDE 6 — Models we tested and why
s = slide()
title_bar(s, 'Models we tested, and why', 'MILESTONE 3 · MODEL CHOICES')
tf = box(s, 0.55, 1.2, 12.3, 0.6)
para(tf, 'Target: observed EVs per 1,000 households (a rate). Predictors: median income, renter '
         'share, population, households. Two baselines + six candidates, all under one fixed protocol.',
     15, DARK, first=True)
pic_fit(s, A / 'chart_model_matrix.png', 0.35, 1.9, 12.6, 5.3)
notes(s, "[1:15] This is what we actually tested — not just algorithm names. The target is a rate, "
         "EVs per 1,000 households, with four socioeconomic predictors. Two baselines set the bar: "
         "predict-the-mean, and an income-only OLS line. Then six candidates. Ridge — linear with L2 "
         "regularization — in three forms: all four features, just income and renter share, and a "
         "version that log-transforms the skewed size variables. Random Forest — to capture "
         "nonlinear interactions, no scaling needed — in a four-feature and a two-feature form, plus "
         "a mean-imputation variant to check sensitivity. Every candidate shares one fixed protocol: "
         "median imputation by default — the one exception is that mean-impute variant, which swaps "
         "in mean imputation on purpose to test how much the choice matters — scaling for the linear "
         "models only, and the same nested CV. The grids "
         "are real: Ridge alpha from 0.1 to 300, forests over trees, depth, and min-leaf. The "
         "two-feature forest wins on the honest metric, and we'll see why we keep the simpler one. "
         "But first — how we trained and validated so these numbers are trustworthy.")

# =====================================================================================
# SLIDE 7 — Model workflow + geographic validation
s = slide()
title_bar(s, 'How our selected model works — and how we validated it', 'MILESTONE 3 · MODEL WORKFLOW & VALIDATION')
pic_fit(s, A / 'chart_model_workflow.png', 0.25, 1.2, 12.85, 6.05)
notes(s, "[1:15] Here's how the selected model actually works, top band first. It takes two inputs — "
         "median income and renter share. Preprocessing is a median imputation fit only on each "
         "training fold, and because it's a forest we don't scale. The Random Forest is 400 trees, "
         "each at least five samples per leaf, depth unrestricted. This is regression, so each tree "
         "predicts a numerical adoption rate, and the forest's prediction is the average of those "
         "400 numbers — not a vote. The output is a predicted EV adoption rate — registered EVs per "
         "thousand households — which is existing adoption, not unmet demand, not utilization, and "
         "not the later priority score. A forest can capture nonlinear patterns and feature "
         "interactions a linear model misses, though here its improvement over the simpler models "
         "was modest. The bottom band is how we test it honestly: group the 418-ZCTA cohort "
         "by ZIP3 so whole groups never split, reserve 89 ZCTAs in four groups as a held-out test "
         "scored once at the very end, and nest the cross-validation on the 329 training ZCTAs — an "
         "outer five folds to estimate error, an inner four folds to tune, with all preprocessing and "
         "tuning fit inside the training folds. Prediction pipeline and evaluation procedure are "
         "different things, and so are their error numbers. Now the results.")

# =====================================================================================
# SLIDE 8 — Regression evaluation
s = slide()
title_bar(s, 'Regression evaluation: the honest error', 'MILESTONE 3 · REGRESSION RESULTS')
pic_fit(s, A / 'chart_regression.png', 0.4, 1.25, 8.4, 5.95)
panel(s, 8.95, 1.45, 4.05, 5.6, 'Reading the metrics', [
    'MAE = typical error (EVs/1k); RMSE penalizes big misses; R² = variance explained.',
    'Income alone: 48.95 → 27.78. Forests edge out Ridge; the 2- and 4-feature forests tie.',
    'Selected 2-feature RF (400 trees, min-leaf 5): nested MAE 26.25 — chosen for parsimony.',
    'Procedure-level MAE 26.84 = the honest estimate including selection (not another model).',
    'Held-out 23.01, R² 0.134 — low R² (negative in 3 of 4 groups) = limited geographic generalization.',
    'p = 0.68: no statistically significant difference detected between the two forests.'], bsize=13)
notes(s, "[1:15] Three metrics: MAE is the typical error in EVs per 1,000 households, RMSE punishes "
         "large misses, R-squared is variance explained. Income alone takes MAE from 48.95 to 27.78; "
         "the forests edge out Ridge, and the two- and four-feature forests are a near-tie. We select "
         "the two-feature Random Forest — 400 trees, minimum leaf five — with a nested MAE of 26.25, "
         "chosen for parsimony. The bar set apart is the procedure-level MAE, 26.84: that repeats the "
         "whole selection inside every fold, so it's the honest estimate of the procedure — not a "
         "separate model. On the one-time held-out test we get MAE 23.01 but R-squared only 0.134, "
         "and it's negative in three of four groups — a clear signal that geographic generalization "
         "is limited. And with p = 0.68 we say no statistically significant difference was detected "
         "between the forests, so parsimony decides. Regression answered RQ1; clustering begins RQ4.")

# =====================================================================================
# SLIDE 9 — K-Means clustering
s = slide()
title_bar(s, 'Clustering: who looks underserved, and where', 'MILESTONE 3 · K-MEANS (UNSUPERVISED)')
pic_fit(s, A / 'chart_clusters.png', 0.4, 1.3, 12.5, 3.95)
panel(s, 0.5, 5.35, 6.0, 1.8, 'Why clustering, and how', [
    'Unsupervised: let the data reveal community types, no target.',
    '4 standardized features; k=3 by highest silhouette (0.40); bootstrap ARI 0.74 = reasonably stable.'], bsize=13.5)
panel(s, 6.8, 5.35, 6.0, 1.8, 'The key finding', [
    'Three genuinely different community types — not one "underserved" group.',
    'Candidate-underserved split across TWO clusters: 37 in affluent C1, 39 in lower-income C2.'], bsize=13.5, ec=GREEN)
notes(s, "[1:10] For RQ4 we cluster with K-Means on four standardized features: adoption, income, "
         "renter share, ports. k = 3 by highest silhouette, 0.40; bootstrap ARI 0.74 means it's "
         "reasonably stable. Three genuinely different profiles: cluster 0 small and well-supplied; "
         "cluster 1 affluent, highest adoption, thin supply; cluster 2 the large lower-income "
         "majority where 44% have no ports. The key finding: our candidate-underserved screen doesn't "
         "land in one group — 37 are in affluent cluster 1, 39 in lower-income cluster 2. "
         "'Underserved' means different things in different places, which is why we need a ranking "
         "that weighs demand, access, and equity together.")

# =====================================================================================
# SLIDE 10 — Composite ranking
s = slide()
title_bar(s, 'Composite need ranking: a transparent, auditable score', 'MILESTONE 3 · PRIORITY RANKING')
pic_fit(s, A / 'chart_ranking.png', 0.4, 1.25, 8.6, 4.6)
panel(s, 9.15, 1.4, 3.85, 5.5, 'And the equity trade-off', [
    'Each ZCTA scored, ranked into 5 tiers; tier 1 = 84 ZCTAs.',
    'Weighting equity vs the access-only zero-supply group (146):',
    'renter-heavy share rises 31% → 64%…',
    '…but lower-income share falls 64% → 49%.',
    'A trade-off between definitions of need — so we show both, not one "best" list.'], bsize=13.5, ec=GREEN)
notes(s, "[1:10] To prioritize, a transparent composite with three auditable components: demand is "
         "observed adoption; access is scarcity, one minus the percentile rank of ports per thousand; "
         "equity is the mean of the renter-share rank and one minus the income rank. Each component "
         "is a percentile rank over the 418-ZCTA cohort, combined "
         "with fixed weights 0.33 / 0.34 / 0.33 — distinct from the H3 weights on the next slide. "
         "That gives five tiers, 84 ZCTAs in tier 1. The finding is a trade-off: versus scarcity "
         "alone, weighting equity raises renter-heavy share 31 to 64 percent but lowers lower-income "
         "share 64 to 49. Neither dominates, so we report both. Now RQ3 — geography.")

# =====================================================================================
# SLIDE 11 — Urban/rural
s = slide()
title_bar(s, 'Urban vs rural: coverage, not total ports', 'MILESTONE 3 · GEOGRAPHIC FINDING · RQ3')
pic_fit(s, A / 'chart_urban_rural.png', 0.4, 1.3, 9.0, 5.4)
panel(s, 9.5, 1.45, 3.5, 5.3, 'The nuance', [
    'Total ports per 1,000 hh are similar (3.36 urban vs 3.15 rural).',
    'But zero-supply prevalence is 10% urban vs 64% rural.',
    'Level 2 density falls 2.68 → 1.96 urban to rural.',
    'So the gap is coverage and local Level 2 — not total ports.'], bsize=14)
notes(s, "[1:00] RQ3 — urban versus rural, and the wording matters. By total ports per household, "
         "the two look almost the same: 3.36 versus 3.15. The real difference is coverage: 10% of "
         "urban ZCTAs have no public port versus 64% of rural ones, and local Level 2 density drops "
         "from 2.68 to 1.96. So rural Colorado isn't short on total ports in aggregate — it has far "
         "more communities with nothing at all. Don't say 'rural has fewer chargers'; say 'rural has "
         "far more areas with none.' Now the Milestone 4 extension at a finer scale.")

# =====================================================================================
# SLIDE 12 — H3 extension
s = slide()
title_bar(s, 'Preliminary H3 screening + road-network check', 'MILESTONE 4 · PRELIMINARY EXTENSION')
pic_fit(s, A / 'site_selection_map.png', 0.4, 1.3, 7.3, 5.85)
panel(s, 7.9, 1.45, 5.1, 5.6, 'A finer, county-level screen', [
    'Zooms the ZCTA picture to H3 resolution-9 hexagons in two counties.',
    'Boulder 2,664 ranked cells, Denver 2,437; weights 40/35/25 are proposed — not validated.',
    'Road-network check: broad rank agreement (Spearman 0.93 / 0.95)…',
    '…but individual top cells move (top-25 retention 21/25 Boulder, 12/25 Denver).'], bsize=13.5, ec=ORANGE)
tf = box(s, 7.9, 6.55, 5.1, 0.7)
para(tf, 'Preliminary, not a siting result: hexagons are analysis units, not confirmed or buildable '
         'sites — we report priority groups, not exact ranks.', 12.5, ORANGE, bold=True, first=True)
notes(s, "[1:00] The Milestone 4 extension: what does a finer screen add? We zoom to H3 "
         "resolution-9 hexagons in Boulder and Denver — 2,664 and 2,437 ranked cells, with weights "
         "40/35/25, proposed and distinct from the statewide ZCTA weights. We stress-tested the "
         "access component by swapping straight-line for an actual OSM road-network: broad ordering "
         "holds (Spearman 0.93, 0.95) but individual top cells move — only 12 of Denver's top 25 "
         "stay. So it's preliminary: hexagons are analysis units, not buildable sites, and we report "
         "priority groups, not exact ranks. Let me close with what we learned.")

# =====================================================================================
# SLIDE 13 — Lessons, limitations, conclusion
s = slide()
title_bar(s, 'Lessons, limitations, and conclusion', 'GROUP 1 · WRAP-UP')
panel(s, 0.5, 1.4, 6.0, 3.5, 'What we established', [
    'Income is the dominant correlate of adoption.',
    'Underserved areas span multiple community types.',
    'Equity weighting trades renter-heavy for lower-income representation.',
    'Rural gap is coverage, not total ports.',
    'Road-network check: strong overall rank agreement (Spearman 0.93/0.95), but individual top cells shift.'], fc=RGBColor(0xe8, 0xf3, 0xee), ec=GREEN, headcolor=GREEN, bsize=13.5)
panel(s, 6.8, 1.4, 6.0, 3.5, 'What we did NOT establish', [
    'No causal effects; no utilization or usability.',
    'No home-charging access measured.',
    'No confirmed or buildable sites.',
    'Limited generalization (13 train / 4 test ZIP3 groups).'], fc=RGBColor(0xfb, 0xee, 0xe6), ec=ORANGE, headcolor=ORANGE, bsize=13.5)
tf = box(s, 0.5, 5.05, 12.4, 2.3)
para(tf, 'Lessons learned', 17, NAVY, bold=True, first=True, space_after=5)
for t in ['Geographic leakage is real and measurable — validate by place, not at random.',
          '"Zero vs missing" is a defining modeling decision, not a detail.',
          'Transparent, separately-weighted components beat an opaque score for a planning tool.']:
    para(tf, t, 14.5, DARK, bullet=True, space_after=5)
para(tf, 'Conclusion: the project narrows where to look next — a defensible, equity-aware shortlist, '
         'fully reproducible (137 tests, frozen outputs, seed 42). Next: travel-time/accessibility, '
         'real utilization data, and site feasibility.', 14.5, DARK, space_after=4)
notes(s, "[0:55] To wrap up. What we established: income is the dominant correlate; underserved "
         "areas span multiple community types; equity weighting is a trade-off; the rural gap is "
         "coverage; and the road-network check shows strong overall rank agreement though individual "
         "top cells shift. What we did not "
         "establish, and want to be honest about: no causality, no utilization, no home charging, no "
         "buildable sites, and limited generalization from just 13 training and 4 test groups. Three "
         "lessons: geographic leakage is real, so validate by place; 'zero versus missing' is a "
         "defining decision; and transparent weighted components beat an opaque score. Bottom line — "
         "the project narrows where a planner should look next, it's fully reproducible, and the next "
         "steps are travel-time accessibility, real utilization, and site feasibility. Thank you — "
         "questions?")

prs.save(str(OUT))
print('saved', OUT.relative_to(ROOT), 'with', len(prs.slides._sldIdLst), 'slides')
