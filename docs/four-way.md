# Which Santa Barbara weather inputs identify exceptional days?

Keep regional inputs separate by outcome. For prospective testing prioritize eastern inputs at one and three days for triangles and western inputs at seven days for free flights. Keep the local reference at every lead. Combining all inputs did not consistently improve either ranking.

In the seven-day replay, west put six 100 km free-flight events in the top 24 versus four locally. The AUC gain remained at least 0.099 when any one event was removed. For three-day triangles, adding east raised average precision from 0.349 to 0.416, though both caught three of seven in the top 24. Adding both regions caught only one. Small samples and repeated comparisons on the same test dates make these hypotheses for future checks.

## December 6, 2026 rank by XC score

Lower is better. No model put the motivating day in its top 24 at any lead.

|Days ahead|SB|East|West|Both|
|---|---|---|---|---|
|0|77|60|61|84|
|1|59|48|110|93|
|3|54|48|94|65|
|5|67|83|64|78|
|7|71|116|148|154|

## Interpretation and reproduction

Follow the [four-input command](corridor.md) and [chronological split](wn3-validation.md). All 3,573 forecast pairs matched. East adds 37 variables to SB, west adds 58, both add 95. The 2026 test has 231 dates with seven triangle events and eleven free-flight events at or above 100 km. At one day, missing November 14 leaves 230 dates, six triangles and ten free-flight events. A day can count for both. The same dates recur across leads. Uploads cannot establish actual route direction or unreported potential.

XC scores are LightGBM predictions for a recorded flight worth at least 60 points, used here for ranking. Direct models use the indicated 100 km event as their training label. Only two triangle events were available in the fitting split. Historical availability at issue time is unverified. No model is deployed by this comparison.

ROC AUC summarizes pairwise ordering. AP is average precision. Top 24 counts events in a fixed retrospective shortlist, with bounds where a tie crosses the cutoff. Hits / flags uses the separate 90th percentile threshold set on each model's calibration period. The last column recomputes the paired AUC difference after dropping each positive test date in turn with all negatives and fitted models fixed. This sensitivity range is not a confidence interval. See [rank_audit.py](../wn3pg/rank_audit.py) for the tie and omission calculations.

## Triangle via XC score

|Days ahead|Inputs|AUC|AP|Top 24 hits|Hits / flags|AUC change vs SB omitting one event|
|---|---|---|---|---|---|---|
|0|SB|0.879|0.377|3|4 / 30|—|
|0|East|0.884|0.270|3|6 / 53|-0.007 to +0.016|
|0|West|0.884|0.427|4|5 / 48|-0.005 to +0.021|
|0|Both|0.870|0.322|4|5 / 50|-0.024 to +0.002|
|1|SB|0.851|0.389|2|3 / 53|—|
|1|East|0.867|0.399|3|3 / 47|+0.010 to +0.021|
|1|West|0.772|0.144|2|3 / 47|-0.104 to -0.050|
|1|Both|0.787|0.115|2|3 / 58|-0.082 to -0.037|
|3|SB|0.811|0.349|3|3 / 33|—|
|3|East|0.832|0.416|3|3 / 43|+0.013 to +0.034|
|3|West|0.695|0.221|2|3 / 37|-0.135 to -0.092|
|3|Both|0.718|0.077|1|3 / 45|-0.114 to -0.062|
|5|SB|0.783|0.226|3|4 / 35|—|
|5|East|0.791|0.242|3|3 / 35|-0.011 to +0.026|
|5|West|0.735|0.086|2|3 / 41|-0.062 to -0.019|
|5|Both|0.714|0.086|3|3 / 30|-0.089 to -0.045|
|7|SB|0.770|0.229|4|4 / 55|—|
|7|East|0.710|0.141|2|4 / 50|-0.119 to -0.032|
|7|West|0.779|0.109|4|4 / 47|-0.044 to +0.067|
|7|Both|0.739|0.116|2|4 / 53|-0.097 to +0.024|

## Free flight via XC score

