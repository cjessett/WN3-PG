import unittest
from unittest.mock import patch
from tests.test_history import fixture, DAY, NOW
from wn3pg import history, lower


class LowerTest(unittest.TestCase):
    def test_pair(self):
        air = fixture(True).assign_coords(level=[925, 850])
        row = lower.sample(air, DAY, NOW)
        self.assertEqual(len(row["fields"]["temperature"][0]), 64)
        self.assertAlmostEqual(row["diagnostics"]["lapse_925_850_k_km"][0], 6)
        air.temperature.values[..., 1, :] = 291
        row = lower.sample(air, DAY, NOW)
        self.assertEqual(row["diagnostics"]["warmer_aloft_fraction"], [1, 1])

    def test_reader(self):
        with patch.dict("os.environ", CLOUD_RUN_JOB="wn3pg-lower"), patch.object(
            lower.cloud_cache, "refresh_source"
        ) as reader:
            self.assertIs(history._refresh(), reader.return_value)
