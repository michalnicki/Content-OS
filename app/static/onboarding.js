/* Commercial onboarding: browser-safe UI over the existing C1/C2 services. */
(()=>{
  const PROVIDERS={
    instagram:{label:'Instagram',detail:'Publikuj i analizuj treści na Instagramie.',caps:['analytics','publish']},
    facebook:{label:'Facebook',detail:'Połącz stronę Facebook niezależnie od Instagrama.',caps:['analytics','publish']},
    ads:{label:'Ads',detail:'Odczytuj wyniki reklam lub przygotuj zarządzanie kampaniami.',caps:['ads_read','ads_write']},
  };
  const CAPABILITIES={
    analytics:['Analizuj wyniki','Zobacz, które treści działają najlepiej.'],
    publish:['Publikuj treści','Wysyłaj zaakceptowane treści do wybranych kont.'],
    ads_read:['Odczytuj wyniki reklam','Porównuj koszty i rezultaty kampanii.'],
    ads_write:['Zarządzaj reklamami','Przygotuj kontrolowane działania reklamowe.'],
  };
  const TYPES={creator:['Creator','Twórca lub profil ekspercki.'],brand:['Marka','Komunikacja jednej marki.'],personal:['Osobisty','Profil osobisty lub zawodowy.'],"agency-client":['Klient agencji','Oddzielny profil klienta.']};
  const statusLabel={connected:'Połączone',disconnected:'Niepołączone',connecting:'Łączenie',error:'Wymaga uwagi',reauth_required:'Połącz ponownie'};
  const c=()=>window.contentOS;
  const esc=value=>String(value||'').replace(/[&<>'"]/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[ch]));
  let model={step:1,workspaceId:'',profileId:'',profileType:'brand',capabilities:['analytics','publish'],connections:[]};

  function root(){return document.querySelector('#onboardingRoot');}
  function modal(){return document.querySelector('#onboardingModal');}
  function selectedProfile(){return c().state.profiles.find(row=>row.id===model.profileId);}
  function title(){return ['Workspace','Profil','Zakres','Konta','Gotowe'][model.step-1];}
  function progress(){return '<div class="onboarding-progress">'+[1,2,3,4,5].map(step=>'<span class="'+(step===model.step?'active':step<model.step?'done':'')+'">'+step+'</span>').join('')+'</div>';}
  function controls(back,next,disabled=false){return '<div class="onboarding-actions">'+(back?'<button class="button secondary" data-onboarding-back>Wstecz</button>':'<span></span>')+'<button class="button primary" data-onboarding-next '+(disabled?'disabled':'')+'>'+next+'</button></div>';}

  function render(){
    const area=root(); if(!area)return;
    const bodies={1:workspaceStep,2:profileStep,3:capabilitiesStep,4:connectionsStep,5:readyStep};
    area.innerHTML='<header class="onboarding-head"><span class="eyebrow">CONTENT OS SETUP</span><h2 id="onboardingTitle">'+title()+'</h2><p>Krótka konfiguracja bez ustawień technicznych.</p>'+progress()+'</header>'+bodies[model.step]();
    bind();
  }

  function workspaceStep(){
    const options=c().state.workspaces.map(row=>'<option value="'+esc(row.id)+'" '+(row.id===model.workspaceId?'selected':'')+'>'+esc(row.name)+'</option>').join('');
    return '<div class="onboarding-body"><div class="onboarding-choice"><label for="onboardingWorkspaceSelect">Wybierz workspace</label><select id="onboardingWorkspaceSelect">'+options+'</select><p>Workspace oddziela dane, profile i połączone konta.</p></div><div class="onboarding-divider"><span>lub</span></div><div class="onboarding-choice"><label for="onboardingWorkspaceName">Utwórz nowy workspace</label><div class="onboarding-inline"><input id="onboardingWorkspaceName" maxlength="120" placeholder="np. Studio North"><button id="onboardingCreateWorkspace" class="button secondary">Utwórz</button></div></div>'+controls(false,'Dalej',!c().state.workspaces.length)+'</div>';
  }
  function profileStep(){
    const cards=Object.entries(TYPES).map(([key,row])=>'<button type="button" class="onboarding-type '+(model.profileType===key?'selected':'')+'" data-profile-type="'+key+'"><strong>'+row[0]+'</strong><span>'+row[1]+'</span></button>').join('');
    const existing=c().state.profiles.map(row=>'<option value="'+esc(row.id)+'" '+(row.id===model.profileId?'selected':'')+'>'+esc(row.name)+' · '+esc(row.profile_type)+'</option>').join('');
    return '<div class="onboarding-body"><div class="onboarding-choice"><label for="onboardingProfileSelect">Wybierz istniejący profil</label><select id="onboardingProfileSelect"><option value="">Utworzę nowy profil</option>'+existing+'</select></div><div class="onboarding-divider"><span>lub</span></div><div class="onboarding-choice"><label for="onboardingProfileName">Nazwa nowego profilu</label><input id="onboardingProfileName" maxlength="120" placeholder="np. Studio North" value=""><p>Typ profilu</p><div class="onboarding-type-grid">'+cards+'</div></div>'+controls(true,'Dalej')+'</div>';
  }
  function capabilitiesStep(){
    const cards=Object.entries(CAPABILITIES).map(([key,row])=>'<label class="onboarding-capability '+(model.capabilities.includes(key)?'selected':'')+'"><input type="checkbox" value="'+key+'" '+(model.capabilities.includes(key)?'checked':'')+'><span><strong>'+row[0]+'</strong><small>'+row[1]+'</small></span></label>').join('');
    return '<div class="onboarding-body"><p class="onboarding-intro">Wybierz, co Content OS ma przygotować dla tego profilu. Zawsze możesz to zmienić później.</p><div class="onboarding-capability-grid">'+cards+'</div>'+controls(true,'Wybierz konta',!model.capabilities.length)+'</div>';
  }
  function connectionCard(key,meta){
    const row=model.connections.find(item=>item.provider===key);
    const grants=model.capabilities.filter(cap=>meta.caps.includes(cap));
    const status=row?.status||'disconnected';
    const recovery=['error','reauth_required','disconnected'].includes(status);
    const action=!grants.length?'<span class="onboarding-muted">Nie wybrano funkcji dla tego konta.</span>':status==='connected'?'<span class="onboarding-connected">✓ Konto gotowe</span>':'<button class="button '+(recovery?'primary':'secondary')+'" data-connect-provider="'+key+'" '+(status==='connecting'?'disabled':'')+'>'+((status==='error'||status==='reauth_required')?'Połącz ponownie':'Połącz '+meta.label)+'</button>';
    const detail=row?.last_error?friendlyError(row.last_error):meta.detail;
    return '<article class="onboarding-connection '+status+'"><div class="onboarding-connection-head"><div><span class="eyebrow">'+meta.label+'</span><h3>'+meta.label+'</h3></div><span class="integration-state '+(status==='connected'?'ok':status==='connecting'?'ready':'')+'">'+statusLabel[status]+'</span></div><p>'+esc(detail)+'</p><div class="onboarding-grants">'+grants.map(cap=>'<span>'+esc(CAPABILITIES[cap][0])+'</span>').join('')+'</div><div class="onboarding-connection-action">'+action+'</div></article>';
  }
  function connectionsStep(){
    return '<div class="onboarding-body"><p class="onboarding-intro">Połącz tylko konta, których chcesz używać. Każde pozostaje osobnym połączeniem.</p><div class="onboarding-connection-grid">'+Object.entries(PROVIDERS).map(([key,meta])=>connectionCard(key,meta)).join('')+'</div><p class="onboarding-footnote">Nie prosimy o klucze aplikacji ani ustawienia techniczne.</p>'+controls(true,'Sprawdź gotowość')+'</div>';
  }
  function readyStep(){
    const profile=selectedProfile(); const workspace=c().state.workspaces.find(row=>row.id===model.workspaceId);
    const rows=Object.entries(PROVIDERS).map(([key,meta])=>{const row=model.connections.find(item=>item.provider===key);return '<li><span>'+meta.label+'</span><strong class="'+(row?.status==='connected'?'ok':'')+'">'+statusLabel[row?.status||'disconnected']+'</strong></li>';}).join('');
    const connected=model.connections.filter(row=>row.status==='connected').length;
    const action=connected?'Możesz wejść do dashboardu.':'Możesz wejść do dashboardu i połączyć konta później w Systemie.';
    return '<div class="onboarding-body"><div class="onboarding-ready"><span class="onboarding-ready-icon">✓</span><div><span class="eyebrow">GOTOWOŚĆ</span><h3>'+esc(action)+'</h3><p>Wybrane ustawienia pozostają w tym workspace.</p></div></div><dl class="onboarding-summary"><div><dt>Workspace</dt><dd>'+esc(workspace?.name||'—')+'</dd></div><div><dt>Profil</dt><dd>'+esc(profile?.name||'—')+' · '+esc(TYPES[profile?.profile_type]?.[0]||profile?.profile_type||'—')+'</dd></div><div><dt>Zakres</dt><dd>'+model.capabilities.map(cap=>esc(CAPABILITIES[cap][0])).join(', ')+'</dd></div></dl><ul class="onboarding-status-list">'+rows+'</ul>'+controls(true,'Przejdź do dashboardu')+'</div>';
  }
  function friendlyError(error){return /reauthorization/i.test(error)?'Połączenie wymaga ponownego potwierdzenia.':'Nie udało się dokończyć połączenia. Spróbuj ponownie.';}

  async function refreshConnections(){
    if(!model.profileId)return;
    model.connections=await c().api('/api/provider-connections?profile_id='+encodeURIComponent(model.profileId));
  }
  async function selectWorkspace(){
    const selected=document.querySelector('#onboardingWorkspaceSelect')?.value;
    if(!selected)return;
    model.workspaceId=selected; c().state.workspaceId=selected;
    c().state.profiles=await c().api('/api/profiles');
    model.profileId=c().state.profiles[0]?.id||'';
    model.step=2; render();
  }
  async function createWorkspace(){
    const name=document.querySelector('#onboardingWorkspaceName')?.value.trim();
    if(!name){c().toast('Wpisz nazwę workspace');return;}
    try{
      const workspace=await c().api('/api/onboarding/workspaces',{method:'POST',body:JSON.stringify({name})});
      c().state.workspaces=await c().api('/api/onboarding/workspaces');
      model.workspaceId=workspace.id; c().state.workspaceId=workspace.id; c().state.profiles=[]; model.profileId=''; model.step=2; render();
    }catch(error){c().toast(error.message||'Nie udało się utworzyć workspace');}
  }
  async function selectOrCreateProfile(){
    const existing=document.querySelector('#onboardingProfileSelect')?.value;
    if(existing){model.profileId=existing; model.step=3; render();return;}
    const name=document.querySelector('#onboardingProfileName')?.value.trim();
    if(!name){c().toast('Wpisz nazwę profilu lub wybierz istniejący');return;}
    try{
      const profile=await c().api('/api/onboarding/profiles',{method:'POST',body:JSON.stringify({name,profile_type:model.profileType})});
      c().state.profiles=await c().api('/api/profiles'); model.profileId=profile.id; model.step=3; render();
    }catch(error){c().toast(error.message||'Nie udało się utworzyć profilu');}
  }
  async function connect(key){
    const grants=model.capabilities.filter(cap=>PROVIDERS[key].caps.includes(cap));
    if(!grants.length){c().toast('Najpierw wybierz funkcję dla tego konta');return;}
    try{
      const existing=model.connections.find(row=>row.provider===key);
      const started=existing
        ? await c().api('/api/provider-connections/'+existing.id+'/reconnect',{method:'POST',body:JSON.stringify({capabilities:grants})})
        : await c().api('/api/provider-connections/connect',{method:'POST',body:JSON.stringify({profile_id:model.profileId,provider:key,capabilities:grants})});
      await c().api(started.authorization_url);
      await refreshConnections(); render();
    }catch(error){c().toast(error.message||'Nie udało się połączyć konta');await refreshConnections();render();}
  }
  async function finish(){
    c().state.profileId=model.profileId;
    const select=document.querySelector('#profileSelect'); if(select){select.innerHTML=c().state.profiles.map(row=>'<option value="'+esc(row.id)+'">'+esc(row.name)+'</option>').join('');select.value=model.profileId;}
    modal().hidden=true; location.hash=''; c().switchView('dashboard');
    await c().refresh(); await c().loadChat(); await c().loadIntegrations(); await c().loadProfilePolicy();
  }
  function bind(){
    document.querySelector('#onboardingCreateWorkspace')?.addEventListener('click',createWorkspace);
    document.querySelectorAll('[data-profile-type]').forEach(button=>button.addEventListener('click',()=>{model.profileType=button.dataset.profileType;render();}));
    document.querySelectorAll('[data-connect-provider]').forEach(button=>button.addEventListener('click',()=>connect(button.dataset.connectProvider)));
    document.querySelector('[data-onboarding-back]')?.addEventListener('click',()=>{model.step=Math.max(1,model.step-1);render();});
    document.querySelector('[data-onboarding-next]')?.addEventListener('click',async()=>{
      if(model.step===1)return selectWorkspace();
      if(model.step===2)return selectOrCreateProfile();
      if(model.step===3){model.capabilities=[...document.querySelectorAll('.onboarding-capability input:checked')].map(input=>input.value);if(!model.capabilities.length){c().toast('Wybierz przynajmniej jedną funkcję');return;}model.step=4;await refreshConnections();return render();}
      if(model.step===4){model.step=5;await refreshConnections();return render();}
      return finish();
    });
  }
  window.openOnboarding=async()=>{
    model={step:1,workspaceId:c().state.workspaceId,profileId:c().state.profileId,profileType:c().state.profiles.find(row=>row.id===c().state.profileId)?.profile_type||'brand',capabilities:['analytics','publish'],connections:[]};
    try{c().state.workspaces=await c().api('/api/onboarding/workspaces');}catch(error){c().toast(error.message||'Nie udało się wczytać workspace');return;}
    modal().hidden=false; render();
  };
  document.querySelector('#onboardingClose')?.addEventListener('click',()=>{modal().hidden=true;location.hash='';});
})();
