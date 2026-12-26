import unittest
from datetime import UTC, date, datetime, timedelta
from unittest.mock import Mock
from urllib.error import HTTPError

from wn3pg.replay import sample

DAY = date(2026, 12, 6)
CUTOFF = datetime(2026, 12, 6, 16, tzinfo=UTC)
INDEX = b"4:30:d=2026120612:TMP:850 mb:8 hour fcst:\n5:50:d=2026120612:RH:850 mb:8 hour fcst:"


class ReplayTests(unittest.TestCase):
    def test_index_range_and_dates(self):
        read = Mock(
            side_effect=[(INDEX, CUTOFF), (b"grib", CUTOFF - timedelta(minutes=2))]
        )
        decode = Mock(return_value=280)
        row = sample(DAY, "hrrr", 0, reader=read, decode=decode)
        self.assertEqual(row["archive_modified_utc"], CUTOFF.isoformat())
        self.assertEqual(row["lead_hours"], 8)
        self.assertEqual(row["temp_850_k"], 280)
        read.assert_called_with(row["url"], (30, 49))
        decode.assert_called_once_with(
            b"grib", CUTOFF.replace(hour=12), CUTOFF.replace(hour=20)
        )

    def test_reject_late_unknown_and_pre_initialization(self):
        for bad in (None, CUTOFF + timedelta(seconds=1), CUTOFF.replace(hour=11)):
            for index_time, field_time in ((bad, CUTOFF), (CUTOFF, bad)):
                read = Mock(side_effect=[(INDEX, index_time), (b"grib", field_time)])
                decode = Mock()
                row = sample(DAY, "rrfs", 0, reader=read, decode=decode)
                self.assertIn(row["status"], ("index_unavailable", "field_unavailable"))
                self.assertIsNone(row["temp_850_k"])
                decode.assert_not_called()

    def test_day_two_horizon_and_dst(self):
        read = Mock(side_effect=HTTPError("url", 404, "not found", {}, None))
        hrrr = sample(DAY, "hrrr", 48, reader=read)
        read.assert_not_called()
        self.assertEqual(hrrr["status"], "outside_horizon")
        self.assertEqual(hrrr["lead_hours"], 56)
        rrfs = sample(date(2026, 3, 8), "rrfs", 48, reader=read)
        self.assertEqual(rrfs["status"], "missing")
        self.assertEqual(rrfs["lead_hours"], 55)
        self.assertEqual(rrfs["cutoff_utc"], "2026-03-06T16:00:00+00:00")
        self.assertIn("f055.conus", rrfs["url"])

    def test_wrong_forecast_or_duplicate_fails_closed(self):
        for index in (INDEX.replace(b"8 hour fcst", b"anl"), INDEX + b"\n" + INDEX):
            with self.assertRaises(ValueError):
                sample(DAY, "hrrr", 0, reader=Mock(return_value=(index, CUTOFF)))
