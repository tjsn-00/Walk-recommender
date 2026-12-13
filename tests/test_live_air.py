"""backend/live_air.py 테스트: 에어코리아 실시간 관측으로 장소별 미세먼지를 다시 추정한다.

실제 API 대신 가짜 응답을 쓴다. 실행 (루트에서): python -m unittest discover -s tests
"""

import http.client
import io
import json
import math
import os
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# 백엔드를 불러오기 전에: 샘플 데이터를 쓰고, 개발자 PC의 backend/.env 인증키로 실제 API를 부르지 않게 한다
os.environ["PLACES_PATH"] = str(ROOT / "backend" / "sample" / "places_scored.sample.csv")
os.environ["AIRKOREA_SERVICE_KEY"] = ""

from analysis.ab import collect  # noqa: E402
from analysis.ab.metrics import blend, distance  # noqa: E402
from analysis.scoring import air_score  # noqa: E402
from backend import live_air  # noqa: E402
from backend import main  # noqa: E402

KST = timezone(timedelta(hours=9))
STATIONS = {  # 측정소 목록 (dmX = 위도, dmY = 경도)
    "서울": [
        {"stationName": "중구", "mangName": "도시대기", "dmX": "37.5642", "dmY": "126.9750"},
        {"stationName": "종로구", "mangName": "도시대기", "dmX": "37.5720", "dmY": "127.0050"},
        {"stationName": "용산구", "mangName": "도시대기", "dmX": "37.5400", "dmY": "127.0040"},
        {"stationName": "도산대로", "mangName": "도로변대기", "dmX": "37.5180", "dmY": "127.0290"},
    ],
    "세종": [
        {"stationName": "조치원읍", "mangName": "도시대기", "dmX": "36.6015", "dmY": "127.2950"},
        {"stationName": "아름동", "mangName": "도시대기", "dmX": "36.5120", "dmY": "127.2480"},
    ],
}


def readings(hour: str) -> dict:
    """시도별 실시간 측정정보. 용산구 PM10 은 점검 중, 도로변대기·다른 동 측정소는 쓰지 않아야 한다."""
    def row(name, pm10, pm25, mang="도시대기", pm10_flag=None):
        return {"stationName": name, "mangName": mang, "dataTime": hour, "pm10Value": pm10, "pm25Value": pm25,
                "pm10Flag": pm10_flag, "pm25Flag": None}
    return {
        "서울": [row("중구", "40", "20"), row("종로구", "60", "30"), row("용산구", "-", "25", pm10_flag="점검및교정"),
                 row("도산대로", "200", "150", mang="도로변대기")],
        "세종": [row("조치원읍", "35", "18"), row("아름동", "10", "5")],
    }


class CutResponse(io.BytesIO):
    """읽는 중에 연결이 끊긴 응답."""

    def read(self, *args):
        raise http.client.IncompleteRead(self.getvalue())


