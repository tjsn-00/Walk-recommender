import io
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

import numpy as np
import pandas as pd

from analysis import air, spatial


NOW = pd.Timestamp("2026-12-04 16:15", tz=air.KST)


def response(payload):
    return io.BytesIO(json.dumps(payload).encode())


class AirWeekTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.places = spatial.load_places().assign(tree_density=[11.12, 13.28, 2.81, np.nan])

    def readings(self, rows):
        path = self.root / "input.csv"
        pd.DataFrame(rows, columns=["station", "time", *air.PM]).to_csv(path, index=False)
        return air.load_station_measurements(path)

    def refresh(self, rows, now=NOW):
        return air.refresh(self.readings(rows), self.places, now, self.root, self.root / "scored.csv")

    def test_api_pages_flags_and_key_encoding(self):
        def page(hour, flag):
            return response({"response": {"header": {"resultCode": "00"}, "body": {
                "totalCount": 2, "items": [{"dataTime": f"2026-12-04 {hour}:00",
                           "pm10Value": "20", "pm25Value": "11", "pm25Flag": flag}]}}})
        with patch.object(air, "urlopen", side_effect=[page(16, "장비점검"), page(15, None)]) as fetch:
            df = air.load_station_measurements(key="example%2B%2F%3D")
        self.assertEqual(df.pm10.tolist(), [20, 20])
        self.assertTrue(pd.isna(df.pm25.iloc[0]))
        params = parse_qs(urlsplit(fetch.call_args.args[0]).query)
        self.assertEqual(params["pageNo"], ["2"])
        self.assertEqual(params["serviceKey"], ["example+/="])

    def test_168_kst_hours_midnight_gaps_and_future(self):
        source = self.readings([(air.STATION, "2026-11-27 16:00", 99, 99),
                    (air.STATION, "2026-11-27 17:00", 0, 0),
                    (air.STATION, "2026-12-03 24:00", 10, "-"),
                    (air.STATION, "2026-12-04 17:00", 98, 98)])
        df = air.hourly_window(source, NOW.tz_convert("UTC"))
        self.assertEqual(len(df), 168)
        self.assertEqual(df.pm10.count(), 2)
        self.assertEqual(df.pm25.count(), 1)
        self.assertEqual(df.iloc[0].pm10, 0)
        self.assertEqual(df.loc["2026-12-04 00:00", "pm10"], 10)

    def test_conflicting_time_rejected(self):
        with self.assertRaises(ValueError):
            self.readings([(air.STATION, "2026-12-03 24:00", 2, 1),
                           (air.STATION, "2026-12-04 00:00", 3, 1)])

    def test_official_error_does_not_expose_key(self):
        with patch.object(air, "urlopen", return_value=response({"response": {"header": {"resultCode": "30"}}})):
            with self.assertRaisesRegex(ValueError, "코드 30") as error:
                air.fetch_station("private-test")
            self.assertNotIn("private-test", str(error.exception))

    def test_fresh_and_stale_access_and_profile(self):
        first = self.places.iloc[:1][["place_id"]].assign(bus_stop_m=333)
        first.to_csv(self.root / "places_features.csv", index=False)
        rows = [(air.STATION, "2026-12-03 16:00", 22, 16),
                (air.STATION, "2026-12-04 16:00", 44, 30)]
        _, scored = self.refresh(rows)
        self.assertEqual(len(scored), 4)
        self.assertTrue(scored.pm25.eq(30).all())
        self.assertEqual(scored.bus_stop_m.iloc[0], 333)
        profile = pd.read_csv(self.root / "air_hour_profile.csv").set_index("hour_kst")
        self.assertEqual((profile.loc[16, "pm10_count"], profile.loc[16, "pm10_mean"]), (2, 33))
        _, stale = self.refresh(rows, NOW + pd.Timedelta(hours=3))
        self.assertTrue(stale[air.PM].isna().all().all())
        _, empty = self.refresh(rows, NOW + pd.Timedelta(days=8))
        self.assertTrue(empty.score_air.isna().all())

    def test_multistation_same_hour_only(self):
        rows = [(air.STATION,"2026-12-04 16:00",20,10),
                ("두번째","2026-12-04 16:00",40,20), ("두번째","2026-12-04 15:00",100,100)]
        frame = self.readings(rows)
        frame["lat"] = [self.places.lat.iloc[0],36.70,36.70]
        frame["lon"] = [self.places.lon.iloc[0],127.31,127.31]
        _, scores = air.refresh(frame, self.places, NOW, self.root, self.root / "out.csv")
        self.assertEqual(scores.pm10.iloc[0], 20)
        self.assertTrue(scores.pm10.between(20,40).all())

    def test_backend_reads_new_file_and_expires_old_pm(self):
        from backend import main
        now = pd.Timestamp.now(tz=air.KST).floor("h").tz_localize(None)
        path = self.root / "scored.csv"
        dummy = self.places.assign(pm10=33, pm25=20, bus_stop_m=100)
        scored = air.build_places_scored(dummy)
        scored["air_observed_at_kst"] = now
        base_ns = time.time_ns()

        def write(step):
            # 백엔드는 수정 시각·크기가 바뀌어야 파일을 다시 읽는다. 같은 크기 파일을 아주 짧은 간격으로 다시 쓰면
            # 수정 시각까지 같게 찍힐 수 있어(파일 시스템 시각 단위) 테스트가 가끔 실패했다.
            # 실제로는 한 시간 간격으로 쓰므로, 테스트에서만 수정 시각을 1초씩 벌린다.
            air.write_csv(scored, path)
            stamp = base_ns + step * 1_000_000_000
            os.utime(path, ns=(stamp, stamp))

        with patch.dict("os.environ", {"PLACES_PATH": str(path), "AIRKOREA_SERVICE_KEY": ""}):
            write(0)
            self.assertTrue(main.current_places().pm10.eq(33).all())
            scored["pm10"] = 42
            write(1)
            self.assertTrue(main.current_places().pm10.eq(42).all())
            scored["air_observed_at_kst"] = now - pd.Timedelta(hours=4)
            write(2)
            self.assertTrue(main.current_places().score_air.isna().all())

    def test_model_is_separate(self):
        payload = {"utc_offset_seconds":32400,"latitude":36.6,"longitude":127.3,
                   "hourly_units":{"pm10":"µg/m³","pm2_5":"μg/m³"},
                   "hourly":{"time":["2026-12-04T16:00","2026-12-04T17:00"],
                             "pm10":[40,90],"pm2_5":[20,45]}}
        with patch.object(air, "urlopen", return_value=response(payload)):
            model = air.fetch_model_week(NOW, self.root)
        self.assertEqual((len(model),model.pm10.count(),model.pm10.iloc[-1]),(168,1,40))
        self.assertEqual([p.name for p in self.root.iterdir()], ["air_week_model.csv"])

    def test_trail_inventory_scope(self):
        trees = pd.DataFrame({"lat":[0], "lon":[0], "시군구별가로수번호":["A"]})
        result = spatial.spatial_features(spatial.load_places(), trees)
        trail = result[result.kind.eq("trail")].iloc[0]
        self.assertEqual(trail.registered_tree_count,0)
        self.assertTrue(pd.isna(trail.tree_density))
        self.assertEqual(trail.tree_scope,"출발점 반경 300m")
