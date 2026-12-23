# P1 • Santa Barbara archive benchmarks

Run `python -m wn3pg.record_labels /path/to/pinned-data-checkout` privately. The report uses the longest flight in each route class independently, by Pacific takeoff date. A day can count in both columns. Seasonal counts cover October–May and use the ending year. Prior bests include summer. Exceeds means strictly longer. Near or above includes ties and flights reaching 95% of the previous best. The first flight establishes a baseline.

Ridgecast data revision `e77f03422c4743e89193ce3dc044eb3c0bc0b64f` has 7,387 checked Pacific dates from 2006-10-01 through 2026-12-21. Checks cannot prove complete pilot participation. These are archive bests, not official records.

| All months | Triangle | Free flight |
|---|---:|---:|
| Longest recorded km | 144.099 | 184.760 |
| Date | 2026-12-06 | 2020-03-18 |
| Days ≥100 km | 27 | 52 |
| Days ≥120 km | 9 | 16 |
| Days ≥130 km | 3 | 12 |
| Days ≥140 km | 1 | 10 |

The named launches are EJ Bowl, Skyport and VOR. The audit excluded 125 other-launch entries, found no duplicate IDs and combined 530 free triangles with 57 FAI triangles. Explicit out-and-returns count as triangles. None were explicitly tagged. All 2,436 FREE_FLIGHT entries lack independent geometry verification. Do not claim a verified one-way record without track review.

## Handoff to R1 and P3

Use `snapshot(directory)` for settled outcomes. Use `issued_benchmark(outcomes, target, directory, issued, start)` with a separate data revision available at issuance and an explicit history start. It filters check times before resolving corrections. For batches, cache snapshots per issuance and pass them as available to benchmark. Preserve missing outcomes as unknown. Exclude incomplete baselines from prospective record evaluation.

For retrospective discovery only, passing the final snapshot as both outcomes and available reconstructs earlier flight dates but cannot establish when uploads were known. In October–May over calendar years 2024–2026 this finds three triangle days reaching 95% of the prior archive best (2025-01-12, 2026-04-17, 2026-12-06) and zero free-flight days. Do not fit a binary record classifier on this sample.

The pinned export has zero complete days with checks available by 2026-12-06 12Z. R1 must preserve immutable issuance-time archive versions or prior maxima going forward. Use earlier data commits only where independently available. Keep retrospective counts separate from live skill.
