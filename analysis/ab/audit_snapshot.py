"""Read the 2026-12-06 analysis snapshot without editing it. Python 3.11+ and openpyxl."""
import csv, hashlib, math, sqlite3, sys
from collections import Counter, defaultdict
from datetime import datetime, timezone, timedelta
from pathlib import Path
from statistics import mean
from openpyxl import load_workbook

def main():
    root, xlsx = [Path(s).resolve() for s in sys.argv[1:]]
    out = Path(__file__).resolve().parents[2] / "data" / "interim" / "audit_20261206"
    if out == root: raise ValueError("입력과 출력 폴더를 분리하세요.")
    out.mkdir(exist_ok=True, parents=True)
    assert hashlib.sha256(xlsx.read_bytes()).hexdigest() == "9a64b315997327f4d2d60519daeb5b0df044c781f9dc4d6d45626f94f8ecad28"
    from analysis.ab.db import Store
    from analysis.ab.metrics import air_result, blend, distance, time_text
    from analysis.ab.spatial import tree_context

    def save(name, rows):
        with (out / name).open("w", encoding="utf-8-sig", newline="") as f:
            w=csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    book=load_workbook(xlsx, read_only=True, data_only=True)
    it=iter(book.active.values)
    header=next(row for row in it if "X좌표(WGS84)" in row)
    sheet={int(row[0]):dict(zip(header,row)) for row in it if isinstance(row[0],(int,float))}
    book.close()
    con=sqlite3.connect((root/"data/ab/analysis.sqlite3").as_uri()+"?mode=ro", uri=True)
    con.row_factory=sqlite3.Row
    db=Store(con,False)
    with (root/"data/ab/places_scored.csv").open(encoding="utf-8-sig") as f:
        places=list(csv.DictReader(f))
    assert len(places)==len({x["place_id"] for x in places})==143
    end=int(datetime(2026,12,6,tzinfo=timezone(timedelta(hours=9))).timestamp())
    hours=list(range(end-167*3600,end+1,3600))
    audit=[]
    for row in places:
        region=row["region"]
        ident=row["place_id"].removeprefix("seoul-")
        p=db.one("SELECT * FROM ab_place WHERE region=? AND item_id=?",(region,ident))
        assert p["name"]==row["name"]
        original=""
        if region=="seoul":
            src=sheet[int(ident.split("-")[1])]
            assert src["공원명"]==p["name"] and src["지역"].strip()==p["district"]
            assert abs(float(src["X좌표(WGS84)"])-p["lon"])<1e-6 and abs(float(src["Y좌표(WGS84)"])-p["lat"])<1e-6
            original=src["면적"]
        area=p["area_m2"]
        pt=tree_context(db,dict(p,area_m2=None),10,False)["count"]
        ring=""
        if row["tree_density"]:
            t=tree_context(db,p,10,True)
            assert t["per_ha"]==float(row["tree_density"])
            ring=t["count"]
            why="정상" if ring else "등록점 0건"
        elif p["kind"]=="trail": why="출발점만 확인"
        elif area and math.sqrt(area/math.pi)>2000: why="등면적 반경 2km 초과"
        elif original is None: why="면적 빈칸"
        elif isinstance(original,(int,float)): why="면적 단위 없음"
        elif "㎥" in str(original): why="부피 단위 표기"
        else: why="면적 칸에 시설 설명"
        a=air_result(db,p,"live",end)
        assert a["observed_at"]==time_text(end) and a["method"]==row["air_method"]
        d=dict(place_id=row["place_id"],name=p["name"],district=p["district"],tree_status=why,
               source_area_text=str(original or "")[:40],area_m2=area,tree_density=row["tree_density"],
               ring_records=ring,point_300m_records=pt,point_300m_per_ha=round(pt*10000/(math.pi*300**2),3),
               air_method=a["method"],observed_kst=a["observed_at"])
        for pm in ["pm10","pm25"]:
            v=a["values"][pm]
            assert v["value"]==float(row[pm])
            d.update({pm:v["value"],pm+"_stations":" / ".join(v["stations"]),pm+"_nearest_m":v["nearest_m"]})
        audit.append(d)
    save("places_audit.csv",audit)
    save("tree_review.csv",[r for r in audit if r["tree_status"]!="정상"])
    import pandas as pd
    from analysis.scoring import build_places_scored
    source=pd.read_csv(root/"data/ab/places_scored.csv")
    base=build_places_scored(source.copy()).set_index('place_id')
    assert (base.score_total-source.set_index('place_id').score_total).abs().max()<0.0001
    points=source.copy()
    points['tree_density']=[r['point_300m_per_ha'] for r in audit]
    variant=build_places_scored(points).set_index('place_id')
    def rank(df):
        return {key:i+1 for i,key in enumerate(sorted(df.index,key=lambda k:(-df.at[k,'score_total'],k)))}
    one,two=rank(base),rank(variant)
    compare=[dict(place_id=k,name=base.at[k,'name'],ring_rank=one[k],point_rank=two[k],
                  absolute_change=abs(one[k]-two[k])) for k in one]
    save("sensitivity.csv",compare)
    print("top_10_overlap",sum(one[k]<=10 and two[k]<=10 for k in one))
    print(Counter(r["tree_status"] for r in audit))
    print([(r["name"],r["pm10_stations"]) for r in audit if r["district"]=="양천구"])
    stations=db.all("SELECT * FROM ab_station WHERE series='live' ORDER BY region,name")
    values={(r["region"],r["name"],r["stamp"]):r for r in db.all("SELECT * FROM ab_hour WHERE series='live'")}
    quality=[]
    hourly=[]
    errors=defaultdict(list)
    for s in stations:
        region,name=s["region"],s["name"]
        obs=[values[(region,name,h)] for h in hours]
        assert len(obs)==168
        summary=dict(region=region,station=name,from_kst=time_text(hours[0]),through_kst=time_text(end))
        for pm in ["pm10","pm25"]:
            z=[r[pm] for r in obs]
            summary[pm+"_valid"]=sum(v is not None for v in z)
            summary[pm+"_missing"]=z.count(None)
            for h in (1,3):
                for i in range(2,len(z)-h):
                    if None in z[i-2:i+1] or z[i+h] is None: continue
                    for method,pred in [("persistence",z[i]),("mean3",mean(z[i-2:i+1]))]:
                        errors[region,pm,h,method].append(abs(pred-z[i+h]))
            if region=="seoul" and s["lat"] is not None:
                neigh=sorted((distance(s["lat"],s["lon"],o["lat"],o["lon"]),o["name"]) for o in stations
                             if o["region"]==region and o["name"]!=name and o["lat"] is not None)
                for hour,target in zip(hours,z):
                    if target is None: continue
                    pairs=[(d,values[region,n,hour][pm]) for d,n in neigh if values[region,n,hour][pm] is not None][:3]
                    if len(pairs)<2: continue
                    errors[region,pm,0,"idw_holdout"].append(abs(target-blend(pairs)))
                    errors[region,pm,0,"nearest_holdout"].append(abs(target-pairs[0][1]))
        quality.append(summary)
        for h in range(24):
            entry=dict(region=region,station=name,hour_kst=h)
            for pm in ("pm10","pm25"):
                sample=[r[pm] for r in obs if int(time_text(r["stamp"])[11:13])==h and r[pm] is not None]
                entry[pm+"_n"]=len(sample)
                entry[pm+"_mean"]=round(mean(sample),2) if sample else None
            hourly.append(entry)
    save("stations.csv",quality)
    save("hourly.csv",hourly)
    result=[dict(region=r,pollutant=pm,horizon_h=h,method=m,n=len(e),mae_ug_m3=round(mean(e),3))
        for (r,pm,h,m),e in sorted(errors.items())]
    save("validation.csv",result)
    print([(r['region'],r['pollutant'],r['horizon_h'],r['method'],r['n'],r['mae_ug_m3']) for r in result])
    con.close()


if __name__ == "__main__":
    main()
