from datetime import UTC, date, datetime
import unittest
from unittest.mock import patch
import json
import numpy as np
import xarray as xr

from wn3pg.history import AIR, SURFACE, MissingWeather, extract, plan, load_field
from wn3pg.harmonize import pressure_features

NOW = datetime(2026, 12, 22, tzinfo=UTC)
DAY = date(2026, 12, 6)


def fixture(air=False):
    coords = dict(
        init_time=[np.datetime64("2026-12-06T12:00")],
        lead_time=np.arange(1, 13).astype("timedelta64[h]"),
        lat=[34.5],
        lon=[240.25],
    )
    if air:
        coords.update(level=[850, 700], sample=np.arange(64))
    shape = tuple(len(x) for x in coords.values())
    fields = {k: (tuple(coords), np.ones(shape)) for k in (AIR if air else SURFACE)}
    ds = xr.Dataset(fields, coords=coords)
    ds["is_processed"] = ("init_time", [1])
    ds["max_lead_hours"] = ("init_time", np.array([360], dtype="timedelta64[h]"))
    if air:
        ds.geopotential.values[..., 0, :] = 1500 * 9.80665
        ds.geopotential.values[..., 1, :] = 3000 * 9.80665
        ds.temperature.values[..., 0, :] = 290
        ds.temperature.values[..., 1, :] = 281
        ds.u_component_of_wind.values[:, 5, ...] = 3
        ds.u_component_of_wind.values[:, 11, ...] = 9
    return ds


class HistoryTests(unittest.TestCase):
    def test_grid_and_pressure(self):
        data = extract(fixture(), fixture(True), DAY, 0, NOW)
        json.dumps(data, allow_nan=False)
        self.assertEqual(data["rows"][3]["valid_utc"], "2026-12-06T19:00:00Z")
        self.assertEqual(data["rows"][3]["profile"][0]["u_mps"], 4)
        self.assertAlmostEqual(data["rows"][3]["features"]["lapse_850_700_c_km"], 6)
        self.assertEqual(
            len(data["native_pressure"]["fields"]["temperature"][0][0]), 64
        )
        self.assertIsNone(data["available_utc"])

    def test_dst_and_offsets(self):
        init, _, leads, steps = plan(date(2026, 7, 1), 3, NOW)
        self.assertEqual(init.date(), date(2026, 6, 28))
        self.assertEqual(leads[11], 78)
        self.assertEqual(steps, [78, 84])
        with self.assertRaises(ValueError):
            plan(NOW.date(), 0, NOW)

    def test_missing_surface(self):
        bad = fixture()
        bad[SURFACE[0]].values[:, 6, ...] = np.nan
        with self.assertRaises(MissingWeather) as caught:
            extract(bad, fixture(True), DAY, 0, NOW)
        message = str(caught.exception)
        self.assertIn("surface temperature_2m_mean", message)
        self.assertIn("lead_hours=[7]", message)
        self.assertIn("2026-12-06T11:00:00-08:00", message)

    def test_transient_gap(self):
        calls = []

        def read(array, *args):
            calls.append(array.name)
            if len(calls) == 1:
                return np.full(array.shape, np.nan)
            return load_field(array, *args)

        with patch("wn3pg.history.load_field", side_effect=read):
            result = extract(fixture(), fixture(True), DAY, 0, NOW)
        self.assertEqual(calls, [SURFACE[0], *SURFACE, *AIR])
        json.dumps(result, allow_nan=False)

    def test_missing_data(self):
        bad = fixture(True)
        bad.temperature.values[:, 5, ...] = np.nan
        with self.assertRaises(MissingWeather):
            extract(fixture(), bad, DAY, 0, NOW)
        bad = fixture()
        bad.is_processed.values[:] = 0
        with self.assertRaises(ValueError):
            extract(bad, fixture(True), DAY, 0, NOW)
        self.assertTrue(all(v is None for v in pressure_features(None).values()))


class ProgressTests(unittest.TestCase):
    def test_authorization_is_cached_and_hidden(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        from wn3pg import history

        out = StringIO()
        with (
            patch.object(history, "_cached", None),
            patch.object(
                history.subprocess, "check_output", return_value="private-fixture"
            ) as command,
            redirect_stdout(out),
        ):
            with history.stage("authorization"):
                history.credentials()
                history.credentials()
            self.assertEqual(command.call_count, 1)
            self.assertEqual(command.call_args.kwargs["timeout"], 30)
        self.assertNotIn("private-fixture", out.getvalue())
        self.assertIn("Finished authorization", out.getvalue())

    def test_read_failure_names_stage(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from wn3pg.history import stage

        out = StringIO()
        with redirect_stdout(out), self.assertRaises(ValueError):
            with stage("sample"):
                raise ValueError("unavailable")
        self.assertIn("Starting sample", out.getvalue())
        self.assertNotIn("Finished sample", out.getvalue())


class MemberCredentialsTests(unittest.TestCase):
    def test_members_use_cloud_reader(self):
        from wn3pg.history import _refresh
        with patch.dict("os.environ", CLOUD_RUN_JOB="wn3pg-members"), patch(
            "wn3pg.history.cloud_cache.refresh_source"
        ) as reader, patch("subprocess.check_output") as shell:
            self.assertIs(_refresh(), reader.return_value)
            reader.assert_called_once_with()
            shell.assert_not_called()
