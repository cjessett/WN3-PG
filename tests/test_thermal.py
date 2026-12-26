import tempfile
import unittest
from math import cos, sin, tau
from pathlib import Path
from zipfile import ZipFile

from wn3pg.thermal import audit, iter_thermal_tracks


def sample(t, circle=True, pressure=True):
    angle = tau * t / 24
    lat = 29000 + round(20 * sin(angle) if circle else 4 * t)
    lon = 41000 + round(25 * cos(angle) if circle else 0)
    baro = 990 + t if pressure else 0
    return f"B1800{t:02}34{lat}N119{lon}WA{baro:05}{1000 + t:05}"


class ThermalTests(unittest.TestCase):
    def tracks(self, *logs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "logs.zip"
            with ZipFile(path, "w") as archive:
                for i, log in enumerate(logs):
                    archive.writestr(f"{i}.igc", "HFDTE010125\n" + "\n".join(log))
            return list(iter_thermal_tracks(path))

    def test_circling_vs_straight(self):
        rows = self.tracks(
            [sample(t) for t in range(31)], [sample(t, False, False) for t in range(31)]
        )
        self.assertEqual(rows[0]["local_climb_p85_mps"], 1)
        self.assertEqual(rows[0]["local_max_alt_msl_m"], 1030)
        self.assertEqual(rows[0]["pressure_minus_gps_m"], -10)
        self.assertIsNone(rows[1]["pressure_peak_m"])
        self.assertEqual(rows[1]["climb_p50_mps"], 1)
        self.assertIsNone(rows[1]["local_climb_p50_mps"])
        self.assertEqual(audit(rows)["tracks"], 2)
        self.assertEqual(audit(rows)["climb_p50_mps"]["tracks"], 1)

    def test_no_stationary_or_distant_peak(self):
        still = [sample(t)[:7] + sample(0)[7:24] + sample(t)[24:] for t in range(31)]
        far = [sample(0)] + [sample(t).replace("3429", "3439") for t in range(1, 32)]
        for row in self.tracks(still, far):
            self.assertIsNone(row["local_max_alt_msl_m"])
            self.assertEqual(row["local_climb_window_count"], 0)

    def test_gap_resets_window(self):
        log = [sample(t) for t in range(20)] + [sample(t, False) for t in range(28, 59)]
        (row,) = self.tracks(log)
        self.assertEqual(row["local_moving_window_count"], 1)
        self.assertEqual(row["local_climb_window_count"], 0)
