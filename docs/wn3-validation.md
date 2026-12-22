# Santa Barbara historical WN3 check

Run `python -m wn3pg.wn3_validation wn3-training.zip ../ridgecast-data >out/wn3.json` after installing requirements.txt. Use Ridgecast data revision 8534f90b6813d67949ef7ebfa2c5cb8937aef168. No weather, tracks or individual flight records are published here.

The private archive contains 3,573 of 3,590 October–May forecast pairs, 718 target dates through December 19, 2026. Sixteen missing pairs need December 2023 initializations. The other is November 14, 2026 at +1, a 100 km triangle day. Each lead uses its own available dates. Historical issue-time availability is unverified.

LightGBM fits through Dec 24 2024, stops on Jan 1–Feb 21 2025, calibrates M1 with Platt scaling Mar 1–Dec 24 2025 and tests on 2026. Seven-day buffers separate the splits. Calendar uses annual phase and weekend. Weather adds 08/11/15 Pacific surface variables and 11/15 pressure winds, lapse and shear. Vector uses speed of mean wind, member uses mean of speeds. Both retain mean components. Only two 100 km triangle days enter fitting, one enters calibration. Treat the rare-event scores as exploratory. These results cannot establish safe flying conditions.

M1 predicts an upload, at least 60 XContest points and separately a 100 km triangle. M2 predicts whether the top scorer flew either triangle class. M3 predicts maximum recorded km. M4 weights launches equally within each day, sets weekend at inference and measures behavior. M2–M4 exclude empty days. M5 and M6 remain separate because this extract lacks terrain-adjusted mixing height and convective velocity inputs.

## 2026 scores

AUC uses raw rankings. Brier loss uses calibrated M1 scores. Distance and launch columns give pinball losses at the specified quantiles. Lower loss is better. The last two columns explore ranking 100 km triangle days by the 60-point classifier after seeing weak direct results. Hits count events in the top tenth including ties. This retrospective cutoff requires future scores and is unsuitable as a live threshold. Validate prospectively before selecting a model.

|Lead|Inputs|Upload AUC|Upload Brier|60 pts AUC|60 pts Brier|100 km AUC|M2 AUC|Km 50/85|Minutes 10/50|Proxy AUC|Hits/events (selected)|
|---|---|---|---|---|---|---|---|---|---|---|---|
|0|calendar|0.545|0.276|0.572|0.115|0.479|0.676|12.87/11.52|12.33/33.59|0.688|3/7 (40)|
|0|vector|0.809|0.179|0.765|0.1|0.509|0.658|13.12/10.42|11.77/31.59|0.879|3/7 (24)|
|0|member|0.812|0.178|0.754|0.099|0.509|0.708|12.91/10.67|11.77/31.86|0.795|4/7 (24)|
|1|calendar|0.542|0.266|0.589|0.112|0.4|0.664|12.58/11.36|12.21/32.46|0.646|2/6 (39)|
|1|vector|0.802|0.186|0.763|0.098|0.588|0.631|11.79/9.66|11.75/31.4|0.851|2/6 (23)|
|1|member|0.807|0.183|0.745|0.098|0.588|0.631|12.11/9.74|11.91/31.49|0.894|3/6 (23)|
|3|calendar|0.549|0.266|0.6|0.115|0.479|0.676|13.07/11.51|13.1/33.35|0.685|3/7 (40)|
|3|vector|0.798|0.188|0.709|0.107|0.48|0.655|13.04/11.04|12.21/32.47|0.811|3/7 (24)|
|3|member|0.791|0.187|0.734|0.104|0.48|0.658|12.85/10.96|12.45/31.58|0.807|3/7 (24)|
|5|calendar|0.538|0.277|0.6|0.115|0.479|0.676|13.07/11.51|13.1/33.35|0.685|3/7 (40)|
|5|vector|0.692|0.233|0.661|0.111|0.603|0.59|13.36/10.79|12.05/31.69|0.783|3/7 (24)|
|5|member|0.709|0.228|0.667|0.111|0.565|0.6|13.22/10.95|13.0/31.84|0.802|2/7 (24)|
|7|calendar|0.53|0.279|0.6|0.115|0.479|0.676|12.97/11.56|12.77/34.48|0.685|3/7 (40)|
|7|vector|0.683|0.231|0.604|0.112|0.502|0.558|12.44/10.3|12.64/32.11|0.77|4/7 (24)|
|7|member|0.695|0.227|0.597|0.113|0.502|0.558|12.36/10.49|12.2/32.97|0.779|4/7 (24)|
