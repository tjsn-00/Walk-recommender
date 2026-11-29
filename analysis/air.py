"""[A] 대기질 패턴·보간. (스텁 — 구현은 담당자가 채운다)"""

from __future__ import annotations

import pandas as pd


def load_station_measurements(path: str) -> pd.DataFrame:
    """측정소별 대기오염물질 측정값을 읽어 `station, lat, lon, time, pm10, pm25` 컬럼으로 반환한다."""
    raise NotImplementedError


def estimate_pm(places: pd.DataFrame, stations: pd.DataFrame) -> pd.DataFrame:
    """측정소 점 자료를 장소 위치로 보간해 `pm10`, `pm25`(㎍/㎥) 컬럼을 가진 DataFrame을 반환한다.

    측정소 점 기반 추정치이므로 불확실성이 있다. 보간 방법과 한계는 노트북·문서에 기록한다.
    """
    raise NotImplementedError
