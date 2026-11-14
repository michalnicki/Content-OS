const initialNow=new Date();
const initialMonth=`${initialNow.getFullYear()}-${String(initialNow.getMonth()+1).padStart(2,'0')}-01`;
const state = { workspaces: [], workspaceId: '', profiles: [], profileId: 'michal', posts: [], assets: [], review: [], calendar: null, analytics: null, trends: null, ads: null, adsRecommendations: [], calendarMonth: initialMonth, chat: [], aiStatus: null, integrations: [], providerConnections: [], readiness: null, health: null, bootstrap: null, publicationUnknown: [], sessions: [], policy: null, comfyTemplates: [], comfyOptions: {}, comfyPrompt: null, comfyStatus: null, comfyPreviewUrls: [], libraryIntelligence: null };
let comfyPollTimer=null;
let activeMutationCount=0;
let updatePollTimer=null;
let updateApplying=false;
let updateStatusCache=null;
const $ = (s) => document.querySelector(s);
const $$ = (s) => [...document.querySelectorAll(s)];
const fmtDate = (v) => v ? new Intl.DateTimeFormat('pl-PL',{dateStyle:'medium',timeStyle:'short'}).format(new Date(v)) : 'bez terminu';

async function api(url, options={}) {
  const workspaceHeaders=state.workspaceId?{'X-Workspace-ID':state.workspaceId}:{};
  const method=String(options.method||'GET').toUpperCase();
  const mutating=!['GET','HEAD','OPTIONS'].includes(method);
  if(mutating)activeMutationCount++;
  try{
    const res = await fetch(url, {headers:{'Content-Type':'application/json',...workspaceHeaders,...(options.headers||{})},...options});
    if(!res.ok) {
      let message = await res.text();
      try {
        const j=JSON.parse(message);
        const detail=j.detail??message;
        message=typeof detail==='string' ? detail : JSON.stringify(detail);
      } catch(_) {}
      const error=new Error(message);
      error.status=res.status;
      throw error;
    }
    return res.status===204 ? null : res.json();
  }finally{
    if(mutating)activeMutationCount=Math.max(0,activeMutationCount-1);
  }
}
function toast(msg){ const el=$('#toast'); if(!el)return; el.textContent=msg; el.classList.add('show'); setTimeout(()=>el.classList.remove('show'),2600); }

function classifyError(message=''){
  const text=String(message||'').trim();
  const lower=text.toLowerCase();
  let action='Funkcja nie mogła dokończyć operacji.';
  let hint='Zamknij okno, popraw wskazany problem i spróbuj ponownie.';
  if(lower.includes('lm studio')||lower.includes('model')||lower.includes('vision')){
    action='Lokalny model AI nie jest gotowy albo jego konfiguracja jest niepoprawna.';
    hint='Sprawdź LM Studio i konfigurację modelu w System. Po naprawie ponów operację.';
  }else if(lower.includes('comfy')){
    action='ComfyUI nie odpowiedziało poprawnie albo generowanie nie mogło wystartować.';
    hint='Sprawdź ComfyUI i jego job/logi, a potem ponów generowanie.';
  }else if(lower.includes('facebook')||lower.includes('meta')||lower.includes('provider')){
    action='Operacja na połączonym koncie Meta/Facebook nie została potwierdzona.';
    hint='Sprawdź połączenie, wybraną stronę i stan obiektu w Meta Business Suite. Nie ponawiaj publikacji w ciemno.';
  }else if(lower.includes('permission')||lower.includes('uprawnie')){
    action='Brakuje wymaganych uprawnień do wykonania tej operacji.';
    hint='Sprawdź połączenie konta i zakres uprawnień w System.';
  }else if(lower.includes('network')||lower.includes('fetch')||lower.includes('połączyć')||lower.includes('odpowied')){
    action='Content OS nie może skontaktować się z wymaganym serwisem.';
    hint='Sprawdź, czy lokalne usługi działają i czy połączenie sieciowe jest dostępne.';
  }
  return {action,hint};
}

function showError(error, options={}){
  const dialog=$('#errorDialog'); if(!dialog)return;
  const raw=error instanceof Error ? (error.message||String(error)) : String(error||'Nieznany błąd');
  const title=options.title||'Nie udało się wykonać operacji';
  const classified=classifyError(raw);
  $('#errorDialogTitle').textContent=title;
  $('#errorDialogMessage').textContent=options.message||raw;
  $('#errorDialogAction').textContent=options.action||classified.action;
  $('#errorDialogHint').textContent=options.hint||classified.hint;
  const technical=[options.context?('Kontekst: '+options.context):'',raw,options.technical||''].filter(Boolean).join('\n\n');
  $('#errorDialogTechnical').textContent=technical;
  $('#errorDialogDetails').open=false;
  dialog.hidden=false;
  document.body.classList.add('error-dialog-open');
  setTimeout(()=>$('#errorDialogClose')?.focus(),0);
}

function closeError(){
  const dialog=$('#errorDialog'); if(dialog)dialog.hidden=true;
  document.body.classList.remove('error-dialog-open');
}
window.showError=showError;
window.closeError=closeError;

document.addEventListener('DOMContentLoaded',()=>{
  $('#errorDialogClose')?.addEventListener('click',closeError);
  $('#errorDialogCopy')?.addEventListener('click',async()=>{
    const text=$('#errorDialogTechnical')?.textContent||'';
    try{await navigator.clipboard.writeText(text);toast('Skopiowano szczegóły błędu');}
    catch(_){$('#errorDialogDetails').open=true;}
  });
  document.addEventListener('keydown',e=>{if(e.key==='Escape'&&!$('#errorDialog')?.hidden)closeError();});
});

function shortSha(value=''){return String(value||'').slice(0,7)||'—';}
function updateIdle(){
  const dialogOpen=!$('#errorDialog')?.hidden||!$('#copyChatDialog')?.hidden;
  const publishing=(state.posts||[]).some(p=>['PUBLISHING'].includes(String(p.status||'').toUpperCase()));
  return activeMutationCount===0&&!comfyPollTimer&&!dialogOpen&&!publishing&&!updateApplying;
}
function renderUpdateStatus(data){
  updateStatusCache=data||{};
  const text=$('#updateStatusText'),badge=$('#updateVersionBadge'),detail=$('#updateDetail');
  const apply=$('#applyUpdateBtn'),startToggle=$('#autoUpdateOnStart'),bgToggle=$('#backgroundAutoUpdate');
  if(!text||!badge)return;
  if(startToggle)startToggle.checked=!!data?.auto_update_on_start;
  if(bgToggle)bgToggle.checked=!!data?.background_auto_update;
  const progress=data?.progress||{};
  if(data?.error){
    text.textContent='Nie udało się sprawdzić aktualizacji.';
    badge.textContent='błąd';
    if(detail)detail.textContent=data.error+(data?.log_tail?' · Log: '+data.log_tail.slice(-600):'');
    if(apply)apply.disabled=true;
    return;
  }
  if(progress.state==='error'){
    text.textContent='Aktualizacja nie powiodła się.';
    badge.textContent='błąd';
    if(detail)detail.textContent=(progress.message||'Updater zakończył się błędem.')+(data?.log_tail?' · Log: '+data.log_tail.slice(-900):'');
    if(apply){apply.disabled=false;apply.textContent='Spróbuj ponownie';}
    return;
  }
  if(progress.state&&['launching','checking','fetching','updating','dependencies'].includes(progress.state)){
    text.textContent=progress.message||'Aktualizacja w toku...';
    badge.textContent='aktualizacja';
    if(detail)detail.textContent='PID '+(data?.updater_pid||progress?.pid||'—')+' · Nie zamykaj Content OS. Strona przeładuje się automatycznie.';
    if(apply)apply.disabled=true;
    return;
  }
  if(data?.local_sha&&data?.runtime_sha&&data.local_sha!==data.runtime_sha){
    text.textContent='Pliki są zaktualizowane, ale backend nadal działa na starszej wersji.';
    badge.textContent='restart wymagany';
    if(detail)detail.textContent='Pliki '+shortSha(data.local_sha)+' · backend '+shortSha(data.runtime_sha)+'. Uruchom ponownie Content OS.';
    if(apply){apply.disabled=true;apply.textContent='Restart wymagany';}
    return;
  }
  if(!data?.branch_match){
    text.textContent='Automatyczna aktualizacja jest wstrzymana na tym branchu.';
    badge.textContent=data?.current_branch||'branch';
    if(detail)detail.textContent='Auto-update śledzi '+(data?.branch||'dev')+'.';
    if(apply)apply.disabled=true;
    return;
  }
  if(data?.dirty){
    text.textContent='Wykryto lokalne zmiany w śledzonych plikach.';
    badge.textContent='lokalne zmiany';
    const files=(data?.dirty_files||[]);
    if(detail)detail.textContent=files.length?('Blokujące pliki: '+files.join(', ')):'Najpierw commit/stash zmian w repozytorium.';
    if(apply)apply.disabled=true;
    return;
  }
  if(data?.update_available){
    text.textContent='Dostępna jest nowsza wersja Content OS.';
    badge.textContent='update';
    if(detail)detail.textContent='Pliki '+shortSha(data.local_sha)+' · backend '+shortSha(data.runtime_sha)+' · dev '+shortSha(data.remote_sha);
    if(apply){apply.disabled=!data.can_apply;apply.textContent='Aktualizuj i przeładuj';}
    return;
  }
  text.textContent='Masz najnowszą wersję Content OS.';
  badge.textContent='aktualne';
  if(detail)detail.textContent='Pliki '+shortSha(data?.local_sha)+' · backend '+shortSha(data?.runtime_sha)+' · branch '+(data?.current_branch||data?.branch||'dev');
  if(apply){apply.disabled=true;apply.textContent='Aktualizuj teraz';}
}
async function loadUpdateStatus(refreshRemote=false){
  try{
    const data=await api('/api/system/update?refresh_remote='+(refreshRemote?'true':'false'));
    renderUpdateStatus(data);
    return data;
  }catch(e){
    renderUpdateStatus({error:e.message||String(e)});
    return null;
  }
}
async function saveUpdateSettings(){
  try{
    const data=await api('/api/system/update/settings',{
      method:'PATCH',
      body:JSON.stringify({
        auto_update_on_start:!!$('#autoUpdateOnStart')?.checked,
        background_auto_update:!!$('#backgroundAutoUpdate')?.checked
      })
    });
    if(updateStatusCache)renderUpdateStatus({...updateStatusCache,...data});
    toast('Zapisano ustawienia aktualizacji');
  }catch(e){showError(e,{title:'Nie udało się zapisać ustawień aktualizacji',context:'System / Aktualizacje'});}
}
async function waitForUpdateAndReload(targetSha=''){
  const deadline=Date.now()+90000;
  let sawDisconnect=false;
  while(Date.now()<deadline){
    await new Promise(r=>setTimeout(r,1500));
    try{
      const data=await api('/api/system/update?refresh_remote=false');
      renderUpdateStatus(data);
      if(data?.progress?.state==='error'){
        throw new Error(data.progress.message||'Aktualizacja nie powiodła się.');
      }
      if(targetSha&&data?.runtime_sha===targetSha){
        location.reload();
        return;
      }
      if(!targetSha&&data?.progress?.state==='complete'&&data?.runtime_sha===data?.local_sha){
        location.reload();
        return;
      }
    }catch(e){
      const message=String(e?.message||e||'');
      if(/fetch|network|failed to fetch|load failed/i.test(message)){
        sawDisconnect=true;
        continue;
      }
      showError(e,{title:'Aktualizacja nie powiodła się',context:'System / Aktualizacje'});
      return;
    }
  }
  showError(new Error(
    sawDisconnect
      ? 'Backend nie wrócił na nowej wersji po aktualizacji.'
      : 'Nie potwierdzono nowego commita po aktualizacji.'
  ),{title:'Aktualizacja wymaga sprawdzenia',context:'System / Aktualizacje'});
}

