# P3 • Hold the record flag

The P2 weather features failed to improve same-day selection over percentile alone. Keep the public rating unchanged. Neither method earns a record badge.

## 2025–26 same-day development replay

Each cell shows days caught by percentile / weather. Both methods issued the same number of alerts per calendar year, lead and route. Each route is a separate experiment. Alert counts are per experiment.

| Outcome | Recorded days | ≥95 (18 alerts) | ≥98 (5 alerts) | ≥99 (4 alerts) |
|---|---:|---:|---:|---:|
| Triangle ≥100 km | 10 | 7 / 2 | 4 / 0 | 3 / 0 |
| Triangle ≥120 km | 5 | 3 / 0 | 1 / 0 | 1 / 0 |
| Triangle ≥130 km | 2 | 1 / 0 | 0 / 0 | 0 / 0 |
| Triangle ≥95% of prior archive best | 3 | 1 / 0 | 0 / 0 | 0 / 0 |
| Free ≥100 km | 15 | 6 / 4 | 2 / 1 | 1 / 0 |
| Free ≥120 km | 5 | 2 / 2 | 1 / 1 | 0 / 0 |
| Free ≥130 km | 2 | 1 / 0 | 0 / 0 | 0 / 0 |

No free-flight day reached 95% of the previous archive best. At the 95th percentile the baseline caught three of five long triangle days but 15 of 18 alerts lacked a recorded 120 km triangle. The weather model missed all five across the three partial or full October–May seasons. For free flights at 120 km, weather led 3–2 at days 3 and 5 but trailed 1–2 at day 1 and 3–4 at day 7. No consistent improvement.

## Method and limitations

Run `python -m wn3pg.record_replay out DATA_DIR ARCHIVE_DIR` using the inputs in [P2](record-features.md). Only rawday.json is needed from out. Results include false alerts by season ending year, counts with recorded flights, and earliest lead selected across 0, 1, 3, 5 and 7 days (−1 means missed). Earliest lead is retrospective. Top K requires the year's complete set of scores and cannot issue a live warning.

Rebuild the 12Z XC ranking with prior calendar years, purging the lead plus two days before January 1 and refitting seasonal height adjustments on training data. This changes some ranks from P2. For each route fit a separate inverse-distance weighted mean of the 15 nearest earlier dates with that route recorded. Use all observed distances. Compare the highest estimated distances within Excellent with the higher of the two XC ranks. Triangle weather uses drift, crosswind, speed growth and western sunlight. Free-flight weather uses drift, morning lapse, warming and afternoon and western sunlight. Route labels follow Ridgecast and lack geometry verification.

The paired bootstrap resamples positive dates separately per lead for recall differences conditional on fixed alert sets. Repeated lead times are dependent. Counts of recorded flights reflect participation. Missing uploads cannot establish actual flight potential. Prior bests use flight dates in the final snapshot, not verified upload availability. P2 selected features using these dates, so this is development evidence only. Preserve future issued predictions for independent evaluation. Before any P4 activation require a deployable cutoff, prospective validation and evidence across seasons.
