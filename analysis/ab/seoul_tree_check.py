"""서울시 가로수 위치 XLSX의 헤더·구별 좌표를 확인하고 기존 pilot.py 입력을 만든다."""

import argparse
import csv
import math
import re
from collections import Counter
from pathlib import Path
from openpyxl import load_workbook

DISTRICTS = set(
    "강남구 강동구 강북구 강서구 관악구 광진구 구로구 금천구 노원구 도봉구 동대문구 동작구 마포구 서대문구 서초구 성동구 성북구 송파구 양천구 영등포구 용산구 은평구 종로구 중구 중랑구".split()
)
ALIASES = (
    {"자치구", "자치구명", "구명", "시군구명", "행정구"},
    {"경도", "경도좌표", "좌표경도", "longitude", "lon", "경도x", "x좌표경도", "x경도"},
    {"위도", "위도좌표", "좌표위도", "latitude", "lat", "위도y", "y좌표위도", "y위도"},
)


def locate_header(sheet):
    rows = iter(sheet.values)
    for number, values in enumerate(rows, 1):
        normalized = [re.sub(r"[^0-9a-z가-힣]", "", str(v).lower()) for v in values]
        matched = [
            [i for i, v in enumerate(normalized) if v in alternatives]
            for alternatives in ALIASES
        ]
        if all(len(options) == 1 for options in matched):
            return [options[0] for options in matched], rows
        if number == 30:
            break
    return None


def read_points(path):
    book = load_workbook(path, read_only=True, data_only=True)
    counts = Counter()
    points = []
    try:
        for sheet in book.worksheets:
            located = locate_header(sheet)
            if not located:
                continue
            (district, lon, lat), rows = located
            for row in rows:
                if not any(v is not None for v in row):
                    continue
                district_name = str(row[district] or "").strip().split()
                district_name = district_name[-1] if district_name else ""
                key = district_name if district_name in DISTRICTS else "구명 미확인"
                counts[key, "전체"] += 1
                try:
                    x, y = float(row[lon]), float(row[lat])
                    in_box = (
                        math.isfinite(x)
                        and math.isfinite(y)
                        and 126.6 < x < 127.3
                        and 37.35 < y < 37.75
                    )
                except (TypeError, ValueError):
                    in_box = False
                if in_box:
                    counts[key, "좌표유효"] += 1
                    points.append((key, x, y))
        if not points:
            raise ValueError(
                "유효한 경도·위도 행이 없습니다. 자치구·경도·위도 열 이름과 시트 구성을 확인하세요."
            )
        return counts, points
    finally:
        book.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("xlsx", type=Path)
    parser.add_argument("--out", type=Path, default=Path("data/interim/seoul_tree_results"))
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        parser.error("빈 출력 폴더를 지정하세요.")
    try:
        counts, points = read_points(args.xlsx)
    except (ValueError, OSError) as error:
        parser.exit(1, f"{error}\n")
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "trees.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["자치구", "경도", "위도"])
        writer.writerows(points)
    with (args.out / "tree_coverage.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as f:
        writer = csv.writer(f)
        writer.writerow(["구", "원본행", "유효좌표행", "결측·범위오류행"])
        for k in sorted(DISTRICTS | {key for key, _ in counts}):
            total, valid = counts[k, "전체"], counts[k, "좌표유효"]
            writer.writerow([k, total, valid, total - valid])
    print(
        f"유효 좌표 {len(points):,}행. 범위는 서울 주변 사각형이며 구 경계 포함 여부와 동일 좌표 중복은 후속 점검 대상입니다."
    )
