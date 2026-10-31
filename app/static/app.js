const initialNow=new Date();
const initialMonth=`${initialNow.getFullYear()}-${String(initialNow.getMonth()+1).padStart(2,'0')}-01`;
const state = { profiles: [], profileId: 'michal', posts: [], assets: [], review: [], calendar: null, analytics: null, calendarMonth: initialMonth, chat: [], aiStatus: null, integrations: [], readiness: null, health: null, bootstrap: null, publicationUnknown: [], sessions: [], policy: null };
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const fmtDate = (v) => v ? new Intl.DateTimeFormat('pl-PL',{dateStyle:'medium',timeStyle:'short'}).format(new Date(v)) : 'bez terminu';

async function api(url, options={}) {
  const res = await fetch(url, {headers:{'Content-Type':'application/json',...(options.headers||{})},...options});
  if(!res.ok) {
    let message = await res.text();
    try { const j=JSON.parse(message); message=j.detail||message; } catch(_) {}
    throw new Error(message);
  }
  return res.status===204 ? null : res.json();
}
function toast(msg){ const el=$('#toast'); el.textContent=msg; el.classList.add('show'); setTimeout(()=>el.classList.remove('show'),2600); }

function applyTheme(name){
  const allowed=['soft-ember','sage-berry','terracotta-calm','indigo-mist'];
  const theme=allowed.includes(name)?name:'soft-ember';
  document.documentElement.dataset.theme=theme;
  try{localStorage.setItem('contentOsTheme',theme);}catch(_){}
  $$$('#themePicker [data-theme-choice]').forEach(b=>b.classList.toggle('active',b.dataset.themeChoice===theme));
}
async function init(){
  let savedTheme='soft-ember';
  try{savedTheme=localStorage.getItem('contentOsTheme')||savedTheme;}catch(_){}
  applyTheme(savedTheme);
  [state.profiles, state.aiStatus] = await Promise.all([api('/api/profiles'), api('/api/ai/status')]);
  const select=$('#profileSelect');
  select.innerHTML=state.profiles.map(p=>`<option value="${p.id}">${p.name}</option>`).join('');
  select.value=state.profileId;
  select.addEventListener('change', async e=>{state.profileId=e.target.value; await refresh(); await loadChat(); await loadProfilePolicy();});
  $('#scanBtn').addEventListener('click', scanFolder);
  $('#folderBtn').addEventListener('click', setFolder);
  $('#buildCalendarBtn')?.addEventListener('click', buildCalendarNow);
  $('#chatSendBtn').addEventListener('click', sendChat);
  $('#chatClearBtn').addEventListener('click', clearChat);
  $('#configureIntegrationsBtn')?.addEventListener('click',()=>toast('Uruchom configure_integrations.bat w folderze aplikacji.'));
  $('#policySaveBtn')?.addEventListener('click',saveProfilePolicy);
  $('#chatInput').addEventListener('keydown', e=>{
    if(e.key==='Enter' && !e.shiftKey){e.preventDefault(); sendChat();}
  });
  $$('.chat-preset').forEach(btn=>btn.addEventListener('click',()=>{
    const input=$('#chatInput');
    input.value=btn.dataset.prompt;
    input.focus();
  }));
  $$('.nav').forEach(b=>b.addEventListener('click',()=>switchView(b.dataset.view)));
  $$('.system-tabs button').forEach(b=>b.addEventListener('click',()=>setSystemTab(b.dataset.systemTarget||'overview')));
  $$('#themePicker [data-theme-choice]').forEach(b=>b.addEventListener('click',()=>applyTheme(b.dataset.themeChoice)));
  $('#libraryAnalyzeSelected')?.addEventListener('click',analyzeSelectedAssets);
  $('#libraryClearSelection')?.addEventListener('click',clearLibrarySelection);
  renderAIStatus();
  await refresh();
  await loadChat();
  await loadIntegrations();
  await loadProfilePolicy();
  setSystemTab('overview');
}

function switchView(name){
  $$('.nav').forEach(n=>n.classList.toggle('active',n.dataset.view===name));
  $$('.view').forEach(v=>v.classList.remove('active'));
  $(`#${name}View`)?.classList.add('active');
  const titles={dashboard:'Review',calendar:'Kalendarz',library:'Biblioteka',analytics:'Analityka',settings:'System',content:'Content',chat:'AI Chat'};
  $('#viewTitle').textContent=titles[name]||name;
  $$('.view-actions').forEach(x=>x.classList.toggle('active',x.dataset.forView===name));
  if(name==='settings'&&!$('.system-tabs button.active')) setSystemTab('overview');
  if(name==='chat') setTimeout(()=>$('#chatInput')?.focus(),50);
}

