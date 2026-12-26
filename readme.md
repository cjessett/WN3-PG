# Santa Barbara Paragliding Predictive Forecast — Model Plan

This plan outlines a **two-stage hybrid architecture** designed for the Santa Barbara microclimate (coastal marine layer meeting the Santa Ynez Mountains). It leverages **2,000+ historical flight metadata records** for broad generalization and **\~100 personal `.igc` tracklogs** as a physics calibration layer.

---

## Development

[Run the WeatherNext pilot in Cloud Shell](docs/cloud-pilot.md)

[Private WeatherNext extraction](docs/wn3-history.md) · [Parallel task board](TASKS.md) · [First evaluation and reproduction steps](docs/baseline.md) · [Aggregate metrics](docs/baseline.json)

The offline study implements M1–M6 with retrospective HRRR analyses. The WeatherNext reader accepts private Ridgecast exports. The [morning HRRR replay](docs/launch-replay.md) evaluates M5 and M6 with launch-specific forecasts. Full forecast validation and deployment remain open. Use the task board to claim independent work.

## 1. System Architecture Overview

At inference time, all models receive **only weather features, site metadata, and calendar context** (zero flight-log leakage). Forecasts blend **WeatherNext 3** (long-range, frequent updates) with **HRRR / RRFS (3 km)** (short-range 0–48h terrain and marine-layer resolution).

