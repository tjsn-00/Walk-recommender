"""[C] 버스정류장 거리(bus_stop_m)를 계산해 A의 장소 결과와 합치고 점수를 매긴다.

흐름:
    data/interim/places_spatial_air.csv   A의 장소·가로수·대기질 결과 (analysis/ab export)
  + data/raw/bus/ 의 정류장 파일들         서울·세종 버스정류장 위치 (csv 또는 xlsx)
  -> data/interim/bus_stop_distance.csv   장소별 가장 가까운 정류장 거리 (정류장 파일을 줄 때만 새로 계산)
  -> data/interim/places_features.csv     C의 입력 (scoring.INPUT_COLUMNS + 대기질 관측 정보)
  -> data/processed/places_scored.csv     백엔드가 읽는 결과

준비: pip install -r analysis/ab/requirements.txt  (서울 xlsx 를 읽는 openpyxl, EPSG:5179 변환용 pyproj 포함)

사용 (루트에서):
    # 처음, 정류장 파일이 바뀌었을 때, A가 장소를 추가했을 때 (서울 열린데이터광장 xlsx + 공공데이터포털 전국 csv)
    python -m analysis.merge --stops data/raw/bus/서울시버스정류소위치정보20261102.xlsx data/raw/bus/국토교통부_전국_버스정류장_위치정보_20261109.csv
    # A가 같은 장소들의 결과를 갱신한 뒤 (거리는 저장값 재사용)
    python -m analysis.merge
    # 실시간: A의 수집(python -m analysis.ab.collect --watch)과 같이 켜 둔다. 장소 결과가 바뀔 때마다 점수를 다시 만든다
    python -m analysis.merge --watch --stops <서울 정류장 파일> <전국 정류장 파일>
"""

from __future__ import annotations

import argparse
import os
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from analysis.scoring import DEFAULT_OUTPUT, EARTH_RADIUS_M, ROOT_DIR, build_places_scored

DEFAULT_PLACES = ROOT_DIR / "data" / "interim" / "places_spatial_air.csv"
DEFAULT_DISTANCES = ROOT_DIR / "data" / "interim" / "bus_stop_distance.csv"
DEFAULT_FEATURES = ROOT_DIR / "data" / "interim" / "places_features.csv"

# 정류장 파일마다 좌표·이름 컬럼명이 다르다 (공공데이터포털, 서울 열린데이터광장, TAGO API 등)
LAT_NAMES = ["lat", "위도", "Y좌표", "y좌표", "Y", "y", "gpslati", "GPS_Y", "latitude", "ycode"]
LON_NAMES = ["lon", "경도", "X좌표", "x좌표", "X", "x", "gpslong", "GPS_X", "longitude", "xcode"]
NAME_NAMES = ["정류장명", "정류소명", "nodenm", "stop_name", "name"]
TYPE_NAMES = ["정류소타입", "정류장유형", "정류소유형", "stop_type"]

# 버스를 탈 수 없는 점은 뺀다. 이름에 '미정차'(버스가 지나가기만 함), '(가상)'·'가상정류장'(노선을 그리려고 찍은 점),
# 유형에 '선착장'(서울 파일의 한강버스 선착장). '가상리(당지방면)' 같은 실제 지명은 남는다.
SKIP_NAME_PATTERN = r"미정차|^\(가상\)|가상정류장"
SKIP_TYPE_PATTERN = r"선착장"

# 장소에서 이 범위(도) 안의 정류장만 비교한다. 약 4~5 km. 전국 파일을 넣어도 가볍게 돌도록.
SEARCH_MARGIN_DEG = 0.05
# 가장 가까운 정류장이 이보다 멀면 정류장 파일이 그 지역을 덮지 못했을 수 있어 알려 준다.
WARN_DISTANCE_M = 3000.0
# --watch 에서 A의 장소 결과가 바뀌었는지 확인하는 간격(초). A의 수집은 한 시간에 한 번 파일을 바꾼다.
WATCH_SECONDS = 60


