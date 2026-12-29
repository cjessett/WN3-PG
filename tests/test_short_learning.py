import json
from datetime import UTC,datetime,timedelta
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from tests.test_retrain import Bucket
from wn3pg import short_learning as h, daily, route_shadow
from wn3pg.labels import claim_cutoff_ms


class ShortLearning(TestCase):
    def setUp(self):
        self.bucket = Bucket()
        self.lib = {}
        self.rows = []
        self.labels = {}
        bundle = json.loads(Path('wn3pg/short.json').read_text())
        self.start = datetime(2027,1,1,12,tzinfo=UTC)
        for lead in ('0','1'):
            m = dict(cols=np.array(['k']),mu=np.zeros(1),sd=np.ones(1),
                     x=np.arange(30).reshape(-1,1),y=np.zeros(30),last='2026-12-12')
            m.update({k:np.linspace(0,1,101) for k in route_shadow.NAMES[1:]})
            self.lib.update({lead+'_'+k:v for k,v in m.items()})
            for i in range(33):
                init=self.start+timedelta(days=i)
                day=init.date()+timedelta(days=int(lead))
                d=str(day)
                self.labels[d]=dict(xc60=i%2,has_flight=1,launch_p10_min=615,
                        triangle100=0,free100=0,triangle120=0,free120=0,
                        claim_final_checked_ms=claim_cutoff_ms(day),
                        claim_final_next_checked_ms=claim_cutoff_ms(day+timedelta(days=1)))
                weather=dict.fromkeys(bundle[lead]['columns'],i)
                weather['k']=i+31
                row=dict(offset=int(lead),init=init.isoformat(),target=d,public={},
                         cutoff=(init+timedelta(hours=7)).isoformat(),
                         route_trial=dict(selected=route_shadow.LIVE[lead]),
                         scores=dict(triangle100=.5,free100=.1),
                         short=dict(raw=dict(hrrrLaunch=600),fields=dict(hrrrLaunch=600,hybrid=30)))
                with patch.object(h,'datetime',wraps=datetime) as clock:
                    clock.now.return_value=init+timedelta(hours=3)
                    h.issue(self.bucket,dict(weather={d:weather},release={}),row)
                self.rows.append(row)

    def test_build_serve_and_integrity(self):
        self.labels['2027-01-02'].pop('claim_final_checked_ms')
        def published(bucket,init):
            return [] if init==self.start+timedelta(days=5) else [
                str(init.date()+timedelta(days=i)) for i in range(2)]
        with patch.object(route_shadow,'library',return_value=(None,self.lib)), \
             patch.object(route_shadow,'published',side_effect=published), \
             patch.object(h,'datetime',wraps=datetime) as clock:
            now=self.start+timedelta(days=53)
            clock.now.return_value=now
            slots,report=h.weekly(self.bucket,self.rows,self.labels,now,{}, {})
            self.assertEqual(len(slots),4)
            self.assertEqual({r['count'] for r in report.values()},{31})
            row=self.rows[0]
            init=now+timedelta(days=1)
            clock.now.return_value=init+timedelta(hours=2)
            row.update(init=init.isoformat(),target=str(init.date()),cutoff=(init+timedelta(hours=7)).isoformat())
            cache=dict(weather={row['target']:row['hrrr']['weather']},library=(None,self.lib),
                       release=dict(hrrr=slots))
            h.issue(self.bucket,cache,row)
            self.assertEqual(daily.display(row),dict(hybrid=30,hrrrLaunch=600))
            for kind in h.FIELDS:
                slot=slots[kind+'0']
                self.assertIn(slot['candidate'],row['hrrr']['models'][kind]['values'])
                slot.update(active=slot.pop('candidate'),active_at=now.isoformat())
            h.issue(self.bucket,cache,row)
            self.assertEqual(daily.display(row)['hrrrLaunch'],615)
            self.assertNotEqual(daily.display(row)['hybrid'],30)
            for slot in slots.values():
                if 'active' in slot:
                    self.bucket.blob(h.ROOT+slot['active']+'.json').raw=b'invalid'
            row['short']['fields']=dict(hrrrLaunch=600,hybrid=30)
            h.issue(self.bucket,cache,row)
            self.assertEqual(daily.display(row),dict(hybrid=30,hrrrLaunch=600))

    def test_promotion_and_rollback_require_new_pairs(self):
        for kind in h.FIELDS:
            slot=dict(candidate='a',candidate_at='2026-12-20')
            examples=[]
            for row in self.rows[:32]:
                label=self.labels[row['target']]
                audit=row['hrrr']['models'][kind]
                audit['values']['a']=615 if kind=='launch' else 95*label['xc60']
                examples.append((row,label))
            self.assertFalse(h.compare(kind,examples[:29],slot,'candidate')['ready'])
            self.assertEqual(h.review(slot,kind,examples,None,'2027-02-10')['decision'],'promote')
            self.assertFalse(h.compare(kind,examples,slot,'previous')['ready'])
            for row,label in examples:
                row['init']='2027-03-01'
                audit=row['hrrr']['models'][kind]
                audit['served']='a'
                audit['values']['baseline'],audit['values']['a']=audit['values']['a'],audit['values']['baseline']
            for _ in range(2):
                h.review(slot,kind,examples[:30],None,'2027-04-01')
                self.assertEqual(slot['losses'],1)
            self.assertEqual(h.review(slot,kind,examples,None,'2027-04-08')['decision'],'rollback')
            self.assertEqual(slot['active'],'baseline')
