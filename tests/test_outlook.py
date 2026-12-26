import unittest
import numpy as np
from wn3pg.outlook import outlook


class OutlookTests(unittest.TestCase):
    def test_estimates(self):
        m = dict()
        m["0_triangle100"] = np.zeros((15,39))
        m["0_triangle100_ref"] = np.arange(100)
        m["0_launch"] = np.arange(600,675,5)
        m["0_type"] = np.ones(15)
        def predict():
            return outlook(m,0,{"triangle100":np.zeros(39)},{"triangle100":89.5})
        self.assertEqual(predict(),dict(triangle100=90,launch=[605,665],route="triangle"))
        m["0_type"][4:] = -1
        m["0_launch"][4:] = -1
        self.assertEqual(predict(),dict(triangle100=90,launch=None,route="mixed"))
