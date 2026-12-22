import unittest
from tests.test_history import fixture, DAY, NOW
from wn3pg.history import extract
from wn3pg.ensemble import training_rows


class EnsembleTests(unittest.TestCase):
    def test_opposed_and_aligned(self):
        air = fixture(True)
        air.v_component_of_wind.values[:] = 0
        air.u_component_of_wind.values[..., 1, 32:] *= -1
        data = extract(fixture(), air, DAY, 0, NOW)
        rows = list(training_rows(data))
        self.assertEqual([r["hour"] for r in rows], [11, 12, 15])
        f = rows[0]["features"]
        self.assertEqual(f["850_speed_weighted_direction_agreement"], 1)
        self.assertEqual(f["700_speed_weighted_direction_agreement"], 0)
        self.assertEqual(f["700_cancellation_mps"], 4)
        self.assertEqual(f["700_speed_p90_mps"], 4)
        self.assertEqual(f["wind_700_mps"], 0)
        self.assertGreater(f["700_cross_ridge_std_mps"], 0)
        self.assertIsNone(rows[0]["available_utc"])

    def test_calm_is_distinct_from_disagreement(self):
        air = fixture(True)
        air.u_component_of_wind.values[:] = 0
        air.v_component_of_wind.values[:] = 0
        f = next(training_rows(extract(fixture(), air, DAY, 0, NOW)))["features"]
        self.assertIsNone(f["850_speed_weighted_direction_agreement"])
        self.assertEqual(f["850_mean_member_speed_mps"], 0)
