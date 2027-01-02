import unittest
from check_publication import check_shadow, datetime, timezone, timedelta
from unittest.mock import patch

class ShadowTests(unittest.TestCase):
    def setUp(self):
        self.init = datetime(2027,1,2,12,tzinfo=timezone.utc)
        self.calls = []
    def get(self,path):
        self.calls.append(path)
        lead = int(path[-6])
        t = self.init
        return dict(init=t.isoformat(),issued=(t+timedelta(hours=4)).isoformat(),
                    cutoff=(t+timedelta(hours=6)).isoformat(),lead=lead,
                    target=str(t.date()+timedelta(days=lead)),version='v1',
                    scores=dict(triangle100=.7,free100=.2))
    def test_pair(self):
        check_shadow(self.init.replace(hour=19),self.get)
        self.assertEqual(self.calls,[f'm23/v1/forecasts/2027-01-02-d{i}.json' for i in (0,1)])
    def test_bad(self):
        for bad in [None,{},dict(scores={'triangle100':1}),dict(version=''),
                    dict(scores={'triangle100':.4,'free100':float('nan')}),
                    dict(issued='2027-01-02T18:00:00+00:00'),dict(target='2027-01-02')]:
            def read(p):
                row=self.get(p)
                return row if not row['lead'] else (bad if not bad else row|bad)
            with self.assertRaisesRegex(SystemExit,'d1.json'):
                check_shadow(self.init.replace(hour=19),read)
    def test_season(self):
        self.init=self.init.replace(month=5,day=31)
        check_shadow(self.init.replace(hour=19),self.get)
        check_shadow(self.init.replace(month=7,hour=19),self.get)
        self.assertEqual(len(self.calls),1)
    @patch.dict('os.environ',GITHUB_EVENT_NAME='schedule')
    def test_early(self):
        check_shadow(self.init.replace(hour=17),self.get)
        self.assertFalse(self.calls)
    @patch.dict('os.environ',GITHUB_EVENT_NAME='workflow_dispatch')
    def test_manual(self):
        check_shadow(self.init.replace(day=3,hour=10),self.get)
        self.assertEqual(len(self.calls),2)
