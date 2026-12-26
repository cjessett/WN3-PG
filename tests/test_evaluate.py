import json
import unittest
from datetime import date, timedelta

from wn3pg.evaluate import blocks, classification, evaluate, samples
from wn3pg.hrrr import FEATURES


def synthetic():
    for year in range(2021, 2026):
        for n in range(90):
            day = date(year, 1, 1) + timedelta(days=n)
            flies = n % 3 != 0
            yield dict(dict.fromkeys(FEATURES, float(n)), date=day.isoformat(),
                       has_flight=int(flies), xc60=int(flies and n > 60),
                       triangle100=int(flies and n > 85), top_triangle=n % 2 if flies else None,
                       top_km=25 + n if flies else None,
                       launch_minutes=([600, 720] if n % 2 else [660]) if flies else [])


class ModelTests(unittest.TestCase):
    def test_split_is_chronological_and_ignores_future_dates(self):
        groups = blocks(list(synthetic()), 2024)
        self.assertEqual([len(block) for block in groups], [90] * 4)
        for year, block in enumerate(groups, 2021):
            self.assertEqual({r["date"][:4] for r in block}, {str(year)})
        with self.assertRaises(ValueError):
            blocks(list(synthetic()), 2023)

    def test_conditional_eligibility_and_equal_day_weights(self):
        rows = list(synthetic())[:3]
        x, y, w = samples(rows, "launch_minutes")
        self.assertEqual(y.tolist(), [600, 720, 660])
        self.assertEqual(w.tolist(), [0.5, 0.5, 1])
        self.assertEqual(x[0].tolist(), x[1].tolist())
        self.assertEqual(samples(rows, "top_triangle")[1].tolist(), [1, 0])
        self.assertEqual(samples(rows, "has_flight")[1].tolist(), [0, 1, 1])

    def test_no_event_year(self):
        metrics = classification([0, 0], [0.2, 0.3])
        self.assertIsNone(metrics["auc"])
        self.assertIsNone(metrics["average_precision"])
        self.assertAlmostEqual(metrics["brier"], 0.065)

    def test_training_and_scoring(self):
        r = evaluate(list(synthetic()), years=[2024])["2024"]
        json.dumps(r, allow_nan=False)
        self.assertEqual(r["top_km"]["days"], 60)
        self.assertEqual(r["top_triangle"]["raw"]["n"], 60)
        self.assertEqual(r["launch_minutes"]["days"], 60)
        self.assertIn("p10", r["launch_minutes"])
        self.assertIn("p85", r["top_km"])
        self.assertIn("platt", r["xc60"])
        self.assertEqual(r["triangle100"]["raw"]["events"], 3)
