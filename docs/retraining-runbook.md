# Private monthly training and evaluation

The public forecast still loads its frozen model and existing optional extension. No public promotion path is enabled. The candidate is private and can fail independently. The scheduler has not been verified in the live project.

## Activation

Run in the existing authenticated Cloud Shell checkout if private tracking is desired. The commands build a new image, update the existing daily job and its scheduler, and create a separate monthly job and scheduler. They can incur charges. They do not deploy a new public model.

```bash
cd ~/wn3pg-history
git pull --ff-only origin work/sb-baseline
bash scripts/update-cycles.sh
bash scripts/start-monthly.sh
```

The monthly job runs immediately and at 04:17 Pacific on the third day of each month. It has a 30-minute limit, zero Cloud Run task retries and no mounted publishing secret. It uses the project's existing worker identity. Inspect IAM before enabling it. It reads archived forecasts from private storage and pins Ridgecast labels to a Git commit. There is no raw WeatherNext extraction in training. The daily job reads the private pointer once per new 12Z cycle. No second public endpoint is used.

## Data and controls

- R1. Read direct 12Z forecasts from December 22, 2026 onward, with two Pacific calendar days for uploads. The base library stays frozen. The original direct vectors must replay the archived incumbent ranks, launch and route with identical model and extension versions. Never train on late scores, blended libraries, later analyses, season gaps or absent labels. A covered day without uploads is a zero for recorded activity. Re-read all eligible labels monthly so corrections flow into future builds.
- R2. Append one vector per target and lead using unchanged fitted transformations. Preserve the 15-neighbor model, update launch and type arrays and recompute the percentile reference distributions. No 700 hPa wind. Blended leads use their original fallback for comparison. An extension change requires a fresh challenger.
- R3. Compare only matching predictions issued before the cutoff on cycles after the challenger froze. Separate lead, direct or blend, all covered and flight days. Measure route-specific 100 km detection at 90, false alerts, misses, XC60 average precision, route accuracy and early launch error. Estimate paired recall differences by resampling positive dates. The preliminary diagnostic requires ten positive dates per route/group, positive lower 95% bounds, and no regression in precision, route accuracy, XC60 ranking or launch coverage and error. It cannot approve deployment. Check expected versus recorded cycles independently because missing entire cycles cannot be detected from the paired rows alone.
- R4. Immutable checksummed bundles, generation-checked private pointer and rollback. A missing, corrupt or incompatible challenger leaves production unchanged. The pointer is distinct from the frozen production model. No public pointer is changed.
- R5. Training stores one report per UTC month and queues later artifacts without replacing the frozen challenger. The first eligible nonempty monthly run stages one private candidate when STAGE_PRIVATE=1. Repeated successful runs in a month reuse the report. The monthly comparison uses prior archived candidate predictions. Inspect count, excluded, revision, candidate and comparison fields. Zero newly eligible rows means no candidate.
- R6. Local tests cover duplicate runs, late and missing outcomes, checksum failure, changing neighbor libraries, stale writes, simulated gain and private rollback. The locally rebuilt library was checked for shape and scoring only. Its checksum differs from the production artifact. Live permissions, cycle coverage, scheduler execution, cloud costs, artifact parity and future performance require project access. Deployment of a public challenger remains blocked pending verified gains. Do not equate the absence of diagnostic blockers with authorization to switch.

## Inspect or pause

```bash
project=wn3-forecast-518402
flags=(--project="$project" --region=us-east1)
gcloud run jobs executions list --job=wn3pg-monthly "${flags[@]}" --limit=3
gcloud scheduler jobs describe wn3pg-monthly --location=us-east1 --project="$project"
root=gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/retrain/v1
gcloud storage cat "$root/runs/$(date -u +%Y-%m).json"
gcloud storage objects describe "$root/shadow.json" --format='value(generation)'
```

Pause new training with `gcloud scheduler jobs pause wn3pg-monthly --location=us-east1 --project=wn3-forecast-518402`. A frozen comparison continues until the private pointer is removed or changed. From a configured Python environment with the Cloud Run image dependencies and authorized storage access, select a saved monthly bundle with `python -m wn3pg.registry --generation GENERATION --run YYYY-MM`. To roll back the private challenger, read the current generation again and omit --run. Rollback starts a fresh evaluation window. To stop the comparison, delete only the shadow.json pointer with a matching generation precondition after retaining its run ID. Never delete the base artifact or the daily forecast archive.
