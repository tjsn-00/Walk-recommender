"""[C] 웹앱을 열 때마다 에어코리아 실시간 관측으로 장소별 미세먼지를 다시 추정한다.

- 측정소 값: 에어코리아 대기오염정보 '시도별 실시간 측정정보 조회' (지역마다 1번 호출, 측정소별 최신 정시 값)
- 측정소 좌표: 에어코리아 측정소정보 '측정소 목록' (하루 1번)
- 측정소와 추정 방식은 A와 같다 (analysis.ab.collect.REGIONS, analysis.ab.metrics.estimate_air).
  서울은 가까운 유효 측정소 2~3곳을 거리 제곱의 역수로 가중하고, 조치원은 조치원읍 측정소 값을 쓴다.
- 공공데이터포털 하루 호출 한도를 지키려고 받은 값은 10분 동안 다시 쓴다 (실패하면 1분 뒤 다시 시도).
  측정소 좌표를 못 받으면 last_error 에 남기고 좌표만 1분 뒤 다시 받는다 (그동안 서울은 추정하지 못한다).
- 받으러 가는 동안에는 그 요청 하나만 기다리고(한 번에 최대 5초씩), 다른 요청은 받아 둔 값을 바로 쓴다.
- 인증키(AIRKOREA_SERVICE_KEY)가 없거나 받을 수 없으면 None 을 돌려준다. 백엔드는 그때 파일 값을 쓴다 (3시간 지나면 비움).
  예상 못 한 오류가 나도 웹앱 요청이나 서버 시작을 막지 않는다.
"""

from __future__ import annotations

import logging
import os
import threading
import time
from datetime import datetime

import pandas as pd

from analysis.ab.collect import REGIONS, coords, fetch, pollutant, stamp
from analysis.ab.metrics import estimate_air, time_text

log = logging.getLogger("uvicorn.error")

REFRESH_SECONDS = 600  # 받은 관측을 다시 쓰는 시간
RETRY_SECONDS = 60  # 받기에 실패하면 이만큼 뒤에 다시 시도
STATION_SECONDS = 86_400  # 측정소 좌표를 다시 받는 간격
FETCH_TIMEOUT = 5  # 호출 한 번을 기다리는 최대 시간(초). 웹앱 요청이 오래 멈추지 않게
KEEP_SECONDS = 4 * 3600  # 추정에 쓰는 최근 3개 정시보다 조금 넉넉히 남긴다
OUTPUT_COLUMNS = ["pm10", "pm25", "air_observed_at_kst", "air_method"]

_lock = threading.Lock()  # 받아 둔 값(_state)을 읽고 쓸 때
_refresh_lock = threading.Lock()  # 한 번에 한 요청만 받으러 간다
_state: dict = {}


def reset() -> None:
    """받아 둔 값을 비운다 (테스트용)."""
    with _lock:
        _state.clear()
        _state.update(
            next_fetch=0.0,  # 관측을 다시 받을 시각
            rows={},  # (지역, 측정소, 정시) -> 관측
            readings_error=None,
            stations={},  # (지역, 측정소) -> (위도, 경도)
            stations_at=0.0,  # 좌표를 받은 시각
            stations_retry_at=0.0,  # 좌표 받기에 실패한 뒤 다시 시도할 시각
            stations_error=None,
        )


reset()


def service_key() -> str:
    return os.getenv("AIRKOREA_SERVICE_KEY", "").strip()


def _city_air(item: dict, names: list[str]) -> bool:
    """A가 쓰는 측정소(서울 25개 구, 조치원읍)의 도시대기 측정망 행인지."""
    return item.get("stationName") in names and item.get("mangName") in (None, "", "도시대기")


def _load_stations(key: str) -> dict:
    stations = {}
    for region, (city, names) in REGIONS.items():
        for item in fetch(key, "MsrstnInfoInqireSvc/getMsrstnList", timeout=FETCH_TIMEOUT, addr=city, numOfRows=500):
            if _city_air(item, names):
                lon, lat = coords(item)
                if lat is not None:
                    stations[(region, item["stationName"])] = (lat, lon)
    if not stations:  # 빈 목록이면 매 요청마다 다시 부르지 않게 실패로 다룬다
        raise ValueError("측정소 좌표가 없습니다.")
    return stations


def _load_readings(key: str) -> list[dict]:
    rows = []
    for region, (city, names) in REGIONS.items():
        items = fetch(key, "ArpltnInforInqireSvc/getCtprvnRltmMesureDnsty", timeout=FETCH_TIMEOUT,
                      sidoName=city, numOfRows=200, ver="1.3")
        for item in items:
            if not _city_air(item, names):
                continue
            try:
                observed = stamp(item.get("dataTime"))
            except (TypeError, ValueError):
                continue
            rows.append({
                "region": region, "name": item["stationName"], "stamp": observed,
                "pm10": pollutant(item, "pm10"), "pm25": pollutant(item, "pm25"),
            })
    return rows


