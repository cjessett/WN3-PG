# Short-range XC experiment

See [the six-year HRRR comparison](expanded-hrrr.md) for the expanded weather inputs, independent training and matched WN3 results.

The longer replay compares HRRR with WN3. A separate optional weekly trial compares a three-location HRRR/RRFS model with the forecasts served by Ridgecast. Neither can promote regional predictions.

**Current deployment.** The separate [30-neighbor models](expanded-hrrr.md#live-knn-configuration) serve D+0 and D+1. The comparisons below describe earlier experiments. Avoid running legacy setup commands on the active deployment without the [live settings](retraining-runbook.md).

## Extended HRRR test

We requested 1,453 NOAA 12 UTC initializations between January 2021 and December 19, 2026, covering October–May plus September 30 for October 1 forecasts. Of those, 1,449 were usable. Missing runs were January 6 and April 27, 2022, September 30, 2024 and December 1, 2026. No analysis values were substituted.

Run `python -m wn3pg.regional_compare data/regional out/rawday.json ../ridgecast-data` after filling the NOAA archive. The private WN3 file supplies the original forecast vectors. Labels use Ridgecast snapshot 8534f90. The evaluation uses January–May 2025 and October 2025–May 2026, excluding the later 30-day December pilot. Each fold fits on earlier target dates only, leaving 16 days for uploads before the first test initialization. Historical labels may include later corrections. Each lead covers all 380 eligible dates with 38 XC60 positives. The two horizons share dates.

| Lead | WN3 percentile | HRRR percentile | Joint percentile | WN3 raw | Mean of raw scores |
|---|---:|---:|---:|---:|---:|
| D+0 | .4758 | .3895 | .4630 | .4781 | .5112 |
| D+1 | .4433 | .3144 | .4862 | .4640 | .4687 |

All scores are average precision for days with a flight scoring at least 60 XContest points. The HRRR library starts in 2021 and uses wind at 850 hPa and boundary layer depth from Santa Barbara, Montecito, Carpinteria, Casitas, Ojai and Fillmore. The WN3 replay starts in 2024. The joint model appends HRRR features to the two route-specific WN3 input vectors on matching training dates. The mean instead averages two independent uncalibrated neighbor scores. Compare that mean against raw WN3. Calendar-week resampling (1,000 paired draws) gave 95% intervals for the mean minus raw WN3 of −.087 to +.157 at D+0 and −.105 to +.114 at D+1. Joint minus WN3 percentile intervals also spanned zero at both leads.

| Lead and model | Triangle 100 km hits / false alerts | One-way 100 km hits / false alerts | Earliest launch MAE |
|---|---:|---:|---:|
| D+0 WN3 | 2 / 8 | 3 / 18 | 52.5 min |
| D+0 joint | 2 / 13 | 4 / 8 | 53.4 min |
| D+1 WN3 | 3 / 21 | 3 / 13 | 50.1 min |
| D+1 joint | 3 / 14 | 2 / 13 | 51.3 min |

Seven triangle and ten one-way events occurred. Alerts use the existing 90th-percentile rule. Launch error compares the lower estimate with the 10th percentile of recorded launch times where all models returned a window (133 and 130 days respectively). Keep WN3 in production. These are rebuilt historical models, not archived live predictions.

## Enable private weekly comparisons

In Cloud Shell on this branch, run `bash scripts/start-regional.sh` once. It updates the two existing jobs, keeps WN3 automatic learning enabled, and seeds up to 76 archived 12 UTC forecasts per model. Existing schedules are unchanged. This uses Cloud Build and private storage. For later manual redeploys use REGIONAL_SHADOW=1 for both jobs. A weekly build requires 30 eligible training dates, at least three positives and three negatives, and excludes the latest 16 days. Daily predictions must use a build frozen before initialization and be recorded within six hours of initialization before the forecast cutoff. The weekly GitHub report includes only aggregate scores on finalized pairs. No new regional model is served.

The private trial follows the December pilot below, using the regional KNN and an equal blend with the original raw WN3 neighbor score. Its regional predictors differ from the historical NOAA six-point model above. If either required run is missing it skips that comparison. WN3 forecasts remain available independently.

## Direct D+2 without changing production

Run `bash scripts/cloud-pilot.sh d2` from Cloud Shell. After Cloud Build and job submission, Cloud Run continues independently. Use `bash scripts/cloud-pilot.sh d2-status` and `bash scripts/cloud-pilot.sh d2-logs`. Look for the Direct D+2 aggregate or read the private report path printed on submission.

This standalone job checks for the seven original D+2 pilot records and fills only missing D+2 dates among 716 eligible cycles. It uses the existing private weather reader and incurs build, compute, storage and potential weather access charges. It skips cached inputs and previously marked unavailable cycles. It never runs the gap library installer or changes live predictions. Unlike gaps finish, it leaves D+4 and D+6 alone. No regional job deployment is required.

The comparison uses RRFS and WN3 12 UTC forecasts for November 20 through December 19, 2026. The flight snapshot is current and may differ from the earlier pilot. The job requires all 30 matched target dates before reporting. A seven-day ZIP alone cannot establish a direct baseline. If the complete cloud archive and regional seed already exist, `bash scripts/compare-d2.sh` can also run locally in Cloud Shell and refresh an incomplete ZIP.


## Collect forecasts

On work/sb-baseline, for collection alone deploy the existing daily job with `AUTO_LEARN=1 bash scripts/cloud-pilot.sh daily`. Its existing schedule is sufficient. After the WN3 job returns normally, the collector checks the two most recent 12 UTC cycles at least four hours old (three hours with the weekly trial enabled). Missing runs retry on subsequent executions. Check Cloud Run logs for Regional saved, cached or missing messages. Each cycle writes once beneath `gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/regional/v1/{hrrr,rrfs}/YYYY-MM-DD.json`. If WN3 fails before returning, collection waits for the next execution. Archive time is not proof of forecast availability at launch.

From an environment with requirements.txt installed, restore available private data and fill gaps as needed.

```bash
mkdir -p data/regional
gcloud storage rsync --recursive gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/regional/v1 data/regional
python -m wn3pg.regional data/regional 2026-09-29 2026-12-19 hrrr rrfs
python -m wn3pg.regional_hrrr data/regional 2021-01-01 2025-12-31 --limit 10
python -m wn3pg.regional_replay data/regional out/rawday.json ../ridgecast-data 2026-11-20 2026-12-19
```

The Open-Meteo [Single Runs API](https://open-meteo.com/en/docs/single-runs-api) supplies original forecast cycles. Unavailable runs cause a nonzero exit after saving successes. HTTP 429 stops the batch. The [HRRR Zarr archive](https://mesowest.utah.edu/html/hrrr/) backfill fetches three 48-hour forecast chunks per date, excludes June through September and skips cached dates. Keep raw files, the WN3 private replay input and Ridgecast data checkout outside commits.

## December 2026 pilot

Tested 30 local dates from November 20 through December 19 on the Ridgecast data snapshot 8534f90. XC60 means at least 60 XContest points. There were four positives, two 100 km triangle days and no 100 km one-way days. Results are exploratory and sensitive to individual flights. Some recent outcomes can still change. Do not reuse this period as an independent confirmation.

| Lead | WN3 replay | Regional KNN | Regional boosted trees | Hybrid KNN |
|---|---:|---:|---:|---:|
| D+0 | .6951 | .3125 | .1304 | .7784 |
| D+1 | .8750 | .2796 | .1439 | 1.0000 |
| D+2 | unavailable | .2550 | .1733 | unavailable |
| D+3 | .9500 | .2118 | .2684 | .9500 |

Values are average precision for XC60. A perfect ranking here means four positives above the other 26 dates. The WN3 comparator rebuilds the two historical analog libraries and takes the higher percentile. It does not reproduce exact published predictions. The hybrid averages the higher raw WN3 neighbor score and the regional model probability. Raw WN3 alone scored .6951, .8929 and 1.0000 on D+0, D+1 and D+3. No direct D+2 group exists in this WN3 input.

HRRR plus RRFS cover D+0 and D+1. RRFS alone covers D+2 and D+3. The 08–17 Pacific window ends at 16 on D+3 to stay within 84 hours in winter. Forecasts sample La Cumbre, the foothills and Ojai. Inputs include 10 m wind components, light southerly and westerly durations, 850 hPa winds, low clouds, radiation, temperatures, dew point spread and boundary layer depth. No 700 hPa wind enters the regional model.

The sample contains 82 HRRR and 76 RRFS runs from September 29 to December 19. RRFS October 15–20 was unavailable. Training excludes the 16 days immediately before the first test initialization and all later dates. Paired training sizes were 30, 28, 26 and 24 days. WN3 used 651, 649 and 645 dates at the three available leads. These are different training histories evaluated on the same test dates.

A separate seven-feature HRRR experiment uses only ridge 850 hPa wind and boundary layer depth. NOAA sample dates were the 5th and 19th of October–May calendar months in 2021–25 plus January 15 in 2021 and 2024 and December 6 in 2026. The latter was a cross-check only. The two sources agreed at 11 AM Pacific on Dec 6 to within one degree and two meters. This is a sample, not a continuous five-year backfill.

The regional comparison remains separate from WN3 release decisions.
