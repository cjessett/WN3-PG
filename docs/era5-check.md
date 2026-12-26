# ERA5 transfer check

Decision: retain the existing WN3 models. Neither candidate passed. No archive records or fitted models were added to the repository.

Used [Open-Meteo Historical Weather API](https://open-meteo.com/en/docs/historical-weather-api) ERA5, derived from Copernicus Climate Change Service data, at 34.5°N 119.75°W. The 1,216 October–May days in calendar 2019–2023 added 13 days with recorded triangles of at least 100 km and 19 with recorded free flights of at least 100 km. Both triangle classes count. Reporting varies over time.

Compared the [expanding local models](analogues.md) on the same WN3 2026 test rows, 231 per lead except 230 at +1. All ten baseline AUC and top-24 counts reproduced. KNN was the triangle reference and LightGBM the free-flight reference. Both rank using the 60-point XC score.

The candidate weighted the WN3 score at 80% and the inverse-distance weighted frequency of the relevant 100 km outcome among the 30 nearest older ERA5 days at 20%. Matched 08, 11 and 15 Pacific temperatures, dewpoint depressions, solar radiation and two wind components. Each source was standardized separately on its historical library. No ERA5 value from any test date entered training or prediction. ERA5 here is surface reanalysis. This result does not test pressure-level ERA5 or WeatherNext 2.

The pre-scoring rule required higher mean ROC AUC and mean average precision over five leads with no decline in total top-24 hits, separately for each outcome. Lead results reuse dates. This is a historical screen on a previously examined year. Counts across leads are not independent events.

|Outcome|Mean AUC WN3 → blend|Mean AP WN3 → blend|Mean top-24 hits WN3 → blend|
|---|---|---|---|
|Triangle|0.86361 → 0.86790|0.29677 → 0.29341|4 → 4|
|Free flight|0.80631 → 0.80601|0.23182 → 0.22441|4.6 → 4.6|

|Outcome|Days ahead|AUC WN3 → blend|AP WN3 → blend|Top-24 hits WN3 → blend|
|---|---|---|---|---|
|triangle100|0|0.9496 → 0.9509|0.425 → 0.4048|5 → 5|
|triangle100|1|0.8958 → 0.8988|0.2969 → 0.2975|5 → 5|
|triangle100|3|0.9069 → 0.9043|0.2305 → 0.2272|4 → 4|
|triangle100|5|0.8361 → 0.8399|0.2338 → 0.2356|2 → 2|
|triangle100|7|0.7296 → 0.7455|0.2978 → 0.3018|4 → 4|
|free100|0|0.8545 → 0.8574|0.3094 → 0.3255|8 → 7|
|free100|1|0.8514 → 0.8486|0.2703 → 0.272|4 → 5|
|free100|3|0.7777 → 0.7793|0.1949 → 0.1924|6 → 6|
|free100|5|0.7384 → 0.7401|0.1635 → 0.1575|2 → 2|
|free100|7|0.8095 → 0.8045|0.2211 → 0.1746|3 → 3|
