# P2 • Weather on long Santa Barbara flight days

Exploratory WN3 replay for October–May dates in calendar years 2025–26. This is a comparison of long flights within Excellent, not a validated record predictor. The free-flight category uses Ridgecast scoring labels without independent geometry checks. See [P1](record-labels.md).

## Same-day 12Z forecasts

All five 120+ km triangle days and all five 120+ km free-flight days ranked Excellent. Each was compared with up to three other Excellent dates with a shorter flight recorded in that class, within ten rank points and 60 days of seasonal position. There were 13 distinct triangle controls and 12 free-flight controls. Controls may be reused. Each case gets equal weight. The comparison includes shorter flights of any length in the same class.

| WN3 feature | Triangle ≥120 | Matched | Free ≥120 | Matched |
|---|---:|---:|---:|---:|
| Peak absolute along-ridge 925 hPa wind, m/s | 1.37 | 1.82 | 2.82 | 1.85 |
| Peak absolute cross-ridge 850 hPa wind, m/s | 1.45 | 1.93 | 2.65 | 2.11 |
| 850 hPa speed change, m/s | −0.72 | 0.00 | +0.86 | +0.52 |
| 11 AM 925–850 hPa lapse, °C/km | 6.72 | 6.95 | 7.89 | 7.08 |
| Members with lapse above 6 at all three times | 72% | 81% | 91% | 75% |
| Western corridor minimum solar energy, MJ/m² | 11.33 | 10.47 | 13.37 | 12.31 |

Wind peaks use the larger magnitude at 11 AM or 3 PM Pacific, with ridge bearing 103°. Speed change is 3 PM minus 11 AM. Sustained lapse samples 11 AM, noon and 3 PM. Solar energy sums the five hourly fields ending at 11 AM through 3 PM at each cell, then takes the spatial minimum.

## What P3 should test

- Triangles: start with lower cross-ridge wind and decreasing afternoon wind. Both differences were negative at 100, 120 and 130 km. The 120 km comparison favored lower cross-ridge wind in all five cases. The difference was nearly zero on day 1. Do not extrapolate to every lead.
- Free flights: test stronger along-ridge flow and steeper morning lapse. Both differences were positive at all three thresholds. Wind magnitude alone cannot establish a tailwind. Compare signed wind separately with verified track directions when available.
- Both: test corridor sunlight as an incremental feature. The western difference was positive at all three same-day thresholds but turned negative for triangles at days 5 and 7. The lapse difference for triangles changed sign across thresholds. Ensemble wind spread did not consistently distinguish the groups.
- Use all distances and compare with rank-only baselines on unseen dates. At 100 km there were 10 matched triangle cases and 14 free-flight cases. At 130 km there were only two per class. Repeated leads are dependent and thresholds overlap. No significance or operational skill is claimed.

## Reproduction and limits

Run `python -m wn3pg.record_features out DATA_DIR ARCHIVE_DIR` with private rawday.json and rebuilt.npz under out, P1's pinned Ridgecast checkout, and corridor.zip and west.zip. JSON stats are case mean, matched mean, paired mean difference and number of positive differences. The replay uses prior-year neighbors and reference ranks, with the higher rounded rank defining Excellent at 80. The rebuilt archive differs in checksum from production. Refit all upstream transforms within training folds for P3. This snapshot uses retrospective recorded outcomes. Controls are for analysis only.

The 20 features use archived local vectors and corridor summaries. No new cloud extraction or 700 hPa winds. Surface warming, solar input and lapse are proxies. Direct early usable lift, sustained thermal strength, sub-925 hPa inversion breakup, route-wide 925 hPa winds and late-day lift after 3 PM remain untested. Inventory profiles and existing cached forecasts before spending on new extraction. No changes to public ratings.
