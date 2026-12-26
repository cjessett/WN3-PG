import unittest
from datetime import date
from tests.test_hrrr import site
from tests.test_history import DAY, NOW, fixture
from wn3pg.history import extract
from wn3pg.exceptional import variants, corridor


class ExceptionalTests(unittest.TestCase):
    def test_changes_and_members(self):
        data = extract(fixture(), fixture(True), DAY, 0, NOW)
        data["rows"][3]["surface"]["temperature_2m_mean"] += 4
        x = variants(data, DAY, 0)
        self.assertEqual(x["change"][-13], 4)
        self.assertEqual(x["spread"][-4], 0)
        self.assertEqual(x["both"][-3:], x["calendar"])
        self.assertEqual(len(x["both"]), len(x["vector"]) + 27)

    def test_complete_corridor(self):
        day = date(2025, 6, 1)
        sites = {}
        for point in [
            "santa_barbara",
            "montecito",
            "carpinteria",
            "rincon",
            "casitas",
            "ojai",
        ]:
            sites[point] = site()
            for rows in sites[point].values():
                for r in rows:
                    r["point_id"] = point
        result = corridor(day, sites)
        self.assertEqual(result["corridor"][-1], 300)
        sites["ojai"]["surface"][0]["point_id"] = "rincon"
        with self.assertRaises(ValueError):
            corridor(day, sites)
        del sites["ojai"]
        self.assertIsNone(corridor(day, sites))
