from contextlib import redirect_stdout
from io import StringIO
import unittest

from wn3pg.wn2_probe import inspect, arrays, ROOT, PERIODS


class ProbeTests(unittest.TestCase):
    def test_v2(self):
        data = {"metadata": {
            "temperature/.zarray": {"shape": [24], "chunks": [6]},
            "temperature/.zattrs": {"_ARRAY_DIMENSIONS": ["time"], "units": "K"},
        }}
        self.assertEqual(arrays("", data)["temperature"], [["time"], [24], [6], "K"])

    def test_array_does_not_descend_into_chunks(self):
        root = ROOT + PERIODS[0] + "/"
        store = root + "predictions.zarr/"
        table = {
            (root, True): {"prefixes": [store]},
            (store, True): {"prefixes": [store + "c/"], "items": [{"name": store + "zarr.json"}]},
            (store + "zarr.json", False): {"node_type": "array", "shape": [1]},
        }
        with redirect_stdout(StringIO()):
            inspect(PERIODS[0], lambda path, listing=False: table.pop((path, listing)))
        self.assertFalse(table)
