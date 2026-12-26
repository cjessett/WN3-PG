from datetime import UTC, datetime
import io
import json
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from wn3pg import monthly, retrain, promotion, outlook, registry


class Blob:
    def __init__(self,name):
        self.name = name
        self.raw = None
        self.generation=0

    def exists(self):
        return self.raw is not None

    def upload_from_string(self,value,if_generation_match):
        if if_generation_match!=self.generation:
            raise RuntimeError("Conflict")
        self.raw=value
        self.generation+=1

    def reload(self):
        pass

    def download_as_bytes(self, **kwargs):
        return self.raw


class Bucket:
    def __init__(self):
        self.files={}

    def blob(self,key):
        return self.files.setdefault(key,Blob(key))

    def list_blobs(self,prefix):
        return [b for b in self.files.values() if b.name.startswith(prefix) and b.exists()]


class TestTrain(TestCase):
    def setUp(self):
        rng=np.random.default_rng(10)
        self.label=dict(xc60=1,top_triangle=1,launch_minutes=[600],triangle100=1,
                        free100=0,has_flight=1,launch_p10_min=600)
        self.labels={"2027-01-01":self.label}
        m={"0":np.zeros(20)}
        inputs={}
        for t,width in zip(retrain.TARGETS,(39,57)):
            m["0_"+t]=rng.normal(size=(20,width))
            inputs[t]=rng.normal(size=width).tolist()
        outlook.enrich(m,{0:[(dict(self.label,xc60=0),)]*20})
        self.base=m
        self.row=dict(init="2027-01-01T12:00:00+00:00",target="2027-01-01",
                      issued_utc="2027-01-01T16:00:00+00:00",cutoff="2027-01-01T19:00:00+00:00",
                      inputs=inputs,offset=0,model="test",extension=None)
        self.row["public"]=retrain.predict(m,self.row)
        self.now=datetime(2027,1,4,tzinfo=UTC)

    def train(self,rows):
        return retrain.build(self.base,rows,self.labels,self.now,"test",None)

    def test_late_gap_and_duplicate(self):
        late=dict(self.row,issued_utc=self.row["cutoff"])
        self.assertIsNone(self.train([late])[0])
        with self.assertRaises(ValueError):
            self.train([self.row,self.row])
        self.labels.clear()
        self.assertIsNone(self.train([self.row])[0])

    def test_training_flight_date(self):
        self.assertEqual(self.train([self.row])[1]["latest_training_flight"],"2027-01-01")
        self.label.update(has_flight=0,xc60=0,launch_minutes=[],triangle100=0,top_triangle=None)
        self.assertIsNone(self.train([self.row])[1]["latest_training_flight"])

    def test_frozen(self):
        raw,meta=self.train([self.row])
        self.assertEqual(raw,self.train([self.row])[0])
        self.assertEqual(meta["count"],1)
        m=retrain.unpack(raw,retrain.digest(raw))
        self.assertEqual(len(self.base["0"]),20)
        self.assertEqual(len(m["0"]),21)
        self.assertGreater(retrain.predict(m,self.row)["triangle100"],self.row["public"]["triangle100"])
        with self.assertRaises(ValueError):
            retrain.unpack(raw+b"!",retrain.digest(raw))

    def test_scheduled(self):
        bucket=Bucket()
        f=io.BytesIO()
        np.savez_compressed(f,**self.base)
        sha=retrain.digest(f.getvalue())
        retrain.save_once(bucket,monthly.PREFIX+"/sb-xc-v2.npz",f.getvalue())
        retrain.save_once(bucket,monthly.PREFIX+"/2027-01-01/d0.json",
                          retrain.encode(dict(self.row,model=sha)))
        with patch.object(monthly,"DIGEST",sha),patch.object(monthly.operations,"labels",
                return_value=self.labels),patch.dict("os.environ",STAGE_PRIVATE="1"):
            info=monthly.run(bucket,self.now,"a"*40,"revision")
            self.assertEqual(info,monthly.run(bucket,self.now,"a"*40,"revision"))
            self.assertEqual(info["decision"],"hold")
            self.assertEqual(retrain.shadow(bucket,datetime(2090,2,2,12,tzinfo=UTC),sha,None)[0],
                             info["candidate"])
            self.assertIsNone(retrain.shadow(bucket,self.now,sha,None))

    def test_compare(self):
        meta=dict(frozen="2026-12-31T12:00:00Z",candidate="a",model="test",extension=None)
        row=dict(self.row,challenger=dict(id="a",issued=self.row["issued_utc"],
                 forecast=dict(self.row["public"],triangle100=95)))
        result=promotion.report([row],self.labels,meta)
        self.assertEqual(result["groups"]["12Z/d0/direct"]["covered"]["candidate"]["triangle"]["hits"],1)
        self.assertEqual(result["decision"],"hold")
        self.assertEqual(promotion.report([row],{},meta)["missing"],1)

    def test_stale_decision_and_simulated_win(self):
        a=dict(events=15,precision=.5)
        b=dict(events=15,precision=.9)
        before=dict(triangle=a,free=a,xc60_ap=.5,launch_n=20,launch_mae=10,route_accuracy=.7)
        after=dict(before,triangle=b,free=b)
        group=dict(covered=dict(base=before,candidate=after),gain=dict(triangle=[.1,.4],free=[.2,.5]))
        self.assertEqual(promotion.review({"direct":group},0),[])
        self.assertTrue(promotion.review({"direct":group},1))
        group["gain"]["triangle"]=[0,.2]
        self.assertTrue(promotion.review({"direct":group},0))
        with self.assertRaises(ValueError):
            bucket=Bucket()
            retrain.save_once(bucket,"key",b"old")
            retrain.save_once(bucket,"key",b"new")

    def test_private_rollback(self):
        bucket=Bucket()
        def stage():
            raw,_=self.train([self.row])
            key=retrain.digest(raw)
            retrain.save_once(bucket,f"{retrain.ROOT}/models/{key}.npz",raw)
            return dict(candidate=key,model="test",extension=None,revision="data",code="code",run="test")
        first=stage()
        registry.switch(bucket,0,first)
        self.label["launch_minutes"]=[690]
        second=stage()
        self.assertNotEqual(first,second)
        registry.switch(bucket,1,second)
        with self.assertRaises(ValueError):
            registry.switch(bucket,1,first)
        self.assertEqual(registry.switch(bucket,2)["candidate"],first["candidate"])

    def test_weekly_schedule(self):
        from datetime import timedelta
        start=datetime(2027,1,3,8,tzinfo=UTC)
        self.assertEqual(monthly.period_id(start),"weekly-2027-01-03")
        self.assertEqual(monthly.period_id(start-timedelta(seconds=1)),"weekly-2026-12-27")
        for i in range(53):
            # Scheduler fires at 04:17 Pacific across both daylight saving changes.
            local=start.astimezone(monthly.PACIFIC).replace(hour=4,minute=17)+timedelta(weeks=i)
            self.assertEqual(monthly.period_id(local.astimezone(UTC)),
                             "weekly-"+str(start.date()+timedelta(weeks=i)))
        with self.assertRaises(ValueError):
            monthly.period_id(start.replace(tzinfo=None))

    def test_same_week_skips_remote_work(self):
        from datetime import timedelta
        from unittest.mock import Mock
        start=datetime(2027,1,3,13,tzinfo=UTC)
        bucket=Bucket()
        key=monthly.period_id(start)
        retrain.save_once(bucket,f"{retrain.ROOT}/automatic/runs/{key}.json",
                          retrain.encode(dict(run=key)))
        resolve=Mock(return_value="invalid")
        with patch.dict("os.environ",AUTO_LEARN="1"):
            self.assertEqual(monthly.run(bucket,start+timedelta(days=6),resolve,"code"),dict(run=key))
            resolve.assert_not_called()
            with self.assertRaisesRegex(ValueError,"Unpinned"):
                monthly.run(bucket,start+timedelta(days=7),resolve,"code")
            resolve.assert_called_once()

    def test_migration_honors_only_matching_sunday(self):
        bucket=Bucket()
        key="biweekly-2026-12-20"
        retrain.save_once(bucket,f"{retrain.ROOT}/automatic/runs/{key}.json",
                          retrain.encode(dict(run=key)))
        with patch.dict("os.environ",AUTO_LEARN="1"):
            saturday=datetime(2026,12,26,18,tzinfo=UTC)
            sunday=datetime(2026,12,27,12,17,tzinfo=UTC)
            self.assertEqual(monthly.run(bucket,saturday,"invalid","code"),dict(run=key))
            with self.assertRaisesRegex(ValueError,"Unpinned"):
                monthly.run(bucket,sunday,"invalid","code")

    def test_git_snapshot_retries_and_pins(self):
        import subprocess
        from pathlib import Path
        attempts=[]
        def clone(command,**kwargs):
            attempts.append(command)
            if len(attempts)==1:
                raise subprocess.CalledProcessError(128,command)
            folder=Path(command[-1])
            folder.mkdir()
            (folder/"flights.json").write_text(json.dumps({"days":{
                day:{"checked":1800000000000,"flights":[]} for day in ("2027-01-01","2027-01-02")}}))
        with patch.object(monthly.subprocess,"run",side_effect=clone), patch.object(
                monthly.subprocess,"check_output",return_value="b"*40+"\n"), patch.object(
                monthly.time,"sleep") as sleep:
            sha, days=monthly.flight_snapshot()
        self.assertEqual(sha,"b"*40)
        self.assertIn("2027-01-01",days)
        self.assertIn("data",attempts[1])
        self.assertFalse(Path(attempts[1][-1]).exists())
        sleep.assert_called_once_with(15)

    def test_snapshot_failure_stops_before_training(self):
        import subprocess
        bucket=Bucket()
        with patch.object(monthly.subprocess,"run",side_effect=subprocess.TimeoutExpired("git",90)) as clone, \
                patch.object(monthly.time,"sleep"), patch.object(retrain,"build") as build:
            with self.assertRaises(subprocess.TimeoutExpired):
                monthly.run(bucket,self.now,None,"code")
            self.assertEqual(clone.call_count,3)
            build.assert_not_called()
            self.assertFalse(any(blob.exists() for blob in bucket.files.values()))
