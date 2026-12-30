"""Audit KY songbook metadata and existing candidate references only; no network."""
import gzip, hashlib, json, re, unicodedata
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CODES=('all','01','02','03','04','05','06','pop','jpop','medley','kids')
def read(p):return json.loads(p.read_text(encoding='utf-8'))
def key(s):
    return ''.join(c for c in unicodedata.normalize('NFKC',s).lower()
                   if not c.isspace() and unicodedata.category(c)[0] not in 'PS')
def identity(r):return key(r['title']),key(r['artist'])
VARIANT=re.compile(r'\b(live|remix|version|instrumental|acoustic|male|female|ver)\b|멜로디|코러스|남자키|여자키|반주|라이브|리믹스|버전|편곡|원곡|[가-힣]키|\bmr\b',re.I)
def alias(a,b):
    if key(a)==key(b):return True
    for short,long in ((a,b),(b,a)):
        if re.search(r'(?:\.{2,}|…+)\s*["\')]*$',short):
            k=key(short)
            if len(k)>=8 and key(long).startswith(k):return True
        m=re.fullmatch(r'(.*?)\s*\(([^()]*)\)\s*',long)
        if m and m[1].strip() and m[2].strip() and not VARIANT.search(m[2]) and key(short)==key(m[1]):return True
    return False
def same_identity(k,r):
    t=key(k[0])==key(r['title']);a=key(k[1])==key(r['artist'])
    return (t and alias(k[1],r['artist'])) or (a and alias(k[0],r['title']))

def build(root):
    manifest=read(root/'ky-web/manifest.json')
    base={}
    for f in manifest['files']:
        if not re.fullmatch(r'catalog-\d+\.json\.gz',f['path']):raise ValueError('bad shard path')
        raw=(root/'ky-web'/f['path']).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=f['sha256']:raise ValueError('shard hash mismatch')
        rows=json.loads(gzip.decompress(raw))
        if len(rows)!=f['count']:raise ValueError('shard count mismatch')
        for n,t,a,v in rows:
            if n in base or not re.fullmatch(r'\d{1,8}',n) or (v and not re.fullmatch(r'[\w-]{11}',v,re.ASCII)):raise ValueError('invalid row')
            base[n]=(t,a,v)
    if len(base)!=manifest['songs'] or sum(bool(r[2]) for r in base.values())!=manifest['candidates']:raise ValueError('manifest count mismatch')
    news=root/'new-songs'
    latest=read(news/'ky-latest.json');world=read(news/'ky-world.json')
    if any(x.get('provider')!='KY' or x.get('schema')!=1 for x in (latest,world)):raise ValueError('wrong provider')
    catalog=dict(base)
    for r in latest['metadata']+world['metadata']:
        if r['provider']!='KY' or not re.fullmatch(r'\d{1,8}',r['number']):raise ValueError('bad metadata')
        catalog.setdefault(r['number'],(r['title'],r['artist'],''))
    if len(catalog)!=len(base)+world['additionalNumberCount']:raise ValueError('supplemental count mismatch')
    def reason(r):
        k=catalog.get(r['number'])
        if k is None:return 'not-in-catalog'
        if not k[2]:return 'no-existing-candidate'
        if not same_identity(k,r):return 'identity-review'
        return None
    missing={n:{'number':n,'title':t,'artist':a,'reason':'no-existing-candidate','priority':[]} for n,(t,a,v) in catalog.items() if not v}
    def record(r,group):
        why=reason(r)
        if not why:return False
        entry=missing.setdefault(r['number'],dict(number=r['number'],title=r['title'],artist=r['artist'],reason=why,priority=[]))
        if group not in entry['priority']:entry['priority'].append(group)
        return True
    charts={}
    for code in CODES:
        chart=read(news/f'ky-top100-{code}.json');songs=chart['songs']
        if chart['provider']!='KY' or chart['genreCode']!=code or len(songs)!=100 or len({r['number'] for r in songs})!=100 or not all(r['provider']=='KY' and r['rank']==i for i,r in enumerate(songs,1)):raise ValueError('invalid chart '+code)
        count=sum(record(r,'chart:'+code) for r in songs)
        charts[code]=dict(date=chart['date'],rows=100,missing=count,withCandidate=100-count)
    recent=latest['latest'];recent_missing=sum(record(r,'latest') for r in recent)
    missing_rows=sorted(missing.values(),key=lambda r:(not bool(r['priority']), 'latest' not in r['priority'],int(r['number'])))
    return dict(schema=1,provider='KY',checkedAt=latest['lastSuccess'],searchable=len(catalog),
                withCandidate=sum(bool(r[2]) for r in catalog.values()),withoutCandidate=sum(not r[2] for r in catalog.values()),
                latest=dict(count=len(recent),missing=recent_missing),charts=charts,
                reviewCount=len(missing_rows),priorityCount=sum(bool(r['priority']) for r in missing_rows),missing=missing_rows,
                playbackVerified=False)
if __name__=='__main__':
    result=build(ROOT)
    path=ROOT/'new-songs/ky-reservation-audit.json';tmp=path.with_suffix('.tmp')
    tmp.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf-8');tmp.replace(path)
    print('KY reservation metadata audit:',{k:result[k] for k in ('searchable','withCandidate','withoutCandidate','reviewCount','priorityCount','latest')})
