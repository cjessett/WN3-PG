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
