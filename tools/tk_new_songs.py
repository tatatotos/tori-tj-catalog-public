#!/usr/bin/env python3
"""Daily official recent-list delta; additive archive, no changes to VRChat shards."""
import argparse
import datetime as dt
import hashlib
import html
import json
import os
from pathlib import Path
import re
import time
import unicodedata
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
from lxml import html as lh

KST = ZoneInfo('Asia/Seoul')
TJ = 'https://www.tjmedia.com/song/recent_song'
KY = 'https://kysing.kr/latest/'
SITE = 'https://tatatotos.github.io/tori-tj-catalog-public/'
AGENT = 'TORI-Songbook-NewSongs/1.0'

def read(path, default):
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else default

def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temp.replace(path)

def get(url, form=None):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode() if form else None,
                                 headers={'User-Agent': AGENT, 'Referer': TJ if 'tjmedia.com' in url else KY})
    with urllib.request.urlopen(req, timeout=35) as r:
        if urllib.parse.urlsplit(r.url).hostname != urllib.parse.urlsplit(url).hostname:
            raise ValueError('unexpected source redirect')
        raw = r.read(6_000_001)
        if len(raw) > 6_000_000:
            raise ValueError('source response too large')
        return raw.decode(r.headers.get_content_charset() or 'utf-8')

def clean(value):
    return ' '.join(re.sub('[\u200b-\u200f\ufeff]', '', str(value or '')).split())

def row(provider, number, title, artist, release, source, video=''):
    number, title, artist = str(number).strip(), clean(title), clean(artist)
    if not re.fullmatch(r'\d{1,8}', number) or not title or not artist:
        raise ValueError('invalid official song identity')
    return dict(provider=provider, number=number, title=title, artist=artist,
                releaseDate=release, sourceUrl=source, videoUrl=video, videoStatus='미확인')

def parse_tj(payload, month):
    if str(payload.get('resultCode')) != '99':
        raise ValueError('TJ unsuccessful result')
    data = payload['resultData']
    if len(data['items']) != int(data['itemsTotalCount']):
        raise ValueError('TJ incomplete monthly list')
    rows = []
    for x in data['items']:
        release = str(x.get('publishdate') or '')[:10]
        # Official endpoint returns a rolling interval beginning at searchYm,
        # including subsequent months (confirmed against the public page API).
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}', release) or release[:7].replace('-', '') < month:
            raise ValueError('TJ unexpected release date')
        dt.date.fromisoformat(release)
        rows.append(row('TJ', x['pro'], x['indexTitle'], x['indexSong'], release,
                        TJ + '?searchYm=' + month))
    return rows

def tj_recent(today):
    # Previous month catches additions around month boundaries; never scan all historical IDs.
    previous = today.replace(day=1) - dt.timedelta(days=1)
    rows = []
    for d in [previous, today]:
        month = d.strftime('%Y%m')
        rows += parse_tj(json.loads(get('https://www.tjmedia.com/legacy/api/newSongOfMonth',
                                       {'searchYm': month})), month)
        time.sleep(1.5)
    if not rows:
        raise ValueError('TJ unexpectedly empty recent lists')
    return rows

