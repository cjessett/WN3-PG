import unittest
from datetime import datetime,timezone
from notify import events,summary

class Report(unittest.TestCase):
    def setUp(self):
        self.now=datetime(2026,12,27,16,tzinfo=timezone.utc)
        self.state=dict(run='weekly-2026-12-27',receipt=dict(count=1,decision='promote',promoted=[0]),
                        leads={'0':dict(active='private-id')})

    def test_publication(self):
        def check(get,seen=set()):
            return [(k,b) for k,b in events(self.state,self.now,get,seen) if k not in seen]
        self.assertEqual(len(check(lambda path:None)),1)
        def get(path):
            return ['2026-12-27'] if path.endswith('published.json') else dict(target='2026-12-27',served='private-id')
        updates=check(get)
        self.assertEqual(len(updates),2)
        self.assertNotIn('private-id',str(updates))
        self.assertFalse(check(get,dict(updates)))
        self.assertEqual(len(check(lambda p: ['2026-12-27'] if 'published' in p else {'served':'base'})),1)

    def test_overdue_and_pause(self):
        self.state.update(paused=True,run='biweekly-2026-12-20')
        self.assertEqual(len(list(events(self.state,self.now,lambda p:None,set()))),3)

    def test_regional(self):
        self.state['receipt']['regional']={'2':dict(training=33,ready=True,days=6,events=1,
            public=.5,raw=.5,regional=.4,hybrid=.6)}
        self.assertIn('| D+2 | 33 | Ready | 6 | 1 | 0.500 | 0.500 | 0.400 | 0.600 |',summary(self.state))

    def test_metrics(self):
        score=dict(hits=2,events=3,false_alerts=1)
        m=dict(days=12,triangle=score,free=score,route_accuracy=.8,launch_mae=None)
        g=dict(group=dict(covered=dict(base=m,candidate=m)))
        self.state['receipt']['comparisons']={'0':dict(groups=g,long_flights=g)}
        self.assertEqual(summary(self.state).count('2/3 (1)'),8)

        self.state['receipt'].update(latest_training_flight='2026-12-23',dates=['2026-12-24'])
        self.state['receipt']['comparisons']['0'].update(preliminary=g,latest_preliminary='2026-12-25')
        body=summary(self.state)
        for value in ('2026-12-23','2026-12-24','2026-12-25','| D+0 | 12 | 12 |','| Preliminary | 100 |'):
            self.assertIn(value,body)
        m['xc60_ap']=0.456
        self.state['receipt']['weekly_metrics']={'0':{'final':{'base':m,'weekly':m}}}
        self.assertIn('| D+0 | final | 12 | weekly | 0.456 |',summary(self.state))

class PublicationCheck(unittest.TestCase):
    def test_missing_late_and_recent(self):
        from check_publication import check
        now=datetime(2026,12,29,3,tzinfo=timezone.utc)
        with self.assertRaises(SystemExit):
            check(now,lambda path:['2026-12-28'] if '/06Z/' in path else None)
        check(now,lambda path:['2026-12-29'] if path=='daily/v2/2026-12-28/published.json' else None)
        check(now,lambda path:['2026-12-29'] if '/00Z/' in path else None)
        check(now.replace(month=7),lambda path:self.fail(path))

class RouteTest(unittest.TestCase):
    def test_route(self):
        m=dict(ap=.47,hits=2,alerts=4,triangle100=1,triangle120=0)
        t=dict(eligible=36,available=35,days=30,events=5,review=True,triangle100=1,triangle120=1,
               scores=dict(control=m,route_30=m,enhanced_30=m,plain_30=m))
        r=dict(count=0,decision='hold',promoted=[],route_trial={'0':t})
        body=summary(dict(run='weekly-2027-02-07',receipt=r,leads={}))
        self.assertIn('Route 30 | 0.470 | 2/4 | 1/1 | 0/1',body)
        self.assertIn('Minimum sample met for D+0',body)

class ShortReport(unittest.TestCase):
    def test_aggregate_and_confirmation(self):
        state=dict(run='weekly-2027-01-03',leads={},receipt=dict(count=0,decision='hold',
            hrrr=dict(knn0=dict(count=42,flight='2026-12-10',decision='promote',
            trial=dict(days=30,current=.4,challenger=.5)))),
            hrrr=dict(knn0=dict(active='private',active_at='2027-01-03T12:17:00+00:00')))
        self.assertIn('0.400 → 0.500 AP',summary(state))
        self.assertIn('2026-12-10',summary(state))
        def get(path):
            if path.endswith('published.json'):
                return ['2027-01-04']
            return dict(target='2027-01-04',hrrr=dict(models=dict(knn=dict(served='private'))))
        notes=list(events(state,datetime(2027,1,4,16,tzinfo=timezone.utc),get,set()))
        self.assertIn('Route KNN D+0 confirmed',notes[-1][1])
        self.assertNotIn('private',str(notes))
