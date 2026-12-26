"""Exploratory pilot wind rules for same-day Excellent forecasts."""
import argparse
import json
from math import atan2, degrees, hypot, radians, sin, cos
from pathlib import Path
from zipfile import ZipFile
from .record_labels import snapshot
from .record_shadow import equal_budget
from .record_replay import predict, local_vector


def wind(u, v):
    speed = hypot(u, v)/.44704
    direction = (degrees(atan2(-u, -v))+360)%360
    sector = "N NE E SE S SW W NW".split()[int((direction+22.5)//45)%8]
    return speed, sector if speed else "calm"


def winds(x):
    ridge = radians(103)
    def upper(i):
        along, cross = x[i:i+2]
        return wind(along*sin(ridge)-cross*cos(ridge), along*cos(ridge)+cross*sin(ridge))
    return {"925": [wind(*x[i:i+2]) for i in (23,30)],
            "850": [upper(i) for i in (16,20)]}


def passes(pair, mode):
    def ok(speed, sector):
        if mode == "light":
            return speed < 10
        if mode == "west_cap":
            return speed < (6 if sector == "W" else 10)
        if mode == "southerly_or_EW" and sector == "E":
            return speed < 6
        if mode in ("southerly_or_W", "southerly_or_EW"):
            return (sector in ("SE","S","SW") and speed < 10) or (sector == "W" and speed < 6)
        if mode == "southerly":
            return sector in ("SE","S","SW") and speed < 10
        if mode == "S_or_W":
            return (sector == "S" and speed < 10) or (sector == "W" and speed < 6)
        if mode == "S":
            return sector == "S" and speed < 10
        raise ValueError(mode)
    return all(ok(*item) for item in pair)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("out", "data", "archives"):
        parser.add_argument(k, type=Path)
    args = parser.parse_args()
    daily, _ = snapshot(args.data)
    group = json.loads((args.out/"rawday.json").read_text())["0"]
    vectors = {r[0]["date"]:local_vector(r) for r in group}
    with ZipFile(args.archives/"corridor.zip") as east, ZipFile(args.archives/"west.zip") as west:
        rows = predict(group, "0", daily, {"corridor":east,"west":west})
    excellent = [r for r in rows if r["rank"] >= 80]
    for r in excellent:
        r["wind"] = winds(vectors[str(r["day"])])
        if r["km"].get("triangle",0) >= 100:
            print(r["day"], r["rank"], r["km"]["triangle"],
                  *[f"{s:.1f}{d}" for pair in r["wind"].values() for s,d in pair])
    for y in (2025, 2026, None):
        sample = [r for r in excellent if y is None or r["day"].year == y]
        for rule in ("southerly_or_W", "southerly_or_EW"):
            alerts = [dict(rank=r["rank"], flag=passes(r["wind"]["925"],rule))
                      for r in sample]
            for threshold in (100,120,130):
                items = [(a, r["km"].get("triangle",0) >= threshold) for a,r in zip(alerts,sample)]
                print(rule,y,threshold,len(items),sum(a["flag"] for a,_ in items),
                      sum(a["flag"] and hit for a,hit in items),equal_budget(items))
    for level in ("925","850","both"):
        for mode in ("all","light","west_cap","southerly","southerly_or_W","southerly_or_EW","S_or_W","S"):
            selected = [r for r in excellent if mode == "all" or all(
                passes(pair,mode) for k,pair in r["wind"].items() if level in (k,"both"))]
            print(level,mode,len(selected),*[sum(r["km"].get("triangle",0)>=t
                  for r in selected) for t in (100,120,130)])


if __name__ == "__main__":
    main()
