# Adding 500 hPa forecasts to Santa Barbara rankings

All 3,573 records matched, each with 18 derived fields. Run the [analogue comparison](analogues.md) with synoptic.zip as the last argument. The expanded local LightGBM and KNN baselines reproduced exactly. These are historical WN3 scores with the same 2026 data used for previous experiments. Neither model used 2026 labels to fit. Both rank days by the 60-point XC score. A ranking is not a calibrated probability of a particular flight.

**Recommendation.** Test the upper-air variants prospectively for free flights only. Retain the local references for triangles. Both free-flight variants improved mean ROC AUC and average precision (AP) without reducing total top-24 hits. Neither triangle variant passed all three checks. The five-day LightGBM triangle improvement deserves monitoring alongside the seven-day deterioration.

|Outcome|Model|Mean AUC before → after|Mean AP before → after|Top 24 hits before → after|
|---|---|---|---|---|
|100 km free|KNN|0.755 → 0.809|0.210 → 0.282|18 → 26|
|100 km free|LightGBM|0.806 → 0.831|0.232 → 0.234|23 → 25|
|100 km triangle|KNN|0.864 → 0.876|0.297 → 0.238|20 → 19|
|100 km triangle|LightGBM|0.874 → 0.869|0.273 → 0.250|15 → 16|

Hits sum over five separate 24-date shortlists. Dates repeat across leads. Most leads have 231 dates with seven qualifying triangles and eleven qualifying free-flight days. At +1 the unavailable November 14 forecast leaves six and ten respectively. Historical availability at decision time remains unverified.

**December 6 sensitivity.** The new LightGBM put December 6 in its top 24 at four leads versus one before. Remove December 6 and refill the 24 slots at each lead without retraining. LightGBM hits on other triangle days fall from 14 to 12, and KNN hits fall from 20 to 18. The improvement for that specific day did not generalize to the rest of the shortlist.

## Matched results

Each arrow compares the same model without and with 500 hPa fields. The December 6 rank is best at 1.

|Days ahead|Model|Triangle AUC|Free AUC|Triangle hits in 24|Free hits in 24|December 6 rank|
|---|---|---|---|---|---|---|
|0|KNN|0.95 → 0.924|0.807 → 0.849|5 → 5|4 → 6|38 → 36|
|0|LightGBM|0.902 → 0.916|0.855 → 0.877|4 → 5|8 → 8|38 → 11|
|1|KNN|0.896 → 0.907|0.718 → 0.838|5 → 3|3 → 6|83 → 37|
|1|LightGBM|0.903 → 0.889|0.851 → 0.88|2 → 3|4 → 6|27 → 18|
|3|KNN|0.907 → 0.904|0.761 → 0.782|4 → 4|4 → 5|37 → 40|
|3|LightGBM|0.854 → 0.837|0.778 → 0.762|3 → 3|6 → 4|39 → 13|
|5|KNN|0.836 → 0.857|0.738 → 0.784|2 → 4|4 → 4|59 → 22|
|5|LightGBM|0.862 → 0.915|0.738 → 0.831|3 → 4|2 → 4|1 → 3|
|7|KNN|0.73 → 0.787|0.75 → 0.792|4 → 3|3 → 5|167 → 35|
|7|LightGBM|0.849 → 0.786|0.81 → 0.805|3 → 1|3 → 3|90 → 52|
