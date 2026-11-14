/* Production Board: persisted artifacts; existing Content view and worker. */
const productionLabels={IDEA:'Pomysł',DRAFT:'Szkic',READY_FOR_APPROVAL:'Do akceptacji',APPROVED:'Zaakceptowane',TO_PRODUCE:'Do realizacji',IN_PRODUCTION:'W realizacji',MEDIA_RECEIVED:'Media otrzymane',EDITING:'Montaż / edycja',READY_FOR_REVIEW:'Gotowe do QA',QA_PENDING:'QA / Copy',REVIEW:'W Review',BLOCKED:'Zablokowane',REJECTED:'Odrzucone',CANCELLED:'Anulowane'};
const productionNext={DRAFT:'Dopracuj treść i przekaż do akceptacji.',READY_FOR_APPROVAL:'Sprawdź treść przed realizacją.',APPROVED:'Przekaż do realizacji.',TO_PRODUCE:'Nagraj / wykonaj zdjęcia i dołącz plik z Biblioteki.',IN_PRODUCTION:'Czeka na realizację i dołączenie medium.',MEDIA_RECEIVED:'Przejdź do montażu lub przygotuj FINAL_MEDIA do QA.',EDITING:'Dokończ edycję; gotowy plik powiąż z FINAL_MEDIA.',READY_FOR_REVIEW:'Przekaż finalne media do QA i Review.',QA_PENDING:'Trwa weryfikacja i przygotowanie copy.',REVIEW:'Decyzja publikacyjna czeka w Review.',BLOCKED:'Sprawdź przyczynę; dla przekazanych mediów utwórz nową wersję.'};
let productionItems=[];
let productionBusy=false;
let productionLoadVersion=0;

let contentRunItems=[];
let selectedContentRunId=null;
let selectedContentRunTab='outputs';

const contentRunStatusLabels={
  NEW:'Nowe',
  QUEUED:'W kolejce',
  RUNNING:'W toku',
  PAUSED:'Wstrzymane',
  DONE:'Zako\u0144czone',
  ERROR:'B\u0142\u0105d',
  WAITING_FOR_HUMAN:'Czeka na cz\u0142owieka',
  CANCELLED:'Anulowane'
};

function contentRunStatus(status){
  return contentRunStatusLabels[String(status||'').toUpperCase()]||status||'?';
}

function contentRunStage(stage){
  return {
    STRATEGY:'Strategia',
    ARTIFACT_PLAN:'Planowanie artefakt\u00f3w',
    HUMAN_PRODUCTION:'Produkcja',
    BLOCKED:'Zablokowane',
    CANCELLED:'Anulowane',
    REVIEW:'Review'
  }[String(stage||'').toUpperCase()]||stage||'\u2014';
}

function contentRunProgressValue(run){
  const jobs=run.jobs||[];
  if(String(run.status||'').toUpperCase()==='DONE')return 100;

  if(!jobs.length){
    return run.artifact_count&&run.requested_count
      ? Math.min(100,Math.round((run.artifact_count/run.requested_count)*100))
      : 0;
  }

  const terminal=jobs.filter(job=>
    ['DONE','FAILED','CANCELLED'].includes(String(job.status||'').toUpperCase())
  ).length;

  return Math.round((terminal/jobs.length)*100);
}

function contentRunArtifacts(run){
  const ids=new Set(run.production_artifact_ids||[]);
  return productionItems.filter(item=>ids.has(item.id));
}

function renderContentRunList(){
  const root=document.querySelector('#productionRuns');
  if(!root)return;

  if(!contentRunItems.length){
    selectedContentRunId=null;
    root.innerHTML='<div class="content-run-empty">Brak Content Run\u00f3w dla tego profilu.</div>';
    renderContentRunDetail(null);
    return;
  }

  if(!contentRunItems.some(run=>run.id===selectedContentRunId)){
    selectedContentRunId=contentRunItems[0].id;
  }

  root.innerHTML=contentRunItems.map(run=>{
    const selected=run.id===selectedContentRunId?' selected':'';
    const progress=contentRunProgressValue(run);

    return '<button type="button" class="content-run-list-item'+selected+'" data-content-run-id="'+run.id+'">'+
      '<span class="content-run-list-top"><strong>Run #'+run.id+'</strong><span>'+esc(contentRunStatus(run.status))+'</span></span>'+
      '<span class="content-run-list-brief">'+esc(run.brief||'Bez opisu')+'</span>'+
      '<span class="content-run-list-meta">'+
        esc(contentRunStage(run.current_stage))+' ? '+progress+'% ? '+
        (run.artifact_count||0)+'/'+(run.requested_count||0)+' wynik\u00f3w'+
      '</span>'+
    '</button>';
  }).join('');

  renderContentRunDetail(
    contentRunItems.find(run=>run.id===selectedContentRunId)
  );
}