async function applyUpdate({background=false}={}){
  if(updateApplying)return;
  if(background&&!updateIdle())return;
  updateApplying=true;
  let targetSha='';
  try{
    const before=await loadUpdateStatus(true);
    targetSha=before?.remote_sha||'';

    if(!before?.update_available){
      renderUpdateStatus(before||{});
      if(!background) toast('Content OS jest już aktualny');
      return;
    }

    if(!before?.can_apply){
      const blockers=(before?.blockers||[]);
      const summary=blockers.length
        ? blockers.map(b=>b.message+(b.files?.length?' Pliki: '+b.files.join(', '):'')).join('\n')
        : 'Updater nie spełnił warunków bezpiecznej aktualizacji.';
      throw new Error(summary);
    }

    renderUpdateStatus({...before,progress:{state:'updating',message:'Aktualizuję Content OS do '+shortSha(targetSha)+'...'}});

    try{
      const result=await api('/api/system/update/apply',{method:'POST',body:'{}'});
      if(result?.runtime_sha===targetSha || result?.status?.runtime_sha===targetSha){
        location.reload();
        return;
      }
      if(result?.dependencies_changed){
        showError(new Error('Zmieniono requirements.txt. Wymagany jest pełny restart Content OS przez start_all_windows.bat.'),{
          title:'Aktualizacja wymaga restartu',
          context:'System / Aktualizacje',
          action:'Kod został zaktualizowany, ale zmieniły się zależności Pythona.',
          hint:'Uruchom ponownie Content OS przez start_all_windows.bat.'
        });
        return;
      }
    }catch(e){
      const message=String(e?.message||e||'');
      const reloadExpected=/fetch|network|failed to fetch|load failed/i.test(message);
      if(!reloadExpected) throw e;
    }

    await waitForUpdateAndReload(targetSha);
  }catch(e){
    showError(e,{title:'Nie udało się zaktualizować Content OS',context:'System / Aktualizacje'});
  }finally{
    updateApplying=false;
  }
}

function startBackgroundUpdateWatcher(){
  if(updatePollTimer)clearInterval(updatePollTimer);
  updatePollTimer=setInterval(async()=>{
    if(!state.workspaceId||document.visibilityState==='hidden')return;
    const data=await loadUpdateStatus(true);
    if(data?.background_auto_update&&data?.update_available&&data?.can_apply&&updateIdle()){
      await applyUpdate({background:true});
    }
  },60000);
}

function applyTheme(name){
  const allowed=['studio-violet','soft-ember','sage-berry','terracotta-calm','indigo-mist'];
  const theme=allowed.includes(name)?name:'studio-violet';
  document.documentElement.dataset.theme=theme;
  try{localStorage.setItem('contentOsTheme',theme);}catch(_){}
  document.querySelectorAll('[data-theme-choice]').forEach(b=>b.classList.toggle('active',b.dataset.themeChoice===theme));
}
async function init(){
  let savedTheme='studio-violet';
  try{
    savedTheme=localStorage.getItem('contentOsTheme')||savedTheme;
    // Existing installs recorded Soft Ember as their former default.
    // Migrate that default once, without overriding other chosen themes or later choices.
    if(savedTheme==='soft-ember'&&!localStorage.getItem('contentOsStudioVioletMigrationV2')){
      savedTheme='studio-violet';
    }
    localStorage.setItem('contentOsStudioVioletMigrationV2','1');
  }catch(_){}
  applyTheme(savedTheme);
  [state.workspaces, state.profiles, state.aiStatus] = await Promise.all([
    api('/api/onboarding/workspaces'), api('/api/profiles'), api('/api/ai/status')
  ]);
  state.workspaceId=state.profiles[0]?.workspace_id||state.workspaces[0]?.id||'';
  let savedProfileId='';
  try{savedProfileId=localStorage.getItem('contentOsActiveProfile')||'';}catch(_){}
  const previewProfile=state.profiles.find(profile=>profile.id==='preview_demo');
  if(state.profiles.some(profile=>profile.id===savedProfileId)) state.profileId=savedProfileId;
  else if(previewProfile) state.profileId=previewProfile.id;
  else state.profileId=state.profiles[0]?.id||'';
  state.workspaceId=state.profiles.find(profile=>profile.id===state.profileId)?.workspace_id||state.workspaceId;
  const select=$('#profileSelect');
  select.innerHTML=state.profiles.map(p=>`<option value="${p.id}">${p.name}</option>`).join('');
  select.value=state.profileId;
  select.addEventListener('change', async e=>{
    stopComfyPolling();
    clearComfyPreviewUrls();
    state.profileId=e.target.value; state.comfyPrompt=null;
    state.workspaceId=state.profiles.find(p=>p.id===state.profileId)?.workspace_id||state.workspaceId;
    try{localStorage.setItem('contentOsActiveProfile',state.profileId);}catch(_){}
    window.dispatchEvent(new Event("contentos:workspacechange"));
    await refresh(); await loadProfilePolicy();
  });
  $('#scanBtn').addEventListener('click', scanFolder);
  $('#folderBtn').addEventListener('click', setFolder);
  $('#buildCalendarBtn')?.addEventListener('click', buildCalendarNow);
  $('#chatSendBtn').addEventListener('click', sendChat);
  $('#chatClearBtn').addEventListener('click', clearChat);
  $('#configureIntegrationsBtn')?.addEventListener('click',()=>window.openOnboarding?.({profileId:state.profileId}));
  $('#newProfileBtn')?.addEventListener('click',()=>window.openOnboarding?.({newProfile:true}));
  $('#policySaveBtn')?.addEventListener('click',saveProfilePolicy);
  $('#chatInput').addEventListener('keydown', e=>{
    if(e.key==='Enter' && !e.shiftKey){e.preventDefault(); sendChat();}
  });
  $$('.chat-preset').forEach(btn=>btn.addEventListener('click',()=>{
    const input=$('#chatInput');
    input.value=btn.dataset.prompt;
    input.focus();
  }));
  // Navigation click ownership moved to the operator router; switchView remains the view renderer.
  $$('.system-tabs button').forEach(b=>b.addEventListener('click',()=>setSystemTab(b.dataset.systemTarget||'overview')));
  $$('[data-settings-category-select]').forEach(b=>b.addEventListener('click',()=>selectSettingsCategory(b.dataset.settingsCategorySelect)));
  $$('[data-theme-choice]').forEach(b=>b.addEventListener('click',()=>applyTheme(b.dataset.themeChoice)));
  $('#libraryPrepareReview')?.addEventListener('click',prepareSelectedForReview);
  $('#libraryAnalyzeSelected')?.addEventListener('click',analyzeSelectedAssets);
  $('#qualityBatchBtn')?.addEventListener('click',retryLibraryIntelligence);
  $('#libraryClearSelection')?.addEventListener('click',clearLibrarySelection);
  $('#adsGenerateBtn')?.addEventListener('click',generateAdsRecommendations);
  $('#adsPolicySaveBtn')?.addEventListener('click',saveAdsPolicy);
  $('#comfyTestBtn')?.addEventListener('click',testComfyEngine);
  $('#comfyGenerateBtn')?.addEventListener('click',generateComfyAsset);
  $('#comfyCollectBtn')?.addEventListener('click',collectComfyPrompt);
  $('#comfySizePreset')?.addEventListener('change',applyComfySizePreset);
  $('#comfyTemplateSelect')?.addEventListener('change',renderComfyEngine);
  $('#applyUpdateBtn')?.addEventListener('click',()=>applyUpdate());
  $('#autoUpdateOnStart')?.addEventListener('change',saveUpdateSettings);
  $('#backgroundAutoUpdate')?.addEventListener('change',saveUpdateSettings);
  renderAIStatus();
  if(state.profileId){
    await refresh();
    await loadProfilePolicy();
  }
  setSystemTab(document.body.dataset.systemEntry||'overview');
  await loadUpdateStatus(true);
  startBackgroundUpdateWatcher();
  if(!state.profiles.length||location.hash==='#onboarding') window.openOnboarding?.();
  window.contentOSReady=true;
  window.dispatchEvent(new Event('contentos:ready'));
}

let settingsCategory='appearance';
function setSystemTab(name,preserveCategory=false){
  if(!preserveCategory&&name!=='connections')settingsCategory=name==='advanced'?'advanced':'appearance';
  document.querySelectorAll('.system-tabs button').forEach(
    b=>b.classList.toggle('active',b.dataset.systemTarget===name)
  );
  document.querySelectorAll('.system-section').forEach(
    x=>x.classList.toggle('system-hidden',!x.classList.contains(name))
  );
  document.querySelectorAll('#settingsView [data-settings-panel]').forEach(
    panel=>{panel.hidden=panel.dataset.settingsPanel!==settingsCategory;}
  );
  document.querySelectorAll('#settingsView [data-settings-category-select]').forEach(button=>{
    const active=button.dataset.settingsCategorySelect===settingsCategory;
    button.classList.toggle('active',active);
    button.setAttribute('aria-pressed',String(active));
  });
  const settings=$('#settingsView');
  settings?.classList.toggle('integrations-mode',name==='connections');
  if($('#viewTitle')&&settings?.classList.contains('active'))$('#viewTitle').textContent=name==='connections'?'Integrations':'System';
  if(name==='connections')renderIntegrationDetail();
}
function selectSettingsCategory(category){
  if(!['appearance','updates','policy','advanced'].includes(category))return;
  settingsCategory=category;
  setSystemTab(category==='advanced'?'advanced':'overview',true);
}

let metaCalendarSyncing=false;
async function reconcileMetaCalendar(){
  if(metaCalendarSyncing||!state.profileId)return;
  metaCalendarSyncing=true;
  try{
    await api('/api/profiles/'+encodeURIComponent(state.profileId)+'/distributions/reconcile',{method:'POST'});
    const [posts,calendar]=await Promise.all([
      api('/api/posts?profile_id='+encodeURIComponent(state.profileId)+'&limit=500'),
      api('/api/calendar/'+encodeURIComponent(state.profileId)+'?month='+encodeURIComponent(state.calendarMonth))
    ]);
    state.posts=posts;state.calendar=calendar;
    if(window.refreshTerminarzCalendar) await window.refreshTerminarzCalendar();
    else window.renderVisualCalendar?.();
    window.renderScheduleList?.();
  }catch(e){console.warn('Meta calendar reconciliation failed',e);}
  finally{metaCalendarSyncing=false;}
}
function switchView(name){
  const systemEntry=document.body.dataset.systemEntry||'overview';
  $$('.nav').forEach(n=>n.classList.toggle('active',n.dataset.view===name&&(name!=='settings'||!n.dataset.systemEntry||n.dataset.systemEntry===systemEntry)));
  $$('.view').forEach(v=>v.classList.remove('active'));
  $(`#${name}View`)?.classList.add('active');
  const titles={command:'Command Center',campaigns:'Campaigns',dashboard:'Review',calendar:'Terminarz',library:'Biblioteka',creative:'Creative Studio',video:'Video Studio',analytics:'Analityka',brand:'Brand',ads:'Ads / Funnel',settings:'System',content:'Content Run',chat:'AI Chat'};
  $('#viewTitle').textContent=name==='settings'&&systemEntry==='connections'?'Integrations':(titles[name]||name);
  $$('.view-actions').forEach(x=>x.classList.toggle('active',x.dataset.forView===name));
  if(name==='settings'&&!$('.system-tabs button.active')) setSystemTab('overview');
  if(name==='settings'){loadIntegrations();loadUpdateStatus(true);}
  if(name==='content'){loadProduction();loadCharacters();}
  if(name==='brand')window.openProfileEditor?.();
  if(['analytics','ads'].includes(name))refresh();
  if(name==='calendar'){reconcileMetaCalendar();window.refreshTerminarzCalendar?.().catch(console.warn);}
  if(name==='chat')loadChat();
  window.dispatchEvent(new CustomEvent("contentos:viewchange",{detail:{view:name}}));
  if(name==='chat') setTimeout(()=>$('#chatInput')?.focus(),50);

}
window.switchView=switchView;

