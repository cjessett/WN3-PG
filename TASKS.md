# Santa Barbara forecast tasks

[New contributor guide](readme.md) · [How it works](docs/how-it-works.md) · [Live reporting thread](https://github.com/cjessett/WN3-PG/issues/2)

This board records past experiments and proposed work. Use the runbook for current operations and the reporting thread for actual promotion decisions. Model work belongs on branches based on work/sb-baseline. Reporting work branches from main.

## Automatic XC model updates

[Outcome experiments](docs/outcome-replay.md) completed. No release candidate passed.

[Wind upgrade replay](docs/wind-upgrade.md) completed. Production held due to five-day regression.

[Parallel implementation plan](docs/automatic-retraining.md) • [R1–R6 automatic learning](docs/retraining-runbook.md) implemented and locally tested. The first automatic run and GitHub report succeeded. The weekly cadence and preliminary report fields depend on the deployed job version. Verify the next receipt before drawing conclusions about performance.

[Record potential within Excellent](docs/automatic-retraining.md#record-potential-within-excellent) • [P1 archive benchmarks](docs/record-labels.md) implemented. [P2 exploratory replay](docs/record-features.md) complete. [P3 first benchmark](docs/record-replay.md) complete. [P4 private screen](docs/record-shadow.md) implemented. Cloud activation and prospective validation pending. Public badge held.


See [lower-air selection, error audit and daily scoring](docs/daily-selection.md). Historical checks and initial live scoring are complete. The selection notes include earlier deployment stages.

The [original model plan](https://github.com/cjessett/WN3-PG/blob/561d5d51687d9f89b77d9386198b90019f8608eb/readme.md) defines M1–M6. This board tracks implementation. A retrospective analysis can screen features. Only a forecast available at the issue time can count toward forecast skill.

## Historical research assignments

Ten tasks are complete. See the [launch replay](docs/launch-replay.md), [track audit](docs/V2.md), [short-range check](docs/W3.md) and [private snapshot workflow](docs/W5.md). Four assignments can start independently.

1. **W6** defines common features from issued profiles. Test with synthetic exports now and private snapshots once available.
2. **D3** audits participation and missing labels for M1.
3. **W4** needs matched corridor forecasts for prospective evaluation.
4. **W7** checks time-matched IFS and GFS disagreement.

Keep both triangle classes combined. Capture real WN3 snapshots privately before evaluating lead-specific performance.

## How to claim work

Pick one ready ID, use branch `task/<ID>`, and name the ID and owner in the draft PR before starting. Each owner also owns the matching `tests/test_<module>.py` and `docs/<ID>.md`. The integrator updates this board, dependencies, CLI and shared files after tests pass. Agree on any interface change with consumers first. Keep raw data, credentials, model files and pilot details out of commits.

| ID | Owner or status | Needs | Files under wn3pg/ | Done when |
|---|---|---|---|---|
| D1 | Done | — | igc.py | Parse the supplied ZIP, handle rollover and gaps, report altitude and sustained climb proxies per track. |
| D2 | Done | — | labels.py | Deduplicate annual and rolling Ridgecast metadata, group by local day, distinguish missing from checked empty and separate Ojai. |
| W1 | Done | — | hrrr.py | Read XC Forecaster monthly HRRR analyses, retain missingness and test units and wind orientation. |
| J1 | Done | D1 D2 W1 | dataset.py | Join by Pacific date, isolate the launch cluster, group repeated tracks, audit coverage and prevent label leakage. |
| B1 | Done | J1 | evaluate.py | Score M1–M4 on contiguous time blocks against simple references and report event counts, probability skill and quantile coverage. |
| B2 | Done | J1 | calibration.py | Score M5 and M6 by held-out day against physical proxies, require lower MAE to advance. |
| W2 | Done | — | wn3.py | Read local Ridgecast WeatherNext 3 exports, retain initialization and valid times, leads and missing profiles. Test partial days and daylight saving. |
| W3 | Done | — | replay.py | Inventory actual archived HRRR/RRFS forecasts by run, availability and lead. Check an issued field at 0, 24 and 48 h decision offsets, flag unavailable leads and reject future data. |
| W4 | In progress | — | exceptional.py | [Six-site analysis and WN3 changes](docs/exceptional.md) tested. [WN3 corridor replay](docs/corridor.md) covers east and west extractors ready for four-way matched comparison. [Eastern results](docs/east-results.md) complete. [Four-way ranking comparison](docs/four-way.md) complete. Prospective verification remains open. |
| D3 | Ready | — | audit.py | Quantify participation bias and reporting gaps by month, launch and year. Compare zeros with unknowns and identify score anomalies. |
| W5 | Done | W2 | snapshots.py | Save private timestamped WN3 snapshots with actual retrieval time and deduplicate repeated runs. Test date and lead coverage on fixtures. |
| W6 | In progress | W2 W3 | harmonize.py | [Point extractor](docs/wn3-history.md) and pressure calculations tested on fixtures. Dec 6 private read confirmed all eight features. All 20 pairs complete. Wind cancellation audited. Compare candidate features on held-out dates and validate matched issued forecasts before transfer. |
| W8 | Ready for private run | W6 extractor | backfill.py | [Run one batch](docs/cloud-pilot.md#one-historical-batch), measure runtime and billing, audit missing cycles and decide whether to expand. |
| W7 | Ready | W3 | spread.py | Add time-matched IFS/GFS spread. Compare coverage and incremental skill against a single model. |
| V1 | Open | B1 D3 | validation.py | Run rolling season blocks, quantify rare-event uncertainty and compare ranking against month and weekend controls. Reserve fresh dates for final evaluation. |
| V2 | Done | B2 | thermal.py, launch_replay.py | Match weather by launch within the 40 km sample, isolate airborne thermalling segments, compare GPS and pressure altitude, and rerun per-day calibration. |
| V3 | Open | V1 W5 W6 | hindcast.py | Replay each available lead using only inputs available at issue. Compare HRRR, WN3 and blends by lead against seasonal baselines. |
| P1 | Open | V3 | forecast.py | Export validated models with feature version, training cutoff and missing-input fallback. Produce dated JSON for every supported day with source and uncertainty. |
| U1 | Open | P1 V2 | ../web/ | Show daily distance, probability, route and launch estimates. Label track sample size, stale data and unavailable outputs. Verify mobile layout. |

## Handoffs

- Model families follow the README. M1 and M2 use boosted classifiers, M3 and M4 use LightGBM quantiles, M5 uses ridge residuals and M6 uses isotonic regression. Score each outcome independently.

- Use Python 3.11+ and unittest. Run `python -m unittest discover -v` before handing off. Include a small synthetic fixture for each boundary condition.
- D1, D2 and W1 yield dictionaries keyed by ISO Pacific `date`. Use metres MSL, m/s, km and local minutes since midnight. Represent missing values as null. Never convert missing weather to calm wind.
- W2, W3 and W5 preserve UTC initialization, valid time, lead and source. Availability time is separate from initialization. Missing availability history prevents a strict as-of backtest.
- Fit on weather and calendar fields only. Split by day before fitting or tuning. A day without a recorded flight measures reporting and participation as well as weather.
- Record test command, coverage, metric versus baseline, failure cases and any remaining dependencies in the PR. New experiments must identify which years were already examined.

Historical WN3 M1–M4 [first validation results](docs/wn3-validation.md) are available. Prospective evaluation and M5–M6 weather inputs remain open.

[Weather analogues and compact feature comparisons](docs/analogues.md) complete. [500 hPa replay](docs/synoptic-results.md) complete. Prospectively check free-flight gains.
