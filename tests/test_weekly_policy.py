import unittest
from datetime import date, timedelta
from unittest.mock import patch
from tests import test_learning
from wn3pg import learning
from wn3pg.weekly_replay import cutoff


class WeeklyPolicy(unittest.TestCase):
    def test_cutoff(self):
        for lead in range(8):
            for day in range(1,15):
                target=date(2026,1,day)
                end=cutoff(target,lead)
                self.assertEqual(end.weekday(),4)
                self.assertLess(end+timedelta(days=2+lead),target)

    def test_independent_weekly_version(self):
        f=test_learning.AutoTests()
        f.setUp()
        learning.write(f.bucket,0,dict(model='base',policy=learning.POLICY,extension=None,
                                      leads={'0':f.slot},run='weekly-2026-12-27'))
        info=dict(run='weekly-2027-01-03',model='base',extension=None,candidate='new')
        with patch.object(learning,'bundle',return_value={}):
            learning.advance(f.bucket,f.rows,f.labels,f.first+timedelta(days=3),info,{'0':[]})
        slot=learning.read(f.bucket)[1]['leads']['0']
        self.assertEqual(slot['candidate'],'trial')
        self.assertEqual(slot['weekly'],'new')
        self.assertNotIn('active',slot)
        row=f.rows[0]
        slot['weekly_frozen']=slot['frozen']
        with patch.object(learning,'datetime',wraps=learning.datetime) as clock, patch.object(
                learning.retrain,'predict',return_value=row['public']):
            clock.now.return_value=f.first+timedelta(hours=2)
            learning.apply(f.bucket,{'new':{},'trial':{}},{'0':slot},row)
        self.assertEqual(row['weekly']['id'],'new')
        self.assertEqual(row['served'],'base')
        self.assertNotIn('weekly',row['public'])
        def audit(age):
            return learning.weekly_metrics([row],f.labels,f.first+timedelta(days=age),'base',None)
        self.assertFalse(audit(1))
        self.assertIn('preliminary',audit(2)['0'])
        self.assertIn('final',audit(16)['0'])
        row['weekly']['frozen']=row['init']
        self.assertFalse(audit(16))