async function refresh(){
  const profile=state.profiles.find(p=>p.id===state.profileId);
  $('#profileDescription').textContent=profile?.description||'';
  const month=state.calendarMonth;
  const [overview,posts,assets,review,calendar,analytics,trends,sessions,ads,adsRecommendations,libraryIntelligence]=await Promise.all([
    api(`/api/overview/${state.profileId}`),
    api(`/api/posts?profile_id=${state.profileId}&limit=500`),
    api(`/api/assets?profile_id=${state.profileId}`),
    api(`/api/review/${state.profileId}/feed`),
    api(`/api/calendar/${state.profileId}?month=${encodeURIComponent(month)}`),
    $('#analyticsView')?.classList.contains('active')?api(`/api/analytics/${state.profileId}?days=90`):Promise.resolve(null),
    $('#analyticsView')?.classList.contains('active')?api(`/api/research/${state.profileId}/trends?window_days=30&limit=12`).catch(()=>({items:[]})):Promise.resolve({items:[]}),
    api(`/api/sessions?profile_id=${state.profileId}&limit=8`),
    $('#adsView')?.classList.contains('active')?api(`/api/ads/${state.profileId}/summary?days=30`):Promise.resolve(null),
    $('#adsView')?.classList.contains('active')?api(`/api/ads/${state.profileId}/recommendations?status=PENDING&limit=50`):Promise.resolve([]),
    api(`/api/library/${state.profileId}/intelligence`).catch(()=>null)
  ]);
  state.posts=posts; state.assets=assets; state.review=review.items; state.reviewRemaining=review.remaining; state.calendar=calendar; state.analytics=analytics; state.trends=trends; state.sessions=sessions; state.ads=ads; state.adsRecommendations=adsRecommendations; state.libraryIntelligence=libraryIntelligence;
  if($('#waitingCount'))$('#waitingCount').textContent=review.remaining;
  if($('#assetCount'))$('#assetCount').textContent=overview.total_assets;
  renderQueue(review);
  renderContent();
  renderPipelineSessions();
  if(document.querySelector('#contentView')?.classList.contains('active')){loadProduction();if(charactersProfile!==state.profileId)loadCharacters();}
  if($('#calendarView')?.classList.contains('active')&&window.refreshTerminarzCalendar) await window.refreshTerminarzCalendar();
  else if(window.renderVisualCalendar) window.renderVisualCalendar(); else renderCalendar();
  window.renderScheduleList?.();
  renderAssets();
  renderShellStatus();
  if(window.renderAnalyticsDashboard) window.renderAnalyticsDashboard();
  renderAds();
}

function renderAds(){
  const data=state.ads;if(!data)return;
  const metrics=data.metrics||{},policy=data.policy||{};
  const kpis=$('#adsKpis');
  if(kpis){
    const rows=[
      ['Spend',Number(metrics.spend||0).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+' '+(policy.currency||'USD')],
      ['ROAS',Number(metrics.roas||0).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+'×'],
      ['CTR',Number(metrics.ctr||0).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+'%'],
      ['CPC',Number(metrics.cpc||0).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+' '+(policy.currency||'USD')],
      ['CPA',Number(metrics.cpa||0).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+' '+(policy.currency||'USD')],
      ['Revenue',Number(metrics.revenue||0).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2})+' '+(policy.currency||'USD')]
    ];
    kpis.innerHTML=rows.map(x=>'<article><span>'+esc(x[0])+'</span><strong>'+esc(x[1])+'</strong></article>').join('');
  }
  if($('#adsModeLabel'))$('#adsModeLabel').textContent=policy.mode||'RECOMMEND';
  if($('#adsWriteStatus'))$('#adsWriteStatus').textContent=policy.external_writes_enabled?'Write connector aktywny':'Zewnętrzne write’y wyłączone';
  if($('#adsPendingCount'))$('#adsPendingCount').textContent=(state.adsRecommendations||[]).length+' oczekujących';

  const recRoot=$('#adsRecommendations');
  if(recRoot){
    const rows=state.adsRecommendations||[];
    recRoot.innerHTML=rows.length?rows.map(r=>{
      const p=r.proposed||{},e=r.evidence||{};
      const budget=Number(p.daily_budget||0).toLocaleString('pl-PL',{minimumFractionDigits:2,maximumFractionDigits:2});
      return '<article class="ads-rec-card">'+
        '<div class="ads-rec-score"><span>AI score</span><strong>'+Number(r.score||0).toFixed(2)+'</strong></div>'+
        '<div class="ads-rec-body"><div class="ads-rec-title"><div><span class="eyebrow">'+esc((r.platform||'meta').toUpperCase())+' · '+esc(r.recommendation_type||'TEST')+'</span><h4>'+esc(e.theme||('Post #'+r.post_id))+'</h4></div><span class="asset-state ready">AD-SAFE</span></div>'+
        '<p>'+esc(r.rationale||'')+'</p>'+
        '<div class="ads-rec-evidence"><span>'+Number(e.views||0).toLocaleString('pl-PL')+' views</span><span>'+Number(e.saves||0).toLocaleString('pl-PL')+' saves</span><span>'+Number(e.shares||0).toLocaleString('pl-PL')+' shares</span><span>'+Number(e.revenue_usd||0).toFixed(2)+' USD revenue</span></div>'+
        '<div class="ads-rec-proposal"><strong>'+budget+' '+esc(policy.currency||'USD')+' / dzień</strong><span>'+Number(p.duration_days||3)+' dni · '+esc(p.objective||'TRAFFIC')+'</span></div>'+
        '<div class="ads-rec-actions"><button class="button secondary" onclick="decideAdsRecommendation('+r.id+',\'REJECT\')">Odrzuć</button><button class="button primary" onclick="decideAdsRecommendation('+r.id+',\'APPROVE\')">Zatwierdź test</button></div>'+
        '</div></article>';
    }).join(''):'<div class="analytics-empty-card"><strong>Brak rekomendacji</strong><span>Uruchom skan organicznych wyników, aby AI znalazło kandydatów do paid testu.</span></div>';
  }

  const creatives=$('#adsCreatives');
  if(creatives){
    const rows=data.recent_creatives||[];
    creatives.innerHTML=rows.length?rows.map(x=>{
      const gate=x.policy_gate||{};
      const cls=x.ad_safe_status==='SAFE'?'ready':'error';
      const reasons=(gate.reasons||[]).join(' · ');
      return '<article class="ads-creative-row"><div><strong>'+esc((x.platform||'').toUpperCase())+' · creative #'+x.id+'</strong><span>Post #'+(x.post_id||'—')+' · '+esc(x.content_tier||'STANDARD')+'</span></div><div><span class="asset-state '+cls+'">'+esc(x.ad_safe_status||'UNREVIEWED')+'</span><small>'+esc(reasons||'Brak blockerów policy gate')+'</small></div></article>';
    }).join(''):'<div class="analytics-empty-card"><strong>Brak kreacji paid</strong><span>Pojawią się tutaj po utworzeniu pierwszego kontrolowanego testu.</span></div>';
  }

  const connectors=$('#adsConnectors');
  if(connectors){
    const rows=Object.entries(data.external_connectors||{});
    connectors.innerHTML=rows.map(([name,status])=>'<div class="ads-connector-row"><span>'+esc(name.toUpperCase())+'</span><strong>'+esc(status==='not_connected'?'Niepołączone':status)+'</strong></div>').join('');
  }

  if($('#adsPolicyMode'))$('#adsPolicyMode').value=policy.mode||'RECOMMEND';
  if($('#adsMaxDaily'))$('#adsMaxDaily').value=policy.max_daily_budget??50;
  if($('#adsMaxTest'))$('#adsMaxTest').value=policy.max_test_daily_budget??20;
  if($('#adsMaxIncrease'))$('#adsMaxIncrease').value=policy.max_daily_increase_pct??30;
  if($('#adsMaxCpa'))$('#adsMaxCpa').value=policy.max_cpa??'';
  if($('#adsSafeRequired'))$('#adsSafeRequired').checked=policy.ad_safe_required!==false;
  document.querySelectorAll('.adsPlatform').forEach(x=>x.checked=(policy.allowed_platforms||[]).includes(x.value));
}

async function generateAdsRecommendations(){
  const btn=$('#adsGenerateBtn');if(btn){btn.disabled=true;btn.textContent='Analizuję organic…';}
  try{
    const result=await api('/api/ads/'+encodeURIComponent(state.profileId)+'/recommendations/generate?platform=meta&days=30&limit=12',{method:'POST'});
    toast((result.created||[]).length?'Dodano '+result.created.length+' rekomendacji paid':'Brak nowych kandydatów spełniających warunki');
    await refresh();
  }catch(e){showError(e,{title:'Nie udało się wygenerować rekomendacji Ads',context:'Ads'});}
  finally{if(btn){btn.disabled=false;btn.textContent='Znajdź kandydatów do promocji';}}
}

async function saveAdsPolicy(){
  const platforms=[...document.querySelectorAll('.adsPlatform')].filter(x=>x.checked).map(x=>x.value);
  const body={
    mode:$('#adsPolicyMode')?.value||'RECOMMEND',
    max_daily_budget:Number($('#adsMaxDaily')?.value||0),
    max_test_daily_budget:Number($('#adsMaxTest')?.value||0),
    max_daily_increase_pct:Number($('#adsMaxIncrease')?.value||0),
    max_cpa:$('#adsMaxCpa')?.value?Number($('#adsMaxCpa').value):null,
    allowed_platforms:platforms,
    ad_safe_required:!!$('#adsSafeRequired')?.checked,
    external_writes_enabled:false
  };
  try{
    await api('/api/ads/'+encodeURIComponent(state.profileId)+'/policy',{method:'PATCH',body:JSON.stringify(body)});
    toast('Limity Ads zapisane');
    await refresh();
  }catch(e){showError(e,{title:'Nie udało się zapisać ustawień Ads',context:'Ads'});}
}

async function decideAdsRecommendation(id,decision){
  try{
    const result=await api('/api/ads/recommendations/'+id+'/decision',{method:'POST',body:JSON.stringify({decision,note:''})});
    toast(decision==='APPROVE'?(result.external_action==='NOT_EXECUTED'?'Test zatwierdzony. Zewnętrzny write pozostaje wyłączony.':'Test zatwierdzony'):'Rekomendacja odrzucona');
    await refresh();
  }catch(e){showError(e,{title:'Nie udało się zapisać decyzji',context:'Ads'});}
}
window.decideAdsRecommendation=decideAdsRecommendation;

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
    showError(e,{title:'AI Chat nie odpowiedział',context:'AI Chat'});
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