async function refresh(){
  const profile=state.profiles.find(p=>p.id===state.profileId);
  $('#profileDescription').textContent=profile?.description||'';
  const month=state.calendarMonth;
  const [overview,posts,assets,review,calendar,analytics,sessions]=await Promise.all([
    api(`/api/overview/${state.profileId}`),
    api(`/api/posts?profile_id=${state.profileId}`),
    api(`/api/assets?profile_id=${state.profileId}`),
    api(`/api/review/${state.profileId}`),
    api(`/api/calendar/${state.profileId}?month=${encodeURIComponent(month)}`),
    api(`/api/analytics/${state.profileId}?days=90`),
    api(`/api/sessions?profile_id=${state.profileId}&limit=8`)
  ]);
  state.posts=posts; state.assets=assets; state.review=review; state.calendar=calendar; state.analytics=analytics; state.sessions=sessions;
  $('#waitingCount').textContent=review.length;
  $('#scheduledCount').textContent=(overview.counts.SCHEDULED||0)+(overview.counts.APPROVED||0);
  $('#publishedCount').textContent=(overview.counts.PUBLISHED||0)+(overview.counts.ANALYZED||0);
  $('#assetCount').textContent=overview.total_assets;
  renderQueue(review);
  renderContent();
  renderPipelineSessions();
  if(window.renderVisualCalendar) window.renderVisualCalendar(); else renderCalendar();
  renderAssets();
  renderShellStatus();
  if(window.renderAnalyticsDashboard) window.renderAnalyticsDashboard();
}

function renderAIStatus(){
  const badge=$('#aiStatus');
  const model=$('#chatModel');
  if(!state.aiStatus) return;
  model.textContent=state.aiStatus.model;
  if(state.aiStatus.connected){
    badge.className='ai-status connected';
    badge.textContent=`● API połączone · ${state.aiStatus.model}`;
    $('#chatInput').disabled=false; $('#chatSendBtn').disabled=false;
  } else {
    badge.className='ai-status disconnected';
    badge.textContent='● Brak klucza OpenAI API';
    $('#chatInput').disabled=true; $('#chatSendBtn').disabled=true;
  }
}

async function loadChat(){
  try{
    state.chat=await api(`/api/chat/${state.profileId}`);
    renderChat();
  }catch(e){ console.error(e); }
}

function renderChat(){
  const root=$('#chatMessages');
  if(!state.chat.length){
    const profile=state.profiles.find(p=>p.id===state.profileId);
    root.innerHTML=`<div class="chat-empty"><strong>Nowa rozmowa dla profilu ${esc(profile?.name||'')}</strong><span>Wrzuć temat, notatki albo obecne copy. Model zna zasady tego profilu.</span></div>`;
    return;
  }
  root.innerHTML=state.chat.map(m=>`<div class="chat-row ${m.role}"><div class="chat-bubble"><div class="chat-role">${m.role==='user'?'Ty':'AI'}${m.model?` · ${esc(m.model)}`:''}</div><div class="chat-text">${esc(m.content)}</div>${m.role==='assistant'&&m.output_tokens?`<div class="chat-usage">${m.output_tokens} tokenów odpowiedzi</div>`:''}</div></div>`).join('');
  root.scrollTop=root.scrollHeight;
}

async function sendChat(){
  const input=$('#chatInput');
  const text=input.value.trim();
  if(!text) return;
  if(!state.aiStatus?.connected){toast('Najpierw skonfiguruj OPENAI_API_KEY');return;}

  input.value=''; input.disabled=true; $('#chatSendBtn').disabled=true;
  state.chat.push({role:'user',content:text,model:'',created_at:new Date().toISOString()});
  renderChat();
  const root=$('#chatMessages');
  root.insertAdjacentHTML('beforeend','<div id="aiThinking" class="chat-row assistant"><div class="chat-bubble thinking">GPT pracuje…</div></div>');
  root.scrollTop=root.scrollHeight;

  try{
    const r=await api(`/api/chat/${state.profileId}`,{method:'POST',body:JSON.stringify({message:text})});
    state.chat=state.chat.filter(m=>m.id); // usuń lokalny placeholder użytkownika
    state.chat.push(r.user_message, r.assistant_message);
    renderChat();
  }catch(e){
    $('#aiThinking')?.remove();
    state.chat=state.chat.filter(m=>m.id);
    renderChat();
    toast(e.message||'Błąd OpenAI API');
    console.error(e);
  }finally{
    input.disabled=!state.aiStatus?.connected; $('#chatSendBtn').disabled=!state.aiStatus?.connected; input.focus();
  }
}

