"""[A] 공간 데이터: 가로수·공원 집계. (스텁 — 구현은 담당자가 채운다)"""

from __future__ import annotations

import pandas as pd


def load_trees(path: str) -> pd.DataFrame:
    """가로수 위치 원본을 읽어 `lat`, `lon` 컬럼을 가진 DataFrame으로 반환한다.

    원본은 `data/raw/`에 있으며 커밋하지 않는다(공공누리 4유형).
    """
    raise NotImplementedError


def load_places(parks_path: str, trails_path: str) -> pd.DataFrame:
    """공원·산책로를 합쳐 `place_id, name, kind, district, lat, lon, area_m2` 컬럼으로 반환한다.

    스키마는 `docs/result-schema.md` 참고.
    """
    raise NotImplementedError


def tree_density(places: pd.DataFrame, trees: pd.DataFrame, radius_m: float) -> pd.Series:
    """각 장소 반경 `radius_m` 안의 가로수 밀도를 계산해 `places`와 같은 인덱스의 Series로 반환한다.

    밀도의 단위·정의는 `docs/result-schema.md`에 기록한다.
    """
    raise NotImplementedError
