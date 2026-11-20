"""[C] 산책 적합도 지수·랭킹. (스텁 — 구현은 담당자가 채운다)"""

from __future__ import annotations

import pandas as pd


def normalize_scores(df: pd.DataFrame) -> pd.DataFrame:
    """`tree_density`, `pm10/pm25`, 접근성 지표를 0~1로 정규화해 `score_tree, score_air, score_access`를 추가한다.

    정규화 방식은 `docs/result-schema.md`에 기록한다.
    """
    raise NotImplementedError


def total_score(df: pd.DataFrame, w_tree: float, w_air: float, w_access: float) -> pd.Series:
    """항목 점수의 가중 합산(0~1)을 반환한다. 가중치는 합이 1이 되도록 정규화한다."""
    raise NotImplementedError


def build_places_scored(places: pd.DataFrame) -> pd.DataFrame:
    """분석 결과 전체를 `docs/result-schema.md` 컬럼으로 만들어 반환한다 (`data/processed/places_scored.csv` 용)."""
    raise NotImplementedError
