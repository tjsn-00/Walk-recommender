"""Initialize PostGIS, or load the official Seoul tree workbook into either engine."""

import argparse
from pathlib import Path
import sqlite3
from .db import connect, DEFAULT_DB, TABLES


def restore(source):
    if not source.is_file():
        raise FileNotFoundError(source)
    with connect(initialize=True) as target:
        if not target.postgres:
            raise ValueError("PostGIS 경로 WALK_DATABASE_URL을 먼저 설정하세요.")
        target.sql("SELECT pg_advisory_xact_lock(2745601)")
        if target.one("SELECT 1 FROM ab_place LIMIT 1"):
            print("적재된 후보지가 있습니다. 기존 DB를 사용합니다.")
            return
        origin = sqlite3.connect(source)
        try:
            for table, columns in TABLES.items():
                names = ",".join(columns.split())
                with target.conn.cursor() as cursor:
                    with cursor.copy(f"COPY {table} ({names}) FROM STDIN") as copy:
                        for row in origin.execute(f"SELECT {names} FROM {table}"):
                            copy.write_row(row)
        finally:
            origin.close()


def import_trees(path):
    from pyproj import Transformer
    from .seoul_tree_check import DISTRICTS, read_points

    counts, points = read_points(path)
    transformer = Transformer.from_crs(4326, 5186, always_xy=True)
    unique = sorted({(lon, lat) for d, lon, lat in points})
    if not unique:
        raise ValueError("자치구와 좌표가 모두 유효한 행이 없습니다.")
    # One position can represent multiple source rows. Keep the count explicitly position-based.
    coverage = {d: counts[d, "좌표유효"] for d in DISTRICTS if counts[d, "좌표유효"]}
    with connect() as db:
        if db.postgres:
            db.sql("SELECT pg_advisory_xact_lock(2745602)")
        db.sql("DELETE FROM ab_tree WHERE region='seoul'")
        db.sql("DELETE FROM ab_tree_district WHERE region='seoul'")
        db.many(
            "INSERT INTO ab_tree(region,record_id,x,y) VALUES('seoul',?,?,?)",
            (
                (str(i), *transformer.transform(lon, lat, errcheck=True))
                for i, (lon, lat) in enumerate(unique)
            ),
        )
        db.many("INSERT INTO ab_tree_district VALUES('seoul',?,?)", coverage.items())
        db.sql(
            """INSERT INTO ab_inventory VALUES('seoul',?,?) ON CONFLICT(region) DO UPDATE SET
               source=excluded.source,coverage=excluded.coverage""",
            (
                "서울시 가로수 위치 정보 OA-23040",
                f"좌표 유효 {len(coverage)}개 자치구. 시설공단 등 포함. 동일 좌표를 한 위치로 집계",
            ),
        )
    print(
        f"유효 원본 행 {len(points):,} / 가로수 위치 {len(unique):,}개 · {len(coverage)}개 자치구 적재"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    cmds = parser.add_subparsers(dest="cmd", required=True)
    cmds.add_parser("restore").add_argument(
        "path", type=Path, nargs="?", default=DEFAULT_DB
    )
    cmds.add_parser("trees").add_argument("path", type=Path)
    args = parser.parse_args()
    (restore if args.cmd == "restore" else import_trees)(args.path)
