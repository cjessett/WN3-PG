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
