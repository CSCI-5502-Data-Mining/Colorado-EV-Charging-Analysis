# Road-network accessibility: Denver County (H3 res 9)

> Preliminary screening evidence. Road distance and free-flow drive time replace straight-line distance in the access component only; the committed Preliminary H3 Screening Rank is not modified.

## Inputs

- OSM drive network retrieved 2026-11-30T21:26:31+00:00 (osmnx 2.2.0), county + 15000 m buffer: 89,794 nodes downloaded, 89,527 in the largest strongly connected component.
- Public stations in the buffered area: 1,160 (frozen AFDC snapshot).
- Eligible cells: 2,437; unreachable: 0; snapped farther than 1000 m: 0.

## Distances (eligible cells)

| measure | min | p25 | median | p75 | p95 | max |
|---|---|---|---|---|---|---|
| straight-line km | 0.011 | 0.408 | 0.714 | 1.1 | 1.741 | 2.882 |
| road km | 0.031 | 0.732 | 1.165 | 1.679 | 2.579 | 5.059 |
| drive min (free flow) | 0.0 | 0.75 | 1.29 | 1.9 | 2.952 | 5.22 |
| road / straight | 0.993 | 1.344 | 1.522 | 1.882 | 3.65 | 15.989 |
| cell snap m | 1.9 | 39.1 | 62.5 | 94.5 | 195.08 | 623.8 |

Eligible cells whose nearest station by road differs from the straight-line nearest: 893.

## Rank change vs the straight-line rank

| access measure | Spearman | top-N overlap | top-10% overlap | median abs change | max abs change |
|---|---|---|---|---|---|
| network | 0.9488 | 12 (top25) | 81.6% | 93 | 1579 |
| drive_time | 0.9484 | 12 (top25) | 84.0% | 90 | 1355 |

## Municipalities of the top 100 cells

- straight_line: Denver 100
- network: Denver 100
- drive_time: Denver 100

## What this does and does not show

- Road-network distance and free-flow drive time replace straight-line distance as evidence of charger proximity. They do not include traffic, congestion, parking, or charger availability.
- OpenStreetMap is volunteer-mapped; speeds are tagged maxspeed where present and highway-type averages otherwise (40 km/h fallback for road types with no tagged speed). Drive times are free-flow estimates, not observed travel times.
- Hexagon centres are snapped to the nearest drivable road node; the straight-line snap legs are added to the network distance but not to the drive time.
- Only the access component changes. Demand, equity, eligibility, weights, and the tie-break rule are the committed Preliminary H3 Screening Rank values; the committed rank itself is not modified.
