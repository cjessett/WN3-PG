import json
import unittest
from tests.test_history import DAY, NOW, fixture
from wn3pg import corridor as c, history


def grid(air):
    ds = fixture(air)
    lons = [240.25, 240.5, 240.75] if air else [240.3, 240.4, 240.5, 240.6, 240.7]
    return ds.isel(lon=[0] * len(lons)).assign_coords(lon=lons)


class CorridorTests(unittest.TestCase):
    def test_unique_cells(self):
        s, a = grid(False), grid(True)
        geometry = c.additional(s, "surface"), c.additional(a, "air")
        self.assertEqual(geometry, ([240.4, 240.5, 240.6, 240.7], [240.5, 240.75]))
        a.u_component_of_wind.values[:] = 1
        a.u_component_of_wind.values[:, :, :, 2, :, 0] = 12
        s.temperature_2m_mean.values[:, :, :, 4] += 3
        sb = history.extract(s, a, DAY, 0, NOW)
        # The cloud stores must never supply the SB values again.
        a.temperature.values[:, :, :, 0, ...] = float("nan")
        s.temperature_2m_mean.values[:, :, :, 0] = float("nan")
        r = c.extract(s, a, DAY, 0, NOW, sb, geometry)
        json.dumps(r, allow_nan=False)
        f = r["features"]
        self.assertEqual(f["joint_light_fraction"], 63 / 64)
        self.assertEqual(f["ojai_minus_sb_temp"], 3)
        self.assertAlmostEqual(f["min_lapse_11"], 6)
        sb["offset_days"] = 7
        with self.assertRaises(ValueError):
            c.extract(s, a, DAY, 0, NOW, sb, geometry)

    def test_bad_grid(self):
        with self.assertRaises(ValueError):
            c.additional(fixture(True), "air")
