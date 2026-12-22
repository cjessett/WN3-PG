import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
import xarray as xr
import zarr
from obstore.exceptions import GenericError

from tests.test_history import fixture, DAY, NOW
from wn3pg.field_cache import read_field
from wn3pg.history import extract


def timeout():
    return ExceptionGroup(
        "unhandled errors in a TaskGroup",
        [
            ExceptionGroup(
                "read",
                [
                    GenericError(
                        "Generic GCS error: HTTP error: request or response body error\nDebug source: kind: Timeout, source: TimedOut"
                    )
                ],
            )
        ],
    )


class RetryTests(unittest.TestCase):
    @patch("wn3pg.field_cache.sleep")
    def test_retry_only_failed_field(self, sleep):
        real = xr.DataArray.load
        attempts = []

        def broken(array):
            if array.name == "v_component_of_wind":
                attempts.append(zarr.config.get("async.concurrency"))
                if len(attempts) < 3:
                    raise timeout()
            return real(array)

        with patch.object(xr.DataArray, "load", broken):
            extract(fixture(), fixture(True), DAY, 0, NOW)
        self.assertEqual(attempts, [4, 2, 1])
        self.assertEqual(sleep.call_count, 2)

    @patch("wn3pg.field_cache.sleep")
    def test_zarr_resume(self, sleep):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for kind in ("surface", "air"):
                fixture(kind == "air").to_zarr(root / kind, zarr_format=2)

            def run():
                return extract(
                    *(
                        xr.open_zarr(root / k, chunks=None, decode_timedelta=True)
                        for k in ("surface", "air")
                    ),
                    DAY,
                    0,
                    NOW,
                    root / "parts",
                )

            real = xr.DataArray.load

            def broken(array):
                if array.name == "v_component_of_wind":
                    raise timeout()
                return real(array)

            with (
                patch.object(xr.DataArray, "load", broken),
                self.assertRaises(TimeoutError),
            ):
                run()
            self.assertEqual(len(list((root / "parts").glob("*.npz"))), 7)
            with patch("wn3pg.field_cache.read_field", wraps=read_field) as reader:
                r = run()
                self.assertEqual(
                    [a.args[0].name for a in reader.call_args_list],
                    ["v_component_of_wind", "temperature"],
                )
            self.assertEqual(r, extract(fixture(), fixture(True), DAY, 0, NOW))

    @patch("wn3pg.field_cache.sleep")
    def test_no_retry_on_mixed_errors(self, sleep):
        error = ExceptionGroup("mixed", [timeout(), PermissionError("denied")])
        with (
            patch.object(xr.DataArray, "load", side_effect=error),
            self.assertRaises(ExceptionGroup),
        ):
            extract(fixture(), fixture(True), DAY, 0, NOW)
        sleep.assert_not_called()
