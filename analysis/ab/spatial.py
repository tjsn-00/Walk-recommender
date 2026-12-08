"""Query candidate representatives and trees around the full candidate geometry."""

import math
from .metrics import distance

FIELDS = "region,item_id,name,district,kind,lon,lat,length_m,area_m2,source,from_node,to_node"


def segment_distance(point, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    squared = dx*dx + dy*dy
    if squared == 0:
        return math.dist(point, a)
    t = max(0, min(1, ((point[0]-a[0])*dx + (point[1]-a[1])*dy) / squared))
    return math.dist(point, (a[0]+t*dx, a[1]+t*dy))


def candidates(db, region, lat, lon, radius, district, limit):
    district_sql = " AND district=?" if district else ""
    params = [region] + ([district] if district else [])
    if db.postgres:
        point = "ST_Transform(ST_SetSRID(ST_MakePoint(?,?),4326),5186)"
        query = f"""WITH ref AS (SELECT {point} AS g)
          SELECT {FIELDS},ST_Distance(center_geom,g) AS distance_m FROM ab_place,ref
          WHERE region=?{district_sql} AND ST_DWithin(center_geom,g,?) ORDER BY distance_m,item_id LIMIT ?"""
        records = db.all(query, [lon, lat, *params, radius, limit])
    else:
        dy = radius / 110000
        dx = dy / max(0.01, math.cos(math.radians(lat + dy)))
        records = db.all(
            f"""SELECT {FIELDS} FROM ab_place WHERE region=?{district_sql}
                     AND lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?""",
            [*params, lat - dy, lat + dy, lon - dx, lon + dx],
        )
        for row in records:
            row["distance_m"] = distance(lat, lon, row["lat"], row["lon"])
        records = sorted(
            (r for r in records if r["distance_m"] <= radius),
            key=lambda r: (r["distance_m"], r["item_id"]),
        )[:limit]
    for row in records:
        row["distance_m"] = round(row["distance_m"], 1)
    return records


def tree_context(db, p, link_buffer, park_ring=False):
    inv = db.one(
        "SELECT source,coverage FROM ab_inventory WHERE region=?", (p["region"],)
    )
    if inv is None:
        return {
            "count": None,
            "reason": "이 지역의 가로수 원본을 아직 적재하지 않았습니다.",
        }
    if p["region"] == "seoul" and not db.one(
        "SELECT 1 FROM ab_tree_district WHERE region=? AND district=?",
        (p["region"], p["district"]),
    ):
        return {
            "count": None,
            "reason": "해당 자치구의 유효 가로수 좌표가 확인되지 않았습니다.",
        }
    if p["kind"] == "link":
        inner = 0
        outer = link_buffer
        scope = f"보행 선형 양쪽 {outer:g} m"
        coords = [
            tuple(map(float, s.split()))
            for s in p["wkt"].removeprefix("LINESTRING(").removesuffix(")").split(",")
        ]
    else:
        inner = (
            math.sqrt((p["area_m2"] or 0) / math.pi)
            if p["region"] == "jochiwon" or park_ring
            else 0
        )
        outer = inner + 300
        scope = (
            "공원 등면적 원 경계 바깥 300 m"
            if inner
            else (
                "공원 대표점 반경 300 m"
                if p["kind"] == "park"
                else "산책로 출발점 반경 300 m"
            )
        )
        coords = [(p["x"], p["y"])]
    if db.postgres:
        args = [p["region"], p["item_id"], outer]
        ring = ""
        if inner:
            ring = " AND NOT ST_DWithin(t.geom,c.geom,?)"
            args.append(inner)
        count = db.one(
            """SELECT COUNT(DISTINCT t.record_id) AS n FROM ab_place c JOIN ab_tree t
                    ON t.region=c.region WHERE c.region=? AND c.item_id=? AND ST_DWithin(t.geom,c.geom,?)"""
            + ring,
            args,
        )["n"]
    else:
        xs, ys = zip(*coords)
        rows = db.all(
            """SELECT record_id,x,y FROM ab_tree WHERE region=? AND x BETWEEN ? AND ? AND y BETWEEN ? AND ?""",
            (
                p["region"],
                min(xs) - outer,
                max(xs) + outer,
                min(ys) - outer,
                max(ys) + outer,
            ),
        )
        ids = set()
        for row in rows:
            point = row["x"], row["y"]
            d = (
                min(segment_distance(point, a, b) for a, b in zip(coords, coords[1:]))
                if len(coords) > 1
                else math.dist(point, coords[0])
            )
            if d <= outer and (not inner or d > inner):
                ids.add(row["record_id"])
        count = len(ids)
    result = {"count": count, "scope": scope, **inv}
    if p["kind"] == "link":
        result["per_100m"] = round(count * 100 / p["length_m"], 3)
    if p["kind"] == "park":
        result["per_ha"] = round(count * 10000 / (math.pi * (outer**2 - inner**2)), 3)
    return result