def _stations_due(now: float) -> bool:
    """좌표를 받으러 갈 때인지: 없거나 하루가 지났고, 실패했다면 1분이 지났을 때. _lock 을 잡은 채로 부른다."""
    stale = not _state["stations"] or now - _state["stations_at"] >= STATION_SECONDS
    return stale and now >= _state["stations_retry_at"]


def _due(now: float) -> bool:
    """관측(10분마다)이나 좌표를 받으러 갈 때인지. _lock 을 잡은 채로 부른다."""
    return now >= _state["next_fetch"] or _stations_due(now)


def _refresh(key: str, now: float) -> None:
    """측정소 좌표(하루 1번)와 최신 관측(10분마다)을 받아 쌓는다. 호출하는 동안에는 _lock 을 잡지 않는다."""
    with _lock:
        stations_due, readings_due = _stations_due(now), now >= _state["next_fetch"]
    if stations_due:
        try:
            stations = _load_stations(key)
        except ValueError as e:
            # 좌표가 없으면 서울은 추정하지 못한다(조치원은 측정소 1곳 값이라 된다). 오류로 보여 주고 좌표만 1분 뒤 다시 받는다
            with _lock:
                _state["stations_error"] = f"측정소 좌표 조회 실패: {e}"
                _state["stations_retry_at"] = now + RETRY_SECONDS
            log.warning("측정소 좌표 조회 실패 (%s). 1분 뒤 다시 시도합니다.", e)
        else:
            with _lock:
                _state.update(stations=stations, stations_at=now, stations_retry_at=0.0, stations_error=None)
    if not readings_due:
        return
    try:
        readings = _load_readings(key)
    except ValueError as e:
        with _lock:
            _state["readings_error"], _state["next_fetch"] = str(e), now + RETRY_SECONDS
        log.warning("실시간 대기질 조회 실패 (%s). 받아 둔 값이나 파일 값을 씁니다.", e)
        return
    with _lock:
        rows = _state["rows"]
        for row in readings:
            rows[(row["region"], row["name"], row["stamp"])] = row
        for old in [k for k, row in rows.items() if row["stamp"] < now - KEEP_SECONDS]:
            del rows[old]
        _state["readings_error"], _state["next_fetch"] = None, now + REFRESH_SECONDS


def live_pm(places: pd.DataFrame, now: float | None = None) -> pd.DataFrame | None:
    """장소별 실시간 미세먼지 추정 (`pm10`, `pm25`, `air_observed_at_kst`, `air_method`). 쓸 수 없으면 None.

    추정하지 못한 장소(측정소 값이 모자람 등)는 그 행이 비어 있다.
    """
    key = service_key()
    if not key:
        return None
    now = time.time() if now is None else now
    with _lock:
        due = _due(now)
    if due and _refresh_lock.acquire(blocking=False):  # 이미 다른 요청이 받으러 갔으면 기다리지 않는다
        try:
            with _lock:
                due = _due(now)
            if due:
                _refresh(key, now)
        except Exception as e:  # 예상 못 한 오류도 웹앱 요청·서버 시작을 막지 않는다 (받아 둔 값이나 파일 값)
            log.exception("실시간 대기질 갱신 중 예상 못 한 오류")
            with _lock:
                _state["readings_error"] = f"예상 못 한 오류: {type(e).__name__}"
                _state["next_fetch"] = _state["stations_retry_at"] = now + RETRY_SECONDS
        finally:
            _refresh_lock.release()
    with _lock:
        # 좌표는 추정할 때 붙인다: 좌표를 나중에 받아도 받아 둔 관측으로 서울을 바로 추정한다
        stations = _state["stations"]
        rows = []
        for row in _state["rows"].values():
            lat, lon = stations.get((row["region"], row["name"]), (None, None))
            rows.append(dict(row, lat=lat, lon=lon))
    if not rows:
        return None

    by_region: dict[str, list[dict]] = {}
    for row in rows:
        by_region.setdefault(row["region"], []).append(row)
    out = pd.DataFrame(index=places.index, columns=OUTPUT_COLUMNS, dtype=object)
    for idx, region, lat, lon in zip(places.index, places["region"], places["lat"], places["lon"]):
        result = estimate_air({"region": region, "lat": float(lat), "lon": float(lon)}, by_region.get(region, []), int(now))
        if result.get("observed_at"):
            out.at[idx, "pm10"] = result["values"]["pm10"]["value"]
            out.at[idx, "pm25"] = result["values"]["pm25"]["value"]
            # 파일(A의 export)과 같은 형식: 시간대 없는 한국시간
            out.at[idx, "air_observed_at_kst"] = datetime.fromisoformat(result["observed_at"]).replace(tzinfo=None).isoformat()
            out.at[idx, "air_method"] = result["method"]
    out[["pm10", "pm25"]] = out[["pm10", "pm25"]].astype(float)
    return out


def status() -> dict:
    """/health 에 보여 줄 상태. 호출은 하지 않는다."""
    with _lock:
        latest = max((row["stamp"] for row in _state["rows"].values()), default=None)
        return {
            "live": bool(service_key()),
            "latest_observed_kst": time_text(latest),
            "last_error": _state["readings_error"] or _state["stations_error"],
        }
