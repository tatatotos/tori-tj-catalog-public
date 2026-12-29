"""Collect only public KY chart numbers, names and ranks; no lyrics or media."""
import json, re, time
from datetime import datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo
from lxml import html
ROOT=Path(__file__).resolve().parents[1]
BASE="https://kysing.kr/genre-polular/"
GENRES=[("all","전체","genre",""),("01","발라드","genre","01"),("02","댄스","genre","02"),("03","R&B","genre","03"),("04","힙합","genre","04"),("05","락","genre","05"),("06","성인가요","genre","06"),("pop","팝송","gb","5"),("jpop","일본곡","gb","6"),("medley","메들리","gb","7"),("kids","동요/만화","gb","8")]
def fetch(genre,code,page):
    url=BASE+"?"+urlencode({genre:code,"range":page})
    with urlopen(Request(url,headers={"User-Agent":"TORI Songbook chart metadata/1.0"}),timeout=15) as r:
        doc=html.fromstring(r.read(3000000))
    songs=[]
    for row in doc.xpath('//ul[contains(concat(" ",normalize-space(@class)," ")," popular_chart_list ")]'):
        nums=row.xpath('./li[@class="popular_chart_num"]/text()')
        if not nums:continue
        number=nums[0].strip()
        if not re.fullmatch(r'\d{1,8}',number):continue
        title=row.xpath('./li[contains(@class,"popular_chart_tit")]/span[contains(@class,"tit") and not(contains(@class,"mo-art"))]/@title')
        artist=row.xpath('./li[contains(@class,"popular_chart_tit")]/span[contains(@class,"mo-art")]/@title')
        if not artist:artist=row.xpath('./li[@class="popular_chart_sng"]/text()')
        if not title:raise ValueError("Missing title for "+number)
        songs.append(dict(provider="KY",id="KY:"+number,number=number,title=title[0].strip(),artist=artist[0].strip() if artist else "가수 미표기"))
    if len(songs)!=50:raise ValueError(f"{url}: expected 50 got {len(songs)}")
    return songs
def collect():
    now=datetime.now(ZoneInfo("Asia/Seoul"))
    out=ROOT/"new-songs";out.mkdir(exist_ok=True)
    for key,label,genre,code in GENRES:
        dst=out/f"ky-top100-{key}.json"
        if dst.exists():
            try:
                prev=json.loads(dst.read_text(encoding="utf-8"))
                if prev.get("date")==now.date().isoformat() and len(prev.get("songs",[]))==100:continue
            except (OSError,ValueError):pass
        try:
            first=fetch(genre,code,1);time.sleep(.35);second=fetch(genre,code,2)
            songs=first+second
            if len({r["number"] for r in songs})!=100:raise ValueError("Duplicate numbers")
            for i,r in enumerate(songs,1):r["rank"]=i
            result=dict(provider="KY",genreCode=key,genreLabel=label,date=now.date().isoformat(),checkedAt=now.isoformat(),sourceUrl=BASE+"?"+urlencode({genre:code}),songs=songs)
            tmp=dst.with_suffix(".tmp")
            tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(",",":")),encoding="utf-8");tmp.replace(dst)
            print(label,"100 ranks OK",flush=True)
        except Exception as e:
            print(label,"unavailable; preserve previous:",str(e)[:200],flush=True)
        time.sleep(.35)
if __name__=="__main__":collect()
