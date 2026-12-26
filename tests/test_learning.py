import unittest
from datetime import datetime, UTC, timedelta
from unittest.mock import patch
from tests.test_retrain import Bucket
from wn3pg import learning, retrain
from wn3pg.labels import claim_cutoff_ms


class AutoTests(unittest.TestCase):
    def setUp(self):
        self.bucket=Bucket()
        self.first=datetime(2027,1,1,12,tzinfo=UTC)
        self.slot=dict(candidate="trial",frozen="2027-01-01T10:00:00+00:00")
        self.now=self.first+timedelta(days=35)
        self.rows=[]
        self.labels={}
        for i in range(20):
            init=self.first+timedelta(days=i)
            d=str(init.date())
            triangle=i%2==0
            self.labels[d]=dict(triangle100=int(triangle),free100=int(not triangle),
                                triangle120=int(triangle),free120=int(not triangle),has_flight=1,xc60=1,top_triangle=int(triangle),launch_p10_min=600,
                                claim_final_checked_ms=claim_cutoff_ms(init.date()),
                                claim_final_next_checked_ms=claim_cutoff_ms(init.date()+timedelta(days=1)))
            def pred(rank):
                return dict(triangle100=rank if triangle else 20,free100=20 if triangle else rank,
                            launch=[600,650],route="mixed")
            self.rows.append(dict(offset=0,target=d,init=init.isoformat(),model="base",served="base",
                              issued_utc=(init+timedelta(hours=3)).isoformat(),
                              cutoff=(init+timedelta(hours=7)).isoformat(),
                              public=pred(95 if i<4 else 80),
                              challenger=dict(id="trial",issued=(init+timedelta(hours=3)).isoformat(),
                                              forecast=pred(95))))

    def evaluate(self):
        return learning.evaluate(self.rows,self.labels,self.now,0,self.slot,"base",None)

    def test_preliminary_refresh_is_separate(self):
        self.now=self.first+timedelta(days=3)
        c=self.evaluate()
        self.assertEqual(c["latest_preliminary"],"2027-01-02")
        self.assertFalse(c["groups"])
        self.assertEqual(c["decision"],"hold")
        self.labels["2027-01-01"]["triangle100"]=0
        updated=self.evaluate()
        self.assertNotEqual(updated["preliminary"],c["preliminary"])
        self.assertEqual(updated["decision"],"hold")
        self.now=self.first+timedelta(days=16)
        c=self.evaluate()
        self.assertEqual(c["latest_paired"],"2027-01-01")
        self.assertEqual(next(iter(c["preliminary"].values()))["covered"]["base"]["days"],14)

    def test_gate(self):
        self.assertEqual(self.evaluate()["decision"],"promote")
        self.rows.pop()
        self.assertEqual(self.evaluate()["decision"],"hold")
        self.assertEqual(self.evaluate()["missing"],1)

    def test_unfinalized_hold_and_keep_frozen_challenge(self):
        day=self.rows[0]['target']
        final=self.labels[day]['claim_final_checked_ms']
        self.labels[day]['claim_final_checked_ms']=final-1
        result=self.evaluate()
        self.assertEqual(result['decision'],'hold')
        self.assertEqual(result['unfinalized_labels'],[day])
        self.assertEqual(result['missing'],1)
        learning.write(self.bucket,0,dict(policy=learning.POLICY,model='base',extension=None,
                       leads={'0':self.slot},run='biweekly-2027-01-03'))
        info=dict(model='base',extension=None,run='weekly-2027-01-10')
        learning.advance(self.bucket,self.rows,self.labels,self.now,info,{})
        self.assertEqual(learning.read(self.bucket)[1]['leads']['0']['candidate'],'trial')
        self.labels[day]['claim_final_checked_ms']=final
        self.assertEqual(self.evaluate()['decision'],'promote')
        self.labels[day].pop('claim_final_next_checked_ms')
        self.assertEqual(self.evaluate()['decision'],'hold')

    def test_mismatch(self):
        self.rows[0]["served"]="unexpected"
        self.assertEqual(self.evaluate()["decision"],"hold")

    def test_sparse_and_ties(self):
        self.assertEqual(learning.evaluate(self.rows,self.labels,self.first+timedelta(days=9),
                         0,self.slot,"base",None)["decision"],"hold")
        for row in self.rows:
            row["public"]=row["challenger"]["forecast"]
        self.assertEqual(self.evaluate()["decision"],"hold")

    def test_first_write_pin_and_rollback(self):
        learning.write(self.bucket,0,dict(policy=learning.POLICY,model="base",extension=None,
                       leads={"0":self.slot},run="2027-01"))
        info=dict(model="base",extension=None,run="2027-02")
        with patch.object(learning,"bundle",return_value={}),patch.object(retrain,"predict",
                    return_value=self.rows[0]["challenger"]["forecast"]):
            r=learning.advance(self.bucket,self.rows,self.labels,self.now,info,{})
        self.assertEqual(r["promoted"],[0])
        self.assertEqual(learning.pin(self.bucket,self.now,"base",None)["0"]["active"],"trial")
        self.assertEqual(learning.pin(self.bucket,self.now+timedelta(hours=6),"base",None),{})
        with self.assertRaises(ValueError):
            learning.rollback(self.bucket,0,1)
        learning.rollback(self.bucket,0,2)
        self.assertTrue(learning.read(self.bucket)[1]["paused"])
        self.assertEqual(learning.pin(self.bucket,self.now,"base",None)["0"]["active"],"trial")
        self.assertNotIn("active",learning.pin(self.bucket,self.now+timedelta(days=1),"base",None)["0"])

    def test_corrupt_fallback(self):
        row=self.rows[0]
        previous=row["public"]
        learning.apply(self.bucket,{},{"0":dict(active="broken")},row)
        self.assertIs(previous,row["public"])
        self.assertEqual(row["served"],"base")

    def test_rare_regression(self):
        for i,y in enumerate(self.labels.values()):
            y["triangle120"]=int(i==0)
        self.rows[0]["challenger"]["forecast"]["triangle100"]=80
        self.assertIn("triangle 120 km regression",self.evaluate()["blockers"])

    def test_real_build_and_shadow(self):
        from tests.test_retrain import TestTrain
        from wn3pg import monthly
        import io, os, numpy as np
        f=TestTrain()
        f.setUp()
        stream=io.BytesIO()
        np.savez_compressed(stream,**f.base)
        sha=retrain.digest(stream.getvalue())
        retrain.save_once(self.bucket,monthly.PREFIX+"/sb-xc-v2.npz",stream.getvalue())
        retrain.save_once(self.bucket,monthly.PREFIX+"/2027-01-01/d0.json",
                          retrain.encode(dict(f.row,model=sha)))
        with patch.object(monthly,"DIGEST",sha),patch.object(monthly,"flight_snapshot",
                return_value=("a"*40,f.labels)) as fetch,patch.dict(os.environ,AUTO_LEARN="1"):
            info=monthly.run(self.bucket,f.now,None,"code")
            self.assertEqual(info,monthly.run(self.bucket,f.now,None,"code"))
            fetch.assert_called_once_with()
        init=datetime(2090,1,1,12,tzinfo=UTC)
        slots=learning.pin(self.bucket,init,sha,None)
        row=dict(f.row,model=sha,init=init.isoformat(),cutoff=(init+timedelta(hours=7)).isoformat())
        learning.apply(self.bucket,{},slots,row)
        self.assertEqual(row["served"],sha)
        self.assertEqual(row["challenger"]["id"],info["candidate"])
        self.assertNotIn("challenger",row["public"])