function renderContentRunTab(run){
  const root=document.querySelector('#contentRunTabContent');
  if(!root||!run)return;

  const artifacts=contentRunArtifacts(run);

  if(selectedContentRunTab==='outputs'){
    root.innerHTML=artifacts.length
      ? '<div class="content-run-output-grid">'+artifacts.map(a=>
          '<article class="content-run-output-card">'+
            '<span>'+esc(a.artifact_type)+'</span>'+
            '<h4>'+esc(a.title)+'</h4>'+
            '<p>'+esc(productionLabels[a.status]||a.status)+' ? '+(a.assets||[]).length+' plik\u00f3w</p>'+
          '</article>'
        ).join('')+'</div>'
      : '<div class="content-run-empty">Ten run nie ma jeszcze gotowych artefakt\u00f3w.</div>';
    return;
  }

  if(selectedContentRunTab==='files'){
    const files=[];

    artifacts.forEach(a=>(a.assets||[]).forEach(asset=>{
      if(!files.some(row=>row.id===asset.id))files.push(asset);
    }));

    root.innerHTML=files.length
      ? '<div class="content-run-file-grid">'+files.map(asset=>
          '<article class="content-run-file-card">'+
            (asset.media_type==='image'
              ? '<img src="/api/assets/'+asset.id+'/preview" alt="">'
              : '')+
            '<div><strong>'+esc(asset.filename)+'</strong><span>'+esc(asset.media_type||'plik')+'</span></div>'+
          '</article>'
        ).join('')+'</div>'
      : '<div class="content-run-empty">Brak plik\u00f3w przypisanych do wynik\u00f3w tego runa.</div>';
    return;
  }

  if(selectedContentRunTab==='parameters'){
    const identity=run.identity_selection;

    root.innerHTML=
      '<dl class="content-run-parameters">'+
        '<div><dt>Brief</dt><dd>'+esc(run.brief||'?')+'</dd></div>'+
        '<div><dt>Typ wyniku</dt><dd>'+esc(run.output_type||'?')+'</dd></div>'+
        '<div><dt>Profil</dt><dd>'+esc((run.target_profile_ids||[]).join(', ')||'?')+'</dd></div>'+
        '<div><dt>Oczekiwana liczba</dt><dd>'+esc(run.requested_count??'?')+'</dd></div>'+
        '<div><dt>Utworzono</dt><dd>'+esc(fmtDate(run.created_at))+'</dd></div>'+
        '<div><dt>Ostatnia zmiana</dt><dd>'+esc(fmtDate(run.updated_at))+'</dd></div>'+
        '<div><dt>Identity</dt><dd>'+(identity?'Przypi\u0119ta do runa':'Brak')+'</dd></div>'+
      '</dl>';
    return;
  }

  const errors=run.errors||[];
  const jobs=run.jobs||[];

  root.innerHTML=
    '<div class="content-run-diagnostics">'+
      '<section><h4>Etapy wykonania</h4>'+
        (jobs.length
          ? '<div class="content-run-job-list">'+jobs.map(job=>
              '<div><span>'+esc(contentRunStage(job.type))+'</span>'+
              '<strong>'+esc(job.status)+'</strong>'+
              '<small class="developer-only">Job #'+job.id+'</small></div>'
            ).join('')+'</div>'
          : '<p>Brak danych o jobach.</p>')+
      '</section>'+
      '<section><h4>B\u0142\u0119dy</h4>'+
        (errors.length
          ? errors.map(error=>
              '<p class="production-blocker">'+
              esc(error.error||error.detail||'Nieznany b??d')+
              '</p>'
            ).join('')
          : '<p>Brak zg\u0142oszonych b\u0142\u0119d\u00f3w.</p>')+
      '</section>'+
    '</div>';
}

