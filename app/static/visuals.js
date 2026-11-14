(function(){
function localDateKey(value){
  const d=new Date(value);
  const y=d.getFullYear(),m=String(d.getMonth()+1).padStart(2,'0'),day=String(d.getDate()).padStart(2,'0');
  return y+'-'+m+'-'+day;
}
function monthLabel(value){
  const d=new Date(value+'T12:00:00');
  return new Intl.DateTimeFormat('pl-PL',{month:'long',year:'numeric'}).format(d);
}
function dailyStateLabel(value){
  return ({IN_REVIEW:'Do oceny',WAITING_FOR_HUMAN:'Do oceny',APPROVED:'Zatwierdzony',
    LOCAL_PLANNED:'Plan lokalny',UNSCHEDULED:'Bez terminu',REMOTE_SCHEDULED:'Zaplanowany na Facebooku',
    SCHEDULED:'Zaplanowany',PUBLISHED:'Opublikowany',UNKNOWN:'Wymaga synchronizacji',PUBLISH_UNKNOWN:'Wymaga synchronizacji',
    PUBLISHING:'Operacja w toku',REJECTED:'Odrzucony',ARCHIVED:'W archiwum',CANCELLED:'Usunięty z planu'})[value]||value||'';
}
function statusClass(s=''){
  s=String(s).toLowerCase();
  if(s.includes('published'))return 'published';
  if(s.includes('scheduled')||s.includes('approved'))return 'scheduled';
  if(s.includes('waiting'))return 'review';
  if(s.includes('quality'))return 'quality';
  if(s.includes('generat')||s.includes('media'))return 'production';
  if(s.includes('error')||s.includes('gap')||s.includes('reject')||s.includes('unknown'))return 'problem';
  return 'planned';
}

let calendarMode='7';
let calendarCursor=new Date();
calendarCursor.setHours(12,0,0,0);
let calendarRangeItems=[];
let postDirection='future';
let postRangeDays=7;
let postHistoryCache=[];
let postHistoryProfileId='';

function schedulePostBucket(post){
  const status=String(post.status||'').toUpperCase();
  const distribution=(post.distributions||[]).find(x=>x.platform==='facebook');
  const remote=String(distribution?.state||'').toUpperCase();
  const publishAt=post.publish_at?new Date(post.publish_at):null;
  const futurePublishedConflict=(status==='PUBLISHED'||remote==='PUBLISHED')&&publishAt&&publishAt>new Date(Date.now()+5*60*1000);
  if(futurePublishedConflict)return 'problem';
  if(['ERROR','PUBLISH_UNKNOWN','UNKNOWN'].includes(status)||['UNKNOWN','ERROR'].includes(remote))return 'problem';
  if(status==='PUBLISHED'||remote==='PUBLISHED')return 'published';
  if(!post.publish_at&&['APPROVED','SCHEDULED'].includes(status))return 'unscheduled';
  if(['SCHEDULED','APPROVED'].includes(status)||remote==='REMOTE_SCHEDULED')return 'scheduled';
  return 'other';
}

function termStatusLabel(bucket,status=''){
  if(bucket==='scheduled')return 'Zaplanowany';
  if(bucket==='published')return 'Opublikowany';
  if(bucket==='problem')return 'Wymaga uwagi';
  if(bucket==='unscheduled')return 'Bez terminu';
  return dailyStateLabel(status)||'Inny';
}

function calendarModeBounds(){
  const cursor=new Date(calendarCursor);
  cursor.setHours(12,0,0,0);
  if(calendarMode==='month'){
    const start=new Date(cursor.getFullYear(),cursor.getMonth(),1,12);
    const end=new Date(cursor.getFullYear(),cursor.getMonth()+1,1,12);
    return {start,end};
  }
  const days=calendarMode==='14'?14:7;
  const start=new Date(cursor);
  const day=(start.getDay()+6)%7;
  start.setDate(start.getDate()-day);
  const end=new Date(start);end.setDate(end.getDate()+days);
  return {start,end};
}

function monthKeyFor(date){
  return date.getFullYear()+'-'+String(date.getMonth()+1).padStart(2,'0')+'-01';
}

async function loadCalendarRange(){
  const {start,end}=calendarModeBounds();
  const months=[];
  for(let d=new Date(start.getFullYear(),start.getMonth(),1,12);d<end;d.setMonth(d.getMonth()+1)){
    months.push(monthKeyFor(d));
  }
  if(calendarMode==='month') state.calendarMonth=months[0];
  const payloads=await Promise.all(months.map(month=>api('/api/calendar/'+state.profileId+'?month='+encodeURIComponent(month))));
  // Adjacent month API windows overlap. Keep each persisted item only once.
  const seenCalendarItems=new Set();
  calendarRangeItems=payloads.flatMap(x=>x.items||[]).filter(item=>{
    const key=String(item.kind)+':'+String(item.id);
    if(seenCalendarItems.has(key))return false;
    seenCalendarItems.add(key);
    return true;
  });
  if(payloads[0])state.calendar=payloads[0];
  window.renderVisualCalendar?.();
}

function renderCalendarItem(item,compact=false){
  const post=item.post_id?state.posts.find(p=>p.id===item.post_id):null;
  const asset=(post?.assets||[])[0]||null;
  const thumb=asset?'<img src="/api/assets/'+asset.id+'/preview" loading="lazy" alt="">':'<div class="calendar-item-placeholder">'+(String(item.status||'').toLowerCase().includes('waiting')?'R':'•')+'</div>';
  const canDrag=(item.kind==='post'&&['SCHEDULED','APPROVED'].includes(item.status))||(item.kind==='slot'&&!['PUBLISHED','CANCELLED','REJECTED'].includes(item.status));
  return '<button class="calendar-item '+statusClass(item.status)+(compact?' compact':'')+'" draggable="'+canDrag+'" data-kind="'+item.kind+'" data-id="'+item.id+'" data-at="'+esc(item.at)+'" onclick="openCalendarDetail(\''+item.kind+'\','+item.id+')" title="'+esc(item.status+' · '+(item.objective||''))+'">'+
    '<div class="calendar-item-thumb">'+thumb+'</div><div class="calendar-item-copy">'+
    '<div class="calendar-item-context"><span class="calendar-item-time">'+new Intl.DateTimeFormat('pl-PL',{hour:'2-digit',minute:'2-digit'}).format(new Date(item.at))+'</span><span class="calendar-item-platform">'+esc(item.platform||'Content OS')+'</span></div>'+
    '<strong>'+esc(item.theme||'Post')+'</strong>'+
    '<small class="calendar-item-status">'+esc(item.format||'')+' · '+esc(item.meta_scheduled?'Meta · zaplanowany':dailyStateLabel(item.status))+'</small></div></button>';
}


function calendarBacklogPosts(){
  return (state.posts||[])
    .filter(post=>post.profile_id===state.profileId&&schedulePostBucket(post)==='unscheduled')
    .sort((a,b)=>new Date(b.updated_at||b.created_at||0)-new Date(a.updated_at||a.created_at||0));
}

function renderCalendarBacklog(){
  const slot=document.querySelector('#calendarView .calendar-backlog-slot');
  if(!slot)return;
  const layout=slot.closest('.calendar-planner-layout');
  const posts=calendarBacklogPosts();
  if(layout)layout.dataset.backlogReady='true';
  slot.setAttribute('aria-hidden','false');

  const items=posts.map(post=>{
    const asset=(post.assets||[])[0]||null;
    const thumb=asset?'<img src="/api/assets/'+asset.id+'/preview" loading="lazy" alt="">':'<div class="calendar-backlog-placeholder">•</div>';
    const platforms=Array.isArray(post.platforms)?post.platforms:[];
    const distributionPlatforms=(post.distributions||[]).map(x=>x.platform).filter(Boolean);
    const platformLabel=(platforms.length?platforms:distributionPlatforms).join(' · ')||'Content OS';
    const title=post.title||String(post.caption||'').split('\n')[0]||'Post';
    return '<button class="calendar-backlog-item" type="button" draggable="true" data-source="backlog" data-kind="post" data-id="'+post.id+'" data-at="" data-backlog-post-id="'+post.id+'" onclick="openDailyPost('+post.id+')">'+
      '<span class="calendar-backlog-thumb">'+thumb+'</span>'+
      '<span class="calendar-backlog-copy"><span class="calendar-backlog-meta">'+esc(platformLabel)+' · '+esc(post.format||'post')+'</span><strong>'+esc(title)+'</strong><small>Bez terminu · przeciągnij do kalendarza</small></span>'+
    '</button>';
  }).join('');

  slot.innerHTML='<aside class="calendar-backlog-panel" aria-labelledby="calendarBacklogTitle">'+
    '<header><div><span class="eyebrow">DO ZAPLANOWANIA</span><h3 id="calendarBacklogTitle">Backlog</h3><p>Zatwierdzone treści, które nie mają jeszcze terminu.</p></div><span class="calendar-backlog-count" aria-label="'+posts.length+' pozycji">'+posts.length+'</span></header>'+
    '<div id="calendarBacklog" class="calendar-backlog-list">'+(items||'<div class="calendar-backlog-empty"><strong>Backlog jest pusty</strong><span>Zatwierdzone treści bez terminu pojawią się tutaj automatycznie.</span></div>')+'</div>'+
    '<p class="calendar-backlog-help">Przeciągnięcie na dzień tylko przygotowuje termin. Zapis nadal wymaga potwierdzenia w szczegółach posta.</p>'+
  '</aside>';
}

window.renderVisualCalendar=function(){
  const root=document.getElementById('calendarGrid');if(!root)return;
  const {start,end}=calendarModeBounds();
  const title=document.getElementById('calendarTitle');
  const titleFmt=new Intl.DateTimeFormat('pl-PL',calendarMode==='month'?{month:'long',year:'numeric'}:{day:'2-digit',month:'short'});
  if(title){
    const last=new Date(end);last.setDate(last.getDate()-1);
    title.textContent=calendarMode==='month'?titleFmt.format(start):titleFmt.format(start)+' – '+titleFmt.format(last);
  }
  const byDay={};
  for(const item of calendarRangeItems){
    const at=new Date(item.at);
    if(at<start||at>=end)continue;
    const key=localDateKey(at);(byDay[key]||(byDay[key]=[])).push(item);
  }
  Object.values(byDay).forEach(items=>items.sort((a,b)=>new Date(a.at)-new Date(b.at)));
  const today=localDateKey(new Date());

  if(calendarMode==='7'){
    let html='<div class="calendar-week-view">';
    for(let d=new Date(start);d<end;d.setDate(d.getDate()+1)){
      const key=localDateKey(d),items=byDay[key]||[];
      html+='<section class="calendar-agenda-day '+(key===today?'today':'')+'" data-date="'+key+'">'+
        '<header><span>'+new Intl.DateTimeFormat('pl-PL',{weekday:'short'}).format(d)+'</span><strong>'+d.getDate()+'</strong><small>'+new Intl.DateTimeFormat('pl-PL',{month:'short'}).format(d)+'</small></header>'+
        '<div class="calendar-agenda-items">'+
        (items.length?items.map(x=>renderCalendarItem(x,false)).join(''):'<button class="calendar-add-slot" type="button" onclick="window.openPostComposer?.({scheduledFor:\''+defaultComposerTime(key)+'\'})">+ Zaplanuj</button>')+
        '</div></section>';
    }
    html+='</div>';
    root.className='calendar-grid mode-7';
    root.innerHTML=html;
  }else if(calendarMode==='14'){
    let html='<div class="calendar-fortnight-view">';
    for(let d=new Date(start);d<end;d.setDate(d.getDate()+1)){
      const key=localDateKey(d),items=byDay[key]||[];
      html+='<section class="calendar-fortnight-day '+(key===today?'today':'')+'" data-date="'+key+'"><header><span>'+new Intl.DateTimeFormat('pl-PL',{weekday:'short'}).format(d)+'</span><strong>'+d.getDate()+'</strong></header>'+
        '<div class="calendar-fortnight-items">'+
          (items.length?items.slice(0,2).map(x=>renderCalendarItem(x,false)).join(''):'<button class="calendar-add-slot" type="button" onclick="window.openPostComposer?.({scheduledFor:\''+defaultComposerTime(key)+'\'})">+ Zaplanuj</button>')+
          (items.length>2?'<details class="calendar-more-details"><summary>+'+(items.length-2)+' więcej zaplanowanych</summary><div class="calendar-extra-items">'+items.slice(2).map(x=>renderCalendarItem(x,false)).join('')+'</div></details>':'')+
        '</div></section>';
    }
    html+='</div>';
    root.className='calendar-grid mode-14';
    root.innerHTML=html;
  }else{
    const monthStart=new Date(start),monthEnd=new Date(end);
    const gridStart=new Date(monthStart);gridStart.setDate(gridStart.getDate()-((gridStart.getDay()+6)%7));
    const gridEnd=new Date(monthEnd);const tail=(7-((gridEnd.getDay()+6)%7))%7;gridEnd.setDate(gridEnd.getDate()+tail);
    let html='<div class="calendar-weekdays"><span>Pon</span><span>Wt</span><span>Śr</span><span>Czw</span><span>Pt</span><span>Sob</span><span>Nd</span></div><div class="calendar-month-grid">';
    for(let d=new Date(gridStart);d<gridEnd;d.setDate(d.getDate()+1)){
      const key=localDateKey(d),outside=d.getMonth()!==monthStart.getMonth(),items=byDay[key]||[];
      html+='<div class="calendar-day '+(outside?'outside ':'')+(key===today?'today':'')+'" data-date="'+key+'"><div class="calendar-day-number">'+d.getDate()+'</div><div class="calendar-day-items">'+
        items.slice(0,5).map(x=>renderCalendarItem(x,true)).join('')+(items.length>5?'<details class="calendar-more-details"><summary>+'+(items.length-5)+' więcej zaplanowanych</summary><div class="calendar-extra-items">'+items.slice(5).map(x=>renderCalendarItem(x,true)).join('')+'</div></details>':'')+'</div></div>';
    }
    html+='</div>';
    root.className='calendar-grid mode-month';
    root.innerHTML=html;
  }
  renderCalendarBacklog();
  bindCalendarDragDrop(root);
};

function postManagerBounds(){
  const now=new Date();
  if(postDirection==='custom'){
    const startRaw=document.getElementById('postRangeStart')?.value;
    const endRaw=document.getElementById('postRangeEnd')?.value;
    return {
      start:startRaw?new Date(startRaw+'T00:00:00'):new Date(now.getTime()-7*86400000),
      end:endRaw?new Date(endRaw+'T23:59:59'):new Date(now.getTime()+7*86400000)
    };
  }
  if(postDirection==='past'){
    return {start:new Date(now.getTime()-postRangeDays*86400000),end:new Date(now.getTime()-1)};
  }
  return {start:now,end:new Date(now.getTime()+postRangeDays*86400000)};
}

function normalizeLocalPost(p){
  const bucket=schedulePostBucket(p);
  const distribution=(p.distributions||[]).find(x=>x.platform==='facebook')||{};
  const publishedConfirmed=bucket==='published';
  return {
    source:'local',id:p.id,post:p,bucket,
    at:publishedConfirmed?(p.published_at||p.publish_at||null):(p.publish_at||p.published_at||null),
    title:p.title||p.caption||'Post',
    caption:p.caption||'',
    image_url:(p.assets||[])[0]?.id?'/api/assets/'+p.assets[0].id+'/preview':'',
    permalink:distribution.permalink||'',
    metrics:null
  };
}

function normalizeHistoryPost(h){
  return {
    source:'meta',id:'meta-'+h.id,post:null,bucket:'published',
    at:h.published_at,title:(h.caption||'Post Facebook').split('\n')[0]||'Post Facebook',
    caption:h.caption||'',image_url:h.image_url||'',permalink:h.permalink||'',
    external_id:h.external_id||'',
    metrics:{likes:h.likes,comments:h.comments,shares:h.shares,views:h.views,reach:h.reach}
  };
}

function mergedPostManagerRows(){
  const local=(state.posts||[]).filter(p=>p.status!=='WAITING_FOR_HUMAN'&&p.status!=='REJECTED'&&p.status!=='ARCHIVED'&&p.status!=='CANCELLED').map(normalizeLocalPost);
  const knownRemote=new Set(local.flatMap(x=>(x.post?.distributions||[]).map(d=>String(d.remote_id||'')).filter(Boolean)));
  const history=(postHistoryCache||[]).filter(x=>!knownRemote.has(String(x.external_id||''))).map(normalizeHistoryPost);
  return [...local,...history];
}

window.renderScheduleList=function(){
  const root=document.getElementById('scheduleList'),summary=document.getElementById('scheduleRangeSummary'),stats=document.getElementById('scheduleStats');
  if(!root)return;
  const {start,end}=postManagerBounds();
  const filter=document.getElementById('scheduleStatusFilter')?.value||'all';
  const rows=mergedPostManagerRows().filter(row=>{
    if(postDirection==='future'&&row.bucket==='published')return false;
    if(postDirection==='past'&&row.bucket!=='published'&&row.bucket!=='problem')return false;
    if(filter!=='all'&&row.bucket!==filter)return false;
    if(row.bucket==='unscheduled')return filter==='unscheduled'||(filter==='all'&&postDirection==='future');
    if(!row.at)return false;
    const at=new Date(row.at);return at>=start&&at<=end;
  }).sort((a,b)=>postDirection==='past'?new Date(b.at||0)-new Date(a.at||0):new Date(a.at||0)-new Date(b.at||0));

  const fmt=d=>new Intl.DateTimeFormat('pl-PL',{day:'2-digit',month:'short',year:'numeric'}).format(d);
  if(summary)summary.textContent=fmt(start)+' – '+fmt(end)+' · '+rows.length+' postów';

  const published=rows.filter(x=>x.bucket==='published');
  const metric=(key)=>published.reduce((sum,x)=>sum+Number(x.metrics?.[key]||0),0);
  if(stats){
    stats.innerHTML=[
      ['Posty',rows.length],
      ['Zaplanowane',rows.filter(x=>x.bucket==='scheduled').length],
      ['Opublikowane',published.length],
      ['Wymaga uwagi',rows.filter(x=>x.bucket==='problem').length],
      ['Reakcje',metric('likes')||'—'],
      ['Komentarze',metric('comments')||'—'],
      ['Udostępnienia',metric('shares')||'—'],
      ['Zasięg',metric('reach')||'—']
    ].map(x=>'<article><span>'+esc(String(x[0]))+'</span><strong>'+esc(Number.isFinite(x[1])?Number(x[1]).toLocaleString('pl-PL'):String(x[1]))+'</strong></article>').join('');
  }
  if(!rows.length){root.innerHTML='<div class="schedule-empty">Brak postów w wybranym zakresie.</div>';return;}
  root.innerHTML=rows.map(row=>{
    const when=row.at?new Intl.DateTimeFormat('pl-PL',{dateStyle:'medium',timeStyle:'short'}).format(new Date(row.at)):'Bez terminu';
    const thumb=row.image_url?'<img src="'+esc(row.image_url)+'" alt="" loading="lazy">':'<div class="schedule-thumb-placeholder">•</div>';
    const metrics=row.metrics?'<span class="schedule-metrics">'+
      (row.metrics.reach!=null?'<b>'+Number(row.metrics.reach).toLocaleString('pl-PL')+'</b> zasięg':'')+
      (row.metrics.views!=null?'<b>'+Number(row.metrics.views).toLocaleString('pl-PL')+'</b> wyśw.':'')+
      (row.metrics.likes!=null?'<b>'+Number(row.metrics.likes).toLocaleString('pl-PL')+'</b> reakcje':'')+
      '</span>':'';
    const click=row.source==='local'?'onclick="openDailyPost('+row.id+')"':(row.permalink?'onclick="window.open(\''+esc(row.permalink)+'\',\'_blank\')"':'');
    return '<button class="schedule-row status-'+row.bucket+'" type="button" '+click+'>'+
      '<span class="schedule-thumb">'+thumb+'</span>'+
      '<span class="schedule-main"><strong>'+esc(row.title.slice(0,150))+'</strong><small>'+esc(row.caption.slice(0,150))+'</small>'+metrics+'</span>'+
      '<span class="schedule-when">'+esc(when)+'</span>'+
      '<span class="schedule-status-badge '+row.bucket+'">'+esc(termStatusLabel(row.bucket,row.post?.status))+'</span>'+
    '</button>';
  }).join('');
};

async function loadPostHistory(force=false){
  if(postHistoryProfileId!==state.profileId){postHistoryCache=[];postHistoryProfileId=state.profileId;}
  if(postHistoryCache.length&&!force)return;
  try{
    postHistoryCache=await api('/api/facebook/'+encodeURIComponent(state.profileId)+'/history?limit=5000');
    postHistoryProfileId=state.profileId;
  }catch(e){console.warn('Post history unavailable',e);postHistoryCache=[];}
}

async function syncPostHistory(){
  const btn=document.getElementById('scheduleHistorySync');if(btn){btn.disabled=true;btn.textContent='Pobieram…';}
  try{
    let after='';let guard=0;
    do{
      const result=await api('/api/facebook/'+encodeURIComponent(state.profileId)+'/history/sync?limit=100'+(after?'&after='+encodeURIComponent(after):''),{method:'POST'});
      after=result.next_cursor||'';guard++;
    }while(after&&guard<20);
    postHistoryCache=[];postHistoryProfileId=state.profileId;
    await loadPostHistory(true);
    window.renderScheduleList?.();
    toast('Historia Meta odświeżona');
  }catch(e){window.showError?.(e,{title:'Nie udało się pobrać historii Meta',context:'Terminarz / Posty'});}
  finally{if(btn){btn.disabled=false;btn.textContent='Odśwież dane z Meta';}}
}

function setTerminarzTab(name){
  document.querySelectorAll('[data-terminarz-tab]').forEach(x=>x.classList.toggle('active',x.dataset.terminarzTab===name));
  document.getElementById('terminarzCalendarPane')?.classList.toggle('active',name==='calendar');
  document.getElementById('terminarzPostsPane')?.classList.toggle('active',name==='posts');
  if(name==='posts'){loadPostHistory().then(()=>window.renderScheduleList?.());}
}

function bindScheduleControls(){
  const today=new Date(),past=new Date(today.getTime()-30*86400000),future=new Date(today.getTime()+30*86400000);
  const key=d=>localDateKey(d);
  const startInput=document.getElementById('postRangeStart'),endInput=document.getElementById('postRangeEnd');
  if(startInput&&!startInput.value)startInput.value=key(past);
  if(endInput&&!endInput.value)endInput.value=key(future);

  document.querySelectorAll('[data-terminarz-tab]').forEach(btn=>btn.addEventListener('click',()=>setTerminarzTab(btn.dataset.terminarzTab||'calendar')));
  document.querySelectorAll('[data-calendar-mode]').forEach(btn=>btn.addEventListener('click',async()=>{
    calendarMode=btn.dataset.calendarMode||'7';
    document.querySelectorAll('[data-calendar-mode]').forEach(x=>x.classList.toggle('active',x===btn));
    await loadCalendarRange();
  }));
  document.querySelectorAll('[data-post-direction]').forEach(btn=>btn.addEventListener('click',async()=>{
    postDirection=btn.dataset.postDirection||'future';
    document.querySelectorAll('[data-post-direction]').forEach(x=>x.classList.toggle('active',x===btn));
    const custom=document.getElementById('postCustomRange');if(custom)custom.hidden=postDirection!=='custom';
    const presets=document.getElementById('postRangeTabs');if(presets)presets.hidden=postDirection==='custom';
    if(postDirection==='past')await loadPostHistory();
    window.renderScheduleList?.();
  }));
  document.querySelectorAll('[data-post-range]').forEach(btn=>btn.addEventListener('click',()=>{
    postRangeDays=Number(btn.dataset.postRange||7);
    document.querySelectorAll('[data-post-range]').forEach(x=>x.classList.toggle('active',x===btn));
    window.renderScheduleList?.();
  }));
  const activateCustom=()=>{
    postDirection='custom';setTerminarzTab('posts');
    document.querySelectorAll('[data-post-direction]').forEach(x=>x.classList.toggle('active',x.dataset.postDirection==='custom'));
    const custom=document.getElementById('postCustomRange');if(custom)custom.hidden=false;
    const presets=document.getElementById('postRangeTabs');if(presets)presets.hidden=true;
    window.renderScheduleList?.();
  };
  startInput?.addEventListener('change',activateCustom);
  endInput?.addEventListener('change',activateCustom);
  document.getElementById('scheduleStatusFilter')?.addEventListener('change',()=>window.renderScheduleList?.());
  document.getElementById('scheduleHistorySync')?.addEventListener('click',syncPostHistory);
}
document.addEventListener('DOMContentLoaded',bindScheduleControls);

function sameClockOnDate(originalValue,dateKey){
  const raw=String(originalValue||'');
  const match=raw.match(/T(\d{2}):(\d{2})(?::(\d{2}))?/);
  if(match) return dateKey+'T'+match[1]+':'+match[2]+':'+(match[3]||'00');
  const d=new Date(originalValue);
  const hh=String(d.getHours()).padStart(2,'0');
  const mm=String(d.getMinutes()).padStart(2,'0');
  const ss=String(d.getSeconds()).padStart(2,'0');
  return dateKey+'T'+hh+':'+mm+':'+ss;
}
function defaultComposerTime(dateKey){
  const now=new Date();
  if(localDateKey(now)===dateKey){
    now.setMinutes(now.getMinutes()+30);
    now.setMinutes(Math.ceil(now.getMinutes()/5)*5,0,0);
    const hh=String(now.getHours()).padStart(2,'0'),mm=String(now.getMinutes()).padStart(2,'0');
    return dateKey+'T'+hh+':'+mm;
  }
  return dateKey+'T12:00';
}
function bindCalendarDragDrop(root){
  let payload=null;
  const backlog=document.getElementById('calendarBacklog');
  const draggables=[
    ...root.querySelectorAll('.calendar-item[draggable="true"]'),
    ...(backlog?[...backlog.querySelectorAll('.calendar-backlog-item[draggable="true"]')]:[])
  ];
  draggables.forEach(el=>{
    el.addEventListener('dragstart',e=>{
      payload={kind:el.dataset.kind,id:Number(el.dataset.id),at:el.dataset.at||'',source:el.dataset.source||'calendar'};
      el.classList.add('dragging');
      e.dataTransfer.effectAllowed='move';
      try{e.dataTransfer.setData('text/plain',JSON.stringify(payload));}catch(_){}
    });
    el.addEventListener('dragend',()=>{
      el.classList.remove('dragging');
      root.querySelectorAll('[data-date].drag-over').forEach(x=>x.classList.remove('drag-over'));
      payload=null;
    });
  });
  root.querySelectorAll('[data-date]').forEach(day=>{
    day.addEventListener('click',e=>{
      if(payload||e.target.closest('.calendar-item,.calendar-more-details'))return;
      window.openPostComposer?.({scheduledFor:defaultComposerTime(day.dataset.date)});
    });
    day.addEventListener('dragover',e=>{e.preventDefault();day.classList.add('drag-over');if(e.dataTransfer)e.dataTransfer.dropEffect='move';});
    day.addEventListener('dragleave',()=>day.classList.remove('drag-over'));
    day.addEventListener('drop',async e=>{
      e.preventDefault();day.classList.remove('drag-over');
      let moved=payload?{...payload}:null;
      if(!moved){
        try{moved=JSON.parse(e.dataTransfer?.getData('text/plain')||'null');}catch(_){}
      }
      if(!moved)return;
      const fromBacklog=moved.source==='backlog';
      const nextAt=(fromBacklog?defaultComposerTime(day.dataset.date):sameClockOnDate(moved.at,day.dataset.date)).slice(0,16);
      if(fromBacklog&&moved.kind==='post')await window.openDailyPost(moved.id);
      else window.openCalendarDetail(moved.kind,moved.id);
      const picker=document.getElementById('calendarPostDate');
      if(picker){picker.value=nextAt;picker.focus();}
    });
  });
}
window.openDailyPost=async function(id){
  try{
    const post=await api('/api/posts/'+id);
    if(post.profile_id!==state.profileId)return;
    state.posts=state.posts.filter(p=>p.id!==id).concat([post]);
    if(!state.calendar)state.calendar={items:[]};
    state.calendar.items=state.calendar.items.filter(x=>!(x.kind==='post'&&x.id===id));
    state.calendar.items.push({kind:'post',id,post_id:id,at:post.publish_at||post.created_at,
      theme:post.title||'Post',platform:'facebook',format:post.format,status:post.status});
    window.openCalendarDetail('post',id);
  }catch(err){window.showError?.(err,{title:'Nie udało się otworzyć posta',context:'Kalendarz'});}
};
window.openCalendarDetail=function(kind,id){
  const matches=x=>x.kind===kind&&Number(x.id)===Number(id);
  const item=calendarRangeItems.find(matches)||(state.calendar?.items||[]).find(matches); if(!item)return;
  const post=item.post_id?state.posts.find(p=>p.id===item.post_id):null;
  const assets=post?.assets||[];
  const preview=assets.length?'<div class="calendar-detail-media">'+assets.map(a=>'<img src="/api/assets/'+a.id+'/preview" alt="'+esc(a.filename)+'">').join('')+'</div>':'<div class="calendar-detail-empty">'+(post?.format==='text'?'Post tekstowy':'Materiał jest jeszcze w produkcji albo nie został przypisany.')+'</div>';
  const copy=post?.caption?'<div class="calendar-detail-section"><span>Copy</span><p>'+esc(post.caption)+'</p></div>':'';
  const root=document.getElementById('calendarDrawerContent'); if(!root)return;
  const canManage=!!post;
  const distribution=post?.distributions?.find(x=>x.platform==='facebook');
  const blocked=['UNKNOWN','PUBLISHING','PUBLISHED'].includes(distribution?.state);
  const syncText=distribution?.error||(post?.meta_scheduled?'Zaplanowany na Facebooku':'Plan lokalny / treść oczekująca na publikację');
  const timeValue=String(post?(post.publish_at||''):(item.at||'')).slice(0,16);
  const actions=canManage?'<div class="calendar-manage-post"><label>Termin i godzina <input type="datetime-local" id="calendarPostDate" value="'+esc(timeValue)+'"></label>'+
    '<div class="calendar-manage-actions">'+
    (!blocked&&post.status==='WAITING_FOR_HUMAN'?'<button class="button secondary" data-calendar-action="reschedule">Zapisz plan lokalny</button>':'')+
    (!blocked&&['SCHEDULED','APPROVED'].includes(post.status)?'<button class="button secondary" data-calendar-action="reschedule">Zaplanuj / zmień termin</button><button class="button primary" data-calendar-action="publish">Opublikuj teraz</button>':'')+
    (!blocked?'<button class="button danger" data-calendar-action="cancel">Usuń z planu</button>':'')+

    (!blocked&&!distribution?.remote_id?'<button class="button secondary" data-calendar-action="save">Zapisz treść do Review</button><button class="button secondary" data-calendar-action="reject">Odrzuć</button>':'')+
    '<button class="button secondary" data-calendar-action="duplicate">Duplikuj do Review</button>'+
    (!['REMOTE_SCHEDULED','UNKNOWN','PUBLISHING'].includes(distribution?.state)?'<button class="button secondary" data-calendar-action="archive">Archiwizuj</button>':'')+
    '</div>'+(!blocked&&!distribution?.remote_id?'<label>Treść<textarea id="dailyPostCopy" rows="5">'+esc(post.caption||'')+'</textarea></label>':'')+'<p id="calendarPostActionStatus" role="status">'+esc(syncText)+'</p>'+
    (distribution?.reconciled_at?'<p>Ostatnia synchronizacja: '+esc(fmtDate(distribution.reconciled_at+'Z'))+'</p>':'')+
    (String(distribution?.permalink||'').startsWith('https://')?'<a href="'+esc(distribution.permalink)+'" target="_blank" rel="noopener noreferrer">Otwórz na Facebooku ↗</a>':'')+
    (distribution?.account_id?'<p>Strona: '+esc(distribution.account_id)+' · '+esc(dailyStateLabel(distribution.state))+'</p>':'')+'</div>':(item.kind==='slot'?'<div class="calendar-manage-post"><label>Termin planu lokalnego<input type="datetime-local" id="calendarPostDate" value="'+esc(timeValue)+'"></label><button class="button secondary" id="calendarSlotSave">Zapisz termin</button><p id="calendarSlotStatus" role="status"></p></div>':'');

  root.innerHTML=preview+'<div class="asset-detail-body"><div class="asset-detail-title"><div><span class="eyebrow">'+esc(item.platform||'CONTENT OS')+'</span><h3>'+esc(item.theme||'Post')+'</h3></div><span class="asset-state '+statusClass(item.status)+'">'+esc(dailyStateLabel(item.status))+'</span></div>'+
  '<div class="asset-detail-kpis"><article><span>Termin</span><strong>'+esc(post&&!post.publish_at?'Bez terminu':new Intl.DateTimeFormat('pl-PL',{dateStyle:'medium',timeStyle:'short'}).format(new Date(item.at)))+'</strong></article><article><span>Format</span><strong>'+esc(item.format||'—')+'</strong></article><article><span>Cel</span><strong>'+esc(item.objective||'—')+'</strong></article></div>'+
  copy+'<div class="calendar-detail-section"><span>Stan treści</span><p>'+esc(dailyStateLabel(post?.review_state||item.status))+'</p></div>'+
  (item.lane?'<div class="calendar-detail-section"><span>Strategia</span><p>Lane: '+esc(item.lane)+'</p></div>':'')+
  actions+'</div>';
  if(canManage){
    root.querySelectorAll('[data-calendar-action]').forEach(button=>button.addEventListener('click',async()=>{
      const action=button.dataset.calendarAction, status=document.getElementById('calendarPostActionStatus');
      const current=state.posts.find(p=>p.id===post.id);
      if(!current||current.profile_id!==state.profileId){toast('Zmieniono profil, odśwież kalendarz');return;}
      if(action==='cancel'&&!confirm('Usunąć ten post z planu Content OS? Materiał i copy pozostaną w historii.'))return;
      if(action==='publish'&&!confirm('Opublikować teraz na Facebooku? To jest rzeczywiste działanie.'))return;
      const at=document.getElementById('calendarPostDate')?.value;
      if(action==='reschedule'&&!at){status.textContent='Wybierz datę i godzinę.';return;}
      button.disabled=true;
      try{
        const fresh=await api('/api/posts/'+post.id);
        if(fresh.profile_id!==state.profileId)throw new Error('Nieprawidłowy profil.');
        if(['save','reject','duplicate','archive'].includes(action)){
          if(action==='save')await api('/api/posts/'+post.id,{method:'PATCH',body:JSON.stringify({caption:document.getElementById('dailyPostCopy').value})});
          else if(action==='reject')await api('/api/posts/'+post.id+'/status',{method:'PATCH',body:JSON.stringify({status:'REJECTED'})});
          else await api('/api/posts/'+post.id+'/'+action,{method:'POST'});
          window.closeCalendarDetail();await refresh();toast('Zapisano');return;
        }
        const endpoint=action==='reschedule'?'/reschedule':action==='publish'?'/publish-now':'/cancel';
        const method=action==='reschedule'?'PATCH':'POST';
        const response=await api('/api/posts/'+post.id+endpoint,{
          method,
          ...(action==='reschedule'?{body:JSON.stringify({scheduled_for:at})}:{})
        });
        if(action==='publish'&&!response.ok)throw new Error('Facebook nie potwierdził publikacji. Sprawdź stan i próby wysyłki przed ponowieniem.');
        window.closeCalendarDetail();
        await refresh();
        toast(action==='cancel'?'Usunięto z planu':action==='publish'?'Opublikowano':'Termin zmieniony');
      }catch(err){status.textContent='Operacja zatrzymana.';window.showError?.(err,{title:'Nie udało się wykonać operacji na poście',context:'Kalendarz'});await refresh().catch(()=>{});}
      finally{button.disabled=false;}
    }));
  }
  root.querySelector('#calendarSlotSave')?.addEventListener('click',async()=>{
    const button=root.querySelector('#calendarSlotSave');button.disabled=true;
    try{
      await api('/api/slots/'+item.id+'/schedule',{method:'PATCH',body:JSON.stringify({scheduled_for:document.getElementById('calendarPostDate').value})});
      window.closeCalendarDetail();await refresh();
    }catch(err){root.querySelector('#calendarSlotStatus').textContent='Operacja zatrzymana.';window.showError?.(err,{title:'Nie udało się zmienić terminu',context:'Kalendarz'});}
    finally{button.disabled=false;}
  });
  document.getElementById('calendarModal')?.classList.add('open');
  document.getElementById('calendarModal')?.setAttribute('aria-hidden','false');
};
window.closeCalendarDetail=function(){
  document.getElementById('calendarModal')?.classList.remove('open');
  document.getElementById('calendarModal')?.setAttribute('aria-hidden','true');
};
window.openTrendDetail=function(index){
  const trend=(state.trends?.items||[])[index]; if(!trend)return;
  const root=document.getElementById('trendDrawerContent'); if(!root)return;
  const directionIcon=trend.direction==='rising'?'↑':trend.direction==='cooling'?'↓':'→';
  const observed=trend.latest_observed_at?new Intl.DateTimeFormat('pl-PL',{dateStyle:'medium',timeStyle:'short'}).format(new Date(trend.latest_observed_at)):'—';
  const evidence=(trend.evidence||[]).map(x=>{
    const when=x.observed_at?new Intl.DateTimeFormat('pl-PL',{dateStyle:'short',timeStyle:'short'}).format(new Date(x.observed_at)):'—';
    const link=x.url?'<a href="'+esc(x.url)+'" target="_blank" rel="noopener">źródło ↗</a>':'';
    return '<div class="trend-evidence-row"><div><strong>'+esc(x.source||'research')+'</strong><span>'+esc(x.type||'signal')+' · '+esc(when)+'</span></div><div><span>score '+(x.score==null?'—':Number(x.score).toFixed(1))+'</span>'+link+'</div></div>';
  }).join('');
  root.innerHTML='<div class="asset-detail-body"><span class="eyebrow">TREND ENGINE</span>'+
    '<div class="trend-detail-title-row"><h2 class="trend-detail-title">'+esc(trend.topic||'Trend')+'</h2><span class="trend-status '+String(trend.status||'').toLowerCase()+'">'+esc(trend.status||'WATCH')+' '+directionIcon+'</span></div>'+
    '<p class="trend-detail-summary">Ocena deterministyczna na podstawie świeżości, momentum i niezależnych źródeł. LLM nie ustala statusu trendu.</p>'+
    '<div class="asset-detail-kpis"><article><span>Trend Score</span><strong>'+Number(trend.trend_score||0).toFixed(0)+'/100</strong></article><article><span>Pewność</span><strong>'+Math.round(Number(trend.confidence||0)*100)+'%</strong></article><article><span>Źródła</span><strong>'+Number(trend.source_count||0)+'</strong></article></div>'+
    '<div class="trend-detail-source"><span>Ostatni sygnał</span><strong>'+esc(observed)+'</strong></div>'+
    '<div class="asset-detail-section"><span>Źródła</span><p>'+esc((trend.sources||[]).join(' · ')||'brak')+'</p></div>'+
    '<div class="asset-detail-section"><span>Evidence</span><div class="trend-evidence-list">'+(evidence||'<p>Brak szczegółowych dowodów.</p>')+'</div></div>'+
  '</div>';
  document.getElementById('trendModal')?.classList.add('open');
  document.getElementById('trendModal')?.setAttribute('aria-hidden','false');
};
window.closeTrendDetail=function(){
  document.getElementById('trendModal')?.classList.remove('open');
  document.getElementById('trendModal')?.setAttribute('aria-hidden','true');
};
window.renderAnalyticsContent=function(){
  const root=document.getElementById('analyticsContentRanking');
  const filter=document.getElementById('analyticsPlatformFilter');
  const context=document.getElementById('analyticsContentContext');
  if(!root||!filter)return;
  const items=state.analytics?.top_content||[];
  const platforms=[...new Set(items.map(x=>String(x.platform||'').trim()).filter(Boolean))].sort();
  const selected=filter.value;
  filter.innerHTML='<option value="all">Wszystkie platformy</option>'+
    platforms.map(p=>'<option value="'+esc(p)+'">'+esc(p)+'</option>').join('');
  filter.value=platforms.includes(selected)?selected:'all';
  filter.disabled=!platforms.length;
  filter.onchange=()=>window.renderAnalyticsContent?.();
  const rows=filter.value==='all'?items:items.filter(x=>x.platform===filter.value);
  const value=n=>n==null?'—':Number(n).toLocaleString('pl-PL');
  const formattedDate=raw=>{
    const date=raw?new Date(raw):null;
    return date&&!Number.isNaN(date.getTime())
      ?new Intl.DateTimeFormat('pl-PL',{day:'2-digit',month:'short',year:'numeric'}).format(date)
      :'Data niedostępna';
  };
  if(context)context.textContent=items.length
    ?rows.length+' publikacji z dostępnymi danymi · ranking wg wyświetleń, następnie zasięgu'
    :'Brak wystarczających danych o wynikach pojedynczych publikacji.';
  root.innerHTML=rows.length?rows.map((item,index)=>{
    const postId=Number(item.post_id);
    const linked=Number.isInteger(postId)&&postId>0;
    const assetId=Number(item.asset_id);
    const thumb=Number.isInteger(assetId)&&assetId>0
      ?'<img src="/api/assets/'+assetId+'/preview" alt="" loading="lazy">'
      :'<span class="analytics-content-placeholder" aria-hidden="true">▧</span>';
    const metrics=item.metrics||{};
    const inner='<span class="analytics-content-rank">'+(index+1)+'</span>'+
      '<span class="analytics-content-media">'+thumb+'</span>'+
      '<span class="analytics-content-info"><strong>'+esc(item.title||'Opublikowana treść')+'</strong>'+
        '<small>'+esc(item.platform||'Platforma nieznana')+' · '+esc(item.format||'Format nieznany')+' · '+esc(formattedDate(item.published_at))+'</small></span>'+
      '<span class="analytics-content-metrics"><span><b>'+esc(value(metrics.views))+'</b> wyśw.</span>'+
      '<span><b>'+esc(value(metrics.reach))+'</b> zasięg</span>'+
      '<span><b>'+esc(value(metrics.likes))+'</b> reakcje</span></span>';
    return linked
      ?'<button type="button" class="analytics-content-row" onclick="openDailyPost('+postId+')">'+inner+'</button>'
      :'<article class="analytics-content-row">'+inner+'</article>';
  }).join(''):'<div class="analytics-content-empty"><strong>Brak danych dla tego zakresu</strong><p>Po synchronizacji platformy pojawią się tu publikacje, dla których dostępne są rzeczywiste metryki.</p></div>';
};

window.renderAnalyticsDashboard=function(){
  const data=state.analytics;if(!data)return;
  window.renderAnalyticsContent?.();
  const insight=document.getElementById('analyticsInsight');
  if(insight){
    const s=data.strategy||{},themes=data.top_themes||[];
    const top=themes[0];
    const coverage=Number(data.calendar_coverage_days||0);
    let title='System zbiera dane';
    let detail='Gdy pojawi się więcej wyników, Strategy Engine zacznie mocniej różnicować tematy, formaty i tempo publikacji.';
    if(top){
      title='Najmocniejszy kierunek: '+String(top.theme||'—');
      detail='To obecnie najsilniejszy temat w danych z ostatnich 90 dni. '+(coverage<21?'Kalendarz ma tylko '+coverage+' dni pokrycia, więc system powinien uzupełnić plan.':'Kalendarz ma '+coverage+' dni pokrycia.');
    }else if(Number(s.posts_per_week||0)>0){
      title='Aktualne tempo: '+Number(s.posts_per_week||0).toLocaleString('pl-PL')+' / tydzień';
      detail='Strategy Engine ma już aktywne tempo publikacji, ale potrzebuje więcej danych o wynikach tematów.';
    }
    insight.innerHTML='<span class="eyebrow">WNIOSEK AI</span><strong>'+esc(title)+'</strong><p>'+esc(detail)+'</p>';
  }
  const businessPanel=document.getElementById('businessAnalyticsPanel');
  const businessRoot=document.getElementById('businessAnalytics');
  if(businessPanel&&businessRoot){
    const business=data.business||{},funnel=business.funnel||{},revenue=business.revenue_by_currency||{};
    const profile=(state.profiles||[]).find(p=>p.id===state.profileId);
    const show=state.profileId==='modelka'||profile?.profile_type==='creator';
    businessPanel.hidden=!show;
    if(show){
      const steps=[
        ['Profile visits',funnel.PROFILE_VISIT||0],
        ['Link clicks',funnel.LINK_CLICK||0],
        ['Monetization visits',funnel.MONETIZATION_VISIT||0],
        ['Free follows',funnel.FREE_FOLLOW||0],
        ['Paid subs',funnel.PAID_SUB||0],
        ['DM',funnel.DM||0],
        ['PPV',funnel.PPV_PURCHASE||0],
        ['Customs',funnel.CUSTOM_PURCHASE||0]
      ];
      const revenueText=Object.keys(revenue).length?Object.entries(revenue).map(([cur,val])=>Number(val).toLocaleString('pl-PL',{maximumFractionDigits:2})+' '+cur).join(' · '):'0 USD';
      businessRoot.innerHTML=
        '<div class="business-funnel">'+steps.map((x,i)=>'<article><span>'+esc(x[0])+'</span><strong>'+Number(x[1]).toLocaleString('pl-PL')+'</strong><small>'+(i<steps.length-1?'↓':'')+'</small></article>').join('')+'</div>'+
        '<div class="business-revenue"><article><span>Revenue</span><strong>'+esc(revenueText)+'</strong></article><article><span>Revenue / 1000 views</span><strong>'+Number(business.revenue_per_1000_views_usd||0).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+' USD</strong></article><article><span>Zdarzenia</span><strong>'+Number(business.events||0).toLocaleString('pl-PL')+'</strong></article></div>';
    }
  }
  const k=data.kpis||{},root=document.getElementById('analyticsKpis');
  if(root)root.innerHTML=[
    ['Wyświetlenia',k.views||0],['Zasięg',k.reach||0],['Śr. views / post',k.avg_views||0],['Zapisania',k.saves||0]
  ].map(x=>'<article><span>'+esc(x[0])+'</span><strong>'+Number(x[1]).toLocaleString('pl-PL')+'</strong></article>').join('');
  const strategy=document.getElementById('strategySummary');
  if(strategy){
    const s=data.strategy||{},mix=s.format_mix||{},coverage=data.calendar_coverage_days||0;
    const formats=Object.entries(mix).sort((a,b)=>b[1]-a[1]).map(([k,v])=>'<span>'+esc(k)+' '+Math.round(Number(v||0)*100)+'%</span>').join('');
    const experiment=(s.weekly_targets||[]).length?'test: '+s.weekly_targets.join(' → ')+' / tydz.':esc(s.frequency_confidence||'brak danych');
    strategy.innerHTML='<article><span>Tempo AI</span><strong>'+Number(s.posts_per_week||0).toLocaleString('pl-PL')+' / tydz.</strong><small>'+experiment+'</small></article>'+
      '<article><span>Cel / 30 dni</span><strong>'+Number(s.target_posts||0).toLocaleString('pl-PL')+'</strong><small>postów</small></article>'+
      '<article><span>Pokrycie kalendarza</span><strong>'+coverage+' dni</strong><small>'+(coverage>=21?'OK':'do uzupełnienia')+'</small></article>'+
      '<article class="strategy-formats"><span>Miks formatów</span><div>'+formats+'</div><small>'+esc(s.format_confidence||'low')+' confidence</small></article>';
  }
  const evidence=document.getElementById('strategyEvidence');
  if(evidence){
    const s=data.strategy||{};
    const trials=(s.frequency_trials||[]).map(x=>'<span class="evidence-chip">'+esc(x.posts_per_week+' / tydz · '+x.weeks+' tyg · score '+Number(x.median_total_outcome||0).toFixed(0))+'</span>').join('');
    const themes=(s.top_themes||[]).map(x=>{
      const source=(x.sources||[]).join(', ')||'owned data';
      const status=String(x.trend_status||'NOT_TRENDING');
      const trend=status==='NOT_TRENDING'?'trend —':'trend '+Number(x.market_score||0).toFixed(0)+'/100 · '+status+(x.trend_confirmed?'':' · niepotw.');
      return '<div class="evidence-row"><div><strong>'+esc(x.theme||'')+'</strong><span>'+esc(source)+'</span></div><div class="evidence-metrics"><span>perf '+Number(x.performance_score||0).toFixed(2)+'</span><span>'+esc(trend)+'</span><span>feedback '+Number(x.feedback_score||0).toFixed(1)+'</span></div></div>';
    }).join('');
    const formats=(s.format_performance||[]).map(x=>'<span class="evidence-chip">'+esc(x.format)+' · n='+Number(x.samples||0)+' · med '+Number(x.median_outcome||0).toFixed(0)+'</span>').join('');
    const timing=(s.timing_slots||[]).slice(0,4).map(x=>'<span class="evidence-chip">dzień '+Number(x.weekday)+', '+String(x.hour).padStart(2,'0')+':00 · n='+Number(x.samples||0)+'</span>').join('');
    evidence.innerHTML=
      '<div class="evidence-block"><span class="evidence-title">Próby częstotliwości</span><div class="evidence-chips">'+(trials||'<span class="muted">Za mało danych</span>')+'</div></div>'+
      '<div class="evidence-block"><span class="evidence-title">Priorytety tematów</span><div class="evidence-rows">'+(themes||'<div class="muted">Brak rankingu</div>')+'</div></div>'+
      '<div class="evidence-block"><span class="evidence-title">Formaty</span><div class="evidence-chips">'+(formats||'<span class="muted">Brak danych</span>')+'</div></div>'+
      '<div class="evidence-block"><span class="evidence-title">Najlepsze sloty czasowe</span><div class="evidence-chips">'+(timing||'<span class="muted">Brak danych</span>')+'</div></div>';
  }
  const themes=document.getElementById('themeChart');
  if(themes){
    const rows=data.top_themes||[],max=Math.max(1,...rows.map(x=>(x.median_views||0)+(x.median_reach||0)+(x.median_engagement||0)));
    themes.innerHTML=rows.length?rows.map(x=>{
      const val=(x.median_views||0)+(x.median_reach||0)+(x.median_engagement||0),w=Math.max(3,Math.round(val/max*100));
      return '<div class="bar-row"><div class="bar-label"><strong>'+esc(x.theme)+'</strong><span>'+x.posts+' prób · med. views '+Number(x.median_views||0).toLocaleString('pl-PL')+'</span></div><div class="bar-track"><span style="width:'+w+'%"></span></div></div>';
    }).join(''):'<div class="empty">Brak wystarczających danych o tematach.</div>';
  }
  const weekly=document.getElementById('weeklyChart');
  if(weekly){
    const rows=data.weekly||[],max=Math.max(1,...rows.map(x=>x.views||x.reach||0));
    weekly.innerHTML=rows.length?rows.map(x=>{
      const val=x.views||x.reach||0,h=Math.max(4,Math.round(val/max*100));
      return '<div class="week-column" title="'+esc(x.week+' · '+val+' views/reach · '+x.posts+' postów')+'"><div class="week-bar"><span style="height:'+h+'%"></span></div><small>'+esc(x.week.replace(/^\d{4}-/,''))+'</small></div>';
    }).join(''):'<div class="empty">Brak tygodniowych danych.</div>';
  }
  const sig=document.getElementById('researchSignals');
  if(sig){
    const rows=data.signals||[];
    sig.innerHTML=rows.length?rows.map(x=>'<div class="signal-row"><div><strong>'+esc(x.topic)+'</strong><span>'+esc(x.source)+' · confidence '+Math.round((x.confidence||0)*100)+'%</span></div><div class="signal-score">'+(x.score==null?'—':Number(x.score).toFixed(1))+'</div></div>').join(''):'<div class="empty">Brak świeżych sygnałów researchu.</div>';
  }
  const radar=document.getElementById('trendRadar');
  const radarCount=document.getElementById('trendRadarCount');
  const trendRefresh=document.getElementById('trendRadarUpdated');
  if(radar){
    const trends=(state.trends?.items||[]).slice(0,8);
    if(radarCount)radarCount.textContent=trends.length+' trendów';
    if(trendRefresh){
      const generated=state.trends?.generated_at;
      trendRefresh.textContent=generated?'aktualizacja '+new Intl.DateTimeFormat('pl-PL',{timeStyle:'short'}).format(new Date(generated)):'brak aktualizacji';
    }
    radar.innerHTML=trends.length?trends.map((x,i)=>{
      const confidence=Math.round(Number(x.confidence||0)*100);
      const directionIcon=x.direction==='rising'?'↑':x.direction==='cooling'?'↓':'→';
      const cls=String(x.status||'WATCH').toLowerCase();
      const sources=(x.sources||[]).slice(0,3).join(' · ')||'research';
      return '<button class="trend-card '+cls+'" onclick="openTrendDetail('+i+')">'+
        '<div class="trend-card-head"><span class="trend-status '+cls+'">'+esc(x.status||'WATCH')+' '+directionIcon+'</span><span class="trend-score">'+Number(x.trend_score||0).toFixed(0)+'/100</span></div>'+
        '<strong>'+esc(x.topic||'Trend')+'</strong>'+
        '<p>'+esc(sources)+'</p>'+
        '<div class="trend-meta"><span>'+Number(x.source_count||0)+' źródła</span><span>'+confidence+'% confidence</span></div>'+
      '</button>';
    }).join(''):'<div class="analytics-empty-card"><strong>Brak potwierdzonych trendów</strong><span>Trend Engine nie ma jeszcze wystarczająco świeżych sygnałów dla tego profilu.</span></div>';
  }
  const impact=document.getElementById('strategyImpact');
  if(impact){
    const s=data.strategy||{};
    const themes=(s.top_themes||[]).slice(0,4);
    const formats=(s.format_performance||[]).slice(0,3);
    const rows=[];
    if(themes[0]){
      const status=String(themes[0].trend_status||'NOT_TRENDING');
      const trend=status==='NOT_TRENDING'?'trend —':'trend '+Number(themes[0].market_score||0).toFixed(0)+'/100 · '+status+(themes[0].trend_confirmed?'':' · niepotw.');
      rows.push({type:'theme',title:'Priorytet tematu',text:(themes[0].theme||'—'),note:'performance '+Number(themes[0].performance_score||0).toFixed(2)+' · '+trend});
    }
    if(s.posts_per_week){
      rows.push({type:'pace',title:'Tempo publikacji',text:Number(s.posts_per_week).toLocaleString('pl-PL')+' / tydzień',note:(s.frequency_confidence||'low')+' confidence'});
    }
    if(formats[0]){
      rows.push({type:'format',title:'Najmocniejszy format',text:formats[0].format||'—',note:'n='+Number(formats[0].samples||0)+' · med '+Number(formats[0].median_outcome||0).toFixed(0)});
    }
    const marketThemes=themes.filter(x=>Number(x.market_influence||0)>0);
    if(marketThemes[0]){
      const t=marketThemes[0], status=String(t.trend_status||'WATCH');
      rows.push({type:'trend',title:'Trend wpływa na plan',text:t.theme||'—',note:'Trend Score '+Number(t.market_score||0).toFixed(0)+'/100 · '+status+(t.trend_confirmed?' · potwierdzony':' · niepotwierdzony')+' · źródła: '+((t.sources||[]).join(', ')||'research')});
    }
    impact.innerHTML=rows.length?rows.map(x=>'<div class="impact-row '+x.type+'"><span class="impact-dot"></span><div><span>'+esc(x.title)+'</span><strong>'+esc(x.text)+'</strong><small>'+esc(x.note)+'</small></div></div>').join(''):'<div class="analytics-empty-card"><strong>Strategia jeszcze się uczy</strong><span>Gdy pojawi się więcej danych, zobaczysz tutaj konkretne zmiany wynikające z trendów i performance.</span></div>';
  }
};
async function moveCalendar(delta){
  if(calendarMode==='month'){
    calendarCursor.setMonth(calendarCursor.getMonth()+delta,1);
  }else{
    calendarCursor.setDate(calendarCursor.getDate()+delta*(calendarMode==='14'?14:7));
  }
  await loadCalendarRange();
}
window.refreshTerminarzCalendar=loadCalendarRange;
document.addEventListener('DOMContentLoaded',()=>{
  document.getElementById('calendarPrev')?.addEventListener('click',()=>moveCalendar(-1).catch(e=>window.showError?.(e,{title:'Nie udało się zmienić zakresu kalendarza',context:'Terminarz / Kalendarz'})));
  document.getElementById('calendarNext')?.addEventListener('click',()=>moveCalendar(1).catch(e=>window.showError?.(e,{title:'Nie udało się zmienić zakresu kalendarza',context:'Terminarz / Kalendarz'})));
  document.getElementById('calendarToday')?.addEventListener('click',async()=>{
    calendarCursor=new Date();calendarCursor.setHours(12,0,0,0);
    await loadCalendarRange();
  });
});
})();
