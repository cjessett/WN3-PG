from datetime import date
import unittest

import numpy as np

from wn3pg.record_replay import evaluate, fold, select


class Replay(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(day=date(y, 1, i), rank=r, triangle=w, km={"triangle": 80})
                     for y in (2025, 2026)
                     for i, (r, w) in enumerate(((96, 40), (80, 90), (79, 200)), 1)]

    def test_budget_and_gate(self):
        a, b = select(self.rows, "triangle", 95)
        self.assertEqual(a, {date(y, 1, 1) for y in (2025, 2026)})
        self.assertEqual(b, {date(y, 1, 2) for y in (2025, 2026)})
        self.assertEqual(select(self.rows, "triangle", 99), (set(), set()))

    def test_metrics(self):
        positives = {date(2025, 1, 2), date(2026, 1, 3)}
        r = evaluate(self.rows, "triangle", 95, positives)
        self.assertEqual(r["outside_gate"], 1)
        self.assertEqual(r["weather"]["recall"], .5)
        self.assertEqual(r["rank"]["false_alerts"], 2)
        self.assertIsNone(evaluate(self.rows, "triangle", 99, set())["rank"]["recall"])

    def test_transform_ignores_future(self):
        group = [[dict(date=f"2025-01-0{i}"), [0]*34, dict(z500_sb=i), [0]*16, {}]
                 for i in range(1, 6)]
        before = fold(group, 4)["free100"][:4]
        group[-1][2]["z500_sb"] = 90000
        np.testing.assert_allclose(before, fold(group, 4)["free100"][:4])