function renderContentRunDetail(run){
  const detail=document.querySelector('#contentRunDetail');
  const progress=document.querySelector('#contentRunProgress');
  const tabs=document.querySelector('#contentRunTabs');
  const tabContent=document.querySelector('#contentRunTabContent');

  if(!detail||!progress||!tabs||!tabContent)return;

  if(!run){
    detail.className='content-run-detail-empty';
    detail.innerHTML=
      '<span class="eyebrow">EXECUTION DETAIL</span>'+
      '<h3>Brak Content Run</h3>'+
      '<p>Utw\u00f3rz nowe zlecenie, aby zobaczy\u0107 jego przebieg.</p>';

    progress.hidden=true;
    tabs.hidden=true;
    tabContent.hidden=true;
    return;
  }

  const value=contentRunProgressValue(run);

  detail.className='content-run-detail-head';
  detail.innerHTML=
    '<div>'+
      '<span class="eyebrow">CONTENT RUN #'+run.id+'</span>'+
      '<h3>'+esc(run.brief||'Content Run')+'</h3>'+
      '<p>'+esc(contentRunStatus(run.status))+
      ' · aktualny etap: '+esc(contentRunStage(run.current_stage))+'</p>'+
    '</div>'+
    '<span class="content-run-status">'+esc(contentRunStatus(run.status))+'</span>';

  progress.hidden=false;
  progress.innerHTML=
    '<div class="content-run-progress-head">'+
      '<strong>Post\u0119p wykonania</strong><span>'+value+'%</span>'+
    '</div>'+
    '<div class="content-run-progress-track"><span style="width:'+value+'%"></span></div>'+
    '<div class="content-run-progress-stats">'+
      '<span><strong>'+(run.artifact_count||0)+'</strong> wynik\u00f3w</span>'+
      '<span><strong>'+(run.gap_count||0)+'</strong> brak\u00f3w</span>'+
      '<span><strong>'+(run.errors||[]).length+'</strong> b\u0142\u0119d\u00f3w</span>'+
    '</div>';

  tabs.hidden=false;
  tabContent.hidden=false;

  tabs.querySelectorAll('[data-content-run-tab]').forEach(btn=>{
    btn.classList.toggle(
      'active',
      btn.dataset.contentRunTab===selectedContentRunTab
    );
  });

  renderContentRunTab(run);
}

