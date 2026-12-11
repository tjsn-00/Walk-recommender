"""analysis/merge.py 테스트 (정류장 거리 계산·병합). 실행 (루트에서): python -m unittest discover -s tests"""

import math
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import merge, scoring  # noqa: E402

try:  # 엑셀 읽기·좌표계 변환 라이브러리 (analysis/ab/requirements.txt). 없으면 그 테스트만 건너뛴다
    import openpyxl  # noqa: F401
except ImportError:
    openpyxl = None
try:
    import pyproj  # noqa: F401
except ImportError:
    pyproj = None


def m_to_lat(m: float) -> float:
    return m / 110_540.0


def m_to_lon(m: float, lat: float) -> float:
    return m / (111_320.0 * math.cos(math.radians(lat)))


# A 의 analysis/ab export 와 같은 13개 열
PLACES = pd.DataFrame(
    {
        "place_id": ["seoul-park-1", "seoul-park-2", "36110-00027", "36110-00035"],
        "name": ["서울공원1", "서울공원2", "제3호공원", "제13호공원"],
        "kind": ["park"] * 4,
        "district": ["종로구", "중구", "조치원읍", "조치원읍"],
        "lat": [37.5700, 37.5600, 36.59492364, 36.60437070],
        "lon": [126.9800, 126.9900, 127.3001104, 127.2915945],
        "area_m2": [50000.0, 30000.0, 1610.0, 1722.0],
        "tree_density": [40.0, 60.0, 11.12, 13.28],
        "pm10": [45.0, 50.0, 30.0, 30.0],
        "pm25": [22.0, 25.0, 15.0, 15.0],
        "region": ["seoul", "seoul", "jochiwon", "jochiwon"],
        "air_method": ["idw_power2", "idw_power2", "station_common", "station_common"],
        "air_observed_at_kst": ["2026-12-10T13:00"] * 4,
    }
)


class LoadBusStopsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    @unittest.skipIf(openpyxl is None, "openpyxl 없음")
    def test_seoul_xlsx_xy_columns(self):
        # 서울 열린데이터광장 형식: X좌표 = 경도, Y좌표 = 위도
        path = self.dir / "seoul.xlsx"
        pd.DataFrame({"NODE_ID": ["1", "2"], "ARS_ID": ["01001", "01002"], "정류소명": ["광화문", "시청"],
                      "X좌표": ["126.9769", "126.9780"], "Y좌표": ["37.5710", "37.5663"]}).to_excel(path, index=False)
        stops = merge.load_bus_stops(path)
        self.assertEqual(stops["stop_name"].tolist(), ["광화문", "시청"])
        self.assertAlmostEqual(stops["lat"].iloc[0], 37.5710)
        self.assertAlmostEqual(stops["lon"].iloc[0], 126.9769)

    def test_national_csv_cp949_and_bad_rows(self):
        # 공공데이터포털 형식(위도·경도), CP949 인코딩, 좌표 0·빈칸 행 섞임
        path = self.dir / "sejong.csv"
        pd.DataFrame({"정류장번호": ["A", "B", "C"], "정류장명": ["조치원역", "좌표오류", "빈칸"],
                      "위도": ["36.6010", "0", ""], "경도": ["127.2960", "0", ""], "도시명": ["세종특별시"] * 3}
                     ).to_csv(path, index=False, encoding="cp949")
        stops = merge.load_bus_stops(path)
        self.assertEqual(stops["stop_name"].tolist(), ["조치원역"])

    @unittest.skipIf(pyproj is None, "pyproj 없음")
    def test_epsg5179_is_converted(self):
        from pyproj import Transformer

        x, y = Transformer.from_crs("EPSG:4326", "EPSG:5179", always_xy=True).transform(126.9780, 37.5665)
        path = self.dir / "tm.csv"
        pd.DataFrame({"정류소명": ["시청"], "X좌표": [x], "Y좌표": [y]}).to_csv(path, index=False)
        stops = merge.load_bus_stops(path)
        self.assertAlmostEqual(stops["lat"].iloc[0], 37.5665, places=6)
        self.assertAlmostEqual(stops["lon"].iloc[0], 126.9780, places=6)

    def test_unknown_columns_lists_them(self):
        path = self.dir / "odd.csv"
        pd.DataFrame({"a": [1], "b": [2]}).to_csv(path, index=False)
        with self.assertRaises(ValueError) as ctx:
            merge.load_bus_stops(path)
        self.assertIn("있는 컬럼", str(ctx.exception))

    def test_missing_excel_package_explains_install(self):
        path = self.dir / "seoul.xlsx"
        path.write_bytes(b"")
        with mock.patch.object(merge.pd, "read_excel", side_effect=ImportError("Missing optional dependency 'openpyxl'")):
            with self.assertRaises(ValueError) as ctx:
                merge.load_bus_stops(path)
        self.assertIn("analysis/ab/requirements.txt", str(ctx.exception))

    def test_skips_points_where_buses_do_not_stop(self):
        # 실제 파일에 있는 이름·유형: 미정차, (가상), 가상정류장, 한강버스 선착장. '가상리'는 실제 지명이라 남긴다
        path = self.dir / "mixed.csv"
        pd.DataFrame({"정류소명": ["시청", "숭례문(미정차)", "(가상)법기터널1", "가상정류장1", "한강버스.잠실선착장", "가상리(당지방면)"],
                      "정류소타입": ["중앙차로", "일반차로", None, None, "한강선착장", None],
                      "Y좌표": [37.5663, 37.5600, 35.40, 36.99, 37.5189, 35.95],
                      "X좌표": [126.9780, 126.9750, 129.10, 127.93, 127.0848, 128.94]}).to_csv(path, index=False)
        stops = merge.load_bus_stops(path)
        self.assertEqual(stops["stop_name"].tolist(), ["시청", "가상리(당지방면)"])
        self.assertEqual(stops.attrs["skipped"], 4)