async function clearChat(){
  if(!confirm('Wyczyścić historię AI Chat dla tego profilu?')) return;
  await api(`/api/chat/${state.profileId}`,{method:'DELETE'});
  state.chat=[]; renderChat(); toast('Historia wyczyszczona');
}

function renderQueue(posts){
  const root=$('#queue');
  if(!posts.length){root.innerHTML='<div class="empty">Brak treści wymagających uwagi.</div>';return;}
  root.innerHTML=posts.map(p=>`<article class="post-card"><div><h3>${esc(p.title||'Bez tytułu')}</h3><div class="meta"><span class="pill">${p.format}</span><span class="pill">${esc(p.category||'bez kategorii')}</span><span class="pill">${p.status}</span><span class="pill">${fmtDate(p.publish_at)}</span></div><div class="caption">${esc(p.caption||'Brak copy')}</div></div><div class="card-actions">${p.status==='WAITING_FOR_HUMAN'?`<button class="button primary" onclick="setStatus(${p.id},'APPROVED')">✓ Approve</button><button class="button danger" onclick="setStatus(${p.id},'REJECTED')">Reject</button>`:`<button class="button secondary" onclick="setStatus(${p.id},'WAITING_FOR_HUMAN')">Cofnij</button>`}</div></article>`).join('');
}

function renderPipelineSessions(){
  const root=$('#pipelineSessions');if(!root)return;
  if(!state.sessions.length){root.innerHTML='<div class="empty">Brak sesji pipeline.</div>';return;}
  root.innerHTML=state.sessions.map(s=>{
    const stages=(s.jobs||[]).filter((j,i,a)=>i===a.findIndex(x=>x.type===j.type)).map(j=>{
      const cls=String(j.status||'').toLowerCase().replace('_','-');
      return `<div class="pipeline-stage ${cls}"><span></span><strong>${esc(j.type)}</strong><small>${esc(j.status)}</small></div>`;
    }).join('');
    return `<article class="pipeline-session"><div class="pipeline-session-head"><div><strong>Sesja #${s.id}</strong><span>${esc(s.goal||s.kind)}</span></div><span class="pill">${esc(s.status)}</span></div><div class="pipeline-stages">${stages}</div></article>`;
  }).join('');
}

function renderContent(){
  const rows=state.posts.map(p=>`<tr><td>${p.id}</td><td>${esc(p.title)}</td><td>${p.format}</td><td>${esc(p.category)}</td><td>${p.status}</td><td>${fmtDate(p.publish_at)}</td><td>${p.platforms.join(', ')}</td></tr>`).join('');
  $('#contentTable').innerHTML=`<table><thead><tr><th>ID</th><th>Treść</th><th>Format</th><th>Kategoria</th><th>Status</th><th>Publikacja</th><th>Platformy</th></tr></thead><tbody>${rows||'<tr><td colspan="7">Brak postów</td></tr>'}</tbody></table>`;
}
function renderCalendar(){
  const list=[...state.posts].filter(p=>p.publish_at).sort((a,b)=>new Date(a.publish_at)-new Date(b.publish_at));
  $('#calendarList').innerHTML=list.length?list.map(p=>`<div class="calendar-row"><div class="date">${fmtDate(p.publish_at)}</div><div><strong>${esc(p.title)}</strong><div class="caption">${esc(p.category)}</div></div><div>${p.status}</div></div>`).join(''):'<div class="empty">Brak zaplanowanych publikacji.</div>';
}
let libraryFilter='all';
const librarySelection=new Set();

