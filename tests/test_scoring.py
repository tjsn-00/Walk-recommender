"""analysis/scoring.py 테스트. 실행 (루트에서): python -m unittest discover -s tests"""

import math
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import scoring  # noqa: E402


def make_places(n: int = 5) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "place_id": [f"P{i}" for i in range(n)],
            "name": [f"장소{i}" for i in range(n)],
            "kind": ["park", "trail"] * (n // 2) + ["park"] * (n % 2),
            "district": ["조치원읍"] * n,
            "lat": np.linspace(36.59, 36.61, n),
            "lon": np.linspace(127.28, 127.30, n),
            "area_m2": [10000.0, np.nan] * (n // 2) + [5000.0] * (n % 2),
            "tree_density": np.linspace(10, 50, n),
            "pm10": [40.0] * n,
            "pm25": [20.0] * n,
            "bus_stop_m": np.linspace(100, 900, n),
        }
    )


class RobustMinMaxTest(unittest.TestCase):
    def test_range_and_direction(self):
        s = pd.Series([0.0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        up = scoring.robust_minmax(s)
        down = scoring.robust_minmax(s, higher_is_better=False)
        self.assertAlmostEqual(up.min(), 0.0)
        self.assertAlmostEqual(up.max(), 1.0)
        self.assertTrue(up.is_monotonic_increasing)
        np.testing.assert_allclose(up + down, 1.0)

    def test_outlier_does_not_squash_others(self):
        s = pd.Series([float(v) for v in range(1, 20)] + [10_000.0])
        out = scoring.robust_minmax(s)
        # 극단값 하나가 있어도 나머지가 0 근처로 몰리지 않는다
        self.assertGreater(out.iloc[10], 0.4)
        self.assertEqual(out.iloc[-1], 1.0)

    def test_zero_iqr_falls_back_to_minmax(self):
        # 대부분 같은 값이라 IQR=0 이어도 다른 값은 구분해야 한다
        out = scoring.robust_minmax(pd.Series([5.0] * 6 + [9.0]))
        self.assertEqual(out.iloc[0], 0.0)
        self.assertEqual(out.iloc[-1], 1.0)

    def test_constant_and_missing(self):
        out = scoring.robust_minmax(pd.Series([3.0, 3.0, np.nan]))
        self.assertEqual(out.iloc[0], 0.5)
        self.assertTrue(math.isnan(out.iloc[2]))
        self.assertTrue(scoring.robust_minmax(pd.Series([np.nan, np.nan])).isna().all())

    def test_non_numeric_raises(self):
        with self.assertRaises(ValueError):
            scoring.robust_minmax(pd.Series(["1", "abc"]))


class AirScoreTest(unittest.TestCase):
    def test_thresholds(self):
        pm10 = pd.Series([30.0, 150.0, 90.0, 10.0])
        pm25 = pd.Series([15.0, 75.0, 45.0, 5.0])
        np.testing.assert_allclose(scoring.air_score(pm10, pm25), [1.0, 0.0, 0.5, 1.0])

    def test_takes_worse_pollutant(self):
        # PM10은 좋음(1점), PM2.5는 중간(0.5점) -> 0.5
        self.assertAlmostEqual(scoring.air_score(pd.Series([20.0]), pd.Series([45.0])).iloc[0], 0.5)

    def test_one_side_missing(self):
        out = scoring.air_score(pd.Series([np.nan, np.nan]), pd.Series([45.0, np.nan]))
        self.assertAlmostEqual(out.iloc[0], 0.5)
        self.assertTrue(math.isnan(out.iloc[1]))


class TotalScoreTest(unittest.TestCase):
    def setUp(self):
        self.df = pd.DataFrame(
            {"score_tree": [1.0, 0.0, 0.5], "score_air": [0.0, 1.0, 0.5], "score_access": [0.5, 0.5, 0.5]}
        )

    def test_weights_are_normalized(self):
        a = scoring.total_score(self.df, 0.4, 0.3, 0.3)
        b = scoring.total_score(self.df, 4, 3, 3)
        pd.testing.assert_series_equal(a, b)
        self.assertAlmostEqual(a.iloc[0], 0.4 * 1 + 0.3 * 0 + 0.3 * 0.5)

    def test_single_weight_equals_item(self):
        out = scoring.total_score(self.df, 1, 0, 0)
        np.testing.assert_allclose(out, self.df["score_tree"])

    def test_invalid_weights(self):
        for weights in [(0, 0, 0), (-0.1, 0.5, 0.6), (math.inf, 0, 0), (math.nan, 1, 1)]:
            with self.subTest(weights=weights), self.assertRaises(ValueError):
                scoring.total_score(self.df, *weights)

    def test_missing_item_filled_with_median(self):
        df = self.df.assign(score_tree=[1.0, np.nan, 0.0])  # 중앙값 0.5
        out = scoring.total_score(df, 1, 1, 0)
        self.assertAlmostEqual(out.iloc[1], (0.5 + 1.0) / 2)

    def test_all_missing_item_is_dropped(self):
        df = self.df.assign(score_tree=np.nan)
        out = scoring.total_score(df, 0.4, 0.3, 0.3)
        expected = (0.3 * self.df["score_air"] + 0.3 * self.df["score_access"]) / 0.6
        np.testing.assert_allclose(out, expected)
        with self.assertRaises(ValueError):
            scoring.total_score(df, 1, 0, 0)


class BuildPlacesScoredTest(unittest.TestCase):
    def test_output_columns_and_range(self):
        out = scoring.build_places_scored(make_places())
        self.assertEqual(list(out.columns), scoring.OUTPUT_COLUMNS)
        for col in scoring.SCORE_COLUMNS:
            self.assertTrue(out[col].between(0, 1).all(), col)
        # 가로수가 많고 정류장이 가까울수록 좋다: 첫 장소(가로수 적음·정류장 가까움) vs 마지막(반대)
        self.assertEqual(out["score_tree"].iloc[-1], 1.0)
        self.assertEqual(out["score_access"].iloc[0], 1.0)

    def test_validation(self):
        base = make_places()
        cases = {
            "missing column": base.drop(columns=["bus_stop_m"]),
            "duplicate id": base.assign(place_id="P0"),
            "bad kind": base.assign(kind="road"),
            "missing coord": base.assign(lat=[np.nan] + list(base["lat"].iloc[1:])),
        }
        for name, df in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                scoring.build_places_scored(df)

    def test_cli_roundtrip(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "in.csv", Path(tmp) / "out" / "places_scored.csv"
            make_places().to_csv(src, index=False)
            scoring.main(["--input", str(src), "--output", str(dst)])
            out = pd.read_csv(dst)
        self.assertEqual(list(out.columns), scoring.OUTPUT_COLUMNS)
        self.assertEqual(len(out), 5)


class SpatialHelpersTest(unittest.TestCase):
    def test_bus_stop_distance(self):
        places = pd.DataFrame({"lat": [36.6010, 36.6010], "lon": [127.2960, 127.3060]})
        stops = pd.DataFrame({"lat": [36.6010, np.nan, 36.6100], "lon": [127.2960, 127.0, 127.2960]})
        d = scoring.bus_stop_distance_m(places, stops)
        self.assertAlmostEqual(d.iloc[0], 0.0, places=6)
        # 경도 0.01도 ≈ 894 m (위도 36.6도), 위도 0.009도 ≈ 1001 m -> 더 가까운 쪽
        self.assertAlmostEqual(d.iloc[1], 893.7, delta=2)
        with self.assertRaises(ValueError):
            scoring.bus_stop_distance_m(places, stops.iloc[[1]])

    def test_tree_band(self):
        band = scoring.tree_band(pd.Series([math.pi * 100**2, np.nan]))
        self.assertAlmostEqual(band["inner_m"].iloc[0], 100.0)
        self.assertAlmostEqual(band["outer_m"].iloc[0], 400.0)
        self.assertAlmostEqual(band["area_ha"].iloc[0], math.pi * (400**2 - 100**2) / 10_000)
        # 면적이 없으면 대표점 반경 300 m 원
        self.assertEqual(band["inner_m"].iloc[1], 0.0)
        self.assertAlmostEqual(band["area_ha"].iloc[1], math.pi * 300**2 / 10_000)


class SampleDataTest(unittest.TestCase):
    def test_sample_scores_match_definition(self):
        """가짜 샘플의 점수 컬럼이 현재 정의로 계산한 값과 같은지 (정의를 바꾸면 샘플도 다시 만든다)."""
        sample = pd.read_csv(ROOT / "backend" / "sample" / "places_scored.sample.csv", dtype={"place_id": str})
        rebuilt = scoring.build_places_scored(sample[scoring.INPUT_COLUMNS])
        pd.testing.assert_frame_equal(sample[scoring.SCORE_COLUMNS], rebuilt[scoring.SCORE_COLUMNS])


if __name__ == "__main__":
    unittest.main()
