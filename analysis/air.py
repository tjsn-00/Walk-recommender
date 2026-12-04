"""조치원 공원별 미세먼지 추정치를 붙여 추천용 CSV를 만든다."""

import numpy as np
import pandas as pd

from analysis.scoring import INPUT_COLUMNS
from analysis.spatial import INTERIM, distances_m


# 1차 시연에 사용하는 조치원읍 측정소의 과거 관측 시각(한국시간)
OBSERVED_AT = "2026-11-12 17:00"


def load_station_measurements(path=None):
    """기본 관측값 또는 측정소 CSV를 읽는다."""
    if path is None:
        # 출처: 공기나침반에 재게시된 에어코리아 조치원읍 관측값
        # 농도 단위: ㎍/㎥
        frame = pd.DataFrame([{
            "station": "조치원읍",
            "time": OBSERVED_AT,
            "lat": np.nan,
            "lon": np.nan,
            "pm10": 59,
            "pm25": 48,
        }])
    else:
        frame = pd.read_csv(path)

    frame["time"] = pd.to_datetime(frame["time"], errors="raise")

    if frame[["station", "time"]].isna().any().any():
        raise ValueError("측정소 이름이나 관측 시각이 비어 있습니다.")

    if frame.duplicated(["station", "time"]).any():
        raise ValueError("같은 측정소와 시각의 관측값이 중복되었습니다.")

    for column in ["pm10", "pm25"]:
        values = pd.to_numeric(frame[column].replace("-", np.nan), errors="raise")
        frame[column] = values.where(values.ge(0) & np.isfinite(values))

    return frame


def estimate_pm(places, stations):
    """같은 시각의 측정소 관측값으로 장소별 PM10과 PM2.5를 추정한다."""
    if stations.empty or stations["time"].nunique() != 1:
        raise ValueError("관측 시각 한 개에 해당하는 자료를 넣어주세요.")

    result = pd.DataFrame(index=places.index, columns=["pm10", "pm25"],
                          dtype=float)

    # 현재 시연은 조치원읍 측정소 한 곳의 값을 세 공원에 공통 적용한다.
    if len(stations) == 1:
        for column in result.columns:
            result[column] = stations[column].iloc[0]
        return result

    # 측정소가 여러 곳이면 가까운 측정소의 값에 더 큰 가중치를 준다.
    if stations[["lat", "lon"]].isna().any().any():
        raise ValueError("측정소가 여러 곳이면 각 측정소의 좌표가 필요합니다.")

    for place in places.itertuples():
        distances = distances_m(place.lat, place.lon, stations)

        for column in result.columns:
            valid = stations[column].notna().to_numpy()
            values = stations.loc[valid, column].to_numpy()
            d = distances[valid]

            if len(values) == 0:
                continue
            if (d == 0).any():
                estimate = values[d == 0].mean()
            else:
                estimate = np.average(values, weights=1 / d**2)

            result.loc[place.Index, column] = estimate

    return result


def main():
    spatial_file = INTERIM / "places_spatial.csv"
    if not spatial_file.exists():
        raise FileNotFoundError("먼저 python -m analysis.spatial 을 실행하세요.")

    places = pd.read_csv(spatial_file, dtype={"place_id": str})
    stations = load_station_measurements()
    estimates = estimate_pm(places, stations)
    features = places.join(estimates)

    # 버스정류장 거리는 현우님 담당으로, 전달 파일에서는 빈칸으로 둔다.
    features["bus_stop_m"] = np.nan

    output = INTERIM / "places_features.csv"
    features[INPUT_COLUMNS].to_csv(output, index=False, encoding="utf-8-sig")

    print(f"관측 시각: {OBSERVED_AT} KST / 측정소: 조치원읍")
    print(features[["name", "tree_density", "pm10", "pm25"]].to_string(index=False))
    print(f"저장 완료: {output}")


if __name__ == "__main__":
    main()