function assetAnalysisState(a){
  if(a.ai_score!==null&&a.ai_score!==undefined) return {label:'Gotowe',cls:'ready'};
  const s=String(a.status||'NEW').toUpperCase();
  if(['ERROR','FAILED'].includes(s)) return {label:'Błąd',cls:'error'};
  if(['AI_REVIEWED','ANALYZED'].includes(s)) return {label:'Gotowe',cls:'ready'};
  return {label:'Do analizy',cls:'pending'};
}
function visibleAssets(){
  return state.assets.filter(a=>{
    const st=assetAnalysisState(a);
    if(libraryFilter==='ready') return st.cls==='ready';
    if(libraryFilter==='unreviewed') return st.cls==='pending';
    if(libraryFilter==='video') return a.media_type==='video';
    return true;
  });
}
function renderLibrarySelection(){
  const bar=$('#librarySelectionBar'),count=$('#librarySelectionCount');
  if(!bar||!count)return;
  count.textContent=librarySelection.size;
  bar.hidden=librarySelection.size===0;
}
function toggleLibrarySelection(id){
  if(librarySelection.has(id))librarySelection.delete(id);else librarySelection.add(id);
  renderAssets();renderLibrarySelection();
}
async function analyzeSelectedAssets(){
  const ids=[...librarySelection];
  if(!ids.length)return;
  const btn=$('#libraryAnalyzeSelected');if(btn){btn.disabled=true;btn.textContent='Analizuję…';}
  try{
    const result=await api('/api/quality/profile/'+encodeURIComponent(state.profileId)+'/selected?use_vision=true',{
      method:'POST',body:JSON.stringify(ids)
    });
    toast('Analiza: '+result.completed+' gotowe · '+result.skipped+' pominięte');
    librarySelection.clear();
    await refresh();
    renderLibrarySelection();
  }catch(e){toast(e.message||'Nie udało się przeanalizować zaznaczonych');}
  finally{if(btn){btn.disabled=false;btn.textContent='Analizuj zaznaczone';}}
}
function clearLibrarySelection(){librarySelection.clear();renderAssets();renderLibrarySelection();}
function renderAssets(){
  const root=$('#assetGrid'); if(!root)return;
  const rows=visibleAssets();
  root.innerHTML=rows.length?rows.map(a=>{
    const st=assetAnalysisState(a);
    const score=a.ai_score!==null&&a.ai_score!==undefined?Math.round(Number(a.ai_score)):'';
    const selected=librarySelection.has(a.id);
    return `<article class="media-card ${selected?'selected':''}">
      <button class="media-card-open" onclick="openAssetDetail(${a.id})">
        <div class="media-card-visual">
          <img src="/api/assets/${a.id}/preview" loading="lazy" alt="${esc(a.filename)}"/>
          <span class="asset-state ${st.cls}">${esc(st.label)}</span>
          ${a.media_type==='video'?'<span class="media-type-badge">VIDEO</span>':''}
          ${score!==''?`<span class="quality-score">${score}</span>`:''}
        </div>
        <div class="media-card-meta">
          <strong title="${esc(a.filename)}">${esc(a.filename)}</strong>
          <span>${esc(a.media_type)} · ${fmtDate(a.created_at)}</span>
        </div>
      </button>
      <button class="media-select ${selected?'active':''}" onclick="toggleLibrarySelection(${a.id})" aria-label="Zaznacz ${esc(a.filename)}">${selected?'✓':''}</button>
    </article>`;
  }).join(''):`<div class="library-empty"><strong>${state.assets.length?'Brak materiałów w tym filtrze':'Biblioteka jest pusta'}</strong><span>${state.assets.length?'Zmień filtr, aby zobaczyć pozostałe assety.':'Dodaj źródło lokalne lub Google Drive. Miniatury pojawią się tutaj od razu po indeksowaniu.'}</span></div>`;
  renderLibrarySelection();
}
async function openAssetDetail(id){
  const a=state.assets.find(x=>x.id===id);if(!a)return;
  const st=assetAnalysisState(a);
  const score=a.ai_score!==null&&a.ai_score!==undefined?Math.round(Number(a.ai_score)):'—';
  const root=$('#assetDrawerContent'); if(!root)return;
  root.innerHTML=`<div class="asset-detail-preview"><img src="/api/assets/${a.id}/preview" alt="${esc(a.filename)}"></div>
    <div class="asset-detail-body">
      <div class="asset-detail-title"><div><span class="eyebrow">ASSET #${a.id}</span><h3>${esc(a.filename)}</h3></div><span class="asset-state ${st.cls}">${esc(st.label)}</span></div>
      <div class="asset-detail-kpis">
        <article><span>AI quality</span><strong>${score}</strong></article>
        <article><span>Typ</span><strong>${esc(a.media_type)}</strong></article>
        <article><span>Status</span><strong>${esc(a.status||'NEW')}</strong></article>
      </div>
      <div id="assetAiDetail" class="asset-ai-detail"><span>Ładuję Media Intelligence…</span></div>
      <div class="asset-detail-section"><span>Źródło / ścieżka</span><code>${esc(a.path)}</code></div>
      <div class="asset-detail-section future"><span>Następny etap</span><p>Scene grouping, ranking serii, podobne ujęcia i AI culling wykorzystają ten sam panel szczegółów.</p></div>
    </div>`;
  $('#assetModal')?.classList.add('open');
  $('#assetModal')?.setAttribute('aria-hidden','false');
  try{
    const detail=await api('/api/quality/'+a.id);
    const box=$('#assetAiDetail');if(!box)return;
    const q=detail?.quality||{},vision=q.vision||{};
    if(!detail?.analyzed||!vision||typeof vision!=='object'){
      box.innerHTML='<div class="asset-ai-empty"><strong>Brak pełnej analizy AI</strong><span>Zaznacz materiał w Bibliotece i uruchom analizę, aby zobaczyć opis oraz tagi.</span></div>';
      return;
    }
    const tags=(vision.tags||[]).slice(0,12);
    const issues=(vision.issues||[]).slice(0,6);
    box.innerHTML='<div class="asset-ai-head"><span>MEDIA INTELLIGENCE</span><strong>'+esc(vision.subject||'Brak opisu')+'</strong></div>'+
      (tags.length?'<div class="asset-ai-tags">'+tags.map(x=>'<span>'+esc(x)+'</span>').join('')+'</div>':'')+
      (issues.length?'<div class="asset-ai-issues"><span>Wykryte problemy</span>'+issues.map(x=>'<div>• '+esc(x)+'</div>').join('')+'</div>':'<div class="asset-ai-ok">✓ Brak zapisanych problemów jakościowych</div>');
  }catch(_){
    const box=$('#assetAiDetail');if(box)box.innerHTML='<div class="asset-ai-empty"><span>Metadane AI są chwilowo niedostępne.</span></div>';
  }
}
function closeAssetDetail(){
  $('#assetModal')?.classList.remove('open');
  $('#assetModal')?.setAttribute('aria-hidden','true');
}
function renderShellStatus(){
  const label=$('#sidebarSystemLabel'),detail=$('#sidebarSystemDetail'); if(!label||!detail)return;
  const active=(state.sessions||[]).find(s=>['NEW','QUEUED','RUNNING','STRATEGY_READY','PLANNED'].includes(String(s.status||'')));
  if(active){label.textContent='System pracuje';detail.textContent='Produkcja treści w toku';return;}
  if(state.review?.length){label.textContent='Czeka na Ciebie';detail.textContent=state.review.length+' propozycji do decyzji';return;}
  label.textContent='System online';detail.textContent=state.assets.length?state.assets.length+' materiałów w bibliotece':'Brak podpiętych mediów';
}
window.openAssetDetail=openAssetDetail;window.closeAssetDetail=closeAssetDetail;
window.toggleLibrarySelection=toggleLibrarySelection;
document.addEventListener('click',e=>{
  const tab=e.target.closest?.('#libraryTabs button:not([disabled])');
  if(tab){libraryFilter=tab.dataset.filter||'all';$$('#libraryTabs button').forEach(x=>x.classList.toggle('active',x===tab));renderAssets();}
});
async function setStatus(id,status){
  await api(`/api/posts/${id}/status`,{method:'PATCH',body:JSON.stringify({status})}); toast(status==='APPROVED'?'Zatwierdzone':'Status zmieniony'); await refresh();
}

