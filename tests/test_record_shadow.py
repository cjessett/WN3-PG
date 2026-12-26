import unittest
import numpy as np
from wn3pg.record_shadow import lift, screen, profile, assess, equal_budget, SOLAR


class Shadow(unittest.TestCase):
    def setUp(self):
        self.public = dict(triangle100=96, free100=80, route="free")
        self.est = {"11": dict(top_ft=5000), "15": dict(top_ft=4000)}

    def test_gate_and_privacy(self):
        self.assertTrue(screen(self.public, self.est)["flag"])
        self.assertNotIn("flag", self.public)
        for p in (dict(triangle100=98, free100=98, route="mixed"),
                  dict(triangle100=78, free100=79, route="free")):
            self.assertFalse(screen(p, self.est)["flag"])
        self.est["15"]["top_ft"] = 3900
        self.assertEqual(screen(self.public, self.est)["reasons"], ["late_top_below_4000"])

    def test_thermal(self):
        column = [(800, 290), (1500, 280), (3000, 272)]
        self.assertEqual(lift(290, 290, 700, column), (0., 0.))
        self.assertEqual(lift(290, 270, 0, column), (0., 0.))
        top, peak = lift(290, 270, 800, column)
        self.assertGreater(top, 5000)
        self.assertGreater(peak, 1.2)

    def test_profile(self):
        def layer(z, t):
            return dict(leads=[6,12], fields={k: np.broadcast_to(np.array(v)[None,:,None],
                        (2,len(v),64)) for k,v in (("temperature",t),
                        ("geopotential",np.array(z)*9.80665))})
        g = {h: {"temperature_2m_mean":290, "dewpoint_temperature_2m_mean":270,
                 SOLAR:800*3600} for h in (11,15)}
        args = (g, layer([1500,3000],[280,272]), layer([800],[290]))
        self.assertGreater(profile(*args,{11:7,15:11})["11"]["top_ft"],5000)
        with self.assertRaises(ValueError):
            profile(*args,{11:5,15:11})

    def test_private_verification(self):
        s = screen(self.public, self.est)
        row = dict(target="2027-01-01",init="2027-01-01T12:00:00Z",offset=0,
                   issued_utc="2027-01-01T16:00:00Z",cutoff="2027-01-01T19:00:00Z",
                   record_shadow=s)
        y = {row["target"]:dict(triangle120=1,free120=0,triangle_km=140,free_km=None)}
        g = assess([row,dict(row,issued_utc=row["cutoff"])],y)
        self.assertEqual(g["12Z/d0/triangle"]["near_hits"],1)
        self.assertEqual(g["12Z/d0/free"]["alerts"],0)
        self.assertEqual(equal_budget([(s,1),(dict(s,flag=False),0)]),.5)
