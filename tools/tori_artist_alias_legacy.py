import argparse,collections,hashlib,json,re
from pathlib import Path
import tori_catalog_autosync as sync
import tori_artist_alias_index as alias
# Legacy VRChat clients read only the artist field and existing artist URLs.
# Keep number, title, video, category and all canonical number/title shards unchanged.
PRIORITY=['izna','이즈나','k.will','kwill','케이윌','iu','아이유','bts','방탄소년단']
def clean(v):return alias.clean(v)
def main(root,apply):
    # Single-digit number routes contain the canonical catalogue, including new songs.
    master={}
    for digit in '0123456789':
        for p in (root/'v2/number'/digit).glob('*.json'):
            for r in json.loads(p.read_text(encoding='utf8'))['songs']:
                master[str(r[0])]=r[:8]
    info=json.loads((root/'v2/info.json').read_text(encoding='utf8'))
    assert len(master)==info['songs'],(len(master),info['songs'])
    pages={}
    for mode in ('artist',):
        for p in (root/'v2'/mode).glob('*/*.json'):
            pages[p]=json.loads(p.read_text(encoding='utf8'))
    assert len(master)>70000
    by=collections.defaultdict(list)
    for p,o in pages.items():
        if o['mode']=='artist':by[o['key']].append((p,o))
    for v in by.values():v.sort(key=lambda z:int(z[0].stem))
    # Do not infer equivalence between featured artists, collaborations, or group affiliations.
    curated={}
    for line in alias.CURATED.splitlines():
        names=line.split('|')
        forms={x for name in names for x in (clean(name),alias.key(name)) if x}
        for name in names:curated.setdefault(alias.key(name),set()).update(forms)
    groups=collections.defaultdict(dict)
    priority=set(PRIORITY)
    for n,row in master.items():
        if row[6]!='KOR' and alias.key(alias.base_artist(row[2])) not in curated:continue
        artist=row[2]; primary=alias.base_artist(artist)
        terms={alias.key(artist),alias.key(primary)}
        # A name visibly included in its own catalog credit is searchable on this row,
        # but is not evidence that every other song by that name is the same artist.
        for component in re.split(r'[,，;/＆&]+',primary):
            component=component.strip()
            if not component:continue
            main_name=re.sub(r'\([^()]*\)','',component).strip()
            if main_name:
                terms.update((clean(main_name),alias.key(main_name)))
                terms.update(curated.get(alias.key(main_name),()))
            for label in re.findall(r'\(([^()]*)\)',component):
                label=label.strip()
                if label and not re.search(r'(?i)feat|prod|with|ost|ver|live|remix|solo',label):
                    terms.update((clean(label),alias.key(label)))
        # Full exact aliases cover stylized names with embedded punctuation and &.
        terms.update(curated.get(alias.key(primary),()))
        terms={t for t in terms if t and len(t)<=140}
        for t in terms:
            for b in alias.routes(t):
                groups[b].setdefault(n,set()).add(t)
            if t=='아이유':groups['i-5'].setdefault(n,set()).add(t)
    counts=collections.Counter()
    skipped=collections.defaultdict(set)
    output={}
    for b,pairs in by.items():
        route=groups.get(b,{})
        if not route:continue
        original=set()
        for p,o in pairs:
            for r in o['songs']:original.add(str(r[0]))
        def row_for(n,old=None):
            r=list(master[n] if old is None else old)
            # Restore the canonical credited name before adding search-only labels.
            name=master[n][2]; base=clean(name)
            terms=sorted(route.get(n,set()),key=lambda t:(0 if t in priority else 1,len(t),t))
            extra=[]
            for t in terms:
                if t not in base and not any(t in x for x in extra):extra.append(t)
            r[2]=name+(' ('+' / '.join(extra)+')' if extra else '')
            return r
        staged=[]
        for p,o in pairs:
            # Existing rows cannot be removed. Maintain current order and all other fields.
            rows=[row_for(str(r[0]),r) if str(r[0]) in route and str(r[0]) in master else list(r) for r in o['songs']]
            obj=dict(o,songs=rows,revision='0'*12)
            if len(rows)>500 or len(sync.packed(obj).encode('utf8'))+1>98304:
                rows=[list(r) for r in o['songs']]
                counts['metadata_capacity_fallback']+=1
            size=len(sync.packed(dict(o,songs=rows,revision='0'*12)).encode('utf8'))+1
            staged.append([p,o,rows,size])
        pending=sorted((n for n in route if n not in original),key=lambda n:(0 if route[n]&priority else 1,-len(route[n]),int(n)))
        # Leave capacity for future new songs where possible; priority requests may use the last slots.
        for n in pending:
            r=row_for(n);cost=len(sync.packed(r).encode('utf8'))+1
            spare=sum(500-len(z[2]) for z in staged)
            target=next((z for z in reversed(staged) if len(z[2])<500 and z[3]+cost<=98304),None) if (route[n]&priority or spare>8) else None
            if target is None:
                skipped[b].add(n);continue
            target[2].append(r);target[3]+=cost;counts['added_index_rows']+=1
        for p,o,rows,size in staged:
            assert len(rows)<=500 and size<=98304
            for r in rows:
                n=str(r[0])
                if n in master:
                    assert r[1]==master[n][1] and r[4]==master[n][4],(n,r,master[n])
            if rows!=o['songs']:
                obj=dict(o,songs=rows,revision=hashlib.sha256(sync.packed(rows).encode('utf8')).hexdigest()[:12])
                output[p]=obj
        counts['existing_routes']+=1
    for b,route in groups.items():
        if b not in by:skipped[b].update(route)
    tests={}
    for q in PRIORITY:
        b='i-5' if q=='아이유' else sync.bucket(clean(q)); got=set()
        for p,o in by.get(b,[]):
            for r in output.get(p,o)['songs']:
                if clean(q) in clean(r[2]):got.add(r[0])
        expected={n for n,t in groups.get(b,{}).items() if clean(q) in t}
        tests[q]={'count':len(got),'expectedAliasSongs':len(expected),'missingAliasSongs':len(expected-got),'contains71670':'71670' in got}
    assert all(tests[q]['contains71670'] for q in ['izna','이즈나']),tests
    assert all(tests[q]['count']>0 for q in ['izna','이즈나','k.will','kwill','케이윌']),tests
    assert not any('kwill' in clean(r[2]) for p,o in by.get('k-7',[]) for r in output.get(p,o)['songs'] if alias.key(master[r[0]][2])=='exo')
    report={'schema':1,'legacyClientCompatible':True,'newUrlPaths':0,'changedFiles':len(output),'addedIndexRows':counts['added_index_rows'],'unplacedRoutes':sum(map(len,skipped.values())),'unplacedUniqueSongs':len(set().union(*skipped.values())) if skipped else 0,'tests':tests}
    print(json.dumps(report,ensure_ascii=True),flush=True)
    if apply:
        for p,o in output.items():sync.write_json(p,o,True,[])
        sync.write_json(root/'v2/artist-alias-legacy-status.json',report,True,[])
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);ap.add_argument('--apply',action='store_true');a=ap.parse_args();main(a.root,a.apply)
