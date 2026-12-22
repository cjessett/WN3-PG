import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import chdir
from unittest.mock import patch, Mock

from wn3pg import cloud_cache as cache


class CacheTests(unittest.TestCase):
    def test_no_cloud_writes_locally(self):
        with (
            patch.dict(os.environ, {}, clear=True),
            patch.object(cache, "bucket") as remote,
        ):
            cache.save(Path("data/wn3/sample.json"))
            cache.restore({}, [])
            remote.assert_not_called()

    def test_path_boundaries(self):
        for name in (
            "ridgecast-wn3.json",
            "data/wn3/../other.json",
            "data/wn3/file.txt",
        ):
            with self.assertRaises(ValueError):
                cache.key(Path(name))

    @patch.dict(os.environ, {"CLOUD_RUN_JOB": "wn3pg-pilot"})
    @patch.object(cache, "bucket")
    def test_restore_and_save(self, bucket):
        a, b = [cache.ROOT / f"{d}.json" for d in ("a", "b")]
        field = b.with_suffix(".fields") / "temperature.npz"

        def blob(path):
            obj = Mock()
            obj.name = cache.key(path)
            obj.generation = 4
            obj.download_to_filename.side_effect = lambda file, if_generation_match: (
                Path(file).write_bytes(b"cached")
            )
            return obj

        complete, partial, ignored = [
            blob(path)
            for path in (a, field, a.with_suffix(".fields") / "temperature.npz")
        ]
        bucket.return_value.list_blobs.return_value = [complete, partial, ignored]
        mask = os.umask(0o077)
        self.addCleanup(os.umask, mask)
        with TemporaryDirectory() as folder, chdir(folder):
            cache.restore({0: a, 1: b}, ["temperature"])
            self.assertEqual(a.read_bytes(), b"cached")
            self.assertEqual(field.read_bytes(), b"cached")
            ignored.download_to_filename.assert_not_called()
            self.assertFalse(b.exists())
            with patch.dict(
                "sys.modules",
                {"google.api_core.exceptions": Mock(PreconditionFailed=ValueError)},
            ):
                cache.save(field)
            bucket.return_value.blob.assert_called_once_with(
                "wn3pg/pilot-v1/b.fields/temperature.npz"
            )
            bucket.return_value.blob.return_value.upload_from_filename.assert_called_once_with(
                str(field), if_generation_match=0
            )
