import json,hashlib,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
CAPACITY=16384
def load(p):return json.loads(p.read_text(encoding='utf-8-sig'))
def save(p,d):
 s=json.dumps(d,ensure_ascii=False,separators=(',',':'))+'\n'
 if not p.exists() or p.read_text(encoding='utf-8-sig')!=s:p.write_text(s,encoding='utf-8')
def main():
 p=ROOT/'v2/relay-slots.json'
 reg=load(p) if p.exists() else {'schema':1,'next':0,'entries':{},'current':{}}
 assert reg['schema']==1 and 0<=reg['next']<=CAPACITY
 # Append-only immutable slot identity, never reassign a queued song.
 for f in sorted((ROOT/'new-songs/months').glob('*.json')):
  for s in load(f)['songs']:
   # Prefer the canonical integrated catalog candidate for TJ songs. For KY,
   # keep only explicitly confirmed source videos; never change provider IDs.
   identity=s['id']
   if not re.fullmatch(r'(TJ|KY):[0-9]{1,8}',identity):continue
   url=s.get('videoUrl','') if s.get('videoStatus')=='확인됨' else ''
   if (identity.startswith('TJ:') and s.get('catalogId')==identity) or (identity.startswith('KY:') and str(s.get('catalogId','')).startswith('TJ:') and not url):
    url=s.get('catalogVideoUrl') or url
   m=re.fullmatch(r'https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})',url)
   if not m:continue
   vid=m[1];old=reg['current'].get(identity)
   if old is not None and reg['entries'][str(old)]['videoId']==vid:continue
   i=reg['next']
   if i>=CAPACITY or str(i) in reg['entries']:raise RuntimeError('relay slots exhausted or reused')
   reg['entries'][str(i)]={'song':s['id'],'videoId':vid}
   reg['current'][s['id']]=i;reg['next']=i+1
 save(p,reg)
 # Preserve the original 8 columns plus optional artist aliases at index 8.
 # Relay slot at index 9 is only published when ID and provider agree.
 count=0
 for mode in ('number','title','artist','category','genre','artist-alias'):
  for f in (ROOT/'v2'/mode).glob('*/*.json'):
   obj=load(f);changed=False
   for r in obj['songs']:
    i=reg['current'].get('TJ:'+str(r[0]))
    if i is None:continue
    if reg['entries'][str(i)]['videoId']!=r[5]:continue
    if len(r)>9:
     if r[9]==i:continue
     if not isinstance(r[9],int):raise RuntimeError('relay field collision')
    while len(r)<10:r.append('' if len(r)==8 else -1)
    r[9]=i;changed=True;count+=1
   if changed:
    obj['revision']=hashlib.sha256(json.dumps(obj['songs'],ensure_ascii=False,separators=(',',':')).encode()).hexdigest()[:12]
    assert len(json.dumps(obj,ensure_ascii=False,separators=(',',':')).encode())+1<=98304
    save(f,obj)
 # Include the slot in live popularity data only if the video IDs agree.
 chart=ROOT/'new-songs/top100.json'
 if chart.exists():
  obj=load(chart)
  for row in obj['songs']:
   i=reg['current'].get('TJ:'+str(row['number']))
   if i is not None and reg['entries'][str(i)]['videoId']==row.get('videoId'):
    row['relaySlot']=i
    row['playbackVideoUrl']='https://www.youtube.com/watch?v='+row['videoId']
   else:row.pop('relaySlot',None)
  save(chart,obj)
 # Publish the same immutable slot on recent and archived new-song rows.
 for chart in [ROOT/'new-songs/chart.json', *sorted((ROOT/'new-songs/months').glob('*.json'))]:
  if not chart.exists():continue
  obj=load(chart)
  for row in obj['songs']:
   identity=row.get('id','')
   i=reg['current'].get(identity)
   url=row.get('videoUrl','') if row.get('videoStatus')=='확인됨' else ''
   if (identity.startswith('TJ:') and row.get('catalogId')==identity) or (identity.startswith('KY:') and str(row.get('catalogId','')).startswith('TJ:') and not url):
    url=row.get('catalogVideoUrl') or url
   m=re.fullmatch(r'https://www\.youtube\.com/watch\?v=([A-Za-z0-9_-]{11})',url)
   if i is not None and m and reg['entries'][str(i)]['song']==identity and reg['entries'][str(i)]['videoId']==m[1]:
    row['relaySlot']=i
   else:row.pop('relaySlot',None)
  save(chart,obj)
 print('relay slots',reg['next'],'row updates',count)
if __name__=='__main__':main()
