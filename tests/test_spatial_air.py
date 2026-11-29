"""analysis/spatial.py(A), air.py(B), pipeline.py 테스트. 실행 (루트에서): python -m unittest discover -s tests"""

import math
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import air, demo_data, pipeline, scoring, spatial  # noqa: E402

LAT0, LON0 = 36.6010, 127.2960
M_LAT = 110_540.0
M_LON = 111_320.0 * math.cos(math.radians(LAT0))


def north(m: float) -> float:
    return LAT0 + m / M_LAT


def east(m: float) -> float:
    return LON0 + m / M_LON


class SpatialTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_load_places_korean_columns(self):
        pd.DataFrame(
            {"관리번호": ["P1", "P2", "BAD"], "공원명": ["가", "나", "좌표오류"], "소재지지번주소": ["세종특별자치시 조치원읍 신흥리 1", "세종특별자치시 연서면 2", None],
             "위도": [LAT0, north(500), 0], "경도": [LON0, LON0, 0], "공원면적": ["10000", "", "5"]}
        ).to_csv(self.dir / "parks.csv", index=False, encoding="utf-8-sig")
        pd.DataFrame({"산책로명": ["길"], "위도": [north(-300)], "경도": [east(200)]}).to_csv(self.dir / "trails.csv", index=False)
        places = spatial.load_places(self.dir / "parks.csv", self.dir / "trails.csv")
        self.assertEqual(list(places.columns), spatial.PLACE_COLUMNS)
        self.assertEqual(list(places["place_id"]), ["P1", "P2", "T001"])  # 좌표 0 인 행은 버림
        self.assertEqual(list(places["district"][:2]), ["조치원읍", "연서면"])
        self.assertEqual(list(places["kind"]), ["park", "park", "trail"])
        self.assertTrue(math.isnan(places["area_m2"].iloc[1]))

    def test_tree_density_counts_only_band(self):
        # 면적 π·100² -> 안쪽 반경 100 m, 바깥 400 m
        places = pd.DataFrame({"lat": [LAT0], "lon": [LON0], "area_m2": [math.pi * 100**2]})
        trees = pd.DataFrame({"lat": [north(50), north(150), north(390), north(450)], "lon": [LON0] * 4})
        d = spatial.tree_density(places, trees, 300)
        band_ha = math.pi * (400**2 - 100**2) / 10_000
        self.assertAlmostEqual(d.iloc[0], 2 / band_ha)  # 150 m, 390 m 두 그루만

    def test_load_trees_drops_bad_coords(self):
        pd.DataFrame({"위도": [LAT0, "", 999], "경도": [LON0, LON0, LON0]}).to_csv(self.dir / "t.csv", index=False)
        self.assertEqual(len(spatial.load_trees(self.dir / "t.csv")), 1)


class AirTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "air.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, rows):
        pd.DataFrame(rows, columns=["측정소명", "위도", "경도", "측정일시", "PM10", "PM2.5"]).to_csv(self.path, index=False)
        return air.load_station_measurements(self.path)

    def test_airkorea_format(self):
        s = self.write([["A", LAT0, LON0, "2026-10-01 23:00", "30", "15"], ["A", LAT0, LON0, "2026-10-01 24:00", "-", "-1"]])
        self.assertEqual(s["time"].iloc[1], pd.Timestamp("2026-10-02 00:00"))
        self.assertTrue(s[["pm10", "pm25"]].iloc[1].isna().all())  # '-' 와 음수는 결측

    def test_coverage_rule(self):
        rows = [["A", LAT0, LON0, f"2026-10-01 {h:02d}:00", "40", "20"] for h in range(1, 13)]
        rows += [["B", north(1000), LON0, f"2026-10-01 {h:02d}:00", "40" if h <= 6 else "-", "20"] for h in range(1, 13)]
        means = air.station_means(self.write(rows)).set_index("station")
        self.assertEqual(means.loc["A", "pm10"], 40)
        self.assertTrue(math.isnan(means.loc["B", "pm10"]))  # 6/12 = 50% < 75%
        self.assertEqual(means.loc["B", "pm25"], 20)

    def test_idw(self):
        rows = [["A", LAT0, east(-1000), "2026-10-01 01:00", "20", "10"], ["B", LAT0, east(1000), "2026-10-01 01:00", "40", "30"]]
        stations = self.write(rows)
        places = pd.DataFrame({"lat": [LAT0, LAT0, LAT0], "lon": [LON0, east(-1000), east(500)]})
        est = air.estimate_pm(places, stations)
        self.assertAlmostEqual(est["pm25"].iloc[0], 20, places=6)  # 가운데 = 평균
        self.assertAlmostEqual(est["pm25"].iloc[1], 10, places=6)  # 측정소 위치 = 그 값
        w_a, w_b = 1 / 1500**2, 1 / 500**2
        self.assertAlmostEqual(est["pm25"].iloc[2], (10 * w_a + 30 * w_b) / (w_a + w_b), places=1)
        self.assertAlmostEqual(est["nearest_station_km"].iloc[0], 1.0, places=2)

    def test_period_filter(self):
        rows = [["A", LAT0, LON0, "2026-09-30 12:00", "100", "90"], ["A", LAT0, LON0, "2026-10-01 12:00", "20", "10"]]
        means = air.station_means(self.write(rows), start="2026-10-01")
        self.assertEqual(means["pm25"].iloc[0], 10)


class PipelineTest(unittest.TestCase):
    def test_demo_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            demo_data.generate(raw, seed=7)
            out = pipeline.run(raw, Path(tmp) / "out.csv", Path(tmp) / "features.csv")
            features = pd.read_csv(Path(tmp) / "features.csv")
        self.assertEqual(list(out.columns), scoring.OUTPUT_COLUMNS)
        self.assertEqual(len(out), 24)
        self.assertFalse(out[["tree_density", "pm10", "pm25", "bus_stop_m", "score_total"]].isna().any().any())
        self.assertTrue(out["score_total"].between(0, 1).all())
        self.assertIn("nearest_station_km", features.columns)

    def test_demo_is_deterministic(self):
        with tempfile.TemporaryDirectory() as tmp:
            a = demo_data.generate(Path(tmp) / "a", seed=3)
            b = demo_data.generate(Path(tmp) / "b", seed=3)
            for name in a:
                self.assertEqual(a[name].read_bytes(), b[name].read_bytes(), name)

    def test_sample_is_demo_output(self):
        """백엔드 샘플은 `pipeline --demo --write-sample` 결과와 같아야 한다."""
        with tempfile.TemporaryDirectory() as tmp:
            raw = Path(tmp) / "raw"
            demo_data.generate(raw)
            out = pipeline.run(raw, Path(tmp) / "out.csv", Path(tmp) / "f.csv")
        sample = pd.read_csv(pipeline.SAMPLE_PATH)
        np.testing.assert_allclose(sample["score_total"], out["score_total"])
        self.assertEqual(list(sample["place_id"]), list(out["place_id"]))


if __name__ == "__main__":
    unittest.main()