def parse_ky(raw, page):
    doc = lh.fromstring(raw)
    rows = []
    for ul in doc.xpath('//ul[contains(concat(" ",normalize-space(@class)," ")," search_chart_list ")]'):
        def cell(name):
            return ul.xpath('./li[contains(concat(" ",normalize-space(@class)," ")," '+name+' ")]')
        nums = cell('search_chart_num')
        if not nums:
            continue
        n = clean(nums[0].text_content())
        if n == '곡번호':
            continue
        title = cell('search_chart_tit')[0].xpath('./span[contains(concat(" ",@class," ")," tit ") and not(contains(@class,"mo-art"))]')
        if len(title) != 1:
            raise ValueError('KY title markup changed')
        release = clean(cell('search_chart_rel')[0].text_content())
        if not re.fullmatch(r'\d{4}\.\d{2}', release):
            raise ValueError('KY release month changed')
        rows.append(row('KY', n, title[0].text_content(), cell('search_chart_sng')[0].text_content(),
                        release.replace('.', '-'), KY + '?s_page=' + str(page)))
    if not rows:
        # KY renders a complete table header even one page past the end and
        # still shows a next link. Accept that terminal page only after page 1.
        headers=doc.xpath('//form[@id="search_chart_frm"]//li[contains(@class,"search_chart_num") and normalize-space(.)="곡번호"]')
        if page > 1 and headers:
            return [], None
        raise ValueError('KY empty or changed markup at page '+str(page))
    next_pages = []
    for href in doc.xpath('//div[contains(@class,"search_chart_page_nav")]//a/@href'):
        q = urllib.parse.parse_qs(urllib.parse.urlsplit(href).query)
        if 's_page' in q:
            next_pages.append(int(q['s_page'][0]))
    return rows, min([p for p in next_pages if p > page], default=None)

def ky_recent(today):
    rows, seen, page = [], set(), 1
    while page:
        if page > 80:
            raise ValueError('KY pagination bound exceeded')
        batch, following = parse_ky(get(KY + '?s_page=' + str(page)), page)
        ids = {r['number'] for r in batch}
        if ids & seen:
            raise ValueError('KY repeated pagination')
        seen |= ids
        rows += batch
        print('KY page',page,'rows',len(batch),flush=True)
        page = following
        if page:
            time.sleep(1.5)
    return rows

def update(state, snapshots, errors, today, timestamp):
    state.setdefault('sources', {})
    state.setdefault('songs', {})
    state.setdefault('pending', [])
    additions = []
    for provider, rows in snapshots.items():
        old = state['sources'].get(provider)
        seen = set(old.get('seen', [])) if old else set()
        # First successful observation is a baseline, never a mass new-song alert.
        if old and old.get('baselineAt'):
            for r in rows:
                identity = provider + ':' + r['number']
                if r['number'] not in seen and identity not in state['songs']:
                    item = dict(r, id=identity, addedDate=today.isoformat(), detectedAt=timestamp)
                    state['songs'][identity] = item
                    additions.append(item)
        state['sources'][provider] = dict(seen=sorted(seen | {r['number'] for r in rows}),
                                          lastSuccess=timestamp, baselineAt=(old or {}).get('baselineAt') or timestamp,
                                          lastCount=len(rows), status='ok')
    for provider, message in errors.items():
        # Keep successful baseline and seen IDs on all source failures.
        saved = state['sources'].setdefault(provider, {})
        saved['status'] = 'error'
        saved['error'] = message
    if additions:
        ids = sorted(x['id'] for x in additions)
        batchid = hashlib.sha256(('\n'.join(ids)).encode()).hexdigest()[:20]
        state['pending'].append(dict(id=batchid, createdAt=timestamp, songIds=ids))
    state.update(schema=1, checkedAt=timestamp, date=today.isoformat())
    return additions

def sort_rows(rows):
    return sorted(rows, key=lambda r:(r['provider'] != 'TJ', -int(r['addedDate'].replace('-', '')), int(r['number'])))

def song_key(value):
    return ''.join(c for c in unicodedata.normalize('NFKC',value).casefold() if c.isalnum())

