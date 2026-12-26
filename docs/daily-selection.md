# Santa Barbara prospective ranking v1

Run `python -m wn3pg.selection ZIP_FOLDER RIDGECAST_FOLDER PRIVATE_NPZ` with the [replay inputs](lower-replay.md) to reproduce the private per-lead audit. Keep the resulting library and JSON private. The frozen v1 daily model uses all eligible rows through December 19, 2026. Never use this refit for historical scoring.

## Decision

Freeze the full lower-air 15-neighbor XC60 ranker without 700 hPa wind or shear. Keep the thermal gradient through 700 hPa. Free flights also use the 500 hPa features. Compare future alternatives against it on the same issue dates. Scores are similarity-weighted frequencies of recorded 60-point XC days, not calibrated probabilities of 100 km or flight safety.

Each test year uses only earlier years, with the existing date buffers. In 2025 only three triangle and four free-flight event days were available per lead. Both years have been used for research. The fixed top 24 is a retrospective ranking benchmark, not a daily alert threshold. Direct KNN and L2 logistic regression (C=0.1) use the actual 100 km labels on the same standardized features. Rows named minus omit only the named lower-air features. For instance removing wind retains shear, and removing lapse retains derived inversion and persistence. These are conditional comparisons, not causal estimates.

### triangle100 

|Model|2025 AUC / AP / hits|2026 AUC / AP / hits|
|---|---|---|
|original|0.898 / 0.127 / 9|0.864 / 0.297 / 20|
|no925|0.847 / 0.140 / 6|0.883 / 0.266 / 18|
|full|0.940 / 0.300 / 11|0.933 / 0.468 / 25|
|direct|0.697 / 0.126 / 7|0.655 / 0.202 / 12|
|logit|0.851 / 0.135 / 8|0.866 / 0.269 / 16|
|minus wind|0.935 / 0.335 / 12|0.935 / 0.530 / 26|
|minus humidity|0.943 / 0.279 / 11|0.932 / 0.442 / 25|
|minus temperature|0.943 / 0.423 / 11|0.933 / 0.443 / 25|
|minus lapse|0.906 / 0.232 / 9|0.929 / 0.440 / 25|
|minus shear|0.938 / 0.279 / 11|0.931 / 0.456 / 25|
|minus persistence|0.905 / 0.179 / 9|0.926 / 0.473 / 23|
|minus change|0.940 / 0.262 / 12|0.928 / 0.433 / 26|
|minus inversion|0.940 / 0.301 / 11|0.933 / 0.470 / 25|

### free100 

|Model|2025 AUC / AP / hits|2026 AUC / AP / hits|
|---|---|---|
|original|0.797 / 0.083 / 6|0.809 / 0.282 / 26|
|no925|0.823 / 0.105 / 6|0.808 / 0.295 / 22|
|full|0.874 / 0.208 / 12|0.894 / 0.374 / 30|
|direct|0.743 / 0.183 / 8|0.751 / 0.162 / 19|
|logit|0.706 / 0.241 / 10|0.848 / 0.191 / 19|
|minus wind|0.875 / 0.321 / 12|0.893 / 0.363 / 29|
|minus humidity|0.901 / 0.251 / 12|0.903 / 0.412 / 34|
|minus temperature|0.875 / 0.224 / 13|0.899 / 0.356 / 31|
|minus lapse|0.862 / 0.218 / 10|0.884 / 0.332 / 28|
|minus shear|0.874 / 0.248 / 10|0.894 / 0.375 / 29|
|minus persistence|0.859 / 0.143 / 8|0.866 / 0.318 / 27|
|minus change|0.857 / 0.156 / 10|0.897 / 0.359 / 30|
|minus inversion|0.875 / 0.208 / 12|0.893 / 0.365 / 30|

## Error audit

Across five 2026 lists, 38 of 95 triangle false positives and 34 of 90 free-flight false positives still met XC60. Respectively 22 and 26 had zero recorded flights. Dates repeat across leads. October 25 was a triangle false positive at every lead and a free-flight hit at every lead. March 6 showed the opposite mismatch on four leads. Investigate route choice and participation before calling these poor weather forecasts.

April 17 made the triangle list only at five days (ranks 39, 40, 25, 17, 76). December 6 ranked 15, 34, 9, 4, 137. April 12, 14 and 27 missed every free-flight list. Across free-flight misses the mean 11 AM 925–850 lapse was 7.50 K/km versus 7.05 for hits. Weak instability alone cannot explain these misses.

## Start private scoring

Upload the frozen sb-v1.npz to your Cloud Shell home and run `bash scripts/start-daily.sh` from this branch. This builds a private Cloud Run job, uploads the verified model to the existing private bucket, enables Scheduler, grants the existing worker invoker on this job, schedules 08:30 Pacific October–May, and executes once. It can incur recurring charges. The first execution outside the morning window skips expired same-day forecasts. Check `bash scripts/cloud-pilot.sh daily-logs` and `daily-status`. If the 12 UTC cycle was unavailable, retry with `gcloud run jobs execute wn3pg-daily --region=us-east1 --project=wn3-forecast-518402 --wait`. Successful first writes are retained. Pause with `gcloud scheduler jobs pause wn3pg-daily --location=us-east1 --project=wn3-forecast-518402`.

