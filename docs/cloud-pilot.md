# Run the historical pilot on Cloud Run

In the original Cloud Shell checkout, stop any local pilot first. Run once:

```bash
cd ~/wn3pg-history
git pull --ff-only
bash scripts/cloud-pilot.sh
```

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
