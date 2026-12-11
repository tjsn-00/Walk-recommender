"""같은 시각의 관측만 사용하는 IDW와 직전값 유지 예측."""

from collections import defaultdict
from datetime import datetime, timedelta, timezone
import math

KST = timezone(timedelta(hours=9))
PM = ("pm10", "pm25")


def time_text(epoch):
    return (
        datetime.fromtimestamp(epoch, KST).isoformat(timespec="minutes")
        if epoch is not None
        else None
    )


def distance(lat, lon, other_lat, other_lon):
    dlat = math.radians(other_lat - lat)
    dlon = math.radians(other_lon - lon)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat))
        * math.cos(math.radians(other_lat))
        * math.sin(dlon / 2) ** 2
    )
    return 12742000 * math.asin(min(1, math.sqrt(a)))


def blend(points):
    if len(points) == 1:
        return points[0][1]
    exact = [value for d, value in points if d == 0]
    if exact:
        return sum(exact) / len(exact)
    total = sum(1 / d**2 for d, value in points)
    return sum(value / d**2 for d, value in points) / total


def air_result(store, place, series, reference):
    region = place["region"]
    end = reference - reference % 3600
    rows = store.all(
        """SELECT h.stamp,h.name,h.pm10,h.pm25,s.lon,s.lat,s.location_source
        FROM ab_hour h JOIN ab_station s USING(region,series,name)
        WHERE h.region=? AND h.series=? AND h.stamp BETWEEN ? AND ? ORDER BY h.stamp DESC,h.name""",
        (region, series, end - 2 * 3600, end),
    )
    return estimate_air(place, rows, reference)


def estimate_air(place, rows, reference):
    """같은 지역 측정소의 관측 행(stamp, name, pm10, pm25, lat, lon)으로 장소의 미세먼지를 추정한다.

    최근 3개 정시를 최근 것부터 보고, 두 항목을 모두 추정할 수 있는 첫 시각의 값을 쓴다.
    DB 없이 행만 받으므로 백엔드의 실시간 조회(backend/live_air.py)도 같은 방식으로 추정한다.
    """
    region = place["region"]
    end = reference - reference % 3600
    by_time = defaultdict(list)
    for row in rows:
        if end - 2 * 3600 <= row["stamp"] <= end:
            by_time[row["stamp"]].append(row)
    min_count = 1 if region == "jochiwon" else 2
    for stamp in sorted(by_time, reverse=True):
        group = by_time[stamp]
        available = []
        for row in group:
            if row["lat"] is None and min_count > 1:
                continue
            d = (
                distance(place["lat"], place["lon"], row["lat"], row["lon"])
                if row["lat"] is not None
                else math.inf
            )
            available.append((d, row))
        values = {}
        for pm in PM:
            near = sorted(
                ((d, r) for d, r in available if r[pm] is not None),
                key=lambda pair: (pair[0], pair[1]["name"]),
            )[:3]
            if len(near) < min_count:
                break
            d0, r0 = near[0]
            value = blend([(d, r[pm]) for d, r in near])
            values[pm] = {
                "value": round(value, 2),
                "stations": [r["name"] for _, r in near],
                "nearest_m": round(d0) if math.isfinite(d0) else None,
            }
        if len(values) == len(PM):
            return {
                "observed_at": time_text(stamp),
                "method": "station_common" if min_count == 1 else "idw_power2",
                "unit": "µg/m³",
                "values": values,
                "forecasts": forecast(values, end),
            }
    return {
        "observed_at": None,
        "reason": "최근 3개 정시에 두 항목을 함께 추정할 유효 측정소 또는 좌표가 부족합니다.",
        "values": {},
        "forecasts": [],
    }


def forecast(values, issued_hour):
    return [
        {
            "method": "persistence",
            "issued_at": time_text(issued_hour),
            "target_at": time_text(issued_hour + h * 3600),
            "horizon_hours": h,
            **{pm: values[pm]["value"] for pm in PM},
        }
        for h in (1, 3)
    ]


def profile(store, region, series, name, end):
    end -= end % 3600
    rows = store.all(
        """SELECT stamp,pm10,pm25 FROM ab_hour WHERE region=? AND series=?
                        AND name=? AND stamp BETWEEN ? AND ?""",
        (region, series, name, end - 167 * 3600, end),
    )
    groups = defaultdict(list)
    for row in rows:
        hour = datetime.fromtimestamp(row["stamp"], KST).hour
        for pm in PM:
            if row[pm] is not None:
                groups[hour, pm].append(row[pm])
    result = []
    for hour in range(24):
        item = {"hour_kst": hour}
        for pm in PM:
            vals = groups[hour, pm]
            item[pm] = {
                "mean": round(sum(vals) / len(vals), 2) if vals else None,
                "valid_hours": len(vals),
            }
        result.append(item)
    return {
        "station": name,
        "from": time_text(end - 167 * 3600),
        "through": time_text(end),
        "hours": result,
    }