* **Stage 1 (Broad Metadata Models — 2,000+ rows):** Predicts flyability, flight type, XC distance ranges, and launch timing. [flight metadata](https://github.com/cjessett/ridgecast/tree/data)
* **Stage 2 (IGC Calibration Layer — \~100 rows):** Applies regularized residual correction to translate weather-derived thermal/ceiling proxies into physical units (altitude in meters/feet, climb rate in m/s).

---

## 2. Weather Data Sources & Horizon Strategy

Because **historical training data** (reanalysis/archives) and **live inference data** (operational forecasts) have different resolutions, align your feature extraction across both stages:

| Data Source | Role | Resolution & Update | Best Use in Santa Barbara | Access / Notes |
| :--- | :--- | :--- | :--- | :--- |
| **WeatherNext 3** | Primary Medium/Long-Range Forecast (2–10+ days) & Hourly Refresh | 5 km surface (temp/dewpoint), 10 km surface wind/radiation/cloud, **0.25° (\~25 km) 3D pressure levels** (every 6h) | Synoptic setup, long-range trend forecasting, frequent hourly updates | 25 km 3D grid smears the Santa Ynez ridge; pair with HRRR/RRFS inside 48h. |
| **HRRR (High-Resolution Rapid Refresh)** | Short-Range Forecast (0–18h / 48h) & Historical Archive | **3 km grid**, hourly updates, full vertical sigma/pressure levels | Resolving Santa Ynez ridge channeling, sea-breeze convergence, marine-layer depth | Best free archive for U.S. historical training via AWS S3 / `Herbie` Python package. |
| **RRFS (Rapid Refresh Forecast System)** | Next-Gen Short-Range Forecast (0–60h+) | **3 km grid** (NOAA replacement/complement to HRRR) | Ensemble spread and short-range convection inside 48h | Gradually superseding HRRR; good to integrate for future-proofing. |
| **ECMWF (IFS) & GFS** | Ensemble Uncertainty & Sanity Checks | \~9 km (IFS) / \~25 km (GFS), 6–12h updates | Generating **model-disagreement features** (e.g., wind direction spread at 850 hPa) | Available via Open-Meteo API, NOAA NOMADS, or AWS Open Data. |
| **ERA5 (Copernicus)** | Long-Term Historical Reanalysis (Training Fallback) | **0.25° (\~25–31 km)**, hourly, back to 1940 | Filling historical gaps where HRRR archives are incomplete or matching older flights | Easy API access via CDS API or Open-Meteo Historical Weather API. |
| **NOAA ISD / Synoptic (MesoWest) Surface Obs** | Ground-Truth Microclimate Anchor (Optional) | Station-level (e.g., **KSBA**, Santa Ynez Airport, coastal buoys) | Capturing actual coastal vs. inland pressure gradients and morning marine-layer fog | Free historical CSVs via NOAA / Synoptic Data API. |

### Horizon-Based Blending at Inference

* **Short-Range (0–48 hours):** Drive features with **HRRR / RRFS (3 km)** blended with **WeatherNext 3** surface fields.
* **Medium/Long-Range (2–10+ days):** Drive **M1–M4** primarily with **WeatherNext 3**, adding **ECMWF/GFS spread** as a confidence indicator.

---

## 3. Model Breakdown: What Predicts What & Why

| Model ID | Target Output | Model Architecture | Why It Is Suited |
| :--- | :--- | :--- | :--- |
| **M1: Flyability & Quality Tier** | Class probabilities: `Poor`, `Good`, `Excellent` (or binary $P(\text{Fly})$ and $P(\text{XC} \ge 60\text{ pts})$) | **LightGBM / CatBoost Classifier** (with ordinal weighting or multi-class log-loss) | Tabular weather features have sharp, non-linear go/no-go thresholds (e.g., wind $> 22\text{ km/h}$ from the North kills flyability instantly regardless of thermal strength). |
| **M2: Recommended Flight Type** | Probability of a triangle versus a free flight among the day's top scorers. Combine `FREE_TRIANGLE` and `FAI_TRIANGLE`. The archive cannot separate out-and-backs from other free flights. | **CatBoost / LightGBM Classifier** | Directly captures interactions between wind speed, wind alignment relative to the Santa Ynez ridge line ($\sin\theta, \cos\theta$), and launch window length. |
| **M3: Potential XC Distance** | Quantile range: $p_{50}$ (typical good flight) and $p_{85}$ (top-end day) in km | **LightGBM Quantile Regressor** (`objective='quantile'`, $\alpha \in \{0.50, 0.85\}$) | Metadata distance is right-skewed and contains pilot bomb-outs. Predicting quantiles provides realistic uncertainty bands instead of a misleading mean. |
| **M4: Launch Trigger Window** | Estimated launch window ($p_{10}$ and $p_{50}$ launch time) | **LightGBM Quantile Regressor** (with weekday/weekend features held neutral at inference) | Separates thermal trigger timing from human scheduling bias by explicitly conditioning on `is_weekend` during training and setting it to `1` (or marginalizing) at inference. |
| **M5: Top of Usable Lift (Ceiling)** | Bias-corrected ceiling (MSL / ft) | **Ridge Regression / ElasticNet** (Residual Calibrator) | With only \~100 `.igc` files, a tree model will overfit. Predicting the residual (`igc_max_alt - weather_PBL_or_LCL`) with strong L2 regularization safely captures Santa Barbara's local marine-layer/inversion offset. |
| **M6: Thermal Strength ($W^*$ / Climb Rate)** | Expected climb rate band (m/s) | **Isotonic Regression / Regularized Monotonic Linear Model** | Enforces physical monotonicity (higher lapse rate / solar heating / $W^*$ index $\rightarrow$ equal or stronger climb rate) while preventing overfitting on \~100 personal tracks. |

---

## 4. Feature Engineering Strategy

Include personal tracks whose first valid fix is within 40 km of EJ Bowl, Skyport or VOR. The 40 km rule selects tracks for calibration. Within this area, weather features should be extracted per site cluster (grouping launches within a \~5 km radius, e.g., La Cumbre, Parma, Elings, Divide).

* **Wind & Ridge Alignment:** 10 m surface wind, 850 hPa (ridge-top), and 700 hPa winds. Encode direction as $\sin(\theta)$ and $\cos(\theta)$ and compute cross-ridge vs. along-ridge components.
* **Thermal & Stability Metrics:**
  * Boundary Layer (BL) height & Lifting Condensation Level (LCL)
  * Thermal velocity index ($W^*$)
  * Surface-to-850 hPa and 850-to-700 hPa lapse rates
  * Buoyancy-to-Shear (B/S) ratio
* **Santa Barbara Microclimate Features:**
  * Coastal-to-inland surface pressure / wind gradient (sea-breeze convergence proxy)
  * Marine-layer / inversion depth below 4,000 ft MSL (dewpoint depression profiles)
  * Direct solar irradiance (SSRD/FDIR) and low/mid cloud cover
* **Context & De-biasing Features:** Day of year (sun angle), 48-hour lagged rainfall (soil moisture), `is_weekend` / holiday flag (controls for pilot population activity on `Poor` vs. `No-Flight` days).

---

## 5. Training & Validation Protocol

### A. Leakage-Safe Data Splitting

* **Never use random K-Fold splits.** Weather days are strongly autocorrelated; random splits leak adjacent days' weather into validation and artificially inflate accuracy.
* **Use Blocked Time-Series / Season-Grouped CV:** Hold out entire flying seasons or contiguous 2–4 month blocks for validation and testing (e.g., Train: 2019–2023, Val: 2024, Test: 2025).
* **Zero-Flight Handling:** Include non-flight days in **M1** to estimate recorded flight activity. Empty days can reflect participation or reporting gaps. Do not include zero-flight days in **M2, M3, or M4** (conditional on the day being flyable).

### B. Training Workflow

1. **Stage 1 Training (2,000+ Metadata Rows):**
   * Train **M1–M4** using `LightGBM` / `CatBoost` with early stopping on the validation season block.
   * For **M1**, apply **Isotonic or Platt probability calibration** on the validation set so predicted percentages match real-world hit rates.
   * For **M3** and **M4**, evaluate using **Pinball Loss** (quantile loss) rather than RMSE.
2. **Stage 2 Calibration (\~100 `.igc` Files):**
   * Parse `.igc` files locally (`aerofiles` or `igc-lib`) to extract daily `max_alt_msl` and 30–60s averaged thermal climb quantiles.
   * Match `.igc` days against the corresponding weather reanalysis profiles.
   * Fit **M5 (Ceiling Residual)** and **M6 (Climb Rate)** using **Leave-One-Day-Out Cross-Validation (LODOCV)** to maximize your small sample size without overfitting.
   * Apply shrinkage per site cluster: if a specific Santa Barbara launch has fewer than 10 matched `.igc` tracks, shrink the residual offset toward zero (falling back to the raw physics model's PBL/LCL and $W^*$).

---

## 6. Evaluation Metrics & Guardrails

* **M1 (Quality Tier):** Macro F1-score, ROC-AUC, and Brier Score (measures probability calibration).
* **M2 (Flight Type):** Confusion matrix and Macro F1-score (watch for class imbalance favoring straight flights).
* **M3 & M4 (Distance & Launch Window):** Pinball loss and **empirical coverage** (e.g., \~85% of actual top flights should fall below the $p_{85}$ prediction).
* **M5 & M6 (IGC Calibrators):** Mean Absolute Error (MAE) compared directly against the *uncalibrated* weather physics baseline (PBL/LCL and $W^*$). Only deploy the calibration if it beats the baseline in LODOCV.
* **Caveat Display in UI:** Always label M5 and M6 outputs with a note indicating they are *calibrated to the actual number of matched personal track days* (accounting for your wing class and local style).