|Days ahead|Inputs|AUC|AP|Top 24 hits|Hits / flags|AUC change vs SB omitting one event|
|---|---|---|---|---|---|---|
|0|SB|0.840|0.307|6|8 / 30|—|
|0|East|0.823|0.300|6|9 / 53|-0.025 to -0.009|
|0|West|0.819|0.250|5|8 / 48|-0.034 to -0.007|
|0|Both|0.823|0.301|6|8 / 50|-0.033 to -0.001|
|1|SB|0.782|0.201|4|7 / 53|—|
|1|East|0.782|0.163|2|6 / 47|-0.021 to +0.009|
|1|West|0.808|0.205|5|6 / 47|+0.012 to +0.035|
|1|Both|0.797|0.186|5|7 / 58|-0.005 to +0.025|
|3|SB|0.726|0.152|2|3 / 33|—|
|3|East|0.730|0.141|2|4 / 43|-0.011 to +0.016|
|3|West|0.737|0.197|3|5 / 37|-0.020 to +0.035|
|3|Both|0.726|0.115|3|4 / 45|-0.034 to +0.020|
|5|SB|0.679|0.185|3|4 / 35|—|
|5|East|0.719|0.123|3|3 / 35|+0.026 to +0.053|
|5|West|0.734|0.106|3|4 / 41|+0.027 to +0.070|
|5|Both|0.730|0.101|3|3 / 30|+0.018 to +0.069|
|7|SB|0.661|0.143|4|6 / 55|—|
|7|East|0.752|0.201|4|6 / 50|+0.070 to +0.100|
|7|West|0.785|0.230|6|6 / 47|+0.099 to +0.141|
|7|Both|0.774|0.212|5|6 / 53|+0.087 to +0.127|

## Free flight direct

|Days ahead|Inputs|AUC|AP|Top 24 hits|Hits / flags|AUC change vs SB omitting one event|
|---|---|---|---|---|---|---|
|0|SB|0.793|0.225|5–8|8 / 38|—|
|0|East|0.708|0.185|6–7|7 / 42|-0.099 to -0.030|
|0|West|0.682|0.277|4|8 / 79|-0.125 to -0.075|
|0|Both|0.664|0.167|5|7 / 43|-0.147 to -0.068|
|1|SB|0.671|0.084|0–5|6 / 74|—|
|1|East|0.702|0.110|0–6|6 / 64|-0.030 to +0.095|
|1|West|0.671|0.084|0–5|6 / 74|+0.000 to +0.000|
|1|Both|0.702|0.110|0–6|6 / 64|-0.030 to +0.095|
|3|SB|0.607|0.162|2|2 / 35|—|
|3|East|0.680|0.183|3|4 / 35|+0.049 to +0.089|
|3|West|0.717|0.211|4|4 / 35|+0.083 to +0.121|
|3|Both|0.774|0.225|4|5 / 42|+0.129 to +0.184|
|5|SB|0.746|0.134|4|6 / 34|—|
|5|East|0.768|0.201|4|4 / 26|+0.013 to +0.039|
|5|West|0.545|0.075|3|5 / 76|-0.243 to -0.148|
|5|Both|0.545|0.075|3|5 / 76|-0.243 to -0.148|
|7|SB|0.683|0.123|3|3 / 31|—|
|7|East|0.684|0.200|4|4 / 24|-0.024 to +0.026|
|7|West|0.711|0.145|4|4 / 23|-0.000 to +0.052|
|7|Both|0.711|0.145|4|4 / 23|-0.000 to +0.052|

## Triangle direct

|Days ahead|Inputs|AUC|AP|Top 24 hits|Hits / flags|AUC change vs SB omitting one event|
|---|---|---|---|---|---|---|
|0|SB|0.509|0.031|0–1|7 / 231|—|
|0|East|0.509|0.031|0–1|7 / 231|+0.000 to +0.000|
|0|West|0.692|0.059|2|3 / 48|+0.135 to +0.246|
|0|Both|0.692|0.059|2|3 / 48|+0.134 to +0.245|
|1|SB|0.588|0.033|1|2 / 57|—|
|1|East|0.586|0.033|0–1|2 / 55|-0.003 to -0.001|
|1|West|0.519|0.027|0–1|6 / 230|-0.101 to -0.008|
|1|Both|0.519|0.027|0–1|6 / 230|-0.101 to -0.008|
|3|SB|0.480|0.029|0–1|7 / 231|—|
|3|East|0.480|0.029|0–1|7 / 231|+0.000 to +0.000|
|3|West|0.529|0.033|1–5|7 / 231|-0.034 to +0.132|
|3|Both|0.529|0.033|1–5|7 / 231|-0.034 to +0.132|
|5|SB|0.603|0.050|2–6|7 / 231|—|
|5|East|0.603|0.050|2–6|7 / 231|+0.000 to +0.000|
|5|West|0.603|0.050|2–6|7 / 231|+0.000 to +0.000|
|5|Both|0.603|0.050|2–6|7 / 231|+0.000 to +0.000|
|7|SB|0.502|0.030|0–1|7 / 231|—|
|7|East|0.502|0.030|0–1|7 / 231|+0.000 to +0.000|
|7|West|0.487|0.030|0–7|7 / 231|-0.028 to +0.056|
|7|Both|0.487|0.030|0–7|7 / 231|-0.028 to +0.056|
