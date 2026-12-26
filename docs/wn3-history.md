# Private WeatherNext point history

Use the account already approved for both WeatherNext stores. Listing a bucket verifies listing permission only. This test checks the actual Zarr metadata and weather chunks. Run in Google Cloud Shell from this checkout with Python 3.11 or newer.

```bash
gcloud config set project wn3-forecast-518402
bash scripts/history.sh 2026-12-06
bash scripts/history.sh 2026-12-06 --fetch
```

The first command with the script previews the plan. Only --fetch reads weather. The statistics store supplies the surface fields. The ensemble store uses Requester Pays with the selected project. Google may charge for reading whole chunks even when extracting one point. A 12 UTC initialization must be processed with a 360-hour horizon. Missing runs or invalid data stop extraction without substituting a different lead.

The script runs under the active gcloud identity and keeps the short-lived access token in process memory. It never reads the Ridgecast secrets or changes the operational job. The output goes under ignored data/wn3 in the checkout. Keep this directory private. Completed dates are skipped on rerun. The local cache is separate from Ridgecast and its live forecast.

## Sample and schema

- The sample selects the Santa Barbara launch coordinate used by Ridgecast. Native grid coordinates are recorded separately for each resolution. Surface rows cover 08–15 Pacific. Temperature and dew point use K, speed m/s, direction degrees and the one-hour solar field retains its source values in J/m².
- The native pressure arrays preserve 64 members of geopotential, eastward and northward wind and temperature at 850 and 700 hPa. Axis order is lead, pressure level, member. Mean columns at 11, 12 and 15 Pacific interpolate between available six-hour steps. The feature code applies the HRRR Santa Barbara terrain reference, wind orientation and lapse-rate conventions. Profiles from a private Ridgecast v1 export can use the same pressure_features function at matching times.
- Use --offset 3 for the 12 UTC cycle three calendar days earlier, or --days 7 for seven target dates starting with the supplied date. Each invocation accepts 1–31 dates and one offset from 0 through 14. Test one date before scaling. Data may be absent early in the archive.
- The date and offset are the join key. Initialization time does not establish actual availability. Historical records keep available_utc null and must remain separate from prospective tests using [observed snapshots](W5.md). Compare the common pressure features by lead before transferring models. The full HRRR model requires additional variables.
- Source is [Google DeepMind WeatherNext 3](https://developers.google.com/weathernext/guides/access-forecast). Only targets at least one hour in the past are accepted. The [historical license](https://developers.google.com/weathernext/guides/disclaimers) is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Processing includes point selection, ensemble averaging, interpolation and derived weather features.

## Compare the December 6 sample offline

From the checkout, run `python3 -m wn3pg.compare` after the sample has been saved. This uses only the standard library and reads the original file without modifying it. The included reference contains eight 11 AM Pacific pressure features calculated using wn3pg.hrrr.iter_weather from the [pinned HRRR analysis](https://github.com/cjessett/xc-forecaster/blob/8d9de19cadab51cbed7eeb1d8f39f35c4178f304/hrrr/2026/12.json.gz). To compare other historical samples, supply a file path and --hrrr pointing at a local archive. The difference is WN3 minus HRRR. Neither the forecast nor the analysis is an observed sounding.

## Small lead comparison

Run `bash scripts/history.sh pilot` for cached comparisons only. Add `--fetch` to read missing weather from the two stores with Requester Pays for ensembles. With the original sample present this makes at most 19 new date and lead extractions. Each extraction may read multiple compressed chunks. Reruns resume from completed dates. The report goes to the terminal, raw files stay in data/wn3. To limit progress output while preserving the final table, use `bash scripts/history.sh pilot --fetch | grep --line-buffered -Ev '^(Starting|Finished) '`.

Compare 11 AM Pacific on January 15, March 15, May 15 and October 15 of 2026 with December 6 kept separate as the motivating case. All dates use the 12 UTC cycle from 0, 1, 3 or 7 calendar days earlier. Actual lead is 6 or 7 hours plus 24 hours per offset. Report WN3 minus HRRR speed, lapse and shear for each row. The paired summary includes only calendar dates available at every lead. Vector error is the Euclidean length of the difference between the two wind vectors, in m/s. Lapse rates use °C/km and shear uses (m/s)/km. The HRRR reference files contain eight features each from the pinned archive linked in each JSON file. This small diagnostic checks data alignment and model disagreement. It is insufficient to estimate reliable bias corrections or XC skill.

### Resuming an interrupted transfer

Run the same command again. A completed date and lead JSON is reused. Starting with the field cache update, each successful weather field is saved atomically in the adjacent ignored .fields directory. The point, initialization, axes, dimensions and data type must match before reuse. Older interrupted runs have no partial field files. Individual field timeouts get up to two application retries with reduced concurrency. Other failures, including permission errors, still surface immediately. A five-minute watchdog ends a stuck field attempt. Requester Pays charges may apply to repeated reads.

During startup the reader opens the store without automatic index creation, then loads the required coordinates separately. Store opens, individual coordinates and cycle status reads each have their own progress and timeout retries. A coordinate retry keeps the earlier coordinates in memory. A new process reads the coordinates again, but reuses saved fields and completed dates. If startup repeatedly fails, report the last named stage and final error. You can still print partial results offline with `python3 -m wn3pg.pilot` in the history virtual environment.

## First completed comparison

All 20 date and lead pairs were available. The four matched calendar dates exclude December 6. Values below are from the first Cloud Shell report. Bias is signed WN3 minus HRRR speed. Wind vector error is mean Euclidean distance between vectors. Wind units are m/s, lapse rate is °C/km and shear is (m/s)/km.

| Days ahead | 700 speed bias | 850 vector error | 700 vector error | Lapse MAE | Shear MAE |
|---|---:|---:|---:|---:|---:|
| 0 | −1.292 | 1.503 | 1.372 | 0.499 | 0.833 |
| 1 | −0.913 | 1.968 | 1.570 | 0.257 | 0.975 |
| 3 | −2.231 | 1.955 | 2.842 | 0.248 | 0.734 |
| 7 | −3.775 | 3.637 | 4.925 | 0.689 | 1.338 |

At seven days all four calendar cases had weaker 700 hPa winds than the analysis. December 6 was stronger by 1.264 m/s and its shear was lower by 2.619 (m/s)/km. Avoid fitting a correction to these dates. The four comparison dates represent four weather cases, even though each was evaluated at four leads. The HRRR analysis is a model reference. Actual XC prediction requires held-out flight outcomes.

With the completed files in data/wn3, run the following locally in the Cloud Shell checkout. No further weather reads are needed.

```bash
~/.cache/wn3pg-history/bin/python -m wn3pg.wind_audit
```

The diagnostic interpolates each member's u and v to the same valid time and checks that their mean vector reproduces the cached speed. It then compares speed of the mean vector with mean speed across members. The second minus the first is the cancellation column. Both errors are relative to the same HRRR speed. Both MAE columns measure scalar speed errors and differ from the vector errors in the table above. Keep the mean components for directional features even if another summary better estimates speed.

## Wind representation decision

At seven days the four calendar dates gave the following scalar speed errors against the 11 AM HRRR analysis. All values are m/s. December 6 remains a separate case.

| hPa | Calendar MAE, vector speed | Calendar MAE, member mean | Dec 6 absolute error, vector speed | Dec 6 absolute error, member mean |
|---|---:|---:|---:|---:|
| 850 | 3.355 | 2.296 | 0.978 | 3.505 |
| 700 | 3.775 | 2.595 | 1.264 | 4.946 |

The mean speed offset from cancellation on calendar dates was 1.263 at 850 and 1.783 at 700. Residual signed differences remained −2.092 and −1.992. On December 6 cancellation was unusually large, 4.484 and 3.682 respectively. Keep both representations available for evaluation. Test a small number of alternatives in separate chronological folds by lead. Do not add every derived feature to the same fit. Cancellation is the difference of two existing features.

Run `~/.cache/wn3pg-history/bin/python -m wn3pg.ensemble` in the checkout to write data/wind-features.jsonl from local historical caches. No cloud access is used. Each row covers one valid hour at 11, 12 or 15 Pacific. All rows for one target day belong in the same split. The agreement ratio is speed of the ensemble mean vector divided by mean member speed. It is one for aligned nonzero winds, zero for exact cancellation, and missing for all-calm winds. Member quantiles describe forecast spread. They are not calibrated confidence intervals. The existing live profile export contains only mean components. Compute these additional statistics before averaging members for any live model that needs them.
