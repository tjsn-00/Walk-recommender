"""가상 데모 데이터 생성기. **실제 데이터가 아니다.**

조치원역 주변(반경 약 6 km)에 가상의 도로망을 깔고, 그 위에 공원·산책로·가로수·대기측정소·버스정류장을
만들어 `data/raw/demo/`에 원본 파일처럼 저장한다. 공원·정류장·측정값 파일은 실제 공공데이터처럼 한글
컬럼명을 써서, 로더가 실제 파일도 읽을 수 있는지 함께 확인한다. 같은 seed면 항상 같은 결과가 나온다.

    python -m analysis.demo_data            # data/raw/demo/ 에 저장
"""

from __future__ import annotations

import argparse
import math
from pathlib import Path

import numpy as np
import pandas as pd

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_DIR = ROOT_DIR / "data" / "raw" / "demo"

CENTER = (36.6010, 127.2960)  # 조치원역 부근 (백엔드 기본 좌표와 같음)
M_PER_DEG_LAT = 110_540.0
M_PER_DEG_LON = 111_320.0 * math.cos(math.radians(CENTER[0]))

# 방향별 가상 행정구역 (가운데 반경 2.5 km는 조치원읍)
SECTORS = ["전동면", "전의면", "소정면", "연서면", "연기면", "연동면", "부강면", "전동면"]


