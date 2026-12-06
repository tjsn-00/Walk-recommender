"""Load Seoul's named parks using its published WGS84 position and district."""

import argparse
import re
from openpyxl import load_workbook
from pyproj import Transformer
from analysis.ab.collect import SEOUL
from analysis.ab.db import connect, TABLES


def load(path):
    book = load_workbook(path, read_only=True, data_only=True)
    out = []
    project = Transformer.from_crs(4326, 5186, always_xy=True)
    try:
        rows = iter(book.active.values)
        header = next(r for r in rows if "X좌표(WGS84)" in r and "공원명" in r)
        for row in rows:
            p = dict(zip(header, row))
            try:
                lon, lat = (float(p[key]) for key in ("X좌표(WGS84)", "Y좌표(WGS84)"))
            except (ValueError, TypeError):
                continue
            district = str(p["지역"]).strip()
            if district not in SEOUL or not (
                126.7 < lon < 127.22 and 37.4 < lat < 37.72
            ):
                continue
            x, y = project.transform(lon, lat)
            area = re.match(
                r"^(?:총\s*)?([\d,.]+)\s*(?:㎡|m²|m2|제곱미터)", str(p["면적"]).strip()
            )
            area = float(area[1].replace(",", "")) if area else None
            out.append(
                (
                    "seoul",
                    "park-" + str(p["연번"]),
                    p["공원명"],
                    district,
                    "park",
                    lon,
                    lat,
                    x,
                    y,
                    f"POINT({x} {y})",
                    None,
                    area,
                    "서울시 주요 공원현황 2026 하반기",
                    None,
                    None,
                )
            )
    finally:
        book.close()
    if not out:
        raise ValueError("유효한 서울 공원 좌표가 없습니다.")
    with connect() as db:
        db.sql("DELETE FROM ab_place WHERE region='seoul' AND kind='park'")
        cols = TABLES["ab_place"].split()
        db.many(
            f"INSERT INTO ab_place ({','.join(cols)}) VALUES({','.join('?' for _ in cols)})",
            out,
        )
    print("위치 확인 공원", len(out))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("xlsx")
    load(parser.parse_args().xlsx)
