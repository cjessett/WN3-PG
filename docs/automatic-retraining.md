# Automatic learning design and record-day research

The R1–R6 sections preserve the original design, proposed filenames and task assignments. Implementation is complete. For current behavior use [How it works](how-it-works.md) and the [operations runbook](retraining-runbook.md). The separate [record-day research](#record-potential-within-excellent) remains experimental.

## Original R1–R6 assignments

Branch from work/sb-baseline. Use one branch per task, named work/retrain-r1 through work/retrain-r6. Claim a task by opening a draft PR with its ID. Each owner adds tests named tests/test_retrain_rN.py and reports fixtures used, test results and unresolved assumptions. Only R5 edits shared entry points. Use synthetic data in Git and keep real forecasts, flight records and artifacts private.

| ID | Owner and scope | Start | Handoff |
|---|---|---|---|
| R1 | Archive and labels • wn3pg/training_data.py | Now | Versioned dataset manifest and joined records |
| R2 | Model building • wn3pg/retrain.py | Now with fixture | Reproducible candidate and prediction adapter |
| R3 | Evaluation • wn3pg/promotion.py | Now with fixture | Paired scorecard and machine-readable decision |
| R4 | Model storage • wn3pg/registry.py | Now with fake bucket | Versioned loader, promotion and rollback |
| R5 | Integration • daily.py, operations.py, new weekly job and scripts | After R1–R4 | Dry run, scheduler and monitoring |
| R6 | Release verification • tests and docs/retraining-runbook.md | Write scenarios now, execute after R5 | Evidence and activation checklist |

## Shared contract v1

Use UTC timestamps with offsets and Pacific target dates. Each owner can build local fixtures from these fields. Reject unknown schema versions. Agree on changes in the affected PRs before merging.

- R1 emits a manifest with schema version, as-of timestamp, Ridgecast data commit, feature version, source hashes, label cutoff, counts and exclusions. Record identity is (site, init, target, offset). Carry issued_utc, cutoff, weather inputs, direct or blended method, model and extension digests, and original public prediction. Join one outcome per target date with status, flight_count, xc60, triangle100, free100, top_km, top_route and launch times. Unknown values are null.
- R2 emits an immutable bundle with manifest hash, code revision, training dates, feature transforms, supported cycles and leads, model hashes and predictions in the existing public format. R3 consumes predictions paired by record identity and outcome, plus both bundle IDs.
- R3 returns candidate ID, incumbent ID, policy version, evaluation dates, metrics, sample sizes, exclusions, decision (hold or promote) and reasons. R4 accepts only a matching promote decision for the current incumbent. R5 logs each run ID, inputs, decision and active version.
- Common test cases include a 100 km triangle, one-way 100 km, a short flight, a confirmed empty day, missing coverage, a late upload, duplicate cycles for one day and a forecast issued after cutoff. Include a blended day 2 and a year boundary.

## Acceptance criteria

### R1 • Capture and join

- Audit deployed scheduler, private archive, latest successful monitor and actual cycle coverage. Distinguish evidence from repository configuration. Reuse daily.forecast and operations.labels behavior, pin Ridgecast reads to one revision, and remove fixed training years from the new path.
- Use original pre-11 AM forecasts. Never substitute later observations or count a carried-forward display as a new issuance. Audit whether archived vectors can be rebuilt under new transforms. Preserve required pre-transform inputs going forward and flag incompatible rows.
- Reconcile uploads daily starting two Pacific calendar days later. Recheck the trailing 35 days and reconcile older revisions every two weeks. Distinguish unavailable coverage from zero recorded flights. Preserve combined triangles including identifiable out-and-returns and flag ambiguous routeType values.
- Pass when reruns produce identical records, corrected flights supersede old labels without double counting, and missing or late forecasts cannot enter training.

### R2 • Build candidate

- Reuse existing outcome-specific models and low-air features. Keep 700 hPa winds excluded. Start with adding eligible days to the nearest-neighbor libraries. Keep architecture changes separate. Fit transforms on training dates only.
- Preserve the historical base, inventory recoverable training inputs and verify the frozen model can be replayed before extending it. Do not concatenate vectors normalized under different transforms. Keep direct offsets 0–7 and existing blend fallbacks where necessary. Avoid overweighting repeated cycles from one target day.
- Pass when the same inputs reproduce predictions, unsupported combinations fall back explicitly, and the public payload is compatible with Ridgecast. Include a case where adding a new neighbor changes a future prediction.

### R3 • Decide whether performance improved

- Use rolling chronological development folds. Group all cycles and leads for a target date together. For release decisions compare frozen candidate and incumbent on identical, previously unseen future dates after both were frozen. Never tune on that release window. Accumulate evidence across months if needed.
- Report 100+ km recall and precision at the site's Excellent threshold (90th percentile), missed triangles, false alerts, one-way results, XC60 ranking, route accuracy and earliest launch error against the corresponding early takeoff statistic. Separate all covered days from flight days. Report unique dates, positive counts and results by lead, cycle and direct versus blended predictions. Report the 95th-percentile diagnostic separately.
- Proposed primary test is improved 100+ km recall at Excellent with no precision loss. Estimate paired uncertainty by resampling target dates together. Pre-register minimum event counts, confidence bounds, secondary regression limits and review cadence using development folds before shadow scoring. Until these are defined, default to hold. Hold on ties, sparse evidence, regressions, leakage or coverage gaps. Test each rejection and a clear win.

### R4 • Publish safely

- Store private, immutable bundles and a small active pointer containing current and previous versions. Bootstrap from the verified sb-xc-v2.npz plus the actual optional lead extension. Validate hashes, schema, dimensions and smoke predictions before switching.
- Use generation checks to reject concurrent or stale promotions. Pin one bundle per forecast cycle. Keep the verified fallback available if loading fails. Test corruption, missing files, interrupted writes, duplicate runs, stale decisions and rollback without retraining.

### R5 • Wire jobs and reports

- Keep forecasting independent of training. Extend the daily monitor to surface missing reports and ingestion gaps. Schedule a separate weekly Cloud Run job using cached data, bounded retries, a runtime limit and a dry-run default. Allow off-season reconciliation without treating June–September as negative examples.
- Continue serving the incumbent while the candidate scores in shadow. Keep one frozen candidate through its evaluation window. Queue later data for the next build. Promote only the exact evaluated bundle when R3 passes and activation is enabled. Record predictions and hashes before publication.
- Pass when replaying a weekly window creates no duplicate releases, the public feed survives a training failure, and private reports show coverage, cost inputs, version and decision.

### R6 • Verify and activate

- Run python -m unittest discover -s tests and a private end-to-end replay. Include missing labels, delayed uploads, zero positives, a rejected candidate, a simulated passing candidate and rollback. Verify no shadow predictions reach the public feed.
- Verify deployed schedules and permissions, projected resource use, successful archive writes, matched outcomes and forecast freshness. Document commands to inspect status, disable promotion and restore the previous version.
- Start with monitoring and shadow scoring only. Enable automatic promotion after the policy is fixed and a staging rollback succeeds. A weekly build does not imply a weekly release. If evidence stays weak, keep serving the incumbent.

## Record potential within Excellent

Keep Excellent at 80 or higher. Test an additional route-specific flag that answers whether an already promising day has unusual distance potential. Do not publish a new category until it beats simpler rules on unseen dates. This work can run alongside R1–R4.

### Baseline evidence

The displayed rank is the higher of two rounded percentiles. Both use a weighted rate of 60-point XC days among 15 weather neighbors. The two weather representations differ. Neither rank estimates a distance quantile or a record probability.

Exploratory same-day 12Z replay using the locally rebuilt library, October–May dates in 2025 and 2026, scored against prior years. Recompute the neighbor reference distribution for each training fold. Count each target date once, using the longest recorded flight of either type. These are retrospective results, not verified live predictions. The rebuilt artifact differs in checksum from the deployed baseline. Confirm feature parity and refit all transforms within folds before using this as release evidence.

| Displayed rank | Dates | ≥100 km | ≥120 km | ≥130 km |
|---|---:|---:|---:|---:|
| Below 80 | 351 | 1 | 0 | 0 |
| 80–98 | 105 | 17 | 9 | 4 |
| 99–100 | 4 | 3 | 1 | 0 |

The four longest days ranked 95 (152.780 km one-way), 80 (149.150 km one-way), 95 (144.099 km triangle on Dec 6, 2026) and 90 (135.609 km triangle). These four cases are development examples. They cannot validate a new rule designed around them.

### Independent assignments

- **P1 • Outcome audit** — own wn3pg/record_labels.py. Coordinate with R1 on source revisions. Calculate daily maxima separately for triangles and one-way flights from individual records, including both on the same date. Use verified route classifications. Audit ambiguous out-and-returns, duplicates, launch geography and missing coverage. For each date compute the previous best in each class using only older eligible flights available at issuance. Distinguish an archive best from an official record. Test exceeding the prior best and reaching 95% of it. Use fixed 120, 130 and 140 km milestones as secondary diagnostics. Flag incomplete historical baselines. Deliver counts by season and route plus tests for ties and future leakage.
- **P2 • Weather differences** — own wn3pg/record_features.py. Start from archived forecasts and synthetic fixtures. Compare unusually long days with other Excellent days of similar season, lead and rank. For triangles test early usable lift, sustained 925–850 hPa instability, weak along-ridge drift and persistence in both directions. For one-way flights test sustained tailwind, crosswind and usable lift along the downwind corridor. Test marine inversion breakup, afternoon deterioration and ensemble agreement separately. Inventory missing hourly or corridor fields before any backfill. Exclude 700 hPa wind. Never use actual launch times or observed flight tracks as forecast inputs.
- **P3 • Benchmark and validation** — own wn3pg/record_replay.py. Start with 95th, 98th and 99th percentile rules and rank-only top K within Excellent. After P1 and P2, compare simple route-specific distance models or weighted neighbor exceedance rates using the same number of alerts. Learn from the full distance distribution to avoid fitting a classifier to four events. Evaluate within Excellent and report extreme days missed by the initial gate. Use forward seasons, training-only transformations, one vote per target date per lead, and uncertainty grouped by date. Compare precision, recall, false alerts per season and earliest useful warning. Report all covered dates and flight dates separately. Keep an untouched future window for confirmation.
- **P4 • Shadow and display** — coordinate with R3/R5 after P3. Log private route-specific flags, model versions, support and reasons without changing the public feed. Predefine minimum event counts, acceptable alert frequency and improvement over equal-budget rank-only predictions before evaluating future outcomes. Require repeatable improvement across seasons. If evidence remains sparse, retain Excellent alone. If validated, show a small Record potential badge next to Excellent for the selected type, with an explanation of the archive benchmark. Keep Overview compact. Do not imply a guaranteed distance or an official record.

P1–P3 can start independently with per-module tests. P4 depends on their scorecard. Existing R3 promotion for general XC quality does not authorize this flag. Older weather archives may support discovery only if they improve held-out WN3 results.
