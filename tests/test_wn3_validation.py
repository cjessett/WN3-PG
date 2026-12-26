import unittest
import numpy as np
from tests.test_history import fixture, DAY, NOW
from wn3pg.history import extract
from wn3pg.wn3_validation import block, features, samples


class ValidationTests(unittest.TestCase):
    def test_timeline(self):
        data = extract(fixture(), fixture(True), DAY, 0, NOW)
        x = features(data, DAY, 0)
        self.assertEqual(x["member"][-3:], x["calendar"])
        self.assertEqual(x["vector"][-3:], x["calendar"])
        data["rows"][0]["lead_hours"] += 1
        with self.assertRaises(ValueError):
            features(data, DAY, 0)

    def test_split(self):
        self.assertIsNone(block("2025-12-25"))
        self.assertEqual(block("2026-01-01"), 3)
        self.assertEqual(block("2025-03-01"), 2)
        self.assertIsNone(block("2025-02-28"))

    def test_launch_weights(self):
        x = {"calendar": [0, 1, 1]}
        rows = [({"has_flight": 1, "launch_minutes": [620, 700]}, x),
                ({"has_flight": 0}, x)]
        _, y, w = samples(rows, "calendar", "launch_minutes")
        np.testing.assert_equal(w, [0.5, 0.5])
        np.testing.assert_equal(y, [620, 700])
