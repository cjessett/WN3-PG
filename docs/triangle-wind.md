# Santa Barbara triangle wind hypothesis

Run `python -m wn3pg.triangle_wind out DATA_DIR ARCHIVE_DIR` with the P3 archive inputs. This exploratory same-day replay uses 12Z forecasts, 2025–26 October–May dates and the P3 prior-year Excellent gate. It screens for recorded triangle distances irrespective of which route the site would display.

Use the wind **from** direction of the ensemble mean vector at 11 AM and 3 PM Pacific. Both samples must pass. The pilot's strict limits are under 10 mph for southerly flow and under 6 mph for W. Compare eight compass sectors. The broader southern definition adds SE and SW and was tried after inspecting the examples.

| Filter within Excellent | Dates | ≥100 km | ≥120 km | ≥130 km |
|---|---:|---:|---:|---:|
| All Excellent | 109 | 10 | 5 | 2 |
| 925 hPa S or W only | 13 | 2 | 1 | 0 |
| 925 hPa SE, S, SW or W | 35 | 6 | 5 | 2 |
| 850 hPa SE, S, SW or W | 8 | 0 | 0 | 0 |
| 850 hPa under 10 mph any direction | 83 | 10 | 5 | 2 |
| Highest 35 XC ranks | 35 | 7 | 3 | 1 |

At 925 hPa the broader rule caught 2/2 long triangle days in 2025 with 13 alerts and 3/3 in 2026 with 22 alerts. The matched rank budgets caught 1 and 2 respectively, averaging ties. December 6 had SE 4.1 mph then S 2.2 mph at 925 hPa. The broader screen missed four 100–119 km days. No reason to change the general rating.

The levels are pressure surfaces, not fixed altitudes or launch winds. Mean-vector cancellation can hide stronger members. Multiple definitions were inspected on these same dates. Test this frozen rule prospectively against rank alone, audit member agreement separately and preserve the original P4 baseline. No public flag or safety inference.

## Light easterly sensitivity

Adding E under 6 mph at 925 hPa, keeping all other sectors unchanged, increased alerts from 35 to 44. The nine additional dates included two more 100 km triangles (102.423 km on January 16, 2025 and 119.377 km on November 14, 2026). Both had light easterlies at 11 AM and a different direction by 3 PM. This does not establish the effect of sustained easterlies. Hits increased from 6 to 8 of 10 at 100 km. Both variants caught all five 120 km days and both 130 km days. Keep the narrower record screen for comparison and evaluate the broader rule separately for 100 km potential. No production changes.
