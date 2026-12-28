from datetime import datetime, timedelta, UTC, date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from zipfile import ZipFile

import numpy as np

from tests.test_regional import sample
from tests.test_retrain import Bucket
from wn3pg import regional_shadow as shadow, regional_compare as compare
from wn3pg.regional import parse
from wn3pg.record_replay import fold


class ComparisonTests(unittest.TestCase):
    def test_corridor_uses_all_points_and_validates(self):
        inputs={k:np.zeros((10,6)) for k in ('u850','v850','pbl')}
        original=compare.corridor(inputs)
        inputs['v850'][3,5]=3
        self.assertFalse(np.array_equal(original,compare.corridor(inputs)))
        inputs['v850'][3,5]=np.nan
        with self.assertRaises(ValueError):
            compare.corridor(inputs)

    def test_direct_d2_layout_and_time(self):
        tri=list(range(39))
        free=tri[:23]+list(range(50,68))+tri[23:]
        r=dict(format='wn3pg-gaps-v1',date='2026-05-01',offset=2,
               init='2026-04-29T12:00:00+00:00',raw=dict(triangle100=tri,free100=free),
               syn_keys=[f'key{i:02d}' for i in range(18)])
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'gap.zip'
            def save():
                with ZipFile(path,'w') as z:
                    z.writestr('2026-05-01-d2.json',json.dumps(r))
            save()
            arrays=fold(compare.gap_group(path),1,direct=True)
            self.assertEqual(arrays['triangle100'].tolist(),[tri])
            self.assertEqual(arrays['free100'].tolist(),[free])
            r['init']='2026-04-30T12:00:00+00:00'
            save()
            with self.assertRaises(ValueError):
                compare.gap_group(path)

    def test_weekly_and_pairing(self):
        bucket=Bucket()
        labels={}
        for i in range(36):
            day=date(2026,10,1)+timedelta(days=i)
            for name in ['hrrr','rrfs']:
                r=parse(sample(day),name,day)
                b=bucket.blob(f'{shadow.ROOT}/{name}/{day}.json')
                b.raw=json.dumps(r).encode()
            labels[str(day)]={'xc60':i%2}
        now=datetime(2026,11,20,16,tzinfo=UTC)
        report=shadow.weekly(bucket,labels,now,'weekly-2026-11-15')
        self.assertEqual(report['0']['training'],35)
        self.assertTrue(report['3']['ready'])
        self.assertEqual(report['3']['days'],0)
        self.assertFalse(any('daily/v2' in k for k in bucket.files))

    def test_score_is_prospective(self):
        init=datetime(2026,12,6,12,tzinfo=UTC)
        issued=init+timedelta(hours=4)
        row=dict(target='2026-12-06',init=init.isoformat(),cutoff=(init+timedelta(hours=7)).isoformat(),
                 issued_utc=issued.isoformat(),public=dict(triangle100=50,free100=65),
                 scores=dict(triangle100=.2,free100=.4))
        model=shadow.fit([(str(date(2026,10,1)+timedelta(days=i)),[i],i%2) for i in range(32)])
        frozen=(init-timedelta(days=1)).isoformat()
        pred=shadow.score(model,[3],row,frozen,issued)
        self.assertAlmostEqual(pred['hybrid'],.7,places=4)
        self.assertEqual(pred['public'],65)
        self.assertIsNone(shadow.score(model,[3],row,init.isoformat(),issued))
        self.assertIsNone(shadow.score(model,[3],row,frozen,init+timedelta(hours=6)))

    def test_mixed_cycles_and_site_order(self):
        d=date(2026,12,6)
        runs={m:parse(sample(d),m,d) for m in ('hrrr','rrfs')}
        first=shadow.features(runs,0)
        for run in runs.values():
            run['sites']=dict(reversed(run['sites'].items()))
        self.assertEqual(first,shadow.features(runs,0))
        runs['hrrr']['init']='2026-12-05T12:00:00+00:00'
        with self.assertRaises(ValueError):
            shadow.features(runs,0)

    def test_paired_interval_keeps_ties(self):
        rows=[dict(date=str(date(2026,4,1)+timedelta(days=i)),label={'xc60':i%2},
                   wn3_raw=i%3,blend_raw=i%3) for i in range(35)]
        self.assertEqual(compare.paired_interval(rows,25),[0.,0.])

    def test_first_issue_and_replay(self):
        from unittest.mock import patch
        bucket=Bucket()
        now=datetime(2026,12,8,16,tzinfo=UTC)
        init=now.replace(hour=12)
        def put(key,body):
            bucket.blob(key).raw=json.dumps(body).encode()
        for m in ('hrrr','rrfs'):
            put(f'{shadow.ROOT}/{m}/{now.date()}.json',parse(sample(now.date()),m,now.date()))
        model=dict(x=[[i]*80 for i in range(30)],y=[i%2 for i in range(30)],last='2026-11-01')
        put(shadow.TRIAL+'/builds/weekly-2026-12-06.json',
            dict(models={'0':model},frozen='2026-12-06T12:00:00+00:00'))
        key=f'{shadow.PREFIX}/{now.date()}/d0.json'
        put(key,dict(target=str(now.date()),offset=0,init=init.isoformat(),issued_utc=now.isoformat(),
                     cutoff=(now+timedelta(hours=3)).isoformat(),public=dict(triangle100=30,free100=80),
                     scores=dict(triangle100=.1,free100=.6)))
        with patch.object(shadow,'datetime',wraps=datetime) as dt:
            dt.now.return_value=now
            shadow.issue(bucket,now)
            shadow.issue(bucket,now)
        pair=bucket.blob(f'{shadow.TRIAL}/pairs/{now.date()}/d0.json')
        self.assertEqual(pair.generation,1)
        self.assertEqual(json.loads(pair.raw)['public'],80)
        self.assertEqual(bucket.blob(key).generation,0)