async function buildCalendarNow(){
  const btn=$('#buildCalendarBtn');if(!btn)return;
  btn.disabled=true;const previous=btn.textContent;btn.textContent='Sprawdzam…';
  try{
    const status=await api('/api/autonomy/status');
    if(!status.enabled){
      toast('Autonomia globalna jest OFF. Włącz CONTENT_OS_AUTONOMY_ENABLED=true po preflight.');
      return;
    }
    btn.textContent='Uruchamiam…';
    const result=await api('/api/autonomy/replenish',{method:'POST'});
    const created=result.created||[];
    if(created.length){
      toast('Cykl uruchomiony. Pipeline pracuje autonomicznie.');
    }else{
      const row=(result.profiles||[]).find(x=>x.profile_id===state.profileId);
      if(row?.active) toast('Ten profil ma już aktywny cykl.');
      else if((row?.coverage_days||0)>=(result.minimum_days||21)) toast('Kalendarz ma już wystarczające pokrycie.');
      else toast('Nie utworzono nowego cyklu. Sprawdź Stan systemu.');
    }
    await loadSessions();
    await refresh();
  }catch(e){toast(e.message||'Nie udało się uruchomić cyklu');}
  finally{btn.disabled=false;btn.textContent=previous;}
}

async function setFolder(){
  const profile=state.profiles.find(p=>p.id===state.profileId);
  const current=profile?.media_folder||'';
  const folder=window.prompt('Ścieżka do folderu źródłowego dla tego profilu:', current);
  if(folder===null||!folder.trim()) return;
  const updated=await api(`/api/profiles/${state.profileId}`,{method:'PATCH',body:JSON.stringify({media_folder:folder.trim()})});
  const idx=state.profiles.findIndex(p=>p.id===state.profileId);
  state.profiles[idx]={...state.profiles[idx],...updated};
  toast('Folder zapisany. Kliknij Skanuj folder.');
}

