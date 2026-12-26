import unittest
import numpy as np
from wn3pg.wind_upgrade import (favor, signals, expected_hits, rerank, live_score,
                                average_precision, knn)


class UpgradeTests(unittest.TestCase):
    def test_directions(self):
        for u,v in ((6,0),(-6,0),(0,10),(6,8)):
            self.assertAlmostEqual(favor(u*.44704,v*.44704),.5)
        self.assertLess(favor(0,-2),favor(0,2))
        self.assertGreater(favor(2,0),favor(3,0))

    def test_cancellation_and_persistence(self):
        u = np.zeros((3,64))
        u[:,::2] = 5
        u[:,1::2] = -5
        s = signals(u,np.zeros_like(u),np.zeros((6,3,64)))
        self.assertEqual(list(s),[1,0,0,1,0,0,1])
        u[0,:] = 0
        self.assertEqual(signals(u,np.zeros_like(u),np.zeros((6,3,64)))[4],1)
        with self.assertRaises(ValueError):
            signals(u[:,:1],u,u)

    def test_gate(self):
        x = np.array([89,90,99])
        np.testing.assert_equal(live_score(x,np.array([1,0,1])),[89,90,100])
        np.testing.assert_equal(rerank(x,3),[89,93,102])

    def test_budget_and_metrics(self):
        x = np.array([4,4,2])
        self.assertEqual(expected_hits(x,np.array([120,0,100]),1),[.5,.5])
        self.assertEqual(average_precision(x,np.array([True,False,False])),.5)
        self.assertIsNone(average_precision(x,np.zeros(3,dtype=bool)))
        self.assertEqual(expected_hits(x,x,0),[0,0])

    def test_no_test_scaling(self):
        x = np.array([[1.,2],[2,3],[5,1],[2,2],[9,9]])
        def score():
            return knn(x,3,np.array([0,1,0]),np.array([1,3]),[2])[2][0]
        original = score()
        x[-1,0] = 10000
        self.assertEqual(original,score())
