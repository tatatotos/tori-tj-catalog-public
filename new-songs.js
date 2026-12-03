/* Official recent-song chart. Web favorites and queue stay on this browser. */
(()=>{
 const byId=id=>document.getElementById(id),make=(tag,text)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;return n};
 const day=()=>new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}).format(new Date());
 const safe=url=>{try{const u=new URL(url);return u.protocol==='https:'&&['www.tjmedia.com','kysing.kr','www.youtube.com','youtube.com','youtu.be'].includes(u.hostname)?u.href:null}catch{return null}};
 const load=key=>{try{const x=JSON.parse(localStorage.getItem(key)||'[]');return Array.isArray(x)?x:[]}catch{return []}};
 let favorites=load('tk-web-favorites-v1'),queue=load('tk-web-queue-v1'),data=null,mode='recent',viewRun=0;
 const save=(key,value)=>{try{localStorage.setItem(key,JSON.stringify(value));return true}catch{byId('chart-message').textContent='이 브라우저에서 저장을 허용하지 않아 목록을 보관하지 못했습니다.';return false}};
 async function read(url){const r=await fetch(url,{cache:'no-store'});if(!r.ok)throw Error('목록 HTTP '+r.status);return r.json()}
 function link(label,url){const a=make('a',label);a.href=url;a.target='_blank';a.rel='noopener noreferrer';return a}
 function table(rows){
  const wrap=make('div');wrap.className='chart-scroll';const t=make('table');t.className='chart-table';
  const head=make('tr');for(const h of ['곡번호','곡제목 / 가수','추가날짜','출처','유튜브','즐겨찾기','예약'])head.append(make('th',h));const thead=make('thead');thead.append(head);t.append(thead);
  const body=make('tbody');
  for(const r of rows){
   const tr=make('tr'),identity=r.id||r.provider+':'+r.number;
   tr.append(make('td',r.provider+' '+r.number));const track=make('td');track.className='track';
   const title=make('strong',r.title),artist=make('span',r.artist);title.title=r.title;artist.title=r.artist;track.append(title,artist);tr.append(track,make('td',r.addedDate));
   const source=make('td');if(safe(r.sourceUrl))source.append(link(r.provider+' 공식',safe(r.sourceUrl)));tr.append(source);
   const video=make('td');if(r.videoStatus==='확인됨'&&safe(r.videoUrl))video.append(link('영상 보기',safe(r.videoUrl)));else video.textContent='미확인';tr.append(video);
   const f=make('button',favorites.some(x=>x.id===identity)?'★':'☆');f.type='button';f.setAttribute('aria-label',r.title+' 즐겨찾기');f.setAttribute('aria-pressed',String(favorites.some(x=>x.id===identity)));
   f.onclick=()=>{const found=favorites.some(x=>x.id===identity);favorites=found?favorites.filter(x=>x.id!==identity):[...favorites,{...r,id:identity}];save('tk-web-favorites-v1',favorites);f.textContent=found?'☆':'★';f.setAttribute('aria-pressed',String(!found))};const fd=make('td');fd.append(f);tr.append(fd);
   const q=make('button',queue.some(x=>x.id===identity)?'담김':'예약');q.type='button';q.title='이 브라우저의 웹 예약목록에 추가';q.onclick=()=>{if(!queue.some(x=>x.id===identity)){queue.push({...r,id:identity});save('tk-web-queue-v1',queue)}q.textContent='담김';byId('chart-message').textContent='웹 예약목록에 담았습니다. VRChat 월드에는 전송되지 않습니다.';renderQueue()};const qd=make('td');qd.append(q);tr.append(qd);body.append(tr);
  }
  t.append(body);wrap.append(t);return wrap;
 }
 function renderQueue(){const root=byId('chart-queue');root.replaceChildren(make('h3','웹 예약목록 · '+queue.length+'곡'));if(!queue.length)return;const ul=make('ol');queue.forEach(r=>{const li=make('li',r.provider+' '+r.number+' · '+r.title+' / '+r.artist);const b=make('button','삭제');b.onclick=()=>{queue=queue.filter(x=>x.id!==r.id);save('tk-web-queue-v1',queue);renderQueue()};li.append(b);ul.append(li)});root.append(ul)}
 async function png(path,month,i){try{const image=new Image();image.src=path;await image.decode();const c=document.createElement('canvas');c.width=1080;c.height=1350;c.getContext('2d').drawImage(image,0,0);const blob=await new Promise(resolve=>c.toBlob(resolve,'image/png'));if(!blob)throw Error();const a=make('a');a.href=URL.createObjectURL(blob);a.download='TK_'+month+'_신곡차트_'+(i+1)+'.png';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)}catch{byId('chart-message').textContent='PNG 저장에 실패했습니다. SVG 원본 다운로드를 이용해 주세요.'}}
 async function render(){
  const run=++viewRun,root=byId('chart-content');root.replaceChildren();if(!data)return;
  byId('chart-month').hidden=mode!=='months';byId('chart-favorites').setAttribute('aria-pressed',String(mode==='favorites'));
  if(mode==='favorites'){if(favorites.length)root.append(table(favorites));else root.append(make('p','즐겨찾기한 곡이 없습니다.'));return}
  if(mode==='recent'){
   const current=day();const date=new Date(current+'T12:00:00+09:00');date.setUTCDate(date.getUTCDate()-2);const lower=new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul'}).format(date);
   const days=[...new Set(data.dates.filter(d=>d>=lower&&d<=current))].sort().reverse();
   const groups=days.map(d=>({date:d,rows:data.songs.filter(r=>r.addedDate===d)}));
   const total=groups.reduce((a,g)=>a+g.rows.length,0);root.append(make('p',`최근 3일 신규 검출 ${total}곡 · 추가날짜는 한국 시간 최초 검출일입니다.`));
   if(!days.length)root.append(make('p','새 점검 결과를 기다리고 있습니다.'));
   for(const g of groups){const h=make('h3',g.date+' · '+g.rows.length+'곡');h.className='chart-date';root.append(h);root.append(g.rows.length?table(g.rows):make('p','새로 검출된 곡이 없습니다.'))}return;
  }
  try{
   const month=byId('chart-month').value;if(!/^\d{4}-\d{2}$/.test(month))return;
   const archive=await read('new-songs/months/'+month+'.json');if(run!==viewRun)return;
   root.append(make('h3',month+' 월별 누적 · '+archive.songs.length+'곡'));
   if(archive.songs.length)root.append(table(archive.songs));else root.append(make('p','첫 점검은 기준만 저장하며, 이후 새 번호부터 이곳에 누적됩니다.'));
   const posters=make('div');posters.className='chart-posters';
   archive.posters.forEach((p,i)=>{if(!/^posters\/\d{4}-\d{2}-\d+\.svg$/.test(p))return;const box=make('div'),img=make('img');img.src='new-songs/'+p;img.alt=month+' 신곡차트 포스터 '+(i+1);const a=link('SVG 원본','new-songs/'+p);a.download='TK_'+month+'_'+(i+1)+'.svg';const b=make('button','PNG 저장');b.onclick=()=>png(img.src,month,i);box.append(img,a,b);posters.append(box)});root.append(posters);
  }catch(e){root.append(make('p','월별 목록을 불러오지 못했습니다. 잠시 후 다시 눌러 주세요.'))}
 }
 async function refresh(){try{
  data=await read('new-songs/chart.json');const status=byId('chart-updated');const errors=Object.entries(data.sources).filter(([,v])=>v.status==='error').map(([k])=>k);
  status.textContent='마지막 점검 '+new Date(data.checkedAt).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' · 매일 오전 6시 점검 시작'+(errors.length?' · '+errors.join('·')+' 조회 실패: 이전 기록 유지':'');
  status.className='chart-note'+(errors.length?' chart-status-error':'');const selected=byId('chart-month').value;byId('chart-month').replaceChildren(...data.months.map(m=>{const o=make('option',m.month+' · '+m.count+'곡');o.value=m.month;return o}));if([...byId('chart-month').options].some(x=>x.value===selected))byId('chart-month').value=selected;
  await render();
 }catch{byId('chart-updated').textContent='첫 공식 목록 점검 결과를 준비하고 있습니다.'}}
 byId('tab-search').onclick=()=>switchTab(false);byId('tab-news').onclick=()=>switchTab(true);
 function switchTab(news){byId('search-panel').hidden=news;byId('news-panel').hidden=!news;byId('tab-search').setAttribute('aria-selected',String(!news));byId('tab-news').setAttribute('aria-selected',String(news));if(news)refresh()}
 byId('chart-recent').onclick=()=>{mode='recent';render()};byId('chart-archive').onclick=()=>{mode='months';render()};byId('chart-favorites').onclick=()=>{mode='favorites';render()};byId('chart-month').onchange=render;
 renderQueue();refresh();if(location.hash==='#new-songs')switchTab(true);setInterval(()=>{if(!document.hidden)refresh()},300000);
})();
