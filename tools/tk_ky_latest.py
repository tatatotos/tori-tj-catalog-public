"""Independent KY official metadata recovery. Never retrieves media or notifies."""
import datetime as dt
import json
import gzip
from pathlib import Path
from zoneinfo import ZoneInfo
from tk_new_songs import ky_recent
KST=ZoneInfo("Asia/Seoul")
ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/"new-songs"/"ky-latest.json"

def merge(prev,rows,now):
    if not rows or len({r["number"] for r in rows})!=len(rows):
        raise ValueError("Incomplete KY snapshot")
    if not all(r["provider"]=="KY" for r in rows):
        raise ValueError("Wrong provider")
    seen=set(prev.get("seen",[])); detected={r["id"]:r for r in prev.get("detected",[])}
    stamp=now.isoformat(timespec="seconds")
    for r in rows:
        n=r["number"]
        if seen and n not in seen:
            item={**r,"id":"KY:"+n,"addedDate":str(now.date()),"detectedAt":stamp}
            detected.setdefault(item["id"],item)
    meta={r["number"]:r for r in prev.get("metadata",prev.get("latest",[]))}
    meta.update({r["number"]:r for r in rows})
    known=set()
    for p in (ROOT/"ky-web").glob("catalog-*.json.gz"):
        known.update(r[0] for r in json.loads(gzip.decompress(p.read_bytes())))
    return dict(schema=1,provider="KY",status="ok",lastSuccess=stamp,lastAttempt=stamp,
                seen=sorted(seen|{r["number"] for r in rows}),latest=rows,metadata=list(meta.values()),
                additionalNumberCount=sum(n not in known for n in meta),
                detected=list(detected.values()),lastCount=len(rows))
def write(data):
    tmp=OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,separators=(",",":")),encoding="utf-8")
    tmp.replace(OUT)
def main():
    now=dt.datetime.now(KST)
    prev=json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    try:
        if prev.get("status")=="ok" and dt.datetime.fromisoformat(prev["lastSuccess"]).date()==now.date():return
        if prev.get("lastAttempt") and (now-dt.datetime.fromisoformat(prev["lastAttempt"])).total_seconds()<3600:return
    except (KeyError,ValueError,TypeError):pass
    if not prev:
        baseline=ROOT/"new-songs"/"state.json"
        if baseline.exists():
            data=json.loads(baseline.read_text(encoding="utf-8"))
            prev["seen"]=data.get("sources",{}).get("KY",{}).get("seen",[])
    try:
        result=merge(prev,ky_recent(now.date()),now);write(result)
        print("KY latest",result["lastCount"],"detected",len(result["detected"]))
    except Exception as e:
        print("KY independent refresh failed:",type(e).__name__)
        if prev.get("latest"):
            prev.update(status="error",lastAttempt=now.isoformat(timespec="seconds"));write(prev)
if __name__=="__main__":main()
