import unittest
from unittest.mock import patch
from datetime import datetime, UTC, timedelta
import numpy as np
from tests.test_history import fixture, DAY
from wn3pg import daily


class DailyTests(unittest.TestCase):
    def test_prospective(self):
        air = fixture(True)
        air = air.sel(level=[850,850,700]).assign_coords(level=[925,850,700])
        air["geopotential"].values[...,0,:] = 800*9.80665
        air["specific_humidity"] = air.temperature*0+.005
        model = {"0":np.ones(20),"0_triangle100":np.ones((20,39)),
                 "0_free100":np.ones((20,57))}
        now = datetime(2026,12,6,16,tzinfo=UTC)
        with patch.object(daily.synoptic,"extract",return_value={
                "features":{str(i):0 for i in range(18)}}):
            row = daily.forecast(model,fixture(),air,DAY,0,now)
            self.assertAlmostEqual(row["scores"]["triangle100"],1)
            self.assertAlmostEqual(row["scores"]["free100"],1)
            with self.assertRaises(ValueError):
                daily.forecast(model,fixture(),air,DAY,0,now+timedelta(hours=3))
            with self.assertRaises(ValueError):
                daily.plan(DAY,0,now)

    def test_missing_leads_use_target_weather(self):
        for o in (2,4,6):
            now = datetime(2026,12,6,16,tzinfo=UTC)
            day = DAY+timedelta(days=o)
            def shifted(upper):
                ds = fixture(upper)
                if upper:
                    ds = ds.sel(level=[850,850,700]).assign_coords(level=[925,850,700])
                    ds["geopotential"].values[...,0,:] = 800*9.80665
                    ds["specific_humidity"] = ds.temperature*0+.005
                return ds.assign_coords(lead_time=ds.lead_time+np.timedelta64(24*o,'h'))
            with patch.object(daily.synoptic,'extract',return_value={'features':{}}), patch.object(
                daily,'rank',return_value=.5), patch.object(daily.outlook,'outlook',side_effect=[
                    dict(triangle100=70,free100=10,route='free',launch=[600,680]),
                    dict(triangle100=90,free100=20,route='triangle',launch=[620,700])]):
                row=daily.forecast({},shifted(False),shifted(True),day,o,now)
                self.assertEqual(list(row['components']),[o-1,o+1])
                self.assertEqual(daily.public_row({},row),dict(triangle100=80,free100=15,
                                 route='mixed',launch=[610,690]))

    def test_gap_history(self):
        from wn3pg.backfill import gap_targets
        rows = list(gap_targets())
        self.assertEqual(len(set(rows)),2142)
        self.assertEqual({o for _,_,o in rows},{2,4,6})
        air = fixture(True).sel(level=[850,850,700]).assign_coords(level=[925,850,700])
        air["geopotential"].values[...,0,:] = 800*9.80665
        air["specific_humidity"] = air.temperature*0+.005
        def shift(ds):
            return ds.assign_coords(lead_time=ds.lead_time+np.timedelta64(48,'h'))
        syn = {"features":{"z500_sb":5800.,**{str(i):0 for i in range(17)}}}
        with patch.object(daily.synoptic,"extract",return_value=syn):
            row=daily.historical_inputs(shift(fixture()),shift(air),DAY+timedelta(days=2),2,
                                        datetime(2026,12,12,tzinfo=UTC))
            self.assertEqual(len(row['raw']['triangle100']),39)
            self.assertEqual(len(row['raw']['free100']),57)
            self.assertIn(5800.,row['raw']['free100'])
