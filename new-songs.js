/* TORI web songbook. This file never submits reservations to VRChat. */
(()=>{
'use strict';
const by=id=>document.getElementById(id), el=(tag,text,cls)=>{const x=document.createElement(tag); if(text!==undefined)x.textContent=text;if(cls)x.className=cls;return x};
const dates=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}), formatTime=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',dateStyle:'medium',timeStyle:'short'});
const dateLabel=s=>{const d=new Date(s);return Number.isNaN(d.getTime())?'시각 미확인':formatTime.format(d)};
const keys={favorites:'tk-web-favorites-v1',queue:'tk-web-queue-v1'};
const load=k=>{try{const v=JSON.parse(localStorage.getItem(keys[k])||'[]');return Array.isArray(v)?v.filter(x=>x&&typeof x==='object'&&typeof x.title==='string'):[]}catch{return []}};
const state={favorites:load('favorites'),queue:load('queue'),kyLatest:[],kyOfficialLatest:[],top:null,genre:'all',topCache:new Map(),topRun:0,news:null,archive:null,mode:'recent',page:0,active:'search',newsRun:0};
const tabs=['search','favorites','queue','top','news'], hashes={search:'#search',favorites:'#favorites',queue:'#queue',top:'#top100',news:'#new-songs'};
const id=r=>r.id||r.provider+':'+r.number;
const say=s=>by('chart-message').textContent=s;
const video=r=>{
 let v=r.videoId;
 if(!/^[a-zA-Z0-9_-]{11}$/.test(String(v||'')))for(const source of [r.catalogVideoUrl,r.videoStatus==='확인됨'?r.videoUrl:null]){
  try {const u=new URL(source);if(u.protocol==='https:'&&['youtube.com','www.youtube.com'].includes(u.hostname)&&u.pathname==='/watch'){const x=u.searchParams.get('v');if(/^[a-zA-Z0-9_-]{11}$/.test(x||'')){v=x;break}}}catch{}
 }
 return /^[a-zA-Z0-9_-]{11}$/.test(String(v||''))?'https://www.youtube.com/watch?v='+v:null;
};
const link=(label,url)=>{const a=el('a',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a};
const button=(label,action,cls)=>{const b=el('button',label,cls);b.type='button';b.onclick=action;return b};
async function read(url){const r=await fetch(url,{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);return r.json()}
function select(r){by('tk-selected').textContent=r.title;by('tk-selected-meta').textContent=r.provider+' '+r.number+' · '+r.artist;const a=by('tk-video'),v=video(r);a.hidden=!v;if(v)a.href=v;else a.removeAttribute('href')}
function set(k,rows){try{localStorage.setItem(keys[k],JSON.stringify(rows));state[k]=rows;return true}catch{say('브라우저 저장을 사용할 수 없어 목록에 반영하지 못했습니다.');return false}}
function sync(){
 by('tk-queue-count').textContent='KY 웹 예약 '+state.queue.filter(r=>r.provider==='KY').length+'곡';
 for(const b of document.querySelectorAll('[data-tk-star]')){const on=state.favorites.some(r=>id(r)===b.dataset.tkStar);b.textContent=on?'★':'☆';b.setAttribute('aria-pressed',String(on))}
 for(const b of document.querySelectorAll('[data-tk-queue]')){const on=state.queue.some(r=>id(r)===b.dataset.tkQueue);b.textContent=on?'담김':'웹 예약';b.disabled=on}
}
function actions(r,localMode='default'){
 const g=el('div',undefined,'tk-actions'),v=video(r);
 if(v)g.append(link(r.videoStatus==='기존 후보 · 표기 확인 중'?'기존 후보':'영상',v));
 if(localMode==='read')return g;
 const ident=id(r),f=button('☆',()=>{
  const on=state.favorites.some(x=>id(x)===ident);
  if(!set('favorites',on?state.favorites.filter(x=>id(x)!==ident):[...state.favorites,{...r,id:ident}]))return;
  say(on?'즐겨찾기에서 뺐습니다.':'즐겨찾기에 담았습니다.');select(r);
  if(state.active==='favorites')renderSaved('favorites');sync();
 },'tk-star');
 f.dataset.tkStar=ident;f.setAttribute('aria-label',r.title+' 즐겨찾기');f.setAttribute('aria-pressed',String(state.favorites.some(x=>id(x)===ident)));if(f.getAttribute('aria-pressed')==='true')f.textContent='★';g.append(f);
 if(localMode==='queue'){
  const rm=button('삭제',()=>{if(set('queue',state.queue.filter(x=>id(x)!==ident))){renderSaved('queue');sync();say('웹 예약 목록에서 뺐습니다.')}},'tk-remove');rm.setAttribute('aria-label',r.title+' 웹 예약 삭제');g.append(rm);
 }else if(v){
  const q=button('웹 예약',()=>{if(state.queue.some(x=>id(x)===ident))return;if(set('queue',[...state.queue,{...r,id:ident}])){select(r);sync();say('이 브라우저의 웹 예약 목록에 담았습니다. VRChat에는 전송되지 않습니다.')}},'tk-queue');
  q.dataset.tkQueue=ident;if(r.videoStatus==='기존 후보 · 표기 확인 중')q.title='기존 제공 자료의 영상 후보입니다. 공식 곡 정보 대조 및 VRChat 재생은 아직 확인되지 않았습니다.';q.setAttribute('aria-label',r.title+' 웹 예약');q.disabled=state.queue.some(x=>id(x)===ident);if(q.disabled)q.textContent='담김';g.append(q);
 }else{
  const review=r.videoStatus==='표기 대조 필요';const unavailable=el('span',review?'곡 정보 확인 중':'연결 확인 중','tk-number');unavailable.title=review?'기존 후보는 있지만 공식 곡명·가수 표기 대조가 끝나지 않았습니다.':'현재 연결 가능한 영상 후보가 없습니다. 웹 예약 또는 VRChat 재생이 확인된 상태가 아닙니다.';g.append(unavailable);
 }
 return g;
}
window.TKBook={actions};
function rows(data,mode){
 const list=el('div',undefined,'tk-list');list.setAttribute('role','list');
 for(const [i,r] of data.entries()){
  const row=el('div',undefined,'tk-row');row.setAttribute('role','listitem');
  const info=el('div',undefined,'tk-row-info'),meta=el('div',undefined,'tk-row-meta');
  meta.append(el('span',r.provider+' '+r.number,'tk-number'),el('span',r.artist));
  info.append(button(r.title,()=>select(r),'tk-track'),meta);
  row.append(el('span',String(r.rank||i+1).padStart(2,'0'),'tk-row-rank'),info,actions(r,mode));list.append(row);
 }
 return list;
}
function renderSaved(k){
 const root=by(k==='queue'?'chart-queue':'tk-favorites'),data=state[k];
 const ky=data.filter(r=>r.provider==='KY'),legacy=data.filter(r=>r.provider!=='KY');
 root.replaceChildren(ky.length?rows(ky,k):el('p',k==='queue'?'금영 웹 예약 목록이 비어 있습니다.':'금영 즐겨찾기가 없습니다.'));
 if(legacy.length){const box=el('details'),summary=el('summary','이전 TJ·기타 보관 목록 '+legacy.length+'곡');box.append(summary,rows(legacy,k));root.append(box);}
}
const genres=[["전체","all"],["발라드","01"],["댄스","02"],["R&B","03"],["힙합","04"],["락","05"],["성인가요","06"],["팝송","pop"],["일본곡","jpop"],["메들리","medley"],["동요/만화","kids"]].map(([label,code])=>({label,code}));
for(const {label,code} of genres){
 const b=button(label,()=>{if(state.genre===code)return;state.genre=code;state.page=0;state.top=state.topCache.get(code)||null;updateGenre();if(state.top)renderTop();fetchTop()});
 b.dataset.genre=code;by('top-genres').append(b);
}
function updateGenre(){
 const label=genres.find(g=>g.code===state.genre).label;
 by('top-panel').querySelector('h2').textContent='KY '+label+' TOP 100';
 for(const b of by('top-genres').querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.genre===state.genre));
}
updateGenre();
function renderTop(){
 if(!state.top)return;
 const data=state.top.songs, root=by('top-content'), pageSize=10, start=state.page*pageSize, shown=data.slice(start,start+pageSize);
 const nav=el('div',undefined,'tk-pager');
 const prev=button('‹ 이전',()=>{state.page--;renderTop();by('top-panel').querySelector('h2').focus()}), next=button('다음 ›',()=>{state.page++;renderTop();by('top-panel').querySelector('h2').focus()});
 prev.disabled=start===0;next.disabled=start+pageSize>=data.length;
 const label=el('span',(start+1)+'–'+(start+shown.length)+' / '+data.length+'위');label.setAttribute('aria-live','polite');
 nav.append(prev,label,next);root.replaceChildren(rows(shown,'default'),nav);
}
async function fetchTop(){
 const status=by('top-updated'),code=state.genre,run=++state.topRun,root=by('top-content');
 if(!state.top){status.textContent='금영 공식 장르별 순위를 불러오는 중…';root.replaceChildren()}
 try{
  const data=await read('new-songs/ky-top100-'+code+'.json');
  if(data.provider!=='KY'||data.genreCode!==code||!Array.isArray(data.songs)||data.songs.length!==100||!data.songs.every((x,i)=>x.provider==='KY'&&x.rank===i+1)||new Set(data.songs.map(x=>x.number)).size!==100)throw Error('Incomplete KY ranks');
  let candidateCheckOk=true;try{data.songs=await window.TKAttachKyCandidates(data.songs)}catch{candidateCheckOk=false;data.songs=data.songs.map(x=>({...x,videoId:'',videoUrl:'',catalogVideoUrl:'',videoStatus:'대조 불가'}))}
  if(run!==state.topRun||code!==state.genre)return;
  state.topCache.set(code,data);state.top=data;state.page=Math.min(state.page,Math.ceil(data.songs.length/10)-1);
  const ready=data.songs.filter(r=>video(r)).length,review=data.songs.filter(r=>r.videoStatus==='표기 대조 필요').length;status.textContent='KY 공식 순위 · 확인 '+dateLabel(data.checkedAt)+(data.date!==dates.format(new Date())?' · 이전 확인 기록':'')+(candidateCheckOk?' · 후보 '+ready+'/100 · 표기 확인 '+review+'곡 · 미확보 '+(100-ready-review)+'곡':' · 후보 대조 실패: 다시 불러오기');
  renderTop();
 }catch{if(run!==state.topRun||code!==state.genre)return;status.textContent=state.top?'새 금영 순위를 확인하지 못해 이전 순위를 표시합니다.':'금영 인기차트를 불러오지 못했습니다. 공식 차트를 확인하거나 다시 시도해 주세요.';if(!state.top)by('top-content').replaceChildren(button('다시 불러오기',fetchTop));else renderTop();}
}
// Classify using official KY genre-chart membership only, never title guesses.
let genreIndexPromise;
const genreKey=s=>String(s??'').normalize('NFKC').toLowerCase().replace(/[\s\p{P}\p{S}]/gu,'');
const genreIdentity=r=>genreKey(r.title)+'|'+genreKey(r.artist);
async function genreIndex(){
 if(!genreIndexPromise)genreIndexPromise=Promise.all(genres.filter(g=>g.code!=='all').map(async g=>{
  try{const x=await read('new-songs/ky-top100-'+g.code+'.json');if(x.provider!=='KY'||x.genreCode!==g.code||!/^\d{4}-\d{2}-\d{2}$/.test(x.date)||x.date>dates.format(new Date())||!Array.isArray(x.songs)||x.songs.length!==100||new Set(x.songs.map(r=>r.number)).size!==100||!x.songs.every((r,i)=>r.provider==='KY'&&r.rank===i+1))return [];
  return x.songs.map(r=>({number:String(r.number),identity:genreIdentity(r),code:g.code,rank:r.rank,date:x.date}));}catch{return []}
 })).then(parts=>{const map=new Map();for(const r of parts.flat()){const k=r.number+'|'+r.identity,o=map.get(k);if(!o||r.date>o.date||(r.date===o.date&&r.rank<o.rank))map.set(k,r)}return map});
 return genreIndexPromise;
}
async function groupedNews(data,mode){
 const map=await genreIndex(),group=new Map(),evidence=new Map();
 for(const r of data){const match=map.get(String(r.number)+'|'+genreIdentity(r)),code=match?.code||'unknown';if(!group.has(code))group.set(code,[]);group.get(code).push(r);if(match){if(!evidence.has(code))evidence.set(code,new Set());evidence.get(code).add(match.date)}}
 const wrap=el('div');for(const g of [...genres.filter(g=>g.code!=='all'),{code:'unknown',label:'장르 미확인'}]){
  const items=group.get(g.code);if(!items)continue;const observed=[...(evidence.get(g.code)||[])].sort(),sourceDate=observed.length?(observed[0]+(observed.length>1?' ~ '+observed.at(-1):'')+' 기준'):'';wrap.append(el('h4',g.label+' · '+items.length+'곡'+(sourceDate?' · '+sourceDate:''),'chart-date'),rows(items,mode));
 }return wrap;
}
const shiftMonth=(m,n)=>{const [y,k]=m.split('-').map(Number);return new Date(Date.UTC(y,k-1+n,1)).toISOString().slice(0,7)};
const monthLabel=m=>m.slice(0,4)+'년 '+Number(m.slice(5))+'월 신곡';
const songMonth=r=>{const d=String(r.releaseDate||'');if(/^\d{4}-\d{2}-\d{2}$/.test(d))return r.provider==='KY'?d.slice(0,7):shiftMonth(d.slice(0,7),1);if(/^\d{4}-\d{2}$/.test(d))return d;return null};
function posterSvg(url,month,i){const a=link('SVG 원본',url);a.download='TK_'+month+'_'+(i+1)+'.svg';return a}
async function png(url,month,i){try{const img=new Image();img.src=url;await img.decode();const c=document.createElement('canvas');c.width=1080;c.height=1350;c.getContext('2d').drawImage(img,0,0);const blob=await new Promise(resolve=>c.toBlob(resolve,'image/png'));if(!blob)throw Error();const a=el('a');a.href=URL.createObjectURL(blob);a.download='TK_'+month+'_신곡차트_'+(i+1)+'.png';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}catch{say('PNG로 저장하지 못했습니다. SVG 원본을 이용해 주세요.');}}
async function renderNews(){
 const run=++state.newsRun,root=by('chart-content'),pick=by('chart-month'),recent=state.mode==='recent',official=state.mode==='latest';
 pick.hidden=recent||official;by('chart-recent').setAttribute('aria-pressed',String(recent));by('chart-latest').setAttribute('aria-pressed',String(official));by('chart-archive').setAttribute('aria-pressed',String(!recent&&!official));
 if(!state.news)return;
 const genreNote=()=>el('p','장르는 최근 확인된 금영 공식 장르별 인기차트와 곡 정보가 일치한 경우만 분류합니다. 분류 기준 날짜를 표시하며, 확인되지 않은 곡은 미확인으로 유지합니다.','chart-note');
 if(official){let songs=state.kyOfficialLatest;try{songs=await window.TKAttachKyCandidates(songs)}catch{songs=songs.map(r=>({...r,videoId:'',videoUrl:'',catalogVideoUrl:''}))}const group=await groupedNews(songs,'recent');if(run!==state.newsRun)return;root.replaceChildren(el('h3','공식 최신곡 · '+songs.length+'곡','chart-date'),genreNote(),group);return;}
 if(recent){
  const today=dates.format(new Date()),base=new Date(today+'T12:00:00+09:00');
  const wanted=Array.from({length:3},(_,i)=>dates.format(new Date(base.getTime()-i*86400000)));
  const nodes=[genreNote()];
  for(const date of wanted){const tracks=state.news.songs.filter(r=>r.addedDate===date);nodes.push(el('h3',date+' · '+tracks.length+'곡','chart-date'),tracks.length?await groupedNews(tracks,'recent'):el('p',state.news.dates.includes(date)&&state.news.sources?.KY?.status==='ok'?'확인된 금영 신곡이 없습니다.':'금영 확인 결과를 기다리는 중입니다.'))}
  if(run!==state.newsRun)return;root.replaceChildren(...nodes);return;
 }
 try{const month=pick.value;if(!/^\d{4}-\d{2}$/.test(month)){root.replaceChildren(el('p','월별 보관 기록이 없습니다.'));return}
  root.replaceChildren(el('p','월별 목록을 불러오는 중…'));const archives=await Promise.all((state.news.months||[]).map(m=>read('new-songs/months/'+m.month+'.json')));if(run!==state.newsRun)return;const unique=new Map();for(const r of [...archives.flatMap(a=>a.songs),...state.news.songs,...state.kyLatest])if(r.provider==='KY'&&songMonth(r)===month)unique.set(id(r),r);let songs=[...unique.values()];try{songs=await window.TKAttachKyCandidates(songs)}catch{songs=songs.map(x=>({...x,videoId:'',videoUrl:'',catalogVideoUrl:''}))}if(run!==state.newsRun)return;const archive={songs,posters:[]};
  root.replaceChildren(el('h3',monthLabel(month)+' · 확인된 '+archive.songs.length+'곡','chart-date'));if(archive.songs.length){const group=await groupedNews(archive.songs,'recent');if(run!==state.newsRun)return;root.append(genreNote(),group);}else root.append(el('p','확인된 수록곡 기록이 없습니다. 과거 전체 신곡은 아직 소급 수집되지 않았을 수 있습니다.'));
  const photos=el('div',undefined,'chart-posters');
  (archive.posters||[]).forEach((file,i)=>{if(!/^posters\/\d{4}-\d{2}-\d+\.svg$/.test(file))return;const box=el('div'),img=el('img');img.src='new-songs/'+file;img.alt=month+' 신곡차트 포스터 '+(i+1);img.loading='lazy';box.append(img,posterSvg(img.src,month,i),button('PNG 저장',()=>png(img.src,month,i)));photos.append(box)});root.append(photos);
 }catch{if(run===state.newsRun)root.replaceChildren(el('p','월별 목록을 불러오지 못했습니다.'))}
}
async function fetchNews(){
 genreIndexPromise=null;const status=by('chart-updated');
 try{const extra=await window.TKGetKyLatest();const data=await read('new-songs/chart.json').catch(()=>({songs:[],dates:[],months:[],sources:{}}));if(!Array.isArray(data.songs)||!Array.isArray(data.dates))throw Error();if(!extra&&!data.dates.length)throw Error();
  const today=dates.format(new Date()),base=new Date(today+'T12:00:00+09:00'),currentDates=Array.from({length:3},(_,i)=>dates.format(new Date(base.getTime()-i*86400000)));
  const current=new Map(data.songs.filter(x=>x.provider==='KY').map(x=>[id(x),x]));
  if(extra){
   state.kyLatest=extra.metadata||[];state.kyOfficialLatest=extra.latest||[];
   for(const x of extra.detected||[])if(x.provider==='KY'&&currentDates.includes(x.addedDate)&&!current.has(id(x)))current.set(id(x),x);
   if(extra.status==='ok'&&String(extra.lastSuccess).slice(0,10)===today)data.dates=currentDates;
   data.sources=data.sources||{};
   if(!data.sources.KY||String(extra.lastSuccess||'')>=String(data.sources.KY.lastSuccess||''))data.sources.KY={status:extra.status,lastSuccess:extra.lastSuccess};
  }
  data.songs=[...current.values()];try{data.songs=await window.TKAttachKyCandidates(data.songs)}catch{data.songs=data.songs.map(x=>({...x,videoId:'',videoUrl:'',catalogVideoUrl:''}))}state.news=data;const errors=Object.entries(data.sources||{}).filter(([k,v])=>k==='KY'&&v.status==='error').map(([k])=>k);
  status.textContent='금영 최근 3일 · 한국시간 기준 · 마지막 성공 '+dateLabel(data.sources?.KY?.lastSuccess||data.checkedAt)+(errors.length?' · '+errors.join('·')+' 조회 실패: 이전 기록 유지':'');
  const pick=by('chart-month'),value=pick.value,now=dates.format(new Date()).slice(0,7),next=shiftMonth(now,1),months=[...new Set([next,now,...Array.from({length:12},(_,i)=>shiftMonth(now,-i)),...(data.months||[]).map(m=>shiftMonth(m.month,1)),...data.songs.map(songMonth).filter(Boolean),...state.kyLatest.map(songMonth).filter(Boolean)])].sort().reverse();pick.replaceChildren(...months.map(m=>{const o=el('option',monthLabel(m)+(m===next?' · 다음 달':m===now?' · 이번 달':''));o.value=m;return o}));pick.value=months.includes(value)?value:next;await renderNews();
 }catch{status.textContent='신곡차트를 확인하지 못했습니다.';if(!state.news)by('chart-content').replaceChildren(button('다시 불러오기',fetchNews));}
}
function switchTab(tab,update=false){
 state.active=tab;for(const name of tabs){const b=by('tab-'+name),on=name===tab,p=by(name+'-panel');b.setAttribute('aria-selected',String(on));b.tabIndex=on?0:-1;p.hidden=!on;p.setAttribute('aria-labelledby',b.id)}
 if(update&&location.hash!==hashes[tab])history.pushState(null,'',hashes[tab]);
 if(tab==='top'){if(!state.top)by('top-updated').textContent='인기차트를 불러오는 중…';fetchTop()}
 if(tab==='news'){if(!state.news)by('chart-updated').textContent='신곡차트를 불러오는 중…';fetchNews()}
 if(tab==='queue'||tab==='favorites')renderSaved(tab);
 sync();
}
const fromHash=()=>tabs.find(k=>hashes[k]===location.hash)||'search';
for(const [i,name] of tabs.entries()){const b=by('tab-'+name);b.onclick=()=>switchTab(name,true);b.onkeydown=e=>{const move={ArrowLeft:(i+4)%5,ArrowRight:(i+1)%5,Home:0,End:4}[e.key];if(move===undefined)return;e.preventDefault();const target=tabs[move];switchTab(target,true);by('tab-'+target).focus()}}
window.addEventListener('hashchange',()=>switchTab(fromHash()));
by('top-panel').querySelector('h2').tabIndex=-1;by('chart-recent').onclick=()=>{state.mode='recent';renderNews()};by('chart-archive').onclick=()=>{state.mode='months';renderNews()};by('chart-latest').onclick=()=>{state.mode='latest';renderNews()};by('chart-month').onchange=renderNews;
switchTab(fromHash());setInterval(()=>{if(document.hidden)return;if(state.active==='top')fetchTop();if(state.active==='news')fetchNews()},300000);
})();

