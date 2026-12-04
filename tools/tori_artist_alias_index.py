import argparse,collections,hashlib,json,re,unicodedata
from pathlib import Path
import tori_catalog_autosync as sync
# Source: catalog bilingual artist spellings + curated common Korean/English aliases.
CURATED = """izna|이즈나
K.Will|케이윌|Kwill|K Will
IU|아이유
BTS|방탄소년단|Bangtan Boys
BLACKPINK|블랙핑크
SEVENTEEN|세븐틴
NewJeans|뉴진스
LE SSERAFIM|르세라핌
IVE|아이브
Stray Kids|스트레이 키즈|스키즈
aespa|에스파
TWICE|트와이스
ENHYPEN|엔하이픈
TOMORROW X TOGETHER|투모로우바이투게더|TXT|투바투
RIIZE|라이즈
BABYMONSTER|베이비몬스터
EXO|엑소
BIGBANG|빅뱅
Red Velvet|레드벨벳
PSY|싸이
BoA|보아
SUPER JUNIOR|슈퍼주니어
SHINee|샤이니
ITZY|있지
GOT7|갓세븐
NCT|엔시티
NCT DREAM|엔시티 드림
NCT 127|엔시티 127
NCT WISH|엔시티 위시
TVXQ|동방신기
G-DRAGON|지드래곤|GD
i-dle|(G)I-DLE|여자아이들|아이들
ATEEZ|에이티즈
MONSTA X|몬스타엑스
Ailee|에일리
T-ARA|티아라
EXID|이엑스아이디
2NE1|투애니원
2PM|투피엠
2AM|투에이엠
DAY6|데이식스
MC THE MAX|엠씨더맥스|엠씨 더 맥스|M.C the MAX
FT Island|FTISLAND|에프티아일랜드
CNBLUE|씨엔블루
10CM|십센치|10센치
SG워너비|SG Wannabe|에스지워너비
BOL4|볼빨간사춘기
MAMAMOO|마마무
APINK|에이핑크
BTOB|비투비
VIXX|빅스
INFINITE|인피니트
BEAST|비스트
HIGHLIGHT|하이라이트
WINNER|위너
iKON|아이콘
AKMU|악뮤|악동뮤지션
GFRIEND|여자친구
OH MY GIRL|오마이걸
WJSN|우주소녀
LOVELYZ|러블리즈
DREAMCATCHER|드림캐쳐|드림캐처
STAYC|스테이씨
Kep1er|케플러
NMIXX|엔믹스
ILLIT|아일릿
KISS OF LIFE|키스오브라이프|키오프
ZEROBASEONE|제로베이스원|제베원|ZB1
BOYNEXTDOOR|보이넥스트도어
TWS|투어스
PLAVE|플레이브
Hearts2Hearts|하츠투하츠
KiiiKiii|키키
MEOVV|미야오
ALLDAY PROJECT|올데이 프로젝트
CORTIS|코르티스
KATSEYE|캣츠아이
P1Harmony|피원하모니
ONEUS|원어스
ONEWE|원위
The Rose|더로즈
N.Flying|엔플라잉
Xdinary Heroes|엑스디너리 히어로즈
LUCY|루시
QWER|큐더블유이알
H.O.T.|에이치오티
S.E.S.|에스이에스
Fin.K.L|핑클
Shinhwa|신화
g.o.d|god|지오디
젝스키스|SECHSKIES
BUZZ|버즈
NELL|넬
YB|윤도현밴드
Jaurim|자우림
Epik High|에픽하이
Dynamic Duo|다이나믹듀오
Leessang|리쌍
Clazziquai|클래지콰이
Brown Eyed Girls|브라운아이드걸스
Davichi|다비치
SeeYa|씨야
Gummy|거미
LYn|린
Younha|윤하
Taeyeon|태연
Heize|헤이즈
Crush|크러쉬
DEAN|딘
ZICO|지코
BIBI|비비
SUNMI|선미
CHUNG HA|청하
HYOLYN|효린
Paul Kim|폴킴
Sam Kim|샘김
Eric Nam|에릭남
Roy Kim|로이킴
John Park|존박
Lee Hi|이하이
JAY PARK|박재범
Jessi|제시
CL|씨엘
Rain|비
Gaho|가호
Gavy NJ|가비앤제이
Monday Kiz|먼데이키즈
Noel|노을
Urban Zakapa|어반자카파
Standing Egg|스탠딩에그
J Rabbit|제이레빗
MeloMance|멜로망스
JANNABI|잔나비
HYUKOH|혁오
SURL|설
Nerd Connection|너드커넥션
Car, the garden|카더가든
The Black Skirts|검정치마
Wave to Earth|웨이브투어스
Jung Seung Hwan|정승환
Jung Kook|정국
j-hope|제이홉
JENNIE|제니
ROSÉ|로제|Rose
LISA|리사
JISOO|지수
D.O.|디오
Baekhyun|백현
Chanyeol|찬열
KAI|카이
SUHO|수호
NAYEON|나연
JIHYO|지효
SUGA|슈가|Agust D|어거스트 디
RM|알엠
T.O.P|탑
FIFTY FIFTY|피프티피프티
fromis_9|프로미스나인
IZ*ONE|아이즈원
I.O.I|아이오아이
Wanna One|워너원
B.A.P|비에이피
Block B|블락비
Teen Top|틴탑
U-KISS|유키스
B1A4|비원에이포
Girls' Generation|소녀시대|SNSD
f(x)|에프엑스
KARA|카라
Wonder Girls|원더걸스
miss A|미쓰에이
SISTAR|씨스타
4Minute|포미닛
After School|애프터스쿨
Orange Caramel|오렌지캬라멜
Rainbow|레인보우
Secret|시크릿
Dalshabet|달샤벳
Crayon Pop|크레용팝
AOA|에이오에이
HELLOVENUS|헬로비너스
LABOUM|라붐
April|에이프릴
CLC|씨엘씨
Weki Meki|위키미키
EVERGLOW|에버글로우
Rocket Punch|로켓펀치
Cherry Bullet|체리블렛
Purple Kiss|퍼플키스
Billlie|빌리
VIVIZ|비비지
tripleS|트리플에스
H1-KEY|하이키
LIGHTSUM|라잇썸
MOMOLAND|모모랜드
Pentagon|펜타곤
SF9|에스에프나인
THE BOYZ|더보이즈
TREASURE|트레저
CRAVITY|크래비티
AB6IX|에이비식스
CIX|씨아이엑스
ONF|온앤오프
ASTRO|아스트로
Golden Child|골든차일드
VERIVERY|베리베리
TEMPEST|템페스트
xikers|싸이커스
&TEAM|앤팀
Lee Mujin|이무진
Lee Seung Gi|이승기
Lee Seung Chul|이승철
Kim Bum Soo|김범수
Park Hyo Shin|박효신
Sung Si Kyung|성시경
Lim Young Woong|임영웅
Lee Chan Won|이찬원
Young Tak|영탁
Jang Min Ho|장민호
Lee Juck|이적
Kim Dong Ryul|김동률
Jung Joon Il|정준일
Kim Na Young|김나영
Baek Ji Young|백지영
Ben|벤
Jang Beom June|장범준
Busker Busker|버스커버스커"""
def key(v):
    return ''.join(c for c in unicodedata.normalize('NFKC',str(v).casefold()) if c.isalnum())
