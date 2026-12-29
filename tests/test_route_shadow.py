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

    def test_live_leads_and_fallback(self):
        for lead,expected in [(0,91),(1,77),(2,44)]:
            row=dict(offset=lead,target='2027-01-02',model='base',public={'triangle100':60,'free100':37},
                     cutoff='2099-01-02T19:00:00+00:00',
                     short=dict(fields=dict(hybrid=44,hrrrLaunch=635)),
                     route_trial=dict(model=trial.DIGEST,scores=dict(route_30=dict(pct=91),
                         plain_30=dict(pct=77),control=dict(pct=44))))
            trial.serve(None,{'release':{'route_guard':{str(lead):{'blocked':True}}}},row)
            self.assertEqual(display(row)['hybrid'],44)
            trial.serve(None,{'release':{}},row)
            self.assertEqual(display(row)['hybrid'],expected)
            self.assertEqual(display(row)['hrrrLaunch'],635)
            self.assertEqual(row['route_trial']['scores']['control']['pct'],44)

    def test_latched_rollback(self):
        def sample(n):
            return dict(days=n,review=True,scores=dict(control=dict(ap=.5),
                        route_30=dict(ap=.45),plain_30=dict(ap=.51)))
        guard=trial.review({},{'0':sample(30),'1':sample(30)})
        self.assertFalse(guard['0']['blocked'])
        self.assertEqual(guard,trial.review(guard,{'0':sample(30)}))
        guard=trial.review(guard,{'0':sample(35),'1':sample(35)})
        self.assertTrue(guard['0']['blocked'])
        self.assertFalse(guard['1']['blocked'])
        self.assertEqual(guard,trial.review(guard,{}))

    def test_older_worker(self):
        from wn3pg.outlook import publish
        import json
        init=datetime(2027,1,2,12,tzinfo=UTC)
        days={'2027-01-02':{'hybrid':91},'2027-01-03':{'hybrid':77,'hrrrLaunch':635}}
        with patch('pathlib.Path.read_text',return_value='key'),patch('requests.post') as post:
            from unittest.mock import Mock
            ok=Mock(status_code=200)
            ok.json.return_value={'init':int(init.timestamp()*1000)}
            post.side_effect=[Mock(status_code=422),ok]
            publish(init,days)
            sent=json.loads(post.call_args.kwargs['data'])['days']
            self.assertEqual(sent['2027-01-03'],{'hrrrLaunch':635})
            self.assertEqual(sent['2027-01-02'],days['2027-01-02'])
