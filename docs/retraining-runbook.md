# Operate weekly learning and forecasts

[Project home](../readme.md) · [Forecast walkthrough](how-it-works.md) · [Reporting and email](https://github.com/cjessett/WN3-PG/blob/main/docs/notifications.md)

These instructions apply to the existing Santa Barbara installation on `work/sb-baseline`. The project is `wn3-forecast-518402` in `us-east1`. The scripts assume an authorized Cloud Shell user, the existing service account, private bucket, verified model and Ridgecast publishing configuration. They can incur charges. Contributors only running tests can skip this page.

| Job | Schedule in Pacific time | Responsibility |
|---|---|---|
| wn3pg-daily | Every 30 minutes October–May | Poll for a new six-hour weather cycle and publish eligible forecasts |
| wn3pg-monthly | Sunday at 04:17, year-round | Retrain and evaluate eligible 12 UTC forecasts. The legacy job name remains unchanged. |
| XC training reports | Every three hours at minute 37 UTC | GitHub Actions on main reads the latest results and posts changes to [issue #2](https://github.com/cjessett/WN3-PG/issues/2) |

## Check status before making changes

```bash
cd ~/wn3pg-history
git status -sb
for job in wn3pg-daily wn3pg-monthly; do
  gcloud scheduler jobs describe "$job" --location=us-east1 --project=wn3-forecast-518402 \
    --format='table(name,schedule,timeZone,state)'
  gcloud run jobs executions list --job="$job" --region=us-east1 --project=wn3-forecast-518402 --limit=3
done
```

Check that the current branch is `work/sb-baseline` before pulling. A successful deployment updates a job image. A successful execution runs that image. A hold is a valid training result. A promotion still needs a later forecast to serve the new version.

- For an existing installation use [update without executing](#update-an-already-activated-job-without-an-immediate-execution).
- For results and reversals use [inspect and roll back](#inspect-and-roll-back).
- For a missing email, first check issue #2. If the comment exists, check GitHub notification settings. Redeploying Cloud Run will not resend it.

## Maintain the deployed KNN models

The December 2026 rollout selected Route 30 for D+0 and Standard 30 for D+1. The previous D+0 boosted-tree blend and D+1 WN3 rating remain controls. The frozen artifact in private storage is separate from weekly WN3 retraining. No action is needed for a documentation update.

For a full redeployment, use an authenticated desktop terminal with Node 22+, gcloud and a browser for Cloudflare. Run from **WN3-PG**, branch **work/sb-baseline**.

```bash
cd ~/wn3pg-history
git pull --ff-only origin work/sb-baseline
bash scripts/deploy-live-knn.sh
```

The script verifies the private model digest, deploys Ridgecast’s Worker and updates both Cloud Run jobs without changing the schedules. For job-only updates use the commands below. The older start-learning and private trial scripts alone do not preserve the live settings.

### Confirm actual selection

After the next eligible 12 UTC cycle, check the logs for the target date and selected model.

```bash
gcloud logging read 'resource.type="cloud_run_job" AND resource.labels.job_name="wn3pg-daily" AND textPayload:"XC selected"' --project=wn3-forecast-518402 --freshness=48h --limit=8 --format='value(timestamp,textPayload)'
curl -fsS https://ridgecast-worker.cjessett.workers.dev/xc.json
```

Expect `route_30` and `plain_30` for the two target dates. Check for matching `hybrid` fields on the feed. The public field alone cannot distinguish KNN from the tree fallback. The private row retains the WN3 result in `public`, the display override in `short.fields` and the selected model in `route_trial.selected`. Already issued cycles stay unchanged.

### Roll back KNN

The weekly review evaluates each lead independently. With at least 30 finalized pairs, five XC60 events and 95% availability, two consecutive qualifying reviews with new paired days and AP more than 5% below control block the lead. The block persists until explicitly cleared. Check `route_guard` in the automatic state. A paused learning state also suppresses KNN. The WN3 promotion and rollback procedure below is separate.

To disable both live overlays while retaining private comparisons, redeploy both jobs using the update commands below with `ROUTE_LIVE=0`. This preserves the HRRR launch estimates. Future cycles use the previous ratings. An existing block stays in force even after turning the flag back on.

## Weekly WN3 pipeline

1. R1 reads the 12Z archive, checks original forecasts against the frozen baseline, pins a Ridgecast data commit, and reconciles new and corrected flight outcomes. Only direct pre-11 AM Pacific issuances from December 22, 2026 onward with two calendar days for uploads can extend training. Missing labels are excluded. A checked day with no recorded flights is a provisional recorded-activity zero until late claims are reconciled. Training and preliminary reporting can use day-two labels. Release decisions exclude them. Reuse the original fitted transforms.
2. R2 appends one eligible example per date and lead to a fresh copy of the original bundle every week. Keep the 15-neighbor approach, independent route vectors and launch and route labels. Refitting from the original avoids adding the same day twice. Blended offsets still use their neighboring libraries when a dedicated one is unavailable.
3. R3 freezes challengers independently per lead. Compare only subsequent predictions issued by both versions before cutoff. Report preliminary paired results from day two through day fifteen. Wait sixteen Pacific calendar days for release evidence, conservatively covering both the target and adjacent source-date buckets. Both must carry Ridgecast `claimFinalized: true`, schema version 2, and an authoritative `checked` timestamp at or after their respective day-15 Pacific midnight and no later than evaluation time. Use only the newest complete marked snapshots; a late flight or correction must not be lost or resurrected by an old snapshot. Check each expected in-season target, including October opening dates whose initializations fall in September. Missing finalization blocks release and preserves the candidate for a future complete check. Other missing paired days block release and restart the challenge. Sparse but complete samples accumulate across months.
4. R4 switches only the exact evaluated checksum after replaying a prediction. Each lead can use a different model version. A generation-checked state write records the decision, current and previous versions and next challengers. Archive prior state. Pin versions on the first read for each cycle. A damaged active artifact falls back to the previous version, then to the original. A changed base, extension or policy resets incompatible comparisons. No automatic changes for 00Z, 06Z or 18Z.
5. R5 trains every Sunday at 04:17 Pacific using the existing wn3pg-monthly job. A completed weekly window skips the GitHub lookup, rebuild and evaluation. During migration, a prior run with the same Sunday start counts as completed. Activation immediately runs the current window once. The window opens at midnight Pacific on its first Sunday. Training has a 30-minute timeout and no publishing secret. The forecast job continues checking for new cycles every 30 minutes from October through May. New builds wait while a frozen comparison is collecting evidence. The private shadow and record screen never enter the public payload.
6. R6 includes local tests for a clean win, tie, data gap, rare-flight regression, late issuance, corruption, stale writes, weekly replay and rollback. Check deployed versions and current results in the live system. Tests cannot establish future performance.

## WN3 challenger release criteria

At Excellent (90th percentile), require at least ten recorded 100 km events for each route class per lead. For each class, the lower endpoint of the paired 95% bootstrap interval on the recall difference must be positive. Precision cannot decrease. Require at least one 120 km event per class and no loss in hits or precision at that distance. Require nondecreasing XC60 average precision, route accuracy and launch coverage and no increase in early launch error. The additional flight-day report is diagnostic. No forecast improvement is inferred from training data. These conservative checks may take several seasons, especially for triangles. The intervals are diagnostics under repeated weekly review, not a guarantee of future skill.

## Update an already activated job without an immediate execution

```bash
cd ~/wn3pg-history
git pull --ff-only origin work/sb-baseline
export AUTO_LEARN=1 REGIONAL_SHADOW=1 SHORT_HRRR=1 ROUTE_SHADOW=1 ROUTE_LIVE=1
STAGE_PRIVATE=1 bash scripts/cloud-pilot.sh monthly
bash scripts/cloud-pilot.sh daily
```

For a training-only change, run through the monthly command and omit the daily command. For shared forecast and training code, update both. Keep AUTO_LEARN enabled on both jobs to retain automatic learning. A reporting-only change on main needs neither command.

This builds or reuses the updated job image and deploys job configurations without changing Scheduler or executing either job immediately. Cloud Build may incur charges. If automatic learning has not been activated yet, use the normal activation instructions above instead. The next scheduled weekly evaluation uses a pinned Ridgecast data revision; its report lists dates missing finalized labels and both timestamp proofs for each finalized target. Older unmarked dates remain ineligible until the source has reconciled them. Do not manually promote a candidate to bypass this check.

## Inspect and roll back

```bash
project=wn3-forecast-518402
root=gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/retrain/v1/automatic
gcloud run jobs executions list --job=wn3pg-monthly --region=us-east1 --project="$project" --limit=3
gcloud storage cat "$root/state.json" | python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin)["receipt"],indent=2))'
gcloud storage objects describe "$root/state.json" --format='value(generation)'
```

The receipt is private. Share only aggregate results. Check these fields when a report looks stale.

| Field | Interpretation |
|---|---|
| `run`, `asof`, `code`, `revision` | Pacific window ID, evaluation timestamp, model repository commit and pinned Ridgecast data commit |
| `latest_training_flight`, `dates`, `count` | Latest incorporated flight day, all added training dates and total additional date/lead rows. Older receipts can lack the flight date. |
| `comparisons[lead].preliminary` | Recent paired scores refreshed at the next weekly build. These have no release vote. |
| `comparisons[lead].groups`, `long_flights`, `blockers` | Final 100 km comparison, 120 km checks and reasons for a hold |
| `promoted` | Leads switched by this run. The current active and pending versions are under `leads` in state. |

The report identifies the newly trained candidate separately from each evaluated candidate in comparisons. Check blockers, missing dates, group metrics and promoted leads. No eligible rows means no new model. A rerun in the same Pacific weekly window returns the stored decision.

Pause future evaluations with `gcloud scheduler jobs pause wn3pg-monthly --location=us-east1 --project=wn3-forecast-518402`. To revert one lead, use the current generation from above with the job's Python dependencies and authorized storage access. For example, `python -m wn3pg.learning --rollback 3 --generation GENERATION` reverts day 3 starting with the next unpinned cycle. It pauses further automatic releases. To return all leads to the original model, deploy both jobs with AUTO_LEARN=0 via `bash scripts/update-cycles.sh` and `bash scripts/start-monthly.sh`. This is the private-comparison-only mode. Do not delete archived forecasts or models.

See [weekly KNN comparisons and historical results](weekly-replay.md).

## Weekly HRRR learning

Run this once in Cloud Shell from the updated model branch. The existing Worker, scheduler and private route archive stay in place.

```bash
cd ~/wn3pg-history
git pull --ff-only origin work/sb-baseline
ROUTE_LIVE=1 bash scripts/start-route-trial.sh
```

This rebuilds both jobs. The next eligible 12 UTC forecast starts recording private weather vectors and predictions under each daily row's `hrrr` key. The next scheduled Sunday job reads published rows with final checks on both flight date buckets. Historical rows without those inputs cannot be used. The original training archive, feature scaling and percentile reference remain fixed.

| Component | Weekly fit | Promotion requirement |
|---|---|---|
| Route KNN today and standard KNN tomorrow | Append at least 15 finalized dates to the historical library, retaining 30 neighbors | XC60 average precision improves by more than 2% relative with at least five events and five negatives. Excellent alerts must retain or increase hit counts for XC60 and each 100/120 km route outcome without increasing false XC60 alerts. |
| Launch today and tomorrow | Fit a boosted correction to the original tree estimate using at least 30 flight days | Mean absolute error against the day's 10th percentile of recorded launches improves by at least two minutes. |

A build enters a fixed comparison until at least 30 later finalized pairs cover 95% of eligible recorded predictions for that component. New weekly builds wait their turn. Release decisions are independent. Each promoted model competes against its predecessor. Two consecutive qualifying losses with new pairs restore the predecessor and pause that component. The original route guard and WN3 override still take precedence over learned KNN. The fallback XC60 tree is unchanged.

Inspect `hrrr` in the generation-checked automatic state for release IDs, `receipt.hrrr` for aggregate decisions and `receipt.hrrr_error` for a failed update. Models are immutable JSON objects under `wn3pg/retrain/v1/automatic/hrrr/`. Missing or corrupt versions fall back to the baseline for that field. Confirm actual publication in the GitHub training issue. A paused component requires manual review before clearing its blocked flag.
