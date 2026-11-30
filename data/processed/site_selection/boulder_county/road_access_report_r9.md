# Road-network accessibility: Boulder County (H3 res 9)

> Preliminary screening evidence. Road distance and free-flow drive time replace straight-line distance in the access component only; the committed Preliminary H3 Screening Rank is not modified.

## Inputs

- OSM drive network retrieved 2026-11-30T21:13:03+00:00 (osmnx 2.2.0), county + 15000 m buffer: 47,824 nodes downloaded, 47,690 in the largest strongly connected component.
- Public stations in the buffered area: 722 (frozen AFDC snapshot).
- Eligible cells: 2,664; unreachable: 0; snapped farther than 1000 m: 0.

## Distances (eligible cells)

| measure | min | p25 | median | p75 | p95 | max |
|---|---|---|---|---|---|---|
| straight-line km | 0.015 | 0.449 | 0.827 | 1.368 | 2.96 | 12.095 |
| road km | 0.062 | 0.877 | 1.501 | 2.413 | 5.295 | 20.152 |
| drive min (free flow) | 0.0 | 0.94 | 1.68 | 2.59 | 5.48 | 22.52 |
| road / straight | 1.0 | 1.436 | 1.704 | 2.232 | 4.127 | 100.714 |
| cell snap m | 0.1 | 52.4 | 99.45 | 204.475 | 437.395 | 908.6 |

Eligible cells whose nearest station by road differs from the straight-line nearest: 1,062.

## Rank change vs the straight-line rank

| access measure | Spearman | top-N overlap | top-10% overlap | median abs change | max abs change |
|---|---|---|---|---|---|
| network | 0.9278 | 21 (top25) | 80.2% | 136 | 1657 |
| drive_time | 0.9043 | 18 (top25) | 79.4% | 146 | 1667 |

## Municipalities of the top 100 cells

- straight_line: Longmont 98, unincorporated 1, Boulder 1
- network: Longmont 88, unincorporated 6, Boulder 6
- drive_time: Longmont 79, Boulder 17, unincorporated 4

## What this does and does not show

- Road-network distance and free-flow drive time replace straight-line distance as evidence of charger proximity. They do not include traffic, congestion, parking, or charger availability.
- OpenStreetMap is volunteer-mapped; speeds are tagged maxspeed where present and highway-type averages otherwise (40 km/h fallback for road types with no tagged speed). Drive times are free-flow estimates, not observed travel times.
- Hexagon centres are snapped to the nearest drivable road node; the straight-line snap legs are added to the network distance but not to the drive time.
- Only the access component changes. Demand, equity, eligibility, weights, and the tie-break rule are the committed Preliminary H3 Screening Rank values; the committed rank itself is not modified.