def clean(v):
    return ''.join(c for c in str(v).strip().lower() if not c.isspace())
def base_artist(v):
    return re.sub(r'\s*\((?:feat\.?|ft\.?|featuring|prod\.?|produced by|with)\s*[^()]*\)\s*','',str(v),flags=re.I).strip()
def hangul(v):return bool(re.search(r'[가-힣]',v))
def latin(v):return bool(re.search(r'[A-Za-z]',v))
def bilingual(v):
    m=re.fullmatch(r'([^()]+)\(([^()]+)\)',base_artist(v))
    if not m:return []
    a,b=(s.strip() for s in m.groups())
    if not (hangul(a) and not hangul(b) and latin(b) or hangul(b) and not hangul(a) and latin(a)):return []
    if re.search(r'(?i)\b(?:feat|prod|with|ost|ver|live|remix|solo|of)\b|[0-9]{4,}|[/:;&]',b):return []
    if len(a)>45 or len(b)>45:return []
    return [a,b]
def forms(v):
    return {x for x in (clean(v),key(v)) if x}
def routes(v):
    return {sync.bucket(v[:i]) for i in range(1,min(len(v),2)+1)}
def main(root,apply):
    pages,master=sync.gather(root)
    groups={}
    for line in CURATED.splitlines():
        members=line.split('|')
        variants=set().union(*(forms(x) for x in members))
        for x in variants:groups.setdefault(key(x),set()).update(variants)
    inferred=0
    for r in master.values():
        if r[6]!='KOR':continue
        names=bilingual(r[2])
        if not names:continue
        inferred+=1
        variants=set().union(*(forms(x) for x in names))
        for x in variants:groups.setdefault(key(x),set()).update(variants)
    artist_pages=collections.defaultdict(list)
    for p,obj in pages.items():
        if obj['mode']=='artist':artist_pages[obj['key']].append((p,obj))
    for pairs in artist_pages.values():pairs.sort(key=lambda x:int(x[0].stem))
    existing={b:{str(r[0]) for _,obj in pairs for r in obj['songs']} for b,pairs in artist_pages.items()}
    aliases={}
    artist_count=set()
    for n,r in master.items():
        a=base_artist(r[2]); v=forms(a)|forms(r[2])
        if r[6]!='KOR' and not any(key(x) in groups for x in v):continue
        for b in bilingual(a):v|=forms(b)
        for item in list(v):v|=groups.get(key(item),set())
        # The original spelling is searched by the existing logic; aliases add punctuation-free and bilingual keys.
        v.discard('')
        if not v:continue
        aliases[n]='|'.join(sorted(v))
        artist_count.add(r[2])
    # Independent alias shards preserve existing canonical routes and their page capacity.
    # Only rows with an actual alternate search spelling need the extra index.
    groups_by_route=collections.defaultdict(list)
    indexed=set()
    for n,alias in aliases.items():
        raw=clean(master[n][2])
        variants={key(x) for x in alias.split('|') if x}
        variants.discard('')
        if variants=={raw}:continue
        indexed.add(n)
        searchable='|'.join(sorted(variants))
        row=master[n]+[searchable]
        for b in set().union(*(routes(x) for x in variants)):
            groups_by_route[b].append(row)
    manifest=json.loads((root/'v2/manifest.json').read_text(encoding='utf8'))
    m=manifest['nonEmptyBuckets']
    for k in list(m):
        if k.startswith('artist-alias/'):del m[k]
    generated=set(); modified=[]; records={}
    for b,rows in sorted(groups_by_route.items()):
        rows.sort(key=lambda r:int(r[0]))
        batches=[]; current=[]; byte_count=0
        for r in rows:
            cost=len(sync.packed(r).encode('utf8'))+1
            if current and (len(current)>=500 or byte_count+cost>97000):
                batches.append(current);current=[];byte_count=0
            current.append(r);byte_count+=cost
        if current:batches.append(current)
        m['artist-alias/'+b]=len(batches)
        records[b]=rows
        for i,batch in enumerate(batches):
            obj={'schema':2,'provider':'TJ','mode':'artist-alias','key':b,'page':i,'pages':len(batches),'revision':hashlib.sha256(sync.packed(batch).encode('utf8')).hexdigest()[:12],'songs':batch}
            assert len(batch)<=500 and len(sync.packed(obj).encode('utf8'))+1<=98304
            p=root/'v2/artist-alias'/b/(str(i)+'.json')
            generated.add(p);sync.write_json(p,obj,apply,modified)
    # Never delete an existing baked alias URL. Preserve obsolete paths as empty shards.
    # In normal incremental use the corpus only grows.
    for p in (root/'v2/artist-alias').glob('*/*.json'):
        if p not in generated:
            old=json.loads(p.read_text(encoding='utf8'))
            b=old['key']; i=old['page']
            if b not in records or i>=m.get('artist-alias/'+b,0):
                # Avoid silently dropping paths from a previously deployed manifest.
                raise ValueError('Alias route shrink requires explicit migration: '+str(p))
    tests={}
    for q in ['izna','이즈나','kwill','k.will','케이윌','아이유','iu','bts','방탄소년단']:
        compact=key(q); result=set()
        for r in records.get(sync.bucket(compact),[]):
            if compact in r[8].split('|'):result.add(r[0])
        # Also include raw canonical exact spellings.
        for _,obj in artist_pages.get(sync.bucket(clean(q)),[]):
            for r in obj['songs']:
                if key(base_artist(r[2]))==compact:result.add(r[0])
        tests[q]={'count':len(result),'contains71670':'71670' in result}
    assert tests['이즈나']['contains71670'] and tests['izna']['contains71670'],tests
    assert tests['kwill']['count']==tests['케이윌']['count']==tests['k.will']['count'] and tests['kwill']['count']>0,tests
    assert min(tests['아이유']['count'],tests['iu']['count'])>=147,tests
    sync.write_json(root/'v2/manifest.json',manifest,apply,modified)
    info=json.loads((root/'v2/info.json').read_text(encoding='utf8'))
    info['artistAliasFiles']=len(generated)
    info['artistAliasIndexedSongs']=len(indexed)
    sync.write_json(root/'v2/info.json',info,apply,modified)
    report={'schema':1,'koreanSongs':sum(r[6]=='KOR' for r in master.values()),'mappedSongsAllLanguages':len(aliases),'artistSpellings':len(artist_count),'bilingualRows':inferred,'curatedGroups':len(CURATED.splitlines()),'aliasIndexedSongs':len(indexed),'aliasIndexRows':sum(map(len,records.values())),'aliasFiles':len(generated),'skippedRoutes':0,'tests':tests,'filesChanged':len(modified)}
    if apply:sync.write_json(root/'v2/artist-alias-status.json',report,True,[])
    print(json.dumps(report,ensure_ascii=True),flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--root',type=Path,default=Path(__file__).resolve().parents[1]);ap.add_argument('--apply',action='store_true');a=ap.parse_args();main(a.root,a.apply)
