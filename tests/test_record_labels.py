import json
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from wn3pg.record_labels import benchmark, compare, issued_benchmark, report, snapshot


def flight(i, km, route="FREE_FLIGHT", launch="Skyport"):
    return dict(at="2026-01-02T01:00:00Z", pilot=str(i), km=km, points=0,
                routeType=route, launch=launch)


def bucket(day, rows):
    return dict(checked=datetime(2026, 1, day, 12, tzinfo=UTC).timestamp()*1000,
                flights=rows)


class Records(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        self.start = date(2026, 1, 1)
        rows = [flight(1, 150), flight(2, 125, "FAI_TRIANGLE"),
                flight(3, 130, "OUT_AND_RETURN"), flight(4, 110, "FREE_TRIANGLE"),
                flight(5, 190, launch="Nuthouse")]
        self.data = {"2026-01-01": bucket(2, []), "2026-01-02": bucket(3, rows),
                     "2026-01-03": bucket(4, [])}
        (self.path/"history-2026.json").write_text(json.dumps(self.data))

    def test_independent_maxima_and_pacific_coverage(self):
        daily, audit = snapshot(self.path)
        self.assertEqual(daily[self.start], {"triangle": 130, "free": 150})
        self.assertEqual(audit["outside_sb"], 1)
        self.assertEqual(audit["one_way_geometry_unverified"], 1)
        self.assertEqual(daily[date(2026, 1, 2)], {})
        self.assertNotIn(date(2026, 1, 3), daily)
        counts = report(self.path)["seasons"]["2026"]
        self.assertEqual(counts["triangle"]["km130"], 1)
        self.assertEqual(counts["free"]["km140"], 1)

    def test_late_correction(self):
        recent = {"days": {"2026-01-02": bucket(6, [flight(1, 170)])}}
        (self.path/"flights.json").write_text(json.dumps(recent))
        daily, audit = snapshot(self.path)
        self.assertEqual(audit["duplicates"], 1)
        self.assertEqual(daily[self.start]["free"], 170)
        row = issued_benchmark(daily, date(2026, 1, 5), self.path,
                               datetime(2026, 1, 4, 13, tzinfo=UTC), self.start)
        self.assertEqual(row["free"]["prior_km"], 150)
        self.assertEqual(row["missing_prior_days"], 2)
        self.assertFalse(row["covered"])
        self.assertIsNone(row["free"]["exceeds"])

    def test_ties_threshold_and_future(self):
        target = date(2026, 1, 2)
        daily = {self.start: {"free": 100}, target: {"free": 110},
                 date(2026, 1, 3): {"free": 200}}
        row = benchmark(daily, target, available=daily, start=self.start)
        self.assertTrue(row["free"]["exceeds"])
        self.assertIsNone(row["triangle"]["near_or_above"])
        self.assertFalse(compare(100, 100)["exceeds"])
        self.assertTrue(compare(95, 100)["near_or_above"])
        self.assertFalse(compare(94.999, 100)["near_or_above"])
        self.assertIsNone(compare(200, None)["exceeds"])

    def test_unknown_route_and_naive_time(self):
        with self.assertRaises(ValueError):
            snapshot(self.path, datetime(2026, 1, 2))
        self.data["2026-01-02"]["flights"].append(flight(6, 190, "UNKNOWN"))
        (self.path/"history-2026.json").write_text(json.dumps(self.data))
        with self.assertRaises(ValueError):
            snapshot(self.path)
