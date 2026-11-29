"""A·B·C가 같이 쓰는 작은 도구: 컬럼 이름 맞추기, 거리 계산, 주소에서 읍·면·동 뽑기."""

from __future__ import annotations

import numpy as np
import pandas as pd

EARTH_RADIUS_M = 6_371_000.0

# 공공데이터에서 자주 보이는 한글·영문 컬럼명 -> 이 프로젝트의 컬럼명
COLUMN_ALIASES: dict[str, list[str]] = {
    "place_id": ["관리번호", "id", "park_id", "trail_id"],
    "name": ["공원명", "산책로명", "길명", "명칭"],
    "lat": ["위도", "latitude", "LAT"],
    "lon": ["경도", "longitude", "LON", "lng"],
    "area_m2": ["공원면적", "면적", "area"],
    "address": ["소재지지번주소", "소재지도로명주소", "주소", "소재지"],
    "station": ["측정소명", "stationName"],
    "time": ["측정일시", "dataTime", "datetime"],
    "pm10": ["PM10", "pm10Value"],
    "pm25": ["PM2.5", "pm25Value", "PM25"],
}


def rename_columns(df: pd.DataFrame, wanted: list[str]) -> pd.DataFrame:
    """`wanted` 컬럼이 없으면 COLUMN_ALIASES의 별칭에서 찾아 이름을 바꾼 복사본을 반환한다."""
    mapping = {}
    for target in wanted:
        if target in df.columns:
            continue
        for alias in COLUMN_ALIASES.get(target, []):
            if alias in df.columns:
                mapping[alias] = target
                break
    return df.rename(columns=mapping)


def require(df: pd.DataFrame, columns: list[str], what: str = "데이터") -> None:
    missing = [c for c in columns if c not in df.columns]
    if missing:
        raise ValueError(f"{what}에 필요한 컬럼이 없습니다: {missing} (있는 컬럼: {list(df.columns)})")


def haversine_m(lat: float, lon: float, lats: np.ndarray, lons: np.ndarray) -> np.ndarray:
    """한 점에서 여러 점까지의 거리(m)."""
    p1, p2 = np.radians(lat), np.radians(lats)
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(lons - lon) / 2) ** 2
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))


def district_from_address(address: pd.Series) -> pd.Series:
    """'세종특별자치시 조치원읍 신흥리 1' -> '조치원읍'. 읍·면·동으로 끝나는 첫 단어."""

    def pick(text: object) -> object:
        if not isinstance(text, str):
            return None
        for token in text.split():
            if token.endswith(("읍", "면", "동")):
                return token
        return None

    return address.map(pick)
