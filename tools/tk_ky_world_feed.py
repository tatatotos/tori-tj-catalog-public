#!/usr/bin/env python3
"""Generate a metadata-only KY world feed from the existing authorized website data."""
import datetime as dt,json,gzip,re
from pathlib import Path
from zoneinfo import ZoneInfo
root=Path(__file__).resolve().parents[1]/"new-songs"
def read(p):return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
def project(row,recent=False):
    if row.get("provider")!="KY":raise ValueError("Wrong provider")
    result={k:row[k] for k in ("provider","number","title","artist")}
    result["releaseDate"]=row.get("releaseDate","")
    if recent:result["addedDate"]=row.get("addedDate","")
    return result
def build(latest,chart,today,top_charts=(),known=(),previous=None):
    if latest.get("provider")!="KY" or latest.get("schema")!=1:raise ValueError("Invalid KY snapshot")
    days={(today-dt.timedelta(days=i)).isoformat() for i in range(3)}
    found={}
    for x in chart.get("songs",[])+latest.get("detected",[]):
        if x.get("provider")=="KY" and x.get("addedDate") in days:found[x["number"]]=project(x,True)
    # Preserve previously discovered official numbers even after chart turnover.
    # Recent listings take precedence; chart-only additions have no release/added date.
    known=set(known)
    meta={}
    for x in (previous or {}).get("metadata",[]):
        if x.get("provider")=="KY" and x["number"] not in known:
            meta[x["number"]]=project(x)
    candidates={}; conflicts=set(); chart_dates={}
    for top in top_charts:
        rows=top.get("songs",[])
        if top.get("provider")!="KY" or len(rows)!=100 or any(r.get("rank")!=i for i,r in enumerate(rows,1)):
            continue
        if len({r.get("number") for r in rows})!=100 or any(r.get("provider")!="KY" or not re.fullmatch(r"\d{1,8}",str(r.get("number",""))) for r in rows):
            continue
        chart_dates[top["genreCode"]]=top.get("date","")
        for x in rows:
            n=x["number"]
            if n in known:continue
            row=project(x)
            if n in candidates and (candidates[n]["title"],candidates[n]["artist"])!=(row["title"],row["artist"]):
                conflicts.add(n)
            candidates[n]=row
    for n,x in candidates.items():
        if n not in conflicts and n not in meta:meta[n]=x
    for x in latest.get("metadata",[]):meta[x["number"]]=project(x)
    if len(found)>1000 or len(meta)>10000:raise ValueError("World chart size exceeded; preserve published snapshot")
    return dict(schema=1,provider="KY",checkedAt=latest["lastSuccess"],status=latest["status"],
                songs=list(found.values()),metadata=list(meta.values()),
                baseCount=len(known),additionalNumberCount=sum(n not in known for n in meta),
                chartDates=chart_dates,chartOnlyCount=sum(n not in {x["number"] for x in latest.get("metadata",[])} for n in meta))
if __name__=="__main__":
    target=root/"ky-world.json"
    base_dir=root.parent/"ky-web"
    manifest=read(base_dir/"manifest.json")
    known=set()
    for p in base_dir.glob("catalog-*.json.gz"):
        for row in json.loads(gzip.decompress(p.read_bytes())):known.add(row[0])
    if len(known)!=manifest.get("songs"):raise ValueError("Base catalog mismatch")
    out=build(read(root/"ky-latest.json"),read(root/"chart.json"),dt.datetime.now(ZoneInfo("Asia/Seoul")).date(),
              [read(p) for p in sorted(root.glob("ky-top100-*.json"))],known,read(target))
    tmp=target.with_suffix(".tmp");tmp.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":")),encoding="utf-8");tmp.replace(target)
    print("KY world recent:",len(out["songs"]),"supplemental metadata:",len(out["metadata"]),
          "chart-only:",out["chartOnlyCount"],"searchable:",out["baseCount"]+out["additionalNumberCount"],"chart genres:",len(out["chartDates"]))
