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


if __name__=='__main__':
    check(datetime.now(timezone.utc),reader())
