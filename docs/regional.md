# Short-range XC experiment

This is an offline comparison. The scheduled collector stores forecasts privately. It never publishes regional scores, fits a live model or changes the WN3 promotion rules.

## Collect forecasts

On work/sb-baseline, deploy the existing daily job with `AUTO_LEARN=1 bash scripts/cloud-pilot.sh daily`. Its existing schedule is sufficient. After the WN3 job returns normally, the collector checks the two most recent 12 UTC cycles at least four hours old. Missing runs retry on subsequent executions. Check Cloud Run logs for Regional saved, cached or missing messages. Each cycle writes once beneath `gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/regional/v1/{hrrr,rrfs}/YYYY-MM-DD.json`. If WN3 fails before returning, collection waits for the next execution. Archive time is not proof of forecast availability at launch.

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

Next steps are expanding historical coverage, obtaining a matching D+2 archive, testing launch time and rare-event false alarms on independent dates, then prospective shadow scoring. The existing weekly WN3 trainer does not consume these files.