function productionMessage(message){const root=document.querySelector('#productionMessage');if(root)root.textContent=message;}
async function loadProduction(force=false){
  const profileId=state.profileId;
  const root=document.querySelector('#productionBoard');if(!root)return;
  const editing=()=>root.dataset.profileId===profileId&&(root.querySelector('details[open] [data-production-text]')||[...root.querySelectorAll('details[open] input,details[open] select')].some(field=>field.value));
  if(!force&&(productionBusy||editing()))return;
  const version=++productionLoadVersion;
  try{
    const [items,runs]=await Promise.all([api('/api/production/artifacts?profile_id='+encodeURIComponent(profileId)),api('/api/content-runs')]);
    if(state.profileId!==profileId||version!==productionLoadVersion||(!force&&(productionBusy||editing())))return;
    const openIds=!force&&root.dataset.profileId===profileId?[...root.querySelectorAll('details[open]')].map(detail=>detail.closest('[data-artifact-id]').dataset.artifactId):[];
    productionItems=items;
    root.dataset.profileId=profileId;
    contentRunItems=runs.filter(
      r=>r.target_profile_ids?.includes(profileId)&&
      r.output_type!=='SOCIAL_POST_CANDIDATE'
    );
    renderContentRunList();
    const states=Object.keys(productionLabels).filter(status=>items.some(a=>a.status===status));
    root.innerHTML=states.length?states.map(status=>'<section class="production-column"><h3>'+esc(productionLabels[status]||status)+' <small>'+items.filter(a=>a.status===status).length+'</small></h3>'+items.filter(a=>a.status===status).map(a=>{
      const shots=(a.payload.shots||[]).map(s=>'<li><strong>'+esc(s.subject)+'</strong> '+esc(s.action||'')+' · '+esc(s.duration||'')+' s</li>').join('');
      const identity=a.identity;
      const legacy=a.production_spec.identity_ref;
      const options=(a.allowed_transitions||[]).map(s=>'<option value="'+s+'">'+esc(productionLabels[s]||s)+'</option>').join('');
      const assets=(state.assets||[]).map(asset=>'<option value="'+asset.id+'">'+esc(asset.filename)+'</option>').join('');
      return '<article class="production-artifact" data-artifact-id="'+a.id+'"><h4>'+esc(a.title)+'</h4><p>'+esc(a.artifact_type)+' · '+esc(a.profile_name)+' · '+(a.session_id?'Content Run #'+a.session_id:'Dodano ręcznie')+(a.campaign_id?' · Kampania #'+a.campaign_id:'')+'</p><p>'+esc(fmtDate(a.updated_at))+' · Media: '+a.assets.length+(a.parent_id?' · Na podstawie #'+a.parent_id:'')+'</p>'+
        (a.post_id?'<p>Przekazano do dystrybucji · Post #'+a.post_id+'</p>':a.review_status==='REJECTED'?'<p>Odrzucono w Review. Historia produkcji pozostaje zachowana.</p>':productionNext[a.status]?'<p>'+esc(productionNext[a.status])+'</p>':'')+
        (a.blocker?'<p class="production-blocker">'+esc(a.blocker)+'</p>':'')+
        '<details><summary>Treść i kolejne działania</summary><p class="production-text">'+esc(a.payload.text||'Media wymagają realizacji i weryfikacji.')+'</p>'+(shots?'<ol>'+shots+'</ol>':'')+
        (identity?'<p>Postać: '+esc(identity.display_name||'#'+identity.id)+' · v'+identity.revision+' · '+(identity.selection_blockers.length?esc(identity.selection_blockers.join(', ')):'konfiguracja bez weryfikacji wykonania')+'</p>':legacy?'<p>Historyczne odniesienie: '+esc(legacy.id||legacy.identity_id||'nierozwiązane')+' · nie jest autoryzacją</p>':'')+
        (a.assets.length?'<p>'+a.assets.map(asset=>esc(asset.filename)).join(', ')+'</p>':'')+
        (a.origin==='identity_still'?a.assets.filter(asset=>asset.media_type==='image').map(asset=>'<img class="production-still-preview" src="/api/assets/'+asset.id+'/preview" alt="Wygenerowany obraz — wymaga QA i Review">').join(''):'')+
        (a.generation?'<p>Generowanie: '+esc(a.generation.status)+' · '+esc(a.generation.phase||'')+'</p>'+(a.generation.error?'<p class="production-blocker">'+esc(a.generation.error)+'</p>':''):'')+
        ((a.still_attempts||[]).length?'<p>Próby generowania: '+a.still_attempts.length+'/3 · '+a.still_attempts.map(r=>'Wynik #'+r.artifact_id+': '+esc(r.status)+(r.phase==='UNKNOWN'?' — sprawdź potwierdzenia Comfy':'' )).join(', ')+'</p>':'')+
        (a.can_generate_still?'<button type="button" data-production-action="generateStill" data-id="'+a.id+'">Wygeneruj obraz z wybraną postacią</button>':'')+
        (['IDEA','DRAFT'].includes(a.status)?'<label>Postać<select data-production-identity>'+characterOptions(identity?'CURRENT':'NONE',identity)+'</select></label><label>Treść<textarea data-production-text>'+esc(a.payload.text||'')+'</textarea></label><button type="button" data-production-action="save" data-id="'+a.id+'">Zapisz szkic</button>':'')+
        (options?'<label>Następny stan<select data-production-status><option value="">Wybierz następny krok</option>'+options+'</select></label><label>Powód blokady (jeśli dotyczy)<input data-production-blocker></label><button type="button" data-production-action="transition" data-id="'+a.id+'">Zmień stan</button>':'')+
        (!a.slot_id&&!['READY_FOR_REVIEW','QA_PENDING','REVIEW','CANCELLED','REJECTED'].includes(a.status)?'<label>Powiąż materiał z Biblioteki<select data-production-asset><option value="">Wybierz plik</option>'+assets+'</select></label><button type="button" data-production-action="attach" data-id="'+a.id+'">Dołącz medium</button>':'')+
        '<button type="button" data-production-action="derive" data-id="'+a.id+'">Przygotuj finalne medium</button>'+
        (a.status==='READY_FOR_REVIEW'?'<button type="button" data-production-action="review" data-id="'+a.id+'">Przekaż do QA / Review</button>':'')+
        (a.slot_id?'<p>QA / Review: '+esc(a.review_status||'Oczekuje')+'</p>':'')+'</details></article>';
    }).join('')+'</section>').join(''):'<p>Brak artefaktów. Zleć scenariusze lub dodaj własny szkic. Akceptacja materiału produkcyjnego nie jest zgodą na publikację.</p>';
    for(const id of openIds){const details=root.querySelector('[data-artifact-id="'+id+'"] details');if(details)details.open=true;}
  }catch(error){productionMessage(error.message||String(error));}
}
async function productionCreate(mode,parent=null){
  if(productionBusy)return;
  if(charactersProfile!==state.profileId){productionMessage('Trwa wczytywanie dostępności postaci.');return;}
  const brief=document.querySelector('#productionBrief').value.trim();
  const type=document.querySelector('#productionType').value;
  if(!brief){productionMessage('Opisz materiał lub wpisz treść szkicu.');return;}
  productionBusy=true;
  try{
    if(mode==='run'){
      const count=Number(document.querySelector('#productionCount').value);
      const result=await api('/api/content-runs',{method:'POST',body:JSON.stringify({target_profile_ids:[state.profileId],brief,target_count:count,horizon_days:30,output_type:type,production_spec:characterSelection(document.querySelector('#productionIdentity').value),request_key:crypto.randomUUID()})});
      productionMessage('Zlecenie #'+result.id+' zapisane. Wynik pojawi się tutaj; zależy od dostępności lokalnego modelu.');
    }else{
      await api('/api/production/artifacts',{method:'POST',body:JSON.stringify({profile_id:state.profileId,artifact_key:crypto.randomUUID(),artifact_type:parent?'FINAL_MEDIA':type,title:brief.slice(0,90),payload:{text:brief},production_spec:characterSelection(document.querySelector('#productionIdentity').value),...(parent?{parent_id:parent.id,content_item_id:parent.content_item_id,production_spec:parent.production_spec}:{})})});
      productionMessage(parent?'Dodano pochodny FINAL_MEDIA. Dołącz gotowy plik i przeprowadź go przez realizację oraz QA.':'Zapisano szkic.');
    }
    await loadProduction(true);
  }catch(error){productionMessage(error.message||String(error));}
  finally{productionBusy=false;}
}
async function productionAction(event){
  const button=event.target.closest('[data-production-action]');if(!button||productionBusy)return;
  const row=productionItems.find(a=>a.id===Number(button.dataset.id));if(!row||row.profile_id!==state.profileId)return;
  const action=button.dataset.productionAction,card=button.closest('.production-artifact');
  if(action==='derive'){
    document.querySelector('#productionBrief').value=row.title+' — finalne medium';
    await productionCreate('manual',row);return;
  }
  productionBusy=true;
  try{
    const base='/api/production/artifacts/'+row.id;
    if(action==='save'){
      const choice=card.querySelector('[data-production-identity]').value;
      const spec=choice==='CURRENT'?row.production_spec:{...row.production_spec,...characterSelection(choice),identity_snapshot:null,identity_revision:null};
      await api(base,{method:'PATCH',body:JSON.stringify({revision:row.revision,title:row.title,payload:{...row.payload,text:card.querySelector('[data-production-text]').value},production_spec:spec})});
    }
    if(action==='transition'){
      const status=card.querySelector('[data-production-status]').value;
      if(!status)throw new Error('Wybierz następny krok.');
      await api(base+'/transition',{method:'POST',body:JSON.stringify({revision:row.revision,status,blocker:card.querySelector('[data-production-blocker]').value})});
    }
    if(action==='attach'){
      const id=card.querySelector('[data-production-asset]').value;
      if(!id)throw new Error('Wybierz materiał z Biblioteki.');
      await api(base+'/assets/'+id,{method:'POST'});
    }
    if(action==='generateStill'){const child=await api(base+'/generate-still',{method:'POST',body:JSON.stringify({request_key:'still-'+((row.still_attempts||[]).length+1)})});productionMessage('Zlecono generowanie. Wynik #'+child.id+' pojawi się jako osobny artefakt i przejdzie QA / Review.');}
    if(action==='review')await api(base+'/review',{method:'POST',body:JSON.stringify({})});
    if(action!=='generateStill')productionMessage('Zapisano. QA i akceptacja publikacji pozostają osobnymi etapami.');
    await loadProduction(true);
  }catch(error){productionMessage(error.message||String(error));}
  finally{productionBusy=false;}
}
document.addEventListener('DOMContentLoaded',()=>{
  document.querySelector('#productionGenerate')?.addEventListener('click',()=>productionCreate('run'));
  document.querySelector('#productionCreate')?.addEventListener('click',()=>productionCreate('manual'));
  document.querySelector('#productionBoard')?.addEventListener('click',productionAction);

  document.querySelector('#productionRuns')?.addEventListener('click',event=>{
    const button=event.target.closest('[data-content-run-id]');
    if(!button)return;

    selectedContentRunId=Number(button.dataset.contentRunId);
    renderContentRunList();
  });

  document.querySelector('#contentRunTabs')?.addEventListener('click',event=>{
    const button=event.target.closest('[data-content-run-tab]');
    if(!button)return;

    selectedContentRunTab=button.dataset.contentRunTab;

    renderContentRunDetail(
      contentRunItems.find(run=>run.id===selectedContentRunId)
    );
  });
});
setInterval(()=>{if(document.querySelector('#contentView')?.classList.contains('active')&&!productionBusy)loadProduction();},5000);
