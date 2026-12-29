# Santa Barbara short-range XC forecast

**Deployed configuration** · [Route 30 today and Standard 30 tomorrow](#live-knn-configuration). The earlier tree comparison below documents the previous rating and the launch model still in use. The offline replay does not publish forecasts.

## What goes into the model

We sample NOAA HRRR forecasts initialized at 12 UTC for October–May flying days in 2021–2026. The archive includes September 30 cycles for October 1. Four of 1,453 requested cycles were unavailable, as listed in [regional.md](regional.md). A missing forecast cannot be replaced with the observed weather.

The 81 inputs describe conditions from Santa Barbara through Fillmore. They include 850 hPa wind, boundary layer depth, surface winds and their afternoon change, wind shear, heating, temperature, dewpoint spread, low clouds and noon sunlight. Light southerlies under 10 mph and westerlies under 6 mph have separate features. The surface to 850 hPa temperature gradient uses approximate terrain heights. There is no 700 hPa wind input. Where the Zarr archive lacks solar radiation, we extract the same forecast hour from NOAA GRIB2.

Each lead gets separate boosted trees for a day with at least 60 XContest points (XC60), a 100 km triangle, a 100 km free flight and the 10th percentile of recorded launch times. Launch time measures pilot behavior. Flight outcomes depend on which pilots flew and uploaded. We also compare a 15-neighbor HRRR model for XC60.

## How to read the evaluation

For each test period we fit HRRR from 2021 and WN3 from 2024, using only target dates before a cutoff 16 days ahead of the first test initialization. Training histories can differ. Both models score the same test dates. The Ridgecast snapshot at 8534f90 can include later corrections. This historical replay does not establish that each forecast was available before launch.

Average precision measures how well scores rank XC60 days. Higher is better. The reference is the higher of the two raw WN3 route scores. The blend averages it with HRRR's XC60 score. These scores are uncalibrated. Intervals use 1,000 paired calendar-week resamples. Both leads share dates, so their event counts should never be added together. The test periods have been used for earlier experiments. An independent prospective comparison is still needed.

## Reproduce

Use Python 3.12 and install requirements-replay.txt. The commands assume a private WN3 forecast archive and a local checkout of the Ridgecast data branch at the snapshot above. Reuse existing cache directories to avoid repeat downloads. Skip the first four commands if using the complete saved weather cache.

```bash
python -m wn3pg.regional_hrrr data/regional 2021-01-01 2026-12-19 --limit 1453
python -m wn3pg.expanded_archive data/regional
python -m wn3pg.expanded_solar data/regional
python -m wn3pg.regional data/regional 2026-09-29 2026-12-19 rrfs
mkdir -p out/expanded
python -m wn3pg.expanded_model data/regional out/rawday.json ../ridgecast-data \
  --as-of 2026-12-28 --fit-dir out/expanded > out/expanded/evaluation.json
```

The final models use the mature labels available for the fit date. They are saved separately from the historical evaluation. For a later forecast, populate the new cycle using the first three commands with an updated date range. Only load trusted joblib files. The optional --wn3 and --rrfs inputs must match the HRRR initialization.

```bash
python -m wn3pg.expanded_predict data/regional out/expanded/hrrr-2026-12-28-d0.joblib 2026-12-29
```

## December 28, 2026 results

All 1,449 available cycles passed validation. The final same-day fit used 1,437 days starting January 1, 2021. The next-day fit used 1,435 starting January 2. Both ended December 12, 2026 after the upload delay. Each RRFS model used 67 days.

| XC60 average precision | Days | Events | WN3 raw | HRRR trees | Equal blend |
|---|---:|---:|---:|---:|---:|
| Same day, Jan–May 2025 | 144 | 13 | .6731 | .5105 | .7252 |
| Same day, Oct 2025–May 2026 | 236 | 25 | .4002 | .4787 | .4672 |
| Same day, pooled | 380 | 38 | .4781 | .4728 | .5330 |
| Next day, Jan–May 2025 | 144 | 13 | .6422 | .3956 | .5424 |
| Next day, Oct 2025–May 2026 | 236 | 25 | .4053 | .3772 | .4237 |
| Next day, pooled | 380 | 38 | .4640 | .3543 | .4576 |

The 95% intervals for the blend minus WN3 were −.075 to +.201 and −.139 to +.131 respectively. Keep WN3 live. Prioritize the same-day blend for prospective testing. In a separate November 20–December 19, 2026 pilot with just 29 matched dates and four events per lead, adding RRFS changed the blend from .7875 to .7708 same day and left it at .9167 next day.

| Outcome | Same-day WN3 | Same-day HRRR | Next-day WN3 | Next-day HRRR |
|---|---:|---:|---:|---:|
| Triangle 100 km AP, 7 events | .489 | .182 | .395 | .140 |
| Free flight 100 km AP, 10 events | .195 | .223 | .280 | .150 |
| Launch mean absolute error, minutes | 54.7 | 43.6 | 52.1 | 40.8 |

The route comparisons use WN3 route percentiles. Launch error compares the early end of the WN3 window and the HRRR estimate against recorded launch p10 on 158 and 152 matched days. Test launch estimates separately from the XC rating.

## Serving the morning forecast

The daily job reads NOAA HRRR forecasts at 12 UTC. The previous D+0 tree blend and D+1 WN3 rating remain controls and fallbacks. The active KNN blends change only the displayed XC percentile. WN3 supplies best type and direction. If weekly learning replaces the base WN3 version for a lead, the KNN overlay steps aside for that lead.

For both leads the launch model predicts the early takeoff time rounded to five minutes. Subsequent cycles carry the latest matching estimate forward. A missing or invalid HRRR run leaves WN3 in place. Scores are first-write and do not change after the launch cutoff. The private daily row retains the WN3 comparison in public and the HRRR addition in short. Weekly WN3 retraining does not refit these frozen trees.

For updates, follow the [live runbook](retraining-runbook.md). If an older Worker rejects tomorrow’s hybrid field, the publisher retries without that field. If the Worker rejects the remaining short-range fields, it retries with WN3 alone.

To regenerate the tree export from trusted fit outputs, run the following command.

```bash
python -m wn3pg.export_short data/regional out/rawday.json ../ridgecast-data out/expanded
```

## Pilot-informed neighbor experiment

Run with the same inputs as the six-year replay. These commands do not affect the publisher.

```bash
python -m wn3pg.pilot_neighbors data/regional out/rawday.json ../ridgecast-data
python -m wn3pg.casitas_probe 2026-12-06
```

Each neighbor result is a 50/50 blend with raw WN3. The weighted distance triples the contribution of standardized lapse and light-wind features to squared distance. The route variant also adds 850 hPa winds under 7 mph along the outbound and return paths, a morning directional shift indicator, afternoon eastward wind and late boundary layer depth. It does not resolve the full flying column. Each fold fits scaling and neighbors on past data only. The target remains 60 XContest points.

| Lead and model | Jan–May 2025 | Oct 2025–May 2026 | Pooled AP |
|---|---:|---:|---:|
| Today, tree blend | .7252 | .4672 | .5330 |
| Today, route 15 | .7731 | .4422 | .5559 |
| Today, route 30 | .7551 | .4955 | .5727 |
| Tomorrow, WN3 | .6422 | .4053 | .4640 |
| Tomorrow, route 15 | .7178 | .3911 | .4929 |
| Tomorrow, plain 30 | .7251 | .3932 | .5109 |

The two 30-neighbor results were selected after comparing 18 configurations per lead. The 15-neighbor route variant had paired 95% intervals of −.049 to +.089 today and −.078 to +.144 tomorrow versus the respective controls. Test on new dates before deployment.

Separately, the existing Casitas ridge cell had 3,685 ft model terrain on December 6. The probe samples one grid cell south at x=235, y=458 (2,187 ft terrain), verifies that 925 and 900 hPa bracket 3,000 ft above sea level and interpolates the horizontal wind. The 12 UTC forecast had a westward component of 7.29 mph at 3 PM and 6.99 mph at 4 PM Pacific. These are forecast components for a neighboring cell. No actual pilot position or measured wind is implied. The 3,000 ft probe is excluded from the experiment above.

## Private neighbor validation and deployment

From a checkout of work/sb-baseline, use the same private inputs and flight snapshot as above.

```bash
python -m wn3pg.validate_route data/regional out/rawday.json ../ridgecast-data out/route
python -m wn3pg.route_levels data/regional
python -m wn3pg.route_audit data/regional ../ridgecast-data
```

The first command evaluates each outer test season after selecting among four feature sets and six neighbor counts. Inner predictions come from April–May and October 1–December 14, 2024 plus the first outer season when scoring the second. Each training cutoff and inner selection excludes the most recent 16 days before the test initialization. The enhanced variant adds lapse and heat along the route, the weakest lapse across the corridor, late lapse change and late cloud cover. This is a retrospective check on previously explored seasons. The flight archive may include corrections.

| Lead | Raw control AP | Route 30 | Standard 30 | Enhanced 30 | Nested selection |
|---|---:|---:|---:|---:|---:|
| Today | .5330 | .5727 | .5037 | .5464 | .5389 |
| Tomorrow | .4640 | .4929 | .5109 | .4789 | .4511 |

The selection process picked enhanced 20 and enhanced 15 for D+0, standard 20 and enhanced 10 for D+1. The paired 95% intervals for Route 30 minus control were −.029 to +.103 today and −.071 to +.134 tomorrow. Standard 30 tomorrow was −.050 to +.130. No gain is confirmed. May had no XC60 events in either test year. Months without events have null AP.

The JSON report contains per-month AP and arrays of hits, events and false alerts for each outcome. Excellent means a rounded percentile of at least 90 against earlier inner predictions. The separate wn3_display entry uses WN3 route ranks. The raw comparator for tomorrow is uncalibrated WN3. The same-day tree and route comparison found 23 and 24 of 38 XC60 events, with 33 and 34 false alerts respectively. Each flagged all seven 100 km triangle days including three 120 km days. These rare events are too few to establish reliable recall.

### Private comparison only

Use this setup only to stage an artifact or intentionally return to private scoring. Running it without ROUTE_LIVE=1 disables live KNN on redeployment.

Use the original, trusted route-v1.npz with SHA-256 d3351b9fbc08ddb717de8e34a99ae04d1afb96496fd832e70e6d284ff57d4502. The archive contains private training vectors and labels. Keep it outside Git. A regenerated archive may have a different digest. The startup script checks the project, bucket and file before copying it and checks the remote digest before deploying. From a desktop with gcloud access to the existing project and the downloaded model in Downloads, run:

```bash
bash scripts/start-route-trial.sh "$HOME/Downloads/route-v1.npz"
```

This updates the daily and weekly jobs through Cloud Build. Existing schedules remain in place. Retain ROUTE_SHADOW=1 on subsequent job deployments. To disable the trial, redeploy both jobs with ROUTE_SHADOW=0 while keeping the existing learning and regional flags. No Worker change is required.

The trial uses a private 12 UTC row, frozen before initialization and scored before both 18 UTC and the launch cutoff. Only published dates with finalized flight records enter weekly scores. Coverage counts eligible cycles from artifact creation, including any missing predictions. Prospective AP compares displayed percentiles to candidate percentiles, including ties. Thirty paired days, five events and 95% coverage enable review only. No trial candidate can automatically replace the live model. Check both seasons, relative gain of at least 5%, Excellent precision, rare triangle recall and the prospective results before considering a release. The separate WN3 learning policy is unchanged.

### Lower-level data audit

All 1,449 HRRR runs now have sampled 925 hPa temperature and winds and surface pressure. Mask levels where model surface pressure is at or below 925 hPa. At 3 and 4 PM Pacific the original Casitas ridge cell had zero usable same-day pairs. The cell one grid step south had 1,444 of 1,444. On days with recorded flights, the mean eastward wind component across those two hours exceeded 8 mph on 2/25 days with a 100 km triangle, 0/9 with a 120 km triangle and 11/41 with a 100 km free flight. These groups can overlap. This describes a pressure level at a nearby cell, not a fixed altitude or the actual time a pilot crossed Casitas. This archive is separate from the frozen challengers. Gaviota, the Santa Monica Mountains and sunset-relative lift still require additional inputs.

### Live KNN configuration

The rollout uses [deploy-live-knn.sh](../scripts/deploy-live-knn.sh) to update the Worker and both jobs. For a job-only update with a compatible Worker and the frozen artifact already installed, run the following command in this checkout.

```bash
ROUTE_LIVE=1 bash scripts/start-route-trial.sh
```

The two Cloud Run jobs use the verified private artifact. On the next eligible 12 UTC cycle, the same-day percentile uses route-weighted 30-neighbor HRRR and the next-day percentile uses standard 30-neighbor HRRR. Each is averaged equally with raw WN3 and ranked against its own 380 historical scores. The type, launch, and later leads are unchanged. Existing issued predictions remain immutable. The previous model remains recorded as control. If Cloudflare rejects tomorrow's extra field, the publisher retries without it. If a lead has an active WN3 replacement or scoring fails, serving retains the existing forecast for that lead.

The weekly job reviews each lead separately with at least 30 finalized pairs, five events and 95% availability. Two consecutive qualifying reviews with new paired days and average precision more than 5% below control latch a rollback for future cycles. A failed comparison or unchanged sample cannot cause a second strike. Restoring a blocked lead requires an explicit release decision. For a manual return to the preceding models, run AUTO_LEARN=1 REGIONAL_SHADOW=1 ROUTE_SHADOW=1 ROUTE_LIVE=0 bash scripts/cloud-pilot.sh daily and repeat for monthly. Keep the live flags on future deployments if continuing the rollout.
