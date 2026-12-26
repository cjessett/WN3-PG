import unittest
import numpy as np
from wn3pg.outcome_replay import adjustment, adjusted, loss, fit, metrics


class Outcomes(unittest.TestCase):
    def test_no_future_or_route_leakage(self):
        rows = {i:{("triangle","a"):50} for i in range(10)}
        rows[10] = {("triangle","a"):100,("free","a"):100}
        old = adjusted(rows)
        self.assertGreater(old[10]["triangle"],100)
        self.assertEqual(old[10]["free"],100)
        self.assertAlmostEqual(old[10]["triangle_exceptional"],1/3)
        rows[11] = {("triangle","a"):200}
        self.assertEqual(old, {k:v for k,v in adjusted(rows).items() if k<=10})
        self.assertEqual(adjustment(87,[]),87)

    def test_quantile_loss_and_finite_predictions(self):
        self.assertAlmostEqual(loss(np.array([10]),0,.9),9)
        self.assertAlmostEqual(loss(np.array([0]),10,.9),1)
        x = np.arange(100,dtype=float)[:,None]
        for q in (.5,.9,.95,None):
            pred = fit(x,x[:,0],x[:5],q)
            self.assertTrue(np.isfinite(pred).all())
            self.assertTrue((pred>=0).all())

    def test_tie_handling(self):
        result = metrics({"method":np.ones(3)},np.array([0,105,125]),1)["method"]
        np.testing.assert_allclose(result["hits"],[2/3,1/3])