class NearestAndMergeTest(unittest.TestCase):
    def stops(self) -> pd.DataFrame:
        # 서울공원1 북쪽 200 m, 서울공원2 동쪽 500 m, 제3호공원 남쪽 100 m (제13호공원 근처는 없음 -> 1.1 km 떨어진 제3호 쪽 정류장)
        return pd.DataFrame(
            {
                "lat": [37.5700 + m_to_lat(200), 37.5600, 36.59492364 - m_to_lat(100)],
                "lon": [126.9800, 126.9900 + m_to_lon(500, 37.56), 127.3001104],
                "stop_name": ["정류장A", "정류장B", "정류장C"],
            }
        )

    def test_nearest_distances(self):
        d = merge.nearest_bus_stops(PLACES, self.stops()).set_index("place_id")
        self.assertAlmostEqual(d.loc["seoul-park-1", "bus_stop_m"], 200, delta=2)
        self.assertAlmostEqual(d.loc["seoul-park-2", "bus_stop_m"], 500, delta=2)
        self.assertAlmostEqual(d.loc["36110-00027", "bus_stop_m"], 100, delta=2)
        self.assertEqual(d.loc["36110-00027", "nearest_stop"], "정류장C")
        self.assertGreater(d.loc["36110-00035", "bus_stop_m"], 1000)  # 서울 정류장과 섞이지 않음

    def test_no_stop_nearby_is_missing(self):
        far = pd.DataFrame({"lat": [35.18], "lon": [129.07], "stop_name": ["부산"]})
        d = merge.nearest_bus_stops(PLACES, far)
        self.assertTrue(d["bus_stop_m"].isna().all())

    def test_stops_without_coordinates_are_ignored(self):
        stops = pd.concat([self.stops(), pd.DataFrame({"lat": [np.nan], "lon": [np.nan], "stop_name": ["좌표없음"]})], ignore_index=True)
        d = merge.nearest_bus_stops(PLACES, stops).set_index("place_id")
        self.assertNotIn("좌표없음", d["nearest_stop"].tolist())
        self.assertAlmostEqual(d.loc["seoul-park-1", "bus_stop_m"], 200, delta=2)

    def test_merge_replaces_existing_bus_stop_m(self):
        places = PLACES.assign(bus_stop_m=999.0)
        out = merge.merge_bus_stops(places, merge.nearest_bus_stops(PLACES, self.stops()))
        self.assertNotIn(999.0, out["bus_stop_m"].tolist())
        with self.assertRaises(ValueError):
            merge.merge_bus_stops(pd.concat([PLACES, PLACES.iloc[:1]]), merge.nearest_bus_stops(PLACES, self.stops()))


