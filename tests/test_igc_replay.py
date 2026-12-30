from datetime import datetime, UTC
import unittest

from tests.test_thermal import sample
from wn3pg.igc_replay import summarize, windows


def block(hour,lon=-119.7,west=0,turn=True):
    t=int(hour*3600)
    return [(t+i,t+i+30,34.48,lon,west,turn) for i in range(0,300,30)]


class BehaviorTests(unittest.TestCase):
    def test_exposure(self):
        self.assertEqual(summarize([]),{})
        self.assertEqual(summarize(block(14)),{})
        self.assertEqual(summarize(block(14)+block(15,turn=False)),{'late':.5})
        self.assertEqual(summarize(block(10,turn=False)),{'early':0})
        self.assertEqual(summarize(block(10.5)),{})
        self.assertEqual(summarize(block(10)[:-1]),{})

    def test_west(self):
        self.assertEqual(summarize(block(15,-119.4,150)),{'west':18})
        self.assertEqual(summarize(block(15,-119.4,-150)),{})
        self.assertEqual(summarize(block(15,-119.7,150)),{})

    def test_time_and_gaps(self):
        start=datetime(2025,1,1,18,tzinfo=UTC)
        rows=list(windows([sample(t) for t in range(31)],start))
        self.assertEqual(rows[0][0],36000)
        self.assertTrue(rows[0][-1])
        self.assertEqual(list(windows([sample(t) for t in range(31) if not 5<t<15],start)),[])
