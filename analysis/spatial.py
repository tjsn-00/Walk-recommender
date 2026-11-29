"""[A] 공간 데이터: 가로수·공원 집계.

정의는 `docs/result-schema.md`의 "지표 정의". 공공데이터의 한글 컬럼명(위도, 경도, 공원명, 공원면적,
소재지지번주소 등)도 알아서 맞춘다 (`analysis/common.py`의 COLUMN_ALIASES).
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from analysis.common import district_from_address, haversine_m, rename_columns, require
from analysis.scoring import TREE_BAND_M, tree_band

# 세종특별자치시를 넉넉히 감싸는 범위. 좌표가 뒤바뀌었거나 0인 행을 거른다.
LAT_RANGE = (36.3, 36.9)
LON_RANGE = (127.0, 127.6)

PLACE_COLUMNS = ["place_id", "name", "kind", "district", "lat", "lon", "area_m2"]


def _read_csv(path: str | Path) -> pd.DataFrame:
    # utf-8-sig: BOM 이 붙은 파일(엑셀 저장)도 읽는다. 공공데이터의 cp949 파일은 utf-8 로 바꿔 두고 쓴다.
    return pd.read_csv(path, encoding="utf-8-sig", dtype=str)


def _clean_coords(df: pd.DataFrame) -> pd.DataFrame:
    df = df.assign(lat=pd.to_numeric(df["lat"], errors="coerce"), lon=pd.to_numeric(df["lon"], errors="coerce"))
    ok = df["lat"].between(*LAT_RANGE) & df["lon"].between(*LON_RANGE)
    return df[ok]


def load_trees(path: str | Path) -> pd.DataFrame:
    """가로수 위치 원본을 읽어 `lat`, `lon` 컬럼을 가진 DataFrame으로 반환한다.

    원본은 `data/raw/`에 있으며 커밋하지 않는다(공공누리 4유형). 좌표가 없거나 범위를 벗어난 행은 버린다.
    """
    df = rename_columns(_read_csv(path), ["lat", "lon"])
    require(df, ["lat", "lon"], "가로수 데이터")
    return _clean_coords(df)[["lat", "lon"]].reset_index(drop=True)


def _load_place_file(path: str | Path, kind: str, prefix: str) -> pd.DataFrame:
    df = rename_columns(_read_csv(path), ["place_id", "name", "lat", "lon", "area_m2", "address"])
    require(df, ["name", "lat", "lon"], f"{kind} 데이터")
    df = _clean_coords(df)
    if "place_id" not in df.columns:
        df = df.assign(place_id=[f"{prefix}{i:03d}" for i in range(1, len(df) + 1)])
    if "district" not in df.columns:
        df = df.assign(district=district_from_address(df["address"]) if "address" in df.columns else None)
    area = pd.to_numeric(df["area_m2"], errors="coerce") if "area_m2" in df.columns else np.nan
    return df.assign(kind=kind, area_m2=area)[PLACE_COLUMNS]


def load_places(parks_path: str | Path, trails_path: str | Path | None = None) -> pd.DataFrame:
    """공원·산책로를 합쳐 `place_id, name, kind, district, lat, lon, area_m2` 컬럼으로 반환한다.

    산책로는 대표점 하나(lat, lon)로 다루고 면적은 비운다. 스키마는 `docs/result-schema.md` 참고.
    """
    parts = [_load_place_file(parks_path, "park", "P")]
    if trails_path is not None:
        trails = _load_place_file(trails_path, "trail", "T")
        parts.append(trails.assign(area_m2=np.nan))
    places = pd.concat(parts, ignore_index=True)
    dup = places["place_id"].duplicated(keep=False)
    if dup.any():
        raise ValueError(f"place_id 중복: {sorted(places.loc[dup, 'place_id'])}")
    return places


def tree_density(places: pd.DataFrame, trees: pd.DataFrame, radius_m: float = TREE_BAND_M) -> pd.Series:
    """각 장소 **경계 바깥 `radius_m` 띠** 안의 가로수 밀도(그루/ha)를 `places`와 같은 인덱스의 Series로 반환한다.

    경계는 면적을 같은 넓이의 원으로 근사한다 (`analysis.scoring.tree_band`). 면적이 없으면 대표점 반경 원.
    """
    require(places, ["lat", "lon", "area_m2"], "장소 데이터")
    require(trees, ["lat", "lon"], "가로수 데이터")
    band = tree_band(places["area_m2"], band_m=radius_m)
    t_lat = trees["lat"].to_numpy(float)
    t_lon = trees["lon"].to_numpy(float)
    counts = []
    for (lat, lon), inner, outer in zip(places[["lat", "lon"]].to_numpy(float), band["inner_m"], band["outer_m"]):
        d = haversine_m(lat, lon, t_lat, t_lon)
        counts.append(int(((d > inner) & (d <= outer)).sum()))
    return pd.Series(np.array(counts) / band["area_ha"].to_numpy(), index=places.index, name="tree_density")
