# How the Santa Barbara forecast works

[Model home](../readme.md) · [Operations](retraining-runbook.md) · [Weekly reports](https://github.com/cjessett/WN3-PG/blob/main/docs/notifications.md)

## Production models

The IDs follow the [original model plan](https://github.com/cjessett/WN3-PG/blob/561d5d51687d9f89b77d9386198b90019f8608eb/readme.md). D+0 means today in Santa Barbara, D+1 means tomorrow. The short-range models run on eligible 12 UTC forecasts. Later updates can carry an earlier estimate forward.

| ID | Ridgecast output | Architecture | Weather source |
|---|---|---|---|
| M1a | XC percentile and rating today | Route-weighted 30-neighbor HRRR model. Average its raw score with the stronger WN3 route score, then rank the blend. | HRRR + WN3 |
| M1b | XC percentile and rating tomorrow | Standard 30-neighbor HRRR model using scaled features. Same 50/50 blend and ranking procedure as M1a. | HRRR + WN3 |
| M1c | XC percentile and rating D+2 through D+7, plus short-range baseline | Two distance-weighted 15-neighbor models, one per route type. Use the higher route percentile. | WN3 |
| M2 | Recommended flight type and one-way direction | Compare the two WN3 route percentiles. Use weighted historical route preferences to break ties. Estimate east or west from wind. | WN3 |
| M4a | Earliest launch today and tomorrow | Separate gradient-boosted regression trees for each lead estimate the 10th percentile of recorded takeoffs. | HRRR |
| M4b | Earliest launch D+2 through D+7 or when HRRR is missing | Use the lower end of the historical takeoff range from similar days. Require at least five days with launch times. | WN3 |
| M5 | Top of usable lift in feet MSL | Estimate the atmospheric ceiling and find where the modeled thermal core weakens to 1.2 m/s. | WN3 and individual forecast models |
| M6 | Peak gross thermal strength in m/s | Estimate convective velocity from solar heating, temperature and available lift depth. | WN3 and individual forecast models |

**M3, potential XC distance, was retired.** Ridgecast displays an XC percentile and quality tier. The 100 km and 120 km thresholds remain validation measures.

M1 and M2 use k-nearest neighbors (KNN). The HRRR blend changes the displayed rating while WN3 determines flight type. The original same-day HRRR boosted-tree blend remains a fallback. M5 and M6 are physics calculations that refresh with the weather. Weekly flight-based training applies to the XC and launch models.

[WN3 scoring](../wn3pg/outlook.py) · [HRRR blends](../wn3pg/route_shadow.py) · [Launch and fallback](../wn3pg/short.py) · [Lift calculations](https://github.com/cjessett/ridgecast/tree/main/src) · [Weekly release rules](retraining-runbook.md)

## What the rating measures

A flight day counts as **XC60** if at least one eligible flight scored 60 XContest points or more. Points and kilometers are different measures. Separate checks look for triangle and one-way distances of at least 100 or 120 km. The archive captures recorded flights, so turnout and upload behavior affect the outcome.

The WN3 component uses separate weather features for triangle and one-way flying. For each, it finds the 15 nearest historical weather profiles using scaled distances. Closer matches receive more weight. The weighted share of XC60 days becomes a score. The model ranks that score against historical scores for the same lead, excluding each historical example from its own neighbor set when building the reference.

**Today and tomorrow** use the [deployed HRRR blends](../readme.md#deployed-santa-barbara-xc-ratings) when available. The HRRR component finds 30 similar days in the October–May archive spanning 2021–2026. Today’s distance calculation gives extra weight to lapse rates, light winds and conditions along the outbound and return legs. Tomorrow uses the standard scaled features. The current route features use 850 hPa upper winds. The separate 925 hPa analysis and 3,000 ft Casitas probe remain research inputs.

The job combines the higher raw WN3 score and the HRRR score in equal parts before converting the blend to a percentile. For example, WN3 route percentiles of 92 and 78 with a hybrid percentile of 84 give **Good**. Without the hybrid, 92 gives **Excellent**. Neither number is a probability of flying 100 km. The public fields `triangle100` and `free100` are route percentiles. The same names in flight labels are binary outcomes.

| Ridgecast rating | Displayed percentile |
|---|---|
| Poor | Below 50 |
| Marginal | 50–74 |
| Good | 75–89 |
| Excellent | 90 and above |

**Flight type** follows the higher WN3 route percentile. The preference among comparable XC60 days breaks ties when clear. The archive groups free triangles, FAI triangles and explicit out-and-returns together. Free flight represents one-way travel. A mixed result means the model lacks a clear preference. Wind-based direction is an estimate. The scoring label alone cannot verify the path flown.

**Earliest launch** uses a separate HRRR boosted tree for each short lead. It estimates the 10th percentile of recorded takeoff times, rounded to five minutes Pacific. Later leads and missing HRRR estimates use the lower end of the historical WN3 takeoff range. Each matched flight day contributes its median takeoff time. At least five reporting days are required. The range describes pilot behavior and may miss the onset of usable lift.

## Trace a forecast

1. [daily.py](../wn3pg/daily.py) looks for the latest eligible 00, 06, 12 or 18 UTC initialization. Both WeatherNext stores must be ready. If the requested cycle is incomplete, the job checks earlier cycles less than 23 hours old. The UTC initialization date plus the lead gives the target date. Weather samples use Pacific local hours.
2. Inputs include surface conditions at 08:00, 11:00 and 15:00, lower-air temperature, humidity and winds, plus larger-scale weather features. The 850–700 hPa temperature gradient remains available. The model excludes 700 hPa wind and wind shear involving that level.
3. D+2, D+4 and D+6 use direct historical libraries when present. Otherwise each uses its own forecast weather with the adjacent libraries. For example, D+2 uses D+2 weather in the D+1 and D+3 libraries and averages the two ranks. It never averages tomorrow's weather with the weather three days out.
4. The private archive retains forecasts as issued. The morning 12 UTC run stores rows under `wn3pg/daily/v2/YYYY-MM-DD/dN.json`. Other cycles add an hour folder such as `06Z/`. The same-day forecast stops updating at the 11 AM Pacific cutoff. A later cycle can carry forward an earlier estimate without creating another training example.
5. [outlook.py](../wn3pg/outlook.py) sends derived forecasts to the Ridgecast Worker. A publication marker records the target dates. The reporter checks both the served model identifier and the published target before confirming use.

## How a WN3 challenger earns a release

The frozen HRRR libraries remain controls. [Weekly learning](retraining-runbook.md#weekly-hrrr-learning) evaluates expanded libraries and boosted launch corrections independently. See [KNN rollback](retraining-runbook.md#roll-back-knn) for the short-range rules.

A **lead** is the number of days between the initialization date and target. The **incumbent** is the current model for that lead. A **challenger** is a fixed candidate evaluated alongside it. Both must predict the same target in time. Comparing a candidate with data it already trained on would overstate skill.

The Sunday build starts from the original model and adds eligible direct 12 UTC examples. A new build can include more flights while an older challenger continues gathering evidence. Training rows count date and lead pairs. Five direct forecasts for one day can therefore contribute five rows.

| Target age in Pacific calendar days | Use |
|---|---|
| 0–1 | Wait for uploads. |
| 2–15 | Checked outcomes can train a new build and score provisional comparisons. Corrections can change these numbers. |
| 16 or more | Require finalized archive checks for the target and adjacent source day. Missing confirmation blocks release. |

The archive can place a flight in either of two neighboring date buckets. Both require a day-15 recheck. For a January 1 target, January 1 and 2 must be checked on or after January 16 and 17 respectively. January 17 is the earliest eligible date, and the actual decision waits for a weekly run.

Only the 12 UTC cycle participates in automatic promotion. A winning challenger replaces the incumbent for its lead after replay checks. Other leads can stay unchanged. [Release criteria and rollback](retraining-runbook.md#wn3-challenger-release-criteria) describe the exact checks.

## Research index

Start with the question you want to answer. Historical reports describe the experiment at the time it ran. A retrospective weather analysis can help identify useful features, but cannot establish what a pilot could have known before launch.

| Question | Evidence |
|---|---|
| What was originally proposed? | [Original model plan](https://github.com/cjessett/WN3-PG/blob/561d5d51687d9f89b77d9386198b90019f8608eb/readme.md) and [task history](../TASKS.md) |
| What did local tracks and historical weather show? | [IGC ranking experiment](igc-replay.md), [IGC audit](V2.md), [baseline](baseline.md), [launch replay](launch-replay.md) |
| How was WeatherNext obtained and checked? | [Point history](wn3-history.md), [cloud pilot](cloud-pilot.md), [validation](wn3-validation.md) |
| Why this ranking model? | [Lower atmosphere](lower-replay.md), [model selection](daily-selection.md), [wind trial](wind-upgrade.md), [outcome trials](outcome-replay.md) |
| What about exceptional days? | [Record labels](record-labels.md), [replay](record-replay.md), [private experiment](record-shadow.md). No public record badge follows automatically from a high percentile. |
