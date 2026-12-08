"""backend/main.py 테스트. 라우트 함수를 직접 호출한다 (httpx 불필요).

실행 (루트에서): python -m unittest discover -s tests
"""

import importlib.util
import os
import sys
import unittest
from pathlib import Path

import numpy as np
from fastapi import HTTPException

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis.scoring import total_score  # noqa: E402

# 개발자 PC에 실제 분석 결과가 있어도 테스트는 항상 샘플로 돈다
os.environ["PLACES_PATH"] = str(ROOT / "backend" / "sample" / "places_scored.sample.csv")
_spec = importlib.util.spec_from_file_location("backend_main", ROOT / "backend" / "main.py")
main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(main)

CENTER = main.DEFAULT_CENTER
DEFAULTS = main.DEFAULT_WEIGHTS


def recommend(radius_m=50_000, limit=500, **weights):
    w = {**DEFAULTS, **weights}
    return main.recommend(
        lat=CENTER[0], lon=CENTER[1], radius_m=radius_m,
        w_tree=w["w_tree"], w_air=w["w_air"], w_access=w["w_access"], limit=limit,
    )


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


class PlacesTest(unittest.TestCase):
    def test_sorted_by_distance_and_kind_filter(self):
        rows = main.places(lat=CENTER[0], lon=CENTER[1], radius_m=50_000, kind="trail", limit=500)
        self.assertTrue(rows)
        self.assertTrue(all(r["kind"] == "trail" for r in rows))
        dist = [r["distance_m"] for r in rows]
        self.assertEqual(dist, sorted(dist))


if __name__ == "__main__":
    unittest.main()
