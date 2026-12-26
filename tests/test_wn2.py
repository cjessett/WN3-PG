import unittest
from unittest.mock import Mock, patch
import json
from wn3pg import wn2
from wn3pg.wn2_transfer import passes, profile
from tests.test_history import DAY, NOW, fixture
from wn3pg.history import extract


class Tests(unittest.TestCase):
    def test_dates(self):
        rows = list(wn2.targets())
        self.assertEqual(len(set(rows)), 2414)
        self.assertEqual(rows[0][0], "2022-01-01-d0.json")
        self.assertEqual(
            len(profile(extract(fixture(), fixture(True), DAY, 0, NOW), 0)), 10
        )

    @patch("wn3pg.wn2.store", return_value=None)
    @patch("wn3pg.wn2.field", return_value=([1.0, 2.0], 100, 4))
    def test_pilot(self, field, store):
        bucket = Mock()
        bucket.list_blobs.return_value = []
        report = wn2.run(bucket, 20)
        self.assertEqual(report["remaining"], 2394)
        self.assertEqual(report["range_bytes"], 8000)
        self.assertEqual({c.args[0] for c in store.call_args_list}, {2022, 2023})
        self.assertEqual(
            {
                json.loads(c.args[0])["offset_days"]
                for c in bucket.blob.return_value.upload_from_string.call_args_list
            },
            set((0, 1, 3, 5, 7)),
        )

    def test_gate(self):
        r = dict(
            base=dict(auc=0.7, ap=0.2, hits=3), transfer=dict(auc=0.8, ap=0.3, hits=3)
        )
        self.assertTrue(passes([r] * 5))
        r["transfer"]["ap"] = 0.19
        self.assertFalse(passes([r] * 5))
