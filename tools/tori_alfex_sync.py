"""Additive, authorized Alfex public catalog synchronization. No video is inferred."""
import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import re
import tori_catalog_autosync as a

CAT = {'KOR': ('가요','g12'), 'ENG': ('팝송','g13'), 'JPN': ('일본곡','g14'), 'ETC': ('기타','g99')}
def clean(s):
    return re.sub('[\u200b-\u200f\ufeff]', '', str(s or '')).strip()
def number(s):
    s = str(s)
    if not re.fullmatch(r'[0-9]{1,8}', s) or int(s) < 1: raise ValueError('Invalid number: '+s)
    return str(int(s))
def read(p): return json.loads(p.read_text(encoding='utf-8'))
def stats(m):
    return dict(songs=len(m), videoCandidates=sum(bool(r[5]) for r in m.values()),
        missingVideo=sum(not r[5] for r in m.values()), verified=sum(r[7]=='NUMBER_TITLE_ARTIST_VERIFIED' for r in m.values()))
def sync(root, source, revision, apply):
    src=read(source)
    assert len(src['songs'])>=70000, 'Unexpectedly small upstream source'
    pages, master = a.gather(root)
    old={n:list(row) for n,row in master.items()}
    assert len({number(n) for n in old})==len(old), 'Existing number collision'
    existing={number(n):n for n in old}
    upstream={}; duplicates=0
    for row in src['songs']:
        n=number(row['no'])
        if n in upstream:
            duplicates+=1
            if row != upstream[n]: raise ValueError('Conflicting upstream duplicate '+n)
        else: upstream[n]=row
    conflicts=[]; additions=[]; metadata=defaultdict(dict)
    for n,x in upstream.items():
        title,artist=clean(x.get('title')),clean(x.get('artist'))
        if not title: raise ValueError('Missing title '+n)
        if n in existing:
            r=old[existing[n]]
            if (a.key(r[1]),a.artist_key(r[2]))!=(a.key(title),a.artist_key(artist)):
                conflicts.append(n)
        else:
            nation=x.get('nation') or 'ETC'
            if nation not in CAT: raise ValueError('Unknown upstream nation '+str(nation))
            additions.append([n,title,artist or '미상',False,CAT[nation][0],'',nation,'ALFEX_METADATA_ONLY'])
        metadata[n[:2]][n]=x
    # Preserve all existing rows, original page indices, and exact existing video IDs.
    for mode in ('category','genre'):
        for p in (root/'v2'/mode).glob('*/*.json'):
            pages[p]=read(p)
    groups=defaultdict(list)
    for p,o in pages.items():
        groups[(o['mode'],o['key'])].append((p,o))
    manifest=read(root/'v2/manifest.json')
    changed=set()
    for row in additions:
        n=row[0]
        for mode,route in a.routes(row)+[('category',row[6]),('genre',CAT[row[6]][1])]:
            group=groups[(mode,route)]
            group.sort(key=lambda v:int(v[0].stem))
            # Append only; never reorder or rewrite existing row content.
            target=next(((p,o) for p,o in reversed(group) if a.accept(o,row)),None)
            if target is None:
                i=len(group)
                assert [int(p.stem) for p,o in group]==list(range(i)), (mode,route)
                p=root/'v2'/mode/route/(str(i)+'.json')
                o=dict(schema=2,provider='TJ',mode=mode,key=route,page=i,pages=i+1,songs=[])
                assert a.accept(o,row), n
                group.append((p,o))
                for p2,o2 in group:
                    o2['pages']=len(group);changed.add(p2)
                target=(p,o)
            p,o=target;o['songs'].append(row);changed.add(p)
            manifest['nonEmptyBuckets'][mode+'/'+route]=len(group)
        master[n]=row
    new_paths=sum(not p.exists() for p in changed)
    modified=[]
    for group in groups.values():
        for p,o in group:
            if p in changed:
                o['revision']=hashlib.sha256(a.packed(o['songs']).encode()).hexdigest()[:12]
                assert len(o['songs'])<=500 and len(a.packed(o).encode())+1<=98304, str(p)
                a.write_json(p,o,apply,modified)
    assert all(master[n]==r for n,r in old.items()), 'Existing row changed'
    a.write_json(root/'v2/manifest.json',manifest,apply,modified)
    # Original descriptive metadata (including date, credits and alternate spellings)
    # is separate from the legacy 8-column playback schema.
    for prefix, rows in metadata.items():
        a.write_json(root/'v2/upstream-meta'/(prefix+'.json'),rows,apply,modified)
    info=read(root/'v2/info.json')
    info['songs']=len(master)
    info['files']=sum(len(g) for k,g in groups.items() if k[0]!='artist-alias')
    info['actualLargestFileRows']=max(len(o['songs']) for g in groups.values() for _,o in g)
    info['actualLargestFileBytes']=max(len(a.packed(o).encode())+1 for g in groups.values() for _,o in g)
    a.write_json(root/'v2/info.json',info,apply,modified)
    status=read(root/'status.json')
    status.update(songs=len(master),categories=dict(Counter(r[4] for r in master.values())),links=dict(Counter(r[7] for r in master.values())),networkV2=info,verifiedDirectLinks=stats(master)['verified'])
    a.write_json(root/'status.json',status,apply,modified)
    report=dict(schema=1,source='Alfex4936/tj-media-karaoke-api',sourceRevision=revision,sourceUpdated=src['updated'],
        upstreamRows=len(src['songs']),upstreamUnique=len(upstream),upstreamDuplicates=duplicates,overlap=len(upstream.keys()&existing.keys()),
        existingOnly=len(existing.keys()-upstream.keys()),identityConflictsPreserved=len(conflicts),identityConflictNumbers=conflicts,
        before=stats(old),after=stats(master),newSongs=len(additions),newCategories=dict(Counter(r[4] for r in additions)),
        videoIdsProvided=0,sourceFields=src['fields'],songsWithReleaseDate=sum(bool(x.get('date')) for x in upstream.values()),popularityChartProvided=False, recent30Days=sum(isinstance(x.get('date'),str) and (date.fromisoformat(src['updated'])-timedelta(days=30)).isoformat() <= x['date'] <= src['updated'] for x in upstream.values()),
        existingRowsPreserved=len(old),existingVideoIdsPreserved=stats(old)['videoCandidates'],newPagePaths=new_paths)
    report_path=root/'v2/alfex-sync-status.json'
    if report_path.exists() and not additions and read(report_path).get('sourceRevision')==revision:
        report=read(report_path)
    a.write_json(report_path,report,apply,modified)
    if apply:
        _,actual=a.gather(root)
        assert actual==master, 'Published number rows differ from validated master'
        for mode in ('category','genre'):
            found={str(r[0]) for p in (root/'v2'/mode).glob('*/*.json') for r in read(p)['songs']}
            assert set(master)<=found, ('Browse coverage',mode,len(set(master)-found))
    print(json.dumps({k:v for k,v in report.items() if k!='identityConflictNumbers'},ensure_ascii=False,indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('--revision',required=True);p.add_argument('--apply',action='store_true');p.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);o=p.parse_args()
    sync(o.root,o.source,o.revision,o.apply)
