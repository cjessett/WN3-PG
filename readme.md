# WN3-PG · Forecast and training code

This branch runs the Santa Barbara XC potential forecast shown on [Ridgecast](https://cjessett.github.io/ridgecast/). It asks how closely the forecast weather resembles past days with recorded cross-country flights. The ranking is experimental and does not assess flight safety.

[Weekly HRRR learning](docs/retraining-runbook.md#weekly-hrrr-learning) adds finalized days to the short-range neighbor libraries and fits launch-time corrections. Each update must beat the serving version on later published forecasts.

[Production models by output, architecture and weather source](docs/how-it-works.md#production-models)

## Deployed Santa Barbara XC ratings

| Target from the 12 UTC forecast | XC rating | Previous model kept for comparison |
|---|---|---|
| Today (D+0) | WN3 + route-weighted HRRR, 30 neighbors | WN3 + HRRR boosted trees |
| Tomorrow (D+1) | WN3 + standard HRRR, 30 neighbors | WN3 |
| D+2 through D+7 | WN3 | Unchanged |

For each short-range lead, the job averages the raw WeatherNext 3 (WN3) and HRRR scores equally, then ranks the result against 380 historical forecasts for that model. The route-weighted model emphasizes wind and lapse rates along the flight path. WN3 still selects flight type and direction. The separate HRRR launch model supplies early takeoff estimates for both short leads when available.

The configuration applies to new eligible 12 UTC cycles. A later update can carry an earlier estimate forward. Deployment leaves issued forecasts intact. The models remain experimental. A high rating describes XC potential and cannot establish launch safety.

[Forecast details](docs/how-it-works.md) · [Validation evidence](docs/expanded-hrrr.md) · [Deployment and rollback](docs/retraining-runbook.md)

## Start here

| I want to… | Open |
|---|---|
| Understand the forecast, inputs and model | [How the forecast works](docs/how-it-works.md) |
| Review HRRR and RRFS forecast collection and results | [Short-range XC experiment](docs/regional.md) |
| Run tests or contribute | [Local development](#local-development) and [task board](TASKS.md) |
| Check a training run, deploy a change or roll back | [Cloud Run operations](docs/retraining-runbook.md) |
| Read the latest challenger results | [Report thread](https://github.com/cjessett/WN3-PG/issues/2) and [report glossary](https://github.com/cjessett/WN3-PG/blob/main/docs/notifications.md) |
| Reproduce earlier studies | [Research index](docs/how-it-works.md#research-index) |

## Why there are two branches

**work/sb-baseline** is the model and operations branch despite its historical name. It contains the Python package, cloud scripts, experiments and tests. Cloud Run executes a deployed image. Pushing a commit here does not change a running job.

**[main](https://github.com/cjessett/WN3-PG/tree/main)** is the default branch and runs GitHub Actions reporting. It reads private results and posts aggregate updates. It does not train or publish forecasts. Change report formatting and notification timing there. The branches have different files. Target your pull request at the branch that owns the change.

**[Ridgecast](https://github.com/cjessett/ridgecast)** is a separate repository. Its main branch owns the website and Worker. Its [data branch](https://github.com/cjessett/ridgecast/tree/data) holds the flight archive used to check past predictions.

## A forecast from start to finish

1. During October–May, the forecast job checks for a new six-hour WeatherNext 3 cycle every 30 minutes. It scores eligible dates from D+0 through D+7.
2. For each route type, it finds 15 similar weather days and ranks the result against historical scores. Ridgecast displays the hybrid percentile when available and otherwise uses the higher WN3 route percentile. The 90th percentile begins Excellent. It does not imply a 90% chance of flying 100 km.
3. The job stores issued forecasts privately and sends a small summary to Ridgecast. At 12 UTC it can score a challenger alongside the active model without exposing the challenger's predictions.
4. Every Sunday at 04:17 Pacific, the training job refreshes flight labels and rebuilds candidates from the frozen baseline. Preliminary comparisons start at two days. Promotion requires finalized results at least 16 days old and passing all release checks.
5. GitHub Actions reports decisions and checks later forecasts for use of promoted versions. Each lead can progress independently.

## Local development

Use Python 3.12 for the commands below. A fresh clone of the default branch alone will not contain the model files.

```bash
git clone --branch work/sb-baseline https://github.com/cjessett/WN3-PG.git wn3pg-history
cd wn3pg-history
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests
```

For focused tests run `python -m unittest tests.test_retrain tests.test_learning`. For HRRR replay dependencies install `requirements-replay.txt`. Local tests use fixtures. Live extraction and deployment require authorized cloud access and may incur charges. The historical IGC archive alone cannot reproduce the deployed model.

Before editing, check `git status -sb` and create a topic branch from the model branch. Use synthetic fixtures for tests. Keep credentials, training bundles, raw weather, pilot records and private state out of commits and public issues.

## Where to make changes

| Responsibility | Files |
|---|---|
| Weather access, forecast timing and inputs | [history.py](wn3pg/history.py), [daily.py](wn3pg/daily.py) |
| Similarity, percentiles, launch and publication | [outlook.py](wn3pg/outlook.py), [daily.py](wn3pg/daily.py) |
| Flight outcomes and corrections | [labels.py](wn3pg/labels.py) |
| Training data and weekly execution | [retrain.py](wn3pg/retrain.py), [monthly.py](wn3pg/monthly.py) |
| Challenger comparison, release and rollback | [learning.py](wn3pg/learning.py), [promotion.py](wn3pg/promotion.py) |
| Job deployment and schedules | [scripts](scripts/) |
| Reporting workflow and email | [main branch guide](https://github.com/cjessett/WN3-PG/blob/main/docs/notifications.md) |
