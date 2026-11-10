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
    return {
      category:'',website_url:'',tagline:'',
      primary_color:'#F2A07B',secondary_color:'#1E252B',accent_color:'#C9F27B',
      heading_font:'Manrope',body_font:'Inter',brand_voice:'',logo_path:''
    };
  }

  let editingProfileId='';
  function editorEl(id){return document.getElementById(id);}

  function syncBrandPreview(){
    const card=editorEl('profileEditorPreviewCard');if(!card)return;
    const app=window.contentOS;
    const profile=app?.state?.profiles?.find(p=>p.id===editingProfileId);
    const name=profile?.name||'Profil';
    const category=editorEl('profileEditorCategory')?.value||'Marka';
    const tagline=editorEl('profileEditorTagline')?.value||'Spójny system wizualny dla wszystkich formatów.';
    const heading=editorEl('profileEditorHeadingFont')?.value||'Manrope';
    const body=editorEl('profileEditorBodyFont')?.value||'Inter';
    const primary=editorEl('profileEditorPrimary')?.value||'#F2A07B';
    const secondary=editorEl('profileEditorSecondary')?.value||'#1E252B';
    const accent=editorEl('profileEditorAccent')?.value||'#C9F27B';
    card.style.setProperty('--brand-primary',primary);
    card.style.setProperty('--brand-secondary',secondary);
    card.style.setProperty('--brand-accent',accent);
    editorEl('profileEditorPreviewCategory').textContent=category;
    editorEl('profileEditorPreviewName').textContent=name;
    editorEl('profileEditorPreviewName').style.fontFamily=heading;
    editorEl('profileEditorPreviewTagline').textContent=tagline;
    editorEl('profileEditorPreviewTagline').style.fontFamily=body;
  }

  async function openProfileEditor(){
    const app=window.contentOS;if(!app?.state?.profileId)return;
    editingProfileId=app.state.profileId;
    const profile=app.state.profiles.find(p=>p.id===editingProfileId);
    const modal=editorEl('profileEditorModal');if(!modal)return;
    editorEl('profileEditorProfileName').textContent=profile?.name||editingProfileId;
    editorEl('profileEditorProfileType').textContent=profile?.profile_type||'brand';
    editorEl('profileEditorProfileDescription').textContent=profile?.description||'Brak opisu profilu';
    editorEl('profileEditorStatus').textContent='Ładuję Brand Kit…';
    modal.classList.add('open');
    modal.setAttribute('aria-hidden','false');
    document.body.style.overflow='hidden';
    let kit=brandDefaults();
    try{kit={...kit,...await app.api('/api/profiles/'+encodeURIComponent(editingProfileId)+'/brand-kit')};}
    catch(error){window.showError?.(error,{title:'Nie udało się wczytać Brand Kit',context:'Edycja profilu'});}
    if(app.state.profileId!==editingProfileId)return;
    const map={
      profileEditorCategory:'category',profileEditorWebsite:'website_url',profileEditorTagline:'tagline',
      profileEditorPrimary:'primary_color',profileEditorSecondary:'secondary_color',profileEditorAccent:'accent_color',
      profileEditorHeadingFont:'heading_font',profileEditorBodyFont:'body_font',
      profileEditorVoice:'brand_voice',profileEditorLogo:'logo_path'
    };
    for(const [id,key] of Object.entries(map)){const el=editorEl(id);if(el)el.value=kit[key]??'';}
    editorEl('profileEditorStatus').textContent='Zmiany dotyczą Brand Kit tego profilu.';
    syncBrandPreview();
  }

  function closeProfileEditor(){
    const modal=editorEl('profileEditorModal');
    modal?.classList.remove('open');
    modal?.setAttribute('aria-hidden','true');
    document.body.style.overflow='';
    editingProfileId='';
  }

  async function saveProfileEditor(){
    const app=window.contentOS;if(!app||!editingProfileId)return;
    const profileId=editingProfileId;
    const button=editorEl('profileEditorSave');
    button.disabled=true;
    editorEl('profileEditorStatus').textContent='Zapisuję…';
    const body={
      category:editorEl('profileEditorCategory').value.trim(),
      website_url:editorEl('profileEditorWebsite').value.trim(),
      tagline:editorEl('profileEditorTagline').value.trim(),
      primary_color:editorEl('profileEditorPrimary').value,
      secondary_color:editorEl('profileEditorSecondary').value,
      accent_color:editorEl('profileEditorAccent').value,
      heading_font:editorEl('profileEditorHeadingFont').value.trim()||'Manrope',
      body_font:editorEl('profileEditorBodyFont').value.trim()||'Inter',
      brand_voice:editorEl('profileEditorVoice').value.trim(),
      logo_path:editorEl('profileEditorLogo').value.trim(),
      source:'manual'
    };
    try{
      await app.api('/api/profiles/'+encodeURIComponent(profileId)+'/brand-kit',{method:'PUT',body:JSON.stringify(body)});
      editorEl('profileEditorStatus').textContent='Brand Kit zapisany.';
      window.ContentOSShell?.sync?.(true);
      app.toast?.('Brand Kit zapisany');
      setTimeout(closeProfileEditor,450);
    }catch(error){
      editorEl('profileEditorStatus').textContent='Nie udało się zapisać.';
      window.showError?.(error,{title:'Nie udało się zapisać Brand Kit',context:'Edycja profilu'});
    }finally{button.disabled=false;}
  }

  function bindProfileEditor(){
    $('#editProfileBtn')?.addEventListener('click',openProfileEditor);
    $('#profileEditorClose')?.addEventListener('click',closeProfileEditor);
    $('#profileEditorCancel')?.addEventListener('click',closeProfileEditor);
    $('#profileEditorBackdrop')?.addEventListener('click',closeProfileEditor);
    $('#profileEditorSave')?.addEventListener('click',saveProfileEditor);
    $$('#profileEditorModal input,#profileEditorModal textarea').forEach(el=>el.addEventListener('input',syncBrandPreview));
    window.addEventListener('keydown',event=>{
      if(event.key!=='Escape')return;
      if($('#profileEditorModal')?.classList.contains('open'))closeProfileEditor();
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
