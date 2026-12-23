# WeatherNext 2 supplementary history

Run `bash scripts/cloud-pilot.sh wn2` in the existing project checkout. The pilot samples January and October 15 in 2022 and 2023 at each of five offsets. It uses a separate private cache. The Cloud Run reader must have access independently of the Cloud Shell user. Check elapsed time, range_bytes, range_requests and billing. Counters cover successful chunk payloads, excluding coordinates, metadata, retries and protocol overhead.

Only after a successful pilot, `bash scripts/cloud-pilot.sh wn2 finish` resumes asynchronously. Check wn2-status and wn2-logs. Successful pairs persist across interruptions. Missing or invalid source data stop the run. Export with `bash scripts/export-corridor.sh wn2` after remaining reaches zero.

There are 2,414 eligible pairs in 486 October–May days. Sixteen early 2022 pairs require pre-archive cycles. Use 12 UTC initialization and 18 UTC verification. Read member zero at the SB pressure cell (34.5, −119.75) at 850 and 700 hPa, retaining temperature, geopotential and horizontal wind components. This cost-limited experiment does not estimate WN2 ensemble statistics. The same numeric member index in different models does not imply the same physical realization.

Run `python -m wn3pg.wn2_transfer wn3-training.zip ../ridgecast-data wn2.zip`. Compare to the [ERA5 check](era5-check.md) baselines on identical WN3 test dates. The existing WN3 models use their original features. For the supplementary score only, match the first WN3 member to 30 earlier WN2 analogues by lead using winds, speeds, temperatures, lapse rate and shear, standardized separately on each training source. Use 20% inverse-distance weighted 100 km event frequency and 80% baseline score as a ranking. No 2026 data enter training. Require improved mean AUC and average precision across five leads and at least as many total top-24 hits per outcome. This is an offline check on a repeatedly examined year. No model is deployed.

## Results on the 2026 WN3 holdout

Reject both blends. All 2,414 WN2 records validated. The 486 historical dates included six recorded 100 km triangle days and ten 100 km free-flight days. Both triangle classes count. All ten baseline metric sets matched the ERA5 experiment exactly. Each lead had 231 test dates with seven triangle and eleven free-flight events except +1, with 230 dates and six and ten events respectively.

Values show WN3 alone → WN3 with WN2 analogues. AUC and average precision are means across leads. Hits count events in each lead’s top 24, so a date can count more than once.

| 100 km outcome | Mean ROC AUC | Mean average precision | Hits |
|---|---:|---:|---:|
| Triangle (KNN) | 0.8636 → 0.8621 | 0.2968 → 0.2943 | 20 → 20 |
| Free flight (LightGBM) | 0.8063 → 0.8066 | 0.2318 → 0.2273 | 23 → 23 |

Free flight lost one same-day hit (8 → 7) and gained one next-day hit (4 → 5). All other hit counts stayed constant. Neither outcome improved average precision. This comparison covers the fixed single-member analogue blend only. The small, repeatedly examined holdout limits conclusions about other uses of historical forecasts.
