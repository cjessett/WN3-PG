from datetime import UTC,datetime,timedelta
import unittest
import numpy as np
from wn3pg import daily
from wn3pg.history import AIR,plan
from wn3pg.operations import assess
from tests.test_history import DAY

class Operations(unittest.TestCase):
    def test_cycles(self):
        paths=set()
        for h in (0,6,12,18):
            t=datetime(2026,12,6,h,tzinfo=UTC)
            now=t+timedelta(hours=4)
            self.assertEqual(daily.latest_cycle(now),t)
            paths.add(daily.cycle_path(t))
            for o in range(1 if h==18 else 0,8):
                init,_,leads,steps=plan(DAY+timedelta(days=o),o,now,prospective=True,cycle=h)
                self.assertEqual(init,t)
                self.assertEqual(leads[11],24*o+19-h)
                self.assertEqual(len(steps),2)
        self.assertEqual(len(paths),4)

    def test_direction(self):
        def layer(speed):
            return dict(leads=[6,12],fields={AIR[1]:np.full((2,1,64),speed),
                                              AIR[2]:np.zeros((2,1,64))})
        for x,y,expected in [(4,3,"E"),(-4,-2,"W"),(3,-3,None),(.4,.8,None)]:
            self.assertEqual(daily.direction(layer(x),layer(y),{11:7,12:8,15:11}),expected)

    def test_audit(self):
        r=dict(target=str(DAY),offset=0,init='2026-12-06T12:00:00Z',
               issued_utc='2026-12-06T16:00:00Z',cutoff='2026-12-06T19:00:00Z',
               public=dict(triangle100=96,free100=55,route='mixed',launch=[600,700]))
        y=dict(xc60=1,top_triangle=1,launch_p50_min=640,top_km=112)
        report=assess([r,dict(r,issued_utc=r["cutoff"])],{str(DAY):y})
        g=report["12Z/d0/direct"]
        self.assertEqual(g["scored"],1)
        self.assertEqual(g["correct_route"],1)
        self.assertEqual(g["launch_mae_minutes"],10)
        self.assertEqual(g["distance_mae_km"],50)

class Recovery(unittest.TestCase):
    def test_common_cycle(self):
        from unittest.mock import patch
        now=datetime(2026,12,29,0,40,tzinfo=UTC)
        latest=daily.latest_cycle(now)
        previous=latest-timedelta(hours=6)
        with patch.object(daily,'ready',side_effect=lambda ds,t:t in ds):
            self.assertEqual(daily.common_cycle([latest,previous],[previous],now),previous)
            self.assertEqual(daily.common_cycle([latest],[latest],now),latest)
            self.assertIsNone(daily.common_cycle([latest],[previous],now))
            stale=[latest-timedelta(hours=24)]
            self.assertIsNone(daily.common_cycle(stale,stale,now))