def _write_csv(df: pd.DataFrame, path: Path) -> None:
    """임시 파일에 다 쓴 뒤 한 번에 바꾼다. 백엔드가 쓰다 만 파일을 읽지 않게 하려는 것."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    try:
        df.to_csv(tmp, index=False)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def _read_table(path: Path) -> pd.DataFrame:
    if path.suffix.lower() in {".xlsx", ".xls"}:
        try:
            return pd.read_excel(path, dtype=str)
        except ImportError as e:  # 엑셀을 읽는 openpyxl 이 없을 때
            raise ValueError(
                f"{path.name}: 엑셀을 읽는 패키지가 없습니다 ({e}). "
                "pip install -r analysis/ab/requirements.txt 로 설치하거나 파일을 CSV 로 저장해 주세요."
            ) from e
    for encoding in ("utf-8-sig", "cp949"):  # 공공데이터포털 CSV 는 CP949 인 경우가 많다
        try:
            return pd.read_csv(path, dtype=str, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path.name}: 인코딩을 알 수 없습니다. UTF-8 또는 CP949 로 저장해 주세요.")


def _pick(columns: pd.Index, names: list[str]) -> str | None:
    by_stripped = {str(c).strip(): c for c in columns}
    return next((by_stripped[n] for n in names if n in by_stripped), None)


def load_bus_stops(path: str | Path) -> pd.DataFrame:
    """정류장 파일을 읽어 `lat`, `lon`, `stop_name` 컬럼으로 반환한다.

    좌표가 위경도(WGS84)가 아니라 EPSG:5179(미터 단위 X·Y)로 보이면 위경도로 바꾼다 (pyproj 필요).
    한국 범위를 벗어난 좌표(0, 빈칸 등)와 버스를 탈 수 없는 점(미정차·가상정류장·선착장)은 버린다.
    뺀 미정차·가상정류장·선착장 수는 `stops.attrs["skipped"]`에 남긴다.
    """
    path = Path(path)
    raw = _read_table(path)
    lat_col, lon_col = _pick(raw.columns, LAT_NAMES), _pick(raw.columns, LON_NAMES)
    if lat_col is None or lon_col is None:
        raise ValueError(f"{path.name}: 위도·경도(또는 X·Y좌표) 컬럼을 찾지 못했습니다. 있는 컬럼: {list(raw.columns)}")
    name_col = _pick(raw.columns, NAME_NAMES)
    lat = pd.to_numeric(raw[lat_col], errors="coerce")
    lon = pd.to_numeric(raw[lon_col], errors="coerce")

    if lat.median() > 1000 and lon.median() > 1000:  # EPSG:5179 (Korea 2000 / Unified CS, 미터)
        try:
            from pyproj import Transformer
        except ImportError as e:
            raise ValueError(f"{path.name}: 좌표가 EPSG:5179 로 보여 변환에 pyproj 가 필요합니다 (pip install -r analysis/ab/requirements.txt).") from e
        ok = lat.notna() & lon.notna()
        to_wgs84 = Transformer.from_crs("EPSG:5179", "EPSG:4326", always_xy=True)
        lon_conv, lat_conv = to_wgs84.transform(lon[ok].to_numpy(), lat[ok].to_numpy())
        lat, lon = lat.astype(float), lon.astype(float)
        lat[ok], lon[ok] = lat_conv, lon_conv

    stops = pd.DataFrame(
        {
            "lat": lat,
            "lon": lon,
            "stop_name": raw[name_col].astype(str).str.strip() if name_col is not None else None,
        }
    )
    skip = pd.Series(False, index=raw.index)
    if name_col is not None:
        skip |= stops["stop_name"].str.contains(SKIP_NAME_PATTERN, regex=True, na=False)
    type_col = _pick(raw.columns, TYPE_NAMES)
    if type_col is not None:
        skip |= raw[type_col].astype(str).str.contains(SKIP_TYPE_PATTERN, regex=True, na=False)
    stops = stops[~skip & stops["lat"].between(33, 39) & stops["lon"].between(124, 132)]
    if stops.empty:
        raise ValueError(f"{path.name}: 한국 범위 안의 좌표가 있는 정류장이 없습니다. 좌표 컬럼({lat_col}, {lon_col})을 확인해 주세요.")
    stops = stops.reset_index(drop=True)
    stops.attrs["skipped"] = int(skip.sum())
    return stops


def nearest_bus_stops(places: pd.DataFrame, stops: pd.DataFrame) -> pd.DataFrame:
    """장소별 가장 가까운 정류장까지 직선거리(`bus_stop_m`, m)와 그 정류장 이름(`nearest_stop`).

    장소에서 `SEARCH_MARGIN_DEG` 안에 정류장이 하나도 없으면 결측으로 둔다.
    """
    s_lat = stops["lat"].to_numpy(float)
    s_lon = stops["lon"].to_numpy(float)
    names = stops["stop_name"].to_numpy(object)
    dist, nearest = [], []
    for lat, lon in places[["lat", "lon"]].to_numpy(float):
        near = (np.abs(s_lat - lat) <= SEARCH_MARGIN_DEG) & (np.abs(s_lon - lon) <= SEARCH_MARGIN_DEG)
        if not near.any():
            dist.append(np.nan)
            nearest.append(None)
            continue
        p1, p2 = np.radians(lat), np.radians(s_lat[near])
        a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(np.radians(s_lon[near] - lon) / 2) ** 2
        d = 2 * EARTH_RADIUS_M * np.arcsin(np.sqrt(a))
        i = int(d.argmin())
        dist.append(round(float(d[i])))
        nearest.append(names[near][i])
    return pd.DataFrame({"place_id": places["place_id"].to_numpy(), "bus_stop_m": dist, "nearest_stop": nearest})


def merge_bus_stops(places: pd.DataFrame, distances: pd.DataFrame) -> pd.DataFrame:
    """A의 장소 결과에 `bus_stop_m`을 `place_id`로 붙인다 (원래 있던 `bus_stop_m`은 정류장 계산값으로 바꾼다)."""
    for name, df in [("장소", places), ("정류장 거리", distances)]:
        if "place_id" not in df.columns:
            raise ValueError(f"{name} 표에 place_id 가 없습니다.")
        if df["place_id"].duplicated().any():
            raise ValueError(f"{name} 표에 place_id 중복: {sorted(df.loc[df['place_id'].duplicated(), 'place_id'])[:5]}")
    return places.drop(columns=["bus_stop_m"], errors="ignore").merge(
        distances[["place_id", "bus_stop_m"]], on="place_id", how="left"
    )


def run(
    places_path: Path = DEFAULT_PLACES,
    stops_paths: list[Path] | None = None,
    distances_path: Path = DEFAULT_DISTANCES,
    features_path: Path = DEFAULT_FEATURES,
    output: Path = DEFAULT_OUTPUT,
) -> tuple[pd.DataFrame, dict]:
    """정류장 거리 계산(파일을 줬을 때) -> 병합 -> 점수. (결과, 요약) 을 반환한다."""
    places = pd.read_csv(places_path, dtype={"place_id": str}, encoding="utf-8-sig")
    summary: dict = {"places": len(places)}
    if stops_paths:
        loaded = [load_bus_stops(p) for p in stops_paths]
        stops = pd.concat(loaded, ignore_index=True)
        summary["stops"] = len(stops)
        summary["skipped_stops"] = sum(s.attrs.get("skipped", 0) for s in loaded)
        distances = nearest_bus_stops(places, stops)
        _write_csv(distances, distances_path)
    else:
        if not Path(distances_path).exists():
            raise ValueError("정류장 거리 파일이 없습니다. 처음 한 번은 --stops 로 정류장 파일을 주세요.")
        distances = pd.read_csv(distances_path, dtype={"place_id": str})

    features = merge_bus_stops(places, distances)
    _write_csv(features, features_path)
    scored = build_places_scored(features)
    _write_csv(scored, output)

    # 저장된 거리 파일에 없는 장소(A가 새로 추가한 장소)는 정류장이 없는 게 아니라 거리 파일이 오래된 것이다
    stale = ~features["place_id"].isin(distances["place_id"])
    bus = features["bus_stop_m"]
    summary["stale_distance"] = features.loc[stale, "place_id"].tolist()
    summary["missing_bus_stop"] = features.loc[bus.isna() & ~stale, "place_id"].tolist()
    summary["far_bus_stop"] = features.loc[bus > WARN_DISTANCE_M, "place_id"].tolist()
    return scored, summary


def _stamp(path: Path) -> tuple[int, int] | None:
    """파일이 바뀌었는지 볼 표식 (수정 시각, 크기). 파일이 없으면 None."""
    try:
        stat = Path(path).stat()
    except FileNotFoundError:
        return None
    return stat.st_mtime_ns, stat.st_size


def watch(
    places_path: Path = DEFAULT_PLACES,
    stops_paths: list[Path] | None = None,
    output: Path = DEFAULT_OUTPUT,
    interval: float = WATCH_SECONDS,
    cycles: int | None = None,
    sleep=time.sleep,
    **paths,
) -> int:
    """A의 장소 결과 파일이 바뀔 때마다 run() 을 다시 돌린다. 백엔드는 바뀐 places_scored.csv 를 알아서 다시 읽는다.

    정류장 파일을 주면 매번 거리도 다시 계산해서, A가 장소를 추가해도 정류장 거리가 빠지지 않는다 (한 번에 2초 안팎).
    실패하면(파일이 열려 있음, 잘못된 값 등) 다음 확인 때 다시 시도한다. `cycles`·`sleep` 은 테스트용.
    다시 만든 횟수를 반환한다.
    """
    last = None
    last_note = None
    done = 0
    checked = 0
    while cycles is None or checked < cycles:
        checked += 1
        stamp = _stamp(places_path)
        note = None
        if stamp is None:
            note = f"{places_path} 가 아직 없습니다. A의 수집이 파일을 만들 때까지 기다립니다."
        elif stamp != last:
            try:
                scored, summary = run(places_path, stops_paths, output=output, **paths)
            except (ValueError, OSError, KeyError) as e:
                note = f"갱신 실패: {e} -> {interval:.0f}초 뒤 다시 시도합니다."
            else:
                last = stamp
                done += 1
                print(f"[{datetime.now():%Y-%m-%d %H:%M:%S}] 장소 결과가 바뀌어 점수를 다시 만들었습니다.", flush=True)
                _report(scored, summary, output)
        if note and note != last_note:  # 같은 안내를 1분마다 되풀이하지 않는다
            print(note, flush=True)
        last_note = note
        if cycles is None or checked < cycles:
            sleep(interval)
    return done


def _report(scored: pd.DataFrame, s: dict, output: Path) -> None:
    if "stops" in s:
        print(f"장소 {s['places']}곳, 정류장 {s['stops']}곳 사용 (미정차·가상정류장·선착장 {s['skipped_stops']}곳 제외)")
    else:
        print(f"장소 {s['places']}곳, 저장된 정류장 거리 사용")
    if s["stale_distance"]:
        print(f"주의: 저장된 정류장 거리에 없는 장소 {len(s['stale_distance'])}곳: {s['stale_distance'][:5]}"
              " -> 장소가 바뀌었으니 --stops 로 정류장 거리를 다시 계산하세요.")
    if s["missing_bus_stop"]:
        print(f"주의: 근처({SEARCH_MARGIN_DEG}도 안)에 정류장이 없는 장소 {len(s['missing_bus_stop'])}곳: {s['missing_bus_stop'][:5]}")
    if s["far_bus_stop"]:
        print(f"주의: 가장 가까운 정류장이 {WARN_DISTANCE_M:.0f} m 넘는 장소 {len(s['far_bus_stop'])}곳: {s['far_bus_stop'][:5]}")
    print(f"저장: {output}")
    for region, group in scored.groupby("region"):
        top = group.sort_values("score_total", ascending=False).head(3)
        print(f"[{region}] 상위: " + ", ".join(f"{n}({v:.2f})" for n, v in zip(top["name"], top["score_total"])), flush=True)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="버스정류장 거리를 붙여 places_scored.csv 를 만든다.")
    parser.add_argument("--places", type=Path, default=DEFAULT_PLACES, help="A의 장소 결과 (기본: data/interim/places_spatial_air.csv)")
    parser.add_argument("--stops", type=Path, nargs="+", help="정류장 파일들 (csv/xlsx). 주면 거리를 새로 계산해 저장한다")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--watch", action="store_true", help="켜 둔 동안 A의 장소 결과가 바뀔 때마다 다시 만든다 (종료: Ctrl+C)")
    parser.add_argument("--interval", type=float, default=WATCH_SECONDS, help="--watch 확인 간격(초)")
    args = parser.parse_args(argv)

    if args.watch:
        print(f"{args.places} 를 {args.interval:.0f}초마다 확인합니다. 종료: Ctrl+C", flush=True)
        try:
            watch(args.places, args.stops, output=args.output, interval=args.interval)
        except KeyboardInterrupt:
            print("자동 갱신을 멈췄습니다.")
        return
    scored, s = run(args.places, args.stops, output=args.output)
    _report(scored, s, args.output)


if __name__ == "__main__":
    main()
