import gzip
import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from wn3pg.hrrr import FEATURES, iter_weather


def site():
    """June 1st, with local 11 AM at 18 UTC."""
    rows = {"surface": [], "profile": []}

    def add(hour, variable, value, unit, pressure=None):
        surface = pressure is None
        rows["surface" if surface else "profile"].append({
            "point_id": "santa_barbara", "source": "hrrr_sfc_anl" if surface else "hrrr_prs_anl",
            "valid_utc": f"2025-06-01T{hour + 7}:00:00Z", "level_value": pressure,
            "variable": variable, "value": value, "unit": unit, "quality": "ok",
        })

    for hour in range(8, 16):
        add(hour, "terrain", 900, "m")
        add(hour, "boundary_layer_depth", (hour - 8) * 100, "m")
        add(hour, "sensible_heat_flux", 100 if hour == 12 else -5, "W/m2")
        add(hour, "shortwave_radiation", 500 if hour > 8 else 0, "W/m2")
    for level, z, temp, u, v in ((850, 1500, 10, 0, 2), (700, 3000, 1, 3, 6)):
        add(11, "geopotential_height", z, "m", level)
        add(11, "temperature", temp, "degC", level)
        add(11, "wind_u", u, "m/s", level)
        add(11, "wind_v", v, "m/s", level)
    return rows


class WeatherTests(unittest.TestCase):
    def read_days(self, data):
        with TemporaryDirectory() as directory:
            year = Path(directory) / "2025"
            year.mkdir()
            with gzip.open(year / "06.json.gz", "wt") as file:
                json.dump(data, file)
            return list(iter_weather(directory))

    def daily(self, rows):
        return self.read_days({"2025-06-01": {"santa_barbara": rows}})[0]

    def test_daily_summaries(self):
        r = self.daily(site())
        self.assertEqual(set(r), {"date", *FEATURES})
        json.dumps(r, allow_nan=False)
        self.assertEqual(r["ceiling_m"], 1600)
        self.assertEqual(r["pbl_growth_m"], 300)
        self.assertAlmostEqual(r["solar_mj_m2"], 11.7)
        # The positive flux coincides with 400 m of depth, not peak 700 m.
        self.assertAlmostEqual(r["wstar_mps"], 1.07, delta=0.01)
        self.assertAlmostEqual(r["lapse_850_700_c_km"], 6)
        self.assertAlmostEqual(r["shear_850_700_mps_km"], 5 / 1.5)
        self.assertEqual(r["wind_850_mps"], 2)
        self.assertAlmostEqual(r["along_850_mps"], -2 * math.sin(math.radians(13)))
        self.assertAlmostEqual(r["cross_850_mps"], 2 * math.cos(math.radians(13)))

    def test_independent_missing_fields(self):
        rows = site()
        for row in rows["surface"]:
            if row["variable"] == "sensible_heat_flux":
                row["quality"] = "fill"
            if row["variable"] == "shortwave_radiation" and "T18" in row["valid_utc"]:
                row["value"] = None
        rows["profile"][-1]["quality"] = "missing_component"
        r = self.daily(rows)
        for name in ("wstar_mps", "solar_mj_m2", "wind_700_mps", "shear_850_700_mps_km"):
            self.assertIsNone(r[name])
        self.assertEqual(r["ceiling_m"], 1600)
        self.assertEqual(r["lapse_850_700_c_km"], 6)

    def test_below_terrain_and_no_heating(self):
        rows = site()
        rows["profile"][0]["value"] = 850
        for row in rows["surface"]:
            if row["variable"] == "sensible_heat_flux":
                row["value"] = -10
        r = self.daily(rows)
        self.assertEqual(r["wstar_mps"], 0)
        self.assertIsNone(r["wind_850_mps"])
        self.assertIsNone(r["lapse_850_700_c_km"])
        self.assertIsNotNone(r["wind_700_mps"])

    def test_missing_site_preserves_date_and_order(self):
        a, b = self.read_days({"2025-06-02": {}, "2025-06-01": {"ojai": site()}})
        self.assertLess(a["date"], b["date"])
        self.assertTrue(all(a[k] is None for k in FEATURES))

    def test_mismatched_local_day_and_duplicate_rejected(self):
        rows = site()
        rows["surface"][0]["valid_utc"] = "2025-06-01T05:00:00Z"
        with self.assertRaises(ValueError):
            self.daily(rows)
        rows = site()
        rows["profile"].append(rows["profile"][0])
        with self.assertRaises(ValueError):
            self.daily(rows)
