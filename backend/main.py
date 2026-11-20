"""walk-recommender 백엔드. 계약: docs/api-spec.md"""

from __future__ import annotations

import logging
import os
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

log = logging.getLogger("uvicorn.error")

# 기본 기준 좌표: 세종특별자치시 조치원읍 중심 (조치원역 부근 근사값)
DEFAULT_CENTER = (36.6010, 127.2960)
EARTH_RADIUS_M = 6_371_000.0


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


PLACES_FILE = resolve_places_path()
PLACES = pd.read_csv(PLACES_FILE)
log.info("장소 %d건 로드: %s", len(PLACES), PLACES_FILE)

app = FastAPI(title="walk-recommender")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


def haversine_m(lat: float, lon: float, lats: pd.Series, lons: pd.Series) -> np.ndarray:
    """기준 좌표에서 각 장소까지의 거리(m)."""
    p1, p2 = np.radians(lat), np.radians(lats.to_numpy())
    dphi = p2 - p1
    dlmb = np.radians(lons.to_numpy() - lon)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dlmb / 2) ** 2
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))


def nearby(lat: float, lon: float, radius_m: float, kind: str | None) -> pd.DataFrame:
    """반경·종류 필터를 적용하고 `distance_m` 컬럼을 붙인다."""
    df = PLACES if kind is None else PLACES[PLACES["kind"] == kind]
    df = df.assign(distance_m=haversine_m(lat, lon, df["lat"], df["lon"]))
    return df[df["distance_m"] <= radius_m]


def to_records(df: pd.DataFrame) -> list[dict]:
    """NaN -> None 으로 바꿔 JSON 직렬화 가능한 dict 목록으로 변환한다."""
    df = df.round({"distance_m": 1, "score_total": 4})
    return df.astype(object).where(df.notna(), None).to_dict(orient="records")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.get("/places")
def places(
    lat: float = DEFAULT_CENTER[0],
    lon: float = DEFAULT_CENTER[1],
    radius_m: float = Query(5000, gt=0),
    kind: Literal["park", "trail"] | None = None,
    limit: int = Query(50, ge=1, le=500),
) -> list[dict]:
    """반경 안 장소를 가까운 순으로 반환한다."""
    df = nearby(lat, lon, radius_m, kind).sort_values("distance_m").head(limit)
    return to_records(df)


@app.get("/recommend")
def recommend(
    lat: float = DEFAULT_CENTER[0],
    lon: float = DEFAULT_CENTER[1],
    radius_m: float = Query(5000, gt=0),
    w_tree: float = Query(0.4, ge=0),
    w_air: float = Query(0.3, ge=0),
    w_access: float = Query(0.3, ge=0),
    limit: int = Query(50, ge=1, le=500),
) -> list[dict]:
    """가중치(합 1로 정규화)로 score_total 을 재계산해 높은 순으로 반환한다."""
    total = w_tree + w_air + w_access
    if total == 0:
        raise HTTPException(status_code=400, detail="가중치의 합이 0 입니다.")
    df = nearby(lat, lon, radius_m, None)
    df = df.assign(
        score_total=(
            w_tree * df["score_tree"] + w_air * df["score_air"] + w_access * df["score_access"]
        )
        / total
    )
    return to_records(df.sort_values("score_total", ascending=False).head(limit))
