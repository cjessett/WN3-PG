"""Fail the scheduled check before the 30-hour XC feed expires."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from notify import reader


def check(now,get):
    if 6 <= now.astimezone(ZoneInfo('America/Los_Angeles')).month <= 9:
        return
    cycle=now.replace(hour=now.hour//6*6,minute=0,second=0,microsecond=0)
    for i in range(4):
        init=cycle-timedelta(hours=6*i)
        if now-init>=timedelta(hours=21):
            break
        root=f'daily/v2/{init.date()}/'+('' if init.hour==12 else f'{init.hour:02d}Z/')
        days=get(root+'published.json')
        if isinstance(days,list) and any(
            str((init+timedelta(days=d)).date()) in days for d in range(8)
        ):
            print(f'XC publication confirmed for {init:%Y-%m-%d %HZ}')
            return
    raise SystemExit('No completed XC publication in 21 hours. Check wn3pg-daily Cloud Run logs. '
                     'For invalid_grant see the Ridgecast automation README, then rerun both publishers.')


def check_shadow(now, get):
    """Check the completed 12 UTC cycle once per scheduled evening window."""
    from urllib.error import HTTPError
    import math
    import os

    now = now.astimezone(timezone.utc)
    if not 18 <= now.hour < 21:
        if os.getenv("GITHUB_EVENT_NAME") != "workflow_dispatch":
            return
        if now.hour < 18:
            now -= timedelta(days=1)
    if 6 <= now.month <= 9:
        return
    init = now.replace(hour=12, minute=0, second=0, microsecond=0)
    problems = []
    versions = set()
    for lead in (0, 1):
        target = init.date() + timedelta(days=lead)
        if 6 <= target.month <= 9:
            continue
        name = f"{init.date()}-d{lead}.json"
        try:
            row = get("m23/v1/forecasts/" + name)
        except HTTPError as exc:
            if exc.code != 403:
                raise
            raise SystemExit("M23 check denied. Verify the m23 forecast reader grant.") from None
        if row is None:
            problems.append(name + " missing")
            continue
        try:
            issued = datetime.fromisoformat(row["issued"])
            cutoff = datetime.fromisoformat(row["cutoff"])
            scores = [row["scores"][key] for key in ("triangle100", "free100")]
            valid = (
                row["lead"] == lead and row["target"] == str(target)
                and datetime.fromisoformat(row["init"]) == init
                and init <= issued < cutoff <= init + timedelta(hours=6)
                and isinstance(row["version"], str) and bool(row["version"])
                and all(type(v) in (int, float) and math.isfinite(v) and 0 <= v <= 1
                        for v in scores)
            )
        except (ValueError, TypeError, KeyError, OverflowError):
            valid = False
        if valid:
            versions.add(row["version"])
        else:
            problems.append(name + " invalid")
    if len(versions) > 1:
        problems.append("model versions differ")
    if problems:
        raise SystemExit("M23 verification failed for " + ", ".join(problems)
                         + ". Check wn3pg-m23-shadow Cloud Run logs.")
    print(f"M23 forecast files verified for {init.date()} 12 UTC")


if __name__ == "__main__":
    now = datetime.now(timezone.utc)
    get = reader()
    check(now, get)
    check_shadow(now, get)
