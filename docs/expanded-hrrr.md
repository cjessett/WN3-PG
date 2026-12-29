# Santa Barbara short-range XC forecast

This experiment asks whether a dedicated HRRR forecast improves same-day (D+0) or next-day (D+1) predictions. Ridgecast continues to serve WN3. This code runs privately and has no promotion or publication step.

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

The daily job uses the frozen December 28 trees for 12 UTC initializations beginning December 29. It reads NOAA Zarr forecast tiles directly. The same-day XC rating ranks the equal raw blend against the 380 historical out-of-sample blends. Tomorrow keeps its WN3 rating. WN3 always supplies best type and direction. If automatic learning replaces the underlying same-day WN3 model, the rating reverts to that model until the blend is revalidated.

For both leads the launch model predicts the early takeoff time rounded to five minutes. Subsequent cycles carry the latest matching estimate forward. A missing or invalid HRRR run leaves WN3 in place. Scores are first-write and do not change after the launch cutoff. The private daily row retains the WN3 comparison in public and the HRRR addition in short. Weekly WN3 retraining does not refit these frozen trees.

Deploy Ridgecast's worker first with bash automation/cloudflare/deploy-weather.sh. Then deploy the daily job with AUTO_LEARN=1 REGIONAL_SHADOW=1 bash scripts/cloud-pilot.sh daily. Set SHORT_HRRR=0 on redeploy to disable this addition. A worker that rejects the extra fields with HTTP 422 receives a WN3-only retry.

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
