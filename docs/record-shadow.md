# P4 • Private lift screen and release decision

**Hold the public badge.** The code adds a shadow forecast to new private daily records. The public payload and Ridgecast remain unchanged. Existing records stay immutable. Deployment and observation of future outcomes are separate from the replay.

## Candidate sb-lift-1

At each lead pick the displayed route, breaking a rank tie with the existing route. Require Excellent, an unambiguous type and estimated Skyport usable lift reaching at least 5,000 ft MSL at 11 AM and 4,000 ft at 3 PM Pacific. These exploratory thresholds were chosen before running this screen. Both are point estimates. The screen cannot establish continuous lift.

Use the same surface, 925, 850 and 700 hPa temperatures and heights already read by the scoring job. No 700 hPa winds or new weather reads. Interpolate 64 members to each time and average the profiles. Starting at 2,900 ft, bound dry ascent by condensation and neutral buoyancy, ignoring levels below the starting altitude. Truncate at the highest sampled level. Apply Ridgecast's fixed 25% heat fraction and 1.2 m/s gross core crossing without display rounding. Store the modeled peak strength, top, and 850 minus 925 temperature difference. Coarse layers cannot establish marine inversion breakup time. No 925 hPa corridor coverage, direct early launch measurement or post-3 PM persistence is claimed.

## Development results

Run `python -m wn3pg.lift_replay out DATA_DIR ARCHIVE_DIR` with P3 inputs plus wn3-training.zip and lowair.zip. The 460 same-day targets include five ≥120 km days in each class. This milestone is a diagnostic, not the definition of a record. December 6 passed both the screen and the 95th-percentile rule.

| Route | Lift hits / alerts | 95th hits / alerts | Rank hits at lift budget |
|---|---:|---:|---:|
| Triangle | 1 / 17 | 3 / 13 | 4 / 17 |
| Free | 4 / 24 | 2 / 3 | 3 / 24 |

Only the selected type can trigger an alert here. P3 scored each type separately. The equal-budget benchmark ranks dates within selected type, calendar year and lead and shares tied ranks uniformly. This is retrospective. The small free-flight gain reversed at day 7. Do not pool repeated target dates from different leads as independent evidence.

## Private deployment and verification

From the existing Cloud Shell checkout, pull work/sb-baseline and run `bash scripts/update-cycles.sh`. This rebuilds the daily job, updates the existing scheduler and executes it. The next unpublished cycle writes record_shadow beside public, including version, support, reasons, route and comparison flag. The 12Z monitor scores dates 2–35 Pacific calendar days old and writes rolling reports to wn3pg/monitor/YYYY-MM-DD.json. Inspect record_version, record_missing and record_shadow. Older records initially count as missing. Do not sum overlapping daily reports. Never backdate shadow predictions.

The prospective near-record reference is frozen at 95% of the P1 archive best for each type (144.099 km triangle, 184.760 km free). Score each route's own maximum even when the other route scored higher. Only evaluate near-record outcomes after the reference archive cutoff. A changed benchmark requires a new version. Unverified one-way geometry remains a limitation.

## Proposed release gate fixed before prospective scoring

Keep the flag private by default. Review once per completed October–May season on unique targets at 12Z for each lead and type independently. Require at least two complete future seasons, ten near-record events per evaluated group, no missing forecasts or unresolved coverage, and at most five alerts per type per season. Require more near-record hits than equal-budget rank in both seasons and a positive lower bound on the paired 95% date-bootstrap precision difference. Audit late uploads and track classifications before release. Insufficient support, missing data or changed thresholds keep the badge off. The rolling monitor is for diagnostics only. Use archived predictions and settled outcomes for the full-season review.

Only after passing should a separate release add a public allowlisted flag for the selected route and display Record potential alongside Excellent with an archive-benchmark explanation. No automatic promotion, public schema change or live badge in this release.
