import unittest
from wn3pg.triangle_wind import wind, winds, passes


class WindTests(unittest.TestCase):
    def test_from(self):
        self.assertEqual(wind(0, 2)[1], "S")
        self.assertEqual(wind(2, 0)[1], "W")
        self.assertEqual(wind(-2, 2)[1], "SE")
        self.assertEqual(wind(0, 0)[1], "calm")
        x = [0.]*39
        x[16] = 1
        self.assertEqual(winds(x)["850"][0][1], "W")

    def test_strict_limits(self):
        rule = "southerly_or_W"
        self.assertTrue(passes([(9.99,"SE"),(5.99,"W")],rule))
        self.assertFalse(passes([(10,"SW"),(5.99,"W")],rule))
        self.assertFalse(passes([(2,"S"),(6,"W")],rule))
        self.assertFalse(passes([(1,"N"),(1,"S")],rule))

    def test_easterly_variant(self):
        rule = "southerly_or_EW"
        pair = [(5.99, "E"), (9, "SE")]
        self.assertTrue(passes(pair, rule))
        self.assertFalse(passes(pair, "southerly_or_W"))
        for item in [(6, "E"), (1, "NE"), (6, "W"), (10, "S")]:
            self.assertFalse(passes([pair[0], item], rule))
