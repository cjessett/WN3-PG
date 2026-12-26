# Lower-air and corridor replay

Run `python -m wn3pg.lower_replay ARCHIVES RIDGECAST` with wn3-training.zip, synoptic.zip, lowair.zip and members.zip in ARCHIVES. Use normal Python with assertions enabled. All four archives matched on 3,573 date/lead pairs. Santa Barbara 850 hPa wind components matched across archives to rounding precision by member. All original baseline metrics reproduced.

Use the [expanding replay](analogues.md) and its 60-point target. The local triangle reference and local plus 500 hPa free-flight reference rank recorded 100 km days. Both triangle classes count. All fits precede 2026. The same small 2026 test set has been examined repeatedly. Treat results as exploratory and freeze choices before evaluating future dates.

- **drop** excludes 700 hPa winds and shear, retaining the thermal lapse rate. **keep** is a comparison only.
- **low** adds 925 hPa winds, temperature, specific humidity, 925–850 lapse, inversion fraction and shear at 11 and 15 Pacific, plus lapse change and fraction above 6 K/km at all three sampled times.
- **route** adds member-level 850 hPa wind summaries over six cells at 11, 12 and 15 Pacific including persistent light winds, variation and reversal. Both feature sets interpolate between six-hour forecast steps. Neither resolves brief changes or exact inversion height. No model terrain mask was available.
- **both** combines these additions. Prefer higher mean ROC AUC and average precision with at least as many hits as the original reference. The lower profile alone improves all three metrics for both outcomes in both model families without 700 hPa winds. Use KNN with that profile as the next ranking candidate. No production changes.

Hits count top-24 appearances at each lead, so the same day may count five times. Test counts are 231 dates with seven triangle and eleven free events except +1 with 230 dates, six triangle and ten free events.

|Outcome/model/700 winds/inputs|Mean AUC|Mean AP|Hits|0 / 1 / 3 / 5 / 7 days|
|---|---:|---:|---:|---|
|triangle100/knn/keep/base|0.8636|0.2968|20|5 / 5 / 4 / 2 / 4|
|triangle100/tree/keep/base|0.8741|0.2728|15|4 / 2 / 3 / 3 / 3|
|triangle100/knn/keep/low|0.9357|0.4729|27|7 / 6 / 6 / 4 / 4|
|triangle100/tree/keep/low|0.9090|0.3779|20|4 / 4 / 4 / 5 / 3|
|triangle100/knn/keep/route|0.8536|0.3238|22|7 / 5 / 4 / 2 / 4|
|triangle100/tree/keep/route|0.8643|0.2581|14|4 / 2 / 3 / 2 / 3|
|triangle100/knn/keep/both|0.9288|0.4648|24|7 / 6 / 5 / 3 / 3|
|triangle100/tree/keep/both|0.9040|0.3685|21|4 / 4 / 5 / 5 / 3|
|triangle100/knn/drop/base|0.8827|0.2663|18|5 / 4 / 4 / 2 / 3|
|triangle100/tree/drop/base|0.8783|0.2697|17|4 / 3 / 2 / 4 / 4|
|triangle100/knn/drop/low|0.9328|0.4679|25|6 / 4 / 6 / 6 / 3|
|triangle100/tree/drop/low|0.9054|0.3872|22|4 / 4 / 4 / 5 / 5|
|triangle100/knn/drop/route|0.8810|0.3989|22|5 / 5 / 5 / 3 / 4|
|triangle100/tree/drop/route|0.8662|0.2560|16|4 / 2 / 3 / 3 / 4|
|triangle100/knn/drop/both|0.9328|0.4902|25|6 / 6 / 6 / 3 / 4|
|triangle100/tree/drop/both|0.9049|0.3747|24|4 / 4 / 5 / 6 / 5|
|free100/knn/keep/base|0.8090|0.2816|26|6 / 6 / 5 / 4 / 5|
|free100/tree/keep/base|0.8311|0.2337|25|8 / 6 / 4 / 4 / 3|
|free100/knn/keep/low|0.8685|0.3413|30|7 / 6 / 6 / 4 / 7|
|free100/tree/keep/low|0.8484|0.2475|28|8 / 6 / 5 / 5 / 4|
|free100/knn/keep/route|0.7927|0.2354|21|4 / 3 / 5 / 3 / 6|
|free100/tree/keep/route|0.8332|0.2780|29|8 / 7 / 5 / 5 / 4|
|free100/knn/keep/both|0.8621|0.3112|33|7 / 7 / 6 / 5 / 8|
|free100/tree/keep/both|0.8464|0.2524|31|7 / 6 / 6 / 7 / 5|
|free100/knn/drop/base|0.8084|0.2950|22|4 / 5 / 3 / 5 / 5|
|free100/tree/drop/base|0.8363|0.2352|27|8 / 7 / 4 / 4 / 4|
|free100/knn/drop/low|0.8939|0.3740|30|6 / 6 / 6 / 5 / 7|
|free100/tree/drop/low|0.8436|0.2482|26|6 / 7 / 3 / 5 / 5|
|free100/knn/drop/route|0.7929|0.2406|21|5 / 4 / 5 / 4 / 3|
|free100/tree/drop/route|0.8362|0.2738|30|8 / 7 / 5 / 5 / 5|
|free100/knn/drop/both|0.8787|0.3324|28|6 / 5 / 6 / 4 / 7|
|free100/tree/drop/both|0.8416|0.2542|32|8 / 6 / 6 / 6 / 6|

## Excluding December 6 and refilling each top 24

- Triangle KNN keep/base 0.8949 0.3282 20 (mean AUC, mean AP, total hits)
- Triangle KNN drop/low 0.9482 0.4844 23 (mean AUC, mean AP, total hits)
- Triangle KNN drop/both 0.9442 0.504 21 (mean AUC, mean AP, total hits)
- Triangle KNN keep/low 0.9457 0.4737 23 (mean AUC, mean AP, total hits)
