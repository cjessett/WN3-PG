"""P2 retrospective matched comparisons. Never pass flight outcomes to features()."""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from .outlook import enrich, nearest, outlook
from .record_labels import snapshot


def features(x, east, west):
    """39-field daily.vectors triangle layout. No 700 hPa winds."""
    if np.shape(x) != (39,) or not np.isfinite(x).all():
        raise ValueError("Expected 39 finite local features")
    slope = np.radians(103)
    along = [x[i]*np.sin(slope) + x[i+1]*np.cos(slope) for i in (23, 30)]
    out = dict(warming_08_11=x[5]-x[0], solar_11_mj=x[7]/1e6,
               solar_15_mj=x[12]/1e6, lapse_11=x[27], lapse_15=x[34],
               inversion_drop=x[28]-x[35], sustained_lapse=x[38],
               shear_11=x[29], shear_15=x[36],
               drift_925=max(map(abs, along)), eastward_925=min(along),
               eastward_850=min(x[16], x[20]), cross_850=max(abs(x[17]), abs(x[21])),
               speed_growth_850=x[19]-x[15])
    for name, corridor in (("east", east), ("west", west)):
        for k in ("worst_speed", "member_spread"):
            out[name+"_"+k] = max(corridor[f"{k}_850_{h}"] for h in (11, 15))
        out[name+"_solar_mj"] = corridor["min_solar_sum"]/1e6
    if not np.isfinite(list(out.values())).all():
        raise ValueError("Nonfinite weather")
    return out


def matched(rows, route, threshold):
    """Match within lead, ±60 seasonal days and ±10 rank points, with replacement."""
    eligible = [r for r in rows if r["rank"] >= 80 and route in r["km"]]
    cases = [r for r in eligible if r["km"][route] >= threshold]
    controls = [r for r in eligible if r["km"][route] < threshold]
    pairs = []
    for case in cases:
        pool = []
        for other in controls:
            delta = abs(case["day"].timetuple().tm_yday-other["day"].timetuple().tm_yday)
            delta = min(delta, 366-delta)
            rank = abs(case["rank"]-other["rank"])
            if delta <= 60 and rank <= 10 and case["lead"] == other["lead"]:
                pool.append((delta/60+rank/10, other["day"], other))
        if pool:
            pairs.append((case, [p[2] for p in sorted(pool)[:3]]))
    stats = {}
    for k in (pairs[0][0]["weather"] if pairs else []):
        a = np.array([c["weather"][k] for c, _ in pairs])
        b = np.array([np.mean([r["weather"][k] for r in group]) for _, group in pairs])
        stats[k] = [round(float(z), 3) for z in (a.mean(), b.mean(), (a-b).mean())]
        stats[k].append(int((a > b).sum()))
    return dict(total=sum(r["km"].get(route, 0) >= threshold for r in rows),
                excellent=len(cases), matched=len(pairs),
                distinct_controls=len({r["day"] for _, group in pairs for r in group}),
                stats=stats)


def replay(group, model, lead, daily, east, west):
    labels = [r[0] for r in group]
    dates = [date.fromisoformat(r["date"]) for r in labels]
    if dates != sorted(set(dates)):
        raise ValueError("Unordered or duplicate targets")
    targets = ("triangle100", "free100")
    rows = []
    for year in (2025, 2026):
        n = sum(d.year < year for d in dates)
        ref = enrich({k: model[k][:n] for k in (lead, lead+"_triangle100", lead+"_free100")},
                     {lead: group[:n]})
        for i, day in enumerate(dates):
            if day.year != year:
                continue
            if day not in daily or max(daily[day].values(), default=None) != labels[i]["top_km"]:
                raise ValueError(f"Outcome mismatch {day}")
            xs = {t: model[lead+"_"+t][i] for t in targets}
            scores = {}
            for t in targets:
                ix, weights = nearest(ref[lead+"_"+t], xs[t])
                scores[t] = np.average(ref[lead][ix], weights=weights)
            ranks = outlook(ref, lead, xs, scores)
            corridors = []
            for archive, kind in ((east, "corridor"), (west, "west")):
                data = json.loads(archive.read(f"{day}-d{lead}.json"))
                if (data["date"] != str(day) or data["offset_days"] != int(lead)
                        or data["format"] != f"wn3pg-{kind}-v1"
                        or data["init_utc"] != f"{day-timedelta(days=int(lead))}T12:00:00Z"):
                    raise ValueError("Mismatched forecast")
                corridors.append(data["features"])
            rows.append(dict(day=day, lead=lead, rank=max(ranks[t] for t in targets),
                             km=daily[day], weather=features(xs["triangle100"], *corridors)))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("out", "data", "archives"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    groups = json.loads((args.out/"rawday.json").read_text())
    daily, _ = snapshot(args.data)
    result = {}
    with np.load(args.out/"rebuilt.npz") as bundle, ZipFile(args.archives/"corridor.zip") as east, \
            ZipFile(args.archives/"west.zip") as west:
        model = dict(bundle)
        for lead, group in groups.items():
            rows = replay(group, model, lead, daily, east, west)
            result[lead] = {f"{route}{km}": matched(rows, route, km)
                            for route in ("triangle", "free") for km in (100, 120, 130)}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
