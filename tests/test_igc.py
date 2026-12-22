import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

from wn3pg.igc import iter_tracks


def fix(seconds, altitude, validity="A"):
    hours, remainder = divmod(seconds % 86400, 3600)
    minutes, seconds = divmod(remainder, 60)
    clock = f"{hours:02}{minutes:02}{seconds:02}"
    return f"B{clock}3429642N11942159W{validity}02500{altitude:05}002"


class TrackTests(unittest.TestCase):
    def tracks(self, files):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "logs.zip"
            with ZipFile(path, "w") as archive:
                for name, lines in files.items():
                    archive.writestr(name, "\r\n".join(lines))
            rows = list(iter_tracks(path))
            json.dumps(rows, allow_nan=False)
            return rows

    def test_utc_midnight_and_local_launch_date(self):
        rows = self.tracks({
            "A.IGC": ["HFDTE061226", "HFSITSITE:EJ Bowl,US", "HFALG:GEO"]
            + [fix(86390 + t, 1000 + 2 * t) for t in range(31)],
            "B.igc": ["HFDTEDATE:071226,01"] + [fix(t, 200 - t) for t in range(61)],
            "readme.txt": [],
        })
        a, b = rows
        self.assertEqual(a["start_utc"], "2026-12-06T23:59:50+00:00")
        self.assertEqual(a["duration_s"], 30)
        self.assertEqual(a["date"], "2026-12-06")
        self.assertEqual(b["date"], a["date"])
        self.assertEqual(a["site_hint"], "EJ Bowl,US")
        self.assertEqual(a["gps_datum_hint"], "GEO")
        self.assertAlmostEqual(a["launch_lat"], 34.49403333)
        self.assertAlmostEqual(a["launch_lon"], -119.70265)
        self.assertEqual(a["max_alt_msl_m"], 1060)
        self.assertEqual(a["climb_p50_mps"], 2)
        self.assertEqual(b["max_alt_msl_m"], 200)
        self.assertIsNone(b["climb_p85_mps"])

    def test_quantiles_use_elapsed_time_not_number_of_fixes(self):
        lines = ["HFDTE010624"] + [fix(3600 + t, 1000 + t) for t in range(0, 31, 5)]
        lines += [fix(4000 + t, 900 + 3 * t) for t in range(0, 31, 2)]
        row, = self.tracks({"climbs.igc": lines})
        self.assertEqual(row["climb_window_count"], 2)
        self.assertEqual(row["climb_p50_mps"], 2)
        self.assertAlmostEqual(row["climb_p85_mps"], 2.7)
        self.assertEqual(row["date"], "2024-05-31")

    def test_invalid_fixes_spikes_and_gaps_break_windows(self):
        lines = ["HFDTE010624"] + [fix(t, 800 + t) for t in range(30)]
        lines += [fix(30, 5000, "V")] + [fix(t, 800 + t) for t in range(31, 60)]
        lines += [fix(60, 5000)] + [fix(t, 800 + t) for t in range(61, 90)]
        lines += [fix(t, 1000) for t in range(101, 132)]
        lines += [fix(131, 6000), fix(125, 5600), "Bbad"]
        row, = self.tracks({"gaps.igc": lines})
        self.assertEqual(row["max_alt_msl_m"], 1000)
        self.assertEqual(row["window_count"], 1)
        self.assertIsNone(row["climb_p50_mps"])
        self.assertEqual(row["invalid_fixes"], 4)
        self.assertEqual(row["gap_or_jump_count"], 3)

    def test_unusable_entries_warn_and_do_not_hide_subsequent_logs(self):
        points = [fix(t, 700) for t in range(31)]
        with self.assertWarns(UserWarning):
            rows = self.tracks({
                "undated.igc": points,
                "bad.igc": ["HFDTE311126"] + points,
                "empty.igc": ["HFDTE061226"] + [fix(t, 0) for t in range(31)],
                "ok.igc": ["HFDTE061226"] + points,
            })
        self.assertEqual([row["source_file"] for row in rows], ["ok.igc"])