function renderQueue(groups){
  const root=$('#queue');
  if(!groups.length){root.innerHTML='<div class="empty">Brak treści wymagających uwagi.</div>';return;}
  root.innerHTML=groups.map(group=>{
    const options=(group.options||[]).map(option=>{
      const media=(option.assets||[]).map(asset=>
        '<img src="/api/assets/'+asset.id+'/preview" alt="" loading="lazy">'
      ).join('');
      return '<article class="post-card review-option-card">'+
        (media?'<div class="review-option-media">'+media+'</div>':'')+
        '<div class="review-option-body"><div class="meta"><span class="pill">Wariant '+option.option_no+'</span>'+
        '<span class="pill">'+esc(group.format||'post')+'</span>'+
        '<span class="pill">'+esc(group.platform||'')+'</span>'+
        '<span class="pill">'+fmtDate(group.scheduled_for)+'</span></div>'+
        '<h3>'+esc(group.theme||'Treść do Review')+'</h3>'+
        '<div class="caption">'+esc(option.caption||'Brak copy')+'</div>'+
        (option.rationale?'<small>'+esc(option.rationale)+'</small>':'')+
        '<div class="card-actions">'+
          '<button class="button primary" onclick="approveReviewOption('+option.id+')">✓ Zatwierdź</button>'+
          '<button class="button secondary" onclick="regenerateReviewCopy('+option.id+')">↻ Inne copy</button>'+
          '<button class="button secondary" onclick="editReviewCopy('+option.id+','+JSON.stringify(option.caption||'')+')">Edytuj copy</button>'+
          '<button class="button danger" onclick="rejectReviewOption('+option.id+')">Odrzuć</button>'+
        '</div></div></article>';
    }).join('');
    return '<section class="review-group">'+options+'</section>';
  }).join('');
}
async function approveReviewOption(id){
  try{await api('/api/review/options/'+id+'/approve',{method:'POST'});toast('Wariant zatwierdzony');await refresh();}
  catch(e){showError(e,{title:'Nie udało się zatwierdzić propozycji',context:'Review'});}
}
async function rejectReviewOption(id){
  try{await api('/api/review/options/'+id+'/reject',{method:'POST'});toast('Wariant odrzucony');await refresh();}
  catch(e){showError(e,{title:'Nie udało się odrzucić propozycji',context:'Review'});}
}
async function regenerateReviewCopy(id){
  try{
    toast('Generuję dodatkowy wariant copy…');
    await api('/api/review/options/'+id+'/regenerate-copy',{method:'POST'});
    await refresh();
    toast('Dodano nowe copy dla tej samej kreacji');
  }catch(e){showError(e,{title:'Nie udało się wygenerować nowego copy',context:'Review'});}
}
async function editReviewCopy(id,current){
  const caption=prompt('Edytuj copy',current||'');
  if(caption===null)return;
  const clean=String(caption||'').trim();
  if(!clean){toast('Copy nie może być puste');return;}
  try{
    await api('/api/review/options/'+id,{method:'PATCH',body:JSON.stringify({caption:clean,note:'Manual edit in Review'})});
    await refresh();toast('Copy zapisane');
  }catch(e){showError(e,{title:'Nie udało się zapisać copy',context:'Review'});}
}
window.approveReviewOption=approveReviewOption;
window.rejectReviewOption=rejectReviewOption;
window.regenerateReviewCopy=regenerateReviewCopy;
window.editReviewCopy=editReviewCopy;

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
  const root=$('#contentTable');
  if(!root)return;
  const humanStatus=s=>({PUBLISH_UNKNOWN:'Wymaga synchronizacji',UNKNOWN:'Wymaga synchronizacji',PUBLISHED:'Opublikowany',SCHEDULED:'Zaplanowany',APPROVED:'Zatwierdzony',REJECTED:'Odrzucony',DRAFT:'Szkic'}[String(s||'').toUpperCase()]||s||'—');
  const rows=state.posts.map(p=>`<tr><td>${p.id}</td><td>${esc(p.title)}</td><td>${p.format}</td><td>${esc(p.category)}</td><td data-raw-status="${esc(p.status)}">${esc(humanStatus(p.status))}</td><td>${fmtDate(p.publish_at)}</td><td>${p.platforms.join(', ')}</td></tr>`).join('');
  root.innerHTML=`<table><thead><tr><th>ID</th><th>Treść</th><th>Format</th><th>Kategoria</th><th>Status</th><th>Publikacja</th><th>Platformy</th></tr></thead><tbody>${rows||'<tr><td colspan="7">Brak postów</td></tr>'}</tbody></table>`;
}
function renderCalendar(){
  const list=[...state.posts].filter(p=>p.publish_at).sort((a,b)=>new Date(a.publish_at)-new Date(b.publish_at));
  $('#calendarList').innerHTML=list.length?list.map(p=>`<div class="calendar-row"><div class="date">${fmtDate(p.publish_at)}</div><div><strong>${esc(p.title)}</strong><div class="caption">${esc(p.category)}</div></div><div>${p.status}</div></div>`).join(''):'<div class="empty">Brak zaplanowanych publikacji.</div>';
}
let libraryFilter='all';
let librarySearch='';
let librarySort='newest';
let libraryViewMode=localStorage.getItem('contentos.library.viewMode')==='dense'?'dense':'grid';
let libraryGridColumns=Math.min(6,Math.max(2,Number(localStorage.getItem('contentos.library.gridColumns')||3)));
let libraryMediaFilter='all';
let libraryAnalysisFilter='all';
let libraryUsageFilter='all';
let libraryQualityFilter='all';
let libraryPickRubric=localStorage.getItem('contentos.library.pickRubric')||'GENERAL_PHOTO';
let activeLibraryAssetId=null;
const librarySelection=new Set();

function assetAnalysisState(a){
  if(a.ai_score!==null&&a.ai_score!==undefined) return {label:'Gotowe',cls:'ready'};
  const s=String(a.status||'NEW').toUpperCase();
  if(['ERROR','FAILED'].includes(s)) return {label:'Błąd',cls:'error'};
  if(['AI_REVIEWED','ANALYZED'].includes(s)) return {label:'Gotowe',cls:'ready'};
  return {label:'Do analizy',cls:'pending'};
}
function assetSourceKind(a){
  const source=String(a.source||'local_folder').toLowerCase();
  if(source.includes('google_drive'))return 'drive';
  if(source.includes('comfy'))return 'generated';
  return 'mine';
}
function assetSourceLabel(a){
  const kind=assetSourceKind(a);
  return kind==='drive'?'DRIVE':kind==='generated'?'GENERATED':'LOCAL';
}
function assetTagPayload(a){
  try{
    const raw=typeof a.tags==='string'?JSON.parse(a.tags||'{}'):(a.tags||{});
    if(Array.isArray(raw))return {tags:raw};
    return raw&&typeof raw==='object'?raw:{};
  }catch(_){return {};}
}
function assetSearchText(a){
  const data=assetTagPayload(a),vision=data.vision||{};
  return [a.filename,a.source,a.media_type,vision.subject,...(vision.tags||[]),...(vision.issues||[])].join(' ').toLowerCase();
}
function assetUsageCount(id){
  return (state.posts||[]).reduce((sum,p)=>sum+(p.assets||[]).filter(a=>Number(a.id)===Number(id)).length,0);
}
function visibleAssets(){
  let rows=state.assets.filter(a=>{
    const st=assetAnalysisState(a);
    if(libraryFilter==='mine')return assetSourceKind(a)==='mine';
    if(libraryFilter==='drive')return assetSourceKind(a)==='drive';
    if(libraryFilter==='generated')return assetSourceKind(a)==='generated';
    if(libraryFilter==='video')return a.media_type==='video';
    if(libraryFilter==='picks')return a.visual_rubric_id===libraryPickRubric && a.ai_score!==null && a.ai_score!==undefined;
    if(libraryFilter==='unreviewed')return st.cls==='pending';
    return true;
  });
  if(librarySearch)rows=rows.filter(a=>assetSearchText(a).includes(librarySearch));
  if(libraryMediaFilter!=='all')rows=rows.filter(a=>a.media_type===libraryMediaFilter);
  if(libraryAnalysisFilter!=='all')rows=rows.filter(a=>assetAnalysisState(a).cls===libraryAnalysisFilter);
  if(libraryUsageFilter!=='all')rows=rows.filter(a=>{
    const used=assetUsageCount(a.id)>0;
    return libraryUsageFilter==='used'?used:!used;
  });
  if(libraryQualityFilter!=='all'){
    const min=Number(libraryQualityFilter||0);
    rows=rows.filter(a=>Number(a.ai_score||0)>=min);
  }
  rows=[...rows].sort((a,b)=>{
    if(libraryFilter==='picks'||librarySort==='quality')return Number(b.ai_score||-1)-Number(a.ai_score||-1);
    if(librarySort==='name')return String(a.filename||'').localeCompare(String(b.filename||''),'pl');
    return new Date(b.created_at)-new Date(a.created_at);
  });
  return rows;
}
function renderLibraryStats(){
  const all=state.assets||[];
  const total=Number(state.libraryBrowse?.total ?? state.libraryIntelligence?.total ?? all.length);
  const pairs=[
    ['libraryImportedCount',total],
    ['libraryPicksCount',all.filter(a=>a.visual_rubric_id===libraryPickRubric&&a.ai_score!==null&&a.ai_score!==undefined).length],
    ['libraryUnreviewedCount',all.filter(a=>assetAnalysisState(a).cls==='pending').length],
    ['libraryVideoCount',all.filter(a=>a.media_type==='video').length],
  ];
  for(const [id,value] of pairs){const el=$('#'+id);if(el)el.textContent=value;}
  const progress=$('#qualityProgress'),intel=state.libraryIntelligence;
  if(progress&&intel){
    const active=Number(intel.pending||0)+Number(intel.indexing||0);
    progress.textContent=intel.total
      ? ('AI: '+Number(intel.done||0).toLocaleString('pl-PL')+' / '+Number(intel.total||0).toLocaleString('pl-PL')+
         ' · '+Number(intel.percent||0).toFixed(1)+'%'+
         (active?' · w kolejce '+active:'')+
         (intel.failed?' · błędy '+intel.failed:''))
      : 'Brak mediów do analizy.';
  }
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
async function prepareSelectedForReview(){
  const ids=[...librarySelection];
  if(!ids.length)return;
  const theme=prompt('Temat / cel tego posta:','Nowy post');
  if(theme===null)return;
  const cleanTheme=String(theme||'').trim();
  if(!cleanTheme){toast('Wpisz temat posta');return;}
  const btn=$('#libraryPrepareReview');
  if(btn){btn.disabled=true;btn.textContent='Przygotowuję Review…';}
  try{
    const result=await api('/api/profiles/'+encodeURIComponent(state.profileId)+'/review/from-assets',{
      method:'POST',
      body:JSON.stringify({asset_ids:ids,theme:cleanTheme,objective:'reach'})
    });
    librarySelection.clear();
    await refresh();
    renderLibrarySelection();
    switchView('dashboard');
    toast(result.copy_error?'Review gotowe. Copy wymaga ręcznej edycji.':'Review gotowe');
  }catch(e){
    showError(e,{title:'Nie udało się przygotować Review',context:'Library → Review'});
  }finally{
    if(btn){btn.disabled=false;btn.textContent='Przygotuj do Review';}
  }
}

async function retryLibraryIntelligence(){
  const btn=$('#qualityBatchBtn');if(btn){btn.disabled=true;btn.textContent='Ponawiam…';}
  try{
    const result=await api('/api/library/'+encodeURIComponent(state.profileId)+'/intelligence/retry',{method:'POST'});
    toast(result.queued?'Ponowiono '+result.queued+' błędnych analiz':'Brak błędnych analiz do ponowienia');
    await refresh();
  }catch(e){showError(e,{title:'Nie udało się ponowić analizy',context:'Library / Media Intelligence'});}
  finally{if(btn){btn.disabled=false;btn.textContent='Ponów błędy analizy';}}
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
  }catch(e){showError(e,{title:'Nie udało się przeanalizować materiałów',context:'Library / Media Intelligence'});}
  finally{if(btn){btn.disabled=false;btn.textContent='Analizuj zaznaczone';}}
}
function clearLibrarySelection(){librarySelection.clear();renderAssets();renderLibrarySelection();}

