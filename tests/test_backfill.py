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

    @patch.object(b, "store")
    @patch.object(b, "extract")
    def test_missing_weather(self, extract, store):
        gap = b.MissingWeather("surface field unavailable")
        extract.side_effect = [gap] + [{} for _ in range(19)]
        result = b.run(self.bucket)
        name = next(b.targets())[0]
        self.assertEqual(result["saved"], 19)
        self.assertEqual(result["unavailable_reasons"], {name: str(gap)})
        self.assertNotIn(b.PREFIX + name, self.names)
        self.assertIn(b.PREFIX + name + ".missing", self.names)
        extract.side_effect = gap
        with self.assertRaisesRegex(RuntimeError, "Five consecutive"):
            b.run(self.bucket)
        self.assertEqual(len(self.names), 24)
        extract.side_effect = ValueError("Expected 64 members")
        with self.assertRaisesRegex(ValueError, "Expected 64"):
            b.run(self.bucket)

    @patch("builtins.print")
    @patch.object(b, "store")
    @patch.object(b, "extract", return_value={})
    def test_finish(self, extract, store, log):
        with self.assertRaises(RuntimeError):
            b.run(self.bucket, 3200)
        store.assert_not_called()
        rows = list(b.targets())
        self.names.update(b.PREFIX + name for name, *_ in rows[:391])
        self.names.add(b.PREFIX + rows[391][0] + ".missing")
        result = b.run(self.bucket, 3200)
        self.assertEqual(result["saved"], 3198)
        self.assertEqual(result["remaining"], 0)
        self.assertEqual(b.run(self.bucket, 3200)["attempted"], 0)
        self.assertEqual(extract.call_count, 3198)

    @patch.object(b, "store")
    def test_route_guards(self, store):
        with self.assertRaisesRegex(RuntimeError, "3573"):
            b.run(self.bucket, 20, route=True)
        rows = list(b.targets())[:3573]
        self.names.update(b.PREFIX + name for name, *_ in rows)
        with self.assertRaisesRegex(RuntimeError, "pilot"):
            b.run(self.bucket, 3600, route=True)
        self.names.update(b.corridor.PREFIX + name for name, *_ in rows)
        self.assertEqual(b.run(self.bucket, 3600, route=True)["attempted"], 0)
        store.assert_not_called()

    @patch("builtins.print")
    @patch.object(b.corridor, "extract", return_value={})
    @patch.object(b.corridor, "west_geometry", return_value=[240.0])
    @patch.object(b, "store")
    def test_west_is_independent(self, store, geometry, extract, log):
        rows = list(b.targets())[:3573]
        self.names.update(b.PREFIX + name for name, *_ in rows)
        self.names.update(b.corridor.PREFIX + name for name, *_ in rows)
        self.bucket.list_blobs.side_effect = lambda prefix, delimiter: [
            SimpleNamespace(name=n, download_as_bytes=lambda: b"{}")
            for n in self.names if n.startswith(prefix)
        ]
        with self.assertRaisesRegex(RuntimeError, "pilot"):
            b.run(self.bucket, 3600, west=True)
        self.assertEqual(b.run(self.bucket, west=True)["saved"], 20)
        self.assertEqual(extract.call_count, 20)
        self.assertTrue(extract.call_args.kwargs["west"])
        self.assertIn(b.corridor.WEST_PREFIX + rows[0][0], self.names)
