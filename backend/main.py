"""walk-recommender 백엔드. 계약: docs/api-spec.md"""

from __future__ import annotations

from datetime import timedelta, timezone
from functools import lru_cache
import logging
import os
import sys
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware

BACKEND_DIR = Path(__file__).resolve().parent
ROOT_DIR = BACKEND_DIR.parent
load_dotenv(BACKEND_DIR / ".env")

# 점수 계산은 분석 코드와 같은 함수를 써서 결과가 어긋나지 않게 한다.
sys.path.insert(0, str(ROOT_DIR))
from analysis.scoring import DEFAULT_WEIGHTS, REGION_CENTERS, air_score, ensure_region, total_score  # noqa: E402
from backend import live_air  # noqa: E402

log = logging.getLogger("uvicorn.error")

# 기본 기준 좌표: 세종특별자치시 조치원읍 중심 (조치원역 부근 근사값)
DEFAULT_CENTER = (36.6010, 127.2960)
EARTH_RADIUS_M = 6_371_000.0
DEFAULT_CORS_ORIGINS = ["http://localhost:3000"]

# 지역 구분 ID: analysis/scoring.py 의 REGION_CENTERS 와 같은 값 (jochiwon, seoul). 지역을 늘리면 그쪽만 고친다.
RegionId = Literal[tuple(REGION_CENTERS)]  # type: ignore[valid-type]
Kind = Literal["park", "trail"]


def cors_origins() -> list[str]:
    """CORS_ORIGINS(쉼표로 구분)에 적은 프론트엔드 주소만 허용한다. 비우면 로컬 개발 주소."""
    raw = os.getenv("CORS_ORIGINS", "")
    origins = [o.strip().rstrip("/") for o in raw.split(",") if o.strip()]
    return origins or list(DEFAULT_CORS_ORIGINS)


def resolve_places_path() -> Path:
    """PLACES_PATH -> data/processed/places_scored.csv -> 샘플 순으로 데이터 파일을 고른다."""
    env_path = os.getenv("PLACES_PATH")
    if env_path:
        p = Path(env_path)
        if p.exists():
            return p
        log.warning("PLACES_PATH=%s 가 없어 다음 후보로 폴백합니다.", env_path)
    processed = ROOT_DIR / "data" / "processed" / "places_scored.csv"
    if processed.exists():
        return processed
    sample = BACKEND_DIR / "sample" / "places_scored.sample.csv"
    log.warning("분석 결과 파일이 없어 가짜 샘플 데이터로 폴백합니다: %s", sample)
    return sample


# 실시간 값이나 3시간 만료 표시를 나중에 넣는 열. pandas 3은 형식이 다른 값을 넣으면 TypeError 를 내서
# (정수만 있는 pm10, 비어 있어 실수로 읽힌 air_method 등) 읽을 때 형식을 맞춘다
AIR_NUMBER_COLUMNS = ("pm10", "pm25", "score_air")
AIR_TEXT_COLUMNS = ("air_observed_at_kst", "air_method")


@lru_cache(maxsize=1)
def _read_places(path: Path, modified_ns: int, size: int) -> pd.DataFrame:
    # 예전 결과 파일처럼 region 이 없으면 좌표로 채운다 (점수는 지역별로 계산하므로 꼭 필요)
    frame = ensure_region(pd.read_csv(path))
    for column in AIR_NUMBER_COLUMNS:
        if column in frame:
            frame[column] = pd.to_numeric(frame[column], errors="coerce").astype(float)
    for column in AIR_TEXT_COLUMNS:
        if column in frame:
            frame[column] = frame[column].astype(object)
    return frame


def with_live_air(snapshot: pd.DataFrame) -> pd.DataFrame:
    """에어코리아 실시간 관측이 있으면 미세먼지와 점수를 그 값으로 바꾼다 (웹앱을 열 때마다 최신 정시 값).

    인증키가 없거나 조회에 실패하면 파일 값을 그대로 둔다. 추정하지 못한 장소도 파일 값을 둔다.
    """
    try:
        live = live_air.live_pm(snapshot)
    except Exception:  # 실시간 쪽 오류로 웹앱 요청이나 서버 시작이 막히지 않게 한다
        log.exception("실시간 미세먼지를 반영하지 못해 파일 값을 씁니다.")
        return snapshot
    if live is None:
        return snapshot
    got = live["pm10"].notna() & live["pm25"].notna()
    if not got.any():
        return snapshot
    snapshot = snapshot.copy()
    for column in live_air.OUTPUT_COLUMNS:
        if column not in snapshot:
            snapshot[column] = np.nan if column in AIR_NUMBER_COLUMNS else None
        snapshot.loc[got, column] = live.loc[got, column]
    snapshot["score_air"] = air_score(snapshot["pm10"], snapshot["pm25"]).round(4)
    snapshot["score_total"] = total_score(snapshot, **DEFAULT_WEIGHTS).round(4)
    return snapshot


