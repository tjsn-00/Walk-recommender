"""backend/main.py 테스트. 라우트 함수를 직접 호출한다 (httpx 불필요).

실행 (루트에서): python -m unittest discover -s tests
"""

import importlib.util
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

import numpy as np
import pandas as pd
from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis.scoring import total_score  # noqa: E402

# 개발자 PC에 실제 분석 결과가 있어도 테스트는 항상 샘플로 돈다
os.environ["PLACES_PATH"] = str(ROOT / "backend" / "sample" / "places_scored.sample.csv")
# 개발자 PC의 backend/.env 인증키로 실제 미세먼지 API를 부르지 않게 한다 (실시간 조회는 tests/test_live_air.py)
os.environ["AIRKOREA_SERVICE_KEY"] = ""
_spec = importlib.util.spec_from_file_location("backend_main", ROOT / "backend" / "main.py")
main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(main)

CENTER = main.DEFAULT_CENTER
DEFAULTS = main.DEFAULT_WEIGHTS


def recommend(radius_m=50_000, limit=500, lat=CENTER[0], lon=CENTER[1], kind=None, region=None, **weights):
    w = {**DEFAULTS, **weights}
    return main.recommend(
        lat=lat, lon=lon, radius_m=radius_m, kind=kind, region=region,
        w_tree=w["w_tree"], w_air=w["w_air"], w_access=w["w_access"], limit=limit,
    )


def with_seoul() -> pd.DataFrame:
    """샘플(모두 조치원)에 서울 장소를 덧붙인 데이터. 서울 쪽은 항목 점수가 같고 좌표만 서울 중심으로 옮긴 복사본."""
    jo = main.PLACES
    (j_lat, j_lon), (s_lat, s_lon) = main.REGION_CENTERS["jochiwon"], main.REGION_CENTERS["seoul"]
    se = jo.assign(place_id="seoul-" + jo["place_id"].astype(str), region="seoul",
                   lat=jo["lat"] - j_lat + s_lat, lon=jo["lon"] - j_lon + s_lon)
    return pd.concat([jo, se], ignore_index=True)


class RecommendTest(unittest.TestCase):
    def test_matches_scoring_and_sorted(self):
        rows = recommend()
        self.assertEqual(len(rows), len(main.PLACES))
        expected = total_score(main.PLACES, **DEFAULTS).round(4)
        by_id = dict(zip(main.PLACES["place_id"], expected))
        for row in rows:
            self.assertAlmostEqual(row["score_total"], by_id[row["place_id"]], places=4)
        scores = [r["score_total"] for r in rows]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_default_matches_csv_total(self):
        """기본 가중치로 재계산한 값 = CSV에 저장된 score_total."""
        stored = dict(zip(main.PLACES["place_id"], main.PLACES["score_total"]))
        for row in recommend():
            self.assertAlmostEqual(row["score_total"], stored[row["place_id"]], places=3)

    def test_single_weight_orders_by_item(self):
        rows = recommend(w_tree=1, w_air=0, w_access=0)
        tree = [r["score_tree"] for r in rows]
        self.assertEqual(tree, sorted(tree, reverse=True))

    def test_radius_and_limit(self):
        rows = recommend(radius_m=3000, limit=3)
        self.assertLessEqual(len(rows), 3)
        self.assertTrue(all(r["distance_m"] <= 3000 for r in rows))

    def test_zero_weights_400(self):
        with self.assertRaises(HTTPException) as ctx:
            recommend(w_tree=0, w_air=0, w_access=0)
        self.assertEqual(ctx.exception.status_code, 400)

    def test_region_in_response(self):
        """샘플은 모두 조치원이라 region = jochiwon. 지역별 계산이어도 한 지역이면 결과는 예전과 같다."""
        rows = recommend()
        self.assertTrue(rows)
        self.assertEqual({r["region"] for r in rows}, {"jochiwon"})

    def test_json_safe(self):
        """산책로의 area_m2 같은 결측은 None 으로 나가야 JSON 직렬화가 된다."""
        for row in recommend():
            for v in row.values():
                self.assertFalse(isinstance(v, float) and np.isnan(v))

    def test_kind_filter_keeps_scores(self):
        """종류로 걸러도 점수는 전체 데이터로 계산한 값 그대로다."""
        all_scores = {r["place_id"]: r["score_total"] for r in recommend()}
        rows = recommend(kind="trail")
        self.assertTrue(rows)
        self.assertTrue(all(r["kind"] == "trail" for r in rows))
        for r in rows:
            self.assertAlmostEqual(r["score_total"], all_scores[r["place_id"]], places=4)

    def test_region_filter_uses_region_center(self):
        with mock.patch.object(main, "current_places", return_value=with_seoul()):
            seoul = recommend(lat=None, lon=None, region="seoul")
            jochiwon = recommend(lat=None, lon=None, region="jochiwon")
            default = recommend(lat=None, lon=None)
            parks = recommend(lat=None, lon=None, region="seoul", kind="park")
        self.assertEqual(len(seoul), len(main.PLACES))
        self.assertEqual({r["region"] for r in seoul}, {"seoul"})
        self.assertEqual({r["region"] for r in jochiwon}, {"jochiwon"})
        self.assertEqual({r["region"] for r in default}, {"jochiwon"})  # 기본 기준점은 조치원, 서울은 50 km 밖
        self.assertTrue(parks)
        self.assertTrue(all(r["kind"] == "park" and r["region"] == "seoul" for r in parks))
        # 지역별 계산: 항목 점수가 같으면 서울 복사본의 점수도 조치원 원본과 같다
        jo_scores = {r["place_id"]: r["score_total"] for r in jochiwon}
        for r in seoul:
            self.assertAlmostEqual(r["score_total"], jo_scores[r["place_id"].removeprefix("seoul-")], places=4)

    def test_lat_lon_must_come_together(self):
        with self.assertRaises(HTTPException) as ctx:
            recommend(lat=36.6, lon=None)
        self.assertEqual(ctx.exception.status_code, 400)


