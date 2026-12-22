import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

from wn3pg.snapshots import capture, coverage, iter_as_of, main


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "private" / "wn3.sqlite3"
        self.path = Path(tmp.name) / "sample.json"
        self.point = {"time": "2026-03-07T17:00Z", "speed": 3}
        self.data = {
            "format": "ridgecast-wn3-v1",
            "mode": "surface",
            "init": "2026-03-07T12:00Z",
            "sites": {"sb": [self.point], "pine": [{"detail": "unrelated"}]},
        }

    def observe(self, when):
        self.path.write_text(json.dumps(self.data))
        with patch("wn3pg.snapshots._now", return_value=datetime.fromisoformat(when)):
            return capture(self.db, self.path)

    def rows(self, when):
        return list(iter_as_of(self.db, datetime.fromisoformat(when)))

    def test_first_observation_is_not_init_or_repeat_time(self):
        first = self.observe("2026-03-07T13:00:00.125Z")
        self.assertTrue(first["inserted"])
        self.assertFalse(self.db.stat().st_mode & 0o077)
        self.data["sites"].pop("pine")
        repeat = self.observe("2026-03-07T15:00Z")
        self.assertFalse(repeat["inserted"])
        self.assertEqual(first["retrieved_utc"], repeat["retrieved_utc"])
        self.assertEqual(self.rows("2026-03-07T13:00:00.124999Z"), [])
        (row,) = self.rows("2026-03-07T05:00:00.125-08:00")
        self.assertEqual(row["retrieved_utc"], "2026-03-07T13:00:00.125000Z")
        self.assertEqual(row["lead_hours"], 5)
        self.assertEqual(self.rows("2026-03-07T17:00Z"), [])

    def test_correction_cannot_leak_into_earlier_forecasts(self):
        self.observe("2026-03-07T13:00Z")
        self.point["speed"] = 9
        self.observe("2026-03-07T14:30Z")
        self.assertEqual(self.rows("2026-03-07T14:00Z")[0]["wind_10m_mps"], 3)
        self.assertEqual(self.rows("2026-03-07T15:00Z")[0]["wind_10m_mps"], 9)
        self.data["sites"]["sb"] = [{"time": "2026-03-07T20:00Z"}]
        self.observe("2026-03-07T16:00Z")
        self.assertEqual([r["lead_hours"] for r in self.rows("2026-03-07T16:00Z")], [8])

    def test_coverage_and_cli_separate_modes(self):
        self.observe("2026-03-07T13:00Z")
        self.data["mode"] = "profiles"
        self.observe("2026-03-07T14:00Z")
        out = io.StringIO()
        with redirect_stdout(out):
            main(["--db", str(self.db), "coverage", "2026-03-07T15:00Z"])
        expected = {"rows": 1, "runs": 1, "dates": ["2026-03-07"], "lead_hours": [5]}
        self.assertEqual(
            json.loads(out.getvalue())["modes"],
            {"surface": expected, "profiles": expected},
        )
        self.assertEqual(
            coverage(self.db, datetime.fromisoformat("2026-03-08T00:00Z"))["modes"], {}
        )

    def test_future_init_and_naive_cutoff_rejected(self):
        with self.assertRaises(ValueError):
            self.observe("2026-03-07T11:59Z")
        self.assertFalse(self.db.exists())
        with self.assertRaises(ValueError):
            self.rows("2026-03-07T15:00")
