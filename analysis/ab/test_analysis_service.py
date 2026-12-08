from datetime import datetime
from pathlib import Path
import tempfile
import unittest
from analysis.ab.collect import save_station, stamp
from analysis.ab.db import connect
from analysis.ab.metrics import KST, air_result, profile
from analysis.ab.spatial import tree_context


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.db = self.enterContext(
            connect(initialize=True, local_path=Path(self.folder.name) / "test.db")
        )
        self.db.many(
            "INSERT INTO ab_region VALUES(?,?)",
            [("jochiwon", "조치원"), ("seoul", "서울")],
        )
        self.now = stamp("2026-12-04 24:00")
        self.point = {"region": "jochiwon", "lon": 127.3, "lat": 36.6}

    def save(self, region, name, v, meta=None):
        obs = {"dataTime": "2026-12-04 24:00", "pm10Value": "31", "pm25Value": v}
        save_station(self.db, region, name, [obs], meta or {}, self.now)

    def test_weekly_overlap_corrected_flags(self):
        self.save("jochiwon", "조치원읍", "20")
        self.save("jochiwon", "조치원읍", "21")
        self.assertEqual(self.db.one("SELECT COUNT(*) AS n FROM ab_hour")["n"], 1)
        self.assertEqual(self.now, stamp("2026-12-05 00:00"))
        a = air_result(self.db, self.point, "live", self.now)
        self.assertEqual(a["values"]["pm25"]["value"], 21)
        self.assertFalse(
            air_result(self.db, self.point, "live", self.now + 3 * 3600)["values"]
        )
        self.assertEqual(
            profile(self.db, "jochiwon", "live", "조치원읍", self.now)["hours"][0][
                "pm25"
            ]["valid_hours"],
            1,
        )
        save_station(
            self.db,
            "jochiwon",
            "조치원읍",
            [
                {
                    "dataTime": "2026-12-05 00:00",
                    "pm10Flag": "통신장애",
                    "pm10Value": "9",
                    "pm25Value": "-",
                }
            ],
            {},
            self.now,
        )
        self.assertIsNone(self.db.one("SELECT pm10 FROM ab_hour")["pm10"])

    def test_two_stations_same_hour_without_archive_leakage(self):
        self.point.update(region="seoul", lat=37.5, lon=127)
        self.save("seoul", "A", 10, {"dmX": 37.5, "dmY": 126.99})
        self.assertFalse(air_result(self.db, self.point, "live", self.now)["values"])
        self.save("seoul", "B", 30, {"dmX": 37.5, "dmY": 127.01})
        self.assertEqual(
            air_result(self.db, self.point, "live", self.now)["values"]["pm25"][
                "value"
            ],
            20,
        )
        self.assertFalse(air_result(self.db, self.point, "archive", self.now)["values"])

    def test_full_line_buffer_missing_inventory_and_absent_district(self):
        p = {
            "region": "seoul",
            "district": "A",
            "kind": "link",
            "wkt": "LINESTRING(0 0,0 90,100 90)",
            "length_m": 190,
        }
        self.assertIsNone(tree_context(self.db, p, 10)["count"])
        self.db.sql("INSERT INTO ab_inventory VALUES('seoul','서울시','위치')")
        self.assertIsNone(tree_context(self.db, p, 10)["count"])
        self.db.sql("INSERT INTO ab_tree_district VALUES('seoul','A',4)")
        self.db.many(
            "INSERT INTO ab_tree VALUES('seoul',?,?,?)",
            [("1", 91, 97), ("2", 4, 0), ("3", 95, 50), ("1", 91, 95)],
        )
        self.assertEqual(tree_context(self.db, p, 10)["count"], 2)
