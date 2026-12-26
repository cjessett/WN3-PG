import json
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

from wn3pg.labels import iter_days, is_claim_final


def bucket(*flights, checked="2026-07-05T00:00Z"):
    return {
        "checked": int(datetime.fromisoformat(checked).timestamp() * 1000) if checked else None,
        "flights": list(flights),
    }


def flight(at, **kwargs):
    return dict({"at": at, "pilot": "test", "launch": "EJ Bowl", "km": 110,
                 "points": 60, "routeType": "FREE_FLIGHT"}, **kwargs)


class LabelsTest(unittest.TestCase):
    def read(self, history, recent=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "history-2026.json").write_text(json.dumps(history))
            if recent is not None:
                (root / "flights.json").write_text(json.dumps({"days": recent}))
            return list(iter_days(root))

    def test_unknown_and_in_progress_days_are_not_zeroes(self):
        rows = self.read({
            "2026-01-01": bucket(),  # Missing adjacent bucket
            "2026-01-03": bucket(checked=None),
            "2026-01-04": bucket(flight("2026-01-04T19:00Z", launch="Nuthouse")),
            "2026-01-05": bucket(checked="2026-01-06T07:59Z"),
            "2026-01-06": bucket(),
        })
        self.assertEqual(rows, [{
            "date": "2026-01-04", "flight_count": 0, "has_flight": 0, "xc60": 0,
            "triangle_km": None, "free_km": None,
            "triangle100": 0, "free100": 0, "triangle120": 0, "free120": 0, "top_km": None, "top_route": None,
            "top_triangle": None, "launch_minutes": [], "launch_p10_min": None, "launch_p50_min": None,
        }])

    def test_local_days_and_quantiles_across_utc_midnight(self):
        first, second = self.read({
            "2026-07-03": bucket(),
            "2026-07-01": bucket(flight("2026-07-01T17:00:30Z")),
            "2026-07-02": bucket(
                flight("2026-07-02T00:00:30Z", launch="VOR", km=100, points=120,
                       routeType="FREE_TRIANGLE"),
                flight("2026-07-02T18:00:00Z", launch="Skyport", points=0),
            ),
        })
        self.assertEqual(first["date"], "2026-07-01")
        self.assertEqual(first["flight_count"], 2)
        self.assertEqual(first["top_km"], 110)
        self.assertEqual(first["top_route"], "FREE_TRIANGLE")
        self.assertEqual(first["triangle100"], 1)
        self.assertEqual(first["free100"], 1)
        self.assertAlmostEqual(first["launch_p10_min"], 642.5)
        self.assertAlmostEqual(first["launch_p50_min"], 810.5)
        self.assertEqual(second["launch_p10_min"], 660)
        self.assertEqual(second["xc60"], 0)
        self.assertEqual(second["triangle100"], 0)

    def test_overlapping_snapshots_keep_latest_correction_and_missing_rows(self):
        link = "https://www.xcontest.org/world/en/flights/detail:test/1.01.2026/18:00"
        old = flight("2026-01-01T18:00Z", km=50, points=59, link=link)
        updated = dict(old, km=101, points=60, routeType="FAI_TRIANGLE",
                       link=link.replace("/world/", "/2026/world/"))
        other = flight("2026-01-01T19:00Z", km=30, points=30)
        row, = self.read(
            {"2026-01-01": bucket(old, other, checked="2026-01-02T12:00Z")},
            {"2026-01-01": bucket(updated), "2026-01-02": bucket()},
        )
        self.assertEqual(row["flight_count"], 2)
        self.assertEqual(row["xc60"], 1)
        self.assertEqual(row["triangle100"], 1)
        self.assertEqual(row["launch_p50_min"], 630)

    def test_late_launch_in_local_and_utc_buckets_counts_once(self):
        late = flight("2026-07-02T01:00:00Z")
        row, = self.read({"2026-07-01": bucket(late), "2026-07-02": bucket(late)})
        self.assertEqual(row["flight_count"], 1)
        self.assertEqual(row["launch_p50_min"], 1080)

    def test_both_triangle_scores_map_to_one_outcome(self):
        for route in ("FAI_TRIANGLE", "FREE_TRIANGLE", "OUT_AND_RETURN", "FREE_FLIGHT"):
            row, = self.read({"2026-01-01": bucket(flight("2026-01-01T18:00Z", routeType=route)),
                              "2026-01-02": bucket()})
            self.assertEqual(row["top_triangle"], int(route != "FREE_FLIGHT"))

    def test_bad_flights_cannot_create_false_zeroes(self):
        for bad in (flight("2026-01-01T19:00"), flight("2026-01-01T19:00Z", km=-1)):
            with self.assertRaises(ValueError):
                self.read({"2026-01-01": bucket(bad), "2026-01-02": bucket()})


    def test_late_claim_and_finalized_source_buckets(self):
        d, next_d = "2026-01-01", "2026-01-02"
        flight_row = flight("2026-01-02T01:00:00Z", routeType="FREE_TRIANGLE")
        now = datetime.fromisoformat("2026-01-18T12:00Z")
        day2 = {d: bucket(checked="2026-01-03T12:00Z"),
                next_d: bucket(checked="2026-01-03T12:00Z")}
        row, = self.read(day2)
        self.assertEqual(row["triangle100"], 0)
        self.assertFalse(is_claim_final(row,d,now))
        day8 = {d: day2[d], next_d: bucket(flight_row,checked="2026-01-09T12:00Z")}
        row, = self.read(day8)
        self.assertEqual(row["triangle100"], 1)
        self.assertFalse(is_claim_final(row,d,now))
        final = {d: dict(bucket(checked="2026-01-16T08:00Z"),version=2,claimFinalized=True),
                 next_d: dict(bucket(flight_row,checked="2026-01-17T08:00Z"),version=2,claimFinalized=True)}
        row, = self.read(final)
        self.assertTrue(is_claim_final(row,d,now))
        self.assertEqual(row["triangle100"], 1)
        # Failed/incomplete final reads leave ordinary checked stamps, never evidence.
        incomplete = {d: final[d], next_d: day8[next_d]}
        row, = self.read(incomplete)
        self.assertFalse(is_claim_final(row,d,now))
        # Authoritative correction replaces stale older duplicate instead of unioning it.
        corrected = {d: final[d], next_d: dict(bucket(checked="2026-01-17T08:00Z"),
                     version=2,claimFinalized=True)}
        row, = self.read(day8, corrected)
        self.assertTrue(is_claim_final(row,d,now))
        self.assertEqual(row["triangle100"], 0)
        self.assertEqual(row["flight_count"], 0)
