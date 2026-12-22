import json
import unittest
from pathlib import Path
from wn3pg.compare import compare
from wn3pg.harmonize import pressure_features


class ComparisonTests(unittest.TestCase):
    def test_saved_reference(self):
        ref = json.loads(Path("wn3pg/reference/2026-12-06.json").read_text())
        p = [
            dict(pressure_hpa=850, height_m=1500, temp_k=290, u_mps=3, v_mps=4),
            dict(pressure_hpa=700, height_m=3000, temp_k=281, u_mps=0, v_mps=2),
        ]
        r = dict(
            hour=11,
            valid_utc="2026-12-06T19:00:00Z",
            lead_hours=7,
            profile=p,
            features=pressure_features(p),
        )
        data = dict(
            format="wn3pg-sb-v1",
            date=ref["date"],
            init_utc="2026-12-06T12:00:00Z",
            rows=[r],
        )
        rows = compare(data, ref)
        self.assertEqual(len(rows), 8)
        self.assertAlmostEqual(rows[0][-1], 5 - 3.32250636)
        r["lead_hours"] = 6
        with self.assertRaises(ValueError):
            compare(data, ref)