function applyLibraryDensity(){
  const root=$('#assetGrid');
  const slider=$('#libraryDensity');
  const label=$('#libraryDensityValue');
  if(slider&&Number(slider.value)!==libraryGridColumns)slider.value=String(libraryGridColumns);

  if(root){
    root.style.setProperty('--library-columns',String(libraryGridColumns));
    if(label)label.textContent=libraryViewMode==='dense'?'Tryb gęsty':libraryGridColumns+' kol.';
  }else if(label){
    label.textContent=libraryGridColumns+' kol.';
  }
}
function renderAssets(){
  const root=$('#assetGrid'); if(!root)return;
  applyLibraryDensity();
  const rows=visibleAssets();
  const count=$('#libraryVisibleCount');if(count)count.textContent=state.libraryBrowse?.total!=null?(rows.length+' z '+state.libraryBrowse.total+' zasobów'):rows.length+' zasobów';
  root.className='asset-grid library-v2-grid '+(libraryViewMode==='dense'?'dense-view':'grid-view');
  root.innerHTML=rows.length?rows.map(a=>{
    const st=assetAnalysisState(a);
    const score=a.ai_score!==null&&a.ai_score!==undefined?Math.round(Number(a.ai_score)):'';
    const selected=librarySelection.has(a.id);
    return `<article class="library-media-card ${selected?'selected':''} ${activeLibraryAssetId===a.id?'active':''}">
      <button class="library-media-open" onclick="openAssetDetail(${a.id})">
        <div class="library-media-visual">
          <img src="/api/assets/${a.id}/preview" loading="lazy" alt="${esc(a.filename)}"/>
          <span class="library-source-badge ${assetSourceKind(a)}">${assetSourceLabel(a)}</span>
          ${a.media_type==='video'?'<span class="media-type-badge">▶ VIDEO</span>':''}
        </div>
        <div class="library-media-meta">
          <strong title="${esc(a.filename)}">${esc(a.filename)}</strong>
          <span>${esc(a.media_type)} ${score!==''?'· Q '+score:''}</span>
        </div>
      </button>
      <button class="media-select ${selected?'active':''}" onclick="event.stopPropagation();toggleLibrarySelection(${a.id})" aria-label="Zaznacz ${esc(a.filename)}">${selected?'✓':''}</button>
    </article>`;
  }).join(''):`<div class="library-empty"><strong>${state.assets.length?'Brak materiałów w tym widoku':'Biblioteka jest pusta'}</strong><span>${state.assets.length?'Zmień filtr lub wyszukiwanie.':'Dodaj lokalne media, Google Drive albo wygeneruj pierwszy asset.'}</span></div>`;
  renderLibraryStats();
  renderLibrarySelection();
}
async function openAssetDetail(id){
  const a=state.assets.find(x=>x.id===id);if(!a)return;
  activeLibraryAssetId=id;
  renderAssets();
  const st=assetAnalysisState(a);
  const score=a.ai_score!==null&&a.ai_score!==undefined?Math.round(Number(a.ai_score)):'—';
  const sourceLabel=assetSourceLabel(a);
  const root=$('#libraryDetailPane'); if(!root)return;
  const raw=assetTagPayload(a),vision=raw.vision||{};
  const localTags=(vision.tags||[]).slice(0,12);
  root.innerHTML=`<div class="library-detail-head"><strong>Szczegóły zasobu</strong><button type="button" onclick="closeAssetDetail()">×</button></div>
    <div class="library-detail-preview"><img src="/api/assets/${a.id}/preview" alt="${esc(a.filename)}"></div>
    <div class="library-detail-body">
      <div class="library-detail-title"><h3>${esc(a.filename)}</h3><span class="asset-state ${st.cls}">${esc(st.label)}</span></div>
      <div class="library-detail-meta"><span>${esc(a.media_type.toUpperCase())}</span><span>Q ${score}</span></div>
      <section><span class="library-detail-label">Media Intelligence</span><strong id="libraryDetailSubject">${esc(vision.subject||'Brak pełnej analizy AI')}</strong><div id="libraryDetailTags" class="asset-ai-tags">${localTags.map(x=>'<span>'+esc(x)+'</span>').join('')}</div></section>
      <section id="libraryVisualEvaluation" class="library-visual-evaluation"><span class="library-detail-label">Ocena wizualna v2</span><p>Wczytywanie oceny…</p></section>
      <section><span class="library-detail-label">Źródło</span><div class="library-source-line"><strong>${sourceLabel}</strong><small>${esc(a.source||'local_folder')}</small></div></section>
      <div id="assetPostActions" class="asset-detail-actions"></div>
    </div>`;
  if(a.media_type==='image'){
    const actions=$('#assetPostActions');
    if(actions){
      const generated=String(a.source||'').toLowerCase()==='comfyui';
      actions.innerHTML='<button class="button primary" id="assetCreatePostBtn">+ Utwórz post z tym zdjęciem</button><button class="button secondary" id="assetMarkReferenceBtn" disabled title="Reference Library będzie podłączona w kolejnym kroku">☆ Oznacz jako referencję</button><button class="button danger" id="assetDeleteBtn">Usuń z Library</button>'+(generated?'<button class="button danger strong" id="assetDeleteSourceBtn">Usuń z Library i dysku</button>':'');
      $('#assetCreatePostBtn')?.addEventListener('click',async()=>{
        try{
          const usage=await api('/api/assets/'+a.id+'/usage');
          if(Number(usage.post_use_count||0)>0){
            const when=usage.last_used_at?new Intl.DateTimeFormat('pl-PL',{dateStyle:'medium'}).format(new Date(usage.last_used_at)):'wcześniej';
            if(!confirm('To zdjęcie było już wykorzystane '+usage.post_use_count+'×, ostatnio '+when+'. Użyć ponownie?'))return;
          }
        }catch(_){}
        window.openPostComposer?.({assetId:a.id});
      });
      $('#assetDeleteBtn')?.addEventListener('click',()=>deleteLibraryAsset(a.id,false));
      $('#assetDeleteSourceBtn')?.addEventListener('click',()=>deleteLibraryAsset(a.id,true));
    }
  }
  try{
    const detail=await api('/api/quality/'+a.id);
    if(activeLibraryAssetId!==a.id)return;
    renderVisualEvaluation(a.id,detail.visual_intelligence);
    const q=detail?.quality||{},fullVision=q.vision||{};
    if(detail?.analyzed&&fullVision&&typeof fullVision==='object'){
      const subject=$('#libraryDetailSubject');if(subject)subject.textContent=fullVision.subject||'Brak opisu';
      const tags=$('#libraryDetailTags');if(tags)tags.innerHTML=(fullVision.tags||[]).slice(0,12).map(x=>'<span>'+esc(x)+'</span>').join('');
    }
  }catch(_){if(activeLibraryAssetId===a.id){const target=$('#libraryVisualEvaluation');if(target)target.textContent='Nie udało się wczytać oceny wizualnej.';}}
}
function renderVisualEvaluation(assetId,data){
  const target=$('#libraryVisualEvaluation');if(!target)return;
  const evaluation=data?.evaluation,result=evaluation?.result;
  const list=values=>values?.length?'<ul>'+values.map(value=>'<li>'+esc(value)+'</li>').join('')+'</ul>':'<p>Brak wskazanych.</p>';
  target.innerHTML='<span class="library-detail-label">Ocena wizualna v2</span>'+(result?
    '<p>'+esc(result.rationale)+'</p><small>'+esc(evaluation.rubric_id)+' v'+evaluation.rubric_version+' · '+esc(evaluation.model_id)+' / '+esc(evaluation.model_version)+' · '+(evaluation.current?'aktualna':'historyczna — kontekst lub konfiguracja uległy zmianie')+'</small>'+
    '<dl><dt>Wykonanie artystyczne</dt><dd>'+result.artistic_execution+'</dd><dt>Spójność</dt><dd>'+result.artistic_coherence+'</dd><dt>Skuteczność komunikacji</dt><dd>'+result.communication_effectiveness+'</dd></dl>'+
    '<p>Intencja: '+esc(result.artistic_intent.status)+' · pewność '+Math.round(result.artistic_intent.confidence*100)+'%. '+esc(result.artistic_intent.evidence)+'</p>'+
    '<details><summary>Obserwacje techniczne</summary>'+list(result.technical_observations.map(o=>o.property+': '+o.observation+' · '+o.intentionality.status+' ('+Math.round(o.intentionality.confidence*100)+'%)'))+'<p>Obserwacja nie jest automatycznie wadą.</p></details>'+
    '<details><summary>Przydatność, zalety i problemy</summary><h4>Polecane zastosowania</h4>'+list(result.recommended_uses)+'<h4>Przydatność według kontekstu</h4>'+list(Object.entries(result.suitability).map(([key,value])=>key+': '+value))+'<h4>Unikaj dla</h4>'+list(result.avoid_for)+'<h4>Mocne strony</h4>'+list(result.strengths)+'<h4>Problemy</h4>'+list(result.issues)+'<h4>Istotne niespełnione wymagania / uszkodzenia</h4>'+list(result.hard_failures.map(f=>f.code+': '+f.evidence))+(result.crop_notes?'<p>Kadr: '+esc(result.crop_notes)+'</p>':'')+'</details>':
    '<p>'+(data?.supported===false?'Analiza czasowa wideo nie jest wdrożona.':'Brak oceny v2. Dotychczasowe metadane i wynik pozostają dostępne.')+'</p>')+
    (data?.supported!==false?'<label>Rubryka<select id="libraryVisualRubric">'+['GENERAL_PHOTO','SOCIAL_COVER','AD_CREATIVE'].map(key=>'<option '+(key===data?.selected_rubric_id?'selected':'')+'>'+key+'</option>').join('')+'</select></label><button type="button" class="button secondary" id="libraryEvaluateBtn">Zleć ocenę wizualną</button>':'')+
    '<p id="libraryVisualStatus">'+esc(data?.index_error||({PENDING:'Indeksowanie w kolejce.',INDEXING:'Analiza w toku.',RETRY:'Oczekiwanie na ponowną analizę.',ERROR:'Analiza wymaga uwagi.'}[data?.index_status]||''))+'</p><small>QA i Review pozostają bramkami. Podobieństwo tożsamości: NOT_VALIDATED.</small>';
  $('#libraryEvaluateBtn')?.addEventListener('click',async()=>{
    const button=$('#libraryEvaluateBtn'),status=$('#libraryVisualStatus'),rubric=$('#libraryVisualRubric').value;button.disabled=true;
    try{const receipt=await api('/api/assets/'+assetId+'/visual-evaluation?rubric_id='+encodeURIComponent(rubric),{method:'POST'});
      if(activeLibraryAssetId!==assetId)return;
      if(receipt.cached){const detail=await api('/api/assets/'+assetId+'/visual-evaluation');if(activeLibraryAssetId===assetId)renderVisualEvaluation(assetId,detail);}
      else status.textContent='Ocena w kolejce indeksowania. Zadania produkcyjne mają pierwszeństwo. Otwórz ponownie szczegóły, aby sprawdzić wynik.';
    }catch(error){status.textContent=error.message||String(error);}finally{button.disabled=false;}
  });
}
async function deleteLibraryAsset(id,deleteSourceFile=false){
  const asset=state.assets.find(x=>x.id===id);
  if(!asset)return;
  const sourceDelete=deleteSourceFile===true;
  const prompt=sourceDelete
    ? 'Usunąć "'+asset.filename+'" z Library ORAZ fizycznie z dysku?\n\nTa operacja jest dostępna wyłącznie dla plików wygenerowanych przez Content OS i jest nieodwracalna.'
    : 'Usunąć "'+asset.filename+'" z Library?\n\nOryginalny plik na dysku / Drive nie zostanie usunięty.';
  if(!window.confirm(prompt))return;
  try{
    await api('/api/assets/'+id+(sourceDelete?'?delete_source_file=true':''),{method:'DELETE'});
    librarySelection.delete(id);
    if(activeLibraryAssetId===id)closeAssetDetail();
    state.assets=state.assets.filter(x=>x.id!==id);
    renderAssets();
    renderLibraryStats();
    renderLibrarySelection();
    toast(sourceDelete?'Usunięto z Library i dysku':'Usunięto z Library');
  }catch(e){
    showError(e,{
      title:sourceDelete?'Nie można usunąć pliku':'Nie można usunąć assetu',
      context:'Library',
      action:sourceDelete?'Content OS zablokował fizyczne usunięcie pliku.':'Asset jest nadal używany przez Content OS albo operacja została zablokowana.',
      hint:sourceDelete?'Fizyczne kasowanie działa tylko dla nieużywanych plików wygenerowanych i zapisanych w kontrolowanym katalogu Content OS / ComfyUI.':'Odłącz go od postów, Review, slotów produkcyjnych lub Ads i spróbuj ponownie.'
    });
  }
}
async function deleteSelectedLibraryAssets(deleteGeneratedSourceFiles=false){
  const selected=[...librarySelection];
  const ids=deleteGeneratedSourceFiles
    ? selected.filter(id=>String(state.assets.find(x=>x.id===id)?.source||'').toLowerCase()==='comfyui')
    : selected;
  if(!ids.length){
    if(deleteGeneratedSourceFiles)toast('W zaznaczeniu nie ma wygenerowanych assetów');
    return;
  }
  const prompt=deleteGeneratedSourceFiles
    ? 'Usunąć '+ids.length+' wygenerowanych assetów z Library ORAZ fizycznie z dysku?\n\nPliki źródłowe zostaną bezpowrotnie usunięte.'
    : 'Usunąć '+ids.length+' zaznaczonych assetów z Library?\n\nOryginalne pliki na dysku / Drive nie zostaną usunięte.';
  if(!window.confirm(prompt))return;
  const blocked=[];
  let deleted=0;
  for(const id of ids){
    try{
      await api('/api/assets/'+id+(deleteGeneratedSourceFiles?'?delete_source_file=true':''),{method:'DELETE'});
      state.assets=state.assets.filter(x=>x.id!==id);
      librarySelection.delete(id);
      if(activeLibraryAssetId===id)activeLibraryAssetId=null;
      deleted++;
    }catch(e){
      blocked.push({id,message:e.message||String(e)});
    }
  }
  renderAssets();
  renderLibraryStats();
  renderLibrarySelection();
  if(deleted)toast(deleteGeneratedSourceFiles?'Usunięto z Library i dysku: '+deleted:'Usunięto z Library: '+deleted);
  if(blocked.length){
    showError(new Error(blocked.map(x=>'#'+x.id+': '+x.message).join('\n')),{
      title:'Nie wszystkie assety można usunąć',
      context:'Library',
      message:'Usunięto '+deleted+'. Zablokowano '+blocked.length+'.',
      action:'Część assetów jest używana albo nie spełnia warunków bezpiecznego kasowania.',
      hint:'Odłącz używane materiały od workflow. Z dysku można usuwać tylko assety wygenerowane w kontrolowanym katalogu Content OS / ComfyUI.'
    });
  }
}

