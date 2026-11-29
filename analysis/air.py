"""[B] 대기질 패턴·보간.

측정소별 기간 평균을 낸 뒤 역거리가중(IDW)으로 장소 위치의 PM10·PM2.5를 추정한다.
측정소 점 기반 **추정치**라 불확실성이 있다 (측정소가 멀수록 더 크다). 에어코리아 형식
(측정소명, 측정일시, PM10, PM2.5, 자정 '24:00', 결측 '-')도 읽는다.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from analysis.common import haversine_m, rename_columns, require

STATION_COLUMNS = ["station", "lat", "lon", "time", "pm10", "pm25"]

# 기간 평균을 인정하는 최소 유효 측정 비율. 일평균을 24시간 중 18시간 이상일 때만 인정하는 관행(75%)을 따른다.
MIN_COVERAGE = 0.75
IDW_POWER = 2.0


def _parse_time(values: pd.Series) -> pd.Series:
    """'YYYY-MM-DD HH:MM' 문자열. 에어코리아의 '24:00'은 다음 날 00:00으로 바꾼다."""
    text = values.astype(str).str.strip()
    is_24 = text.str.endswith(" 24:00")
    parsed = pd.to_datetime(text.where(~is_24, text.str.replace(" 24:00", " 00:00")), format="%Y-%m-%d %H:%M")
    return parsed + pd.to_timedelta(is_24.astype(int), unit="D")


def load_station_measurements(path: str | Path) -> pd.DataFrame:
    """측정소별 대기오염물질 측정값을 읽어 `station, lat, lon, time, pm10, pm25` 컬럼으로 반환한다.

    값이 숫자가 아니거나('-' 등) 음수면 결측으로 둔다.
    """
    df = rename_columns(pd.read_csv(path, encoding="utf-8-sig", dtype=str), STATION_COLUMNS)
    require(df, STATION_COLUMNS, "측정소 데이터")
    out = df[STATION_COLUMNS].copy()
    out["time"] = _parse_time(out["time"])
    for col in ["lat", "lon", "pm10", "pm25"]:
        out[col] = pd.to_numeric(out[col], errors="coerce")
    out[["pm10", "pm25"]] = out[["pm10", "pm25"]].where(out[["pm10", "pm25"]] >= 0)
    return out.dropna(subset=["lat", "lon"]).reset_index(drop=True)


def station_means(
    stations: pd.DataFrame,
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
    min_coverage: float = MIN_COVERAGE,
) -> pd.DataFrame:
    """측정소별 기간 평균 `pm10, pm25`와 유효 측정 비율(`coverage_pm10/pm25`).

    기간은 `start <= time < end` (None 이면 전체). 유효 비율이 `min_coverage` 미만인 물질은 평균을 비운다.
    비율의 분모는 기간 안의 시간 수(가장 많이 측정한 측정소 기준)다.
    """
    require(stations, STATION_COLUMNS, "측정소 데이터")
    s = stations
    if start is not None:
        s = s[s["time"] >= pd.Timestamp(start)]
    if end is not None:
        s = s[s["time"] < pd.Timestamp(end)]
    if s.empty:
        raise ValueError("지정한 기간에 측정값이 없습니다.")
    expected = s.groupby("station")["time"].nunique().max()
    g = s.groupby("station")
    out = g[["lat", "lon"]].first()
    for col in ["pm10", "pm25"]:
        out[f"coverage_{col}"] = g[col].count() / expected
        out[col] = g[col].mean().where(out[f"coverage_{col}"] >= min_coverage)
    return out.reset_index()


def estimate_pm(
    places: pd.DataFrame,
    stations: pd.DataFrame,
    start: str | pd.Timestamp | None = None,
    end: str | pd.Timestamp | None = None,
    power: float = IDW_POWER,
) -> pd.DataFrame:
    """측정소 점 자료를 장소 위치로 보간해 `pm10`, `pm25`(㎍/㎥) 컬럼을 가진 DataFrame을 반환한다.

    방법: 측정소별 기간 평균(`station_means`) -> 역거리가중 `w = 1 / d^power`. 측정소와 1 m 안이면 그 값.
    `nearest_station_km`(가장 가까운 측정소 거리)도 함께 돌려준다: 클수록 추정 불확실성이 크다.
    """
    require(places, ["lat", "lon"], "장소 데이터")
    means = station_means(stations, start, end)
    result = pd.DataFrame(index=places.index)
    p_coords = places[["lat", "lon"]].to_numpy(float)
    for col in ["pm10", "pm25"]:
        valid = means.dropna(subset=[col])
        if valid.empty:
            result[col] = np.nan
            continue
        s_lat, s_lon, vals = valid["lat"].to_numpy(), valid["lon"].to_numpy(), valid[col].to_numpy()
        est = []
        for lat, lon in p_coords:
            d = haversine_m(lat, lon, s_lat, s_lon)
            if d.min() < 1.0:
                est.append(float(vals[d.argmin()]))
            else:
                w = 1.0 / d**power
                est.append(float((w * vals).sum() / w.sum()))
        result[col] = est
    s_lat, s_lon = means["lat"].to_numpy(), means["lon"].to_numpy()
    result["nearest_station_km"] = [haversine_m(lat, lon, s_lat, s_lon).min() / 1000 for lat, lon in p_coords]
    return result
