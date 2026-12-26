# Distance and participation replay

**Hold production.** No tested replacement improved detection of both 100 and 120 km flights without losses at other leads. No model files or alerts changed.

Run `python -m wn3pg.outcome_replay out DATA_DIR` with P3 rawday.json and the P1 archive. Results are private aggregate JSON. Use prior calendar years with a lead plus two-day exclusion at each year boundary. The two evaluation years are 2025 and 2026, October–May, 12Z, leads 0, 1, 3, 5 and 7. These are development dates with settled labels. The comparator reconstructs production logic using each fold's historical library. It is not a prospective test of the deployed artifact.

| Same-day method | Triangle ≥100 / ≥120 (25 alerts) | Free ≥100 / ≥120 (24 alerts) |
|---|---:|---:|
| Current ranking | 6 / 4 | 5 / 2 |
| Pilot-adjusted distance boosting | 5 / 3 | 3 / 2 |
| Share exceeding personal 90th percentile | 3 / 1 | 3 / 2 |
| Boosted distance, local weather | 5 / 3 | 3 / 2 |
| Boosted distance, local and synoptic | 5 / 3 | 3 / 2 |
| All-day 90th quantile | 5 / 3 | 4 / 2 |
| Conditional 90th quantile | 3 / 1 | 3 / 2 |
| Combined score | 5 / 3 | 4 / 2 |

The comparison uses identical annual route-specific alert counts to the baseline 90th and 95th cutoffs, freezing route selection and separating ties fractionally. All-date average precision also tests ranking independently of the route selection. Repeated horizons are dependent. There were five 120 km dates in each category for day zero. The archive cannot verify one-way geometry.

- Pilot performance uses the best distance per pilot, date and route. Relative distance scales by 100 divided by the pilot's prior 90th percentile shrunk toward 100 km with ten pseudo-observations, capped at 0.7–1.4. The participation target is the number beating their own prior 90th percentile divided by eligible pilots plus two, requiring ten prior route days. Identifiers never enter model features or outputs. These proxies still reflect turnout.
- LightGBM estimates the mean and 50th, 90th and 95th conditional quantiles with 60 shallow trees. All-day models encode no recorded route as zero. Conditional models fit only dates with that route recorded. Quantiles refer to daily reported maxima, not pilot skill. Median and upper quantile losses are compared against the prior training quantile. The all-day 90th model beat that constant in all ten folds per route, yet underperformed for long-flight alert selection.
- The archived synoptic ablation tests 18 local/offshore 500 hPa height, temperature, advection, vorticity, gradient and six-hour change features. Isolated synoptic features missed all same-day 100 km triangles at the 90th budget. No direct divergence, moisture transport, pressure tendency or trough tracking is inferred. No full-day corridor experiment.
- The fixed blend uses 80% baseline rank and 20% of the mean of four distance estimates. An Excellent-only ordering adds one tenth of that distance mean within the top band. Both are experimental scores, never calibrated percentiles. The latter improved triangle average precision in 18 of 20 year/lead/threshold comparisons but lost one, tied one and added no triangle hits at either alert budget. It lost one free-flight hit across matched comparisons. No prospective promotion warranted.
