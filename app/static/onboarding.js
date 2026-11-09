/* Content OS onboarding v2: profile + brand + provider/resource setup. */
(()=>{
  const PROVIDERS={
    instagram:{label:'Instagram',detail:'Połącz konto i wybierz konkretny profil.',caps:['analytics','publish']},
    facebook:{label:'Facebook',detail:'Połącz Meta i wybierz konkretną stronę.',caps:['analytics','publish']},
    ads:{label:'Ads',detail:'Wybierz konto reklamowe dla tego profilu.',caps:['ads_read','ads_write']},
  };
  const CAPABILITIES={
    analytics:['Analizuj wyniki','Content OS pobiera wyniki i uczy się, co działa.'],
    publish:['Publikuj treści','Publikacja zatwierdzonych treści do wybranych kont.'],
    ads_read:['Odczytuj wyniki reklam','Porównuj organic i paid w jednym systemie.'],
    ads_write:['Zarządzaj reklamami','Kontrolowane działania reklamowe po dodatkowym włączeniu.'],
  };
  const TYPES={
    creator:['Creator','Twórca lub profil ekspercki.'],
    brand:['Marka','Komunikacja jednej marki.'],
    personal:['Osobisty','Profil osobisty lub zawodowy.'],
    "agency-client":['Klient agencji','Oddzielny profil klienta.'],
  };
  const CATEGORIES=['Gastronomia','Beauty','Technologia','Foto / Video','E-commerce','Usługi','Nieruchomości','Automotive','Creator','Inne'];
  const FONTS=['Manrope','Inter','DM Sans','Poppins','Montserrat','Playfair Display','Lora','Space Grotesk'];
  const statusLabel={connected:'Połączone',disconnected:'Niepołączone',connecting:'Łączenie',error:'Wymaga uwagi',reauth_required:'Połącz ponownie'};
  const c=()=>window.contentOS;
  const esc=value=>String(value||'').replace(/[&<>'"]/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&#39;','"':'&quot;'}[ch]));
  const initialBrand=()=>({
    category:'',website_url:'',tagline:'',primary_color:'#F2A07B',secondary_color:'#1E252B',
    accent_color:'#C9F27B',heading_font:'Manrope',body_font:'Inter',brand_voice:'',logo_path:'',source:'manual'
  });
  let existingConnectionMode=false;
  let model={step:1,workspaceId:'',profileId:'',profileType:'brand',profileName:'',profileDescription:'',capabilities:['analytics','publish'],connections:[],resources:{},brand:initialBrand()};

  function root(){return document.querySelector('#onboardingRoot');}
  function modal(){return document.querySelector('#onboardingModal');}
  function selectedProfile(){return c().state.profiles.find(row=>row.id===model.profileId);}
  function title(){return ['Workspace','Nowy profil','Brand Kit','Zakres','Konta','Gotowe'][model.step-1];}
  function progress(){return '<div class="onboarding-progress onboarding-progress-six">'+[1,2,3,4,5,6].map(step=>'<span class="'+(step===model.step?'active':step<model.step?'done':'')+'">'+step+'</span>').join('')+'</div>';}
  function controls(back,next,disabled=false){return '<div class="onboarding-actions">'+(back?'<button class="button secondary" data-onboarding-back>Wstecz</button>':'<span></span>')+'<button class="button primary" data-onboarding-next '+(disabled?'disabled':'')+'>'+next+'</button></div>';}

  function render(){
    const area=root(); if(!area)return;
    const bodies={1:workspaceStep,2:profileStep,3:brandStep,4:capabilitiesStep,5:connectionsStep,6:readyStep};
    area.innerHTML='<header class="onboarding-head"><span class="eyebrow">'+(existingConnectionMode?'KONTA I INTEGRACJE':'CONTENT OS SETUP')+'</span><h2 id="onboardingTitle">'+(existingConnectionMode?'Połączenia: '+esc(model.profileName):title())+'</h2><p>'+(existingConnectionMode?'Zmieniasz wyłącznie połączenia. Brand Kit i strategia pozostają bez zmian.':'Konfiguracja profilu bez tokenów, ID kont i ustawień developerskich.')+'</p>'+(existingConnectionMode?'':progress())+'</header>'+bodies[model.step]();
    bind();
  }

  function workspaceStep(){
    const options=c().state.workspaces.map(row=>'<option value="'+esc(row.id)+'" '+(row.id===model.workspaceId?'selected':'')+'>'+esc(row.name)+'</option>').join('');
    return '<div class="onboarding-body"><div class="onboarding-choice"><label>Workspace</label><select id="onboardingWorkspaceSelect">'+options+'</select><p>Workspace oddziela profile, dane i integracje.</p></div><div class="onboarding-divider"><span>lub</span></div><div class="onboarding-choice"><label>Nowy workspace</label><div class="onboarding-inline"><input id="onboardingWorkspaceName" maxlength="120" placeholder="np. Studio North"><button id="onboardingCreateWorkspace" class="button secondary">Utwórz</button></div></div>'+controls(false,'Dalej',!c().state.workspaces.length)+'</div>';
  }

  function profileStep(){
    const cards=Object.entries(TYPES).map(([key,row])=>'<button type="button" class="onboarding-type '+(model.profileType===key?'selected':'')+'" data-profile-type="'+key+'"><strong>'+row[0]+'</strong><span>'+row[1]+'</span></button>').join('');
    const existing=c().state.profiles.map(row=>'<option value="'+esc(row.id)+'">'+esc(row.name)+' · '+esc(row.profile_type)+'</option>').join('');
    return '<div class="onboarding-body"><div class="onboarding-choice"><label>Utwórz nowy profil</label><input id="onboardingProfileName" maxlength="120" placeholder="Nazwa marki / profilu" value="'+esc(model.profileName)+'"><textarea id="onboardingProfileDescription" rows="3" placeholder="Co robicie, dla kogo i co ma wyróżniać komunikację?">'+esc(model.profileDescription)+'</textarea><p>Typ profilu</p><div class="onboarding-type-grid">'+cards+'</div></div><div class="onboarding-divider"><span>lub</span></div><div class="onboarding-choice"><label>Konfiguruj istniejący profil</label><select id="onboardingProfileSelect"><option value="">— wybierz —</option>'+existing+'</select></div>'+controls(true,'Brand Kit')+'</div>';
  }

  function brandStep(){
    const categories=CATEGORIES.map(x=>'<option '+(model.brand.category===x?'selected':'')+'>'+x+'</option>').join('');
    const fontOptions=value=>FONTS.map(x=>'<option '+(value===x?'selected':'')+'>'+x+'</option>').join('');
    return '<div class="onboarding-body"><div class="brand-kit-grid">'+
      '<div class="brand-kit-fields"><label>Kategoria<select id="brandCategory"><option value="">Wybierz kategorię</option>'+categories+'</select></label>'+
      '<label>Strona www<input id="brandWebsite" placeholder="https://..." value="'+esc(model.brand.website_url)+'"></label>'+
      '<label>Tagline<input id="brandTagline" placeholder="Krótki claim marki" value="'+esc(model.brand.tagline)+'"></label>'+
      '<div class="brand-color-row"><label>Primary<input id="brandPrimary" type="color" value="'+esc(model.brand.primary_color)+'"></label><label>Secondary<input id="brandSecondary" type="color" value="'+esc(model.brand.secondary_color)+'"></label><label>Accent<input id="brandAccent" type="color" value="'+esc(model.brand.accent_color)+'"></label></div>'+
      '<div class="brand-font-row"><label>Nagłówki<select id="brandHeadingFont">'+fontOptions(model.brand.heading_font)+'</select></label><label>Tekst<select id="brandBodyFont">'+fontOptions(model.brand.body_font)+'</select></label></div>'+
      '<label>Tone of voice<textarea id="brandVoice" rows="4" placeholder="Jak marka ma mówić?">'+esc(model.brand.brand_voice)+'</textarea></label>'+
      '<label>Logo / ścieżka lub URL<input id="brandLogo" placeholder="Możesz dodać później" value="'+esc(model.brand.logo_path)+'"></label>'+
      '<button id="brandSuggestBtn" class="button secondary" type="button">Nie mam brandu · zaproponuj</button></div>'+
      '<div class="brand-preview" style="--brand-primary:'+esc(model.brand.primary_color)+';--brand-secondary:'+esc(model.brand.secondary_color)+';--brand-accent:'+esc(model.brand.accent_color)+'"><span class="eyebrow">PODGLĄD</span><div class="brand-preview-card"><small>'+esc(model.brand.category||'Twoja kategoria')+'</small><h3 style="font-family:'+esc(model.brand.heading_font)+'">'+esc(model.profileName||selectedProfile()?.name||'Twoja marka')+'</h3><p style="font-family:'+esc(model.brand.body_font)+'">'+esc(model.brand.tagline||'Spójny system wizualny dla wszystkich formatów.')+'</p><button>Przykładowe CTA</button></div></div></div>'+controls(true,'Integracje i zakres')+'</div>';
  }

  function capabilitiesStep(){
    const cards=Object.entries(CAPABILITIES).map(([key,row])=>'<label class="onboarding-capability '+(model.capabilities.includes(key)?'selected':'')+'"><input type="checkbox" value="'+key+'" '+(model.capabilities.includes(key)?'checked':'')+'><span><strong>'+row[0]+'</strong><small>'+row[1]+'</small></span></label>').join('');
    return '<div class="onboarding-body"><p class="onboarding-intro">Wybierz, co ten profil ma robić. Podłączymy tylko potrzebne uprawnienia.</p><div class="onboarding-capability-grid">'+cards+'</div>'+controls(true,'Połącz konta',!model.capabilities.length)+'</div>';
  }

  function resourcePicker(row){
    if(!row||row.status!=='connected')return '';
    const resources=model.resources[row.id]||[];
    if(!resources.length)return '<div class="onboarding-resource-empty">Brak wykrytych zasobów lub provider nie wymaga wyboru.</div>';
    const selected=row.metadata?.selected_resource_id||'';
    const search=resources.length>6
      ? '<input class="onboarding-resource-search" data-resource-search="'+row.id+'" placeholder="Szukaj strony po nazwie lub kategorii">'
      : '';
    const cards=resources.map(r=>{
      const haystack=(String(r.label||'')+' '+String(r.metadata?.category||'')+' '+String(r.resource_type||'')).toLowerCase();
      return '<label class="onboarding-resource '+(selected===r.id?'selected':'')+'" data-resource-row="'+row.id+'" data-search="'+esc(haystack)+'"><input type="radio" name="resource-'+row.id+'" value="'+esc(r.id)+'" data-type="'+esc(r.resource_type)+'" '+(selected===r.id?'checked':'')+'><span><strong>'+esc(r.label)+'</strong><small>'+esc(r.metadata?.category||r.resource_type.replaceAll('_',' '))+'</small></span></label>';
    }).join('');
    return '<div class="onboarding-resource-picker"><span>Wybierz dokładnie stronę używaną przez ten profil · '+resources.length+' dostępnych</span>'+search+'<div class="onboarding-resource-list">'+cards+'</div><button class="button secondary" data-save-resource="'+row.id+'">Zapisz wybór</button></div>';
  }

  function publishTargetReady(){
    if(!model.capabilities.includes('publish'))return true;
    const facebook=model.connections.find(row=>row.provider==='facebook'&&row.status==='connected'&&(row.capabilities||[]).includes('publish'));
    if(!facebook)return false;
    return !!facebook.metadata?.selected_resource_id;
  }

  function connectionCard(key,meta){
    const row=model.connections.find(item=>item.provider===key);
    const grants=model.capabilities.filter(cap=>meta.caps.includes(cap));
    const status=row?.status||'disconnected';
    const recovery=['error','reauth_required','disconnected'].includes(status);
    const action=!grants.length?'<span class="onboarding-muted">Nie wybrano funkcji dla tego konta.</span>':status==='connected'?'<span class="onboarding-connected">✓ Autoryzacja gotowa</span>':'<button class="button '+(recovery?'primary':'secondary')+'" data-connect-provider="'+key+'" '+(status==='connecting'?'disabled':'')+'>'+((status==='error'||status==='reauth_required')?'Połącz ponownie':'Połącz '+meta.label)+'</button>';
    const detail=row?.last_error?friendlyError(row.last_error):meta.detail;
    return '<article class="onboarding-connection '+status+'"><div class="onboarding-connection-head"><div><span class="eyebrow">'+meta.label+'</span><h3>'+meta.label+'</h3></div><span class="integration-state '+(status==='connected'?'ok':status==='connecting'?'ready':'')+'">'+statusLabel[status]+'</span></div><p>'+esc(detail)+'</p><div class="onboarding-grants">'+grants.map(cap=>'<span>'+esc(CAPABILITIES[cap][0])+'</span>').join('')+'</div><div class="onboarding-connection-action">'+action+'</div>'+resourcePicker(row)+'</article>';
  }

  function connectionsStep(){
    return '<div class="onboarding-body"><p class="onboarding-intro">Logujesz się do dostawcy, a Content OS pokazuje dostępne strony i konta. Nie wpisujesz tokenów ani ID ręcznie.</p><div class="onboarding-connection-grid">'+Object.entries(PROVIDERS).map(([key,meta])=>connectionCard(key,meta)).join('')+'</div><p class="onboarding-footnote">Tokeny pozostają po stronie serwera i nigdy nie są pokazywane w przeglądarce.</p>'+controls(!existingConnectionMode,existingConnectionMode?'Zapisz i zamknij':'Sprawdź gotowość')+'</div>';
  }

  function readyStep(){
    const profile=selectedProfile(); const workspace=c().state.workspaces.find(row=>row.id===model.workspaceId);
    const rows=Object.entries(PROVIDERS).map(([key,meta])=>{const row=model.connections.find(item=>item.provider===key);const resource=row?.metadata?.selected_resource_label||row?.external_account_label||'';return '<li><span>'+meta.label+(resource?' · '+esc(resource):'')+'</span><strong class="'+(row?.status==='connected'?'ok':'')+'">'+statusLabel[row?.status||'disconnected']+'</strong></li>';}).join('');
    return '<div class="onboarding-body"><div class="onboarding-ready"><span class="onboarding-ready-icon">✓</span><div><span class="eyebrow">PROFIL GOTOWY</span><h3>'+esc(profile?.name||'Profil')+'</h3><p>Brand Kit, zakres i integracje są zapisane w workspace.</p></div></div><dl class="onboarding-summary"><div><dt>Workspace</dt><dd>'+esc(workspace?.name||'—')+'</dd></div><div><dt>Profil</dt><dd>'+esc(profile?.name||'—')+'</dd></div><div><dt>Brand</dt><dd>'+esc(model.brand.category||'bez kategorii')+' · '+esc(model.brand.heading_font)+' / '+esc(model.brand.body_font)+'</dd></div></dl><ul class="onboarding-status-list">'+rows+'</ul>'+controls(true,'Przejdź do dashboardu')+'</div>';
  }

  function friendlyError(error){return /reauthorization/i.test(error)?'Połączenie wymaga ponownego potwierdzenia.':'Nie udało się dokończyć połączenia. Spróbuj ponownie.';}
  function readBrandForm(){
    const get=id=>document.querySelector(id);
    model.brand={
      ...model.brand,
      category:get('#brandCategory')?.value||'',
      website_url:get('#brandWebsite')?.value.trim()||'',
      tagline:get('#brandTagline')?.value.trim()||'',
      primary_color:get('#brandPrimary')?.value||model.brand.primary_color,
      secondary_color:get('#brandSecondary')?.value||model.brand.secondary_color,
      accent_color:get('#brandAccent')?.value||model.brand.accent_color,
      heading_font:get('#brandHeadingFont')?.value||'Manrope',
      body_font:get('#brandBodyFont')?.value||'Inter',
      brand_voice:get('#brandVoice')?.value.trim()||'',
      logo_path:get('#brandLogo')?.value.trim()||'',
    };
  }

  async function refreshConnections(){
    if(!model.profileId)return;
    model.connections=await c().api('/api/provider-connections?profile_id='+encodeURIComponent(model.profileId));
    for(const row of model.connections){
      if(row.status==='connected'){
        try{model.resources[row.id]=await c().api('/api/provider-connections/'+row.id+'/resources');}catch(_){model.resources[row.id]=[];}
      }
    }
  }
  async function selectWorkspace(){
    const selected=document.querySelector('#onboardingWorkspaceSelect')?.value;if(!selected)return;
    model.workspaceId=selected;c().state.workspaceId=selected;c().state.profiles=await c().api('/api/profiles');model.step=2;render();
  }
  async function createWorkspace(){
    const name=document.querySelector('#onboardingWorkspaceName')?.value.trim();if(!name){c().toast('Wpisz nazwę workspace');return;}
    try{const workspace=await c().api('/api/onboarding/workspaces',{method:'POST',body:JSON.stringify({name})});c().state.workspaces=await c().api('/api/onboarding/workspaces');model.workspaceId=workspace.id;c().state.workspaceId=workspace.id;c().state.profiles=[];model.step=2;render();}catch(error){window.showError?.(error,{title:'Nie udało się utworzyć workspace',context:'Konfiguracja'});}
  }
  async function selectOrCreateProfile(){
    const existing=document.querySelector('#onboardingProfileSelect')?.value;
    if(existing){
      model.profileId=existing;
      const profile=c().state.profiles.find(x=>x.id===existing);model.profileName=profile?.name||'';model.profileDescription=profile?.description||'';
      try{model.brand=await c().api('/api/profiles/'+encodeURIComponent(existing)+'/brand-kit');}catch(_){model.brand=initialBrand();}
      model.step=3;render();return;
    }
    model.profileName=document.querySelector('#onboardingProfileName')?.value.trim()||'';
    model.profileDescription=document.querySelector('#onboardingProfileDescription')?.value.trim()||'';
    if(!model.profileName){c().toast('Wpisz nazwę profilu lub wybierz istniejący');return;}
    try{
      const profile=await c().api('/api/onboarding/profiles',{method:'POST',body:JSON.stringify({name:model.profileName,profile_type:model.profileType,description:model.profileDescription})});
      c().state.profiles=await c().api('/api/profiles');model.profileId=profile.id;model.step=3;render();
    }catch(error){window.showError?.(error,{title:'Nie udało się utworzyć profilu',context:'Konfiguracja'});}
  }
  async function suggestBrand(){
    readBrandForm();
    try{
      const suggestion=await c().api('/api/brand-kit/suggest',{method:'POST',body:JSON.stringify({category:model.brand.category,name:model.profileName||selectedProfile()?.name||'',description:model.profileDescription||selectedProfile()?.description||''})});
      model.brand={...model.brand,...suggestion,profile_id:undefined};render();c().toast('Przygotowałem propozycję Brand Kit');
    }catch(error){window.showError?.(error,{title:'Nie udało się przygotować propozycji',context:'Konfiguracja'});}
  }
  async function saveBrand(){
    readBrandForm();
    try{
      await c().api('/api/profiles/'+encodeURIComponent(model.profileId)+'/brand-kit',{method:'PUT',body:JSON.stringify({...model.brand,profile_id:undefined})});
      model.step=4;render();
    }catch(error){window.showError?.(error,{title:'Nie udało się zapisać Brand Kit',context:'Konfiguracja'});}
  }
  async function connect(key){
    const grants=model.capabilities.filter(cap=>PROVIDERS[key].caps.includes(cap));if(!grants.length){c().toast('Najpierw wybierz funkcję dla tego konta');return;}
    try{
      const existing=model.connections.find(row=>row.provider===key);
      const started=existing?await c().api('/api/provider-connections/'+existing.id+'/reconnect',{method:'POST',body:JSON.stringify({capabilities:grants})}):await c().api('/api/provider-connections/connect',{method:'POST',body:JSON.stringify({profile_id:model.profileId,provider:key,capabilities:grants})});
      if(/^https?:\/\//.test(started.authorization_url)){
        try{sessionStorage.setItem('contentOsOnboardingResume',JSON.stringify({...model,step:5}));}catch(_){}
        window.location.href=started.authorization_url;return;
      }
      await c().api(started.authorization_url);
      await refreshConnections();render();
    }catch(error){window.showError?.(error,{title:'Nie udało się połączyć konta',context:'Połączenia'});await refreshConnections();render();}
  }
  async function saveResource(connectionId){
    const input=document.querySelector('input[name="resource-'+connectionId+'"]:checked');
    if(!input){c().toast('Wybierz stronę lub konto');return;}
    try{
      await c().api('/api/provider-connections/'+connectionId+'/resource',{method:'POST',body:JSON.stringify({resource_id:input.value,resource_type:input.dataset.type})});
      await refreshConnections();render();c().toast('Wybrane konto zapisane');
    }catch(error){window.showError?.(error,{title:'Nie udało się zapisać konta',context:'Połączenia'});}
  }
  async function finish(){
    c().state.profileId=model.profileId;
    try{localStorage.setItem('contentOsActiveProfile',model.profileId);}catch(_){}
    const select=document.querySelector('#profileSelect');
    if(select){select.innerHTML=c().state.profiles.map(row=>'<option value="'+esc(row.id)+'">'+esc(row.name)+'</option>').join('');select.value=model.profileId;}
    modal().hidden=true;location.hash='';c().switchView('dashboard');await c().refresh();await c().loadChat();await c().loadIntegrations();await c().loadProfilePolicy();
  }
  function bind(){
    document.querySelector('#onboardingCreateWorkspace')?.addEventListener('click',createWorkspace);
    document.querySelectorAll('[data-profile-type]').forEach(button=>button.addEventListener('click',()=>{model.profileType=button.dataset.profileType;render();}));
    document.querySelector('#brandSuggestBtn')?.addEventListener('click',suggestBrand);
    document.querySelectorAll('[data-connect-provider]').forEach(button=>button.addEventListener('click',()=>connect(button.dataset.connectProvider)));
    document.querySelectorAll('[data-save-resource]').forEach(button=>button.addEventListener('click',()=>saveResource(button.dataset.saveResource)));
    document.querySelectorAll('[data-resource-search]').forEach(input=>input.addEventListener('input',()=>{
      const q=String(input.value||'').trim().toLowerCase();
      document.querySelectorAll('[data-resource-row="'+input.dataset.resourceSearch+'"]').forEach(row=>{
        row.hidden=!!q&&!String(row.dataset.search||'').includes(q);
      });
    }));
    document.querySelector('[data-onboarding-back]')?.addEventListener('click',()=>{if(existingConnectionMode)return;if(model.step===3)readBrandForm();model.step=Math.max(1,model.step-1);render();});
    document.querySelector('[data-onboarding-next]')?.addEventListener('click',async()=>{
      if(model.step===1)return selectWorkspace();
      if(model.step===2)return selectOrCreateProfile();
      if(model.step===3)return saveBrand();
      if(model.step===4){model.capabilities=[...document.querySelectorAll('.onboarding-capability input:checked')].map(input=>input.value);if(!model.capabilities.length){c().toast('Wybierz przynajmniej jedną funkcję');return;}model.step=5;await refreshConnections();return render();}
      if(model.step===5){
        await refreshConnections();
        if(existingConnectionMode)return finish();
        if(!publishTargetReady()){
          c().toast('Wybierz i zapisz konkretną stronę Facebook dla publikacji');
          return render();
        }
        model.step=6;return render();
      }
      return finish();
    });
  }
  window.openOnboarding=async(options={})=>{
    let restored=null;
    try{
      if(!options.newProfile&&!options.profileId){
        const raw=sessionStorage.getItem('contentOsOnboardingResume');
        if(raw){restored=JSON.parse(raw);sessionStorage.removeItem('contentOsOnboardingResume');}
      }
    }catch(_){}
    const selectedProfileId=!options.newProfile&&!restored?String(options.profileId||''):'';
    existingConnectionMode=!!selectedProfileId;
    model=restored||{step:selectedProfileId?5:(options.newProfile?2:1),workspaceId:c().state.workspaceId,profileId:selectedProfileId,profileType:'brand',profileName:'',profileDescription:'',capabilities:['analytics','publish'],connections:[],resources:{},brand:initialBrand()};
    try{
      c().state.workspaces=await c().api('/api/onboarding/workspaces');
      if(!model.workspaceId)model.workspaceId=c().state.workspaces[0]?.id||'';
      if(model.workspaceId)c().state.workspaceId=model.workspaceId;
      c().state.profiles=await c().api('/api/profiles');
      if(selectedProfileId){
        const profile=c().state.profiles.find(row=>row.id===selectedProfileId);
        if(!profile){c().toast('Nie znaleziono wybranego profilu');return;}
        model.workspaceId=profile.workspace_id;
        c().state.workspaceId=profile.workspace_id;
        model.profileName=profile.name||'';
        model.profileDescription=profile.description||'';
        try{model.brand=await c().api('/api/profiles/'+encodeURIComponent(selectedProfileId)+'/brand-kit');}catch(_){}
      }
      if(model.step===5)await refreshConnections();
    }catch(error){window.showError?.(error,{title:'Nie udało się wczytać workspace',context:'Konfiguracja'});return;}
    modal().hidden=false;render();
  };
  document.querySelector('#onboardingClose')?.addEventListener('click',()=>{modal().hidden=true;location.hash='';});
})();