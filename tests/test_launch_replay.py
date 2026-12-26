import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from wn3pg.launch_replay import ANCHOR, cell, proxies, score


class LaunchReplayTests(unittest.TestCase):
    def test_grid(self):
        self.assertEqual(cell(34.494033, -119.70265), ANCHOR)
        self.assertNotEqual(cell(34.64, -119.31), ANCHOR)

    def test_f01_index_and_cutoff(self):
        day = date(2026, 12, 6)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for k, v in (
                ("HGT", [900] * 48),
                ("SHTFL", [100] * 48),
                ("HPBL", list(range(1, 49))),
            ):
                path = folder / f"20261206-{k}.json"
                row = {"modified": "2026-12-06T16:00:00Z", "points": {"226,462": v}}
                path.write_text(json.dumps(row))
            self.assertEqual(proxies(folder, day, ANCHOR, 0)[0], 911)
            self.assertEqual(proxies(folder, date(2026, 12, 7), ANCHOR, 1)[0], 935)
            self.assertIsNone(proxies(folder, day, (225, 462), 0))
            row["modified"] = "2026-12-06T16:00:01Z"
            path.write_text(json.dumps(row))
            self.assertIsNone(proxies(folder, day, ANCHOR, 0))

    def test_only_prior_years_score(self):
        rows = [
            {"year": y, "launch": (1000, 1), "height_m": 1200}
            for y in [2023] * 10 + [2024] * 3
        ]
        report = score(rows, "height_m", "launch")
        self.assertEqual(report["test_days"], 3)
        self.assertEqual(report["raw"], 200)
        self.assertEqual(report["corrected"], 0)
