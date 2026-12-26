"""Private experimental screen. Nothing here belongs in the public payload."""
from datetime import datetime
from itertools import groupby
from math import isfinite

import numpy as np

# Frozen P1 archive bests for prospective comparison only.
REFERENCE = {"triangle": 144.099, "free": 184.760}
VERSION = "sb-lift-1"
SITE = 2900 * .3048
SOLAR = "surface_solar_radiation_downwards_1hr_mean"


def lift(temp, dew, solar, column):
    """Skyport dry parcel and simplified core proxy. Return unrounded estimates."""
    if not 150 < temp < 360 or not 0 <= solar <= 1600 or not isfinite(dew):
        raise ValueError("Invalid surface")
    cap = max(0., 125*(temp-dew))
    last = None
    depth = 0.
    for z, t in column:
        h = z-SITE-2
        if h <= 8:
            continue
        excess = temp-t-.0098*h
        if excess <= 0:
            if last:
                h0, e0 = last
                depth = min(cap, h0+(h-h0)*e0/(e0-excess))
            break
        depth = min(h, cap)
        if h >= cap:
            break
        last = (h, excess)
    density = 101325*(1-2.25577e-5*SITE)**5.25588/(287.05*temp)
    scale = (9.81*.25*solar*depth/(density*1004*temp))**(1/3)

    def speed(r):
        return scale*3*r**(1/3)*(1-1.1*r)/(1+.36+.36**2)

    lo, hi = 1/4.4, 1/1.1
    peak = speed(lo)
    if peak <= 1.2:
        return 0., peak
    for _ in range(24):
        mid = (lo+hi)/2
        if speed(mid) > 1.2:
            lo = mid
        else:
            hi = mid
    return (SITE+2+depth*lo)/.3048, peak


def profile(ground, native, low, leads):
    result = {}
    for hour in (11, 15):
        a, b = native["leads"]
        w = (leads[hour]-a)/(b-a)
        if not 0 <= w <= 1:
            raise ValueError("Unbracketed time")

        def mean(layer, field, level):
            x = np.asarray(layer["fields"][field])[:, level, :]
            if x.shape != (2, 64) or not np.isfinite(x).all():
                raise ValueError("Incomplete pressure ensemble")
            return float(((1-w)*x[0]+w*x[1]).mean())

        column = [(mean(layer, "geopotential", i)/9.80665,
                   mean(layer, "temperature", i))
                  for layer, i in ((low, 0), (native, 0), (native, 1))]
        if not column[0][0] < column[1][0] < column[2][0]:
            raise ValueError("Invalid heights")
        g = ground[hour]
        top, peak = lift(g["temperature_2m_mean"], g["dewpoint_temperature_2m_mean"],
                         g[SOLAR]/3600, column)
        result[str(hour)] = dict(top_ft=top, peak_mps=peak,
                                 inversion_925_850_k=column[1][1]-column[0][1])
    return result


def screen(public, estimates):
    t, f = public["triangle100"], public["free100"]
    route = ("triangle" if t > f else "free" if f > t else public["route"])
    rank = max(t, f)
    early, late = estimates["11"], estimates["15"]
    reasons = []
    if rank < 80:
        reasons.append("below_excellent")
    if route not in ("triangle", "free"):
        reasons.append("ambiguous_type")
    if early["top_ft"] < 5000:
        reasons.append("early_top_below_5000")
    if late["top_ft"] < 4000:
        reasons.append("late_top_below_4000")
    return dict(version=VERSION, route=route, rank=rank, estimates=estimates,
                flag=not reasons, reasons=reasons or ["excellent_and_both_lift_thresholds"],
                support_members=64, baseline95=rank >= 95)


def equal_budget(items):
    """Expected rank hits at the screen's alert budget, sharing ties uniformly."""
    remaining = sum(s["flag"] for s, _ in items)
    hits = 0.
    ordered = sorted(items, key=lambda pair: -pair[0]["rank"])
    for _, group in groupby(ordered, key=lambda pair: pair[0]["rank"]):
        events = [event for _, event in group]
        hits += sum(events)*min(remaining, len(events))/len(events)
        remaining -= min(remaining, len(events))
        if not remaining:
            break
    return hits


def assess(records, outcomes):
    """Score selected type against independent 120 km route outcomes."""
    groups, budgets, near_budgets = {}, {}, {}
    for r in records:
        s = r.get("record_shadow", {})
        if "issued_utc" in r:
            if datetime.fromisoformat(r["issued_utc"]) >= datetime.fromisoformat(r["cutoff"]):
                continue
        y = outcomes.get(r["target"])
        if s.get("version") != VERSION or not y:
            continue
        for route in ("triangle", "free"):
            label = route+"120"
            if label not in y:
                continue
            key = f'{r["init"][11:13]}Z/d{r["offset"]}/{route}'
            g = groups.setdefault(key, dict(days=0, events=0, alerts=0, hits=0,
                                            baseline_alerts=0, baseline_hits=0))
            g["days"] += 1
            g["events"] += int(y[label])
            if r["target"] > "2026-12-21" and route+"_km" in y:
                km = y[route+"_km"]
                near = km is not None and km >= .95*REFERENCE[route]
                if s["route"] == route:
                    near_budgets.setdefault((key, r["target"][:4]), []).append((s, near))
                g["near_events"] = g.get("near_events", 0)+int(near)
                g["near_hits"] = g.get("near_hits", 0)+int(near and s["route"] == route and s["flag"])
                g["near_baseline_hits"] = g.get("near_baseline_hits", 0)+int(
                    near and s["route"] == route and s["baseline95"])
            if s["route"] == route:
                budgets.setdefault((key, r["target"][:4]), []).append((s, y[label]))
                for field, prefix in (("flag", ""), ("baseline95", "baseline_")):
                    if s[field]:
                        g[prefix+"alerts"] += 1
                        g[prefix+"hits"] += int(y[label])
    for (key, _), items in budgets.items():
        g = groups[key]
        g["equal_budget_rank_hits"] = g.get("equal_budget_rank_hits", 0.) + equal_budget(items)
    for (key, _), items in near_budgets.items():
        g = groups[key]
        g["near_equal_budget_rank_hits"] = g.get("near_equal_budget_rank_hits", 0.) + equal_budget(items)
    return groups
