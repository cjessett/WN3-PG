# R1–R6 automatic learning

## Activate in the existing authenticated Cloud Shell checkout

```bash
cd ~/wn3pg-history
git pull --ff-only origin work/sb-baseline
bash scripts/start-learning.sh
```

This opt-in script deploys the two jobs with AUTO_LEARN=1. It updates the existing forecast schedule, creates or updates the retraining schedule, runs both jobs and checks configuration and private learning state. It uses the existing private model and worker identity. There is no Cloudflare change or historical weather extraction. Builds, jobs, storage reads and writes can incur charges. A previously published cycle stays immutable. New comparisons begin on a later unpublished 12Z forecast.

## Pipeline

1. R1 reads the 12Z archive, checks original forecasts against the frozen baseline, pins a Ridgecast data commit, and reconciles new and corrected flight outcomes. Only direct pre-11 AM Pacific issuances from December 22, 2026 onward with two calendar days for uploads can extend training. Missing labels are excluded. A checked day with no recorded flights is a provisional recorded-activity zero until late claims are reconciled. Private training and monitoring may still use these day-two labels; they are not public promotion evidence. Reuse the original fitted transforms.
2. R2 appends one eligible example per date and lead to a fresh copy of the original bundle every two weeks. Keep the 15-neighbor approach, independent route vectors and launch and route labels. Refitting from the original avoids adding the same day twice. Blended offsets still use their neighboring libraries when a dedicated one is unavailable.
3. R3 freezes challengers independently per lead. Compare only subsequent predictions issued by both versions before cutoff. Wait sixteen Pacific calendar days for evaluation targets, conservatively covering both the target and adjacent source-date buckets. Both must carry Ridgecast `claimFinalized: true`, schema version 2, and an authoritative `checked` timestamp at or after their respective day-15 Pacific midnight and no later than evaluation time. Use only the newest complete marked snapshots; a late flight or correction must not be lost or resurrected by an old snapshot. Check each expected in-season target, including October opening dates whose initializations fall in September. Missing finalization blocks release and preserves the candidate for a future complete check. Other missing paired days block release and restart the challenge. Sparse but complete samples accumulate across months.
4. R4 switches only the exact evaluated checksum after replaying a prediction. Each lead can use a different model version. A generation-checked state write records the decision, current and previous versions and next challengers. Archive prior state. Pin versions on the first read for each cycle. A damaged active artifact falls back to the previous version, then to the original. A changed base, extension or policy resets incompatible comparisons. No automatic changes for 00Z, 06Z or 18Z.
5. R5 trains every other Sunday at 04:17 Pacific, anchored to January 3, 2027. The existing wn3pg-monthly job checks weekly. A completed 14-day window skips the GitHub lookup, rebuild and evaluation. A missed run can catch up the following Sunday. Activation immediately runs the current window once. The window opens at midnight Pacific on its first Sunday. Training has a 30-minute timeout and no publishing secret. The forecast job continues checking for new cycles every 30 minutes from October through May. New builds wait while a frozen comparison is collecting evidence. The private shadow and record screen never enter the public payload.
6. R6 includes local tests for a clean win, tie, data gap, rare-flight regression, late issuance, corruption, stale writes, biweekly replay and rollback. Live GCP access, cost and future performance remain to be verified.

## Release criteria

At Excellent (90th percentile), require at least ten recorded 100 km events for each route class per lead. For each class, the lower endpoint of the paired 95% bootstrap interval on the recall difference must be positive. Precision cannot decrease. Require at least one 120 km event per class and no loss in hits or precision at that distance. Require nondecreasing XC60 average precision, route accuracy and launch coverage and no increase in early launch error. The additional flight-day report is diagnostic. No forecast improvement is inferred from training data. These conservative checks may take several seasons, especially for triangles. The intervals are diagnostics under repeated biweekly review, not a guarantee of future skill.

## Update an already activated job without an immediate execution

```bash
cd ~/wn3pg-history
git pull --ff-only origin work/sb-baseline
AUTO_LEARN=1 STAGE_PRIVATE=1 bash scripts/cloud-pilot.sh monthly
AUTO_LEARN=1 bash scripts/cloud-pilot.sh daily
```

This builds or reuses the updated job image and deploys job configurations without changing Scheduler or executing either job immediately. Cloud Build may incur charges. If automatic learning has not been activated yet, use the normal activation instructions above instead. The next scheduled biweekly evaluation uses a pinned Ridgecast data revision; its report lists dates missing finalized labels and both timestamp proofs for each finalized target. Older unmarked dates remain ineligible until the source has reconciled them. Do not manually promote a candidate to bypass this check.

## Inspect and roll back

```bash
project=wn3-forecast-518402
root=gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/retrain/v1/automatic
gcloud run jobs executions list --job=wn3pg-monthly --region=us-east1 --project="$project" --limit=3
gcloud storage cat "$root/state.json" | python3 -c 'import json,sys; print(json.dumps(json.load(sys.stdin)["receipt"],indent=2))'
gcloud storage objects describe "$root/state.json" --format='value(generation)'
```

The report identifies the newly trained candidate separately from each evaluated candidate in comparisons. Check blockers, missing dates, group metrics and promoted leads. No eligible rows means no new model. A rerun in the same Pacific 14-day window returns the stored decision.

Pause future evaluations with `gcloud scheduler jobs pause wn3pg-monthly --location=us-east1 --project=wn3-forecast-518402`. To revert one lead, use the current generation from above with the job's Python dependencies and authorized storage access. For example, `python -m wn3pg.learning --rollback 3 --generation GENERATION` reverts day 3 starting with the next unpinned cycle. It pauses further automatic releases. To return all leads to the original model, deploy both jobs with AUTO_LEARN=0 via `bash scripts/update-cycles.sh` and `bash scripts/start-monthly.sh`. This is the private-comparison-only mode. Do not delete archived forecasts or models.
