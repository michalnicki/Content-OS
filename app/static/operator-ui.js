/* Operator UI v1: presentation/routing/preferences only. No publishing bypasses. */
(()=>{
  const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
  const routeMap={command:'command',dashboard:'review',calendar:'calendar',library:'library',analytics:'analytics',brand:'brand',content:'production',ads:'ads',campaigns:'campaigns',creative:'creative',video:'video'};
  const routeDestinations={
    ...Object.fromEntries(Object.entries(routeMap).map(([view,route])=>[route,{view}])),
    integrations:{view:'settings',systemTarget:'connections'},
    settings:{view:'settings',systemTarget:'overview'},
    system:{view:'settings',systemTarget:'overview'}
  };
  function destinationFromRoute(route=''){
    const run=String(route).match(/^content-run\/(\d+)$/);
    return run?{view:'contentRun',runId:Number(run[1])}:routeDestinations[route];
  }
  const prefs={
    dev:localStorage.getItem('contentos.ui.developer')==='1',
    scale:localStorage.getItem('contentos.ui.scale')||'comfortable',
    bgMode:localStorage.getItem('contentos.ui.bgMode')||'auto',
    bgImage:localStorage.getItem('contentos.ui.bgImage')||'',
    bgDim:Number(localStorage.getItem('contentos.ui.bgDim')||82)
  };
  function applyPrefs(){
    document.body.classList.toggle('developer-mode',prefs.dev);
    document.documentElement.dataset.uiScale=prefs.scale;
    document.documentElement.classList.toggle('operator-bg-no-ambient',['gradient','none','image'].includes(prefs.bgMode));
    document.documentElement.style.setProperty('--operator-bg-overlay',`rgba(8,10,13,${Math.min(.96,Math.max(.35,prefs.bgDim/100))})`);
    document.documentElement.style.setProperty('--operator-bg-image',prefs.bgMode==='image'&&prefs.bgImage?`url("${prefs.bgImage.replace(/"/g,'')}" )`:'none');
    if(prefs.bgMode==='none')document.documentElement.classList.remove('profile-ambient-ready');
    document.querySelectorAll('[data-operator-dev-toggle]').forEach(x=>x.checked=prefs.dev);
    document.querySelectorAll('[data-operator-scale]').forEach(x=>x.classList.toggle('active',x.dataset.operatorScale===prefs.scale));
    document.querySelectorAll('[data-operator-bg]').forEach(x=>x.classList.toggle('active',x.dataset.operatorBg===prefs.bgMode));
  }
  function savePrefs(){
    localStorage.setItem('contentos.ui.developer',prefs.dev?'1':'0');
    localStorage.setItem('contentos.ui.scale',prefs.scale);
    localStorage.setItem('contentos.ui.bgMode',prefs.bgMode);
    localStorage.setItem('contentos.ui.bgImage',prefs.bgImage);
    localStorage.setItem('contentos.ui.bgDim',String(prefs.bgDim));
    applyPrefs();
  }
  function markDeveloperOnly(){
    ['campaigns','creative','video'].forEach(v=>$$('.nav[data-view="'+v+'"]').forEach(el=>el.classList.add('developer-only')));
    document.querySelectorAll('.showcase-badge,.showcase-sub').forEach(el=>el.closest('.view')?.classList.add('developer-surface'));
  }
  async function pickLibraryImage(title='Wybierz obraz z Library'){
    const app=window.contentOS;if(!app?.api||!app.state?.profileId)return null;
    let data;
    try{data=await app.api('/api/library/'+encodeURIComponent(app.state.profileId)+'/browse?page=1&page_size=80&media_type=image&sort=newest');}
    catch(error){window.showError?.(error,{title:'Nie udało się otworzyć Library',context:'Brand'});return null;}
    return new Promise(resolve=>{
      $('#operatorMediaChooser')?.remove();
      const overlay=document.createElement('div');overlay.id='operatorMediaChooser';overlay.className='operator-choice-overlay';
      const items=data.items||[];
      overlay.innerHTML='<section class="operator-choice-card operator-media-card" role="dialog" aria-modal="true"><span class="eyebrow">LIBRARY</span><h2>'+escapeHtml(title)+'</h2><div class="operator-media-grid">'+(items.length?items.map(a=>'<button type="button" data-asset="'+a.id+'" title="'+escapeHtml(a.filename)+'"><img src="/api/assets/'+a.id+'/preview" alt=""><span>'+escapeHtml(a.filename)+'</span></button>').join(''):'<p>Brak obrazów w Library.</p>')+'</div><button type="button" class="button secondary" data-cancel>Anuluj</button></section>';
      document.body.appendChild(overlay);
      const done=value=>{overlay.remove();resolve(value);};
      overlay.addEventListener('click',e=>{const b=e.target.closest('[data-asset]');if(b)done('/api/assets/'+b.dataset.asset+'/preview');else if(e.target===overlay||e.target.closest('[data-cancel]'))done(null);});
    });
  }
  async function uploadManagedImage(){
    const app=window.contentOS;if(!app?.state?.profileId)return null;
    const input=document.createElement('input');input.type='file';input.accept='image/*';
    return new Promise(resolve=>{
      input.addEventListener('change',async()=>{
        const file=input.files?.[0];if(!file){resolve(null);return;}
        const fd=new FormData();fd.append('files',file);
        try{
          const headers=app.state.workspaceId?{'X-Workspace-ID':app.state.workspaceId}:{};
          const res=await fetch('/api/ingest/'+encodeURIComponent(app.state.profileId)+'/upload',{method:'POST',headers,body:fd});
          if(!res.ok)throw new Error(await res.text());
          const result=await res.json();
          resolve(result.assets?.[0]?.preview_url||null);
        }catch(error){window.showError?.(error,{title:'Nie udało się dodać obrazu',context:'Brand / Library'});resolve(null);}
      },{once:true});
      input.click();
    });
  }

  function installSettings(){
    const appearance=$('.appearance-card');if(!appearance||$('#operatorUiSettings'))return;
    const box=document.createElement('div');box.id='operatorUiSettings';box.className='operator-settings';
    box.innerHTML=`
      <div class="operator-setting-row"><span>Czytelność</span>
        <button type="button" class="button secondary" data-operator-scale="compact">Kompaktowy</button>
        <button type="button" class="button secondary" data-operator-scale="comfortable">Wygodny</button>
        <button type="button" class="button secondary" data-operator-scale="large">Duży tekst</button>
      </div>
      <div class="operator-setting-row"><span>Tło</span>
        <button type="button" class="button secondary" data-operator-bg="auto">Auto</button>
        <button type="button" class="button secondary" data-operator-bg="gradient">Gradient</button>
        <button type="button" class="button secondary" data-operator-bg="image">Zdjęcie</button>
        <button type="button" class="button secondary" data-operator-bg="none">Brak</button>
      </div>
      <div class="operator-setting-row"><span>Zdjęcie tła</span><button type="button" class="button secondary" id="operatorBgLibrary">Wybierz z Library</button><button type="button" class="button secondary" id="operatorBgUpload">Dodaj z komputera</button><input id="operatorBgImage" class="developer-only" type="text" placeholder="/api/assets/123/preview lub bezpośredni URL obrazu" value="${prefs.bgImage.replace(/"/g,'&quot;')}"></div>
      <div class="operator-setting-row"><span>Przyciemnienie</span><input id="operatorBgDim" type="range" min="35" max="96" value="${prefs.bgDim}"></div>
      <div class="operator-setting-row"><span>Widok dewelopera</span><label><input type="checkbox" data-operator-dev-toggle> Pokaż diagnostykę, surowe statusy i moduły w budowie</label></div>
      <div class="operator-bg-preview"></div>`;
    appearance.appendChild(box);
    box.addEventListener('click',e=>{
      const s=e.target.closest('[data-operator-scale]');if(s){prefs.scale=s.dataset.operatorScale;savePrefs();}
      const b=e.target.closest('[data-operator-bg]');if(b){prefs.bgMode=b.dataset.operatorBg;savePrefs();}
    });
    $('#operatorBgImage')?.addEventListener('change',e=>{prefs.bgImage=String(e.target.value||'').trim();prefs.bgMode=prefs.bgImage?'image':prefs.bgMode;savePrefs();});
    $('#operatorBgLibrary')?.addEventListener('click',async()=>{const url=await pickLibraryImage('Wybierz tło');if(url){prefs.bgImage=url;prefs.bgMode='image';savePrefs();}});
    $('#operatorBgUpload')?.addEventListener('click',async()=>{const url=await uploadManagedImage();if(url){prefs.bgImage=url;prefs.bgMode='image';savePrefs();}});
    $('#operatorBgDim')?.addEventListener('input',e=>{prefs.bgDim=Number(e.target.value||82);savePrefs();});
    box.querySelector('[data-operator-dev-toggle]')?.addEventListener('change',e=>{prefs.dev=!!e.target.checked;savePrefs();});
  }
  function installMobileMore(){
    const nav=$('.app-mobile-nav');if(!nav||$('#mobileMoreBtn'))return;
    const button=document.createElement('button');button.id='mobileMoreBtn';button.className='nav';button.type='button';
    button.innerHTML='<span>•••</span><small>Więcej</small>';
    nav.appendChild(button);
    const panel=document.createElement('div');panel.id='mobileMorePanel';panel.className='app-mobile-more-panel';panel.hidden=true;
    panel.innerHTML='<div class="app-mobile-more-sheet"><div class="mobile-more-head"><strong>Więcej</strong><button type="button" class="button secondary" data-mobile-close aria-label="Zamknij">×</button></div>'+
      '<button type="button" data-mobile-view="analytics"><span>⌁</span><strong>Analityka</strong><small>Wyniki i wnioski</small></button>'+
      '<button type="button" data-mobile-view="brand"><span>◐</span><strong>Brand</strong><small>Tożsamość i wygląd profilu</small></button>'+
      '<button type="button" data-mobile-view="settings" data-route="integrations" data-system-entry="connections"><span>↗</span><strong>Integracje</strong><small>Połączenia i konta</small></button>'+
      '<button type="button" data-mobile-view="settings" data-route="settings" data-system-entry="overview"><span>⚙</span><strong>Ustawienia</strong><small>Wygląd i konfiguracja</small></button>'+
      '<button type="button" data-mobile-view="ads"><span>◎</span><strong>Ads</strong><small>Istniejący moduł poza tą rundą</small></button>'+
      '<button type="button" data-mobile-view="content"><span>◇</span><strong>Produkcja</strong><small>Artefakty i media</small></button>'+
      '<div class="developer-only app-mobile-more-dev">'+
        '<button type="button" data-mobile-view="campaigns"><span>◆</span><strong>Kampanie (beta)</strong></button>'+
        '<button type="button" data-mobile-view="creative"><span>✦</span><strong>Creative Studio</strong></button>'+
        '<button type="button" data-mobile-view="video"><span>▶</span><strong>Video Studio</strong></button>'+
      '</div></div>';
    document.body.appendChild(panel);
    const close=()=>{panel.hidden=true;document.body.classList.remove('mobile-more-open');};
    button.addEventListener('click',()=>{panel.hidden=!panel.hidden;document.body.classList.toggle('mobile-more-open',!panel.hidden);applyPrefs();});
    panel.querySelector('[data-mobile-close]')?.addEventListener('click',close);
    panel.addEventListener('click',e=>{
      if(e.target===panel){close();return;}
      const target=e.target.closest('[data-mobile-view]');if(target){navigate(target.dataset.mobileView,true,target.dataset.systemEntry||null);close();}
    });
  }

  function installBell(){
    const actions=$('.app-context-bar .actions');if(!actions||$('#operatorBell'))return;
    const wrap=document.createElement('div');wrap.className='operator-toolbar';
    wrap.innerHTML='<button id="operatorBell" class="button secondary operator-bell" type="button" aria-label="Powiadomienia">🔔<span class="count" hidden>0</span></button><div id="operatorNotifications" class="operator-notifications" hidden></div>';
    actions.prepend(wrap);
    $('#operatorBell').addEventListener('click',async()=>{const panel=$('#operatorNotifications');panel.hidden=!panel.hidden;if(!panel.hidden)await refreshNotifications();});
    document.addEventListener('click',e=>{if(!e.target.closest('.operator-toolbar'))$('#operatorNotifications')?.setAttribute('hidden','');});
    refreshNotifications();
  }
  async function refreshNotifications(){
    const app=window.contentOS,panel=$('#operatorNotifications'),badge=$('#operatorBell .count');if(!app?.api||!app.state?.workspaceId||!panel)return;
    let data=null;try{data=await app.api('/api/workspaces/'+encodeURIComponent(app.state.workspaceId)+'/command-center');}catch(_){return;}
    const items=[];
    for(const b of data?.blockers?.items||[])items.push({title:b.title||'Wymaga uwagi',detail:b.reason||b.code||'',view:b.action||'command'});
    if((data?.review?.waiting||0)>0)items.push({title:'Review czeka na decyzję',detail:(data.review.waiting||0)+' elementów',view:'dashboard'});
    if((data?.production?.waiting||0)>0)items.push({title:'Produkcja wymaga działania',detail:(data.production.waiting||0)+' elementów',view:'content'});
    badge.textContent=String(items.length);badge.hidden=!items.length;
    panel.innerHTML=items.length?items.map((x,i)=>`<button class="operator-notification" data-notification-view="${x.view}"><strong>${escapeHtml(x.title)}</strong><span>${escapeHtml(x.detail)}</span></button>`).join(''):'<div class="operator-notification"><strong>Wszystko pod kontrolą</strong><span>Brak nowych rzeczy wymagających Twojej uwagi.</span></div>';
    panel.querySelectorAll('[data-notification-view]').forEach(b=>b.addEventListener('click',()=>{navigate(b.dataset.notificationView);panel.hidden=true;}));
  }
  function escapeHtml(v=''){return String(v).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
  function selectSystemEntry(target='overview'){
    document.body.dataset.systemEntry=target;
    window.setSystemTab?.(target);
    $$('.nav[data-view="settings"]').forEach(node=>node.classList.toggle('active',node.dataset.systemEntry===target));
  }
  function destinationFor(view,systemTarget=null){
    if(view==='settings')return systemTarget==='connections'?{route:'integrations',view,systemTarget}:{route:'settings',view,systemTarget:'overview'};
    const route=routeMap[view];return route?{route,view}:null;
  }
  function applyDestination(destination){
    if(!destination||!window.switchView)return;
    if(destination.view==='contentRun')document.body.dataset.contentRunId=String(destination.runId);
    if(destination.view==='settings')selectSystemEntry(destination.systemTarget||'overview');
    window.switchView(destination.view);
    document.body.dataset.operatorView=destination.view;
  }
  function navigate(view,push=true,systemTarget=null){
    const destination=destinationFor(view,systemTarget);if(!destination)return;
    applyDestination(destination);
    const hash='#/'+destination.route;
    if(push&&location.hash!==hash)history.pushState({route:destination.route},'',hash);
  }
  window.navigateOperatorView=navigate;
  function navigateContentRun(runId,push=true){
    const id=Number(runId);if(!Number.isInteger(id)||id<1)return;
    applyDestination({view:'contentRun',runId:id});
    const hash='#/content-run/'+id;
    if(push&&location.hash!==hash)history.pushState({route:'content-run/'+id},'',hash);
  }
  window.navigateContentRun=navigateContentRun;
  function installRouting(){
    document.addEventListener('click',e=>{const n=e.target.closest('.nav[data-view]');if(!n)return;const destination=destinationFor(n.dataset.view,n.dataset.systemEntry||null);if(!destination)return;if(destination.view==='settings')selectSystemEntry(destination.systemTarget);requestAnimationFrame(()=>{document.body.dataset.operatorView=destination.view;const hash='#/'+destination.route;if(location.hash!==hash)history.pushState({route:destination.route},'',hash);});},true);
    const applyCurrentRoute=()=>applyDestination(destinationFromRoute((location.hash||'').replace(/^#\//,'')));
    window.addEventListener('popstate',applyCurrentRoute);
    const route=(location.hash||'').replace(/^#\//,'');
    const initial=destinationFromRoute(route)||destinationFor(localStorage.getItem('contentos.ui.lastView')||'dashboard');
    const restoreInitial=()=>applyDestination(initial);
    if(window.contentOSReady)restoreInitial();else window.addEventListener('contentos:ready',restoreInitial,{once:true});
    window.addEventListener('contentos:viewchange',e=>{const v=e.detail?.view;if(routeMap[v]||v==='settings'){document.body.dataset.operatorView=v;localStorage.setItem('contentos.ui.lastView',v);if(v!=='brand')localStorage.setItem('contentos.ui.previousNonBrand',v);}});
  }
  function simplifySystem(){
    const duplicate=$$('.section-head.system-section.connections').filter(x=>x.querySelector('h2')?.textContent.trim()==='Połączenia')[0];
    const grid=$('#integrationsGrid');if(duplicate)duplicate.classList.add('developer-only');if(grid)grid.classList.add('developer-only');
    const profileState=$('#profileBootstrap')?.previousElementSibling;if(profileState)profileState.classList.add('developer-only');
    $('#profileBootstrap')?.classList.add('developer-only');
  }
  function choosePickContext(current='GENERAL_PHOTO'){
    return new Promise(resolve=>{
      $('#operatorPickDialog')?.remove();
      const overlay=document.createElement('div');overlay.id='operatorPickDialog';overlay.className='operator-choice-overlay';
      const options=[
        ['GENERAL_PHOTO','Najlepsze ogólnie','Ogólna jakość, intencja artystyczna i uniwersalność.'],
        ['SOCIAL_COVER','Social / okładka','Czytelność, kadr i siła jako cover/feed creative.'],
        ['AD_CREATIVE','Reklama','Komunikacja, zatrzymanie uwagi i przydatność reklamowa.']
      ];
      overlay.innerHTML='<section class="operator-choice-card" role="dialog" aria-modal="true"><span class="eyebrow">PICKS</span><h2>Do czego wybieramy materiały?</h2><p>Ranking wykorzysta zapisaną ocenę Visual Intelligence dla wybranego zastosowania. Brak oceny nie jest traktowany jako zła jakość.</p><div class="operator-choice-options">'+options.map(o=>'<button type="button" data-rubric="'+o[0]+'" class="'+(o[0]===current?'active':'')+'"><strong>'+o[1]+'</strong><span>'+o[2]+'</span></button>').join('')+'</div><button type="button" class="button secondary" data-cancel>Anuluj</button></section>';
      document.body.appendChild(overlay);
      const done=value=>{overlay.remove();resolve(value);};
      overlay.addEventListener('click',e=>{const b=e.target.closest('[data-rubric]');if(b)done(b.dataset.rubric);else if(e.target===overlay||e.target.closest('[data-cancel]'))done(null);});
    });
  }

  let libraryPage=1,libraryPages=1,libraryLoadToken=0;
  function librarySource(){
    const active=$('#libraryTabs button.active')?.dataset.filter||'all';
    return active==='mine'?'local':(['drive','generated'].includes(active)?active:'all');
  }
  async function loadLibraryPage(page=1){
    const app=window.contentOS;if(!app?.api||!app.state?.profileId||!$('#libraryView')?.classList.contains('active'))return;
    const token=++libraryLoadToken;
    const params=new URLSearchParams({
      page:String(page),page_size:'60',
      search:String($('#librarySearchInput')?.value||'').trim(),
      media_type:String($('#libraryMediaFilter')?.value||($('#libraryTabs button.active')?.dataset.filter==='video'?'video':'all')),
      source:librarySource(),
      analysis:String($('#libraryAnalysisFilter')?.value||'all'),
      sort:String($('#librarySort')?.value||'newest')
    });
    const pick=$('[data-library-shortcut="picks"].active');
    if(pick){
      params.set('rubric_id',document.documentElement.dataset.libraryPickRubric||'GENERAL_PHOTO');
      params.set('sort','quality');
    }
    try{
      const data=await app.api('/api/library/'+encodeURIComponent(app.state.profileId)+'/browse?'+params.toString());
      if(token!==libraryLoadToken)return;
      libraryPage=data.page||1;libraryPages=data.pages||1;
      app.state.assets=data.items||[];app.state.libraryBrowse=data;
      window.renderAssets?.();
      renderLibraryPager(data);
    }catch(error){console.warn('Library browse failed; keeping current page',error);}
  }
  function renderLibraryPager(data){
    let root=$('#libraryPager');
    if(!root){
      root=document.createElement('div');root.id='libraryPager';root.className='library-pager';
      $('#assetGrid')?.parentElement?.appendChild(root);
    }
    if(!root)return;
    root.innerHTML='<button type="button" class="button secondary" data-page="prev" '+(data.page<=1?'disabled':'')+'>← Poprzednie</button><span>Strona '+data.page+' z '+data.pages+' · '+Number(data.total||0).toLocaleString('pl-PL')+' materiałów</span><button type="button" class="button secondary" data-page="next" '+(data.page>=data.pages?'disabled':'')+'>Następne →</button>';
    root.querySelector('[data-page="prev"]')?.addEventListener('click',()=>loadLibraryPage(Math.max(1,libraryPage-1)));
    root.querySelector('[data-page="next"]')?.addEventListener('click',()=>loadLibraryPage(Math.min(libraryPages,libraryPage+1)));
  }
  function installLibraryScale(){
    const toolbar=$('.library-main-controls');if(toolbar&&!$('#libraryLocalUploadBtn')){
      const input=document.createElement('input');input.type='file';input.id='libraryLocalUploadInput';input.multiple=true;input.accept='image/*,video/*';input.hidden=true;
      const button=document.createElement('button');button.type='button';button.id='libraryLocalUploadBtn';button.className='button secondary';button.textContent='＋ Dodaj z komputera';
      toolbar.prepend(button);toolbar.prepend(input);
      button.addEventListener('click',()=>input.click());
      input.addEventListener('change',async()=>{
        const files=[...input.files||[]];if(!files.length)return;
        button.disabled=true;button.textContent='Dodaję '+files.length+'…';
        const fd=new FormData();files.forEach(file=>fd.append('files',file));
        const app=window.contentOS;
        try{
          const headers=app.state.workspaceId?{'X-Workspace-ID':app.state.workspaceId}:{};
          const res=await fetch('/api/ingest/'+encodeURIComponent(app.state.profileId)+'/upload',{method:'POST',headers,body:fd});
          if(!res.ok)throw new Error(await res.text());
          const result=await res.json();
          app.toast?.('Dodano '+Number(result.added||0)+' nowych materiałów');
          await loadLibraryPage(1);
        }catch(error){window.showError?.(error,{title:'Nie udało się dodać plików',context:'Library'});}
        finally{button.disabled=false;button.textContent='＋ Dodaj z komputera';input.value='';}
      });
    }
    let timer=null;
    $('#librarySearchInput')?.addEventListener('input',()=>{clearTimeout(timer);timer=setTimeout(()=>loadLibraryPage(1),260);});
    for(const id of ['librarySort','libraryMediaFilter','libraryAnalysisFilter'])$('#'+id)?.addEventListener('change',()=>loadLibraryPage(1));
    document.addEventListener('click',e=>{if(e.target.closest('#libraryTabs button,[data-library-shortcut]'))setTimeout(()=>loadLibraryPage(1),0);});
    window.addEventListener('contentos:viewchange',e=>{if(e.detail?.view==='library')setTimeout(()=>loadLibraryPage(1),30);});
    window.addEventListener('contentos:workspacechange',()=>setTimeout(()=>loadLibraryPage(1),80));
  }

  function installBrandEnhancements(){
    const view=$('#brandView');if(!view||$('#brandCreativeTools'))return;
    const form=view.querySelector('.profile-editor-form');if(!form)return;
    const tools=document.createElement('section');tools.id='brandCreativeTools';tools.className='brand-creative-tools';
    const palettes=[
      ['Warm editorial','#F2A07B','#1E252B','#C9F27B'],
      ['Modern neutral','#E8E2DA','#202326','#89A6C8'],
      ['Food premium','#D96C3F','#1A1715','#E8C15A'],
      ['Natural','#D8CDB8','#243129','#8DAA76'],
      ['Bold social','#FF8A5B','#191B25','#9B8CFF']
    ];
    const fonts=['Manrope','Inter','DM Sans','Montserrat','Poppins','Playfair Display','Lora','Bebas Neue'];
    tools.innerHTML='<div><span class="eyebrow">SZYBKI START</span><h3>Popularne palety</h3><div class="brand-palette-list">'+palettes.map((p,i)=>'<button type="button" class="brand-palette" data-palette="'+i+'"><i style="--p1:'+p[1]+'"></i><i style="--p2:'+p[2]+'"></i><i style="--p3:'+p[3]+'"></i><span>'+p[0]+'</span></button>').join('')+'</div></div><div><h3>Podgląd fontów</h3><div class="brand-font-list">'+fonts.map(f=>'<button type="button" class="brand-font-choice" data-font="'+f+'" style="font-family:\''+f+'\',sans-serif">'+f+'</button>').join('')+'</div><small>Kliknięcie ustawia font nagłówków. Shift + kliknięcie ustawia font tekstu.</small></div>';
    form.prepend(tools);
    const logoInput=$('#profileEditorLogo');
    if(logoInput&&!$('#brandAvatarTools')){
      const row=document.createElement('div');row.id='brandAvatarTools';row.className='operator-setting-row brand-avatar-tools';
      row.innerHTML='<span>Avatar / logo</span><button type="button" class="button secondary" data-brand-library>Wybierz z Library</button><button type="button" class="button secondary" data-brand-upload>Dodaj z komputera</button>';
      logoInput.closest('label')?.before(row);
      row.querySelector('[data-brand-library]')?.addEventListener('click',async()=>{const url=await pickLibraryImage('Wybierz avatar marki');if(url){logoInput.value=url;logoInput.dispatchEvent(new Event('input',{bubbles:true}));}});
      row.querySelector('[data-brand-upload]')?.addEventListener('click',async()=>{const url=await uploadManagedImage();if(url){logoInput.value=url;logoInput.dispatchEvent(new Event('input',{bubbles:true}));}});
    }
    tools.addEventListener('click',e=>{
      const p=e.target.closest('[data-palette]');if(p){const row=palettes[Number(p.dataset.palette)];$('#profileEditorPrimary').value=row[1];$('#profileEditorSecondary').value=row[2];$('#profileEditorAccent').value=row[3];['profileEditorPrimary','profileEditorSecondary','profileEditorAccent'].forEach(id=>$('#'+id)?.dispatchEvent(new Event('input',{bubbles:true})));return;}
      const f=e.target.closest('[data-font]');if(f){const target=e.shiftKey?'#profileEditorBodyFont':'#profileEditorHeadingFont';$(target).value=f.dataset.font;$(target).dispatchEvent(new Event('input',{bubbles:true}));}
    });
  }
  function polishLibrary(){
    const empty=$('.library-detail-empty p');if(empty)empty.textContent='Wybierz materiał, aby zobaczyć podgląd, opis AI, tagi i źródło.';
    const sourceCard=$('.library-source-card');if(sourceCard)sourceCard.classList.add('developer-only');
  }
  function init(){
    markDeveloperOnly();installSettings();installBell();installMobileMore();installRouting();simplifySystem();installBrandEnhancements();installLibraryScale();polishLibrary();applyPrefs();
    setInterval(()=>{if(!document.hidden)refreshNotifications();},30000);
  }
  window.ContentOSOperator={choosePickContext,loadLibraryPage,navigate};
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
