/* Workspace operational projection. No workflow state is synthesized in the browser. */
(()=>{
  const i18n=window.ContentOSI18n;
  i18n.register('pl',{
    "cc.heroEyebrow":"STUDIO KREATYWNE",
    "cc.heroHelp":"Od pomysłu do gotowych materiałów. Opisz, czego potrzebujesz, a resztę przygotuje Content OS.",
    "cc.safe":"Bez automatycznej publikacji",
    "cc.promptTip":"Opisz cel, odbiorców i styl treści.",
    "cc.quickStart":"Szybki start",
    "cc.quickPosts":"Seria postów",
    "cc.quickProduct":"Post produktowy",
    "cc.quickVideo":"Scenariusz wideo",
    "cc.briefPlaceholder":"Opisz, co chcesz stworzyć…",
    "cc.example.posts":"Przygotuj serię pięciu postów na najbliższy tydzień. Zachowaj ton marki i skieruj propozycje do Review.",
    "cc.example.product":"Przygotuj post produktowy pokazujący korzyści i zastosowanie nowego produktu. Zaproponuj angażujący opis.",
    "cc.example.video":"Przygotuj brief do 45-sekundowego pionowego wideo z mocnym początkiem, planem scen i zakończeniem.",
    'cc.scope':'Praca całego workspace. Wybór profilu w nagłówku nie filtruje zleceń.',
    'cc.refresh':'Odśwież','cc.newRun':'Co chcesz stworzyć?','cc.brief':'Opisz cel i kontekst',
    'cc.profiles':'Dla jakich profili?','cc.count':'Liczba materiałów','cc.horizon':'Horyzont w dniach (1–90)',
    'cc.output':'Format','cc.start':'Data początkowa (opcjonalna)',
    'cc.boundary':'Liczba dotyczy wszystkich profili łącznie. Gotowe kandydatury trafią do Review; skrypty i briefy do Produkcji. Zlecenie nie zatwierdza ani nie publikuje treści.',
    'cc.create':'Przygotuj','cc.newRequest':'Nowe zlecenie','cc.intent':'Twój pomysł','cc.planningOptions':'Termin i horyzont','cc.attention':'Wymaga uwagi','cc.runs':'Aktywne i ostatnie zlecenia',
    'cc.workspace':'Obszar roboczy','cc.continuation':'Dalsza praca','cc.next':'Gotowe do kolejnego kroku','cc.operational':'Kontekst operacyjny','cc.advanced':'Zaawansowane i diagnostyka','cc.stage':'Bieżący etap','cc.prepared':'Przygotowane','cc.reviewReady':'Gotowe do Review','cc.gapsLabel':'Luki','cc.runContext':'Profile, terminy i przydział',
    'cc.production':'Produkcja','cc.calendar':'Kalendarz · następne 14 dni','cc.autonomy':'Autonomia','cc.system':'System i połączenia',
    'cc.research':'Ostatnie sygnały · 30 dni','cc.learnings':'Utrwalone wnioski','cc.noLearnings':'Brak jeszcze utrwalonych, zweryfikowanych wniosków. Dane wynikowe i feedback nie są automatycznie rekomendacją.',
    'cc.loading':'Ładowanie danych workspace…','cc.error':'Nie udało się odświeżyć. Widoczne dane mogą być nieaktualne. Spróbuj ponownie.',
    'cc.emptyRuns':'Brak Content Runs. Opisz pierwsze zlecenie powyżej.','cc.noAttention':'Brak otwartych blokad w pokazanym zakresie.',
    'cc.noProduction':'Brak aktywnej produkcji.','cc.noResearch':'Brak zapisanych sygnałów z ostatnich 30 dni.',
    'cc.noProfiles':'Brak aktywnych profili. Dodaj profil w Systemie.','cc.viewOnly':'Tylko odczyt — ta rola nie może tworzyć ani sterować zleceniami.',
    'cc.open':'Otwórz','cc.diagnostics':'Diagnostyka','cc.pause':'Wstrzymaj','cc.resume':'Wznów','cc.cancel':'Anuluj',
    'cc.running':'Sterowanie dostępne po zakończeniu synchronicznego etapu.',
    'cc.progress':'{produced} przygotowanych · {ready} do Review / {total} zamówionych łącznie',
    'cc.gaps':'Luki: {count}','cc.allocation':'{profile}: przydział {allocated}, gotowe {produced}, luki {gaps}',
    'cc.reuse':'Potencjalne użycie między profilami: {potential} · wykonane: {executed} (wyłącznie planowanie)',
    'cc.waiting':'{count} elementów czeka na decyzję','cc.productionTotal':'{count} materiałów w produkcji',
    'cc.coverage':'{profile}: {scheduled} zaplanowanych, {approved} zatwierdzonych z datą',
    'cc.noCoverage':'Brak zatwierdzonych materiałów z datą w tym horyzoncie.',
    'cc.on':'Włączona','cc.off':'Wyłączona','cc.publishing':'Publikowanie','cc.replenish':'Uzupełnianie może rozpocząć się przy następnym cyklu workera.',
    'cc.configOnly':'Konfiguracja, nie test połączenia ani jakości modelu.','cc.noProviders':'Brak skonfigurowanych połączeń dostawców.',
    'cc.updated':'Odczyt: {date}','cc.created':'Zapisano zlecenie #{id}. Ponowienie używa tego samego klucza. Aby zlecić identyczną pracę ponownie, wybierz „Nowe zlecenie”.',
    'cc.profileError':'Wybierz od 1 do 10 aktywnych profili.','cc.requestError':'Nie udało się zapisać zlecenia. Ponów z tym samym formularzem — klucz pozostanie bez zmian.',
    'cc.controlError':'Nie udało się zmienić stanu zlecenia.','cc.storageError':'Nie można zachować bezpiecznego klucza żądania w przeglądarce. Włącz pamięć lokalną przed utworzeniem zlecenia.',
    'cc.AUTONOMY_WAIT':'Uzupełnianie wstrzymane','cc.PLANNER_NOT_CONFIGURED':'Brak modelu planowania w konfiguracji','cc.confidence':'Pewność','cc.score':'Ocena','cc.RUN_GAP':'Brakujące wyniki zlecenia','cc.RUN_FAILED':'Etap zlecenia zakończył się błędem','cc.PRODUCTION_WAIT':'Produkcja wymaga działania','cc.PROVIDER_ATTENTION':'Połączenie wymaga uwagi','cc.PROFILE_REQUIRED':'Dodaj profil',
    'cc.GLOBAL_DISABLED':'Autonomia globalnie wyłączona','cc.PROFILE_INACTIVE':'Profil nieaktywny','cc.POLICY_DISABLED':'Autonomia profilu wyłączona','cc.OUTSIDE_WORKER_SCOPE':'Poza zakresem workera','cc.ACTIVE_CYCLE':'Trwa już cykl','cc.COOLDOWN':'Przerwa między cyklami','cc.PLANNED_HORIZON_SUFFICIENT':'Zaplanowany horyzont osiąga próg workera',
    'cc.SOCIAL_POST_CANDIDATE':'Kandydatura do Review','cc.SCRIPT':'Skrypt','cc.STORYBOARD':'Storyboard','cc.SHOT_LIST':'Lista ujęć','cc.PHOTO_BRIEF':'Brief zdjęciowy','cc.VIDEO_BRIEF':'Brief wideo','cc.VOICEOVER':'Tekst lektorski','cc.PRODUCTION_NOTES':'Notatki produkcyjne',
    'cc.planner_model':'Model planowania','cc.vision_model':'Model Vision','cc.embedding_model':'Embedding','cc.scheduler_enabled':'Scheduler','cc.comfy_workflow':'Stały workflow Comfy','cc.comfy_output':'Folder wyników Comfy',
    'cc.CALENDAR_CONTEXT_TRUNCATED':'Ograniczony zakres kontekstu kalendarza','cc.REUSE_EVIDENCE_TRUNCATED':'Ograniczony zakres dowodów ponownego użycia','cc.RELATIONSHIP_CHANGED':'Zmieniono zgodę między profilami','cc.COORDINATION_GAP':'Brak bezpiecznego terminu','cc.COORDINATION_ADJUSTED':'Proponowany termin dostosowano do kalendarza','cc.configured':'Skonfigurowano','cc.missing':'Brak konfiguracji','cc.limited':'Pokazano ograniczony zakres. Szczegóły w odpowiednim module.',
    'cc.single':'Jeden profil','cc.multi':'Wiele profili','cc.pending':'Operacja w toku…','cc.unknownPublication':'Niejednoznaczne publikacje do uzgodnienia: {count}'
  });
  i18n.register('en',{
    "cc.heroEyebrow":"CREATIVE STUDIO",
    "cc.heroHelp":"From an idea to ready-to-review content. Tell Content OS what you need.",
    "cc.safe":"Nothing is published automatically",
    "cc.promptTip":"Describe your goal, audience and desired style.",
    "cc.quickStart":"Quick start",
    "cc.quickPosts":"Post series",
    "cc.quickProduct":"Product post",
    "cc.quickVideo":"Video script",
    "cc.briefPlaceholder":"Describe what you want to create…",
    "cc.example.posts":"Prepare five social posts for next week. Keep the brand voice consistent and send proposals to Review.",
    "cc.example.product":"Prepare a product post showing practical benefits and use cases. Include an engaging caption suggestion.",
    "cc.example.video":"Prepare a brief for a 45-second vertical video with a strong hook, scene plan and closing.",
    'cc.scope':'Workspace-wide work. The header profile selector does not filter runs.','cc.refresh':'Refresh',
    'cc.newRun':'What would you like to create?','cc.brief':'Describe the goal and context','cc.profiles':'Target profiles',
    'cc.count':'Number of outputs','cc.horizon':'Horizon in days (1–90)','cc.output':'Format','cc.start':'Start date (optional)',
    'cc.boundary':'The count is shared across all profiles. Candidates go to Review; scripts and briefs go to Production. Creating a run does not approve or publish content.',
    'cc.create':'Prepare','cc.newRequest':'New request','cc.intent':'Your idea','cc.planningOptions':'Timing and horizon','cc.attention':'Needs attention','cc.runs':'Active and recent runs',
    'cc.workspace':'Working canvas','cc.continuation':'Continue work','cc.next':'Ready for the next step','cc.operational':'Operational context','cc.advanced':'Advanced and diagnostics','cc.stage':'Current stage','cc.prepared':'Produced','cc.reviewReady':'Review-ready','cc.gapsLabel':'Gaps','cc.runContext':'Profiles, timing and allocation',
    'cc.production':'Production','cc.calendar':'Calendar · next 14 days','cc.autonomy':'Autonomy','cc.system':'System and connections',
    'cc.research':'Recent signals · 30 days','cc.learnings':'Persisted learnings','cc.noLearnings':'No persisted validated learnings yet. Raw performance and feedback are not automatically recommendations.',
    'cc.loading':'Loading workspace data…','cc.error':'Refresh failed. Displayed data may be stale. Please retry.',
    'cc.emptyRuns':'No Content Runs. Describe your first request above.','cc.noAttention':'No open blockers in the displayed scope.',
    'cc.noProduction':'No active production.','cc.noResearch':'No stored signals from the last 30 days.','cc.noProfiles':'No active profiles. Add one in System.',
    'cc.viewOnly':'Read only — this role cannot create or control runs.','cc.open':'Open','cc.diagnostics':'Diagnostics',
    'cc.pause':'Pause','cc.resume':'Resume','cc.cancel':'Cancel','cc.running':'Controls become available after the synchronous stage finishes.',
    'cc.progress':'{produced} produced · {ready} Review-ready / {total} requested total','cc.gaps':'Gaps: {count}',
    'cc.allocation':'{profile}: allocated {allocated}, produced {produced}, gaps {gaps}',
    'cc.reuse':'Potential cross-profile reuse: {potential} · executed: {executed} (planning only)',
    'cc.waiting':'{count} items await a decision','cc.productionTotal':'{count} production artifacts',
    'cc.coverage':'{profile}: {scheduled} scheduled, {approved} approved with a date','cc.noCoverage':'No approved dated content in this horizon.',
    'cc.on':'Enabled','cc.off':'Disabled','cc.publishing':'Publishing','cc.replenish':'Replenishment may begin at the next worker cycle.',
    'cc.configOnly':'Configuration only, not a connection or model-quality test.','cc.noProviders':'No provider connections configured.',
    'cc.updated':'Read: {date}','cc.created':'Run #{id} saved. Retry uses the same key. Choose “New request” to intentionally repeat identical work.',
    'cc.profileError':'Select 1–10 active profiles.','cc.requestError':'Could not save the run. Retry with the same form to retain its request key.',
    'cc.controlError':'Could not change the run state.','cc.storageError':'Cannot persist a safe request key. Enable local storage before creating a run.',
    'cc.AUTONOMY_WAIT':'Replenishment paused','cc.PLANNER_NOT_CONFIGURED':'Planner model not configured','cc.confidence':'Confidence','cc.score':'Score','cc.RUN_GAP':'Missing run outputs','cc.RUN_FAILED':'Run stage failed','cc.PRODUCTION_WAIT':'Production needs action','cc.PROVIDER_ATTENTION':'Connection needs attention','cc.PROFILE_REQUIRED':'Add a profile',
    'cc.GLOBAL_DISABLED':'Global autonomy disabled','cc.PROFILE_INACTIVE':'Profile inactive','cc.POLICY_DISABLED':'Profile autonomy disabled','cc.OUTSIDE_WORKER_SCOPE':'Outside worker scope','cc.ACTIVE_CYCLE':'Existing active cycle','cc.COOLDOWN':'Cycle cooldown','cc.PLANNED_HORIZON_SUFFICIENT':'Planned horizon meets worker threshold',
    'cc.SOCIAL_POST_CANDIDATE':'Review candidate','cc.SCRIPT':'Script','cc.STORYBOARD':'Storyboard','cc.SHOT_LIST':'Shot list','cc.PHOTO_BRIEF':'Photo brief','cc.VIDEO_BRIEF':'Video brief','cc.VOICEOVER':'Voice-over text','cc.PRODUCTION_NOTES':'Production notes',
    'cc.planner_model':'Planner model','cc.vision_model':'Vision model','cc.embedding_model':'Embedding','cc.scheduler_enabled':'Scheduler','cc.comfy_workflow':'Fixed Comfy workflow','cc.comfy_output':'Comfy output folder','cc.CALENDAR_CONTEXT_TRUNCATED':'Calendar context limited','cc.REUSE_EVIDENCE_TRUNCATED':'Reuse evidence limited','cc.RELATIONSHIP_CHANGED':'Profile permission changed','cc.COORDINATION_GAP':'No safe calendar time','cc.COORDINATION_ADJUSTED':'Proposed timing adjusted for calendar','cc.configured':'Configured','cc.missing':'Not configured',
    'cc.limited':'A bounded selection is shown. Open the relevant module for details.','cc.single':'Single profile','cc.multi':'Multiple profiles','cc.pending':'Operation in progress…','cc.unknownPublication':'Ambiguous publications requiring reconciliation: {count}'
  });
  i18n.register('pl',{"cc.state.MEDIA_GAP": "Brak odpowiednich mediów", "cc.state.QUALITY_GAP": "Brak mediów spełniających QA", "cc.state.COPY_GAP": "Brak gotowego tekstu", "cc.state.NEW": "Nowe", "cc.state.QUEUED": "W kolejce", "cc.state.RUNNING": "W trakcie", "cc.state.PAUSED": "Wstrzymane", "cc.state.CANCELLED": "Anulowane", "cc.state.ERROR": "Zablokowane", "cc.state.DONE": "Zakończone", "cc.state.WAITING_FOR_HUMAN": "Czeka na decyzję", "cc.state.STRATEGY_READY": "Strategia gotowa", "cc.state.PLANNED": "Zaplanowane", "cc.state.STRATEGY": "Strategia", "cc.state.SESSION_PLAN": "Planowanie", "cc.state.CREATIVE_PLAN": "Plan treści", "cc.state.MEDIA_INDEX": "Indeksowanie mediów", "cc.state.MEDIA": "Dobór mediów", "cc.state.MEDIA_SELECT_OR_GENERATE": "Pozyskiwanie mediów", "cc.state.QUALITY": "Kontrola jakości", "cc.state.COPY": "Tekst", "cc.state.REVIEW": "Review", "cc.state.ARTIFACT_PLAN": "Przygotowanie materiałów", "cc.state.HUMAN_PRODUCTION": "Produkcja z udziałem człowieka", "cc.state.DRAFT": "Szkic", "cc.state.IDEA": "Pomysł", "cc.state.READY_FOR_APPROVAL": "Do zatwierdzenia produkcji", "cc.state.APPROVED": "Zatwierdzone", "cc.state.TO_PRODUCE": "Do nagrania / wykonania", "cc.state.IN_PRODUCTION": "W produkcji", "cc.state.MEDIA_RECEIVED": "Media otrzymane", "cc.state.EDITING": "W montażu", "cc.state.READY_FOR_REVIEW": "Gotowe do kontroli", "cc.state.QA_PENDING": "Czeka na QA", "cc.state.BLOCKED": "Zablokowane", "cc.state.PENDING": "W kolejce", "cc.state.WAITING_EXTERNAL": "Czeka na wynik zewnętrzny", "cc.state.FAILED": "Błąd", "cc.state.REJECTED": "Odrzucone", "cc.state.SCHEDULED": "Zaplanowane", "cc.state.ok": "Bez ostrzeżeń", "cc.state.warning": "Wymaga uwagi", "cc.state.error": "Błąd", "cc.state.degraded": "Ograniczone działanie", "cc.state.connected": "Połączono", "cc.state.reauth_required": "Połącz ponownie", "cc.state.expired": "Połączenie wygasło", "cc.state.disconnected": "Niepołączone", "cc.state.unknown": "Niezweryfikowane"});
  i18n.register('en',{"cc.state.MEDIA_GAP": "Suitable media missing", "cc.state.QUALITY_GAP": "No media passed QA", "cc.state.COPY_GAP": "Copy missing", "cc.state.NEW": "New", "cc.state.QUEUED": "Queued", "cc.state.RUNNING": "Running", "cc.state.PAUSED": "Paused", "cc.state.CANCELLED": "Cancelled", "cc.state.ERROR": "Blocked", "cc.state.DONE": "Done", "cc.state.WAITING_FOR_HUMAN": "Waiting for decision", "cc.state.STRATEGY_READY": "Strategy ready", "cc.state.PLANNED": "Planned", "cc.state.STRATEGY": "Strategy", "cc.state.SESSION_PLAN": "Planning", "cc.state.CREATIVE_PLAN": "Creative plan", "cc.state.MEDIA_INDEX": "Media indexing", "cc.state.MEDIA": "Media selection", "cc.state.MEDIA_SELECT_OR_GENERATE": "Media acquisition", "cc.state.QUALITY": "Quality checks", "cc.state.COPY": "Copy", "cc.state.REVIEW": "Review", "cc.state.ARTIFACT_PLAN": "Preparing artifacts", "cc.state.HUMAN_PRODUCTION": "Human production", "cc.state.DRAFT": "Draft", "cc.state.IDEA": "Idea", "cc.state.READY_FOR_APPROVAL": "Production approval", "cc.state.APPROVED": "Approved", "cc.state.TO_PRODUCE": "Record / produce", "cc.state.IN_PRODUCTION": "In production", "cc.state.MEDIA_RECEIVED": "Media received", "cc.state.EDITING": "Editing", "cc.state.READY_FOR_REVIEW": "Ready for quality checks", "cc.state.QA_PENDING": "Waiting for QA", "cc.state.BLOCKED": "Blocked", "cc.state.PENDING": "Queued", "cc.state.WAITING_EXTERNAL": "Waiting for external result", "cc.state.FAILED": "Failed", "cc.state.REJECTED": "Rejected", "cc.state.SCHEDULED": "Scheduled", "cc.state.ok": "No warnings", "cc.state.warning": "Needs attention", "cc.state.error": "Error", "cc.state.degraded": "Degraded", "cc.state.connected": "Connected", "cc.state.reauth_required": "Reconnect", "cc.state.expired": "Connection expired", "cc.state.disconnected": "Disconnected", "cc.state.unknown": "Unverified"});
  const $=id=>document.getElementById(id), t=(k,v)=>i18n.t('cc.'+k,v), esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const sections=['Attention','Runs','Review','Production','Calendar','Autonomy','System','Research','Learnings'];
  const outputs=['SOCIAL_POST_CANDIDATE','SCRIPT','STORYBOARD','SHOT_LIST','PHOTO_BRIEF','VIDEO_BRIEF','VOICEOVER','PRODUCTION_NOTES'];
  let timer=null, busy=false, submitting=false, workspace='', data=null, draft=null, failed=false;
  const c=()=>window.contentOS, chatActive=()=>$('commandView')?.classList.contains('active')&&document.visibilityState!=='hidden', active=()=>(chatActive()||$('contentView')?.classList.contains('active'))&&document.visibilityState!=='hidden';
  const storageKey=()=>`contentos:command:${workspace}`;
  const label=value=>{const key='state.'+value;const text=t(key);return text==='cc.'+key?String(value||''):text;};
  const date=value=>value?new Intl.DateTimeFormat(i18n.getLocale(),{dateStyle:'short',timeStyle:'short'}).format(new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value)?value:value+'Z')):'';
  const row=html=>`<div class="cc-row">${html}</div>`, empty=k=>`<p class="cc-muted">${esc(t(k))}</p>`;
  const link=(view,profile,run)=>`<button class="button secondary" type="button" data-cc-view="${esc(view)}" ${profile?`data-cc-profile="${esc(profile)}"`:''} ${run?`data-cc-run-target="${run}"`:''}>${esc(t('open'))}</button>`;
  function translate(){
    document.querySelectorAll('[data-cc-text]').forEach(el=>el.textContent=t(el.dataset.ccText));
    document.querySelectorAll('[data-cc-placeholder]').forEach(el=>el.placeholder=t(el.dataset.ccPlaceholder));
    const selected=$('ccOutput').value;
    $('ccOutput').innerHTML=outputs.map(o=>`<option value="${o}">${esc(t(o))}</option>`).join('');
    if(selected)$('ccOutput').value=selected;
  }
  function targets(){
    const selected=new Set(draft?.payload?.target_profile_ids||[c().state.profileId]);
    const profiles=data.workspace.profiles.filter(p=>p.active);
    $('ccProfiles').innerHTML=profiles.length?profiles.map(p=>`<label><input type="checkbox" value="${esc(p.id)}" ${selected.has(p.id)?'checked':''}>${esc(p.name)}</label>`).join(''):empty('noProfiles');
  }
  function restore(){
    draft=null;try{draft=JSON.parse(localStorage.getItem(storageKey())||'null');}catch(_){}
    if(draft?.payload){const p=draft.payload;$('ccBrief').value=p.brief;$('ccCount').value=p.target_count;$('ccHorizon').value=p.horizon_days;$('ccOutput').value=p.output_type;$('ccStart').value=p.start_date||'';}
    else {$('ccBrief').value='';$('ccStart').value='';}
    $('ccReceipt').textContent='';targets();
  }
  function render(){
    const name=id=>data.workspace.profiles.find(p=>p.id===id)?.name||id;
    const expanded=new Set([...$('ccRuns').querySelectorAll('.cc-diagnostics[open]')].map(el=>el.dataset.run));
    const runs=data.content_runs.items;
    $('contentView').classList.toggle('cc-has-attention',data.blockers.items.length>0);
    $('ccAttentionPanel').hidden=!data.blockers.items.length;
    $('ccAttention').innerHTML=data.blockers.items.map(b=>`<div class="cc-attention-item"><strong>${esc(t(b.code))}</strong><p>${esc(b.title||'')} ${b.run_id?'#'+b.run_id:''} ${esc(b.profile_id?name(b.profile_id):(b.profile_ids||[]).map(name).join(', '))}</p><p>${esc(b.reason||label(b.state)||(b.reasons||[]).map(r=>t(r)).join(' · ')||(b.states||[]).map(label).join(' · '))} ${b.count!=null?esc(t('gaps',{count:b.count})):''}</p>${link(b.action,b.profile_id,b.run_id)}</div>`).join('')||empty('noAttention');
    $('ccRuns').innerHTML=runs.map((r,index)=>{
      const progress=Math.max(0,Math.min(100,Math.round((Number(r.produced)||0)/Math.max(1,Number(r.requested_count)||1)*100)));
      const context=r.per_profile.map(p=>row(esc(t('allocation',{profile:name(p.profile_id),allocated:p.allocated,produced:p.produced,gaps:p.gap_count})))).join('');
      return `<section class="cc-run ${index===0?'cc-run-primary':'cc-run-secondary'}" data-run-id="${r.id}"><header class="cc-run-head"><div><span class="cc-run-kicker">#${r.id} · ${esc(t(r.target_profile_ids.length>1?'multi':'single'))} · ${esc(t(r.output_type))}</span><h4>${esc(r.brief)}</h4></div><span class="cc-run-status">${esc(label(r.status))}</span></header><div class="cc-stage"><div><span class="ui-label">${esc(t('stage'))}</span><strong>${esc(label(r.current_stage))}</strong></div><span>${esc(t('progress',{produced:r.produced,ready:r.review_ready,total:r.requested_count}))}</span><div class="cc-progress" aria-hidden="true"><span style="--cc-progress:${progress}%"></span></div></div><div class="cc-run-metrics"><div><strong>${r.produced}</strong><span>${esc(t('prepared'))}</span></div><div><strong>${r.review_ready}</strong><span>${esc(t('reviewReady'))}</span></div><div><strong>${r.gap_count}</strong><span>${esc(t('gapsLabel'))}</span></div></div>${r.calendar_warnings?.length?`<p class="cc-run-warning">${esc(r.calendar_warnings.map(w=>t(w.code)+(w.profile_id?' · '+name(w.profile_id):'')).join(' · '))}</p>`:''}<div class="cc-actions">${r.controls.map(a=>`<button type="button" class="button secondary" data-cc-control="${a}" data-run="${r.id}" ${data.can_mutate?'':'disabled'}>${esc(t(a))}</button>`).join('')}</div>${r.controls_blocked?empty('running'):''}<details class="cc-run-context"><summary>${esc(t('runContext'))}</summary><div class="cc-run-context-body"><p>${esc(r.target_profile_ids.map(name).join(', '))}</p>${context}<p class="cc-muted">${esc(t('reuse',r.reuse))}</p><p class="cc-muted">${esc(date(r.created_at))} → ${esc(date(r.updated_at))}</p></div></details><details class="cc-diagnostics" data-run="${r.id}" ${expanded.has(String(r.id))?'open':''}><summary>${esc(t('diagnostics'))}</summary><pre>${esc(JSON.stringify({calendar_warnings:r.calendar_warnings,workload:r.workload,per_profile:r.per_profile,errors:r.errors,gaps:r.gaps,jobs:r.diagnostics},null,2))}</pre></details></section>`;
    }).join('')||empty('emptyRuns');
    $('ccReview').innerHTML=`<p>${esc(t('waiting',{count:data.review.waiting}))}</p>`+data.review.profiles.filter(p=>p.waiting).map(p=>row(`${esc(name(p.profile_id))}: ${p.waiting} ${link('dashboard',p.profile_id)}`)).join('')+link('dashboard');
    $('ccProduction').innerHTML=(data.production.total?`<p>${esc(t('productionTotal',{count:data.production.total}))}</p>`+Object.entries(data.production.by_status).map(([s,n])=>`<span>${esc(label(s))}: ${n} · </span>`).join('')+data.production.items.map(a=>row(`<strong>${esc(a.title)}</strong><p>${esc(name(a.profile_id))} · ${esc(t(a.artifact_type))} · ${esc(label(a.status))}</p><p>${esc(a.blocker||a.generation?.error||'')}</p>${a.generation?`<small>${esc(label(a.generation.status))} · ${esc(a.generation.phase)}</small>`:''}${link('content',a.profile_id)}`)).join(''):empty('noProduction'))+link('content');
    $('ccCalendar').innerHTML=data.calendar.profiles.map(p=>row(esc(t('coverage',{profile:name(p.profile_id),...p}))+(p.total?'':empty('noCoverage'))+link('calendar',p.profile_id))).join('')||empty('noProfiles');
    $('ccAutonomy').innerHTML=`<p>${esc(t(data.autonomy.global_enabled?'on':'off'))}</p>`+data.autonomy.profiles.map(p=>row(`<strong>${esc(name(p.profile_id))}</strong><p>${esc(t('autonomy'))}: ${esc(t(p.autonomy_enabled?'on':'off'))} · ${esc(t('publishing'))}: ${esc(t(p.publishing_enabled?'on':'off'))}</p><p>${esc(p.reasons.map(r=>t(r)).join(' · ')||t('replenish'))}</p>${link('settings',p.profile_id)}`)).join('');
    $('ccSystem').innerHTML=`<p>${esc(label(data.system.state))}</p>`+empty('configOnly')+Object.entries(data.system.configuration).map(([k,v])=>row(`${esc(t(k))}: ${esc(t(k==='scheduler_enabled'?(v?'on':'off'):(v?'configured':'missing')))}`)).join('')+(data.provider_connections.length?data.provider_connections.map(p=>row(`${esc(p.provider)} · ${esc(name(p.profile_id))} · ${esc(label(p.status))}<p>${esc(p.last_error)}</p>${link('settings',p.profile_id)}`)).join(''):empty('noProviders'))+(data.system.publication_unknown?`<p class="cc-error">${esc(t('unknownPublication',{count:data.system.publication_unknown}))}</p>`:'')+link('settings');
    $('ccResearch').innerHTML=data.research.items.map(s=>row(`<strong>${esc(s.topic)}</strong><p>${esc(name(s.profile_id))} · ${esc(s.source)} · ${esc(date(s.observed_at))}</p><small>${s.confidence!=null?esc(t('confidence'))+': '+esc(s.confidence):''} ${s.score!=null?esc(t('score'))+': '+esc(s.score):''}</small>`)).join('')||empty('noResearch');
    $('ccLearnings').innerHTML=empty('noLearnings');
    $('ccStatus').textContent=t('updated',{date:date(data.refreshed_at)})+' · '+t('limited');$('ccStatus').classList.remove('cc-error');
    $('ccSubmit').disabled=!data.can_mutate||submitting||!data.workspace.profiles.some(p=>p.active);
    if(!data.can_mutate)$('ccReceipt').textContent=t('viewOnly');
  }
  async function refresh(manual=false){
    clearTimeout(timer);if(!active()||busy||!c()?.state.workspaceId)return;
    busy=true;const requestedWorkspace=c().state.workspaceId;
    if(requestedWorkspace!==workspace){$('ccProfiles').innerHTML=empty('loading');$('ccSubmit').disabled=true;}
    if(!data)sections.forEach(s=>$('cc'+s).innerHTML=empty('loading'));
    $('ccProductionOverview').setAttribute('aria-busy','true');
    try{
      const next=await c().api(`/api/workspaces/${encodeURIComponent(requestedWorkspace)}/command-center`);
      if(c().state.workspaceId!==requestedWorkspace)return;
      const changed=workspace!==requestedWorkspace;workspace=requestedWorkspace;data=next;
      if(changed)restore();render();failed=false;
    }catch(error){
      $('ccStatus').textContent=t('error');$('ccStatus').classList.add('cc-error');
      if(!data)sections.forEach(s=>$('cc'+s).innerHTML=`<p class="cc-error">${esc(t('error'))}</p>`);
      if(!failed||manual)window.showError(error,{title:t('error'),context:'Command Center'});failed=true;
    }finally{busy=false;$('ccProductionOverview').setAttribute('aria-busy','false');if(active())timer=setTimeout(refresh,8000);}
  }
  $('ccForm').addEventListener('submit',async event=>{
    event.preventDefault();if(submitting||!data?.can_mutate)return;
    submitting=true;$('ccSubmit').disabled=true;
    try{
      const ids=[...$('ccProfiles').querySelectorAll('input:checked')].map(el=>el.value).sort();
      if(ids.length<1||ids.length>10)throw new Error(t('profileError'));
      const payload={target_profile_ids:ids,brief:$('ccBrief').value.trim(),target_count:Number($('ccCount').value),horizon_days:Number($('ccHorizon').value),output_type:$('ccOutput').value};
      if($('ccStart').value)payload.start_date=$('ccStart').value;
      const signature=JSON.stringify(payload);
      if(draft?.signature!==signature)draft={signature,key:'command-'+crypto.randomUUID(),payload};
      try{localStorage.setItem(storageKey(),JSON.stringify(draft));}catch(_){throw new Error(t('storageError'));}
      $('ccReceipt').textContent=t('pending');
      const result=await c().api('/api/content-runs',{method:'POST',body:JSON.stringify({...payload,request_key:draft.key})});
      $('ccReceipt').textContent=t('created',{id:result.id});await refresh();
    }catch(error){$('ccReceipt').textContent=t('requestError');window.showError(error,{title:t('requestError'),context:'Command Center'});}
    finally{submitting=false;$('ccSubmit').disabled=!data?.can_mutate;}
  });
  $('ccNew').addEventListener('click',()=>{if(submitting)return;draft=null;try{localStorage.removeItem(storageKey());}catch(_){}$('ccReceipt').textContent='';$('ccBrief').focus();});
  $('ccRefresh').addEventListener('click',()=>refresh(true));
  $('commandView').addEventListener('click',event=>{
    const button=event.target.closest('[data-cc-example]');
    if(!button||!['posts','product','video'].includes(button.dataset.ccExample))return;
    $('ccAdvisorInput').value=t('example.'+button.dataset.ccExample);
    $('ccAdvisorInput').focus();
  });
  $('ccOpenProduction').addEventListener('click',()=>{
    c()?.switchView('content');
    $('ccProductionIntake').open=true;
    $('ccBrief').focus();
  });
  $('contentView').addEventListener('click',async event=>{
    const button=event.target.closest('button');if(!button)return;
    if(button.dataset.ccView){
      if(button.dataset.ccProfile&&button.dataset.ccProfile!==c().state.profileId){$('profileSelect').value=button.dataset.ccProfile;$('profileSelect').dispatchEvent(new Event('change'));}
      c().switchView(button.dataset.ccView);
      if(button.dataset.ccRunTarget){
        const card=$('ccRuns').querySelector(`[data-run-id="${button.dataset.ccRunTarget}"]`);
        if(card){$('ccOperatorDetails').open=true;card.querySelector('.cc-diagnostics').open=true;card.scrollIntoView({block:'start',behavior:'smooth'});}
      }
    }
    if(button.dataset.ccControl){
      button.disabled=true;
      try{await c().api(`/api/content-runs/${button.dataset.run}/${button.dataset.ccControl}`,{method:'POST'});await refresh();}
      catch(error){window.showError(error,{title:t('controlError'),context:'Command Center'});button.disabled=false;}
    }
  });
  // One scoped, durable conversation at a time. No parallel browser-owned chat store.
  let advisorBusy=false,advisorKey='',currentThread='',threadList=[],advisorController=null,advisorStopped=false;
  const threadListEl=$('ccThreadList'),historyBox=$('ccAdvisorHistory');
  const status=$('ccAdvisorStatus'),input=$('ccAdvisorInput');
  const currentScope=()=>[c()?.state.workspaceId,c()?.state.profileId].join(':');
  const url=()=>'/api/workspaces/'+encodeURIComponent(c().state.workspaceId)+'/advisor/'+encodeURIComponent(c().state.profileId);
  const resizeInput=()=>{
    input.style.height='auto';
    input.style.height=Math.min(input.scrollHeight,180)+'px';
  };
  input.addEventListener('input',resizeInput);
  const scrollChat=()=>{historyBox.scrollTop=historyBox.scrollHeight;};
  const chatState=()=>$('commandView').classList.toggle('cc-has-messages',historyBox.children.length>0);
  function bubble(role,content){
    const el=document.createElement('article');
    el.className='cc-advisor-message '+(role==='user'?'cc-advisor-user':'cc-advisor-assistant');
    const p=document.createElement('p');p.textContent=content||'';
    el.appendChild(p);historyBox.appendChild(el);chatState();scrollChat();
    return el;
  }
  const updatePicker=()=>{
    threadListEl.replaceChildren();
    threadList.forEach(t=>{
      const btn=document.createElement('button');
      btn.type='button';btn.className='cc-thread-item'+(t.id===currentThread?' is-current':'');
      btn.textContent=t.title||'Rozmowa';
      btn.setAttribute('aria-current',t.id===currentThread?'page':'false');
      btn.disabled=advisorBusy;
      btn.addEventListener('click',()=>{
        if(advisorBusy)return;
        currentThread=t.id;updatePicker();loadHistory();
        $('ccThreadSidebar').classList.remove('is-open');
        $('ccThreadToggle').setAttribute('aria-expanded','false');
      });
      threadListEl.append(btn);
    });
    $('ccThreadRename').disabled=!currentThread||advisorBusy;
  };
  $('ccThreadToggle').addEventListener('click',()=>{
    const open=$('ccThreadSidebar').classList.toggle('is-open');
    $('ccThreadToggle').setAttribute('aria-expanded',String(open));
  });
  $('ccAdvisorStop').addEventListener('click',()=>{
    if(!advisorBusy)return;
    advisorStopped=true;
    advisorController?.abort();
    status.textContent='Zatrzymano generowanie. Nie zapisano niepełnej odpowiedzi.';
  });
  async function getThreads(keep=false){
    const key=currentScope();
    const list=await c().api(url()+'/threads');
    if(key!==currentScope())return;
    threadList=list;
    if(!keep||(!list.some(t=>t.id===currentThread)&&currentThread)){
      currentThread=list[0]?.id||'';
    }
    updatePicker();
  }
  async function loadHistory(){
    const key=currentScope(),thread=currentThread;
    historyBox.replaceChildren();chatState();status.textContent='';
    if(!thread)return;
    try{
      const messages=await c().api(url()+'/threads/'+encodeURIComponent(thread));
      if(key!==currentScope()||thread!==currentThread||advisorBusy)return;
      messages.forEach(m=>bubble(m.role,m.content));scrollChat();
    }catch(err){
      if(key===currentScope()&&thread===currentThread)status.textContent='Nie udało się wczytać rozmowy.';
    }
  }
  async function activateConversation(){
    if(!chatActive()||advisorBusy||!c()?.state?.workspaceId||!c()?.state?.profileId)return;
    const key=currentScope();
    if(advisorKey===key)return;
    advisorKey=key;
    currentThread='';
    historyBox.replaceChildren();chatState();
    try{
      await getThreads();
      if(key===currentScope())await loadHistory();
    }catch(err){if(key===currentScope())status.textContent='Nie udało się wczytać listy rozmów.';}
  }
  $('ccThreadNew').addEventListener('click',()=>{
    if(advisorBusy)return;
    currentThread='';updatePicker();historyBox.replaceChildren();chatState();input.value='';resizeInput();
    status.textContent='';input.focus();
  });
  $('ccThreadRename').addEventListener('click',()=>{
    if(advisorBusy||!currentThread)return;
    const existing=threadList.find(t=>t.id===currentThread);
    const title=window.prompt('Nazwa rozmowy',existing?.title||'');
    if(title===null||!title.trim())return;
    c().api(url()+'/threads/'+encodeURIComponent(currentThread),{
      method:'PATCH',body:JSON.stringify({title:title.trim().slice(0,140)})
    }).then(()=>getThreads(true)).catch(err=>{status.textContent=err.message;status.classList.add('cc-error');});
  });
  input.addEventListener('keydown',event=>{
    if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing&&event.keyCode!==229){
      event.preventDefault();if(!advisorBusy)$('ccAdvisorForm').requestSubmit();
    }
  });
  async function readStream(response,onEvent){
    if(!response.ok)throw new Error((await response.json().catch(()=>({}))).detail||'Serwer odmówił odpowiedzi.');
    if(!response.body)throw new Error('Przeglądarka nie obsługuje strumieniowania.');
    const reader=response.body.getReader(),decoder=new TextDecoder();
    let buffer='';
    for(;;){
      const {value,done}=await reader.read();
      buffer+=decoder.decode(value||new Uint8Array(),{stream:!done});
      let nl;
      while((nl=buffer.indexOf('\n'))>=0){
        const line=buffer.slice(0,nl).trim();buffer=buffer.slice(nl+1);
        if(line)onEvent(JSON.parse(line));
      }
      if(done)break;
    }
    if(buffer.trim())onEvent(JSON.parse(buffer.trim()));
  }
  $('ccAdvisorForm').addEventListener('submit',async event=>{
    event.preventDefault();
    const message=input.value.trim(),scope=currentScope();
    if(!message||advisorBusy||!c()?.state.workspaceId||!c()?.state.profileId)return;
    advisorBusy=true;advisorStopped=false;advisorController=new AbortController();
    $('ccAdvisorSend').hidden=true;$('ccAdvisorStop').hidden=false;
    $('ccThreadNew').disabled=true;$('ccThreadRename').disabled=true;
    status.classList.remove('cc-error');status.textContent='';
    // A failed attempt was never stored; remove only its provisional display on retry.
    historyBox.querySelectorAll('.cc-failed').forEach(el=>el.remove());
    let thread=currentThread,completed=false,answer='',lastStatus='Łączę z LM Studio…';
    const user=bubble('user',message),assistant=bubble('assistant','');
    user.classList.add('cc-pending');assistant.classList.add('cc-pending');
    const p=assistant.querySelector('p'),working=document.createElement('div');
    working.className='cc-live-progress';working.setAttribute('role','status');
    working.textContent=lastStatus;assistant.prepend(working);
    input.value='';resizeInput();
    const started=Date.now();let lastEvent=started;
    const elapsedTimer=setInterval(()=>{
      if(completed||scope!==currentScope()||!working.isConnected)return;
      const seconds=Math.floor((Date.now()-started)/1000);
      if(seconds>=12&&Date.now()-lastEvent>=10000)
        working.textContent=lastStatus+' · '+seconds+' s oczekiwania';
    },1000);
    try{
      if(!thread){
        const created=await c().api(url()+'/threads',{method:'POST'});
        thread=created.id;currentThread=thread;
        if(advisorStopped)throw new DOMException('Stopped','AbortError');
        await getThreads(true);
      }
      if(advisorStopped)throw new DOMException('Stopped','AbortError');
      const response=await fetch('/api/workspaces/'+encodeURIComponent(scope.split(':')[0])+
        '/advisor/'+encodeURIComponent(scope.split(':').slice(1).join(':'))+
        '/stream?thread_id='+encodeURIComponent(thread),{
        method:'POST',signal:advisorController.signal,headers:{'Content-Type':'application/json','X-Workspace-ID':scope.split(':')[0]},
        body:JSON.stringify({message})
      });
      await readStream(response,event=>{
        lastEvent=Date.now();
        if(event.type==='error')throw new Error(event.message||'Nie udało się wygenerować odpowiedzi.');
        if(scope!==currentScope()||thread!==currentThread)return;
        if(event.type==='status'){
          lastStatus=event.message||'Model pracuje';
          working.textContent=lastStatus;
        }else if(event.type==='delta'){
          answer+=event.text||'';p.textContent=answer;working.textContent='';scrollChat();
        }else if(event.type==='complete'){
          completed=true;
          p.textContent=event.content||answer;working.remove();
          user.classList.remove('cc-pending');assistant.classList.remove('cc-pending');
        }
      });
      if(!completed)throw new Error('Model zakończył połączenie bez potwierdzenia odpowiedzi.');
      if(scope===currentScope()){
        await getThreads(true);status.textContent='';
      }
    }catch(error){
      if(scope===currentScope()){
        assistant.classList.remove('cc-pending');assistant.classList.add('cc-failed');
        user.classList.add('cc-failed');
        working.textContent=advisorStopped?'Generowanie zatrzymane':'Nie udało się uzyskać odpowiedzi';
        p.textContent=advisorStopped?'':String(error.message||error);
        input.value=message;resizeInput();
        if(!advisorStopped)status.classList.add('cc-error');
        status.textContent=advisorStopped?'Zatrzymano generowanie. Nie zapisano niepełnej odpowiedzi.':'Wiadomość nie została zapisana. Możesz spróbować ponownie.';
      }
    }finally{
      clearInterval(elapsedTimer);advisorBusy=false;advisorController=null;
      $('ccAdvisorSend').hidden=false;$('ccAdvisorStop').hidden=true;$('ccThreadNew').disabled=false;
      updatePicker();
      if(scope!==currentScope()){advisorKey='';activateConversation();}
      else scrollChat();
    }
  });
  $('profileSelect')?.addEventListener('change',()=>{advisorKey='';if(!advisorBusy)activateConversation();});
  const activate=()=>{clearTimeout(timer);if(active())refresh();if(chatActive())activateConversation();};
  window.addEventListener('contentos:viewchange',activate);
  window.addEventListener('contentos:workspacechange',()=>{if(c().state.workspaceId!==workspace){data=null;advisorKey='';}activate();});
  document.addEventListener('visibilitychange',activate);
  window.addEventListener('contentos:localechange',()=>{translate();if(data)render();});
  translate();activate();
})();
