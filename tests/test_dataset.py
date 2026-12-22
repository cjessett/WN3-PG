import unittest

from wn3pg.dataset import prepare, predictors
from wn3pg.hrrr import FEATURES


class JoinTests(unittest.TestCase):
    def test_predictors_are_independent_of_targets(self):
        row = dict.fromkeys(FEATURES, 1)
        row["date"] = "2024-02-29"
        x = predictors(row)
        row.update(flight_count=30, top_km=145, triangle100=1, launch_minutes=[630],
                   max_alt_msl_m=2000, climb_p85_mps=3)
        self.assertEqual(predictors(row), x)
        self.assertEqual(len(x), len(FEATURES) + 3)

    def test_tracks_aggregate_without_public_reports_and_exclude_remote_sites(self):
        weather = [dict(dict.fromkeys(FEATURES, 1), date="2025-01-02")]
        track = dict(date="2025-01-02", launch_lat=34.49, launch_lon=-119.7,
                     max_alt_msl_m=1800, climb_p50_mps=1, climb_p85_mps=2)
        daily, personal, audit = prepare(weather, [], [
            track, dict(track, max_alt_msl_m=1900, climb_p50_mps=2),
            dict(track, launch_lat=35.1, launch_lon=-119.31, max_alt_msl_m=5000)])
        self.assertEqual(daily, [])
        self.assertEqual(audit["local_tracks"], 2)
        self.assertEqual(len(personal), 1)
        self.assertEqual(personal[0]["max_alt_msl_m"], 1900)
        self.assertEqual(personal[0]["climb_p50_mps"], 1.5)

    def test_radius_uses_nearest_site_and_includes_pine(self):
        from math import degrees
        from wn3pg.dataset import LAUNCHES

        lat, lon = LAUNCHES[2]  # northernmost anchor
        positions = [(34.64, -119.31), (lat + degrees(39.999 / 6371.0088), lon),
                     (lat + degrees(40.001 / 6371.0088), lon)]
        tracks = [dict(date="2025-01-01", launch_lat=y, launch_lon=x) for y, x in positions]
        _, _, audit = prepare([], [], tracks)
        self.assertEqual(audit["local_tracks"], 2)
        self.assertEqual(audit["radius_km"], 40)

    def test_incomplete_weather_and_duplicate_dates(self):
        weather = dict(dict.fromkeys(FEATURES, 1), date="2025-01-01", wind_700_mps=None)
        label = dict(date="2025-01-01", flight_count=1)
        self.assertFalse(prepare([weather], [label], [])[0])
        with self.assertRaises(ValueError):
            prepare([weather, weather], [], [])