def current_places() -> pd.DataFrame:
    path = resolve_places_path()
    stat = path.stat()
    snapshot = with_live_air(_read_places(path, stat.st_mtime_ns, stat.st_size))
    if "air_observed_at_kst" not in snapshot:
        return snapshot
    observed = pd.to_datetime(snapshot["air_observed_at_kst"], errors="coerce")
    now = pd.Timestamp.now(tz=timezone(timedelta(hours=9))).tz_localize(None)
    age = now - observed
    expired = ~age.between(pd.Timedelta(0), pd.Timedelta(hours=3))
    if expired.any() and snapshot.loc[expired, "score_air"].notna().any():
        snapshot = snapshot.copy()
        snapshot.loc[expired, ["pm10", "pm25", "score_air"]] = np.nan
        snapshot.loc[expired, "air_method"] = "최근 3시간 내 유효 관측 없음"
        snapshot["score_total"] = total_score(snapshot, **DEFAULT_WEIGHTS).round(4)
    return snapshot


PLACES_FILE = resolve_places_path()
PLACES = current_places()
log.info("장소 %d건 로드: %s", len(PLACES), PLACES_FILE)

CORS_ORIGINS = cors_origins()
app = FastAPI(title="walk-recommender")
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET"],
    allow_headers=["*"],
)
log.info("CORS 허용 주소: %s", CORS_ORIGINS)


def haversine_m(lat: float, lon: float, lats: pd.Series, lons: pd.Series) -> np.ndarray:
    """기준 좌표에서 각 장소까지의 거리(m)."""
    p1, p2 = np.radians(lat), np.radians(lats.to_numpy())
    dphi = p2 - p1
    dlmb = np.radians(lons.to_numpy() - lon)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))


def nearby(df: pd.DataFrame, lat: float, lon: float, radius_m: float) -> pd.DataFrame:
    """반경 필터를 적용하고 `distance_m` 컬럼을 붙인다."""
    df = df.assign(distance_m=haversine_m(lat, lon, df["lat"], df["lon"]))
    return df[df["distance_m"] <= radius_m]


def resolve_center(lat: float | None, lon: float | None, region: str | None) -> tuple[float, float]:
    """기준 좌표. lat·lon 을 주면 그 좌표, 둘 다 없으면 region 의 중심 (region 도 없으면 조치원 기본값)."""
    if lat is None and lon is None:
        return REGION_CENTERS[region] if region is not None else DEFAULT_CENTER
    if lat is None or lon is None:
        raise HTTPException(status_code=400, detail="lat 과 lon 은 함께 주세요.")
    return lat, lon


def filter_places(df: pd.DataFrame, kind: str | None, region: str | None) -> pd.DataFrame:
    """종류(`kind`)·지역(`region`) 필터. 주지 않은 조건으로는 거르지 않는다."""
    if kind is not None:
        df = df[df["kind"] == kind]
    if region is not None:
        df = df[df["region"] == region]
    return df


def to_records(df: pd.DataFrame) -> list[dict]:
    """NaN -> None 으로 바꿔 JSON 직렬화 가능한 dict 목록으로 변환한다."""
    df = df.round({"distance_m": 1, "score_total": 4})
    return df.astype(object).where(df.notna(), None).to_dict(orient="records")


@app.get("/health")
def health() -> dict:
    # air.live: 인증키가 있어 실시간 조회를 하는지, latest_observed_kst: 받아 둔 가장 최근 관측 정시
    return {"status": "ok", "air": live_air.status()}


@app.get("/places")
def places(
    lat: float | None = None,
    lon: float | None = None,
    radius_m: float = Query(5000, gt=0),
    kind: Kind | None = None,
    region: RegionId | None = None,
    limit: int = Query(50, ge=1, le=500),
) -> list[dict]:
    """반경 안 장소를 가까운 순으로 반환한다."""
    center = resolve_center(lat, lon, region)
    df = filter_places(current_places(), kind, region)
    df = nearby(df, *center, radius_m).sort_values("distance_m").head(limit)
    return to_records(df)


@app.get("/recommend")
def recommend(
    lat: float | None = None,
    lon: float | None = None,
    radius_m: float = Query(5000, gt=0),
    kind: Kind | None = None,
    region: RegionId | None = None,
    w_tree: float = Query(DEFAULT_WEIGHTS["w_tree"], ge=0),
    w_air: float = Query(DEFAULT_WEIGHTS["w_air"], ge=0),
    w_access: float = Query(DEFAULT_WEIGHTS["w_access"], ge=0),
    limit: int = Query(50, ge=1, le=500),
) -> list[dict]:
    """가중치(합 1로 정규화)로 score_total 을 재계산해 높은 순(같으면 가까운 순)으로 반환한다.

    결측 항목은 같은 지역 장소들의 중앙값으로 채우므로, 반경·종류·지역으로 거르기 전에 전체 데이터로 계산한다.
    그래서 필터를 바꿔도 각 장소의 점수는 그대로다.
    """
    center = resolve_center(lat, lon, region)
    snapshot = current_places()
    try:
        totals = total_score(snapshot, w_tree, w_air, w_access)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    df = filter_places(snapshot.assign(score_total=totals), kind, region)
    df = nearby(df, *center, radius_m)
    df = df.sort_values(["score_total", "distance_m"], ascending=[False, True])
    return to_records(df.head(limit))