async function scanFolder(){
  $('#scanBtn').disabled=true; $('#scanBtn').textContent='Skanuję…';
  try{const r=await api(`/api/ingest/${state.profileId}/scan`,{method:'POST'}); toast(`Dodano ${r.added}, pominięto ${r.skipped}`); await refresh();}
  catch(e){toast('Błąd skanowania'); console.error(e)} finally{$('#scanBtn').disabled=false;$('#scanBtn').textContent='Skanuj folder';}
}
function esc(s=''){return String(s).replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));}
window.setStatus=setStatus;window.applyTheme=applyTheme;
init().catch(e=>{console.error(e);toast('Nie udało się załadować dashboardu')});


async function loadIntegrations(){
  try{
    [state.integrations,state.readiness,state.health,state.publicationUnknown]=await Promise.all([
      api('/api/integrations'),api('/api/readiness'),api('/api/system/health'),
      api('/api/publication/unknown?profile_id='+encodeURIComponent(state.profileId))
    ]);
    renderIntegrations();renderReadiness();renderSystemHealth();renderSystemOverview();renderPublicationExceptions();renderShellStatus();
  }catch(e){console.error(e);}
}
function renderReadiness(){
  const root=$('#readinessGrid');if(!root||!state.readiness)return;
  const top=state.readiness;
  root.innerHTML=(top.items||[]).map(i=>{
    const cls=i.ready?'ok':'';
    const label=i.ready?'Gotowe':(i.required?'Wymagane':'Opcjonalne');
    return `<article class="integration-card"><div class="integration-head"><h3>${esc(i.label)}</h3><span class="integration-state ${cls}">${label}</span></div><div class="integration-detail">${esc(i.detail||'')}</div></article>`;
  }).join('');
}
function renderPublicationExceptions(){
  const root=$('#publicationExceptions');if(!root)return;
  const rows=state.publicationUnknown||[];
  if(!rows.length){root.innerHTML='';return;}
  root.innerHTML='<div class="section-head compact"><div><h2>Wymaga ręcznego sprawdzenia</h2><p>Platforma mogła przyjąć post mimo utraty odpowiedzi API. Automat nie powtórzy publikacji sam.</p></div></div>'+
    rows.map(x=>`<article class="publication-exception"><div><strong>${esc(x.platform)} · post #${x.post_id}</strong><span>${esc(x.error||'Nieznany stan publikacji')}</span></div><div class="publication-exception-actions"><button class="button secondary" onclick="resolvePublicationUnknown(${x.id},'retry')">Spróbuj ponownie</button><button class="button primary" onclick="resolvePublicationUnknown(${x.id},'mark_published')">Już opublikowany</button></div></article>`).join('');
}
async function resolvePublicationUnknown(id,action){
  if(action==='retry'&&!confirm('Ponowić publikację? Najpierw sprawdź profil na platformie, żeby nie utworzyć duplikatu.'))return;
  if(action==='mark_published'&&!confirm('Potwierdzasz, że post faktycznie znajduje się już na platformie?'))return;
  try{
    await api('/api/publication/attempts/'+id+'/resolve?action='+encodeURIComponent(action),{method:'POST'});
    toast(action==='retry'?'Publikacja wróciła do kolejki':'Oznaczono jako opublikowane');
    await loadIntegrations();
    await refresh();
  }catch(e){toast(e.message||'Nie udało się rozwiązać stanu publikacji');}
}
window.resolvePublicationUnknown=resolvePublicationUnknown;

