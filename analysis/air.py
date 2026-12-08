"""조치원읍 최근 7일의 관측을 정리하고 공원·산책로 추천 데이터를 갱신한다."""

import argparse
from datetime import timedelta, timezone
from getpass import getpass
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlencode
from urllib.request import urlopen

import numpy as np
import pandas as pd

from analysis.scoring import INPUT_COLUMNS, DEFAULT_OUTPUT, build_places_scored, ensure_region
from analysis.spatial import INTERIM, distances_m


STATION = "조치원읍"
KST = timezone(timedelta(hours=9))
API = "https://apis.data.go.kr/B552584/ArpltnInforInqireSvc/getMsrstnAcctoRltmMesureDnsty"
PM = ["pm10", "pm25"]


def fetch_station(key):
    """한달 자료를 페이지별로 읽는다. 날짜 필터는 KST로 별도 적용한다."""
    records = []
    page = 1
    while True:
        query = urlencode(dict(serviceKey=unquote(key.strip()), returnType="json",
                               stationName=STATION, dataTerm="MONTH", numOfRows=1000,
                               pageNo=page, ver="1.3"))
        try:
            with urlopen(API + "?" + query, timeout=20) as response:
                payload = json.load(response)["response"]
        except HTTPError as exc:
            raise ValueError(f"에어코리아 HTTP {exc.code}: 활용신청·키·쿼터를 확인하세요.") from None
        except (URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            raise ValueError(f"공식 API 응답을 읽지 못했습니다 ({type(exc).__name__}).") from None
        code = str(payload["header"]["resultCode"])
        if code not in ("0", "00"):
            raise ValueError(f"에어코리아 오류 코드 {code}. 인증키와 호출 한도를 확인하세요.")
        body = payload["body"]
        items = body.get("items") or []
        if not items and len(records) < int(body["totalCount"]):
            raise ValueError("에어코리아 페이지 누락")
        for item in items:
            row = {"time": item["dataTime"], "station": STATION}
            for pollutant in PM:
                flag = str(item.get(pollutant + "Flag") or "").strip()
                row[pollutant] = None if flag else item.get(pollutant + "Value")
            records.append(row)
        if len(records) >= int(body["totalCount"]):
            break
        page += 1
    return pd.DataFrame(records, columns=["time", "station", *PM])


def fetch_model_week(now, interim=INTERIM):
    """조치원 대표 좌표의 CAMS 격자 추정치를 관측과 별도 보관한다."""
    query = urlencode(dict(latitude=36.60, longitude=127.30, hourly="pm10,pm2_5",
                           timezone="Asia/Seoul", domains="cams_global", past_days=7,
                           forecast_days=1))
    url = "https://air-quality-api.open-meteo.com/v1/air-quality?" + query
    with urlopen(url, timeout=20) as response:
        data = json.load(response)
    if data["utc_offset_seconds"] != 32400:
        raise ValueError("요청한 한국시간 자료와 응답 시간대가 다릅니다.")
    units = data["hourly_units"]
    if any(units[k].replace("μ", "µ") != "µg/m³" for k in ("pm10", "pm2_5")):
        raise ValueError("응답 농도 단위를 확인하세요.")
    hourly = data["hourly"]
    series = pd.DataFrame({"time": pd.to_datetime(hourly["time"]), "pm10": hourly["pm10"],
                           "pm25": hourly["pm2_5"]}).set_index("time")
    end = pd.Timestamp(now).tz_convert(KST).tz_localize(None).floor("h")
    hours = pd.date_range(end=end, periods=168, freq="h", name="time")
    series = series.reindex(hours).apply(pd.to_numeric, errors="raise")
    series = series.where(np.isfinite(series) & series.ge(0))
    if series.dropna(how="all").empty:
        raise ValueError("최근 168시간에 모델 값이 없습니다.")
    result = series.reset_index().assign(source="CAMS Global / Open-Meteo",
                                         kind="격자 모델 추정", grid_lat=data["latitude"],
                                         grid_lon=data["longitude"])
    write_csv(result, interim / "air_week_model.csv")
    print(f"격자 모델 자료 저장: PM10 {series.pm10.count()}, PM2.5 {series.pm25.count()} / 168시간")
    return result


def load_station_measurements(path=None, key=None):
    """정규화한 시간별 CSV 또는 에어코리아 응답을 읽는다. 시각은 한국시간."""
    if path is not None:
        frame = pd.read_csv(path)
    else:
        key = key or os.getenv("AIRKOREA_SERVICE_KEY")
        if not key:
            raise ValueError("AIRKOREA_SERVICE_KEY가 필요합니다.")
        frame = fetch_station(key)
    required = {"station", "time", *PM}
    if not required.issubset(frame):
        raise ValueError(f"측정자료에 필요한 열: {', '.join(sorted(required))}")
    raw_time = frame["time"].astype(str).str.strip()
    midnight = raw_time.str.endswith(" 24:00")
    frame["time"] = pd.to_datetime(raw_time.str.replace(" 24:00", " 00:00", regex=False))
    frame.loc[midnight, "time"] += pd.Timedelta(days=1)
    frame = frame.drop_duplicates().copy()
    if frame["time"].dt.tz is not None:
        frame["time"] = frame["time"].dt.tz_convert(KST).dt.tz_localize(None)
    if frame["time"].dt.floor("h").ne(frame["time"]).any():
        raise ValueError("시간별 관측 시각은 정시여야 합니다.")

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

    # 현재 시연은 조치원읍 측정소 한 곳의 값을 각 장소에 공통 적용한다.
    if len(stations) == 1:
        for column in result.columns:
            result[column] = stations[column].iloc[0]
        return result

    # 측정소가 여러 곳이면 가까운 측정소의 값에 더 큰 가중치를 준다.
    if not {"lat", "lon"}.issubset(stations) or stations[["lat", "lon"]].isna().any().any():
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


def hourly_window(frame, now):
    """한국시간 정시 168개를 만든다. 빠진 관측은 비워 둔다."""
    end = pd.Timestamp(now).tz_convert(KST).tz_localize(None).floor("h")
    hours = pd.date_range(end=end, periods=168, freq="h", name="time")
    station = frame.loc[frame["station"].eq(STATION)].set_index("time")
    if station.index.has_duplicates:
        raise ValueError("같은 시각에 서로 다른 값이 있습니다.")
    return station[PM].reindex(hours)


def write_csv(frame, path):
    """읽는 중인 프로세스가 완성된 CSV만 보도록 한 번에 교체한다."""
    path.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, suffix=".tmp") as temp:
        tmp = Path(temp.name)
    try:
        frame.to_csv(tmp, index=False, encoding="utf-8-sig")
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def refresh(frame, places, now, interim=INTERIM, output=DEFAULT_OUTPUT):
    hourly = hourly_window(frame, now)
    valid = hourly.dropna(how="all")
    measured = valid.index[-1] if not valid.empty else pd.NaT
    local_now = pd.Timestamp(now).tz_convert(KST).tz_localize(None)
    fresh = pd.notna(measured) and local_now - measured <= pd.Timedelta(hours=3)
    features = places.drop(columns=PM, errors="ignore").copy()
    features[PM] = np.nan
    method = "유효 관측 없음"
    if fresh:
        # CSV에 다른 측정소 및 좌표까지 들어 있으면 같은 시각의 값만 보간한다.
        sample = frame.loc[frame["time"].eq(measured)].dropna(subset=PM, how="all")
        estimates = estimate_pm(places, sample)
        features[PM] = estimates
        method = "측정소 공통 추정" if len(sample) == 1 else "거리 제곱 역수 가중 추정"
    previous = interim / "places_features.csv"
    if "bus_stop_m" not in features:
        features["bus_stop_m"] = np.nan
    if previous.exists():
        old = pd.read_csv(previous, dtype={"place_id": str})
        if {"place_id", "bus_stop_m"}.issubset(old):
            old_values = old.set_index("place_id", verify_integrity=True)["bus_stop_m"]
            features["bus_stop_m"] = features["bus_stop_m"].fillna(features["place_id"].map(old_values))
    # 예전에 만든 places_spatial.csv 처럼 region 이 없으면 좌표로 채운다
    features = ensure_region(features)[INPUT_COLUMNS]
    scored = build_places_scored(features)

    history = hourly.reset_index().assign(station=STATION)
    profile = hourly.groupby(hourly.index.hour)[PM].agg(["count", "mean"])
    profile.columns = ["_".join(pair) for pair in profile.columns]
    profile.index.name = "hour_kst"
    write_csv(history, interim / "air_week.csv")
    write_csv(profile.round(2).reset_index(), interim / "air_hour_profile.csv")
    notes = features[["place_id", "name", *PM]].copy()
    notes["observed_kst"] = measured
    notes["method"] = method
    notes["stations"] = ", ".join(sample["station"].astype(str)) if fresh else ""
    notes["note"] = "측정소에서 추정한 농도. 장소별 현장 측정 없음."
    write_csv(notes, interim / "air_estimates.csv")
    write_csv(features, interim / "places_features.csv")
    scored["air_observed_at_kst"] = measured
    scored["air_method"] = method
    write_csv(scored, output)
    print(f"조치원읍 최근 168시간 / PM10 {hourly.pm10.count()}시간, PM2.5 {hourly.pm25.count()}시간")
    print(f"마지막 유효 관측 {measured} KST / {len(scored)}곳 저장")
    if not fresh:
        print("최근 3시간 내 유효 관측이 없어 추천의 대기질을 비웠습니다.")
    return history, scored


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, help="station,time,pm10,pm25 형식의 시간별 CSV")
    parser.add_argument("--watch", action="store_true", help="창이 열려 있는 동안 매시간 갱신")
    parser.add_argument("--model", action="store_true", help="인증키 없이 CAMS 격자 추정치만 별도 저장")
    args = parser.parse_args()
    if args.model:
        if args.input or args.watch:
            parser.error("--model은 단독으로 사용하세요.")
        try:
            fetch_model_week(pd.Timestamp.now(tz=KST))
        except (ValueError, OSError, KeyError) as exc:
            parser.exit(1, f"모델 자료 조회 실패: {exc}\n")
        return
    spatial = INTERIM / "places_spatial.csv"
    if not spatial.exists():
        parser.exit(1, "먼저 python -m analysis.spatial 을 실행하세요.\n")
    key = os.getenv("AIRKOREA_SERVICE_KEY")
    if not args.input and not key:
        if not sys.stdin.isatty():
            parser.exit(1, "인증키를 환경변수 AIRKOREA_SERVICE_KEY에 설정하세요.\n")
        key = getpass("공공데이터포털 인증키 입력 (화면에 표시되지 않음): ").strip()
    while True:
        try:
            places = pd.read_csv(spatial, dtype={"place_id": str})
            try:
                frame = load_station_measurements(args.input, key)
            except ValueError as error:
                cached = INTERIM / "air_week.csv"
                if args.input or not cached.is_file():
                    raise
                print(f"조회 실패 ({error}). 저장된 조치원읍 관측의 유효시간을 재확인합니다.")
                refresh(load_station_measurements(cached), places, pd.Timestamp.now(tz=KST))
                raise
            refresh(frame, places, pd.Timestamp.now(tz=KST))
        except (ValueError, OSError, KeyError) as exc:
            if not args.watch:
                parser.exit(1, f"갱신 실패: {exc}\n")
            print(f"갱신 실패: {exc} / 5분 후 재시도", flush=True)
            time.sleep(300)
            continue
        if not args.watch:
            break
        print("60분 후 다시 조회합니다. 종료: Ctrl+C", flush=True)
        time.sleep(3600)


if __name__ == "__main__":
    main()