function closeAssetDetail(){
  // The canonical close path signals view effects without replacing global functions.
  window.dispatchEvent(new Event('contentos:library-detail-close'));
  activeLibraryAssetId=null;
  renderAssets();
  const root=$('#libraryDetailPane');
  if(root)root.innerHTML='<div class="library-detail-empty"><span>◫</span><strong>Szczegóły zasobu</strong><p>Wybierz materiał, aby zobaczyć podgląd, opis AI, tagi i źródło.</p></div>';
}
window.openAssetDetail=openAssetDetail;window.closeAssetDetail=closeAssetDetail;
window.toggleLibrarySelection=toggleLibrarySelection;
function syncLibraryBrowseFilters(debounce=false){
  window.dispatchEvent(new CustomEvent('contentos:library-filters-changed',{detail:{debounce}}));
}
document.addEventListener('click',e=>{
  const tab=e.target.closest?.('#libraryTabs button');
  if(tab){
    libraryFilter=tab.dataset.filter||'all';
    $$('[data-library-shortcut]').forEach(x=>x.classList.remove('active'));
    $$('#libraryTabs button').forEach(x=>x.classList.toggle('active',x===tab));
    renderAssets();
    syncLibraryBrowseFilters();
  }
  const shortcut=e.target.closest?.('[data-library-shortcut]');
  if(shortcut){
    const next=shortcut.dataset.libraryShortcut||'all';
    if(next==='picks'){
      Promise.resolve(window.ContentOSOperator?.choosePickContext?.(libraryPickRubric)).then(selected=>{
        if(!selected)return;
        libraryPickRubric=selected;
        localStorage.setItem('contentos.library.pickRubric',libraryPickRubric);
        libraryFilter='picks';
        $$('[data-library-shortcut]').forEach(x=>x.classList.toggle('active',x===shortcut));
        document.documentElement.dataset.libraryPickRubric=libraryPickRubric;
        shortcut.querySelector('span').textContent='☆ Picks · '+({GENERAL_PHOTO:'ogólne',SOCIAL_COVER:'social',AD_CREATIVE:'reklamy'}[libraryPickRubric]||libraryPickRubric);
        $$('#libraryTabs button').forEach(x=>x.classList.remove('active'));
        renderAssets();
        // Defer the paginated query until the asynchronous rubric decision is made.
        syncLibraryBrowseFilters();
      });
      return;
    }
    libraryFilter=next;
    $$('#libraryTabs button').forEach(x=>x.classList.toggle('active',x.dataset.filter===libraryFilter));
    renderAssets();
    syncLibraryBrowseFilters();
  }
});
document.addEventListener('DOMContentLoaded',()=>{
  $('#librarySearchInput')?.addEventListener('input',e=>{librarySearch=String(e.target.value||'').trim().toLowerCase();renderAssets();syncLibraryBrowseFilters(true);});
  $('#librarySort')?.addEventListener('change',e=>{librarySort=e.target.value||'newest';renderAssets();syncLibraryBrowseFilters();});
  const visualButton=$('#libraryGridView'),denseButton=$('#libraryListView');
  visualButton?.classList.toggle('active',libraryViewMode==='grid');denseButton?.classList.toggle('active',libraryViewMode==='dense');
  visualButton?.addEventListener('click',()=>{libraryViewMode='grid';localStorage.setItem('contentos.library.viewMode','grid');visualButton.classList.add('active');denseButton?.classList.remove('active');renderAssets();});
  denseButton?.addEventListener('click',()=>{libraryViewMode='dense';localStorage.setItem('contentos.library.viewMode','dense');denseButton.classList.add('active');visualButton?.classList.remove('active');renderAssets();});
  const density=$('#libraryDensity');
  if(density){
    density.value=String(libraryGridColumns);
    applyLibraryDensity();
    density.addEventListener('input',e=>{
      libraryGridColumns=Math.min(6,Math.max(2,Number(e.target.value||2)));
      localStorage.setItem('contentos.library.gridColumns',String(libraryGridColumns));
      if(libraryViewMode!=='grid'){
        libraryViewMode='grid';
        localStorage.setItem('contentos.library.viewMode','grid');
        $('#libraryGridView')?.classList.add('active');
        $('#libraryListView')?.classList.remove('active');
      }
      renderAssets();
    });
  }
  $('#libraryFiltersBtn')?.addEventListener('click',()=>{
    const panel=$('#libraryFilterPanel');if(!panel)return;
    panel.hidden=!panel.hidden;
    $('#libraryFiltersBtn')?.setAttribute('aria-expanded',String(!panel.hidden));
  });
  $('#libraryMediaFilter')?.addEventListener('change',e=>{libraryMediaFilter=e.target.value||'all';renderAssets();syncLibraryBrowseFilters();});
  $('#libraryAnalysisFilter')?.addEventListener('change',e=>{libraryAnalysisFilter=e.target.value||'all';renderAssets();syncLibraryBrowseFilters();});
  $('#libraryUsageFilter')?.addEventListener('change',e=>{libraryUsageFilter=e.target.value||'all';renderAssets();});
  $('#libraryQualityFilter')?.addEventListener('change',e=>{libraryQualityFilter=e.target.value||'all';renderAssets();});
  $('#libraryDeleteSelected')?.addEventListener('click',()=>deleteSelectedLibraryAssets(false));
  $('#libraryDeleteGeneratedFiles')?.addEventListener('click',()=>deleteSelectedLibraryAssets(true));
  $('#libraryClearFilters')?.addEventListener('click',()=>{
    libraryMediaFilter='all';libraryAnalysisFilter='all';libraryUsageFilter='all';libraryQualityFilter='all';
    for(const id of ['libraryMediaFilter','libraryAnalysisFilter','libraryUsageFilter','libraryQualityFilter']){const el=$('#'+id);if(el)el.value='all';}
    renderAssets();
    syncLibraryBrowseFilters();
  });
});

function renderShellStatus(){
  const label=$('#sidebarSystemLabel'),detail=$('#sidebarSystemDetail'); if(!label||!detail)return;
  const active=(state.sessions||[]).find(s=>['NEW','QUEUED','RUNNING','STRATEGY_READY','PLANNED'].includes(String(s.status||'')));
  if(active){label.textContent='System pracuje';detail.textContent='Produkcja treści w toku';return;}
  const pendingDecisions=state.reviewRemaining||0;
  if(pendingDecisions){label.textContent='Czeka na Ciebie';detail.textContent=pendingDecisions+' propozycji do decyzji';return;}
  label.textContent='System online';detail.textContent=state.assets.length?state.assets.length+' materiałów w bibliotece':'Brak podpiętych mediów';
}
async function setStatus(id,status){
  await api(`/api/posts/${id}/status`,{method:'PATCH',body:JSON.stringify({status})}); toast(status==='APPROVED'?'Zatwierdzone':'Status zmieniony'); await refresh();
}

