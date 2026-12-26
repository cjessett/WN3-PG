# Santa Barbara analogues and feature selection

The strongest short-range triangle candidate in the 2026 replay was a local 15-neighbour score using an expanding historical library. At three days it ranked four of seven triangle days in the top 24, versus three for the local tree trained on the same dates. At five days the tree did better. For 100 km free flights the expanded local tree matched or beat the expanded local analogue in AUC across the five leads. Keep both for prospective comparison. No model was deployed.

## What changed

Run `python -m wn3pg.analogues wn3-training.zip corridor.zip west.zip ../ridgecast-data` with the same archives and [split](wn3-validation.md). The 3,573 matched pairs cover 718 dates. Each lead is fit separately. Scores predict a recorded 60-point XC day. Triangle and free-flight metrics evaluate the same ranking against separate 100 km labels. A day can qualify for both.

- Local uses 31 Santa Barbara weather variables. Layers adds 11 AM 850 and 700 hPa heights and temperatures plus changes to 3 PM. All adds 95 regional fields to layers. Compact chooses 12 weather fields by absolute standardized mean difference between XC and other days on the fit block. Skip absolute correlation of 0.85 or more with already selected fields. Trees also use seasonal phase and weekend. KNN uses only weather.
- Standardize using the reference library alone. KNN averages XC labels from the 15 nearest days in Euclidean distance with inverse-distance weights. Include quiet days. The fixed library uses the 2024 fit block. Expanding versions use fit plus early stopping dates for calibration scoring, then add the calibration dates before testing 2026. The refitted local LightGBM keeps its previously early-stopped tree count. The expansion gives both models the same library, up to 466 days. Test dates never enter that library.
- The most consistently selected fields were minimum western warming, 11 AM dewpoint depression, 8 AM valley minus coast temperature and the 3 PM west-to-SB 850 hPa along-ridge wind difference. Selection frequency is not evidence of incremental skill. The compact trees did worse than local on triangle AUC at every lead. Lower-level additions alone also gave inconsistent results.
- The 2025 calibration-block XC AUC would have chosen tree_expanding at zero days, all at one, three and five days, and knn_compact at seven days. These choices frequently missed the best 2026 triangle ranking. The promising individual results are exploratory on a repeatedly examined year. Test them on fresh forecasts. Historical issue-time availability remains unverified.

## December 6

The refitted local tree ranked December 6 first at five days but 90th at seven. The five nearest same-day weather matches in the expanded library were Jan 18 2025, Jan 18 2024, Feb 12 2024, Nov 28 2024 and Oct 30 2024. Only the last two reached 60 points. The day ranked 38th under the local expanded KNN. It was excluded from fitting and model selection.

## 500 hPa experiment pending private extraction

The existing WN3 files only cover 850 and 700 hPa. The separate synoptic job reads only 500 hPa at 15 points on a 1.5 degree stencil. It computes ensemble means of member-level relative vorticity and horizontal temperature advection, height and temperature at SB and offshore, the west–east height contrast and changes across the bounding forecast times. Heights are converted to departures from a seasonal harmonic estimated on fit dates only. This short reference is not a climatological normal. These are candidate indicators of approaching disturbances, not a closed-low classification.

In Cloud Shell pull the branch and run `bash scripts/cloud-pilot.sh synoptic`. Check the 20-pair pilot report, runtime and billing before scaling. Requester Pays reads can incur charges. The job uses its own cache. Run `bash scripts/cloud-pilot.sh synoptic finish` to process the remainder with a 12-hour limit. Check `synoptic-status` and `synoptic-logs` via the same script. After completion run `bash scripts/export-corridor.sh synoptic` and append synoptic.zip as the last argument to the offline command above. This adds direct comparisons with and without 500 hPa features on the same available dates.

## 2026 test results

Each lead has 231 dates, seven triangle and eleven free-flight events, except +1 with 230, six and ten. Top 24 is a retrospective shortlist. Flags use each model's prior calibration 90th percentile. The new library can change the score distribution. A flag does not establish safe flying conditions.

|Lead|Model|60 pt AUC|Triangle AUC|Free AUC|Triangle top 24|Free top 24|Triangle hits / flags|Dec 6 rank|
|---|---|---|---|---|---|---|---|---|
|0|local|0.765|0.879|0.840|3|6|4 / 30|77|
|0|tree_expanding|0.810|0.902|0.855|4|8|5 / 30|38|
|0|knn_local|0.814|0.883|0.833|3|6|5 / 43|38|
|0|layers|0.766|0.877|0.839|3|5|4 / 31|78|
|0|all|0.753|0.878|0.831|4|6|5 / 48|76|
|0|compact|0.730|0.807|0.793|3|4|4 / 53|57|
|0|knn_compact|0.731|0.853|0.798|3|5|4 / 38|18|
|0|knn_expanding|0.839|0.950|0.807|5|4|5 / 25|38|
|1|local|0.763|0.851|0.782|2|4|3 / 53|59|
|1|tree_expanding|0.823|0.903|0.851|2|4|3 / 33|27|
|1|knn_local|0.787|0.905|0.775|4|3|4 / 30|65|
|1|layers|0.778|0.855|0.793|2|3|3 / 45|65|
|1|all|0.779|0.775|0.800|3|5|3 / 52|93|
|1|compact|0.737|0.815|0.810|3|6|3 / 38|92|
|1|knn_compact|0.729|0.792|0.771|2|4|4 / 42|27|
|1|knn_expanding|0.781|0.896|0.718|5|3|5 / 23|83|
|3|local|0.709|0.811|0.726|3|2|3 / 33|54|
|3|tree_expanding|0.749|0.854|0.778|3|6|3 / 26|39|
|3|knn_local|0.787|0.881|0.746|3|3|5 / 39|53|
|3|layers|0.707|0.814|0.724|3|2|3 / 43|55|
|3|all|0.708|0.699|0.738|1|3|3 / 40|68|
|3|compact|0.715|0.716|0.776|2|5|4 / 52|49|
|3|knn_compact|0.699|0.635|0.740|0|4|1 / 38|95|
|3|knn_expanding|0.806|0.907|0.761|4|4|4 / 26|37|
|5|local|0.661|0.783|0.679|3|3|4 / 35|67|
|5|tree_expanding|0.726|0.862|0.738|3|2|3 / 21|1|
|5|knn_local|0.705|0.733|0.694|3|2|3 / 52|76|
|5|layers|0.647|0.742|0.718|2|4|2 / 45|60|
|5|all|0.684|0.733|0.735|3|3|3 / 32|61|
|5|compact|0.666|0.736|0.734|0|4|1 / 35|46|
|5|knn_compact|0.694|0.604|0.764|0|3|0 / 49|141|
|5|knn_expanding|0.717|0.836|0.738|2|4|2 / 22|59|
|7|local|0.604|0.770|0.661|4|4|4 / 55|71|
|7|tree_expanding|0.719|0.849|0.810|3|3|5 / 60|90|
|7|knn_local|0.680|0.790|0.689|4|4|4 / 28|152|
|7|layers|0.574|0.742|0.652|4|4|4 / 53|76|
|7|all|0.652|0.715|0.779|2|4|3 / 36|210|
|7|compact|0.641|0.707|0.731|1|3|1 / 36|141|
|7|knn_compact|0.723|0.776|0.766|1|2|3 / 44|113|
|7|knn_expanding|0.733|0.730|0.750|4|3|4 / 17|167|
