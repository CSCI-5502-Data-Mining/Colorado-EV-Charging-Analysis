# Reference audit (internal; not part of the formatted bibliography)

How each citation's bibliographic metadata and any attributed claim were verified. This file keeps the
verification trail out of the ACM reference list, where such process notes do not belong. Nothing in the
manuscript or `references.bib` was filled in from memory.

## Scholarly sources

- **Gifford & Barbier 2026, *Energy Policy* 211, 115098.** Metadata verified via the Crossref DOI record
  (`10.1016/j.enpol.2026.115098`). The full journal article is paywalled; the claims the manuscript
  attributes to it (Washington State county panel 2019–2023; charging associated with higher battery-EV
  adoption concentrated in higher-income counties; fast chargers across a wider income range; no significant
  plug-in-hybrid relationship) were read directly from the first author's doctoral dissertation (Colorado
  State University, Mountain Scholar), which reports the same study. The manuscript attributes these as the
  authors' findings and states the dissertation provenance in-text.

- **Lee et al. 2025, *Applied Energy* 378(PA), 124795.** Metadata verified via the Crossref DOI record and
  the OSTI/DOE PAGES record (`10.1016/j.apenergy.2024.124795`). The full article was not accessed; the single
  claim used (income gap in public-charger access roughly three times that for gas stations nationally) is the
  headline the author team publicized through NREL / the Boston University Institute for Global Sustainability.
  No finer sub-claims are drawn from the paper. The manuscript states this provenance in-text.

- **CDOT 2022, Colorado NEVI Plan.** Read directly from the official PDF
  (`co_neviplan_2022_final-1.pdf`). Used only for the renter/multifamily access-barrier motivation, which is
  present verbatim in the plan's text.

- **Methods citations** — Varma & Simon 2006 (`10.1186/1471-2105-7-91`), Roberts et al. 2017
  (`10.1111/ecog.02881`), Rousseeuw 1987 (`10.1016/0377-0427(87)90125-7`), Hubert & Arabie 1985
  (`10.1007/BF01908075`), Lloyd 1982 (`10.1109/TIT.1982.1056489`; the IEEE publication of Lloyd's 1957 Bell
  Labs work), Breiman 2001 (`10.1023/A:1010933404324`), Boeing 2017
  (`10.1016/j.compenvurbsys.2017.05.004`), Pedregosa et al. 2011 (JMLR 12(85):2825–2830, verified on the JMLR
  page). All metadata Crossref- or publisher-verified.

## Data sources (as used by the pipeline; access dates in `references.bib`)

- **Atlas EV Hub** registration file: downloaded 2026-10-15; latest DMV snapshot in the file is 2026-07-07.
  The live page later listed a newer Colorado snapshot (2026-09-01), which was not used.
- **AFDC** station download: 2026-10-15 (Electric / Public / Existing / Colorado).
- **ACS 2024 5-year**: retrieved 2026-10-15 and 2026-11-08.
- **2020 Census DHC / PL 94-171** and **TIGER/Line 2020**: retrieved 2026-11-08 and 2026-11-29; SHA-256 and
  server Last-Modified dates recorded in `docs/provenance.csv`.
- **OpenStreetMap** drive network: retrieved 2026-11-30 (Open Database License).
- **H3**: h3-py 4.x, resolution 9.
