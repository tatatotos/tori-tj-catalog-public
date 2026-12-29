#!/usr/bin/env python3
"""Generate a metadata-only KY world feed from the existing authorized website data."""
import datetime as dt,json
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
def build(latest,chart,today):
    if latest.get("provider")!="KY" or latest.get("schema")!=1:raise ValueError("Invalid KY snapshot")
    days={(today-dt.timedelta(days=i)).isoformat() for i in range(3)}
    found={}
    for x in chart.get("songs",[])+latest.get("detected",[]):
        if x.get("provider")=="KY" and x.get("addedDate") in days:found[x["number"]]=project(x,True)
    meta={}
    for x in latest.get("metadata",[]):meta[x["number"]]=project(x)
    if len(found)>1000 or len(meta)>10000:raise ValueError("World chart size exceeded")
    return dict(schema=1,provider="KY",checkedAt=latest["lastSuccess"],status=latest["status"],songs=list(found.values()),metadata=list(meta.values()))
if __name__=="__main__":
    out=build(read(root/"ky-latest.json"),read(root/"chart.json"),dt.datetime.now(ZoneInfo("Asia/Seoul")).date())
    target=root/"ky-world.json";tmp=target.with_suffix(".tmp");tmp.write_text(json.dumps(out,ensure_ascii=False,separators=(",",":")),encoding="utf-8");tmp.replace(target)
    print("KY world recent:",len(out["songs"]),"supplemental metadata:",len(out["metadata"]))
