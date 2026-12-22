# Santa Barbara retrospective study

**Distance was the most consistent improvement among the conditional outcomes.** Both distance quantiles beat their historical references in all three test years. Launch timing showed no consistent gain. Treat the 100 km triangle model as exploratory. Only 12 such days occurred in the test years.

The inputs include weather through 3 pm on the day being scored. This is a study of associations with reconstructed weather. It cannot tell us how well a morning or three-day forecast will perform. No model has been deployed.

## Data

| Input | Included | Limits |
|---|---|---|
| [Ridgecast](https://github.com/cjessett/ridgecast/tree/8534f90b6813d67949ef7ebfa2c5cb8937aef168) | 3,023 uploads from EJ Bowl, Skyport and VOR across 7,386 checked Pacific dates | A checked empty date means no recorded upload. Late submissions, sparse early reporting and pilot availability affect the target. |
| [XC Forecaster HRRR](https://github.com/cjessett/xc-forecaster/tree/8d9de19cadab51cbed7eeb1d8f39f35c4178f304/hrrr) | 4,006 dates through December 19, 2026. Of 2,910 matched dates since 2019, 2,884 had all 12 features. | Complete cases contain 2,897 flights on 843 days, 190 days scoring at least 60 points and 27 days with a triangle of at least 100 km. |
| Bundled IGC archive | All 86 tracks on 85 days fell within 40 km of EJ Bowl, Skyport or VOR. The farthest first fix was 38.4 km from its nearest centre. | A flight can travel beyond the launch area. GPS peak altitude anywhere on a route and sustained net climb are pilot-specific proxies. |
| [Ridgecast WeatherNext exporter](https://github.com/cjessett/ridgecast/blob/d324c32e0c8079f2187b4c3afc8c914408c81e34/scripts/weathernext.py) | File reader tested on synthetic v1 fixtures only | Actual retrieval time is absent. Private forecast data did not enter this study. |

All Stage 1 fits use the 12 [weather features](../wn3pg/hrrr.py), annual sine and cosine, and weekend indicator. For test year Y, training starts in 2019 and ends in Y−3. Y−2 selects the tree count by early stopping. Y−1 is reserved for Platt calibration of M1. The next test year advances every cutoff by one year. Keep fresh dates for future experiments since these results have been examined.

## M1 and M2 · LightGBM classifiers

Each cell shows **model / training frequency** Brier score. Lower is better. M1 uses calibrated probabilities. M2 uses the raw classifier on recorded flight days only. The [full report](baseline.json) also gives raw scores, ROC AUC, average precision, macro F1 and confusion matrices at 0.5, with negative first and actual classes on rows.

| Outcome | 2024 | 2025 | 2026 through Dec 19 |
|---|---:|---:|---:|
| M1 · Any recorded flight | .15361 / .23137 | .15773 / .24220 | .20939 / .29710 |
| M1 · Any flight ≥60 points | .06128 / .07619 | .05232 / .06430 | .07071 / .08658 |
| M1 · Any triangle ≥100 km | .00578 / .00544 | .00817 / .00820 | .01732 / .01968 |
| M2 · Top scorer flew a triangle | .17328 / .17223 | .15024 / .15194 | .14822 / .15145 |

The 100 km event counts were 2, 3 and 7 in 366, 363 and 351 test days. Calibration used only 3, 2 and 3 positives respectively. A low absolute Brier score is expected for a rare event. Do not interpret these values as evidence for precise daily odds. Both free and FAI triangles count. M2 uses the highest scoring flight, breaking ties by distance then route code. It describes recorded outcomes and cannot identify an optimal route.

## M3 and M4 · LightGBM quantiles

Each cell shows **model / training quantile** pinball loss. Lower is better. The final column shows the share at or below the prediction in each year. A well-calibrated p85 should cover about 85%.

| Outcome | 2024 | 2025 | 2026 | Coverage by year |
|---|---:|---:|---:|---|
| Best distance p50, km | 12.37 / 13.01 | 9.73 / 10.54 | 10.21 / 11.91 | 55%, 62%, 54% |
| Best distance p85, km | 10.45 / 10.82 | 7.97 / 10.01 | 9.20 / 11.10 | 78%, 87%, 83% |
| Launch p10, min | 14.66 / 14.72 | 11.29 / 10.95 | 12.82 / 12.75 | 14%, 8%, 14% |
| Launch p50, min | 32.10 / 32.08 | 28.23 / 28.44 | 32.43 / 32.27 | 50%, 37%, 45% |

M3 predicts quantiles of the daily maximum recorded distance. M4 uses all reported launches in local minutes after midnight, weighting each day equally and setting weekend to 1 at prediction time. This estimates pilot behavior. The earliest usable lift could precede the first launch. Both tasks exclude empty dates. If a lower quantile exceeds an upper quantile the two predictions are sorted before scoring. This occurred once for distance in 2024.

## M5 and M6 · Personal calibration

Leave one local day out, fit on the remaining 84 and repeat. On repeat-flight days use the highest peak and median of per-track climb quantiles. Each row gives mean absolute error. The median reference is recomputed inside each fold.

| Target | Raw weather | Personal median | Calibrated |
|---|---:|---:|---:|
| M5 · GPS peak, m | 334.5 | 385.0 | 317.1 |
| M6 · Median climb, m/s | .545 | .173 | .177 |
| M6 · p85 climb, m/s | .387 | .325 | .324 |

M5 uses ridge regression on residuals from peak terrain plus boundary-layer depth. M6 fits increasing isotonic curves from peak dry convective velocity to climb quantiles. The tracks measure net gain over rolling 30-second windows with a 0.5 m/s floor. They include ridge lift and overlapping windows. The 40 km radius adds 11 tracks, including Pine Mountain. All 85 dates use the same Santa Barbara HRRR point in this first comparison. Different launch elevations and weather can increase the errors. The median climb model now trails the personal median and the upper quantile barely improves on it. Both still beat the raw weather estimate. Match each launch to its own weather and check local thermalling segments before publishing estimates.

## Reproduce

From the project root on a system with Pacific timezone data, Python 3.12 and an OpenMP runtime for LightGBM, run the following. The two pinned public checkouts go under the ignored data directory. Use fresh directories for the initial fetch.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -v
mkdir -p data out
git init -q data/ridgecast
git -C data/ridgecast fetch --depth 1 https://github.com/cjessett/ridgecast.git 8534f90b6813d67949ef7ebfa2c5cb8937aef168
git -C data/ridgecast checkout --detach FETCH_HEAD
git init -q data/weather
git -C data/weather fetch --depth 1 https://github.com/cjessett/xc-forecaster.git 8d9de19cadab51cbed7eeb1d8f39f35c4178f304
git -C data/weather checkout --detach FETCH_HEAD
python -m wn3pg evaluate --ridgecast data/ridgecast --hrrr data/weather/hrrr > out/report.json
```

Separately, `python -m wn3pg check-wn3 data/private.json` validates a local Ridgecast export and prints coverage only. Keep the private export outside version control. [W3 and W5](../TASKS.md) cover the availability records needed to score real forecasting leads.