def verified_recent_videos(state, today):
    """Only exact title+artist from the official TJ feed, then live oEmbed check.
    No search URL or fabricated ID is published as a confirmed video.
    """
    pending_ids={sid for batch in state.get('pending',[]) for sid in batch['songIds']}
    targets=[r for r in state['songs'].values() if r['provider']=='TJ' and
             (r['addedDate'] >= (today-dt.timedelta(days=2)).isoformat() or r['id'] in pending_ids)
             and r['videoStatus']!='확인됨']
    if not targets:
        return
    channel='UCZUhx8ClCv6paFW7qi3qljg'
    try:
        doc=ET.fromstring(get('https://www.youtube.com/feeds/videos.xml?channel_id='+channel))
        ns={'a':'http://www.w3.org/2005/Atom','yt':'http://www.youtube.com/xml/schemas/2015'}
        matches={}
        for entry in doc.findall('a:entry',ns):
            if entry.findtext('yt:channelId','',ns)!=channel:continue
            title=entry.findtext('a:title','',ns)
            found=re.fullmatch(r'\[TJ노래방\]\s*(.+?)\s+[-–—]\s+(.+?)\s*/\s*TJ Karaoke',title,re.I)
            vid=entry.findtext('yt:videoId','',ns)
            if found and re.fullmatch('[A-Za-z0-9_-]{11}',vid):
                key=(song_key(found[1]),song_key(found[2]))
                matches.setdefault(key,[]).append((vid,title))
        for r in targets[:40]:
            options=matches.get((song_key(r['title']),song_key(r['artist'])),[])
            if len(options)!=1:continue
            vid,title=options[0];watch='https://www.youtube.com/watch?v='+vid
            try:
                live=json.loads(get('https://www.youtube.com/oembed?'+urllib.parse.urlencode({'url':watch,'format':'json'})))
                if clean(live.get('title'))!=clean(title):continue
                r.update(videoUrl=watch,videoStatus='확인됨',videoCheckedAt=dt.datetime.now(KST).isoformat(timespec='seconds'))
            except Exception:
                continue
            time.sleep(1)
    except Exception:
        print('Official video feed unavailable; unverified links remain empty.')


def search_recent_missing(state, today):
    """Search recent TJ songs individually, including uploads outside the RSS window."""
    import subprocess
    from concurrent.futures import ThreadPoolExecutor
    from tori_missing_video_scout import CHANNELS, pick_video
    cutoff = (today-dt.timedelta(days=2)).isoformat()
    targets = [r for r in state['songs'].values()
               if r['provider'] in ('TJ','KY') and r['addedDate'] >= cutoff
               and r['videoStatus']!='확인됨']
    previous = read(Path(__file__).resolve().parents[1]/'new-songs/chart.json', {'songs': []})
    candidates = {r['id']: r.get('catalogVideoUrl','') for r in previous['songs']
                  if r.get('catalogId') == r.get('id') or (r.get('provider')=='KY' and str(r.get('catalogId','')).startswith('TJ:'))}
    targets.sort(key=lambda r: (not bool(candidates.get(r['id'])), r.get('videoSearchAt',''), r['addedDate'], r['number']))
    def lookup(r):
        row = [r['number'], r['title'], r['artist'], '', '가요']
        records = []
        provider = r['provider']
        brand = 'TJ노래방' if provider == 'TJ' else 'KY 금영노래방'
        direct = candidates.get(r['id'],'')
        if provider == 'KY' and re.fullmatch(r'https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}', direct):
            try:
                live = json.loads(get('https://www.youtube.com/oembed?'+urllib.parse.urlencode({'url':direct,'format':'json'})))
                author = urllib.parse.urlparse(live.get('author_url',''))
                official = author.hostname in ('www.youtube.com','youtube.com') and author.path.rstrip('/') == '/channel/'+CHANNELS['KY']
                title = live.get('title','')
                if official and re.search(r'(?i)\bKY\s*\.?\s*'+re.escape(str(r['number']))+r'\b', title):
                    candidate, _ = pick_video(row, [{'id':direct[-11:], 'channel_id':CHANNELS['KY'], 'title':title}])
                    if candidate:
                        print('Verified KY direct candidate:',r['number'],flush=True)
                        return direct
                print('KY direct candidate not verified:',r['number'],flush=True)
            except Exception as exc:
                print('KY direct candidate unavailable:',r['number'],type(exc).__name__,flush=True)
        if provider == 'KY' and re.fullmatch(r'https://www\.youtube\.com/watch\?v=[A-Za-z0-9_-]{11}', direct):
            try:
                live = json.loads(get('https://www.youtube.com/oembed?'+urllib.parse.urlencode({'url':direct,'format':'json'})))
                author = urllib.parse.urlparse(live.get('author_url',''))
                if author.hostname in ('www.youtube.com','youtube.com') and author.path.rstrip('/') == '/channel/'+CHANNELS['TJ']:
                    candidate, _ = pick_video(row, [{'id':direct[-11:], 'channel_id':CHANNELS['TJ'], 'title':live.get('title','')}])
                    if candidate:
                        print('Verified KY cross-provider TJ backing:',r['number'],flush=True)
                        return direct
            except Exception as exc:
                print('KY cross-provider check unavailable:',r['number'],type(exc).__name__,flush=True)
        for query in (f"{brand} {r['number']} {r['title']} {r['artist']}",
                      f"{brand} {r['title']} {r['artist']}"):
            try:
                result = subprocess.run(['yt-dlp','--ignore-config','--flat-playlist',
                    '--skip-download','--no-warnings','--socket-timeout','7',
                    '--retries','0','--extractor-retries','0','-j','ytsearch8:'+query],
                    capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=25)
                for line in result.stdout.splitlines():
                    try:
                        item = json.loads(line)
                        if isinstance(item,dict) and item.get('channel_id') == CHANNELS[provider]:
                            records.append(item)
                    except ValueError:
                        continue
            except (OSError, subprocess.TimeoutExpired):
                continue
        candidate, _ = pick_video(row, records)
        if not candidate:
            return None
        if provider == 'KY' and not re.search(r'(?i)\bKY\s*\.?\s*'+re.escape(str(r['number']))+r'\b', candidate['title']):
            return None
        watch = 'https://www.youtube.com/watch?v='+candidate['videoId']
        try:
            live = json.loads(get('https://www.youtube.com/oembed?'+urllib.parse.urlencode({'url':watch,'format':'json'})))
            if clean(live.get('title')) == clean(candidate['title']):
                return watch
        except Exception:
            pass
        return None
    batch = targets[:24]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for r, watch in zip(batch, pool.map(lookup, batch)):
            now = dt.datetime.now(KST).isoformat(timespec='seconds')
            r['videoSearchAt'] = now
            if watch:
                r.update(videoUrl=watch,videoStatus='확인됨',videoCheckedAt=now)
    print('Recent TJ/KY individual search:', len(batch), 'attempted')


