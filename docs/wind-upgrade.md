# Wind upgrade decision

Hold production. The 64-member adjustment improved some short-range rankings but lost five-day average precision in the 2026 development fold. No change to public XC percentiles, type, launch, one-way scoring or Excellent cutoff.

## Experiment

Run `python -m wn3pg.wind_upgrade out DATA_DIR ARCHIVE_DIR` with P3 rawday.json, P1 Ridgecast checkout and lowair.zip plus members.zip. No new cloud reads. Test October–May targets in calendar years 2025 and 2026 with earlier calendar years for training, excluding the forecast lead plus two days at the boundary. Refit seasonal anomalies and feature scaling per fold. This reconstructs baseline logic from historical inputs and settled labels. These dates were already explored and cannot count as independent future evidence.

Use 12Z leads 0, 1, 3, 5 and 7. Keep the existing route selection, including ties, so only triangle-selected days compete. Count independent triangle maxima even where free flight scored higher. Negative labels mean no qualifying upload. Compare within year and lead using the same number of triangle alerts at each cutoff. Split boundary ties uniformly. Repeated leads are dependent. Days 2, 4, 6 and other cycles have no equivalent replay here.

1. Smooth direction score at 925 hPa for 11 AM, noon and 3 PM Pacific. Half credit around 10 mph from south or 6 from east and west with a ±2 mph transition. Taper into northerly sectors. Use the weakest hour of the mean wind vector.
2. Score each of 64 members at its weakest hour, then average. Also extract sustained half-credit agreement, any speed over 10 mph, strengthening by more than 2 mph, directional coherence and sustained sub-10 mph speed across all six 850 hPa corridor cells.
3. Test 7, 15 and 25 inverse-distance neighbors with the original XC60 label. Triple squared-distance weight for 925 hPa wind components and double it for the corridor fraction after standardization. Keep the original free-flight representation.
4. Within Excellent only, test a five-point ensemble bonus and a combined ensemble plus weighted-neighbor bonus. These are ordering scores, not percentiles. Also test a deployable-in-principle fixed adjustment of five times (agreement score minus 0.5), rounded and bounded to 90–100 inside Excellent. This experimental score is not calibrated as a percentile.

## Matched alerts

Same-day 95th-percentile budget, 13 alerts. Baseline caught 5 recorded 100 km and 3 recorded 120 km triangle days. Direction, ensemble and both Excellent rerankings tied. Weighted KNN caught 3/1, 4/2 and 4/2 respectively. At the 90th cutoff an Excellent-only reorder necessarily preserves membership.

| Lead | 95th budget | Baseline 100 / 120 hits | Ensemble reorder 100 / 120 hits |
|---|---:|---:|---:|
| 0 | 13 | 5 / 3 | 5 / 3 |
| 1 | 15 | 4 / 2 | 4 / 2 |
| 3 | 12 | 1 / 1 | 2 / 2 |
| 5 | 19 | 4 / 3 | 4 / 3 |
| 7 | 18 | 1 / 1 | 1 / 1 |

At the 98th budget the ensemble reorder gained one hit at both distances at leads 1 and 7. No other lead changed. Those budgets were only two dates each. Annual top K cannot be known at forecast time.

## Fixed adjustment

At 95, the fixed rule caught Dec 6 at lead 3, increasing 120 km hits from 1 to 2 with 11 vs 12 alerts. At 98 it added a same-day false alert and a lead-3 false alert. On 2026 lead 5, average precision across triangle-selected dates decreased from 0.395 to 0.303 for 100 km and from 0.500 to 0.369 for 120 km. The 2025 fold improved at that lead. The small, conflicting samples do not support changing production or choosing a different rule after inspecting individual leads. Preserve unseen dates for confirmation.
