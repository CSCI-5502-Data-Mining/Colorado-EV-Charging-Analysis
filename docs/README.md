# Docs

Place milestone notes, meeting logs, and longer write-ups here.

- Milestone 0 proposal: problem, goal, data sources, and constraints (approved idea).
- Milestone 1: project framing on the website (`index.html`) plus this repository setup.

## Milestone 2 artifacts

- [`provenance.csv`](provenance.csv) - source, provider, URL, access date, snapshot, geography, time coverage, raw row/column counts, original unit, license/terms, and limitations for all three data sources (Atlas EV, AFDC, Census ACS).
- [`data_dictionary.csv`](data_dictionary.csv) - every column in `data/processed/colorado_ev_zcta_clean.csv`: name, type, units/categories, meaning, source, and notes.
- [`limitations.md`](limitations.md) - quality, bias, ethics, and methodological limitations (ZIP≠ZCTA proxy join, temporal mismatch, missingness is not zero, urban/rural needs formal classification, etc.).
- [`website_section_template.md`](website_section_template.md) - ready-to-publish Data / Data Exploration section with the before/after cleaning audit table and the five chart findings, for the project website.

The reproducible pipeline that generates the processed dataset and the five figures lives in `src/` (`fetch_acs.py`, `prepare_and_eda.py`); the narrative walkthrough is in `notebooks/cleaning_and_preprocessing.ipynb`. See the repository root `README.md` for how to reproduce.
## H3 site selection Phase 1 (pilot foundation)
- [`site_selection_data_dictionary.csv`](site_selection_data_dictionary.csv): fields in every `data/processed/site_selection/` output.
- `provenance.csv` now also lists the four Phase 1 Census sources: TIGER/Line 2020 ZCTA5 and Colorado blocks, 2020 PL 94-171 block occupancy, and 2020 DHC ZCTA housing.
- `limitations.md` items 11-17 cover Phase 1 limits: hexagons are not sites, no H3 household estimates, centre-containment edge effects, straight-line access, mailing ZIP vs polygon, 2020 disclosure-avoidance noise, the 80840 special-use case, and no utility data.
- The data-quality and coverage report is generated at `data/processed/site_selection/pilot_qa_report_r9.md`.
- County screening (Boulder County 08013, Denver County 08031): reports at `data/processed/site_selection/{boulder_county,denver_county}/coverage_report_r9.md`, the interactive page `site-selection.html`, and `limitations.md` items 18-23 on the Preliminary H3 Screening Rank. `provenance.csv` adds the TIGER/Line 2020 county file.
