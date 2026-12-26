import json
import unittest

from wn3pg.calibration import evaluate_calibration


def sample():
    return [
        {
            "date": f"2026-01-{day:02d}",
            "ceiling_m": 1000 + day * 40,
            "max_alt_msl_m": 1150 + day * 40,
            "wstar_mps": day / 10,
            "climb_p50_mps": day / 10 + 0.5,
            "climb_p85_mps": day / 10 + 0.7,
        }
        for day in range(1, 13)
    ]


class CalibrationTests(unittest.TestCase):
    def test_known_bias_and_held_out_extremes(self):
        scores = evaluate_calibration(iter(sample()))
        json.dumps(scores, allow_nan=False)
        ceiling = scores["max_alt_msl_m"]
        self.assertEqual(ceiling["raw_mae"], 150)
        self.assertAlmostEqual(ceiling["calibrated_mae"], 0)
        self.assertTrue(ceiling["beats_both"])
        for name in ("climb_p50_mps", "climb_p85_mps"):
            # Only the held-out first and last days require clipping.
            self.assertAlmostEqual(scores[name]["calibrated_mae"], 0.2 / 12)
            self.assertTrue(scores[name]["beats_both"])

    def test_median_and_calibration_exclude_test_day(self):
        rows = sample()
        for i, row in enumerate(rows):
            row["wstar_mps"] = 1
            row["climb_p50_mps"] = 1 if i < 6 else 3
        score = evaluate_calibration(rows)["climb_p50_mps"]
        self.assertEqual(score["median_mae"], 2)
        self.assertAlmostEqual(score["calibrated_mae"], 12 / 11)
        self.assertFalse(score["beats_both"])

    def test_missing_values_and_small_samples(self):
        rows = sample()
        rows[0]["ceiling_m"] = None
        rows[1]["solar_mj_m2"] = 15
        rows[0]["climb_p85_mps"] = float("nan")
        rows[1]["wstar_mps"] = None
        scores = evaluate_calibration(rows)
        json.dumps(scores, allow_nan=False)
        self.assertEqual(scores["max_alt_msl_m"]["days"], 11)
        self.assertIsNotNone(scores["max_alt_msl_m"]["calibrated_mae"])
        self.assertEqual(scores["climb_p50_mps"]["days"], 11)
        self.assertEqual(scores["climb_p85_mps"]["skipped_days"], 2)
        self.assertIsNone(scores["climb_p85_mps"]["calibrated_mae"])
        self.assertIsNone(evaluate_calibration([])["max_alt_msl_m"]["beats_both"])

    def test_repeated_date_rejected(self):
        rows = sample()
        with self.assertRaisesRegex(ValueError, "one row per local date"):
            evaluate_calibration(rows + rows[:1])
