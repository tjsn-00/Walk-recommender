"""원본 데이터 -> A(가로수) -> B(미세먼지) -> C(점수) -> places_scored.csv 를 한 번에 만든다.

원본 폴더에는 아래 이름의 파일이 있어야 한다 (컬럼은 각 로더 docstring 참고, 공공데이터 한글 컬럼도 인식):
    parks.csv, trails.csv(선택), trees.csv, air_measurements.csv, bus_stops.csv

사용 (루트에서):
    python -m analysis.pipeline --demo             # 가상 데이터를 만들고 바로 실행
    python -m analysis.pipeline --raw data/raw/세종  # 실제 데이터 폴더로 실행
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from analysis import air, demo_data, scoring, spatial

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_INTERIM = ROOT_DIR / "data" / "interim" / "places_features.csv"
SAMPLE_PATH = ROOT_DIR / "backend" / "sample" / "places_scored.sample.csv"


def build_features(raw_dir: Path, start: str | None = None, end: str | None = None) -> pd.DataFrame:
    """원본 폴더에서 C의 입력 컬럼(`scoring.INPUT_COLUMNS`)을 모두 갖춘 장소 표를 만든다."""
    trails = raw_dir / "trails.csv"
    places = spatial.load_places(raw_dir / "parks.csv", trails if trails.exists() else None)
    trees = spatial.load_trees(raw_dir / "trees.csv")
    stations = air.load_station_measurements(raw_dir / "air_measurements.csv")
    stops = scoring.load_bus_stops(raw_dir / "bus_stops.csv")

    pm = air.estimate_pm(places, stations, start=start, end=end)
    return places.assign(
        tree_density=spatial.tree_density(places, trees, scoring.TREE_BAND_M).round(2),
        pm10=pm["pm10"].round(1),
        pm25=pm["pm25"].round(1),
        nearest_station_km=pm["nearest_station_km"].round(2),
        bus_stop_m=scoring.bus_stop_distance_m(places, stops).round(0),
    )


def run(
    raw_dir: Path,
    output: Path = scoring.DEFAULT_OUTPUT,
    interim: Path = DEFAULT_INTERIM,
    start: str | None = None,
    end: str | None = None,
) -> pd.DataFrame:
    features = build_features(raw_dir, start, end)
    interim.parent.mkdir(parents=True, exist_ok=True)
    features.to_csv(interim, index=False)
    result = scoring.build_places_scored(features)
    output.parent.mkdir(parents=True, exist_ok=True)
    result.to_csv(output, index=False)
    return result


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="원본 데이터로 places_scored.csv 를 만든다.")
    src = parser.add_mutually_exclusive_group(required=True)
    src.add_argument("--raw", type=Path, help="원본 폴더")
    src.add_argument("--demo", action="store_true", help="가상 데이터를 data/raw/demo/ 에 만들고 그걸로 실행")
    parser.add_argument("--output", type=Path, default=scoring.DEFAULT_OUTPUT)
    parser.add_argument("--start", help="미세먼지 평균 시작 (예: 2026-10-01, 포함)")
    parser.add_argument("--end", help="미세먼지 평균 끝 (예: 2026-11-01, 제외)")
    parser.add_argument("--write-sample", action="store_true", help="결과를 백엔드 샘플 CSV 로도 저장 (데모 전용)")
    args = parser.parse_args(argv)

    raw_dir = args.raw
    if args.demo:
        raw_dir = demo_data.DEFAULT_DIR
        demo_data.generate(raw_dir)
        print(f"가상 데이터 생성: {raw_dir}")
    result = run(raw_dir, args.output, start=args.start, end=args.end)
    print(f"{len(result)}건 저장: {args.output}")
    if args.write_sample:
        result.to_csv(SAMPLE_PATH, index=False)
        print(f"백엔드 샘플 갱신: {SAMPLE_PATH}")
    top = result.sort_values("score_total", ascending=False).head(5)
    print(top[["place_id", "name", "kind", "district", "score_total"]].to_string(index=False))


if __name__ == "__main__":
    main()