def poster(rows, month, page, pages):
    esc = html.escape
    def short(s, n):
        return s if len(s) <= n else s[:n-1] + '…'
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1350" viewBox="0 0 1080 1350">',
           '<rect width="1080" height="1350" fill="#151b32"/>',
           '<circle cx="1020" cy="50" r="210" fill="#6655db" opacity=".4"/>',
           '<g font-family="Noto Sans CJK KR, Malgun Gothic, sans-serif" fill="#fff">',
           '<text x="64" y="94" font-size="26" letter-spacing="5">TK · TORI KARAOKE</text>',
           '<text x="64" y="174" font-size="62" font-weight="bold">'+esc(month)+' 신곡차트</text>',
           '<text x="64" y="224" font-size="25" fill="#c5bbff">TK 노래방 신곡 업데이트</text>',
           '<text x="64" y="272" font-size="21" fill="#bac3db">공식 목록 최초 검출 기준 · TJ 우선 · '+str(page)+' / '+str(pages)+'</text>',
           '<path d="M64 305H1016" stroke="#59617b"/>']
    if not rows:
        out += ['<text x="64" y="430" font-size="34">새 곡 번호 검출을 기다리고 있어요</text>',
                '<text x="64" y="485" font-size="24" fill="#bac3db">첫 점검은 비교 기준만 저장합니다.</text>']
    for i, r in enumerate(rows):
        y = 356 + i*37
        out += [f'<text x="64" y="{y}" fill="#b8abff" font-size="19">{esc(r["provider"])} {esc(r["number"])}</text>',
                f'<text x="215" y="{y}" font-size="21">{esc(short(r["title"], 22))}</text>',
                f'<text x="730" y="{y}" fill="#cbd2e3" font-size="18">{esc(short(r["artist"], 14))}</text>']
    out += ['<path d="M64 1254H1016" stroke="#59617b"/>',
            '<text x="64" y="1295" font-size="18" fill="#bac3db">공식 곡 정보 · 월드 예약/영상 재생 가능 여부는 별도 확인</text>', '</g></svg>']
    return '\n'.join(out)

