import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from wn3pg.wn3 import iter_forecasts


class WeatherNextTests(unittest.TestCase):
    def read(self, *points, mode="profiles", init="2026-03-07T12:00:00Z"):
        data = {"format": "ridgecast-wn3-v1", "init": init, "mode": mode,
                "sites": {"sb": points, "pine": [{"time": "unrelated"}]}}
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.json"
            path.write_text(json.dumps(data))
            return list(iter_forecasts(path))

    def test_partial_days_across_spring_dst(self):
        a, b = self.read({"time": "2026-03-08T09:00-07:00", "speed": 2},
                         {"time": "2026-03-07T17:00Z", "speed": 0, "direction": 0})
        self.assertEqual([a["date"], b["date"]], ["2026-03-07", "2026-03-08"])
        self.assertEqual([a["hour"], b["hour"]], [9, 9])
        self.assertEqual([a["lead_hours"], b["lead_hours"]], [5, 28])
        self.assertEqual(b["valid_utc"], "2026-03-08T16:00:00Z")
        self.assertIsNone(a["retrieved_utc"])
        self.assertIsNone(a["profile"])
        self.assertIsNone(a["direction_deg"])
        self.assertEqual(a["wind_10m_mps"], 0)

    def test_fall_dst_surface(self):
        a, b = self.read({"time": "2026-10-31T16:00Z", "speed": None},
                         {"time": "2026-11-01T17:00Z", "speed": 3, "direction": 360},
                         mode="surface", init="2026-10-31T00:00Z")
        self.assertEqual(b["lead_hours"] - a["lead_hours"], 25)
        self.assertIsNone(a["wind_10m_mps"])
        self.assertEqual(b["direction_deg"], 360)
        self.assertIsNone(b["profile"])
        self.assertIsNone(b["solar_w_m2"])

    def test_units_and_profile_levels(self):
        point = dict(time="2026-03-07T20:00Z", temp=290, solar=500, dew=280,
                     low=[[500, 0, -2, 289]], humidity=[[850, .004]],
                     profile=[[z, 1, None, 276] for z in [100, 700, 1500, 3000, 4200, 5500]])
        row, = self.read(point)
        self.assertEqual(json.loads(json.dumps(row, allow_nan=False)), row)
        self.assertEqual(row["temp_k"], 290)
        self.assertEqual(row["solar_w_m2"], 500)
        self.assertIsNone(row["direct_w_m2"])
        self.assertEqual(row["profile"][2]["pressure_hpa"], 850)
        self.assertIsNone(row["profile"][2]["v_mps"])
        self.assertIsNone(row["low_profile"][0]["pressure_hpa"])
        self.assertEqual(row["humidity"]["850"], .004)

    def test_reject_invalid_or_duplicate_samples(self):
        for stamp in ("2026-03-07T17:00", "2026-03-07T16:00Z", "2026-03-06T17:00Z",
                      "2026-03-07T17:01Z", "2026-03-30T16:00Z"):
            with self.subTest(stamp=stamp), self.assertRaises(ValueError):
                self.read({"time": stamp})
        point = {"time": "2026-03-07T17:00Z"}
        with self.assertRaises(ValueError):
            self.read(point, point)
        with self.assertRaises(ValueError):
            self.read(dict(point, profile=[[1, 2, 3]]))
