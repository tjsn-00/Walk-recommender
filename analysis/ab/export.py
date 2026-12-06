"""Produce the team's spatial and air feature table without changing C's scores."""
import argparse
import csv
import math
import os
import time
from datetime import datetime
from pathlib import Path
from tempfile import NamedTemporaryFile

from .db import connect, DEFAULT_DB
from .metrics import air_result
from .spatial import FIELDS, tree_context

OUTPUT = DEFAULT_DB.parents[1] / "interim" / "places_spatial_air.csv"
COLUMNS = "place_id name kind district lat lon area_m2 tree_density pm10 pm25 region air_method air_observed_at_kst".split()


def features(db, p, when):
    air = air_result(db, p, "live", when)
    if not air.get("observed_at"):
        raise ValueError(f"{p['item_id']} 관측이 부족해 CSV 갱신을 보류합니다.")
    area = p["area_m2"]
    density = None
    if p["kind"] == "park" and area and 0 < area <= math.pi * 2000**2:
        density = tree_context(db, p, 10, park_ring=True).get("per_ha")
    prefix = "seoul-" if p["region"] == "seoul" else ""
    return {
        **{k: p[k] for k in ("name", "kind", "district", "lat", "lon", "area_m2", "region")},
        "place_id": prefix + p["item_id"],
        "tree_density": density,
        "pm10": air["values"]["pm10"]["value"],
        "pm25": air["values"]["pm25"]["value"],
        "air_method": air["method"],
        "air_observed_at_kst": datetime.fromisoformat(air["observed_at"]).replace(tzinfo=None).isoformat(),
    }


def export(out=OUTPUT, when=None):
    when = int(time.time()) if when is None else when
    with connect() as db:
        places = db.all(
            f"SELECT {FIELDS},x,y,wkt FROM ab_place WHERE kind IN ('park','trail') ORDER BY region,item_id"
        )
        rows = [features(db, p, when) for p in places]
    if not rows or len({r["place_id"] for r in rows}) != len(rows):
        raise ValueError("후보지 목록이 비었거나 중복 ID가 있습니다.")
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = None
    try:
        with NamedTemporaryFile("w", dir=out.parent, encoding="utf-8-sig", newline="", delete=False) as f:
            tmp = Path(f.name)
            writer = csv.DictWriter(f, fieldnames=COLUMNS)
            writer.writeheader()
            writer.writerows(rows)
        os.replace(tmp, out)
    finally:
        if tmp:
            tmp.unlink(missing_ok=True)
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--at", type=datetime.fromisoformat, help="검증용 기준시각, UTC 오프셋 필수")
    at = parser.parse_args().at
    if at and at.tzinfo is None:
        parser.error("시각에 +09:00 등 시간대를 명시하세요.")
    dest = OUTPUT if not at else OUTPUT.with_name("places_spatial_air_" + at.strftime("%Y%m%d_%H%M%z") + ".csv")
    print(export(dest, int(at.timestamp()) if at else None), dest)
