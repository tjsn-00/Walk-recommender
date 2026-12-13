"""Collect seven complete clock-day equivalents per station; restart safely on an overlapping window."""

import argparse
from datetime import datetime, timedelta
from getpass import getpass
from http.client import HTTPException
import json
import math
import os
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, unquote
from urllib.request import urlopen
from .db import connect
from .metrics import KST

BASE = "https://apis.data.go.kr/B552584/"
SEOUL = "강남구 강동구 강북구 강서구 관악구 광진구 구로구 금천구 노원구 도봉구 동대문구 동작구 마포구 서대문구 서초구 성동구 성북구 송파구 양천구 영등포구 용산구 은평구 종로구 중구 중랑구".split()
REGIONS = {"jochiwon": ("세종", ["조치원읍"]), "seoul": ("서울", SEOUL)}


def fetch(key, service, *, timeout=25, **params):
    # timeout: 웹앱 요청 중에 부르는 백엔드(backend/live_air.py)는 더 짧게 기다린다
    query = urlencode(
        dict(serviceKey=unquote(key.strip()), returnType="json", pageNo=1, **params)
    )
    try:
        with urlopen(BASE + service + "?" + query, timeout=timeout) as response:
            payload = json.load(response)["response"]
        code = str(payload["header"]["resultCode"])
        if code not in ("00", "0"):
            raise ValueError("포털 응답 코드 " + code[:6])
        items = payload["body"]["items"]
        if not isinstance(items, list):
            raise ValueError("관측 목록 형식 오류")
        return items
    except HTTPError as e:
        raise ValueError(f"포털 HTTP {e.code}") from None
    except (URLError, TimeoutError, OSError, HTTPException, KeyError, TypeError, json.JSONDecodeError):
        # HTTPException: 응답이 중간에 끊김(IncompleteRead) 등. OSError 가 아니라 따로 잡는다
        raise ValueError("포털 응답 형식 또는 연결을 확인하세요.") from None


def stamp(text):
    date, hour = str(text).strip().split()
    h, minute = map(int, hour.split(":"))
    if not 0 <= h <= 24 or minute != 0:
        raise ValueError("정시 관측만 허용합니다.")
    return int(
        (
            datetime.strptime(date, "%Y-%m-%d").replace(tzinfo=KST) + timedelta(hours=h)
        ).timestamp()
    )


def pollutant(row, field):
    if str(row.get(field + "Flag") or "").strip():
        return None
    try:
        v = float(row.get(field + "Value"))
    except (ValueError, TypeError):
        return None
    return v if math.isfinite(v) and v >= 0 else None


def coords(item):
    try:
        lat, lon = float(item["dmX"]), float(item["dmY"])
    except (ValueError, TypeError, KeyError):
        return None, None
    return (lon, lat) if 33 <= lat <= 39 and 124 <= lon <= 132 else (None, None)


def save_station(db, region, name, items, meta, now):
    end = now - now % 3600
    hours = {}
    for row in items:
        if row.get("stationName") not in (None, "", name):
            continue
        if row.get("mangName") not in (None, "", "도시대기"):
            continue
        try:
            t = stamp(row.get("dataTime"))
        except (TypeError, ValueError):
            continue
        if end - 167 * 3600 <= t <= end:
            hours[t] = (pollutant(row, "pm10"), pollutant(row, "pm25"))
    if not hours:
        raise ValueError("최근 168시간 관측 행 없음")
    lon, lat = coords(meta)
    db.sql(
        """INSERT INTO ab_station(region,series,name,code,lon,lat,location_source) VALUES(?,'live',?,?,?,?,?)
          ON CONFLICT(region,series,name) DO UPDATE SET code=COALESCE(excluded.code,ab_station.code),
          lon=COALESCE(excluded.lon,ab_station.lon),lat=COALESCE(excluded.lat,ab_station.lat),
          location_source=COALESCE(excluded.location_source,ab_station.location_source)""",
        (
            region,
            name,
            meta.get("stationCode") or None,
            lon,
            lat,
            "에어코리아 측정소 명부" if lon else None,
        ),
    )
    db.many(
        """INSERT INTO ab_hour(region,series,name,stamp,pm10,pm25) VALUES(?,'live',?,?,?,?)
              ON CONFLICT(region,series,name,stamp) DO UPDATE SET pm10=excluded.pm10,pm25=excluded.pm25""",
        ((region, name, t, *vals) for t, vals in hours.items()),
    )
    return len(hours)


def cycle(key, regions):
    now = int(time.time())
    complete = True
    for region in regions:
        city, names = REGIONS[region]
        metadata = {}
        notes = []
        try:
            records = fetch(
                key, "MsrstnInfoInqireSvc/getMsrstnList", addr=city, numOfRows=500
            )
            metadata = {
                r["stationName"]: r
                for r in records
                if r.get("stationName") in names
                and r.get("mangName") in (None, "", "도시대기")
            }
        except ValueError as e:
            notes.append("측정소 좌표 조회 " + str(e))
        n_stations = n_hours = 0
        for name in names:
            try:
                items = fetch(
                    key,
                    "ArpltnInforInqireSvc/getMsrstnAcctoRltmMesureDnsty",
                    stationName=name,
                    dataTerm="MONTH",
                    numOfRows=190,
                    ver="1.3",
                )
                with connect() as db:
                    n_hours += save_station(
                        db, region, name, items, metadata.get(name, {}), now
                    )
                n_stations += 1
            except ValueError as e:
                notes.append(name + " " + str(e))
                if str(e) in ("포털 HTTP 401", "포털 HTTP 403", "포털 HTTP 429"):
                    break
        ok = n_stations == len(names)
        complete &= ok
        message = f"측정소 {n_stations}/{len(names)} · 최근 창 {n_hours}행"
        if notes:
            message += " · " + " / ".join(notes[:3])
        with connect() as db:
            db.sql(
                """INSERT INTO ab_run(region,attempted,last_success,message) VALUES(?,?,?,?)
                   ON CONFLICT(region) DO UPDATE SET attempted=excluded.attempted,
                   last_success=COALESCE(excluded.last_success,ab_run.last_success),message=excluded.message""",
                (region, now, now if ok else None, message),
            )
        print(city, message, flush=True)
    return complete


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--watch", action="store_true")
    parser.add_argument("--region", choices=[*REGIONS, "both"], default="both")
    args = parser.parse_args()
    key = os.getenv("AIRKOREA_SERVICE_KEY") or getpass(
        "공공데이터포털 일반 인증키 (입력 숨김): "
    )
    if not key.strip():
        parser.exit(2, "인증키가 비어 있습니다.\n")
    while True:
        ok = cycle(key, list(REGIONS) if args.region == "both" else [args.region])
        try:
            if not ok:
                raise ValueError("수집이 불완전해 기존 분석 파일을 유지합니다.")
            from .export import export

            print(f"공간·대기질 분석 입력 {export()}곳 갱신", flush=True)
        except ValueError as exc:
            print(str(exc), flush=True)
        except OSError:
            print(
                "관측은 DB에 저장했습니다. 분석 CSV가 열려 있으면 닫고 다시 갱신하세요.",
                flush=True,
            )
        if not args.watch:
            break
        seconds = (600 - int(time.time()) % 3600) % 3600 or 3600
        delay = seconds if ok else 300
        print(f"{delay//60}분 뒤 다시 수집합니다. 종료 Ctrl+C", flush=True)
        time.sleep(delay)


if __name__ == "__main__":
    main()