Forecasts go to private wn3pg/daily/v1/YYYY-MM-DD/dN.json by initialization date, retaining input vectors, actual scoring timestamps, 11 AM target-day cutoff and model digest. Only use forecasts issued before cutoff. Report missing cycles separately. Scheduled runs score 0, 1, 3, 5 and 7 days where in season. Compare by lead after labels arrive. No public publishing.

## Ridgecast v2

Use sb-xc-v2.npz with the updated setup script. The new job retains the existing 12 UTC scores and writes to daily/v2. After installing the Ridgecast XC Worker, publish only the two integer percentiles, route tendency and launch-time interval per supported day. Signed writes use the existing ridgecast-cloudflare secret. No weather vectors, historical dates or pilot data enter the public feed. Both tables leave days without forecasts unscored.

Percentiles use midranks against leave-one-out scores for the same lead. The launch window spans the 10th to 90th percentiles of daily median reported takeoffs among 15 nearby weather profiles, rounded out to five minutes. Require at least five reporting days. This is an estimate of pilot behavior, not thermal onset. The route tendency uses distance-weighted top-scoring flight types among at least five XC60 days, with a 60% threshold. Mixed includes insufficient information.

In an exploratory 2026 replay using earlier years, the same-day launch window included 75 of 109 daily medians on days with estimates and recorded flights. Twelve more flight days lacked enough data. Midpoint mean absolute error was 47 minutes. Directional route calls were sparse and unreliable (4 of 7 correct same day and 0 of 5 at seven days). Treat the route row strictly as a historical tendency.

## Consecutive days

The 12 UTC job now covers offsets 0 through 7 in season. Days 2, 4 and 6 use their own WN3 fields and two adjacent historical libraries. Each library applies its own seasonal adjustment and percentile reference to the target weather. Average the two percentiles, require agreement for route direction and require both launch estimates before averaging their endpoints. These three leads lack independent replay validation. Compare them separately in prospective scoring. Reruns retain previously issued forecasts and skip expired local days.

To collect missing historical libraries, use `bash scripts/cloud-pilot.sh gaps` then `bash scripts/cloud-pilot.sh gaps finish` after checking the pilot. The 2,142 eligible targets exclude pre-archive runs. `bash scripts/export-corridor.sh gaps` exports unadjusted training vectors. Fit 500 hPa seasonal adjustments on the training subset only. This separate job does not replace the running model.

## Four-cycle upgrade

Deploy the Ridgecast Worker with the optional downwind field first. Run `bash scripts/update-cycles.sh` for existing installations. Poll every half hour during October–May. Look for the latest 00/06/12/18 UTC initialization at least three hours old. Require both stores processed to 360 hours. Missing or interim cycles can be skipped. A completion marker prevents repeated inference. A failed lead can retry until the next cycle. This adds scheduler, storage and compute activity. Only 12 UTC was used for training. Report the other cycles separately. The target date is UTC initialization date plus offset, with weather sampled by Pacific local hour. Never regenerate a same-day morning forecast from 18 UTC. Carry the last pre-launch row on the display if available, without writing a new observation.

Ridgecast uses routeType. Count FREE_TRIANGLE, FAI_TRIANGLE and explicit out-and-return labels together. FREE_FLIGHT represents one-way in the product. The archive has scoring labels, not verified endpoints. E/W estimates the downwind direction, not the recorded track. Require more than 1 m/s along the 103° ridge axis in the same direction at both 925 and 850 hPa at 11, noon and 15 Pacific for at least 65% of paired members. This heuristic needs validation.

After the gaps pilot, `bash scripts/cloud-pilot.sh gaps finish` reads the private feature records and Ridgecast public flight archive, runs expanding 2025/26 tests and fits the three additional neighbor libraries. The first successful fit writes a private immutable extension. Later cycles use it automatically. Neighboring libraries remain the fallback until then. Inspect the Backfill summary for direct top-24 hits. This is not a head-to-head validation against the blend.

The 12 UTC job matches issued forecasts against checked flight days aged 2–35 days. Private reports in wn3pg/monitor/YYYY-MM-DD.json separate cycle, lead and blended vs direct estimates. They count top-decile XC60 hits and route correctness on XC60 days, plus launch midpoint and distance median errors. Missing labels stay separate. Monitor errors are logged independently of forecast publication.

## Historical XC rates and distance

Reproduce with `python -m wn3pg.reliability ZIP_FOLDER RIDGECAST_FOLDER MODEL_NPZ`. Use each year's prior library and leave-one-out reference ranks for the five historical leads. Repeated target dates across leads count separately. The larger of the two ranks determines the band.

|Rank|XC60 observations|Middle half of daily longest flights on reporting days|
|---|---|---|
|0–49|8/852|6–14 km|
|50–74|35/678|8–30 km|
|75–89|85/466|11–56 km|
|90–100|136/303|22–100 km|

An alternative using the median of 15 nearby reporting days per scoring model had mean absolute error 18.0 km vs 24.0 in 2025 and 20.8 vs 26.7 in 2026. On 100 km days the 2026 error was 70 km. Show historical ranges instead of treating the median as a ceiling. The route percentile gap did not provide stable confidence. Gaps of 25+ points picked the correct top scoring type on 6/9 XC60 appearances in 2025 and 3/6 in 2026. No route probability is displayed.