class RunTest(unittest.TestCase):
    def test_run_end_to_end_and_reuse_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            places_path = tmp / "places_spatial_air.csv"
            PLACES.to_csv(places_path, index=False)
            stops_path = tmp / "stops.csv"
            NearestAndMergeTest().stops().rename(columns={"lat": "위도", "lon": "경도", "stop_name": "정류장명"}).to_csv(stops_path, index=False)
            paths = dict(distances_path=tmp / "dist.csv", features_path=tmp / "features.csv", output=tmp / "scored.csv")

            scored, summary = merge.run(places_path, [stops_path], **paths)
            self.assertEqual(summary["stops"], 3)
            self.assertEqual(summary["skipped_stops"], 0)
            self.assertEqual(summary["missing_bus_stop"], [])
            self.assertEqual(summary["stale_distance"], [])
            self.assertEqual(list(scored.columns), scoring.OUTPUT_COLUMNS + scoring.OPTIONAL_COLUMNS)
            self.assertFalse(scored[["bus_stop_m", "score_access", "score_total"]].isna().any().any())
            # 지역별 접근성: 각 지역에서 정류장이 더 가까운 곳이 1점
            by_id = scored.set_index("place_id")
            self.assertEqual(by_id.loc["seoul-park-1", "score_access"], 1.0)
            self.assertEqual(by_id.loc["36110-00027", "score_access"], 1.0)
            self.assertIn("bus_stop_m", pd.read_csv(tmp / "features.csv").columns)

            # 정류장 파일 없이 다시 돌리면 저장된 거리를 쓴다
            again, summary2 = merge.run(places_path, None, **paths)
            np.testing.assert_allclose(again["score_total"], scored["score_total"])
            self.assertNotIn("stops", summary2)
            self.assertEqual(summary2["stale_distance"], [])

            # A가 장소를 새로 추가했는데 --stops 없이 돌리면: '정류장 없음'이 아니라 '거리 파일이 오래됨'으로 따로 알린다
            new = PLACES.iloc[[0]].assign(place_id="seoul-park-new", name="새공원")
            pd.concat([PLACES, new], ignore_index=True).to_csv(places_path, index=False)
            _, summary3 = merge.run(places_path, None, **paths)
            self.assertEqual(summary3["stale_distance"], ["seoul-park-new"])
            self.assertEqual(summary3["missing_bus_stop"], [])

    def test_writes_leave_no_temp_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            PLACES.to_csv(tmp / "p.csv", index=False)
            stops_path = tmp / "stops.csv"
            NearestAndMergeTest().stops().to_csv(stops_path, index=False)
            merge.run(tmp / "p.csv", [stops_path], distances_path=tmp / "d.csv", features_path=tmp / "f.csv", output=tmp / "o.csv")
            self.assertEqual(sorted(p.name for p in tmp.iterdir()), ["d.csv", "f.csv", "o.csv", "p.csv", "stops.csv"])

    def test_run_without_cache_explains(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            PLACES.to_csv(tmp / "p.csv", index=False)
            with self.assertRaises(ValueError) as ctx:
                merge.run(tmp / "p.csv", None, distances_path=tmp / "none.csv", features_path=tmp / "f.csv", output=tmp / "o.csv")
            self.assertIn("--stops", str(ctx.exception))


class WatchTest(unittest.TestCase):
    """--watch: A의 장소 결과가 바뀔 때만 다시 만든다. 기다리는 동안의 일은 가짜 sleep 으로 흉내 낸다."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.places_path = self.dir / "places_spatial_air.csv"
        self.stops_path = self.dir / "stops.csv"
        NearestAndMergeTest().stops().to_csv(self.stops_path, index=False)
        self.kw = dict(output=self.dir / "scored.csv", distances_path=self.dir / "dist.csv",
                       features_path=self.dir / "features.csv", interval=0)

    def write_places(self, df: pd.DataFrame, step: int) -> None:
        df.to_csv(self.places_path, index=False)
        stamp = 1_700_000_000_000_000_000 + step * 1_000_000_000  # 수정 시각을 확실히 다르게 (파일 시스템 시각 단위와 무관하게)
        os.utime(self.places_path, ns=(stamp, stamp))

    def run_watch(self, cycles: int, events: dict) -> int:
        sleeps = []

        def fake_sleep(_):
            sleeps.append(1)
            events.get(len(sleeps), lambda: None)()

        with mock.patch("builtins.print"):
            return merge.watch(self.places_path, [self.stops_path], cycles=cycles, sleep=fake_sleep, **self.kw)

    def test_reruns_only_when_places_file_changes(self):
        done = self.run_watch(5, {
            1: lambda: self.write_places(PLACES, 1),                    # 처음엔 파일이 없다가 A의 수집이 만든다
            3: lambda: self.write_places(PLACES.assign(pm10=80.0), 2),  # 한 시간 뒤 미세먼지가 바뀐다
        })
        self.assertEqual(done, 2)  # 파일이 생겼을 때, 바뀌었을 때 한 번씩. 그대로인 확인에서는 다시 만들지 않는다
        self.assertTrue((pd.read_csv(self.kw["output"])["pm10"] == 80.0).all())

    def test_keeps_watching_after_failure(self):
        pd.DataFrame({"a": [1]}).to_csv(self.places_path, index=False)  # 잘못된 형식의 장소 결과
        done = self.run_watch(3, {1: lambda: self.write_places(PLACES, 2)})  # 고쳐진 파일이 다시 들어온다
        self.assertEqual(done, 1)
        self.assertEqual(len(pd.read_csv(self.kw["output"])), len(PLACES))


if __name__ == "__main__":
    unittest.main()