function renderSystemHealth(){
  const h=state.health;
  const root=$('#systemHealthSummary');
  const warn=$('#systemHealthWarnings');
  if(!h||!root)return;
  const runtime=h.runtime||{},pipe=h.pipeline||{};
  const cards=[
    ['Autonomia',runtime.autonomy_enabled?'ON':'OFF',runtime.autonomy_enabled?'ok':''],
    ['Scheduler',runtime.scheduler_enabled?'ON':'OFF',runtime.scheduler_enabled?'ok':''],
    ['Planner',runtime.planner_model?'gotowy':'brak modelu',runtime.planner_model?'ok':'warn'],
    ['Vision',runtime.vision_model?'gotowy':'brak modelu',runtime.vision_model?'ok':'warn'],
    ['Embeddingi',runtime.embedding_model?'gotowe':'fallback tagi',runtime.embedding_model?'ok':''],
    ['Aktywne sesje',pipe.active_sessions||0,(pipe.active_sessions||0)>0?'ok':''],
    ['Joby w toku',pipe.jobs_running||0,''],
    ['Błędy jobów',pipe.jobs_failed||0,(pipe.jobs_failed||0)>0?'bad':'ok']
  ];
  root.innerHTML=cards.map(x=>`<article class="health-card ${x[2]}"><span>${esc(x[0])}</span><strong>${esc(x[1])}</strong></article>`).join('');
  if(warn){
    const warnings=h.warnings||[];
    warn.innerHTML=warnings.length
      ? warnings.map(x=>`<div class="health-warning">⚠ ${esc(x)}</div>`).join('')
      : '<div class="health-ok">✓ Brak krytycznych ostrzeżeń</div>';
  }
}

function renderSystemOverview(){
  const root=$('#systemOverview'); if(!root)return;
  const h=state.health||{},runtime=h.runtime||{},pipe=h.pipeline||{};
  const blockers=(state.readiness?.items||[]).filter(x=>x.required&&!x.ready);
  const active=(state.sessions||[]).filter(x=>['NEW','QUEUED','RUNNING','STRATEGY_READY','PLANNED'].includes(String(x.status||''))).length;
  const errors=Number(pipe.jobs_failed||0)+(state.publicationUnknown||[]).length;
  const overall=errors>0||blockers.length?'attention':'healthy';
  const title=overall==='healthy'?'System działa prawidłowo':'System wymaga uwagi';
  const detail=overall==='healthy'
    ? (active?active+' aktywne sesje · pipeline pracuje':'Brak krytycznych problemów')
    : (errors?errors+' problemów operacyjnych':blockers.length+' wymaganych elementów niegotowych');
  root.innerHTML='<div class="system-overview-main '+overall+'"><div class="system-overview-icon">'+(overall==='healthy'?'✓':'!')+'</div><div><span class="eyebrow">CONTENT OS STATUS</span><h2>'+esc(title)+'</h2><p>'+esc(detail)+'</p></div></div>'+
    '<div class="system-overview-metrics">'+
      '<article><span>Autonomia</span><strong>'+(runtime.autonomy_enabled?'ON':'OFF')+'</strong></article>'+
      '<article><span>Scheduler</span><strong>'+(runtime.scheduler_enabled?'ON':'OFF')+'</strong></article>'+
      '<article><span>Sesje</span><strong>'+active+'</strong></article>'+
      '<article><span>Problemy</span><strong>'+errors+'</strong></article>'+
    '</div>';
}
function renderIntegrations(){
  const root=$('#integrationsGrid'); if(!root) return;
  root.innerHTML=state.integrations.map(i=>{
    const cls=i.connected?'ok':i.configured?'ready':'';
    const label=i.connected?'Połączone':i.configured?'Skonfigurowane':'Brak konfiguracji';
    const auth=i.key==='google_drive'&&i.configured&&!i.connected?`<button class="button secondary" onclick="authorizeDrive()">Autoryzuj</button>`:'';
    return `<article class="integration-card" id="integration-${esc(i.key)}"><div class="integration-head"><h3>${esc(i.name)}</h3><span class="integration-state ${cls}">${label}</span></div><div class="integration-detail">${esc(i.detail||'')}</div><div class="integration-capabilities">${(i.capabilities||[]).map(c=>`<span class="pill">${esc(c)}</span>`).join('')}</div><div class="integration-actions"><button class="button secondary" onclick="testIntegration('${esc(i.key)}')">Testuj połączenie</button>${auth}</div></article>`;
  }).join('');
}
async function testIntegration(key){
  const card=$(`#integration-${key}`); card?.classList.add('loading');
  try{
    const r=await api(`/api/integrations/${key}/test`,{method:'POST'});
    const idx=state.integrations.findIndex(x=>x.key===key); if(idx>=0) state.integrations[idx]=r;
    renderIntegrations(); toast(r.connected?`${r.name}: działa`:`${r.name}: ${r.detail}`);
  }catch(e){toast(e.message||'Błąd integracji');}
  finally{card?.classList.remove('loading');}
}
async function authorizeDrive(){
  toast('Otwieram logowanie Google…');
  try{await api('/api/integrations/google_drive/authorize',{method:'POST'}); await loadIntegrations(); toast('Google Drive połączony');}
  catch(e){toast(e.message||'Nie udało się autoryzować Drive');}
}
window.testIntegration=testIntegration; window.authorizeDrive=authorizeDrive;


