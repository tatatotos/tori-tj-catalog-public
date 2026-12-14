"""Incremental integration of the official new-song archive into the permanent catalog.
Never remove existing songs or reuse a provider number. The chart is only a view.
"""
import json,re,sys,subprocess,hashlib
from collections import defaultdict
from pathlib import Path
import tori_catalog_autosync as a
ROOT=Path(__file__).resolve().parents[1]
def read(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,o):
 s=json.dumps(o,ensure_ascii=False,separators=(',',':'))+'\n'
 if not p.exists() or p.read_text(encoding='utf-8-sig')!=s:p.write_bytes(s.encode('utf-8'))
def clean(s):return re.sub('[\ufe0f\u200b-\u200f\ufeff]','',s).strip()
def identity(title,artist):return a.key(clean(title)),a.key(clean(artist))
def video(s):
 m=re.fullmatch(r'https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})',s.get('videoUrl',''))
 return m[1] if m and s.get('videoStatus')=='확인됨' else ''
def category(s):
 # Script-based provisional category for new numbers, not provider metadata.
 t=clean(s['title'])+' '+clean(s['artist'])
 if re.search(r'[\u3040-\u30ff]',t):return '일본곡'
 if re.search(r'[\uac00-\ud7a3]',t):return '가요'
 return '팝송'
def main():
 _,master=a.gather(ROOT)
 records={}
 for p in sorted((ROOT/'new-songs/months').glob('*.json')):
  for s in read(p)['songs']:records[s['id']]=s
 p=ROOT/'v2/provider-numbers.json'
 side=read(p) if p.exists() else dict(schema=1,aliases={},kyOnly=[],review=[])
 ix=defaultdict(list)
 for n,r in master.items():ix[identity(r[1],r[2])].append(n)
 approved=ROOT/'incoming/approved_songs.json'
 original=read(approved)
 pending={}
 review={x['kyNumber']:x for x in side.get('review',[])}
 conflicts=[]
 for s in records.values():
  if s['provider']!='TJ':continue
  n=s['number'];ident=identity(s['title'],s['artist']);v=video(s)
  if n in master:
   if identity(master[n][1],master[n][2])!=ident:conflicts.append(s['id']);continue
   if not v or master[n][5]:continue
   cat=master[n][4]
  else:cat=category(s)
  pending[n]=dict(number=n,title=clean(s['title']),artist=clean(s['artist']),category=cat,videoId=v)
 # Preserve unrelated manual entries; previously processed entries need not consume the limit.
 for s in original['songs']:
  n=s['number']
  if n not in pending and (n not in master or (s.get('videoId') and not master[n][5])):pending[n]=s
 if len(pending)>250:raise RuntimeError('approval queue >250; batch required, no silent truncation')
 save(approved,dict(schema=1,songs=list(pending.values())))
 subprocess.run([sys.executable,str(ROOT/'tools/tori_catalog_autosync.py'),'--apply','--no-rss'],check=True)
 _,master=a.gather(ROOT)
 ix=defaultdict(list)
 for n,r in master.items():ix[identity(r[1],r[2])].append(n)
 # Add canonical TJ rows into both existing category and genre browse shards.
 for mode in ('category','genre'):
  groups=defaultdict(list);present=set()
  for f in (ROOT/'v2'/mode).glob('*/*.json'):
   o=read(f);groups[o['key']].append((f,o));present.update(str(r[0]) for r in o['songs'])
  for n,row in master.items():
   if n in present:continue
   k=row[6] if mode=='category' else {'KOR':'g12','ENG':'g13','JPN':'g14','ETC':'g99'}[row[6]]
   fit=[(f,o) for f,o in groups[k] if a.accept(o,row)]
   if not fit:raise RuntimeError('no baked browse shard capacity for '+n)
   f,o=max(fit,key=lambda z:int(z[0].stem));o['songs'].append(row)
   o['revision']=hashlib.sha256(a.packed(o['songs']).encode()).hexdigest()[:12];save(f,o);present.add(n)
 # Only exact title+artist matches become confirmed aliases. Preserve reviewed candidates.
 only={x['kyNumber']:x for x in side.get('kyOnly',[])}
 for s in records.values():
  if s['provider']!='KY':continue
  n=s['number'];ids=ix[identity(s['title'],s['artist'])];v=video(s)
  if len(ids)==1:
   old=side['aliases'].get(n)
   if old and old!=ids[0]:conflicts.append(s['id']);continue
   side['aliases'][n]=ids[0];only.pop(n,None);review.pop(n,None)
  elif n in side['aliases'] or n in review:continue
  elif len(ids)>1:
   review[n]=dict(kyNumber=n,tjNumber=ids[0],title=clean(s['title']),artist=clean(s['artist']),reason='ambiguous TJ identity')
  else:
   old=only.get(n,{})
   if old and identity(old['title'],old['artist'])!=identity(s['title'],s['artist']):conflicts.append(s['id']);continue
   only[n]=dict(kyNumber=n,title=clean(s['title']),artist=clean(s['artist']),videoId=v or old.get('videoId',''),category=a.CATEGORIES[category(s)])
 side['kyOnly']=list(only.values());side['review']=list(review.values())
 if records:side['sourceDate']=max(s['addedDate'] for s in records.values())
 save(p,side)
 # Chart and archive are projections: retain source evidence, expose canonical links separately.
 paths=[ROOT/'new-songs/chart.json']+sorted((ROOT/'new-songs/months').glob('*.json'))
 for f in paths:
  obj=read(f)
  for song in obj['songs']:
   n=song['number'];provider=song['provider']
   tj=n if provider=='TJ' else side['aliases'].get(n)
   row=master.get(tj) if tj else None
   ky=only.get(n) if provider=='KY' else None
   vid=row[5] if row else ky.get('videoId','') if ky else ''
   song['catalogId']='TJ:'+tj if row else 'KY:'+n if ky else ''
   song['catalogVideoUrl']='https://www.youtube.com/watch?v='+vid if vid else ''
   song['catalogVideoStatus']='후보 확보' if vid else '미확보'
  save(f,obj)
 # Report unresolved new songs explicitly. No notification should claim they were added.
 missing=[s['id'] for s in records.values() if s['provider']=='TJ' and s['number'] not in master]
 save(ROOT/'v2/new-song-integration-status.json',dict(schema=1,archiveRecords=len(records),tjCount=len(master),kyOnly=len(only),kyAliases=len(side['aliases']),review=len(review),pending=missing,conflicts=conflicts))
 print('INTEGRATION',len(master),len(only),len(side['aliases']),len(review),'pending',missing,'conflicts',conflicts)
 if missing or conflicts:raise RuntimeError('unresolved catalog integration; deployment halted')
if __name__=='__main__':main()
