# Weekly KNN updates

With AUTO_LEARN enabled, the Sunday job stages a fresh neighbor library using eligible flight outcomes. The daily job records a private forecast for the newest weekly build alongside the served forecast at 12Z. The weekly report compares those paired forecasts by lead across successive builds. Preliminary outcomes can change from age two days until final scoring at 16 days. Missing pairs stay out of the comparison.

The separate fixed challenger retains its own evidence across Sundays. Only the existing promotion checks can change production. The rotating comparison tests the update policy and never promotes a model directly.

## Historical check

Run `python -m wn3pg.weekly_replay out/rawday.json /path/to/ridgecast-data` with the private WN3 archive and Ridgecast data checkout (8534f90b6813d67949ef7ebfa2c5cb8937aef168). Compare a fixed 2024 library with weekly expansion on October through May dates in 2025 and 2026 through December 19. Keep the 2024 seasonal reference fixed. Use outcomes through Friday before the last Sunday preceding forecast initialization. Settled archive labels can include corrections unavailable at that time. This measures a historical policy, not the current production model.

| Lead | Days | Fixed XC60 average precision | Weekly | Failed checks |
|---|---:|---:|---:|---|
| D+0 | 460 | .5269 | .5594 | Triangle 100/120 km, route |
| D+1 | 459 | .4354 | .4941 | One-way 100/120 km |
| D+3 | 459 | .4069 | .4690 | One-way 100/120 km, route, launch |
| D+5 | 457 | .3895 | .4202 | One-way 100/120 km, route |
| D+7 | 455 | .2883 | .3453 | Triangle 120 km, route, launch |

Require 300 paired days, higher overall average precision and no annual drop greater than .01. For both routes at both thresholds require observed events, at least as many hits and no extra false alerts. Allow at most two percentage points of route accuracy loss and two minutes of extra launch error with no reduction in coverage. Same-day 100 km triangle hits rose from four to six but false alerts rose from nine to 19. No lead passed. D+2, D+4 and D+6 lacked direct replay groups.
