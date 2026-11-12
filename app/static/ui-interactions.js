/* UI interaction polish. No orchestration/domain changes. */
(()=>{
  const $=s=>document.querySelector(s);
  const $$=s=>[...document.querySelectorAll(s)];

  function activeButton(container){
    return container?.querySelector('button.active:not([disabled])')||null;
  }

  function syncIndicator(container){
    if(!container)return;
    let indicator=container.querySelector(':scope > .ui-segment-indicator');
    if(!indicator){
      indicator=document.createElement('span');
      indicator.className='ui-segment-indicator';
      container.prepend(indicator);
    }
    const active=activeButton(container);
    if(!active){indicator.style.opacity='0';return;}
    const c=container.getBoundingClientRect(),a=active.getBoundingClientRect();
    indicator.style.opacity='1';
    indicator.style.width=Math.max(0,a.width)+'px';
    indicator.style.height=Math.max(0,a.height)+'px';
    indicator.style.transform='translateX('+(a.left-c.left)+'px)';
    indicator.style.top=(a.top-c.top)+'px';
  }

  function enhanceSegmented(selector){
    const container=$(selector);if(!container)return;
    container.classList.add('ui-segmented-enhanced');
    const sync=()=>requestAnimationFrame(()=>syncIndicator(container));
    container.addEventListener('click',()=>setTimeout(sync,0));
    new MutationObserver(sync).observe(container,{attributes:true,subtree:true,attributeFilter:['class','hidden']});
    sync();
  }

  function animateLibraryLoad(){
    setTimeout(()=>{
      const cards=$$('#assetGrid .library-media-card');
      cards.forEach((card,index)=>{
        card.classList.remove('ui-library-load-in');
        void card.offsetWidth;
        card.style.setProperty('--ui-load-delay',Math.min(index,14)*18+'ms');
        card.classList.add('ui-library-load-in');
        card.addEventListener('animationend',()=>{
          card.classList.remove('ui-library-load-in');
          card.style.removeProperty('--ui-load-delay');
        },{once:true});
      });
    },40);
  }

  function bindScopedLibraryMotion(){
    const libraryView=$('#libraryView');
    if(libraryView){
      let wasActive=libraryView.classList.contains('active');
      new MutationObserver(()=>{
        const active=libraryView.classList.contains('active');
        if(active&&!wasActive){
          requestAnimationFrame(()=>requestAnimationFrame(animateLibraryLoad));
        }
        wasActive=active;
      }).observe(libraryView,{attributes:true,attributeFilter:['class']});
    }
    document.addEventListener('click',event=>{
      if(event.target.closest?.('.nav[data-view="library"]'))animateLibraryLoad();
      if(event.target.closest?.('#libraryTabs button'))animateLibraryLoad();
      if(event.target.closest?.('[data-library-shortcut]'))animateLibraryLoad();
      if(event.target.closest?.('#libraryGridView,#libraryListView'))animateLibraryLoad();
    });
    for(const id of ['librarySort','libraryMediaFilter','libraryAnalysisFilter','libraryUsageFilter','libraryQualityFilter']){
      $('#'+id)?.addEventListener('change',animateLibraryLoad);
    }
    $('#profileSelect')?.addEventListener('change',()=>setTimeout(animateLibraryLoad,180));
  }

  let libraryPaneHome=null;
  function closeLibraryFocus(){
    const pane=$('#libraryDetailPane');
    if(pane){
      pane.classList.remove('library-focus-mode');
      if(libraryPaneHome?.parent){
        const {parent,next}=libraryPaneHome;
        if(next&&next.parentNode===parent)parent.insertBefore(pane,next);
        else parent.appendChild(pane);
      }
    }
    libraryPaneHome=null;
    $('.library-focus-backdrop')?.remove();
    document.body.classList.remove('library-focus-open');
  }
  function openLibraryFocus(){
    const pane=$('#libraryDetailPane');if(!pane)return;
    if(!libraryPaneHome){
      libraryPaneHome={parent:pane.parentNode,next:pane.nextSibling};
    }
    $('.library-focus-backdrop')?.remove();
    const backdrop=document.createElement('button');
    backdrop.type='button';
    backdrop.className='library-focus-backdrop';
    backdrop.setAttribute('aria-label','Zamknij podgląd');
    backdrop.addEventListener('click',closeLibraryFocus);
    document.body.appendChild(backdrop);
    document.body.appendChild(pane);
    pane.classList.add('library-focus-mode');
    document.body.classList.add('library-focus-open');
  }

  function bindLibraryFocus(){
    const originalClose=window.closeAssetDetail;
    if(typeof originalClose==='function'&&!originalClose.__uiFocusWrapped){
      const wrapped=function(...args){
        closeLibraryFocus();
        return originalClose.apply(this,args);
      };
      wrapped.__uiFocusWrapped=true;
      window.closeAssetDetail=wrapped;
    }
    let lastAssetId=null,lastClickAt=0;
    document.addEventListener('click',event=>{
      const button=event.target.closest?.('#assetGrid .library-media-open');
      if(!button)return;
      const raw=button.getAttribute('onclick')||'';
      const match=raw.match(/openAssetDetail\((\d+)\)/);
      const assetId=match?Number(match[1]):null;
      if(!assetId)return;
      const now=performance.now();
      const isSecond=lastAssetId===assetId&&(now-lastClickAt)<=420;
      lastAssetId=assetId;
      lastClickAt=now;
      if(isSecond){
        lastAssetId=null;
        lastClickAt=0;
        requestAnimationFrame(()=>requestAnimationFrame(openLibraryFocus));
      }
    },true);
  }

  function brandDefaults(){
    return {category:'',website_url:'',tagline:'',primary_color:'#F2A07B',secondary_color:'#1E252B',accent_color:'#C9F27B',heading_font:'Manrope',body_font:'Inter',brand_voice:'',visual_direction:'',content_pillars:[],target_audience:'',reference_asset_ids:[],logo_path:''};
  }
  let editingProfileId='';
  let brandReferenceAssetIds=new Set();
  function editorEl(id){return document.getElementById(id);}
  function syncBrandPreview(){
    const card=editorEl('profileEditorPreviewCard');if(!card)return;
    const app=window.contentOS,profile=app?.state?.profiles?.find(p=>p.id===editingProfileId);
    const heading=editorEl('profileEditorHeadingFont')?.value||'Manrope',body=editorEl('profileEditorBodyFont')?.value||'Inter';
    card.style.setProperty('--brand-primary',editorEl('profileEditorPrimary')?.value||'#F2A07B');
    card.style.setProperty('--brand-secondary',editorEl('profileEditorSecondary')?.value||'#1E252B');
    card.style.setProperty('--brand-accent',editorEl('profileEditorAccent')?.value||'#C9F27B');
    editorEl('profileEditorPreviewCategory').textContent=editorEl('profileEditorCategory')?.value||'Marka';
    editorEl('profileEditorPreviewName').textContent=profile?.name||'Profil';
    editorEl('profileEditorPreviewName').style.fontFamily=heading;
    editorEl('profileEditorPreviewTagline').textContent=editorEl('profileEditorTagline')?.value||'Spójny system wizualny dla wszystkich formatów.';
    editorEl('profileEditorPreviewTagline').style.fontFamily=body;
    editorEl('profileEditorPreviewDirection').textContent=editorEl('profileEditorVisualDirection')?.value.trim()||'Uzupełnij kierunek wizualny, żeby produkcja miała czytelne ramy.';
  }
  function renderBrandReferences(){
    const root=editorEl('brandReferenceAssets');if(!root)return;
    const assets=(window.contentOS?.state?.assets||[]).filter(x=>x.media_type==='image');
    const selected=assets.filter(x=>brandReferenceAssetIds.has(Number(x.id)));
    const rest=assets.filter(x=>!brandReferenceAssetIds.has(Number(x.id)));
    const visible=[...selected,...rest].slice(0,18);
    if(!visible.length){root.innerHTML='<div class="brand-reference-empty"><strong>Brak zdjęć w Library</strong><span>Dodaj materiały do biblioteki, a potem wybierz referencje stylu.</span></div>';return;}
    root.innerHTML=visible.map(asset=>{
      const active=brandReferenceAssetIds.has(Number(asset.id));
      return '<button type="button" class="brand-reference-card '+(active?'selected':'')+'" data-brand-reference="'+asset.id+'" aria-pressed="'+active+'"><img src="/api/assets/'+asset.id+'/preview" alt="" loading="lazy"><span><strong>'+String(asset.filename||'Asset').replace(/</g,'&lt;')+'</strong><small>'+(active?'Wybrana referencja':'Wybierz jako referencję')+'</small></span></button>';
    }).join('');
  }
  function syncBrandStatus(value){
    if(editorEl('profileEditorStatus'))editorEl('profileEditorStatus').textContent=value;
    if(editorEl('profileEditorStatusBottom'))editorEl('profileEditorStatusBottom').textContent=value;
  }
  async function openProfileEditor(){
    const app=window.contentOS;if(!app?.state?.profileId)return;
    editingProfileId=app.state.profileId;
    const profile=app.state.profiles.find(p=>p.id===editingProfileId);
    if(!editorEl('brandView')?.classList.contains('active'))(window.ContentOSOperator?.navigate?.('brand')||window.switchView?.('brand'));
    editorEl('profileEditorProfileName').textContent=profile?.name||editingProfileId;
    editorEl('profileEditorProfileType').textContent=profile?.profile_type||'brand';
    editorEl('profileEditorProfileDescription').textContent=profile?.description||'Brak opisu profilu';
    syncBrandStatus('Ładuję Brand Kit…');
    let kit=brandDefaults();
    try{kit={...kit,...await app.api('/api/profiles/'+encodeURIComponent(editingProfileId)+'/brand-kit')}}catch(error){window.showError?.(error,{title:'Nie udało się wczytać Brand Kit',context:'Brand'});}
    if(app.state.profileId!==editingProfileId)return;
    const map={profileEditorCategory:'category',profileEditorWebsite:'website_url',profileEditorTagline:'tagline',profileEditorPrimary:'primary_color',profileEditorSecondary:'secondary_color',profileEditorAccent:'accent_color',profileEditorHeadingFont:'heading_font',profileEditorBodyFont:'body_font',profileEditorVoice:'brand_voice',profileEditorVisualDirection:'visual_direction',profileEditorAudience:'target_audience',profileEditorLogo:'logo_path'};
    for(const [id,key] of Object.entries(map)){const el=editorEl(id);if(el)el.value=kit[key]??'';}
    editorEl('profileEditorPillars').value=(kit.content_pillars||[]).join('\n');
    brandReferenceAssetIds=new Set((kit.reference_asset_ids||[]).map(Number));
    renderBrandReferences();syncBrandStatus('Brand Kit aktywnego profilu.');syncBrandPreview();
  }
  function closeProfileEditor(){editingProfileId='';brandReferenceAssetIds=new Set();const target=localStorage.getItem('contentos.ui.previousNonBrand')||'dashboard';window.ContentOSOperator?.navigate?.(target)||window.switchView?.(target);}
  async function saveProfileEditor(){
    const app=window.contentOS;if(!app||!editingProfileId)return;
    const buttons=[editorEl('profileEditorSave'),editorEl('profileEditorSaveBottom')].filter(Boolean);buttons.forEach(x=>x.disabled=true);syncBrandStatus('Zapisuję…');
    const body={category:editorEl('profileEditorCategory').value.trim(),website_url:editorEl('profileEditorWebsite').value.trim(),tagline:editorEl('profileEditorTagline').value.trim(),primary_color:editorEl('profileEditorPrimary').value,secondary_color:editorEl('profileEditorSecondary').value,accent_color:editorEl('profileEditorAccent').value,heading_font:editorEl('profileEditorHeadingFont').value.trim()||'Manrope',body_font:editorEl('profileEditorBodyFont').value.trim()||'Inter',brand_voice:editorEl('profileEditorVoice').value.trim(),visual_direction:editorEl('profileEditorVisualDirection').value.trim(),content_pillars:editorEl('profileEditorPillars').value.split(/\n+/).map(x=>x.trim()).filter(Boolean).slice(0,12),target_audience:editorEl('profileEditorAudience').value.trim(),reference_asset_ids:[...brandReferenceAssetIds],logo_path:editorEl('profileEditorLogo').value.trim(),source:'manual'};
    try{await app.api('/api/profiles/'+encodeURIComponent(editingProfileId)+'/brand-kit',{method:'PUT',body:JSON.stringify(body)});syncBrandStatus('Brand Kit zapisany.');window.ContentOSShell?.sync?.(true);app.toast?.('Brand Kit zapisany');}
    catch(error){syncBrandStatus('Nie udało się zapisać.');window.showError?.(error,{title:'Nie udało się zapisać Brand Kit',context:'Brand'});}
    finally{buttons.forEach(x=>x.disabled=false);}
  }

  window.openProfileEditor=openProfileEditor;

  function bindProfileEditor(){
    $('#editProfileBtn')?.addEventListener('click',openProfileEditor);
    $('#profileEditorClose')?.addEventListener('click',closeProfileEditor);
    $('#profileEditorCancel')?.addEventListener('click',closeProfileEditor);
    $('#profileEditorSave')?.addEventListener('click',saveProfileEditor);
    $('#profileEditorSaveBottom')?.addEventListener('click',saveProfileEditor);
    document.querySelectorAll('#brandView input,#brandView textarea').forEach(el=>el.addEventListener('input',syncBrandPreview));
    $('#brandReferenceAssets')?.addEventListener('click',event=>{const button=event.target.closest?.('[data-brand-reference]');if(!button)return;const id=Number(button.dataset.brandReference);if(brandReferenceAssetIds.has(id))brandReferenceAssetIds.delete(id);else if(brandReferenceAssetIds.size<24)brandReferenceAssetIds.add(id);renderBrandReferences();});
    window.addEventListener('keydown',event=>{
      if(event.key!=='Escape')return;
      if($('#brandView')?.classList.contains('active'))closeProfileEditor();
      else if($('#libraryDetailPane')?.classList.contains('library-focus-mode'))closeLibraryFocus();
    });
  }

  function bind(){
    [
      '#libraryTabs','#terminarzTabs','#calendarViewTabs','#postDirectionTabs','#postRangeTabs',
      '.library-view-toggle'
    ].forEach(enhanceSegmented);
    bindLibraryFocus();
    bindProfileEditor();
    bindScopedLibraryMotion();

    $('#profileSelect')?.addEventListener('change',()=>{
      setTimeout(()=>$$('.ui-segmented-enhanced').forEach(syncIndicator),120);
      closeLibraryFocus();
    });
    window.addEventListener('resize',()=>$$('.ui-segmented-enhanced').forEach(syncIndicator),{passive:true});
  }

  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',bind,{once:true});
  else bind();
})();
