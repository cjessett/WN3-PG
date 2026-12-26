import unittest
from datetime import date
from wn3pg.record_features import features, matched


class RecordFeatures(unittest.TestCase):
    def test_local_and_corridor(self):
        x = [0.] * 39
        x[23], x[30], x[17], x[21] = 2, -3, -4, 1
        x[15], x[19] = 3, 1
        c = dict(worst_speed_850_11=1, worst_speed_850_15=4,
                 member_spread_850_11=2, member_spread_850_15=1,
                 min_solar_sum=11000000)
        r = features(x, c, c)
        self.assertAlmostEqual(r["drift_925"], 2.923, places=3)
        self.assertLess(r["eastward_925"], 0)
        self.assertEqual(r["cross_850"], 4)
        self.assertEqual(r["speed_growth_850"], -2)
        self.assertEqual(r["west_worst_speed"], 4)
        self.assertEqual(r["east_solar_mj"], 11)
        x[23] = float("nan")
        with self.assertRaises(ValueError):
            features(x, c, c)

    def test_matched_controls(self):
        def row(day, km, wind, rank=90, lead=0):
            return dict(day=date.fromisoformat(day), lead=lead, rank=rank,
                        km=km, weather={"wind": wind})
        rows = [row("2025-12-30", {"triangle": 120}, 2),
                row("2026-01-02", {"triangle": 80}, 4, 80),
                row("2026-01-03", {"free": 50}, 15),
                row("2026-01-04", {"triangle": 70}, 10, lead=3),
                row("2025-05-01", {"triangle": 60}, 10),
                row("2026-01-05", {"triangle": 150}, 25, 79)]
        r = matched(rows, "triangle", 120)
        self.assertEqual((r["total"], r["excellent"], r["matched"]), (2, 1, 1))
        self.assertEqual(r["stats"]["wind"], [2, 4, -2, 0])
        self.assertFalse(matched(rows[:1], "triangle", 120)["stats"])
