# Santa Barbara to Ojai forecast replay

All 3,573 eastern forecasts matched the Santa Barbara archive. Each added 37 fields. No additional dates were excluded. Use the [corridor instructions](corridor.md) without the optional western ZIP. The [chronological split](wn3-validation.md) tests 2026 on 231 October–May dates per lead except +1, which has 230. November 14, missing at +1, had both outcomes. There were seven triangle and eleven free-flight events at 100 km, or six and ten at +1. Folds reuse dates across leads. These are exploratory results on previously examined dates, with no verified issue-time availability.

## Does the extra geography improve selection?

The 60-point LightGBM score ranks upload days for each 100 km outcome. Each pair below is Santa Barbara / Santa Barbara plus east. AUC measures ranking across all test days. AP is average precision. Flags use each model's 90th percentile score from the prior calibration period. Top 24 is a retrospective fixed-size comparison. No triangle event tied across that cutoff.

|Lead|Triangle AUC|Triangle AP|Hits among flags, local|Hits among flags, east|Hits in top 24|December 6 rank|
|---|---|---|---|---|---|---|
|0|0.879 / 0.884|0.377 / 0.270|4 of 30|6 of 53|3 / 3|77 / 60|
|1|0.851 / 0.867|0.389 / 0.399|3 of 53|3 of 47|2 / 3|59 / 48|
|3|0.811 / 0.832|0.349 / 0.416|3 of 33|3 of 43|3 / 3|54 / 48|
|5|0.783 / 0.791|0.226 / 0.242|4 of 35|3 of 35|3 / 3|67 / 83|
|7|0.770 / 0.710|0.229 / 0.141|4 of 55|4 of 50|4 / 2|71 / 116|

At the same-day cutoff, eastern features found two more events while flagging 23 more dates. With a budget of 30 dates the local ranking found four and east found three. December 6 missed both thresholds at every lead. The three-day AP improvement coincided with November 21 moving from 20th to fifth. At seven days March 6 and November 21 dropped out of the top 24. The small improvements through five days do not establish consistent superiority.

## Other targets

Direct classifiers fit the named 100 km outcome. The proxy fits 60 points regardless of route type. Each pair is local / east ROC AUC.

|Lead|60 points|100 km free via proxy|100 km free direct|100 km triangle direct|
|---|---|---|---|---|
|0|0.765 / 0.752|0.840 / 0.823|0.793 / 0.708|0.509 / 0.509|
|1|0.763 / 0.776|0.782 / 0.782|0.671 / 0.702|0.588 / 0.586|
|3|0.709 / 0.708|0.726 / 0.730|0.607 / 0.680|0.480 / 0.480|
|5|0.661 / 0.714|0.679 / 0.719|0.746 / 0.768|0.603 / 0.603|
|7|0.604 / 0.636|0.661 / 0.752|0.683 / 0.684|0.502 / 0.502|

The seven-day free-flight proxy improved AUC and found six events in 50 flags versus six in 55 locally. The direct triangle classifier still had just two training events. Keep the local reference and compare all four input sets after western extraction. No probabilities or thresholds were deployed.
