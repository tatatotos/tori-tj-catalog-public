"""Snapshot TJ official combined TOP100; preserve previous data on failure."""
import datetime as dt
import json
import pathlib
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "new-songs" / "top100.json"
SOURCE = "https://www.tjmedia.com/chart/top100"
API = "https://www.tjmedia.com/legacy/api/topAndHot100"

def collect():
    now = dt.datetime.now(ZoneInfo("Asia/Seoul"))
    day = now.date().isoformat()
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        if old.get("date") == day and len(old.get("songs", [])) == 100:
            print("Already collected", day)
            return
    start = now.date().replace(day=1).isoformat()
    body = urllib.parse.urlencode(dict(chartType="TOP", strType="", searchStartDate=start, searchEndDate=day)).encode()
    req = urllib.request.Request(API, data=body, headers={
        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        "User-Agent": "Mozilla/5.0",
        "Referer": SOURCE, "Origin": "https://www.tjmedia.com",
        "X-Requested-With": "XMLHttpRequest",
    })
    with urllib.request.urlopen(req, timeout=30) as response:
        raw = json.load(response)
    songs = []
    for row in raw["resultData"]["items"]:
        rank, number = int(row["rank"]), str(row["pro"]).strip()
        title, artist = str(row["indexTitle"]).strip(), str(row["indexSong"]).strip()
        if not number.isdigit() or not title or not artist:
            raise ValueError("Invalid TJ row")
        songs.append(dict(rank=rank, provider="TJ", number=number, title=title, artist=artist))
    songs.sort(key=lambda x: x["rank"])
    if [x["rank"] for x in songs] != list(range(1, 101)) or len({x["number"] for x in songs}) != 100:
        raise ValueError("Incomplete or duplicate official TOP100; previous snapshot retained")
    result = dict(schema=1, date=day, checkedAt=now.isoformat(), periodStart=start, periodEnd=day, sourceUrl=SOURCE, songs=songs)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(OUT)
    print("Official TJ TOP100:", len(songs), day)

if __name__ == "__main__":
    collect()
