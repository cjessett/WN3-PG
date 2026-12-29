import unittest
from datetime import datetime,UTC,timedelta
from unittest.mock import patch
import numpy as np

from wn3pg import route_shadow as trial
from wn3pg.daily import display
from wn3pg.route_knn import analogs,weights
from wn3pg.validate_route import fit


class TrialTests(unittest.TestCase):
    def test_analog_distance(self):
        self.assertEqual(weights(['route_x','enh_x','ridge_lapse'],'route').tolist(),[3,0,3])
        self.assertEqual(analogs(np.array([[0],[0],[1]]),np.array([0,1,1]),np.array([0]),np.ones(1),[3])[3],.5)
        with self.assertRaises(ValueError):
            analogs(np.array([[0]]),np.ones(1),np.ones(1),np.ones(1),[30])

    def test_cutoff(self):
        m=fit({'a':{'k':2},'b':{'k':4},'c':{'k':100}},
              {'a':{'xc60':0},'b':{'xc60':1},'c':{}},'c')
        self.assertEqual(m['mu'][0],3)
        self.assertEqual(m['last'],'b')

    def test_private_only_and_timing(self):
        init=datetime(2027,1,2,12,tzinfo=UTC)
        row=dict(init=init.isoformat(),target='2027-01-02',offset=0,
                 public={'triangle100':87,'free100':83},short={'fields':{'hybrid':92}},
                 cutoff=(init+timedelta(hours=7)).isoformat(),scores={'triangle100':.3,'free100':.4})
        cache=dict(weather={row['target']:{}},library=(init,{'0_last':'2026-12-12'}))
        trial.record(None,cache,row)
        self.assertNotIn('route_trial',row)
        cache['library']=(init-timedelta(hours=1),cache['library'][1])
        with patch.object(trial,'datetime',wraps=datetime) as clock,patch.object(trial,'score',return_value={}):
            clock.now.return_value=init+timedelta(hours=6)
            trial.record(None,cache,row)
            self.assertNotIn('route_trial',row)
            clock.now.return_value=init+timedelta(hours=4)
            trial.record(None,cache,row)
        self.assertEqual(row['route_trial']['scores']['control']['pct'],92)
        self.assertNotIn('route_trial',display(row))

    def test_weekly(self):
        start=datetime(2027,1,1,0,tzinfo=UTC)
        init=start+timedelta(hours=12)
        scores={k:{'pct':91} for k in trial.NAMES}
        target='2027-01-01'
        row=dict(init=init.isoformat(),offset=0,target=target,cutoff=(init+timedelta(hours=7)).isoformat(),
                 route_trial=dict(model=trial.DIGEST,scores=scores,issued=(init+timedelta(hours=4)).isoformat()))
        labels={target:dict(xc60=1,triangle100=1,triangle120=0)}
        with patch.object(trial,'library',return_value=(start,{})),patch.object(trial,'published',return_value=[target]):
            def run():
                return trial.weekly(None,[row],labels,start+timedelta(days=2))['0']
            self.assertEqual(run()['days'],0)
            with patch.object(trial,'is_claim_final',return_value=True):
                r=run()
                self.assertEqual((r['days'],r['available'],r['eligible']),(1,1,2))
                self.assertFalse(r['review'])
                self.assertEqual(r['scores']['route_30']['triangle100'],1)

    def test_underground(self):
        from wn3pg.route_levels import above_ground
        a=np.ones((48,7))
        fields=dict(UGRD=a,VGRD=a,TMP=a*275,PRES=a*93000)
        fields['PRES'][0,:2]=[92000,92500]
        ok=above_ground(fields)
        self.assertFalse(ok[0,:2].any())
        self.assertTrue(ok[0,2:].all())
