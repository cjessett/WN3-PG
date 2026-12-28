import unittest
from datetime import UTC, date, datetime, timedelta
from unittest.mock import Mock, patch
import numpy as np
from wn3pg import regional as r, regional_hrrr as h, regional_replay as replay


def sample(day):
    init=datetime.combine(day,r.time(12),UTC)
    hours=[(init+timedelta(hours=i)).strftime('%Y-%m-%dT%H:00') for i in range(85)]
    return [dict(latitude=lat,longitude=lon,utc_offset_seconds=0,elevation=100,
                 hourly_units={'wind_speed_10m':'m/s','wind_speed_850hPa':'m/s'},
                 hourly=dict(time=hours,**{k:list(range(85)) for k in r.FIELDS}))
            for lat,lon in r.POINTS.values()]


class Regional(unittest.TestCase):
    def test_horizon_and_dst(self):
        for day,start in [(date(2026,12,6),4),(date(2026,5,1),3)]:
            for model,count in [('hrrr',2),('rrfs',4)]:
                result=r.parse(sample(day),model,day)
                days=result['sites']['ridge']['days']
                self.assertEqual(len(days),count)
                self.assertEqual(days[str(day)]['temperature_2m'][0],start)
                last=list(days.values())[-1]['temperature_2m'][-1]
                self.assertEqual(last,start+(80 if count==4 else 33))
                self.assertEqual(len(replay.vectors(result,str(day))[1]),40)

    def test_invalid_runs(self):
        day=date(2026,1,1)
        for field,value in [('time','bad'),('wind_speed_850hPa',None)]:
            data=sample(day)
            data[0]['hourly'][field][0 if field=='time' else 6]=value
            with self.assertRaises(ValueError):
                r.parse(data,'hrrr',day)

    def test_cached_and_retry(self):
        bucket=Mock()
        bucket.blob.return_value.exists.return_value=True
        with patch.object(r,'fetch') as fetch:
            r.archive_recent(bucket,datetime(2026,12,6,15,tzinfo=UTC))
            fetch.assert_not_called()
        self.assertEqual(bucket.blob.call_count,4)
        self.assertIn('2026-12-04',bucket.blob.call_args.args[0])
        bucket.blob.return_value.exists.return_value=False
        with patch.object(r,'fetch',side_effect=[ValueError(),{}, {}, {}]):
            r.archive_recent(bucket,datetime(2026,12,6,16,tzinfo=UTC))
        upload=bucket.blob.return_value.upload_from_string
        self.assertEqual(upload.call_count,3)
        self.assertEqual(upload.call_args.kwargs['if_generation_match'],0)

    def test_noaa_first_hour_and_rotation(self):
        values=np.repeat(np.arange(1,49)[:,None],6,axis=1)
        with patch.object(h,'tile',side_effect=[values,values*0,values]):
            run=h.extract(date(2026,12,6))
        self.assertEqual(run['days']['2026-12-07']['pbl'][0][0],28)
        self.assertGreater(run['days']['2026-12-06']['v850'][0][0],0)
        self.assertEqual(len(replay.vectors(run,'2026-12-06')[0]),7)

    def test_insufficient_events(self):
        labels={i:{'xc60':int(i==1)} for i in range(25)}
        self.assertEqual(replay.fit({},labels,list(labels),[],'xc60'),{})
