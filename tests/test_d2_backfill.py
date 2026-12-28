from datetime import date
import os
from unittest import TestCase
from unittest.mock import Mock,patch
from types import SimpleNamespace

from wn3pg import backfill, history, regional_d2


class D2Only(TestCase):
    @patch.dict(os.environ,CLOUD_RUN_JOB='wn3pg-d2')
    @patch.object(history.cloud_cache,'refresh_source',return_value={'token':'test'})
    def test_cloud_reader(self,refresh):
        self.assertEqual(history._refresh(),{'token':'test'})
        refresh.assert_called_once()

    @patch('wn3pg.daily.historical_inputs',return_value={})
    @patch.object(backfill,'store')
    def test_only_missing_day_two(self,store,extract):
        bucket=Mock()
        names=[backfill.PREFIX+n for n,_,_ in list(backfill.targets())[:3573]]
        d2=[n for n,_,o in backfill.gap_targets() if o==2]
        self.assertEqual(len(d2),716)
        names.extend('wn3pg/gaps-v1/'+n for n in d2[:-1])
        bucket.list_blobs.side_effect=lambda prefix,delimiter:[SimpleNamespace(name=n) for n in names if n.startswith(prefix)]
        result=backfill.run(bucket,3600,gaps=True,d2_only=True)
        self.assertEqual(result['saved'],1)
        self.assertEqual(extract.call_args.args[3],2)
        bucket.blob.assert_called_once_with('wn3pg/gaps-v1/'+d2[-1])

    def test_incomplete_archive(self):
        bucket=Mock()
        bucket.list_blobs.return_value=[]
        with self.assertRaisesRegex(ValueError,'Incomplete'):
            regional_d2.download_gaps(bucket,None)
