# Santa Barbara to Ojai WeatherNext replay

Use the existing private project and work/sb-baseline checkout. Run one command at a time. No IAM changes or recurring trigger are required. Avoid simultaneous launches.

1. Run `bash scripts/cloud-pilot.sh corridor` for up to 20 pending pairs. This builds the staged image if needed and waits for the separate wn3pg-corridor task. Check saved counts, runtime, gaps and billing. Requester Pays reads and compute can incur charges. The size of saved features does not measure source bytes.
2. After a successful pilot run `bash scripts/cloud-pilot.sh corridor finish` once. This launches the remaining pairs asynchronously, with one CPU, 2 GiB, a 12-hour timeout and no job retries. Save the printed report command. To check progress use `bash scripts/cloud-pilot.sh corridor-status` and `bash scripts/cloud-pilot.sh corridor-logs`. The same finish command resumes after interruptions. Every complete pair is saved separately. Unavailable pairs have .missing markers. Repeated nonfinite fields trip the existing stop after five consecutive affected pairs.
3. After remaining reaches zero, run `bash scripts/export-corridor.sh` in Cloud Shell. This checks for 3,573 results including missing markers and downloads corridor.zip containing successful feature records only.
4. Use `python -m wn3pg.corridor_validation wn3-training.zip corridor.zip ../ridgecast-data` with the original ZIP and [pinned labels and split](wn3-validation.md). Compare the [60-point ranking](exceptional.md) on identical dates by lead, including the number flagged, 100 km triangle hits, average precision and December 6 rank. This is exploratory. Historical initialization times do not establish availability at issuance.

The extractor uses the Santa Barbara point already cached in pilot-v1 and history-v1. It checks the expected geometry before reading additional fields and writes only derived features to wn3pg/corridor-v1. All grid latitudes are 34.5°N.

|Site|Surface °W|Pressure °W|
|---|---:|---:|
|Santa Barbara|119.7|119.75|
|Montecito|119.6|119.75|
|Carpinteria|119.5|119.5|
|Rincon|119.5|119.5|
|Casitas|119.4|119.5|
|Ojai|119.3|119.25|

Each unique cell contributes once. Nearest grid points cannot resolve individual launches. Surface features summarize 08–11 warming, 11–15 wind growth, the Ojai minus SB temperature difference at 11 and weakest solar sum over 11–15 in archive units. Pressure fields are interpolated by member to 11, 12 and 15 Pacific. Lapse rates, spatial ranges and worst-cell speeds describe the 850–700 hPa layer. Westbound headwind uses the eastward component along the common 103° ridge axis. Its p85 is across members after taking each member's spatial maximum. The joint light-wind feature tracks the same member index across cells and hours, assuming stable archive ordering. It counts members at or below 5 m/s at 850 and 8 m/s at 700 everywhere at all three times. These exploratory variables are neither route simulations nor safety limits.

## Western extension

The separate wn3pg-west job has its own wn3pg/west-v1 storage prefix and can run while the eastern job continues. Both reuse the SB cache. The west extractor never requests eastern weather. The four-way evaluation reads the saved eastern features. Cloud usage is additional and the budget alert does not impose a dollar limit.

1. Run `bash scripts/cloud-pilot.sh west` once for 20 pending pairs. Check the summary before scaling.
2. Run `bash scripts/cloud-pilot.sh west finish` after the pilot. This starts one asynchronous task with the same 12-hour limit and checkpoint behavior as east. Avoid duplicate submissions. Check `bash scripts/cloud-pilot.sh west-status` and `bash scripts/cloud-pilot.sh west-logs`.
3. After completion run `bash scripts/export-corridor.sh west` for west.zip. The original export command without arguments still downloads corridor.zip.
4. Run `python -m wn3pg.corridor_validation wn3-training.zip corridor.zip ../ridgecast-data west.zip` with the pinned Ridgecast archive. The optional fourth argument enables all four comparisons. Missing forecasts are excluded from every configuration for the affected lead.

Western cells are approximate regional samples. Surface cells along 34.5°N at 119.8, 119.9, 120.1, 120.2 and 120.5°W represent the VOR, West Camino Cielo, Refugio, Gaviota and Point Conception sectors. The inland contrast uses 34.6°N at 120.1°W. Additional pressure columns along 34.5°N are at 120, 120.25 and 120.5°W. The 119.75°W SB column is reused. The grid cannot resolve pass winds or the marine layer boundary directly. Features include inland minus coastal temperature and dewpoint, along-ridge wind differences, eastbound and westbound headwind percentiles, stability and sustained light winds. Combined inputs concatenate the two regional summaries. Per-member east–west covariance cannot be recovered from the saved eastern summaries.

### Evaluation

For each configuration the top-level score ranks 100 km triangles by the existing 60-point XC model. The additional outputs compare direct LightGBM classifiers for 100 km free flights and triangles and rank 100 km free flights with the XC score. Any qualifying SB upload counts, so both targets can be positive on the same day. Both triangle classes count. These outcomes do not identify which direction the pilot actually flew.

Across 718 target dates there were 25 days with free flights of at least 100 km, 12 triangle days at that threshold and five overlapping days. In the local-only baseline the 2026 free-flight ROC AUC scores were as follows. The +1 sample excludes November 14. These are exploratory historical scores, not results from new western observations.

|Lead|Events|Direct|XC ranking|
|---|---|---|---|
|0|11|0.793|0.840|
|1|10|0.671|0.782|
|3|11|0.607|0.726|
|5|11|0.746|0.679|
|7|11|0.683|0.661|