async function buildCalendarNow(){
  const btn=$('#buildCalendarBtn');if(!btn)return;
  btn.disabled=true;const previous=btn.textContent;btn.textContent='Sprawdzam…';
  try{
    const status=await api('/api/autonomy/status?profile_id='+encodeURIComponent(state.profileId));
    const target=status.target||{};
    if(!status.global_enabled||!target.profile_autonomy_enabled||!target.eligible){
      const reasons=(target.reasons||[]);
      const summary=reasons.length?reasons.join('\n'):'Profil nie jest gotowy do autonomicznego cyklu.';
      showError(new Error(summary),{
        title:'Autonomia nie może uruchomić cyklu',
        context:'Review / Uzupełnij kalendarz',
        message:summary,
        action:'Content OS sprawdził globalny worker i politykę aktualnego profilu. Co najmniej jeden warunek nie jest spełniony.',
        hint:'Otwórz System → Polityka profilu i Gotowość systemu. Szczegóły poniżej pokazują dokładnie, który poziom blokuje autonomię.',
        technical:'Globalny worker: '+(status.global_enabled?'ON':'OFF')+
          '\nAutonomia profilu: '+(target.profile_autonomy_enabled?'ON':'OFF')+
          '\nProfil eligible: '+(target.eligible?'TAK':'NIE')+
          '\nPowody: '+summary
      });
      return;
    }
    if(target.active){
      toast('Ten profil ma już aktywny cykl.');
      return;
    }
    const minimum=status.profiles?.minimum_days||21;
    if((target.coverage_days||0)>=minimum){
      toast('Kalendarz ma już wystarczające pokrycie.');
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
      else showError(new Error('Autonomia nie utworzyła nowego cyklu mimo gotowego profilu.'),{
        title:'Cykl nie został utworzony',
        context:'Review / Uzupełnij kalendarz',
        action:'Warunki wejściowe przeszły, ale replenish nie utworzył sesji.',
        hint:'Otwórz System → Diagnostyka. Nie klikaj wielokrotnie, dopóki nie sprawdzimy stanu kolejki.'
      });
    }
    await loadSessions();
    await refresh();
  }catch(e){showError(e,{title:'Nie udało się uruchomić cyklu Content OS',context:'Core workflow'});}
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
  catch(e){showError(e,{title:'Nie udało się przeskanować folderu',context:'Library'}); console.error(e)} finally{$('#scanBtn').disabled=false;$('#scanBtn').textContent='Skanuj folder';}
}
function esc(s=''){return String(s).replace(/[&<>'"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[c]));}
window.setStatus=setStatus;window.applyTheme=applyTheme;
window.addEventListener('focus',()=>{
  if(document.getElementById('calendarView')?.classList.contains('active'))reconcileMetaCalendar();
});
init().catch(e=>{console.error(e);showError(e,{title:'Content OS nie uruchomił interfejsu',context:'Startup dashboardu',action:'Aplikacja nie mogła załadować wymaganych danych startowych.',hint:'Sprawdź uruchomione usługi i szczegóły techniczne poniżej. Po naprawie odśwież stronę.'});});



async function loadComfyEngine(){
  if(!state.profileId)return;
  try{
    const [data,options]=await Promise.all([
      api('/api/profiles/'+encodeURIComponent(state.profileId)+'/comfy/templates'),
      api('/api/profiles/'+encodeURIComponent(state.profileId)+'/comfy/options').catch(()=>({}))
    ]);
    state.comfyTemplates=data.templates||[];
    state.comfyOptions=options||{};
    renderComfyEngine();
  }catch(e){
    console.error(e);
    state.comfyTemplates=[];
    renderComfyEngine();
  }
}

function renderComfyEngine(){
  const select=$('#comfyTemplateSelect');
  if(select){
    const current=select.value;
    select.innerHTML=state.comfyTemplates.length
      ? state.comfyTemplates.map(t=>'<option value="'+esc(t.id)+'">'+esc(t.name)+(t.valid===false?' · BŁĄD':'')+'</option>').join('')
      : '<option value="">Brak workflowów w workflows/comfyui</option>';
    if(current&&state.comfyTemplates.some(t=>t.id===current))select.value=current;
  }
  const selectedTemplate=state.comfyTemplates.find(t=>t.id===select?.value)||state.comfyTemplates[0]||{};
  const defaults=selectedTemplate.defaults||{};
  const modelSelect=$('#comfyModelSelect');
  if(modelSelect){
    const models=state.comfyOptions.unet_models||[];
    const current=modelSelect.value||defaults.UNET_MODEL||'';
    modelSelect.innerHTML=models.length
      ? models.map(name=>'<option value="'+esc(name)+'">'+esc(name)+'</option>').join('')
      : '<option value="'+esc(defaults.UNET_MODEL||'')+'">'+esc(defaults.UNET_MODEL||'Domyślny z workflow')+'</option>';
    if(current&&[...modelSelect.options].some(o=>o.value===current))modelSelect.value=current;
  }
  const sampler=$('#comfySampler');
  if(sampler){
    const values=state.comfyOptions.samplers||[];
    const current=sampler.value||defaults.SAMPLER||'res_multistep';
    if(values.length)sampler.innerHTML=values.map(x=>'<option value="'+esc(x)+'">'+esc(x)+'</option>').join('');
    if([...sampler.options].some(o=>o.value===current))sampler.value=current;
  }
  const scheduler=$('#comfyScheduler');
  if(scheduler){
    const values=state.comfyOptions.schedulers||[];
    const current=scheduler.value||defaults.SCHEDULER||'simple';
    if(values.length)scheduler.innerHTML=values.map(x=>'<option value="'+esc(x)+'">'+esc(x)+'</option>').join('');
    if([...scheduler.options].some(o=>o.value===current))scheduler.value=current;
  }
  const integration=(state.integrations||[]).find(x=>x.key==='comfyui');
  const status=$('#comfyEngineStatus');
  if(status){
    const connected=state.comfyStatus?.connected??integration?.connected;
    const configured=integration?.configured;
    status.textContent=connected?'Online':configured?'Skonfigurowane':'Brak konfiguracji';
    status.className='integration-state '+(connected?'ok':configured?'ready':'');
  }
  const job=$('#comfyJobStatus');
  if(job&&state.comfyPrompt){
    const outputs=(state.comfyPrompt.outputs||[]).length;
    const assets=(state.comfyPrompt.registered_assets||[]).length;
    const rawStatus=state.comfyPrompt.status||'queued';
    const statusLabel=rawStatus==='queued'?'w kolejce':
      rawStatus==='pending'?'generowanie…':
      rawStatus==='completed'?'gotowe':
      rawStatus==='completed_no_outputs'?'zakończone bez outputu':rawStatus;
    job.textContent='Prompt '+state.comfyPrompt.prompt_id+' · '+statusLabel+
      (outputs?' · '+outputs+' outputów':'')+(assets?' · '+assets+' assetów w Library':'');
  }
  const preview=$('#comfyPreview');
  if(preview&&!(state.comfyPreviewUrls||[]).length){
    preview.hidden=true;
    preview.innerHTML='';
  }
  const hasOutputs=(state.comfyPrompt?.outputs||[]).length>0;
  if($('#comfyCollectBtn'))$('#comfyCollectBtn').disabled=!hasOutputs;
}

async function testComfyEngine(){
  const btn=$('#comfyTestBtn');if(btn)btn.disabled=true;
  try{
    state.comfyStatus=await api('/api/profiles/'+encodeURIComponent(state.profileId)+'/comfy/status');
    renderComfyEngine();
    toast(state.comfyStatus.connected?'ComfyUI działa':'ComfyUI offline: '+(state.comfyStatus.detail||'brak połączenia'));
  }catch(e){showError(e,{title:'Nie udało się połączyć z ComfyUI',context:'ComfyUI'});}
  finally{if(btn)btn.disabled=false;}
}

function applyComfySizePreset(){
  const value=$('#comfySizePreset')?.value||'custom';
  if(value==='custom')return;
  const [width,height]=value.split('x').map(Number);
  if($('#comfyWidth'))$('#comfyWidth').value=String(width);
  if($('#comfyHeight'))$('#comfyHeight').value=String(height);
}

function clearComfyPreviewUrls(){
  for(const url of (state.comfyPreviewUrls||[])) URL.revokeObjectURL(url);
  state.comfyPreviewUrls=[];
  const root=$('#comfyPreview');
  if(root){root.hidden=true;root.innerHTML='';}
}

async function generateComfyAsset(){
  const template=$('#comfyTemplateSelect')?.value||'';
  const positive=$('#comfyPositivePrompt')?.value.trim()||'';
  if(!template){toast('Najpierw dodaj workflow API do workflows/comfyui');return;}
  if(!positive){toast('Opisz pomysł na obraz');return;}
  const body={user_brief:positive,format:'post'};
  const btn=$('#comfyGenerateBtn');if(btn){btn.disabled=true;btn.textContent='Wysyłam do ComfyUI…';}
  try{
    clearComfyPreviewUrls();
    state.comfyPrompt=await api('/api/profiles/'+encodeURIComponent(state.profileId)+'/comfy/generate',{method:'POST',body:JSON.stringify(body)});
    // Manual generations are independent by default; preserve the submitted
    // job in state for preview/collection, not its prompts in the next form.
    if($('#comfyPositivePrompt'))$('#comfyPositivePrompt').value='';
    if($('#comfyNegativePrompt'))$('#comfyNegativePrompt').value='';
    if($('#comfySeed'))$('#comfySeed').value='';
    renderComfyEngine();
    startComfyPolling();
    toast('Job wysłany do ComfyUI');
  }catch(e){showError(e,{title:'Generowanie nie wystartowało',context:'ComfyUI'});}
  finally{if(btn){btn.disabled=false;btn.textContent='Generuj w ComfyUI';}}
}

async function loadComfyPreview(){
  const root=$('#comfyPreview');
  const id=state.comfyPrompt?.prompt_id;
  const outputs=state.comfyPrompt?.outputs||[];
  if(!root||!id||!outputs.length){
    clearComfyPreviewUrls();
    return;
  }
  clearComfyPreviewUrls();
  const workspaceHeaders=state.workspaceId?{'X-Workspace-ID':state.workspaceId}:{};
  const items=await Promise.all(outputs.map(async (info,index)=>{
    const res=await fetch('/api/profiles/'+encodeURIComponent(state.profileId)+'/comfy/prompts/'+encodeURIComponent(id)+'/outputs/'+index,{headers:workspaceHeaders});
    if(!res.ok) throw new Error(await res.text());
    const blob=await res.blob();
    const url=URL.createObjectURL(blob);
    state.comfyPreviewUrls.push(url);
    return {url,kind:String(info.kind||'images'),index};
  }));
  root.innerHTML='';
  const grid=document.createElement('div');
  grid.className='comfy-preview-grid';
  for(const item of items){
    const frame=document.createElement('figure');
    frame.className='comfy-preview-item';
    const media=item.kind==='videos'?document.createElement('video'):document.createElement('img');
    media.className='comfy-preview-media';
    media.src=item.url;
    if(item.kind==='videos')media.controls=true;
    else media.alt='Wariant '+(item.index+1)+' z ComfyUI';
    const caption=document.createElement('figcaption');
    caption.textContent='Wariant '+(item.index+1);
    frame.append(media,caption);
    grid.appendChild(frame);
  }
  root.appendChild(grid);
  root.hidden=false;
}

function stopComfyPolling(){
  if(comfyPollTimer){
    clearTimeout(comfyPollTimer);
    comfyPollTimer=null;
  }
}

function startComfyPolling(){
  stopComfyPolling();
  if(!state.comfyPrompt?.prompt_id)return;
  comfyPollTimer=setTimeout(()=>pollComfyPrompt(),1000);
}

async function pollComfyPrompt(){
  comfyPollTimer=null;
  const id=state.comfyPrompt?.prompt_id;
  if(!id)return;
  try{
    state.comfyPrompt=await api('/api/profiles/'+encodeURIComponent(state.profileId)+'/comfy/prompts/'+encodeURIComponent(id));
    renderComfyEngine();
    const outputs=state.comfyPrompt.outputs||[];
    const status=String(state.comfyPrompt.status||'pending').toLowerCase();
    if(outputs.length){
      await loadComfyPreview();
      if($('#comfyAutoCollect')?.checked){
        try{await collectComfyPrompt(true);}catch(_){}
      }else{
        toast('Generowanie zakończone');
      }
      return;
    }
    if(status==='completed_no_outputs'||status.includes('error')||status.includes('fail')){
      toast('ComfyUI zakończyło job bez poprawnego outputu');
      return;
    }
  }catch(e){
    showError(e,{title:'Nie udało się sprawdzić zadania ComfyUI',context:'ComfyUI'});
    return;
  }
  comfyPollTimer=setTimeout(()=>pollComfyPrompt(),2500);
}

async function checkComfyPrompt(){
  const id=state.comfyPrompt?.prompt_id;if(!id)return;
  try{
    state.comfyPrompt=await api('/api/profiles/'+encodeURIComponent(state.profileId)+'/comfy/prompts/'+encodeURIComponent(id));
    renderComfyEngine();
    if((state.comfyPrompt.outputs||[]).length) await loadComfyPreview();
    toast(state.comfyPrompt.status==='completed'?'Generowanie zakończone':'Status: '+state.comfyPrompt.status);
  }catch(e){showError(e,{title:'Nie udało się sprawdzić zadania',context:'ComfyUI'});}
}

async function collectComfyPrompt(silent=false){
  const id=state.comfyPrompt?.prompt_id;if(!id)return;
  const template=$('#comfyTemplateSelect')?.value||'';
  const btn=$('#comfyCollectBtn');if(btn)btn.disabled=true;
  try{
    state.comfyPrompt=await api('/api/profiles/'+encodeURIComponent(state.profileId)+'/comfy/prompts/'+encodeURIComponent(id)+'/collect',{
      method:'POST',body:JSON.stringify({template_id:template})
    });
    renderComfyEngine();
    if((state.comfyPrompt.registered_assets||[]).length){
      if(!silent)toast('Asset dodany do Library');
      await refresh();
    }else if(!silent)toast('ComfyUI jeszcze nie zwróciło outputu');
  }catch(e){if(!silent)toast(e.message||'Nie udało się zebrać outputu');else throw e;}
  finally{if(btn)btn.disabled=false;}
}

async function loadIntegrations(){
  try{
    [state.integrations,state.providerConnections,state.readiness,state.health,state.publicationUnknown]=await Promise.all([
      api('/api/integrations'),
      api('/api/provider-connections?profile_id='+encodeURIComponent(state.profileId)),
      api('/api/readiness'),api('/api/system/health'),
      api('/api/publication/unknown?profile_id='+encodeURIComponent(state.profileId))
    ]);
    renderIntegrations();renderProviderConnections();renderReadiness();renderSystemHealth();renderSystemOverview();renderPublicationExceptions();renderShellStatus();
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
    ['Runtime autonomii',runtime.autonomy_enabled?'ON':'OFF',runtime.autonomy_enabled?'ok':''],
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
      '<article><span>Runtime autonomii</span><strong>'+(runtime.autonomy_enabled?'ON':'OFF')+'</strong><small>'+((state.policy?.autonomy_enabled&&!runtime.autonomy_enabled)?'Profil ma autonomię ON, ale globalny runtime jest OFF':'Stan globalny')+'</small></article>'+
      '<article><span>Scheduler</span><strong>'+(runtime.scheduler_enabled?'ON':'OFF')+'</strong></article>'+
      '<article><span>Sesje</span><strong>'+active+'</strong></article>'+
      '<article><span>Problemy</span><strong>'+errors+'</strong></article>'+
    '</div>';
}
function renderIntegrations(){
  const root=$('#integrationsGrid'); if(!root) return;
  root.innerHTML=state.integrations.map(i=>{
    const fb=(state.providerConnections||[]).find(row=>row.provider==='facebook'&&row.status==='connected'&&row.metadata?.selected_resource_id);
    const isMeta=i.key==='meta';
    const displayStatus=isMeta&&fb&&!i.connected
      ? {...i,configured:true,detail:i.detail&&i.detail!=='Uzupełnij token i ID konta/strony'&&i.detail!=='Brak META_ACCESS_TOKEN'
          ? i.detail
          : 'Wybrano stronę '+(fb.metadata.selected_resource_label||fb.external_account_label||'Facebook')+' · kliknij Testuj połączenie, aby zweryfikować dostęp.'}
      : i;
    const cls=displayStatus.connected?'ok':displayStatus.configured?'ready':'';
    const label=displayStatus.connected?'Połączone':displayStatus.configured?'Skonfigurowane':'Brak konfiguracji';
    const auth=i.key==='google_drive'&&i.configured&&!i.connected?`<button class="button secondary" onclick="authorizeDrive()">Autoryzuj</button>`:'';
    return `<article class="integration-card" id="integration-${esc(i.key)}"><div class="integration-head"><h3>${esc(i.name)}</h3><span class="integration-state ${cls}">${label}</span></div><div class="integration-detail">${esc(displayStatus.detail||'')}</div><div class="integration-capabilities">${(i.capabilities||[]).map(c=>`<span class="pill">${esc(c)}</span>`).join('')}</div><div class="integration-actions"><button class="button secondary" onclick="testIntegration('${esc(i.key)}')">Testuj połączenie</button>${auth}</div></article>`;
  }).join('');
}
let selectedProviderConnectionId=null;
const providerStatusLabels={connected:'Połączone',disconnected:'Rozłączone',connecting:'Łączenie',error:'Błąd',reauth_required:'Wymaga ponownego połączenia',degraded:'Ograniczone',expired:'Wygasło'};
const providerCapabilityLabels={analytics:'Analizy',publish:'Publikowanie',ads_read:'Odczyt reklam',ads_write:'Zarządzanie reklamami'};
const providerDisplayLabels={facebook:'Facebook',instagram:'Instagram',meta:'Meta',fake:'Demo provider'};

function providerStatusClass(status){
  if(status==='connected')return 'ok';
  if(['connecting'].includes(status))return 'ready';
  if(['error','reauth_required','degraded','expired'].includes(status))return 'attention';
  return '';
}
function providerAccountLabel(row){
  return row.metadata?.selected_resource_label||row.external_account_label||'Nie wybrano konta';
}
function renderProviderConnections(){
  const root=$('#providerConnectionsGrid');if(!root)return;
  const rows=state.providerConnections||[];
  if(!rows.length){
    root.innerHTML='<div class="integration-hub-empty"><strong>Brak połączonych kont</strong><p>Dodaj konto, aby Content OS mógł czytać dane lub publikować zgodnie z wybranymi uprawnieniami.</p><button class="button primary" type="button" onclick="window.openOnboarding?.({profileId:window.contentOS.state.profileId})">Dodaj integrację</button></div>';
    renderIntegrationDetail();
    return;
  }
  root.innerHTML=rows.map(row=>{
    const status=providerStatusLabels[row.status]||row.status;
    const provider=providerDisplayLabels[row.provider]||row.provider;
    const capabilities=(row.capabilities||[]).map(cap=>'<span>'+esc(providerCapabilityLabels[cap]||cap)+'</span>').join('');
    const error=row.last_error?'<p class="integration-hub-error">'+esc(row.last_error)+'</p>':'';
    return '<article class="integration-hub-card '+providerStatusClass(row.status)+'">'+
      '<button type="button" class="integration-hub-open" onclick="openIntegrationDetail('+row.id+')">'+
        '<span class="integration-provider-mark" aria-hidden="true">'+esc(provider.slice(0,1).toUpperCase())+'</span>'+
        '<span class="integration-hub-copy"><span class="eyebrow">'+esc(provider)+'</span><strong>'+esc(providerAccountLabel(row))+'</strong><small>'+esc(row.connection_type||'social')+'</small>'+error+'</span>'+
        '<span class="integration-hub-side"><span class="integration-state '+providerStatusClass(row.status)+'">'+esc(status)+'</span><span class="integration-card-arrow">→</span></span>'+
      '</button>'+
      '<div class="integration-hub-capabilities">'+(capabilities||'<span>Brak aktywnych możliwości</span>')+'</div>'+
    '</article>';
  }).join('');
  renderIntegrationDetail();
}
function renderIntegrationDetail(){
  const page=$('#integrationDetail'),hub=$('#integrationsHub'),root=$('#integrationDetailContent');
  if(!page||!hub||!root)return;
  const row=(state.providerConnections||[]).find(item=>Number(item.id)===Number(selectedProviderConnectionId));
  if(!row){
    selectedProviderConnectionId=null;
    page.hidden=true;hub.hidden=false;root.innerHTML='';
    return;
  }
  hub.hidden=true;page.hidden=false;
  const provider=providerDisplayLabels[row.provider]||row.provider;
  const status=providerStatusLabels[row.status]||row.status;
  const capabilities=(row.capabilities||[]).map(cap=>'<span class="integration-detail-capability">'+esc(providerCapabilityLabels[cap]||cap)+'</span>').join('');
  const resource=row.metadata?.selected_resource_label||row.external_account_label||'Nie wybrano';
  const connected=row.connected_at?fmtDate(row.connected_at):'—';
  const verified=row.last_verified_at?fmtDate(row.last_verified_at):'—';
  const expires=(row.expires_at||row.token_expires_at)?fmtDate(row.expires_at||row.token_expires_at):'—';
  const recovery=['error','reauth_required','degraded','expired','disconnected'].includes(row.status);
  const reconnectLabel=recovery?'Połącz ponownie':'Odśwież autoryzację';
  root.innerHTML='<div class="integration-detail-head"><div><span class="eyebrow">'+esc(provider)+'</span><h2 id="integrationDetailTitle">'+esc(resource)+'</h2><p>Połączenie aktywnego profilu z '+esc(provider)+'.</p></div><span class="integration-state '+providerStatusClass(row.status)+'">'+esc(status)+'</span></div>'+
    (row.last_error?'<div class="integration-detail-alert"><strong>Wymaga uwagi</strong><p>'+esc(row.last_error)+'</p></div>':'')+
    '<div class="integration-detail-grid">'+
      '<article><span>Konto / zasób</span><strong>'+esc(resource)+'</strong><small>'+esc(row.connection_type||'social')+'</small></article>'+
      '<article><span>Połączono</span><strong>'+esc(connected)+'</strong><small>ostatnia weryfikacja: '+esc(verified)+'</small></article>'+
      '<article><span>Ważność dostępu</span><strong>'+esc(expires)+'</strong><small>'+(row.refresh_supported?'odświeżanie wspierane':'odświeżanie zależne od providera')+'</small></article>'+
    '</div>'+
    '<section class="integration-detail-section"><div><span class="eyebrow">CAPABILITIES</span><h3>Dostępne funkcje</h3></div><div class="integration-detail-capabilities">'+(capabilities||'<span class="integration-detail-capability muted">Brak aktywnych funkcji</span>')+'</div></section>'+
    '<section class="integration-detail-actions"><div><h3>Zarządzanie połączeniem</h3><p>Zmiana konta lub ponowne logowanie nie omija zasad Review ani publishing safety.</p></div><div class="integration-detail-action-buttons">'+
      '<button class="button secondary" type="button" onclick="window.openOnboarding?.({profileId:window.contentOS.state.profileId})">Zmień konto / zakres</button>'+
      '<button class="button secondary" type="button" onclick="reconnectIntegration('+row.id+')">'+esc(reconnectLabel)+'</button>'+
    '</div></section>'+
    '<section class="integration-danger-zone"><div><h3>Odłącz konto</h3><p>Usuwa zapisane uprawnienia i secret reference dla tego połączenia. Nie usuwa treści z Content OS.</p></div><button class="button danger" type="button" onclick="disconnectIntegration('+row.id+')">Odłącz</button></section>'+
    '<details class="integration-developer developer-only"><summary>Developer details</summary><dl><div><dt>Provider</dt><dd>'+esc(row.provider)+'</dd></div><div><dt>Connection ID</dt><dd>'+row.id+'</dd></div><div><dt>External account ID</dt><dd>'+esc(row.external_account_id||'—')+'</dd></div><div><dt>Health</dt><dd>'+esc(row.health||'unknown')+'</dd></div><div><dt>Scopes</dt><dd>'+esc((row.granted_scopes||[]).join(', ')||'—')+'</dd></div></dl></details>';
}
window.openIntegrationDetail=function(id){selectedProviderConnectionId=Number(id);renderIntegrationDetail();};
window.closeIntegrationDetail=function(){selectedProviderConnectionId=null;renderIntegrationDetail();};
async function reconnectIntegration(id){
  const row=(state.providerConnections||[]).find(item=>Number(item.id)===Number(id));if(!row)return;
  try{
    const started=await api('/api/provider-connections/'+id+'/reconnect',{method:'POST',body:JSON.stringify({capabilities:row.capabilities||['analytics']})});
    if(/^https?:\/\//.test(started.authorization_url)){window.location.href=started.authorization_url;return;}
    await api(started.authorization_url);
    await loadIntegrations();selectedProviderConnectionId=id;renderIntegrationDetail();toast('Połączenie odświeżone');
  }catch(error){showError(error,{title:'Nie udało się ponownie połączyć konta',context:'Integrations'});}
}
async function disconnectIntegration(id){
  const row=(state.providerConnections||[]).find(item=>Number(item.id)===Number(id));if(!row)return;
  if(!confirm('Odłączyć konto „'+providerAccountLabel(row)+'”? Publikowanie i odczyt dla tego połączenia zostaną wyłączone.'))return;
  try{
    await api('/api/provider-connections/'+id+'/disconnect',{method:'POST'});
    await loadIntegrations();selectedProviderConnectionId=id;renderIntegrationDetail();toast('Konto odłączone');
  }catch(error){showError(error,{title:'Nie udało się odłączyć konta',context:'Integrations'});}
}
window.reconnectIntegration=reconnectIntegration;
window.disconnectIntegration=disconnectIntegration;
async function testIntegration(key){
  const card=$(`#integration-${key}`); card?.classList.add('loading');
  try{
    const url=key==='meta'
      ? '/api/integrations/meta/test?profile_id='+encodeURIComponent(state.profileId)
      : '/api/integrations/'+encodeURIComponent(key)+'/test';
    const r=await api(url,{method:'POST'});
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
  if(!formats.length){showError(new Error('Wybierz co najmniej jeden format.'),{title:'Nie można zapisać polityki profilu',context:'System / Polityka profilu'});return;}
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
  }catch(e){showError(e,{title:'Nie udało się zapisać polityki profilu',context:'System / Polityka profilu'});}
}


window.contentOS={state,api,toast,switchView,refresh,loadChat,loadIntegrations,loadProfilePolicy};
