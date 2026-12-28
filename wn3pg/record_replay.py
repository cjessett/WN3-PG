"""Development replay only. No writes to production or model artifacts."""
import argparse
import json
from datetime import date, timedelta
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from .outlook import enrich, nearest, outlook
from .record_features import features
from .record_labels import ROUTES, snapshot, compare

FIELDS = {
    "triangle": ("drift_925", "cross_850", "speed_growth_850", "west_solar_mj"),
    "free": ("drift_925", "lapse_11", "warming_08_11", "solar_15_mj", "west_solar_mj"),
}


def local_vector(row):
    _, x, _, low, _ = row
    return x[:18] + [x[21]] + x[23:26] + [x[29]] + low


def fold(group, n, *, direct=False):
    """Recompute seasonal 500 hPa anomalies using training dates only."""
    phase = np.array([date.fromisoformat(r[0]["date"]).timetuple().tm_yday-1
                      for r in group]) * (2*np.pi/365.2425)
    basis = np.column_stack([np.ones(len(group)), np.sin(phase), np.cos(phase)])
    keys = sorted(group[0][2])
    syn = np.array([[r[2][k] for k in keys] for r in group], dtype=float)
    for j, key in enumerate(keys):
        if key.startswith("z500_"):
            syn[:, j] -= basis @ np.linalg.lstsq(basis[:n], syn[:n, j], rcond=None)[0]
    x = np.array([r[1] if direct else local_vector(r) for r in group])
    return {"triangle100": x, "free100": np.column_stack([x[:, :23], syn, x[:, 23:]])}


def estimate(x, y, point):
    ix, w = nearest(x, point)
    return float(np.average(y[ix], weights=w))


def predict(group, lead, daily, archives):
    days = [date.fromisoformat(r[0]["date"]) for r in group]
    if days != sorted(set(days)):
        raise ValueError("Require ordered unique dates")
    weather = []
    for day, row in zip(days, group):
        if day not in daily or max(daily[day].values(), default=None) != row[0]["top_km"]:
            raise ValueError(f"Outcome mismatch {day}")
        parts = []
        for name, archive in archives.items():
            data = json.loads(archive.read(f"{day}-d{lead}.json"))
            if (data["date"] != str(day) or data["offset_days"] != int(lead)
                    or data["init_utc"] != f"{day-timedelta(days=int(lead))}T12:00:00Z"
                    or data["format"] != f"wn3pg-{name}-v1"):
                raise ValueError("Mismatched forecast")
            parts.append(data["features"])
        weather.append(features(local_vector(row), *parts))
    out = []
    for year in (2025, 2026):
        # Purge days near the boundary whose outcomes may still be pending.
        cutoff = date(year, 1, 1)-timedelta(days=int(lead)+2)
        n = sum(d < cutoff for d in days)
        xs = fold(group, n)
        model = {lead: np.array([r[0]["xc60"] for r in group[:n]])}
        model.update({lead+"_"+k: x[:n] for k, x in xs.items()})
        enrich(model, {lead: group[:n]})
        libraries = {}
        for route, keys in FIELDS.items():
            x = np.array([[w[k] for k in keys] for w in weather])
            seen = [i for i in range(n) if route in daily[days[i]]]
            if len(seen) < 15:
                raise ValueError("Insufficient historical route coverage")
            libraries[route] = x, seen, np.array([daily[days[i]][route] for i in seen])
        for i, d in enumerate(days):
            if d.year != year:
                continue
            scores = {k: estimate(x[:n], model[lead], x[i]) for k, x in xs.items()}
            ranks = outlook(model, lead, {k: x[i] for k, x in xs.items()}, scores)
            row = dict(day=d, public=ranks, rank=max(ranks[k] for k in xs), km=daily[d])
            for route, (x, seen, y) in libraries.items():
                row[route] = estimate(x[seen], y, x[i])
            out.append(row)
    return out


def select(rows, route, threshold):
    """Top K is a retrospective ranking experiment, not a live threshold."""
    base, candidate = set(), set()
    for year in sorted({r["day"].year for r in rows}):
        eligible = [r for r in rows if r["day"].year == year and r["rank"] >= 80]
        alerts = [r["day"] for r in eligible if r["rank"] >= threshold]
        base.update(alerts)
        ordered = sorted(eligible, key=lambda r: (-r[route], -r["rank"], r["day"]))
        candidate.update(r["day"] for r in ordered[:len(alerts)])
    return base, candidate


def evaluate(rows, route, threshold, positives):
    base, candidate = select(rows, route, threshold)
    eligible = {r["day"] for r in rows if r["rank"] >= 80}
    observed = {r["day"] for r in rows if r["km"]}
    def metrics(alerts):
        hits = len(alerts & positives)
        seasons = {}
        for day in sorted(alerts | positives):
            season = str(day.year + int(day.month >= 10))
            counts = seasons.setdefault(season, dict(events=0, hits=0, false_alerts=0))
            counts["events"] += int(day in positives)
            counts["hits"] += int(day in alerts and day in positives)
            counts["false_alerts"] += int(day in alerts and day not in positives)
        return dict(seasons=seasons, hits=hits, false_alerts=len(alerts)-hits,
                    flight_day_alerts=len(alerts & observed),
                    precision=hits/len(alerts) if alerts else None,
                    recall=hits/len(positives) if positives else None)
    # Paired date bootstrap conditional on fixed alert sets.
    delta = [int(d in candidate)-int(d in base) for d in sorted(positives)]
    interval = None
    if delta:
        draws = np.random.default_rng(42).choice(delta, size=(4000, len(delta)))
        interval = np.quantile(draws.mean(axis=1), [.025, .975]).tolist()
    return dict(events=len(positives), outside_gate=len(positives-eligible), alerts=len(base),
                rank=metrics(base), weather=metrics(candidate), recall_delta_interval=interval)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("out", "data", "archives"):
        parser.add_argument(key, type=Path)
    args = parser.parse_args()
    daily, _ = snapshot(args.data)
    groups = json.loads((args.out/"rawday.json").read_text())
    result = {}
    warnings = {}
    with ZipFile(args.archives/"corridor.zip") as east, ZipFile(args.archives/"west.zip") as west:
        for lead, group in groups.items():
            rows = predict(group, lead, daily, {"corridor": east, "west": west})
            result[lead] = {}
            for route in ROUTES:
                best = 0
                near = set()
                for day, km in sorted(daily.items()):
                    if route in km:
                        if compare(km[route], best)["near_or_above"]:
                            near.add(day)
                        best = max(best, km[route])
                for limit in (100, 120, 130, "near"):
                    positives = {r["day"] for r in rows if
                                 (r["day"] in near if limit == "near" else
                                  r["km"].get(route, 0) >= limit)}
                    key = route+str(limit)
                    for t in (95, 98, 99):
                        for name, alerts in zip(("rank", "weather"), select(rows, route, t)):
                            first = warnings.setdefault((key, t, name), {})
                            for d in positives:
                                first[d] = max(first.get(d, -1), int(lead) if d in alerts else -1)
                    result[lead][key] = {
                        t: evaluate(rows, route, t, positives) for t in (95, 98, 99)}
    result["earliest_days"] = {
        f"{key}_{t}_{name}": {str(h): list(first.values()).count(h)
                               for h in sorted(set(first.values()))}
        for (key, t, name), first in warnings.items()}
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
