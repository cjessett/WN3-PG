"""Private D+2-only backfill and matched replay. No training registry writes."""
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from . import backfill, cloud_cache, monthly, regional
from .regional_compare import gap_group
from .regional_replay import replay

START=date(2026,11,20)
END=date(2026,12,19)
PREFIX='wn3pg/gaps-v1/'


def download_gaps(bucket,path):
    allowed={name for name,_,lead in backfill.gap_targets() if lead==2}
    blobs=[b for b in bucket.list_blobs(prefix=PREFIX)
           if b.name.removeprefix(PREFIX) in allowed]
    if len(blobs)<650:
        raise ValueError('Incomplete direct D+2 archive')
    with ZipFile(path,'w') as z, ThreadPoolExecutor(6) as pool:
        for b,raw in zip(blobs,pool.map(lambda obj:obj.download_as_bytes(),blobs),strict=True):
            z.writestr(b.name.removeprefix(PREFIX),raw)
    return gap_group(path)


def rrfs(bucket,root):
    folder=root/'rrfs'
    folder.mkdir()
    # Same October–December training and test runs as the pinned pilot.
    for start,end in [(date(2026,9,29),date(2026,10,14)),(date(2026,10,21),END-timedelta(days=2))]:
        for i in range((end-start).days+1):
            day=start+timedelta(days=i)
            name=f'{day}.json'
            blob=bucket.blob('wn3pg/regional/v1/rrfs/'+name)
            if blob.exists():
                (folder/name).write_bytes(blob.download_as_bytes())
            else:
                regional.collect(day,'rrfs',root)


def run(bucket):
    with TemporaryDirectory() as work:
        root=Path(work)
        rrfs(bucket,root)
        revision,labels=monthly.flight_snapshot()
        result=backfill.run(bucket,3600,gaps=True,d2_only=True)
        group=download_gaps(bucket,root/'d2.zip')
        stats=replay(root,group,labels,2,START,END)
        if stats['test_days']!=30 or stats['train_days']['wn3']<600:
            raise ValueError('Incomplete D+2 comparison. Inspect coverage before interpreting.')
        return dict(revision=revision,records=len(group),added=result['saved'],**stats)


if __name__=='__main__':
    if os.environ.get('CLOUD_RUN_JOB')!='wn3pg-d2':
        raise SystemExit('Use bash scripts/cloud-pilot.sh d2')
    bucket=cloud_cache.bucket()
    summary=json.dumps(run(bucket),allow_nan=False)
    bucket.blob('wn3pg/reports/'+os.environ['BATCH_ID']+'.json').upload_from_string(
        summary,if_generation_match=0,content_type='application/json')
    print('Direct D+2',summary,flush=True)
