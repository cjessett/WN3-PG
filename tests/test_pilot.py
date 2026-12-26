import unittest
from wn3pg.pilot import errors, summarize, CASE
from tests.test_history import fixture, NOW, DAY
from wn3pg.history import extract


class PilotTests(unittest.TestCase):
    def test_match(self):
        data = extract(fixture(), fixture(True), DAY, 0, NOW)
        r = errors(data, CASE, 0)
        self.assertGreaterEqual(r["vector_850_mps"], abs(r["wind_850_mps"]))
        with self.assertRaises(ValueError):
            errors(data, CASE, 1)

    def test_paired_only(self):
        rows = {
            (d, 0): {"x": v} for d, v in [("a", -3), ("b", 1), ("c", 8), (CASE, 10)]
        }
        rows["a", 1] = rows["b", 1] = {"x": 4}
        self.assertEqual(
            summarize(rows, ("a", "b", "c"), (0, 1))[0]["x"], {"mean": -1, "mae": 2}
        )
        self.assertEqual(summarize(rows), {})
