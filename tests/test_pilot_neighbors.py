import unittest
import numpy as np
from wn3pg.casitas_probe import interpolate
from wn3pg.pilot_neighbors import progression


class PilotTests(unittest.TestCase):
    def test_terrain(self):
        for terrain,z in [(1100,[800,1050]),(600,[950,1150]),(600,[700,900])]:
            with self.assertRaises(ValueError):
                interpolate(terrain,z,[1,2],[0,0])
        self.assertLess(interpolate(650,[800,1050],[-2,-4],[0,0]),0)

    def test_route(self):
        u=np.zeros((10,6))
        v=u.copy()
        u[1:3,0]=-2
        v[3:6,0]=2
        u[7:9,3]=4
        x=progression(dict(u850=u,v850=v,pbl=np.full_like(u,800)))
        self.assertEqual(x['shift'],1)
        self.assertEqual(x['return_light'],.5)
        self.assertEqual(x['return_west'],4)
        self.assertEqual(x['duration'],.75)
