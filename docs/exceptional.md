# Ranking Santa Barbara 100 km triangle days

The six-point HRRR analysis is the strongest reason to test spatial forecasts. On 231 matched 2026 dates it found six of seven events among 41 flags versus four among 34 for local analysis. The December 6 rank improved from 48 to 16. This comparison uses realized atmospheric analyses and cannot establish advance skill. A flag without a qualifying upload does not establish that conditions were unsuitable.

For WN3 the changes helped at seven days (5/7 among 48 versus 4/7 among 55) but lost two hits at five days. At seven days average precision fell from 0.229 to 0.194 despite the gain at one threshold. Keep the original vector model as a reference. None of these results justifies publishing triangle probabilities. The same test dates have already informed these experiments.

## Method

Run `python -m wn3pg.exceptional wn3-training.zip ../ridgecast-data ../weather/hrrr` with the same inputs and chronological blocks as [the first check](wn3-validation.md) and XC Forecaster weather-data revision 8d9de19cadab51cbed7eeb1d8f39f35c4178f304. All comparisons use LightGBM. Rank the days by predicted chance of a 60-point upload except for direct, trained on 100 km triangles. Both triangle types count. Only two direct positives occur in fitting. The direct same-day model stopped after three iterations, produced only two distinct scores and flagged every date because of ties. The broader target gives a much finer ranking.

Each model flags scores at or above its own March–December 24, 2025 90th percentile, fixed before scoring 2026. This replaces the earlier retrospective top tenth. Ties and distribution shifts change the number flagged. Report triangle ROC AUC, triangle average precision (AP), hits, flags and rank of December 6 (one is best, ties shown as ranges). The +1 group lacks November 14. Results are correlated across leads. Seven events cannot support precise model selection.

- Vector and member use the original feature sets. Spread adds 11 and 15 Pacific member wind speed quantiles and directional agreement at 850 and 700 hPa, plus the fraction of members simultaneously at or below 5 and 8 m/s respectively at both hours. These exploratory cutoffs are not flight limits.
- Change adds 08–11 surface warming, 11–15 surface wind growth and 11–12 and 11–15 changes in pressure layer lapse rate, shear and speeds. Pressure values are interpolated from six-hour steps. Both adds spread and change to vector.
- HRRR local and corridor use identical complete dates (237 fit, 52 stop, 175 threshold, 231 test). Corridor adds extrema across Santa Barbara, Montecito, Carpinteria, Rincon, Casitas and Ojai, Ojai minus Santa Barbara differences and the lowest mixing depth across all sites and hours 11–15. Winds use the common SB ridge axis. No HRRR data enter the WN3 comparison.

|Lead or source|Inputs|Triangle AUC|AP|Hits/events|Flags|Dec 6 rank|
|---|---|---|---|---|---|---|
|0|vector|0.879|0.377|4/7|30|77|
|0|member|0.795|0.263|4/7|46|72|
|0|spread|0.805|0.206|4/7|30|67|
|0|change|0.884|0.335|4/7|31|78|
|0|both|0.824|0.196|4/7|35|66|
|0|direct|0.509|0.031|7/7|231|30–231|
|1|vector|0.851|0.389|3/6|53|59|
|1|member|0.894|0.418|4/6|37|28|
|1|spread|0.850|0.387|3/6|46|63|
|1|change|0.859|0.392|3/6|46|56|
|1|both|0.865|0.396|4/6|41|29|
|1|direct|0.588|0.033|2/6|57|72–230|
|3|vector|0.811|0.349|3/7|33|54|
|3|member|0.807|0.358|3/7|36|48|
|3|spread|0.767|0.346|3/7|33|40|
|3|change|0.798|0.357|3/7|42|50|
|3|both|0.798|0.349|4/7|34|32|
|3|direct|0.480|0.029|7/7|231|43–231|
|5|vector|0.783|0.226|4/7|35|67|
|5|member|0.802|0.226|4/7|36|95|
|5|spread|0.761|0.209|3/7|39|112|
|5|change|0.739|0.120|2/7|39|72|
|5|both|0.751|0.207|2/7|40|122|
|5|direct|0.603|0.050|7/7|231|1–20|
|7|vector|0.770|0.229|4/7|55|71|
|7|member|0.779|0.223|4/7|56|98|
|7|spread|0.779|0.234|4/7|53|118|
|7|change|0.815|0.194|5/7|48|38|
|7|both|0.804|0.203|4/7|40|129|
|7|direct|0.502|0.030|7/7|231|33–231|
|analysis|local|0.826|0.120|4/7|34|48|
|analysis|corridor|0.890|0.281|6/7|41|16|
