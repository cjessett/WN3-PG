import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch

import xarray as xr
from obstore.exceptions import GenericError

from tests.test_history import DAY, NOW, fixture
from wn3pg.history import extract, store


def body_timeout():
    return GenericError(
        "Generic GCS error: HTTP error: request or response body error\nDebug source: kind: Timeout, source: TimedOut"
    )


class StoreTests(unittest.TestCase):
    @patch("wn3pg.field_cache.sleep")
    def test_open_and_index_retry(self, sleep):
        original = xr.open_zarr
        calls = []
        attempts = []
        with TemporaryDirectory() as tmp:
            fixture(True).to_zarr(tmp, zarr_format=2)

            def open_local(_, **kwargs):
                calls.append(kwargs.pop("group"))
                self.assertFalse(kwargs["create_default_indexes"])
                if len(calls) == 1:
                    raise body_timeout()
                return original(tmp, **kwargs)

            real = xr.Variable.load

            def load(v, **kwargs):
                attempts.append(v.dims)
                if v.dims == ("lead_time",) and attempts.count(v.dims) == 1:
                    raise body_timeout()
                return real(v, **kwargs)

            with (
                patch("xarray.open_zarr", side_effect=open_local),
                patch.object(xr.Variable, "load", load),
            ):
                air = store(True)
            self.assertEqual(calls, ["res_0p25"] * 2)
            self.assertEqual(attempts.count(("lead_time",)), 2)
            self.assertEqual(attempts.count(("init_time",)), 1)
            self.assertEqual(sleep.call_count, 2)
            self.assertEqual(
                extract(fixture(), air, DAY, 0, NOW),
                extract(fixture(), fixture(True), DAY, 0, NOW),
            )

    @patch("wn3pg.field_cache.sleep")
    def test_cycle_retries(self, sleep):
        data = fixture()
        failed = data.variables["is_processed"].attrs
        failed["test_flag"] = True
        real = xr.Variable.load

        def load(v, **kwargs):
            if v.attrs.pop("test_flag", False):
                raise body_timeout()
            return real(v, **kwargs)

        with patch.object(xr.Variable, "load", load):
            extract(data, fixture(True), DAY, 0, NOW)
        sleep.assert_called_once()

    @patch("wn3pg.field_cache.sleep")
    def test_denied_is_not_retried(self, sleep):
        with (
            patch("wn3pg.history._open_store", side_effect=PermissionError()),
            self.assertRaises(PermissionError),
        ):
            store(False)
        sleep.assert_not_called()
