"""조치원 공원 주변에 등록된 가로수 밀도를 계산한다."""

from pathlib import Path

import numpy as np
import pandas as pd

from analysis.scoring import EARTH_RADIUS_M, TREE_BAND_M, tree_band


ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"

# 공원 대표 좌표는 위도·경도, 면적은 제곱미터 단위다.
# region 은 지역 구분 ID (analysis/ab 의 ab_region 과 같은 값: jochiwon, seoul).
# C의 점수는 이 값별로 따로 정규화한다 (docs/result-schema.md).
PARK_COLUMNS = [
    "place_id", "name", "kind", "district", "lat", "lon", "area_m2", "region"
]

PARKS = [
    ("36110-00027", "제3호공원", "park", "조치원읍",
     36.59492364, 127.3001104, 1610, "jochiwon"),
    ("36110-00035", "제13호공원", "park", "조치원읍",
     36.60437070, 127.2915945, 1722, "jochiwon"),
    ("36110-00037", "제15호공원", "park", "조치원읍",
     36.60150140, 127.2886644, 1722, "jochiwon"),
]


def load_places(parks_path=None, trails_path=None):
    """기본 공원 3곳 또는 팀 형식으로 정리한 장소 CSV를 읽는다."""
    if parks_path is None:
        parks = pd.DataFrame(PARKS, columns=PARK_COLUMNS)
    else:
        parks = pd.read_csv(parks_path, dtype={"place_id": str})
        parks["kind"] = "park"

    if parks_path is None and trails_path is None:
        # 전국길관광정보표준데이터의 조천연꽃공원 주차장 출발 코스.
        # 이정표의 추정 출발 좌표. 밀도는 출발점 주변 300m만 나타낸다.
        trail = ("trail-jocheon-cherry", "조천변 벚꽃길", "trail", "조치원읍",
                 36.58557, 127.29981, np.nan, "jochiwon")
        parks = pd.concat([parks, pd.DataFrame([trail], columns=PARK_COLUMNS)],
                          ignore_index=True)

    if trails_path is not None:
        trails = pd.read_csv(trails_path, dtype={"place_id": str})
        trails["kind"] = "trail"
        parks = pd.concat([parks, trails], ignore_index=True)

    return parks.reindex(columns=PARK_COLUMNS)


def load_trees(path):
    """산림청 원본에서 세종시 가로수를 골라 위도·경도로 변환한다."""
    from pyproj import Transformer

    columns = [
        "시군구명", "지역X좌표", "지역Y좌표",
        "좌표계코드", "시군구별가로수번호"
    ]
    raw = pd.read_csv(path, encoding="cp949", usecols=columns)
    city = raw[raw["시군구명"].str.contains("세종", na=False)]

    # 좌표계를 확인한 기록만 거리 계산에 사용한다.
    usable = city[city["좌표계코드"].isin(["EPSG:5179", "EPSG:5186"])]
    usable = usable.dropna(
        subset=["지역X좌표", "지역Y좌표", "시군구별가로수번호"]
    )

    if usable.empty:
        raise ValueError("좌표를 변환할 수 있는 세종시 가로수가 없습니다.")

    parts = []
    for crs, group in usable.groupby("좌표계코드"):
        transformer = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)
        lon, lat = transformer.transform(
            group["지역X좌표"].to_numpy(),
            group["지역Y좌표"].to_numpy(),
            errcheck=True,
        )
        part = group.assign(lon=lon, lat=lat)
        parts.append(part[["시군구별가로수번호", "lat", "lon"]])

    trees = pd.concat(parts, ignore_index=True)
    print(f"세종시 기록 {len(city):,}행 / 좌표 변환 {len(trees):,}행")
    return trees


def distances_m(lat, lon, points):
    """기준 좌표에서 각 지점까지의 직선거리를 미터로 계산한다."""
    lat1 = np.radians(lat)
    lat2 = np.radians(points["lat"].to_numpy())
    delta_lon = np.radians(points["lon"].to_numpy() - lon)

    a = (
        np.sin((lat2 - lat1) / 2) ** 2
        + np.cos(lat1) * np.cos(lat2) * np.sin(delta_lon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


def tree_inventory(places, trees, radius_m=TREE_BAND_M):
    """공원 경계 바깥 띠 안의 고유 가로수 관리번호 수를 면적(ha)으로 나눈다."""
    if radius_m <= 0:
        raise ValueError("띠의 폭은 0보다 커야 합니다.")
    if trees.empty:
        return pd.DataFrame(index=places.index, columns=["registered_tree_count", "tree_density"], dtype=float)

    # 현우님의 점수 코드와 같은 기준으로 공원별 띠 면적을 구한다.
    bands = tree_band(places["area_m2"], radius_m)
    densities = []
    counts = []

    for place, band in zip(places.itertuples(), bands.itertuples()):
        distance = distances_m(place.lat, place.lon, trees)
        inside = (distance > band.inner_m) & (distance <= band.outer_m)
        count = trees.loc[inside, "시군구별가로수번호"].nunique()
        density = count / band.area_ha
        counts.append(count)
        densities.append(density)
        print(f"{place.name}: 관리번호 {count}개, {density:.2f}그루/ha")

    return pd.DataFrame({"registered_tree_count": counts, "tree_density": densities},
                        index=places.index)


def tree_density(places, trees, radius_m=TREE_BAND_M):
    return tree_inventory(places, trees, radius_m)["tree_density"]


def spatial_features(places, trees):
    out = places.join(tree_inventory(places, trees))
    out["tree_scope"] = np.where(out["kind"].eq("trail"), "출발점 반경 300m", "등면적 원 경계 바깥 300m")
    out["registered_density"] = out["tree_density"]
    # 등록 자료가 없는 출발점을 나무가 없는 산책로로 점수화하지 않는다.
    out.loc[out["kind"].eq("trail") & out["registered_tree_count"].eq(0), "tree_density"] = np.nan
    return out


def main():
    places = load_places()
    trees = load_trees(RAW / "forest_trees.csv")
    places = spatial_features(places, trees)

    INTERIM.mkdir(parents=True, exist_ok=True)
    output = INTERIM / "places_spatial.csv"
    places.to_csv(output, index=False, encoding="utf-8-sig")
    print(f"저장 완료: {output}")


if __name__ == "__main__":
    main()
