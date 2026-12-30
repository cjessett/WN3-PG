# WN3-PG · Santa Barbara cross-country paragliding

WN3-PG uses WeatherNext 3 and HRRR forecasts and recorded Santa Barbara flights to rank days for cross-country (XC) flying. [Ridgecast](https://cjessett.github.io/ridgecast/) displays the results. A high rank describes historical XC potential. It cannot tell you whether launching is safe.

**Looking for the model? Open [work/sb-baseline](https://github.com/cjessett/WN3-PG/tree/work/sb-baseline).** This default branch runs the reporting workflow.

[Weekly HRRR learning reports](docs/notifications.md#hrrr-automatic-learning) track the two short-range XC ratings and both launch estimates independently of WN3.

[Production models by output, architecture and weather source](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/docs/how-it-works.md#production-models)

## Deployed Santa Barbara XC ratings

| Target from the 12 UTC forecast | XC rating | Previous model kept for comparison |
|---|---|---|
| Today (D+0) | WN3 + route-weighted HRRR, 30 neighbors | WN3 + HRRR boosted trees |
| Tomorrow (D+1) | WN3 + standard HRRR, 30 neighbors | WN3 |
| D+2 through D+7 | WN3 | Unchanged |

For each short-range lead, the job averages the raw WeatherNext 3 (WN3) and HRRR scores equally, then ranks the result against 380 historical forecasts for that model. The route-weighted model emphasizes wind and lapse rates along the flight path. WN3 still selects flight type and direction. The separate HRRR launch model supplies early takeoff estimates for both short leads when available.

The configuration applies to new eligible 12 UTC cycles. A later update can carry an earlier estimate forward. Deployment leaves issued forecasts intact. The models remain experimental. A high rating describes XC potential and cannot establish launch safety.

[Forecast details](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/docs/how-it-works.md) · [Validation evidence](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/docs/expanded-hrrr.md) · [Weekly report glossary](docs/notifications.md)

## Which branch should I use?

| | [main](https://github.com/cjessett/WN3-PG/tree/main) | [work/sb-baseline](https://github.com/cjessett/WN3-PG/tree/work/sb-baseline) |
|---|---|---|
| Responsibility | Read training results and post GitHub updates | Fetch weather, score forecasts, train and evaluate challengers |
| Runs on | GitHub Actions | Google Cloud Run and Cloud Scheduler |
| Start here | [Reporting guide](docs/notifications.md) | [Model guide](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/readme.md) |
| Change here | Email report content, notification timing, Google read access | Features, flight labels, model logic, release rules, cloud jobs |
| Release | Push reviewed workflow or reporter changes to main | Deploy the affected job from the model branch |

These branches have separate responsibilities and have diverged. A change on one does not appear on the other. Target a pull request at the branch that owns the files. For a new report field, let the reporter handle older reports and update the training job to write the field. Avoid merging entire branches just to move one change.

The website and flight archive live in a separate repository. Edit [Ridgecast main](https://github.com/cjessett/ridgecast) for the interface. [Ridgecast data](https://github.com/cjessett/ridgecast/tree/data) provides recorded outcomes.

## Follow one forecast

1. The forecast job reads WeatherNext 3 for an October–May target day. It compares that weather with historical days and publishes a percentile, route tendency and launch estimate to Ridgecast.
2. The job saves the original forecast privately. A challenger is a candidate model scored alongside the current model on the same future dates. Only the active forecast reaches users.
3. Each Sunday the training job refreshes flight outcomes and builds candidates. Recent comparisons are preliminary. Only finalized comparisons can change the active model, separately for each forecast horizon.
4. This branch reads the saved decision and checks published forecasts. A promotion and the first confirmed use of the promoted model are separate events.

## See results or start contributing

- [Latest reports in issue #2](https://github.com/cjessett/WN3-PG/issues/2) · [Reporting workflow](https://github.com/cjessett/WN3-PG/actions/workflows/training.yml) · [Subscribe or troubleshoot](docs/notifications.md)
- [Training schedule, release criteria and rollback](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/docs/retraining-runbook.md)
- [Research and task index](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/TASKS.md) · [Original proposal, preserved for context](https://github.com/cjessett/WN3-PG/blob/561d5d51687d9f89b77d9386198b90019f8608eb/readme.md)

For a fresh local checkout with both branches available side by side, run the following from a new directory. The tests use fixtures and require no cloud credentials.

```bash
git clone https://github.com/cjessett/WN3-PG.git
cd WN3-PG
python3 -m unittest test_notify
git worktree add ../wn3pg-model work/sb-baseline
```

The model checkout has its own [Python setup instructions](https://github.com/cjessett/WN3-PG/blob/work/sb-baseline/readme.md#local-development). The IGC track archive in this repository is historical research material. Neither the reporter nor its tests need it.
