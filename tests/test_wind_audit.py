import unittest
from tests.test_history import DAY, NOW, fixture
from wn3pg.history import extract
from wn3pg.wind_audit import audit, speeds


class WindTests(unittest.TestCase):
    def test_equal_and_opposing(self):
        f = fixture(True)
        f.v_component_of_wind.values[:] = 0
        f.u_component_of_wind.values[..., 1, 32:] *= -1
        data = extract(fixture(), f, DAY, 0, NOW)
        native = data["native_pressure"]
        self.assertEqual(speeds(native, 7, 850), (4, 4))
        self.assertEqual(speeds(native, 7, 700), (0, 4))
        self.assertEqual(speeds(native, 6, 700), (0, 3))
        result = audit(data, DAY.isoformat(), 0)
        self.assertAlmostEqual(result[700][1], 4)
        native["fields"]["u_component_of_wind"][0][0][0] += 100
        with self.assertRaises(ValueError):
            audit(data, DAY.isoformat(), 0)

    def test_bad_member_count(self):
        data = extract(fixture(), fixture(True), DAY, 0, NOW)
        native = data["native_pressure"]
        native["fields"]["v_component_of_wind"] = [[[1], [1]], [[1], [1]]]
        with self.assertRaises(ValueError):
            speeds(native, 7, 700)
