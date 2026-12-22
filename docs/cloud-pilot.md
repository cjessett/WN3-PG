# Run the historical pilot on Cloud Run

In the original Cloud Shell checkout, stop any local pilot first. Run once:

```bash
cd ~/wn3pg-history
git pull --ff-only
bash scripts/cloud-pilot.sh
```

If Docker cannot reach Artifact Registry, run `bash scripts/cloud-pilot.sh cloud-build` instead. If the tagged image is missing, this mode enables the Cloud Build API in the pilot project and submits only the staged source directory to Cloud Build in us-east1. It skips local Docker entirely. The build has a ten-minute limit. Build minutes and storage for source staging, logs and images can incur charges. This mode does not change IAM. A failed build stops before job deployment. A successful build continues directly to the pilot execution.

Keep Cloud Shell open for the build, upload and job submission. The script waits for execution, downloads the cache and prints the comparison. Once Cloud Run accepts the job it runs independently. If the shell disconnects after submission, check the existing execution before starting another one.

```bash
cd ~/wn3pg-history
bash scripts/cloud-pilot.sh status
bash scripts/cloud-pilot.sh logs
bash scripts/cloud-pilot.sh results
```

The results command can show partial results. After a failed execution, rerun the original script to restore completed dates and partial fields. Avoid simultaneous executions. Check authorization or permission errors before retrying.

## Scope

- Uses project wn3-forecast-518402 and region us-east1. The script verifies the existing bucket has public access prevention enforced, uniform access and the expected project and location.
- Builds a separate image in Cloud Shell using Docker and pushes it to the existing Artifact Registry repository. Only named source files, dependency specifications and public HRRR reference data enter the build.
- Reads the Ridgecast job configuration to choose its existing worker identity and authentication mode. A personal grant, when used, is mounted from Secret Manager only at runtime. The worker writes the cache using its own identity. No Cloudflare secret, IAM changes, public endpoint, new schedule or changes to the live Ridgecast job are involved.
- Copies pilot JSON and field checkpoints under gs://wn3-forecast-518402-ridgecast-wn3/wn3pg/pilot-v1/ without overwriting existing files. The cloud job restores matching checkpoints, then requests only missing data. The local cache stays in data/wn3.
- Runs one task with 1 CPU, 2 GiB RAM, a 60-minute timeout and no automatic job retries. Individual weather requests still retry. The pilot covers five dates at four offsets. Cloud Run, image storage, Cloud Storage and WeatherNext Requester Pays reads can incur charges. The job definition and stored files remain after the execution finishes.

## One historical batch

Run `bash scripts/cloud-pilot.sh backfill` in the same checkout. This uses Cloud Build on an image cache miss and starts one separate wn3pg-backfill job with the pilot's resource limits. There is no schedule. Avoid overlapping runs because they could read the same data twice. Check `bash scripts/cloud-pilot.sh backfill-status` or `bash scripts/cloud-pilot.sh backfill-logs` after a disconnect.

The initial sampling frame covers October through May between January 1, 2024 and December 19, 2026 inclusive. It includes dates without flights. Each of the 718 dates has offsets 0, 1, 3, 5 and 7 days. Work proceeds newest first, up to 20 pending pairs by default. Use `bash scripts/cloud-pilot.sh backfill 200` or `bash scripts/cloud-pilot.sh backfill 500` for one larger batch. The first 20 took 76.4 seconds, implying roughly 13 or 32 minutes respectively at the same rate, excluding deployment. The task timeout remains 60 minutes per invocation. These are candidate dates. Source availability and coverage must be audited before fitting.

The job skips complete pilot JSONs in private storage. It writes one JSON per successful pair under wn3pg/history-v1/ and a summary under wn3pg/reports/. Output bytes measure stored JSON only. Source reads and retries can be much larger. There is no dollar cap. Interrupted pairs restart from scratch. Missing or incomplete cycles get a .json.missing marker and are excluded on later runs until the marker is removed. Other errors stop the job. Never treat missing weather as zero. These historical samples lack verified issue-time availability.

When a weather field contains NaN or infinity, the backfill reads just that field again. A persistent gap excludes the entire date and offset. Its marker and report include the field, initialization, affected leads and Pacific times. The job stops on the fifth consecutive nonfinite sample, leaving that pair pending for diagnosis. Earlier markers remain in place. Authentication, transport and schema failures still propagate.

## Finish the remaining archive

Run `bash scripts/cloud-pilot.sh backfill finish` once after the initial batches. The launcher checks for unfinished executions before deploying. Avoid concurrent launches because this check is not a lock. It submits one asynchronous task with a five-hour timeout, no automatic job retries and a ceiling of 3,200 pending pairs. It fails before reading WeatherNext if more pairs are pending. The task processes pairs sequentially, saves each result, and logs progress every 500 pairs. The report covers this execution only. A remaining count of zero includes dates accounted for by missing markers.

Keep Cloud Shell open until the launcher prints the report command. Save that command and use it after the job completes. Check with `bash scripts/cloud-pilot.sh backfill-status` and `bash scripts/cloud-pilot.sh backfill-logs`. If interrupted, inspect the logs before resuming with the same finish command. No schedule is created.
