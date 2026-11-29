"""[C] 산책 적합도 지수·랭킹.

정의와 근거는 `docs/result-schema.md`의 "지표 정의". 아래 상수를 바꾸면 문서도 같이 고친다.

사용 (루트에서):
    python -m analysis.scoring --input data/interim/places_features.csv
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = ROOT_DIR / "data" / "processed" / "places_scored.csv"

# 기본 가중치. 백엔드 /recommend 의 기본값도 이 값을 쓴다.
DEFAULT_WEIGHTS = {"w_tree": 0.4, "w_air": 0.3, "w_access": 0.3}

# 가로수 밀도: 장소 경계 바깥 띠의 폭 (m). A의 tree_density(radius_m=...)에 넘기는 값.
TREE_BAND_M = 300.0

# 견고한 min-max: 상자그림 수염(Q1 - k·IQR, Q3 + k·IQR) 밖의 극단값은 수염 끝 값으로 맞춘다.
OUTLIER_IQR_K = 1.5

# 환경부 미세먼지 예보 등급 (㎍/㎥): (좋음 상한 -> 1점, 나쁨 상한 -> 0점)
PM25_RANGE = (15.0, 75.0)
PM10_RANGE = (30.0, 150.0)

EARTH_RADIUS_M = 6_371_000.0

INPUT_COLUMNS = [
    "place_id",
    "name",
    "kind",
    "district",
    "lat",
    "lon",
    "area_m2",
    "tree_density",
    "pm10",
    "pm25",
    "bus_stop_m",
]
SCORE_COLUMNS = ["score_tree", "score_air", "score_access", "score_total"]
OUTPUT_COLUMNS = INPUT_COLUMNS + SCORE_COLUMNS
VALID_KINDS = {"park", "trail"}

# 가중치 이름 -> 항목 점수 컬럼
_ITEM_COLUMNS = {"w_tree": "score_tree", "w_air": "score_air", "w_access": "score_access"}


def _require(df: pd.DataFrame, columns: list[str]) -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"필요한 컬럼이 없습니다: {missing}")


def _as_float(values: pd.Series) -> pd.Series:
    """숫자로 바꾼다. 숫자가 아닌 값이 섞여 있으면 조용히 비우지 않고 에러를 낸다."""
    return pd.to_numeric(values).astype(float)


def tree_band(area_m2: pd.Series, band_m: float = TREE_BAND_M) -> pd.DataFrame:
    """가로수를 셀 고리(띠)의 안쪽·바깥 반경(m)과 면적(ha).

    A는 장소 대표점에서 거리 d가 `inner_m < d <= outer_m`인 가로수를 세고 `area_ha`로 나눈다.
    면적이 없으면 안쪽 반경 0, 즉 대표점 반경 `band_m` 원이 된다.
    """
    inner = np.sqrt(_as_float(area_m2).fillna(0.0).clip(lower=0.0) / math.pi)
    outer = inner + band_m
    return pd.DataFrame(
        {"inner_m": inner, "outer_m": outer, "area_ha": math.pi * (outer**2 - inner**2) / 10_000},
        index=area_m2.index,
    )


def load_bus_stops(path: str | Path) -> pd.DataFrame:
    """버스정류장 위치 파일을 읽어 `lat`, `lon` 컬럼으로 반환한다. 공공데이터의 `위도`, `경도`도 인식한다."""
    from analysis.common import rename_columns  # 순환 import 를 피하려고 함수 안에서

    df = rename_columns(pd.read_csv(path, encoding="utf-8-sig", dtype=str), ["lat", "lon"])
    _require(df, ["lat", "lon"])
    df = df.assign(lat=pd.to_numeric(df["lat"], errors="coerce"), lon=pd.to_numeric(df["lon"], errors="coerce"))
    return df.dropna(subset=["lat", "lon"])[["lat", "lon"]].reset_index(drop=True)


def bus_stop_distance_m(places: pd.DataFrame, stops: pd.DataFrame) -> pd.Series:
    """각 장소에서 가장 가까운 버스정류장까지 직선거리(m, haversine). `stops`는 `lat`, `lon` 컬럼이 필요하다."""
    _require(places, ["lat", "lon"])
    _require(stops, ["lat", "lon"])
    stops = stops.dropna(subset=["lat", "lon"])
    if stops.empty:
        raise ValueError("좌표가 있는 버스정류장이 없습니다.")

    p_lat = np.radians(_as_float(places["lat"]).to_numpy())[:, None]
    p_lon = np.radians(_as_float(places["lon"]).to_numpy())[:, None]
    s_lat = np.radians(_as_float(stops["lat"]).to_numpy())[None, :]
    s_lon = np.radians(_as_float(stops["lon"]).to_numpy())[None, :]
    a = np.sin((s_lat - p_lat) / 2) ** 2 + np.cos(p_lat) * np.cos(s_lat) * np.sin((s_lon - p_lon) / 2) ** 2
    dist = 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))
    return pd.Series(dist.min(axis=1), index=places.index, name="bus_stop_m")


def robust_minmax(values: pd.Series, higher_is_better: bool = True) -> pd.Series:
    """극단값을 상자그림 수염 끝으로 맞춘 뒤 0~1로 정규화한다.

    수염 끝 = 울타리(Q1 - k·IQR, Q3 + k·IQR) 안에 있는 실제 값 중 최소·최대.
    극단값이 없으면 보통 min-max와 같다. 결측은 결측으로 둔다. 값이 모두 같으면 0.5.
    """
    x = _as_float(values)
    if x.notna().sum() == 0:
        return x
    q1, q3 = x.quantile([0.25, 0.75])
    k_iqr = OUTLIER_IQR_K * (q3 - q1)
    inside = x[(x >= q1 - k_iqr) & (x <= q3 + k_iqr)]
    lo, hi = inside.min(), inside.max()
    if not hi > lo:  # IQR이 0이라 울타리가 한 점으로 줄어든 경우: 보통 min-max로
        lo, hi = x.min(), x.max()
    if not hi > lo:
        return x.where(x.isna(), 0.5)
    scaled = (x.clip(lo, hi) - lo) / (hi - lo)
    return scaled if higher_is_better else 1.0 - scaled


def _linear_down(x: pd.Series, good: float, bad: float) -> pd.Series:
    """`good` 이하 1, `bad` 이상 0, 그 사이 선형."""
    return ((bad - x) / (bad - good)).clip(0.0, 1.0)


def air_score(pm10: pd.Series, pm25: pd.Series) -> pd.Series:
    """환경부 예보 등급 기준 절대 점수. 두 물질 중 낮은(나쁜) 쪽, 한쪽만 있으면 그 값."""
    s10 = _linear_down(_as_float(pm10), *PM10_RANGE)
    s25 = _linear_down(_as_float(pm25), *PM25_RANGE)
    return pd.concat([s10, s25], axis=1).min(axis=1, skipna=True)


def normalize_scores(df: pd.DataFrame) -> pd.DataFrame:
    """`tree_density`, `pm10/pm25`, `bus_stop_m`으로 `score_tree, score_air, score_access`를 추가한 복사본을 반환한다."""
    _require(df, ["tree_density", "pm10", "pm25", "bus_stop_m"])
    return df.assign(
        score_tree=robust_minmax(df["tree_density"], higher_is_better=True),
        score_air=air_score(df["pm10"], df["pm25"]),
        score_access=robust_minmax(df["bus_stop_m"], higher_is_better=False),
    )


def total_score(
    df: pd.DataFrame,
    w_tree: float = DEFAULT_WEIGHTS["w_tree"],
    w_air: float = DEFAULT_WEIGHTS["w_air"],
    w_access: float = DEFAULT_WEIGHTS["w_access"],
) -> pd.Series:
    """항목 점수의 가중 평균(0~1). 가중치는 합이 1이 되도록 정규화한다.

    결측 항목 점수는 그 항목의 `df` 전체 중앙값으로 채운다. 그래서 반경으로 거르기 **전**의
    전체 데이터로 호출해야 결과가 요청마다 달라지지 않는다. 항목이 전부 비어 있으면 그 항목을 빼고
    남은 가중치로 정규화한다.
    """
    weights = {"w_tree": w_tree, "w_air": w_air, "w_access": w_access}
    if any(not math.isfinite(w) or w < 0 for w in weights.values()):
        raise ValueError("가중치는 0 이상의 유한한 값이어야 합니다.")
    if sum(weights.values()) == 0:
        raise ValueError("가중치의 합이 0 입니다.")
    _require(df, list(_ITEM_COLUMNS.values()))

    numerator = pd.Series(0.0, index=df.index)
    denominator = 0.0
    for name, column in _ITEM_COLUMNS.items():
        w = weights[name]
        if w == 0:
            continue
        scores = _as_float(df[column])
        median = scores.median()
        if pd.isna(median):  # 항목 전체가 비어 있음
            continue
        numerator = numerator + w * scores.fillna(median)
        denominator += w
    if denominator == 0:
        raise ValueError("가중치를 준 항목에 점수 데이터가 하나도 없습니다.")
    return (numerator / denominator).rename("score_total")


def build_places_scored(places: pd.DataFrame) -> pd.DataFrame:
    """분석 결과 전체를 `docs/result-schema.md` 컬럼 순서로 만들어 반환한다 (`data/processed/places_scored.csv` 용)."""
    _require(places, INPUT_COLUMNS)
    if places["place_id"].isna().any() or places["place_id"].duplicated().any():
        raise ValueError("place_id 가 비었거나 중복됩니다.")
    bad_kinds = set(places["kind"].dropna()) - VALID_KINDS
    if bad_kinds or places["kind"].isna().any():
        raise ValueError(f"kind 는 {sorted(VALID_KINDS)} 중 하나여야 합니다. 잘못된 값: {sorted(bad_kinds)}")
    if places[["lat", "lon"]].isna().any().any():
        raise ValueError("lat/lon 이 빈 장소가 있습니다.")

    df = normalize_scores(places[INPUT_COLUMNS])
    df = df.assign(score_total=total_score(df, **DEFAULT_WEIGHTS))
    df[SCORE_COLUMNS] = df[SCORE_COLUMNS].round(4)
    return df[OUTPUT_COLUMNS].reset_index(drop=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="장소 특성 CSV로 places_scored.csv 를 만든다.")
    parser.add_argument("--input", type=Path, required=True, help=f"컬럼: {', '.join(INPUT_COLUMNS)}")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args(argv)

    places = pd.read_csv(args.input, dtype={"place_id": str})
    result = build_places_scored(places)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(args.output, index=False)
    print(f"{len(result)}건 저장: {args.output}")


if __name__ == "__main__":
    main()
