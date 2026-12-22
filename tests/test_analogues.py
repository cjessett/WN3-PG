import unittest

import numpy as np

from tests.test_history import DAY, NOW, fixture
from wn3pg.analogues import neighbours, select_columns, standardize
from wn3pg.synoptic import LAT, LON, diagnostics, extract


class AnalogueTests(unittest.TestCase):
    def test_library_only(self):
        fit = np.array([True, True, False])
        x = np.array([[1.0], [3.0], [1.0]])
        z = standardize(x, fit)
        np.testing.assert_allclose(z[:, 0], [-1, 1, -1])
        scores, near = neighbours(z, fit, ~fit, np.array([1, 0, 0]), 1)
        self.assertEqual(scores[0], 1)
        self.assertEqual(near.tolist(), [[0]])

    def test_prune(self):
        y = np.array([0, 0, 1, 1])
        x = np.column_stack([y, -y, np.ones(4)])
        self.assertEqual(select_columns(standardize(x, np.ones(4, bool)), y), [0])

    def test_stencil(self):
        z = np.full((3, 5, 64), 5500 * 9.80665)
        u = np.zeros_like(z)
        t = np.broadcast_to(np.arange(5)[None, :, None], z.shape)
        f = diagnostics(z, u, t, t)
        self.assertAlmostEqual(f["z500_sb"], 5500)
        self.assertGreater(f["vorticity_per_s_sb"], 0)
        self.assertEqual(f["advection_k_h_sb"], 0)
        self.assertLess(diagnostics(z, u + 5, u, t)["advection_k_h_sb"], 0)

    def test_upper_only(self):
        a = (
            fixture(True)
            .isel(lat=[0] * 3, lon=[0] * 5, level=[0])
            .assign_coords(lat=LAT, lon=np.array(LON) % 360, level=[500])
        )
        data = extract(a, DAY, 0, NOW)
        self.assertEqual(len(data["features"]), 18)
        self.assertEqual(data["leads"], [6, 12])
        self.assertEqual(data["features"]["change_z500_sb"], 0)