class FakePortal:
    """공공데이터포털 흉내. 서비스별 호출 수를 센다.

    fail: 모든 호출 실패, broken: 이 서비스만 실패, cut: 응답이 중간에 끊김
    """

    def __init__(self, hour: str, fail: bool = False, broken=(), cut: bool = False):
        self.hour, self.fail, self.broken, self.cut, self.calls = hour, fail, set(broken), cut, []

    def __call__(self, url, timeout=None):
        parts = urlsplit(url)
        service = parts.path.rsplit("/", 1)[-1]
        query = {k: v[0] for k, v in parse_qs(parts.query).items()}
        self.calls.append(service)
        if self.fail or service in self.broken:
            raise URLError("연결 실패")
        if service == "getMsrstnList":
            items = STATIONS[query["addr"]]
        elif service == "getCtprvnRltmMesureDnsty":
            items = readings(self.hour)[query["sidoName"]]
        else:
            raise AssertionError(service)
        payload = {"response": {"header": {"resultCode": "00"}, "body": {"totalCount": len(items), "items": items}}}
        body = json.dumps(payload).encode()
        return CutResponse(body[: len(body) // 2]) if self.cut else io.BytesIO(body)


def current_hour() -> tuple[str, float]:
    """지금 한국시간 정시(관측 시각 문자열)와 그 20분 뒤 시각(epoch)."""
    hour = datetime.now(KST).replace(minute=0, second=0, microsecond=0)
    return hour.strftime("%Y-%m-%d %H:00"), (hour + timedelta(minutes=20)).timestamp()


PLACES = pd.DataFrame({
    "place_id": ["at-junggu", "between", "jochiwon"],
    "region": ["seoul", "seoul", "jochiwon"],
    "lat": [37.5642, 37.5550, 36.5950],
    "lon": [126.9750, 126.9900, 127.3000],
})


class LivePmTest(unittest.TestCase):
    def setUp(self):
        live_air.reset()
        self.addCleanup(live_air.reset)
        self.hour, self.now = current_hour()

    def run_live(self, portal, now=None, key="test-key"):
        with mock.patch.dict(os.environ, {"AIRKOREA_SERVICE_KEY": key}), mock.patch.object(collect, "urlopen", portal):
            return live_air.live_pm(PLACES, now=self.now if now is None else now)

    def test_estimates_like_a(self):
        out = self.run_live(FakePortal(self.hour)).set_index(PLACES["place_id"])
        observed = datetime.strptime(self.hour, "%Y-%m-%d %H:%M").isoformat()
        # 조치원: 조치원읍 측정소 값 그대로 (아름동은 A의 측정소가 아니라 쓰지 않음)
        self.assertEqual((out.loc["jochiwon", "pm10"], out.loc["jochiwon", "pm25"]), (35.0, 18.0))
        self.assertEqual(out.loc["jochiwon", "air_method"], "station_common")
        self.assertEqual(out.loc["jochiwon", "air_observed_at_kst"], observed)
        # 서울 측정소 바로 위: 그 측정소 값
        self.assertEqual((out.loc["at-junggu", "pm10"], out.loc["at-junggu", "pm25"]), (40.0, 20.0))
        # 서울 사이: PM10 은 점검 중인 용산구를 빼고 2곳, PM2.5 는 3곳 거리 제곱 역수 가중. 도로변대기(200)는 안 씀
        lat, lon = PLACES.loc[1, ["lat", "lon"]]
        d = {name: distance(lat, lon, float(s["dmX"]), float(s["dmY"])) for s in STATIONS["서울"] for name in [s["stationName"]]}
        pm10 = blend([(d["중구"], 40.0), (d["종로구"], 60.0)])
        pm25 = blend([(d["중구"], 20.0), (d["종로구"], 30.0), (d["용산구"], 25.0)])
        self.assertAlmostEqual(out.loc["between", "pm10"], round(pm10, 2))
        self.assertAlmostEqual(out.loc["between", "pm25"], round(pm25, 2))
        self.assertEqual(out.loc["between", "air_method"], "idw_power2")

    def test_reuses_results_for_ten_minutes(self):
        portal = FakePortal(self.hour)
        self.run_live(portal)
        self.run_live(portal, now=self.now + 300)  # 5분 뒤 다시 열면 받아 둔 값
        self.assertEqual(portal.calls.count("getCtprvnRltmMesureDnsty"), 2)  # 서울·세종 한 번씩
        self.run_live(portal, now=self.now + live_air.REFRESH_SECONDS)  # 10분 지나면 다시 받는다
        self.assertEqual(portal.calls.count("getCtprvnRltmMesureDnsty"), 4)
        self.assertEqual(portal.calls.count("getMsrstnList"), 2)  # 측정소 좌표는 하루 1번

    def test_other_requests_do_not_wait_for_refresh(self):
        portal = FakePortal(self.hour)
        self.run_live(portal)
        with live_air._refresh_lock:  # 다른 요청이 받으러 간 중이면
            out = self.run_live(portal, now=self.now + live_air.REFRESH_SECONDS)
        self.assertEqual(portal.calls.count("getCtprvnRltmMesureDnsty"), 2)  # 기다리거나 또 부르지 않고
        self.assertEqual(out.loc[2, "pm10"], 35.0)  # 받아 둔 값을 바로 쓴다

    def test_short_timeout(self):
        seen = []

        def portal(url, timeout=None):
            seen.append(timeout)
            raise URLError("느린 연결")

        self.run_live(portal)
        self.assertTrue(seen and all(t == live_air.FETCH_TIMEOUT for t in seen))

    def test_no_key_no_call(self):
        portal = FakePortal(self.hour)
        self.assertIsNone(self.run_live(portal, key=""))
        self.assertEqual(portal.calls, [])

    def test_failure_returns_none_then_retries(self):
        portal = FakePortal(self.hour, fail=True)
        self.assertIsNone(self.run_live(portal))
        self.assertIsNotNone(live_air.status()["last_error"])
        calls = len(portal.calls)
        self.run_live(portal, now=self.now + 30)  # 1분 안에는 다시 부르지 않는다
        self.assertEqual(len(portal.calls), calls)
        portal.fail = False
        out = self.run_live(portal, now=self.now + live_air.RETRY_SECONDS)
        self.assertEqual(out.loc[2, "pm10"], 35.0)
        self.assertIsNone(live_air.status()["last_error"])

    def test_station_failure_is_reported_and_retried_soon(self):
        # '측정소정보' 활용신청을 빠뜨린 경우 등: 관측값은 받는데 측정소 좌표를 못 받음
        portal = FakePortal(self.hour, broken={"getMsrstnList"})
        out = self.run_live(portal)
        self.assertEqual(out.loc[2, "air_method"], "station_common")  # 조치원은 좌표 없이도 된다
        self.assertTrue(out.loc[[0, 1], "pm10"].isna().all())  # 서울은 추정하지 못한다
        self.assertIn("측정소 좌표", live_air.status()["last_error"])  # /health 에 보인다
        self.run_live(portal, now=self.now + 30)  # 1분 안에는 다시 부르지 않는다
        self.assertEqual(portal.calls.count("getMsrstnList"), 1)
        portal.broken.clear()
        out = self.run_live(portal, now=self.now + live_air.RETRY_SECONDS)  # 1분 뒤 좌표만 다시 받는다
        self.assertEqual(out.loc[1, "air_method"], "idw_power2")  # 받아 둔 관측으로 서울도 바로 추정
        self.assertEqual(portal.calls.count("getCtprvnRltmMesureDnsty"), 2)  # 관측은 10분 동안 다시 쓴다
        self.assertIsNone(live_air.status()["last_error"])

    def test_fetch_turns_cut_response_into_value_error(self):
        # 응답이 중간에 끊기면(IncompleteRead, OSError 아님) ValueError 로 바꿔야 파일 값으로 넘어간다
        with mock.patch.object(collect, "urlopen", FakePortal(self.hour, cut=True)):
            with self.assertRaises(ValueError):
                collect.fetch("test-key", "ArpltnInforInqireSvc/getCtprvnRltmMesureDnsty", sidoName="세종")
        self.assertIsNone(self.run_live(FakePortal(self.hour, cut=True)))
        self.assertIsNotNone(live_air.status()["last_error"])

    def test_unexpected_refresh_error_is_reported(self):
        with mock.patch.object(live_air, "_refresh", side_effect=RuntimeError("테스트")), self.assertLogs("uvicorn.error", "ERROR"):
            self.assertIsNone(self.run_live(FakePortal(self.hour)))
        self.assertIn("예상 못 한 오류", live_air.status()["last_error"])


class BackendLiveTest(unittest.TestCase):
    """백엔드가 실시간 값으로 미세먼지·점수를 바꾸는지 (샘플 데이터는 모두 조치원)."""

    def setUp(self):
        live_air.reset()
        self.addCleanup(live_air.reset)
        self.hour, _ = current_hour()

    def test_places_use_live_values(self):
        portal = FakePortal(self.hour)
        with mock.patch.dict(os.environ, {"AIRKOREA_SERVICE_KEY": "test-key"}), mock.patch.object(collect, "urlopen", portal):
            rows = main.places(lat=None, lon=None, radius_m=50_000, kind=None, region="jochiwon", limit=500)
            health = main.health()
        self.assertTrue(rows)
        expected = float(air_score(pd.Series([35.0]), pd.Series([18.0])).round(4).iloc[0])
        for r in rows:
            self.assertEqual((r["pm10"], r["pm25"]), (35.0, 18.0))
            self.assertAlmostEqual(r["score_air"], expected)
            self.assertEqual(r["air_method"], "station_common")
        self.assertTrue(health["air"]["live"])
        self.assertTrue(health["air"]["latest_observed_kst"].startswith(self.hour[:10]))

    def test_recommend_reflects_live_air_in_total(self):
        portal = FakePortal(self.hour)
        with mock.patch.dict(os.environ, {"AIRKOREA_SERVICE_KEY": "test-key"}), mock.patch.object(collect, "urlopen", portal):
            rows = main.recommend(lat=None, lon=None, radius_m=50_000, kind=None, region=None,
                                  w_tree=0, w_air=1, w_access=0, limit=500)
        # 미세먼지만 보면 모든 조치원 장소가 같은 실시간 값이라 총점도 같다
        self.assertEqual({r["score_total"] for r in rows}, {rows[0]["score_air"]})

    def test_failure_keeps_file_values(self):
        portal = FakePortal(self.hour, fail=True)
        with mock.patch.dict(os.environ, {"AIRKOREA_SERVICE_KEY": "test-key"}), mock.patch.object(collect, "urlopen", portal):
            rows = main.places(lat=None, lon=None, radius_m=50_000, kind=None, region=None, limit=500)
        by_id = main.PLACES.set_index("place_id")
        for r in rows:
            self.assertEqual(r["pm10"], by_id.loc[r["place_id"], "pm10"])
            self.assertFalse(math.isnan(r["score_total"]))

    def test_cut_response_keeps_file_values(self):
        # 서버를 켤 때도 current_places()를 부른다(main.PLACES). 응답이 끊겨도 켜지고 파일 값을 써야 한다
        portal = FakePortal(self.hour, cut=True)
        with mock.patch.dict(os.environ, {"AIRKOREA_SERVICE_KEY": "test-key"}), mock.patch.object(collect, "urlopen", portal):
            snapshot = main.current_places()
        self.assertEqual(snapshot["pm10"].tolist(), main.PLACES["pm10"].tolist())

    def test_unexpected_error_keeps_file_values(self):
        with mock.patch.object(live_air, "live_pm", side_effect=RuntimeError("테스트")), self.assertLogs("uvicorn.error", "ERROR"):
            snapshot = main.current_places()
        self.assertEqual(snapshot["pm10"].tolist(), main.PLACES["pm10"].tolist())

    def scored_file(self, tmp: str, **columns) -> str:
        """샘플을 바꾼 결과 파일 (pm10·pm25 는 정수만, 미세먼지 관측 열은 비움). 경로를 돌려준다."""
        frame = pd.read_csv(ROOT / "backend" / "sample" / "places_scored.sample.csv")
        frame["pm10"], frame["pm25"] = 30, 15
        frame["air_observed_at_kst"], frame["air_method"] = None, None
        for name, value in columns.items():
            frame[name] = value
        path = Path(tmp) / "places_scored.csv"
        frame.to_csv(path, index=False)
        return str(path)

    def test_integer_or_empty_air_columns_take_live_values(self):
        # pandas 3에서 정수 열에 실수, 비어 있는(실수로 읽힌) 열에 글자를 넣으면 TypeError 가 나던 경우
        lat, lon = PLACES.loc[1, ["lat", "lon"]]  # 서울 측정소 사이 (추정값이 정수가 아님)
        d = {s["stationName"]: distance(lat, lon, float(s["dmX"]), float(s["dmY"])) for s in STATIONS["서울"]}
        pm10 = round(blend([(d["중구"], 40.0), (d["종로구"], 60.0)]), 2)
        portal = FakePortal(self.hour)
        with tempfile.TemporaryDirectory() as tmp:
            path = self.scored_file(tmp, region="seoul", lat=lat, lon=lon)
            with mock.patch.dict(os.environ, {"PLACES_PATH": path, "AIRKOREA_SERVICE_KEY": "test-key"}), \
                    mock.patch.object(collect, "urlopen", portal):
                rows = main.places(lat=lat, lon=lon, radius_m=1000, kind=None, region="seoul", limit=500)
        self.assertTrue(rows)
        for r in rows:
            self.assertAlmostEqual(r["pm10"], pm10)
            self.assertEqual(r["air_method"], "idw_power2")

    def test_empty_air_method_with_expired_observation(self):
        # 인증키 없이 켤 때 3시간 만료 표시를 비어 있는 air_method 열에 넣어도 TypeError 가 나지 않아야 한다
        with tempfile.TemporaryDirectory() as tmp:
            path = self.scored_file(tmp, air_observed_at_kst="2026-12-01T00:00:00")
            with mock.patch.dict(os.environ, {"PLACES_PATH": path}):
                rows = main.places(lat=None, lon=None, radius_m=50_000, kind=None, region=None, limit=500)
        self.assertTrue(rows)
        for r in rows:
            self.assertIsNone(r["pm10"])
            self.assertEqual(r["air_method"], "최근 3시간 내 유효 관측 없음")


if __name__ == "__main__":
    unittest.main()