class PlacesTest(unittest.TestCase):
    def test_sorted_by_distance_and_kind_filter(self):
        rows = main.places(lat=CENTER[0], lon=CENTER[1], radius_m=50_000, kind="trail", limit=500)
        self.assertTrue(rows)
        self.assertTrue(all(r["kind"] == "trail" for r in rows))
        dist = [r["distance_m"] for r in rows]
        self.assertEqual(dist, sorted(dist))

    def test_region_filter_and_center(self):
        with mock.patch.object(main, "current_places", return_value=with_seoul()):
            rows = main.places(lat=None, lon=None, radius_m=50_000, kind=None, region="seoul", limit=500)
        self.assertEqual(len(rows), len(main.PLACES))
        self.assertTrue(all(r["region"] == "seoul" for r in rows))

    def test_lat_lon_must_come_together(self):
        with self.assertRaises(HTTPException) as ctx:
            main.places(lat=None, lon=127.29, radius_m=5000, kind=None, region=None, limit=50)
        self.assertEqual(ctx.exception.status_code, 400)


class RegionParamTest(unittest.TestCase):
    def test_only_known_regions(self):
        """region 은 analysis.scoring.REGION_CENTERS 의 ID 만 받는다 (다른 값은 FastAPI 가 422)."""
        adapter = TypeAdapter(main.RegionId)
        for region in main.REGION_CENTERS:
            self.assertEqual(adapter.validate_python(region), region)
        with self.assertRaises(ValidationError):
            adapter.validate_python("busan")


class CorsTest(unittest.TestCase):
    def test_default_is_local_frontend(self):
        with mock.patch.dict(os.environ, {"CORS_ORIGINS": ""}):
            self.assertEqual(main.cors_origins(), ["http://localhost:3000"])

    def test_env_list(self):
        """쉼표로 구분, 앞뒤 공백·끝 슬래시는 정리 (브라우저 Origin 헤더에는 끝 슬래시가 없다)."""
        with mock.patch.dict(os.environ, {"CORS_ORIGINS": " https://walk.example.com/ ,http://localhost:3000,"}):
            self.assertEqual(main.cors_origins(), ["https://walk.example.com", "http://localhost:3000"])

    def test_app_uses_configured_origins(self):
        cors = next(m for m in main.app.user_middleware if m.cls is main.CORSMiddleware)
        options = getattr(cors, "kwargs", None) or getattr(cors, "options", {})
        self.assertEqual(options["allow_origins"], main.CORS_ORIGINS)


if __name__ == "__main__":
    unittest.main()
