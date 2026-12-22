import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from wn3pg import backfill as b


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.bucket = Mock()
        self.names = set()
        self.bucket.list_blobs.side_effect = lambda prefix, delimiter: [
            SimpleNamespace(name=n) for n in self.names if n.startswith(prefix)
        ]

        def blob(name):
            def upload(data, if_generation_match, **kwargs):
                self.assertEqual(if_generation_match, 0)
                self.assertNotIn(name, self.names)
                self.names.add(name)

            return SimpleNamespace(upload_from_string=upload)

        self.bucket.blob.side_effect = blob

    @patch.object(b, "store")
    @patch.object(b, "extract")
    def test_resume(self, extract, store):
        rows = list(b.targets())
        self.assertEqual(len(rows), 3590)
        self.names.add(b.cloud_cache.PREFIX + rows[0][0])
        extract.side_effect = [b.UnavailableCycle("missing"), {}, TimeoutError()]
        with self.assertRaises(TimeoutError):
            b.run(self.bucket)
        self.assertIn(b.PREFIX + rows[1][0] + ".missing", self.names)
        self.assertIn(b.PREFIX + rows[2][0], self.names)
        extract.reset_mock()
        extract.side_effect = None
        extract.return_value = {}
        result = b.run(self.bucket)
        self.assertEqual(result["saved"], 20)
        self.assertEqual(result["remaining"], 3567)
        self.assertEqual(extract.call_count, 20)
        self.assertEqual(extract.call_args_list[0].args[2:4], rows[3][1:])

    @patch.object(b, "store")
    def test_complete_skips_weather(self, store):
        self.names.update(b.PREFIX + name for name, *_ in b.targets())
        self.assertEqual(b.run(self.bucket)["attempted"], 0)
        store.assert_not_called()

    @patch("builtins.print")
    @patch.object(b, "store")
    @patch.object(b, "extract", return_value={})
    def test_explicit_limits(self, extract, store, log):
        for invalid in (-1, 0, 501):
            with self.assertRaises(ValueError):
                b.run(self.bucket, invalid)
        store.assert_not_called()
        for limit in (200, 500):
            self.assertEqual(b.run(self.bucket, limit)["saved"], limit)
        self.assertEqual(extract.call_count, 700)
