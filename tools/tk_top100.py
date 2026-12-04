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

def enrich_links(songs):
    """Resolve exact TJ numbers against the same published search catalog."""
    cache = {}
    for song in songs:
        number = song["number"]
        key = number[:3]
        if key not in cache:
            rows = {}
            directory = ROOT / "v2" / "number" / key
            for file in directory.glob("*.json"):
                data = json.loads(file.read_text(encoding="utf-8"))
                for row in data.get("songs", []):
                    if len(row) > 5:
                        rows[str(row[0])] = row[5]
            cache[key] = rows
        video_id = cache[key].get(number, "")
        if isinstance(video_id, str) and len(video_id) == 11:
            song["videoId"] = video_id
        else:
            song.pop("videoId", None)
    print("TOP100 linked:", sum(bool(x.get("videoId")) for x in songs), "/", len(songs))

def save_snapshot(result):
    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    tmp.replace(OUT)

def collect():
    now = dt.datetime.now(ZoneInfo("Asia/Seoul"))
    day = now.date().isoformat()
    if OUT.exists():
        old = json.loads(OUT.read_text(encoding="utf-8"))
        if old.get("date") == day and len(old.get("songs", [])) == 100:
            enrich_links(old["songs"])
            save_snapshot(old)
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
    enrich_links(songs)
    result = dict(schema=1, date=day, checkedAt=now.isoformat(), periodStart=start, periodEnd=day, sourceUrl=SOURCE, songs=songs)
    save_snapshot(result)
    print("Official TJ TOP100:", len(songs), day)

if __name__ == "__main__":
    collect()
