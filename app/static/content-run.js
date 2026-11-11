/* Contextual Content Run detail. Canonical workflow state comes from /api/content-runs/{id}. */
(()=>{
  const i18n=window.ContentOSI18n;
  i18n.register('pl',{
    'run.back':'Command Center','run.kicker':'PRZEBIEG ZLECENIA','run.status':'Status','run.stage':'Bieżący etap',
    'run.progress':'Postęp','run.produced':'Przygotowane','run.review':'Gotowe do Review','run.gaps':'Luki',
    'run.pipeline':'Przebieg','run.results':'Wyniki','run.parameters':'Parametry','run.logs':'Dziennik etapów','run.files':'Pliki',
    'run.overview':'Przegląd','run.targets':'Profile docelowe','run.output':'Rodzaj wyniku','run.requested':'Zamówiono łącznie',
    'run.created':'Utworzono','run.updated':'Ostatnia zmiana','run.handoff':'Dalszy krok','run.toReview':'Otwórz Review',
    'run.toProduction':'Otwórz Produkcję','run.toLibrary':'Otwórz Bibliotekę','run.pause':'Wstrzymaj','run.resume':'Wznów',
    'run.cancel':'Anuluj','run.loading':'Ładowanie zapisanego przebiegu…','run.error':'Nie udało się wczytać tego zlecenia.',
    'run.empty':'Brak zapisanych wyników na tym etapie.','run.noFiles':'To zlecenie nie ma jeszcze powiązanych mediów ani materiałów produkcyjnych.',
    'run.noIssues':'Brak zapisanych błędów lub luk.','run.blocked':'Sterowanie będzie dostępne po zakończeniu bieżącego etapu.',
    'run.boundary':'Wyniki trafiają dalej do Review albo Produkcji. To zlecenie nie zatwierdza, nie planuje i nie publikuje treści.',
    'run.reviewCandidates':'Kandydatury Review','run.productionArtifacts':'Materiały produkcyjne','run.mediaAssets':'Media',
    'run.completed':'zakończone','run.active':'aktywne','run.waiting':'oczekuje','run.failed':'błąd','run.profile':'Profil',
    'run.retry':'Spróbuj ponownie','run.requestKey':'Identyfikator zlecenia','run.unknown':'Brak danych'
  });
  i18n.register('en',{
    'run.back':'Command Center','run.kicker':'RUN EXECUTION','run.status':'Status','run.stage':'Current stage',
    'run.progress':'Progress','run.produced':'Produced','run.review':'Review-ready','run.gaps':'Gaps',
    'run.pipeline':'Pipeline','run.results':'Results','run.parameters':'Parameters','run.logs':'Stage log','run.files':'Files',
    'run.overview':'Overview','run.targets':'Target profiles','run.output':'Output type','run.requested':'Requested total',
    'run.created':'Created','run.updated':'Last updated','run.handoff':'Next step','run.toReview':'Open Review',
    'run.toProduction':'Open Production','run.toLibrary':'Open Library','run.pause':'Pause','run.resume':'Resume',
    'run.cancel':'Cancel','run.loading':'Loading persisted execution…','run.error':'This run could not be loaded.',
    'run.empty':'No persisted results at this stage.','run.noFiles':'This run has no linked media or production artifacts yet.',
    'run.noIssues':'No persisted errors or gaps.','run.blocked':'Controls become available when the current stage finishes.',
    'run.boundary':'Outputs continue to Review or Production. This run does not approve, schedule, or publish content.',
    'run.reviewCandidates':'Review candidates','run.productionArtifacts':'Production artifacts','run.mediaAssets':'Media',
    'run.completed':'completed','run.active':'active','run.waiting':'waiting','run.failed':'failed','run.profile':'Profile',
    'run.retry':'Retry','run.requestKey':'Request identity','run.unknown':'Unavailable'
  });
  const root=document.getElementById('contentRunRoot'),view=document.getElementById('contentRunView');
  if(!root||!view)return;
  const t=k=>i18n.t('run.'+k),esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let data=null,busy=false,timer=null,failed=false,activeTab='overview';
  const app=()=>window.contentOS;
  const visible=()=>view.classList.contains('active')&&document.visibilityState!=='hidden';
  const label=value=>{const key='cc.state.'+value;const translated=i18n.t(key);return translated===key?String(value||t('unknown')):translated;};
  const date=value=>value?new Intl.DateTimeFormat(i18n.getLocale(),{dateStyle:'medium',timeStyle:'short'}).format(new Date(/[zZ]$|[+-]\d\d:\d\d$/.test(value)?value:value+'Z')):t('unknown');
  const produced=run=>(Number(run.artifact_count)||0)+(Number(run.review_ready)||0);
  function controls(run){
    const jobs=run.jobs||[],running=jobs.some(job=>job.status==='RUNNING');
    if(running)return {items:[],blocked:true};
    if(run.status==='CANCELLED'||jobs.length&&jobs.every(job=>['DONE','FAILED','CANCELLED'].includes(job.status)))return {items:[],blocked:false};
    return {items:run.status==='PAUSED'?['resume','cancel']:['pause','cancel'],blocked:false};
  }
  function stages(run){
    const order=[],groups=new Map(),rank={FAILED:5,RUNNING:4,WAITING_EXTERNAL:3,PENDING:2,DONE:1,CANCELLED:0};
    for(const job of run.jobs||[]){
      const key=job.type||'UNKNOWN';if(!groups.has(key)){groups.set(key,[]);order.push(key);}groups.get(key).push(job);
    }
    return order.map(type=>{
      const jobs=groups.get(type),status=[...jobs].sort((a,b)=>(rank[b.status]||0)-(rank[a.status]||0))[0]?.status||'PENDING';
      return {type,status,count:jobs.length};
    });
  }
  function resultBlock(title,ids,kind){
    return `<section class="run-result-group"><header><h3>${esc(title)}</h3><strong>${ids.length}</strong></header>${ids.length?`<div class="run-result-ids">${ids.map(id=>`<span>${esc(kind)} #${esc(id)}</span>`).join('')}</div>`:`<p>${esc(t('empty'))}</p>`}</section>`;
  }
  function overview(run){
    const pipeline=stages(run),total=Math.max(1,Number(run.requested_count)||1),progress=Math.min(100,Math.round(produced(run)/total*100));
    const stateClass=status=>status==='DONE'?'done':status==='FAILED'?'failed':status==='RUNNING'?'running':status==='WAITING_EXTERNAL'?'external':'pending';
    const issueRows=[...(run.gaps||[]).map(x=>({title:label(x.state),detail:`#${x.slot_id||''}`})),...(run.errors||[]).map(x=>({title:label('FAILED'),detail:x.error||x.detail||''}))];
    const action=run.output_type==='SOCIAL_POST_CANDIDATE'?'review':'content';
    return `<div class="run-overview-grid"><main>
      <section class="run-progress-panel"><div class="run-progress-copy"><div><span>${esc(t('stage'))}</span><strong>${esc(label(run.current_stage))}</strong></div><p>${esc(produced(run))} / ${esc(run.requested_count)}</p></div><div class="run-progress-track"><span style="--run-progress:${progress}%"></span></div><div class="run-metrics"><div><strong>${esc(produced(run))}</strong><span>${esc(t('produced'))}</span></div><div><strong>${esc(run.review_ready||0)}</strong><span>${esc(t('review'))}</span></div><div><strong>${esc(run.gap_count||0)}</strong><span>${esc(t('gaps'))}</span></div></div></section>
      <section class="run-pipeline" aria-labelledby="runPipelineTitle"><header><span class="ui-label">${esc(t('progress'))}</span><h2 id="runPipelineTitle">${esc(t('pipeline'))}</h2></header><ol>${pipeline.map((stage,index)=>`<li class="${stateClass(stage.status)}"><span class="run-stage-index">${String(index+1).padStart(2,'0')}</span><div><strong>${esc(label(stage.type))}</strong><small>${esc(label(stage.status))}${stage.count>1?' · '+stage.count:''}</small></div></li>`).join('')||`<li><p>${esc(t('empty'))}</p></li>`}</ol></section>
      <section class="run-results-summary"><header><span class="ui-label">${esc(t('handoff'))}</span><h2>${esc(t('results'))}</h2></header><div class="run-result-columns">${resultBlock(t('reviewCandidates'),run.review_ids||[],'Review')}${resultBlock(t('productionArtifacts'),run.production_artifact_ids||[],'Artifact')}${resultBlock(t('mediaAssets'),run.artifact_ids||[],'Asset')}</div><button class="button primary" type="button" data-run-view="${action}">${esc(t(action==='review'?'toReview':'toProduction'))}</button></section>
    </main><aside class="run-issues"><h2>${esc(t('gaps'))}</h2>${issueRows.length?issueRows.map(item=>`<div><strong>${esc(item.title)}</strong><p>${esc(item.detail)}</p></div>`).join(''):`<p>${esc(t('noIssues'))}</p>`}</aside></div>`;
  }
  function details(run){
    const tabs=['overview','results','parameters','logs','files'];
    const results=`<div class="run-result-columns">${resultBlock(t('reviewCandidates'),run.review_ids||[],'Review')}${resultBlock(t('productionArtifacts'),run.production_artifact_ids||[],'Artifact')}${resultBlock(t('mediaAssets'),run.artifact_ids||[],'Asset')}</div>`;
    const params=[['targets',(run.target_profile_ids||[]).join(', ')],['output',run.output_type],['requested',run.requested_count],['created',date(run.created_at)],['updated',date(run.updated_at)],['requestKey','#'+run.id]];
    const logs=(run.jobs||[]).map(job=>`<div class="run-log-row"><span>#${esc(job.id)}</span><strong>${esc(label(job.type))}</strong><em>${esc(job.profile_id||'')}</em><b>${esc(label(job.status))}</b></div>`).join('')||`<p>${esc(t('empty'))}</p>`;
    const files=[...(run.production_artifact_ids||[]).map(id=>['Artifact',id]),...(run.artifact_ids||[]).map(id=>['Asset',id])];
    const panels={overview:`<p class="run-tab-note">${esc(t('boundary'))}</p>`,results,parameters:`<dl class="run-parameters">${params.map(([key,value])=>`<div><dt>${esc(t(key))}</dt><dd>${esc(value)}</dd></div>`).join('')}</dl>`,logs:`<div class="run-log">${logs}</div>`,files:files.length?`<div class="run-files">${files.map(([kind,id])=>`<button type="button" data-run-view="${kind==='Asset'?'library':'content'}"><strong>${kind}</strong><span>#${esc(id)}</span></button>`).join('')}</div>`:`<p>${esc(t('noFiles'))}</p>`};
    return `<section class="run-detail-tabs"><div class="run-tabs" role="tablist">${tabs.map(tab=>`<button type="button" role="tab" data-run-tab="${tab}" aria-selected="${activeTab===tab}">${esc(t(tab))}</button>`).join('')}</div><div class="run-tab-panel" role="tabpanel">${panels[activeTab]}</div></section>`;
  }
  function render(){
    const run=data,control=controls(run);
    root.innerHTML=`<header class="run-header"><button type="button" class="run-back" data-run-view="command">← ${esc(t('back'))}</button><div class="run-title"><span class="eyebrow">${esc(t('kicker'))} #${run.id}</span><h1 id="contentRunTitle">${esc(run.brief)}</h1><p>${esc(t('boundary'))}</p></div><div class="run-status"><span>${esc(t('status'))}</span><strong>${esc(label(run.status))}</strong></div></header><div class="run-controls">${control.items.map(action=>`<button type="button" class="button ${action==='cancel'?'danger':'secondary'}" data-run-control="${action}">${esc(t(action))}</button>`).join('')}${control.blocked?`<p>${esc(t('blocked'))}</p>`:''}</div>${overview(run)}${details(run)}<p class="run-freshness">${esc(t('updated'))}: ${esc(date(run.updated_at))}</p>`;
  }
  async function load(manual=false){
    clearTimeout(timer);const id=Number(document.body.dataset.contentRunId);if(!visible()||!id||busy)return;
    busy=true;view.setAttribute('aria-busy','true');if(!data)root.innerHTML=`<p class="content-run-state">${esc(t('loading'))}</p>`;
    try{data=await app().api('/api/content-runs/'+id);render();failed=false;}
    catch(error){if(!data)root.innerHTML=`<div class="content-run-state error"><p>${esc(t('error'))}</p><button class="button secondary" type="button" data-run-retry>${esc(t('retry'))}</button></div>`;if(!failed||manual)window.showError(error,{title:t('error'),context:'Content Run #'+id});failed=true;}
    finally{busy=false;view.setAttribute('aria-busy','false');if(visible())timer=setTimeout(load,8000);}
  }
  root.addEventListener('click',async event=>{
    const button=event.target.closest('button');if(!button)return;
    if(button.dataset.runRetry){load(true);return;}
    if(button.dataset.runTab){activeTab=button.dataset.runTab;render();return;}
    if(button.dataset.runView){window.navigateOperatorView?.(button.dataset.runView);return;}
    if(button.dataset.runControl){button.disabled=true;try{data=await app().api(`/api/content-runs/${data.id}/${button.dataset.runControl}`,{method:'POST'});render();}catch(error){window.showError(error,{title:t('error'),context:'Content Run #'+data.id});button.disabled=false;}}
  });
  function activate(){clearTimeout(timer);if(visible()){const id=Number(document.body.dataset.contentRunId);if(!data||data.id!==id){data=null;activeTab='overview';}load();}}
  window.addEventListener('contentos:viewchange',activate);window.addEventListener('contentos:workspacechange',()=>{data=null;activate();});document.addEventListener('visibilitychange',activate);window.addEventListener('contentos:localechange',()=>{if(data)render();});
})();
