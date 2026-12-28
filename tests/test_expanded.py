from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

import numpy as np

from wn3pg.expanded_features import load, features, surface_wind
from wn3pg.expanded_solar import noon
from wn3pg.expanded_model import train, score
from wn3pg.expanded_archive import FIELDS, collect


def matrix():
    return dict(ug=0,vg=2,t2=290,td=275,t850=285,z850=1510,heat=100,cloud=5)


class ExpandedTest(TestCase):
    def test_dst_window(self):
        self.assertEqual(noon(date(2026,3,7),0),8)
        self.assertEqual(noon(date(2026,3,7),1),31)
        self.assertEqual(noon(date(2026,10,31),0),7)
        self.assertEqual(noon(date(2026,10,31),1),32)

    def test_rotated_wind_and_missing_values(self):
        u,v=surface_wind(np.zeros(6),np.ones(6))
        self.assertTrue((u<0).all())
        np.testing.assert_allclose(np.hypot(u,v),1.)
        base={name:np.zeros((10,6)) for name in ('u850','v850','pbl')}
        values={key:np.full((10,6),x) for key,x in matrix().items()}
        solar=np.arange(6)
        row=features(base,values,solar)
        self.assertEqual(len(row),81)
        self.assertEqual(row['ridge_light_south'],1)
        self.assertEqual(row['east_solar_noon'],4.5)
        values['cloud'][4,1]=-9999
        with self.assertRaisesRegex(ValueError,'cloud'):
            features(base,values,solar)

    def test_single_run_time_index_and_solar_fallback(self):
        base={name:np.zeros((10,6)).tolist() for name in ('u850','v850','pbl')}
        with TemporaryDirectory() as tmp:
            path=Path(tmp)
            archive=path/'hrrr-noaa'
            archive.mkdir()
            (archive/'2026-12-06.json').write_text(json.dumps(dict(model='hrrr-noaa',
                init='2026-12-06T12:00:00+00:00',days={'2026-12-06':base,'2026-12-07':base})))
            folder=path/'hrrr-extra-v1'/'2026-12-06'
            folder.mkdir(parents=True)
            for key,x in matrix().items():
                np.save(folder/key,np.full((48,6),x))
            np.save(folder/'solar',np.repeat(np.arange(1,49)[:,None],6,axis=1))
            rows,skipped=load(path)
            self.assertFalse(skipped)
            self.assertEqual(rows[0]['2026-12-06']['ridge_solar_noon'],8)
            self.assertEqual(rows[1]['2026-12-07']['ridge_solar_noon'],32)
            (folder/'solar.npy').unlink()
            np.save(folder/'noon1',np.full(6,32))
            new,skipped=load(path)
            self.assertEqual(new[1],rows[1])
            self.assertEqual(list(skipped),['2026-12-06/d0'])

    def test_partial_retry(self):
        with TemporaryDirectory() as tmp:
            with patch('wn3pg.expanded_archive.tile',return_value=np.zeros((48,6))) as get:
                for _ in range(2):
                    self.assertTrue(collect(Path(tmp),date(2026,1,1)))
                self.assertEqual(get.call_count,len(FIELDS))

    def test_training_cutoff(self):
        from datetime import timedelta
        days=[str(date(2025,1,1)+timedelta(days=i)) for i in range(61)]
        data={d:{'a':i,'b':1} for i,d in enumerate(days)}
        labels={d:dict(xc60=i%2,triangle100=0,free100=0,launch_p10_min=600+i)
                for i,d in enumerate(days)}
        before=train(data,labels,days[-1])
        self.assertEqual(before['days'],60)
        self.assertEqual(before['last'],days[-2])
        self.assertNotIn('triangle100',before['models'])
        labels[days[-1]]={}
        after=train(data,labels,days[-1])
        for k,a in score(before,data,days[-2:]).items():
            np.testing.assert_array_equal(a,score(after,data,days[-2:])[k])

    def test_private_prediction(self):
        from wn3pg.expanded_predict import estimate
        model=dict(version='hrrr-expanded-v1',lead=1,as_of='2026-12-28')
        day=date(2026,12,29)
        row=dict(target='2026-12-30',offset=1,init='2026-12-29T12:00:00+00:00',
                 scores=dict(triangle100=.3,free100=.6))
        with patch('wn3pg.expanded_predict.score',return_value={'xc60':[.2]}):
            scores=estimate(model,day,{},row)['scores']
            self.assertAlmostEqual(scores['blend_raw'],.4)
            self.assertNotIn('triple',scores)
            for invalid in (dict(row,offset=0),dict(row,components=[]),
                            dict(row,init='2026-12-29T06:00:00+00:00')):
                with self.assertRaises(ValueError):
                    estimate(model,day,{},invalid)
            with self.assertRaises(ValueError):
                estimate(model,date(2026,12,28),{})
