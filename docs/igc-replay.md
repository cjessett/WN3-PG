# Can GPS tracks improve the Santa Barbara XC ranking?

**Keep the serving models.** A small adjustment for afternoon climbing made little difference overall and failed to generalize across seasons. This is an offline comparison against the [historical production recipes](expanded-hrrr.md), using the same development periods. It does not measure prospective deployment performance.

## What the tracks support

All 86 logs on 85 Pacific dates passed the existing 40 km launch filter. We used moving GPS windows above approximately 2,000 ft MSL in the coastal corridor. Each ten-minute clock block needs at least five minutes of sampled motion. Two non-overlapping windows of at least 30 seconds with 270° net turning and 0.5 m/s gain or better mark a climbing block. Each date counts once.

| Measurement | Pacific hours | Dates | Available for training before each test |
|---|---|---:|---:|
| Share of climbing blocks across the corridor, at least two observed blocks | 2–5 PM | 42 | 17, 28 |
| Average westward progress in blocks with at least 500 m net westward gain near Casitas | 2:30–4 PM | 15 | 4, 6 |
| Share of climbing blocks near Santa Barbara | 9–10:30 AM | 3 | 1, 1 |

I used a minimum of 15 earlier matched dates to fit an exploratory model. Only afternoon climbing qualified. Unobserved hours are missing. A pilot landing early, flying straight or choosing to go east can affect these results. The measurements cannot establish when lift ceased, whether returning was possible or when the first thermal developed. The westward filter misses failed attempts. Additional tracks should include short flights and unsuccessful returns.

## XC60 average precision

Higher values indicate better ranking of days with a recorded flight worth at least 60 XContest points. Each lead used the same 380 dates.

| Test period | Days | Today baseline | Today adjusted | Tomorrow baseline | Tomorrow adjusted |
|---|---:|---:|---:|---:|---:|
| Jan–May 2025 | 144 | 0.75514 | 0.75573 | 0.72506 | 0.71972 |
| Oct 2025–May 2026 | 236 | 0.49547 | 0.48109 | 0.39323 | 0.39563 |
| Pooled | 380 | 0.57272 | 0.57320 | 0.51087 | 0.51054 |

For a fixed budget of 38 highest-ranked days, both versions caught seven 100 km triangle days and three 120 km triangle days at each lead. The 100/120 km one-way counts stayed at 6/2 today and 5/2 tomorrow. XC60 hits held at 20 today and fell from 19 to 18 tomorrow. This fixed-budget comparison differs from applying the live Excellent threshold.

## Method and reproduction

Fit a standardized ridge regression with penalty 10 per lead on HRRR late boundary-layer depth, lapse change, cloud, corridor heat and light wind. Exclude the last 16 days plus lead before each test. Rank the predicted climbing fraction against earlier forecast predictions, then give it 5% weight and the original WN3/HRRR raw blend 95%. Test-day tracks never enter the forecast. The original blend uses route-weighted neighbors today and standard neighbors tomorrow.

Only nine test dates in each period had afternoon track measurements. Compared with predicting the training median, mean absolute error improved in the first period and worsened in the second at both leads. The small sample gives little evidence that a pilot's climbing fraction reliably captures persistent lift.

Run from the model branch with the bundled archive, the expanded HRRR archive, WN3 raw replay and Ridgecast data revision `8534f90b6813d67949ef7ebfa2c5cb8937aef168`.

```bash
python -m unittest tests.test_igc_replay tests.test_thermal
python -m wn3pg.igc_replay REGIONAL_DIR RAWDAY_JSON RIDGECAST_DATA_DIR
```

The [replay](../wn3pg/igc_replay.py) emits aggregate results only. Ranking arrays contain average precision then hits for XC60, triangle 100, triangle 120, one-way 100 and one-way 120. Error arrays give the median baseline followed by the fitted predictor.