async function loadProfilePolicy(){
  try{
    [state.policy,state.bootstrap]=await Promise.all([
      api('/api/profiles/'+state.profileId+'/policy'),
      api('/api/bootstrap/'+state.profileId)
    ]);
    const p=state.policy;
    renderProfileBootstrap();
    if($('#policyAutonomy')) $('#policyAutonomy').checked=!!p.autonomy_enabled;
    if($('#policyPublishing')) $('#policyPublishing').checked=!!p.publishing_enabled;
    if($('#policyAnalytics')) $('#policyAnalytics').checked=!!p.analytics_enabled;
    if($('#policyDailyCap')) $('#policyDailyCap').value=p.daily_post_cap||3;
    if($('#policyRegion')) $('#policyRegion').value=p.region||'PL';
    if($('#policyLanguage')) $('#policyLanguage').value=p.language||'pl';
    if($('#policyOperatorTimezone')) $('#policyOperatorTimezone').value=p.operator_timezone||p.timezone||'Europe/Warsaw';
    if($('#policyAudienceTimezone')) $('#policyAudienceTimezone').value=p.audience_timezone||p.timezone||'Europe/Warsaw';
    if($('#policyGeneration')) $('#policyGeneration').value=p.generation_mode||'existing_media';
    $$('.policyFormat').forEach(x=>x.checked=(p.allowed_formats||[]).includes(x.value));
    if($('#policyStatus')){
      $('#policyStatus').textContent=p.publishing_enabled?'Publikowanie dozwolone dla tego profilu.':'Publikowanie zablokowane dla tego profilu.';
    }
  }catch(e){console.error(e);}
}
function renderProfileBootstrap(){
  const b=state.bootstrap,root=$('#profileBootstrap');if(!b||!root)return;
  const media=b.media||{},cal=b.calendar||{},review=b.review||{},blockers=b.blockers||[];
  const next=String(b.next_action||'ready');
  const cards=[
    ['Media',media.total||0,(media.ai_analyzed||0)+' AI analyzed'],
    ['Embeddingi',media.embeddings||0,media.embedding_provider_ready?'provider ready':'fallback'],
    ['Kalendarz',cal.coverage_days||0,'dni pokrycia'],
    ['Review',review.ready_options||0,'gotowych opcji']
  ];
  root.innerHTML='<div class="bootstrap-cards">'+cards.map(x=>`<article><span>${esc(x[0])}</span><strong>${esc(x[1])}</strong><small>${esc(x[2])}</small></article>`).join('')+'</div>'+
    '<div class="bootstrap-next"><span>Następny krok</span><strong>'+esc(next)+'</strong></div>'+
    (blockers.length?'<div class="bootstrap-blockers">'+blockers.map(x=>'<div>⚠ '+esc(x.detail||x.key)+'</div>').join('')+'</div>':'<div class="health-ok">✓ Profil nie ma blokera startowego</div>');
}

async function saveProfilePolicy(){
  const formats=$$('.policyFormat').filter(x=>x.checked).map(x=>x.value);
  if(!formats.length){toast('Wybierz co najmniej jeden format');return;}
  const body={
    autonomy_enabled:$('#policyAutonomy').checked,
    publishing_enabled:$('#policyPublishing').checked,
    analytics_enabled:$('#policyAnalytics').checked,
    daily_post_cap:Number($('#policyDailyCap').value||3),
    region:$('#policyRegion').value.trim()||'PL',
    language:$('#policyLanguage').value.trim()||'pl',
    operator_timezone:$('#policyOperatorTimezone').value.trim()||'Europe/Warsaw',
    audience_timezone:$('#policyAudienceTimezone').value.trim()||'Europe/Warsaw',
    generation_mode:$('#policyGeneration').value,
    allowed_formats:formats
  };
  try{
    state.policy=await api('/api/profiles/'+state.profileId+'/policy',{method:'PATCH',body:JSON.stringify(body)});
    toast('Polityka profilu zapisana');
    await loadProfilePolicy();await loadIntegrations();
  }catch(e){toast(e.message||'Nie udało się zapisać polityki');}
}