def to_latlon(x_m: np.ndarray, y_m: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """조치원역 기준 동쪽 x, 북쪽 y (m) -> 위도, 경도."""
    return CENTER[0] + np.asarray(y_m) / M_PER_DEG_LAT, CENTER[1] + np.asarray(x_m) / M_PER_DEG_LON


def district_of(x_m: float, y_m: float) -> str:
    if math.hypot(x_m, y_m) < 2500:
        return "조치원읍"
    angle = (math.degrees(math.atan2(y_m, x_m)) + 360) % 360  # 0 = 동쪽, 반시계
    return SECTORS[int(angle // 45)]


def make_roads(rng: np.random.Generator) -> list[dict]:
    """도로 = 꺾은선(m 좌표) + 가로수 풍부도(0~1)."""
    roads = []
    for x in range(-1500, 1501, 300):  # 시가지 격자
        roads.append({"pts": [(x, -1500), (x, 1500)], "green": rng.uniform(0.15, 0.95)})
    for y in range(-1500, 1501, 300):
        roads.append({"pts": [(-1500, y), (1500, y)], "green": rng.uniform(0.15, 0.95)})
    outer = [  # 바깥으로 뻗는 큰길
        [(0, -6500), (300, -2000), (0, 0), (-400, 3000), (-200, 6500)],
        [(-6500, 300), (-2000, 0), (0, 0), (2500, -300), (6500, 200)],
        [(-5000, 5000), (0, 0), (4500, -4800)],
        [(-5200, -4200), (-1500, -1500)],
        [(1500, 1500), (5200, 4300)],
        [(-3500, 6000), (-3800, -6000)],
        [(3800, 6000), (3500, -6000)],
    ]
    for pts in outer:
        roads.append({"pts": pts, "green": rng.uniform(0.05, 0.6)})
    return roads


def _walk(pts: list[tuple[float, float]], step: float):
    """꺾은선을 따라 `step` m 간격의 점과 진행 방향 단위벡터를 낸다."""
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        length = math.hypot(x2 - x1, y2 - y1)
        ux, uy = (x2 - x1) / length, (y2 - y1) / length
        for d in np.arange(0, length, step):
            yield x1 + ux * d, y1 + uy * d, ux, uy


def make_trees(roads: list[dict], rng: np.random.Generator) -> pd.DataFrame:
    xs, ys = [], []
    for road in roads:
        # 같은 길 안에서도 구간마다 풍부도가 조금씩 다르다
        for x, y, ux, uy in _walk(road["pts"], 10.0):
            local = np.clip(road["green"] + rng.normal(0, 0.15), 0, 1)
            for side in (-1, 1):
                if rng.random() < local:
                    off = side * 8 + rng.normal(0, 1.5)
                    xs.append(x - uy * off + rng.normal(0, 1.5))
                    ys.append(y + ux * off + rng.normal(0, 1.5))
    lat, lon = to_latlon(np.array(xs), np.array(ys))
    species = rng.choice(["은행나무", "벚나무", "느티나무", "이팝나무", "메타세쿼이아"], size=len(xs))
    return pd.DataFrame({"수종": species, "위도": lat.round(6), "경도": lon.round(6)})


def make_bus_stops(roads: list[dict], rng: np.random.Generator) -> pd.DataFrame:
    xs, ys = [], []
    for i, road in enumerate(roads):
        step = 260.0 if len(road["pts"]) == 2 and abs(road["pts"][0][0]) <= 1500 else 480.0
        for k, (x, y, ux, uy) in enumerate(_walk(road["pts"], step)):
            if (i + k) % 2 == 0 and rng.random() < 0.85:
                xs.append(x - uy * 12 + rng.normal(0, 5))
                ys.append(y + ux * 12 + rng.normal(0, 5))
    lat, lon = to_latlon(np.array(xs), np.array(ys))
    return pd.DataFrame(
        {
            "정류장번호": [f"DS{n:04d}" for n in range(1, len(xs) + 1)],
            "정류장명": [f"가상정류장 {n}" for n in range(1, len(xs) + 1)],
            "위도": lat.round(6),
            "경도": lon.round(6),
            "도시명": "세종특별자치시",
        }
    )


def make_parks(rng: np.random.Generator, n: int = 16) -> pd.DataFrame:
    rows = []
    while len(rows) < n:
        r = rng.exponential(1800)
        if r > 6000:
            continue
        t = rng.uniform(0, 2 * math.pi)
        x, y = r * math.cos(t), r * math.sin(t)
        if any(math.hypot(x - px, y - py) < 500 for px, py, *_ in rows):
            continue
        area = float(np.clip(rng.lognormal(math.log(40000), 0.9), 4000, 350000))
        rows.append((x, y, area))
    rows.sort(key=lambda p: math.hypot(p[0], p[1]))
    xs, ys, areas = map(np.array, zip(*rows))
    lat, lon = to_latlon(xs, ys)
    return pd.DataFrame(
        {
            "관리번호": [f"DEMO-P{i:02d}" for i in range(1, n + 1)],
            "공원명": [f"가상공원 {i:02d}" for i in range(1, n + 1)],
            "공원구분": rng.choice(["근린공원", "어린이공원", "체육공원", "수변공원"], size=n),
            "소재지지번주소": [f"세종특별자치시 {district_of(x, y)} 가상리 {k}" for k, (x, y) in enumerate(zip(xs, ys), 1)],
            "위도": lat.round(6),
            "경도": lon.round(6),
            "공원면적": areas.round(0),
        }
    )


def make_trails(rng: np.random.Generator, n: int = 8) -> pd.DataFrame:
    """가상의 하천을 따라 놓인 산책로 대표점."""
    stream = [(-5500, -3000), (-2500, -1200), (-300, 700), (1800, 1600), (4200, 3600), (5800, 5200)]
    pts = list(_walk(stream, 1.0))
    picks = sorted(rng.choice(len(pts), size=n, replace=False))
    xs = np.array([pts[i][0] + rng.normal(0, 120) for i in picks])
    ys = np.array([pts[i][1] + rng.normal(0, 120) for i in picks])
    lat, lon = to_latlon(xs, ys)
    return pd.DataFrame(
        {
            "trail_id": [f"DEMO-T{i:02d}" for i in range(1, n + 1)],
            "산책로명": [f"가상산책로 {i:02d}" for i in range(1, n + 1)],
            "소재지": [f"세종특별자치시 {district_of(x, y)}" for x, y in zip(xs, ys)],
            "위도": lat.round(6),
            "경도": lon.round(6),
        }
    )


def make_air(rng: np.random.Generator, start: str = "2026-10-01", days: int = 31) -> pd.DataFrame:
    """측정소 4곳의 시간별 PM10·PM2.5. 지역 공통 변동 + 측정소별 작은 차이 + 잡음, 결측 일부."""
    stations = [("가상측정소A", -1200, 800, 0.0), ("가상측정소B", 2600, -3100, 1.5),
                ("가상측정소C", -4200, -4400, -1.0), ("가상측정소D", 4600, 3600, 2.5)]
    hours = pd.date_range(start, periods=days * 24, freq="h")
    regional = 18 + np.cumsum(rng.normal(0, 1.2, len(hours)))
    regional = 18 + (regional - regional.mean()) * 0.6 + 4 * np.sin(2 * np.pi * (hours.hour - 8) / 24)
    frames = []
    for name, x, y, offset in stations:
        pm25 = np.clip(regional + offset + rng.normal(0, 2.5, len(hours)), 2, None)
        pm10 = np.clip(pm25 * 1.75 + rng.normal(0, 4, len(hours)), 4, None)
        lat, lon = to_latlon(np.array([x]), np.array([y]))
        # 에어코리아처럼 자정은 '24:00', 결측은 '-'
        times = [(t - pd.Timedelta(hours=1)).strftime("%Y-%m-%d") + " 24:00" if t.hour == 0 else t.strftime("%Y-%m-%d %H:%M") for t in hours]
        f = pd.DataFrame({"측정소명": name, "위도": round(float(lat[0]), 6), "경도": round(float(lon[0]), 6),
                          "측정일시": times, "PM10": pm10.round(0).astype(int).astype(str), "PM2.5": pm25.round(0).astype(int).astype(str)})
        missing = rng.random(len(f)) < 0.03
        f.loc[missing, ["PM10", "PM2.5"]] = "-"
        frames.append(f)
    return pd.concat(frames, ignore_index=True)


def generate(out_dir: Path = DEFAULT_DIR, seed: int = 2026) -> dict[str, Path]:
    rng = np.random.default_rng(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    roads = make_roads(rng)
    tables = {
        "parks.csv": make_parks(rng),
        "trails.csv": make_trails(rng),
        "trees.csv": make_trees(roads, rng),
        "air_measurements.csv": make_air(rng),
        "bus_stops.csv": make_bus_stops(roads, rng),
    }
    paths = {}
    for name, df in tables.items():
        paths[name] = out_dir / name
        df.to_csv(paths[name], index=False, encoding="utf-8-sig")  # 엑셀에서 열어도 한글이 안 깨지게
    (out_dir / "README.txt").write_text(
        "가상 데모 데이터입니다. 실제 장소·측정값이 아닙니다. analysis/demo_data.py 로 생성.\n", encoding="utf-8"
    )
    return paths


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="가상 데모 원본 데이터를 만든다 (실제 데이터 아님).")
    parser.add_argument("--out", type=Path, default=DEFAULT_DIR)
    parser.add_argument("--seed", type=int, default=2026)
    args = parser.parse_args(argv)
    for name, path in generate(args.out, args.seed).items():
        print(f"{name:22s} {sum(1 for _ in open(path, encoding='utf-8-sig')) - 1:>6d}행  {path}")


if __name__ == "__main__":
    main()
