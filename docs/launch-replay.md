# Morning HRRR replay at each launch

Launch-specific weather improved the fitted peak and climb estimates over using one fixed Santa Barbara cell. Only the median climb model consistently beat the personal median at both leads. Keep the estimates experimental.

All 86 tracks on 85 dates entered the [local lift audit](V2.md). The archive supplied 459 surface chunks across 153 distinct runs. On 84 dates both forecasts met the 08 Pacific cutoff. The October 5, 2024 files for both runs had October 11 modification times, so we excluded the date from forecast scoring. Thirteen eligible dates used a different grid cell from the fixed point. The first year provided training data only.

## Mean absolute error

Lower is better. The fixed and launch columns both use the fitted model. The median uses only earlier years of personal flights. [Full scores](launch-replay.json) include the uncorrected physical proxies.

| Decision | Local target | Test days | Personal median | Fixed cell | Launch cell |
|---|---|---:|---:|---:|---:|
| Same morning | Peak altitude, m | 66 | 187.3 | 198.1 | 186.3 |
| Previous morning | Peak altitude, m | 66 | 187.3 | 197.8 | 192.4 |
| Same morning | Median climb, m/s | 65 | .281 | .263 | .258 |
| Previous morning | Median climb, m/s | 65 | .281 | .267 | .258 |
| Same morning | p85 climb, m/s | 65 | .379 | .395 | .392 |
| Previous morning | p85 climb, m/s | 65 | .379 | .407 | .388 |

## Method and limits

- Use the 12 UTC HRRR forecast from the issue date. Require every S3 chunk's last modification between initialization and 08 Pacific inclusive. This screens for late archive changes but cannot prove original receipt. The separate [HRRR and RRFS check](W3.md) verifies a pressure field from GRIB.
- Read forecast hours 1–48 from the [HRRR Zarr archive](https://hrrrzarr.s3.amazonaws.com/), sampling 10–15 Pacific on the flight date. Compare the nearest HRRR cell to the first valid fix with the Santa Barbara reference cell (226, 462). This conditions on the launch selected by the pilot. A live prediction must specify its intended launch in advance.
- Estimate mixing top from peak terrain plus boundary layer depth. Estimate peak dry convective velocity from depth, terrain and sensible heat flux. Use these two predictors for ridge regression on peak residuals and the velocity alone for isotonic climb models. Use one row per day with maximum local peak, median track climb quantiles and mean weather across distinct launch cells.
- Train separately for each lead on all earlier years, requiring ten training dates. Evaluate 2023–2026. The study conditions on personal flying days and measures achieved local heights and net circling climbs. It cannot establish general flyability, the atmospheric ceiling, or skill for M1–M4. The target, weather and folds differ from the [earlier study](baseline.md).

## Reproduce

Run from the repository root with Python 3.12. The first command with --fetch downloads several hundred public weather objects and retains only sampled columns in the ignored data directory. Subsequent local scoring can omit --fetch.

```sh
python -m pip install -r requirements.txt
python -m unittest discover
python -m wn3pg.launch_replay --fetch
```