def publish_files(root, state, today):
    out = root / 'new-songs'
    all_rows = sort_rows(state['songs'].values())
    window = [(today-dt.timedelta(days=i)).isoformat() for i in [2,1,0]]
    chart = [r for r in all_rows if r['addedDate'] in window]
    months = sorted({r['addedDate'][:7] for r in all_rows} | {today.strftime('%Y-%m')}, reverse=True)
    entries = []
    for month in months:
        rows = [r for r in all_rows if r['addedDate'].startswith(month)]
        count = max(1, (len(rows)+23)//24)
        links = []
        for p in range(count):
            name = f'posters/{month}-{p+1}.svg'
            path = out / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(poster(rows[p*24:(p+1)*24], month, p+1, count), encoding='utf-8')
            links.append(name)
        write(out / 'months' / (month+'.json'), dict(month=month, songs=rows, posters=links))
        entries.append(dict(month=month, count=len(rows), posters=links))
    write(out/'chart.json', dict(schema=1, title='TK 노래방 신곡 업데이트', checkedAt=state['checkedAt'],
                                 dates=window, songs=chart, sources=state['sourcesPublic'], months=entries))

def collect(root):
    timestamp = dt.datetime.now(KST).isoformat(timespec='seconds')
    today = dt.datetime.fromisoformat(timestamp).date()
    path = root/'new-songs/state.json'
    state = read(path, {})
    snapshots, errors = {}, {}
    for provider, fetch in [('TJ', tj_recent), ('KY', ky_recent)]:
        try:
            snapshots[provider] = fetch(today)
        except Exception as e:
            # Do not log response bodies or credentials.
            errors[provider] = type(e).__name__ + ': source unavailable or schema changed'
    additions = update(state, snapshots, errors, today, timestamp)
    verified_recent_videos(state,today)
    search_recent_missing(state,today)
    state['sourcesPublic'] = {k:{n:v for n,v in s.items() if n!='seen'} for k,s in state['sources'].items()}
    write(path, state)
    publish_files(root, state, today)
    print(json.dumps(dict(newSongs=len(additions), errors=errors, checkedAt=timestamp), ensure_ascii=False))

def reservation_ready(root, row):
    # Never announce an untested world release. After a one-time real VRChat
    # relay playback test, verify each new immutable slot automatically.
    ready = read(root/'new-songs/playback-ready.json', {})
    if row['provider'] != 'TJ':
        return False
    candidate = None
    for file in (root/'v2/number'/row['number'][:3]).glob('*.json'):
        for item in read(file, {}).get('songs', []):
            if len(item) > 5 and str(item[0]) == row['number']:
                candidate = item
                break
        if candidate is not None:
            break
    if candidate is None:
        return False
    vid = candidate[5]
    if not isinstance(vid,str) or not re.fullmatch(r'[A-Za-z0-9_-]{11}',vid):
        return False
    entry = ready.get('songs', {}).get(row['id'], {})
    if (entry.get('videoId') == vid and entry.get('reservationVerified') is True
            and entry.get('release') and entry.get('checkedAt')):
        return True
    release = ready.get('relayRelease', {})
    base='https://tori-tk-song-relay.tori320.workers.dev/v1/play/'
    if not (release.get('reservationVerified') is True and release.get('release')
            and release.get('checkedAt') and release.get('baseUrl') == base):
        return False
    reg = read(root/'v2/relay-slots.json', {})
    slot = reg.get('current', {}).get(row['id'])
    if type(slot) is not int or not 0 <= slot < 16384 or len(candidate)<10 or candidate[9]!=slot:
        return False
    record=reg.get('entries',{}).get(str(slot),{})
    if record.get('song')!=row['id'] or record.get('videoId')!=vid:
        return False
    # Check the deployed public search shard, not merely the GitHub checkout.
    try:
        published=json.loads(get(SITE.rstrip('/')+'/v2/number/'+row['number'][:3]+'/0.json'))
        if not any(len(x)>9 and str(x[0])==row['number'] and x[5]==vid and x[9]==slot
                   for x in published.get('songs',[])):
            return False
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                return None
        request=urllib.request.Request(base+str(slot),method='HEAD')
        try:
            urllib.request.build_opener(NoRedirect).open(request,timeout=12)
        except urllib.error.HTTPError as err:
            return (err.code==302 and err.headers.get('Location')=='https://www.youtube.com/watch?v='+vid
                    and err.headers.get('X-TK-Song')==row['id'])
    except Exception:
        return False
    return False

def notify(root):
    path = root/'new-songs/state.json'
    state = read(path, {})
    pending = state.get('pending', [])
    if not pending:
        print('No new song numbers; no Discord notification.')
        return
    hook = os.environ.get('DISCORD_NEW_SONGS_WEBHOOK', '')
    if not re.fullmatch(r'https://discord\.com/api/webhooks/\d+/[A-Za-z0-9_-]+', hook):
        raise SystemExit('Discord webhook secret is missing or invalid; outbox retained.')
    check_hook(hook)
    for batch in list(pending):
        rows = sort_rows([state['songs'][s] for s in batch['songIds'] if reservation_ready(root,state['songs'][s])])
        if not rows:
            print('Discord deferred: no reservation-ready songs in '+batch['id'])
            continue
        delivered = {r['id'] for r in rows}
        lines = [f'{r["provider"]} {r["number"]} · {r["title"]} / {r["artist"]}' for r in rows[:12]]
        text = '\n'.join(lines)
        payload = dict(username='TK 노래방 신곡 업데이트', allowed_mentions={'parse':[]},
                       embeds=[dict(title='TK 노래방 신곡 업데이트', url=SITE+'#new-songs',
                                    description=(f'예약 가능한 신곡 **{len(rows)}곡**이 추가됐어요.\n\n'+text)[:3500],
                                    color=0x6655DB, footer={'text':'최근 3일 신곡차트 · 월별 목록과 포스터는 웹사이트에서 확인'})])
        req = urllib.request.Request(hook+'?wait=true', data=json.dumps(payload).encode(),
                                     headers={'Content-Type':'application/json','User-Agent':AGENT}, method='POST')
        try:
            with urllib.request.urlopen(req,timeout=25) as r:
                ack=json.load(r)
                if str(ack.get('channel_id')) != '1388449834255650897' or not ack.get('id'):
                    raise ValueError('unexpected webhook destination')
        except Exception:
            # Never print exception URL: it contains the webhook token.
            raise SystemExit('Discord send failed; unsent outbox retained. Check channel/webhook.') from None
        remaining = [sid for sid in batch['songIds'] if sid not in delivered]
        if remaining:
            batch['songIds'] = remaining
        else:
            pending.remove(batch)
        write(path, state)
        print('Discord accepted new-song batch '+batch['id'])

def check_hook(hook):
    try:
        req=urllib.request.Request(hook,headers={'User-Agent':AGENT})
        with urllib.request.urlopen(req,timeout=25) as r:
            meta=json.load(r)
        if str(meta.get('channel_id'))!='1388449834255650897':
            raise ValueError()
    except Exception:
        raise SystemExit('Discord webhook channel validation failed; nothing sent.') from None

def verify_webhook(root):
    hook=os.environ.get('DISCORD_NEW_SONGS_WEBHOOK','')
    if not re.fullmatch(r'https://discord\.com/api/webhooks/\d+/[A-Za-z0-9_-]+',hook):
        raise SystemExit('Discord webhook secret missing or invalid.')
    check_hook(hook)
    print('Discord webhook destination verified; no message sent.')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('command', choices=['collect','notify','verify-webhook'])
    ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1])
    a=ap.parse_args()
    {'collect':collect,'notify':notify,'verify-webhook':verify_webhook}[a.command](a.root)
