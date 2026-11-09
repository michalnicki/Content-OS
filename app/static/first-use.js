/* First-use flow: one selected profile, one Facebook Page, one post.
 * Keep external publish explicit. Technical Comfy controls remain in System. */
(()=>{
  const $=id=>document.getElementById(id);
  const c=()=>window.contentOS;
  const escape=s=>String(s??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const allowedSizes={'square':[1024,1024],'post':[1024,1280],'story':[864,1536],'landscape':[1280,720]};
  let busy=false;
  let generatorBusy=false;
  let resumePost=false;
  let lastGeneratedAssetId=null;

  function activeFacebook(){
    return (c()?.state.providerConnections||[]).find(x=>
      x.provider==='facebook'&&x.status==='connected'&&
      (x.capabilities||[]).includes('publish')&&
      x.metadata?.selected_resource_id
    );
  }
  function composerFeedback(message){if($('postComposerFeedback'))$('postComposerFeedback').textContent=message;}

  async function suggestCopy(){
    const profileId=c()?.state.profileId;
    const topic=$('postCopyTopic')?.value.trim()||$('postComposerName')?.value.trim();
    const assetId=Number($('postComposerAsset')?.value||0);
    const status=$('postCopyStatus'),button=$('postCopySuggest');
    if((!topic||topic.length<3)&&!assetId){status.textContent='Podaj temat albo wybierz zdjęcie. AI może napisać copy na podstawie tego, co widzi na obrazie.';return;}
    const existingCopy=$('postComposerCaption')?.value.trim()||'';
    button.disabled=true;
    status.textContent='Przygotowuję 3 propozycje dopasowane do tego profilu…';
    $('postCopySuggestions').hidden=true;
    try{
      const result=await c().api('/api/profiles/'+encodeURIComponent(profileId)+'/copy/suggest',{
        method:'POST',body:JSON.stringify({topic,existing_copy:existingCopy,asset_id:assetId||null})
      });
      if(c().state.profileId!==profileId)throw new Error('Profil został zmieniony. Otwórz edytor ponownie.');
      const root=$('postCopySuggestions');
      root.replaceChildren();
      for(const [index,choice] of (result.options||[]).entries()){
        const button=document.createElement('button');
        button.type='button';button.className='post-copy-option';
        const title=document.createElement('strong');
        title.textContent='Wariant '+(index+1)+(choice.angle?' · '+choice.angle:'');
        const body=document.createElement('span');body.textContent=choice.caption;
        button.append(title,body);
        button.addEventListener('click',()=>{
          $('postComposerCaption').value=choice.caption;
          root.querySelectorAll('.post-copy-option').forEach(el=>el.classList.toggle('selected',el===button));
          status.textContent='Wariant wstawiony do edytora. Możesz go dowolnie zmieniać przed publikacją.';
        });
        root.appendChild(button);
      }
      root.hidden=false;
      status.textContent='Wybierz wariant i dopracuj go przed publikacją.';
    }catch(e){status.textContent='AI Copy jest niedostępne.';window.showError?.(e,{title:'AI Copy nie zadziałało',context:'Tworzenie posta'});}
    finally{button.disabled=false;}
  }
  async function openComposer(options={}){
    const state=c()?.state;
    if(!state?.profileId){c()?.toast('Najpierw wybierz profil');return;}
    let connection=activeFacebook();
    if(!connection){
      try{
        await c().loadIntegrations();
        connection=activeFacebook();
      }catch(_){}
    }
    const dialog=$('postComposerDialog');
    $('postComposerDestination').textContent=connection
      ? 'Strona: '+(connection.metadata.selected_resource_label||connection.external_account_label||'Facebook')
      : 'Draft / Review · Facebook nie jest obecnie gotowy do publikacji';
    $('postComposerName').value='';
    $('postComposerCaption').value='';
    $('postCopyTopic').value='';
    $('postCopySuggestions').hidden=true;
    $('postCopySuggestions').innerHTML='';
    $('postCopyStatus').textContent='';
    $('postComposerDate').value=String(options.scheduledFor||'').slice(0,16);
    const assets=(state.assets||[]).filter(x=>x.media_type==='image');
    $('postComposerAsset').innerHTML='<option value="">Bez zdjęcia, post tekstowy</option>'+
      assets.map(x=>'<option value="'+x.id+'">'+escape(x.filename)+'</option>').join('');
    if(options.assetId&&assets.some(x=>Number(x.id)===Number(options.assetId))){
      $('postComposerAsset').value=String(options.assetId);
    }
    updateImagePreview();
    updateComposerActions();
    composerFeedback('');
    $('postComposerSchedulerStatus').textContent='Planowanie sprawdza dostępność automatycznej publikacji. Zapis do Review nie publikuje posta.';
    dialog.hidden=false;
    (options.assetId?$('postCopyTopic'):$('postComposerCaption')).focus();
    updateScheduleAvailability();
  }
  function closeComposer(){if(!busy)$('postComposerDialog').hidden=true;}
  function updateComposerActions(){
    const scheduled=!!$('postComposerDate')?.value;
    if($('postComposerPublish'))$('postComposerPublish').hidden=scheduled;
    if($('postComposerSchedule'))$('postComposerSchedule').textContent=scheduled?'Zaplanuj na Facebooku':'Zaplanuj';
  }
  function updateImagePreview(){
    const id=Number($('postComposerAsset')?.value||0);
    const preview=$('postComposerPreview');
    if(!preview)return;
    preview.innerHTML=id
      ? '<img src="/api/assets/'+id+'/preview" alt="Podgląd zdjęcia do posta">'
      : '<span>Post tekstowy, bez zdjęcia</span>';
  }
  function resumeComposer(){
    const state=c()?.state;
    const previouslySelected=Number($('postComposerAsset').value||0);
    $('postComposerAsset').innerHTML='<option value="">Bez zdjęcia, post tekstowy</option>'+
      (state.assets||[]).filter(a=>a.media_type==='image')
        .map(a=>'<option value="'+a.id+'">'+escape(a.filename)+'</option>').join('');
    const desired=lastGeneratedAssetId||previouslySelected;
    if(desired&&[...$('postComposerAsset').options].some(o=>Number(o.value)===desired)){
      $('postComposerAsset').value=String(desired);
    }
    updateImagePreview();
    updateComposerActions();
    $('postComposerDialog').hidden=false;
    $('postComposerCaption').focus();
  }
  async function updateScheduleAvailability(){
    try{
      const [scheduler,policy]=await Promise.all([
        c().api('/api/scheduler/status'),
        c().api('/api/profiles/'+encodeURIComponent(c().state.profileId)+'/policy')
      ]);
      const ready=!!policy.publishing_enabled;
      $('postComposerSchedule').disabled=!ready;
      $('postComposerPublish').disabled=!ready;
      $('postComposerSchedulerStatus').textContent=!ready
        ? 'Publikowanie jest wyłączone w polityce profilu. Możesz zapisać post do Review.'
        : 'Zaplanuj: zapisze post bezpośrednio w terminarzu Meta (20 minut do 29 dni). Godzina w strefie odbiorców profilu. Nie wymaga lokalnego autopublish.';
    }catch(_){
      $('postComposerSchedule').disabled=true;
      $('postComposerPublish').disabled=true;
      $('postComposerSchedulerStatus').textContent='Nie można potwierdzić uprawnień do publikacji. Zapis do Review nadal działa.';
    }
  }
  async function savePost(mode){
    if(busy)return;
    const state=c()?.state;
    let connection=activeFacebook();
    if(mode!=='review'&&!connection){
      try{await c().loadIntegrations();connection=activeFacebook();}catch(_){}
      if(!connection){
        composerFeedback('Do planowania lub publikacji potrzebna jest aktywna strona Facebook. Zapis do Review działa bez połączenia.');
        return;
      }
    }
    const caption=$('postComposerCaption').value.trim();
    const assetId=Number($('postComposerAsset').value||0);
    if(!caption&&!assetId){composerFeedback('Dodaj tekst albo wybierz zdjęcie. Zdjęcie może zostać opublikowane bez copy.');return;}
    const localTime=$('postComposerDate').value;
    if(mode==='schedule'&&(!localTime||new Date(localTime)<=new Date())){
      composerFeedback('Wybierz przyszłą datę i godzinę publikacji.');return;
    }
    if(mode==='publish'&&!confirm('Opublikować teraz na stronie „'+(connection.metadata.selected_resource_label||connection.external_account_label)+'”?')){
      return;
    }
    if(mode==='schedule'&&!confirm('Zaplanować automatyczną publikację na Facebooku na wybraną godzinę?'))return;
    busy=true;
    for(const id of ['postComposerSave','postComposerSchedule','postComposerPublish'])$(id).disabled=true;
    composerFeedback('Zapisuję post…');
    try{
      const payload={
        profile_id:state.profileId,
        title:$('postComposerName').value.trim()||caption.slice(0,70)||(state.assets.find(x=>Number(x.id)===assetId)?.filename||'Post ze zdjęciem'),
        format:assetId?'photo':'text',
        caption,
        platforms:['facebook'],
        asset_ids:assetId?[assetId]:[],
        publish_at:mode==='schedule'?localTime:null
      };
      const post=await c().api('/api/posts',{method:'POST',body:JSON.stringify(payload)});
      if(mode==='publish'){
        await c().api('/api/posts/'+post.id+'/status',{
          method:'PATCH',body:JSON.stringify({status:'APPROVED'})
        });
      }
      if(mode==='schedule'){
        composerFeedback('Zapisuję termin bezpośrednio na Facebooku i weryfikuję jego potwierdzenie…');
        const scheduled=await c().api('/api/posts/'+post.id+'/status',{method:'PATCH',body:JSON.stringify({status:'APPROVED'})});
        if(!scheduled.meta_scheduled)throw new Error('Meta nie potwierdziło zaplanowania. Sprawdź szczegóły posta.');
      }
      if(mode==='publish'){
        composerFeedback('Wysyłam post do Facebooka…');
        const result=await c().api('/api/posts/'+post.id+'/publish',{method:'POST'});
        if(!result.ok){
          throw new Error('Facebook nie potwierdził publikacji. Sprawdź status posta #'+post.id+' przed ponowieniem.');
        }
      }
      $('postComposerDialog').hidden=true;
      resumePost=false;
      lastGeneratedAssetId=null;
      c().toast(mode==='publish'?'Post opublikowany':mode==='schedule'?'Post zaplanowany na Facebooku':'Post zapisany do Review');
      await c().refresh();
      c().switchView(mode==='schedule'?'calendar':'dashboard');
    }catch(e){
      composerFeedback('Post mógł zostać zapisany. '+(e.message||'Błąd')+' Sprawdź Review przed ponowną próbą.');
      await c().refresh().catch(()=>{});
    }finally{
      busy=false;
      for(const id of ['postComposerSave','postComposerPublish'])$(id).disabled=false;
      await updateScheduleAvailability();
    }
  }

  function renderManualPosts(){
    const root=$('manualPostQueue');
    if(!root||!c())return;
    const rows=(c().state.posts||[]).filter(p=>p.platforms?.includes('facebook')&&
      ['WAITING_FOR_HUMAN','APPROVED','SCHEDULED','PUBLISH_UNKNOWN','ERROR'].includes(p.status));
    root.innerHTML=rows.length?
      '<div class="section-head"><div><h2>Posty do obsługi</h2><p>Treść, zatwierdzenie i stan publikacji w jednym miejscu.</p></div></div>'+
      rows.slice(0,20).map(p=>{
        const image=p.assets?.find(a=>a.media_type==='image');
        return '<article class="post-card first-use-post-card">'+
          (image?'<img src="/api/assets/'+image.id+'/preview" alt="" loading="lazy">':'')+
          '<div><strong>'+escape(p.title||'Post')+'</strong><p>'+escape(p.caption||'')+'</p>'+
          '<small>'+escape(p.status==='SCHEDULED'?(p.meta_scheduled?'Zaplanowany na Facebooku':'Zaplanowany lokalnie'):p.status)+(p.publish_at?' · '+escape(p.publish_at):'')+'</small></div>'+
          '<div class="post-composer-actions">'+
          '<button class="button secondary" data-manual-manage="'+p.id+'">Szczegóły / edycja</button>'+
          (p.status==='WAITING_FOR_HUMAN'?'<button class="button secondary" data-manual-approve="'+p.id+'">Zatwierdź</button>':'')+
          (['APPROVED','SCHEDULED'].includes(p.status)?'<button class="button primary" data-manual-publish="'+p.id+'">Opublikuj teraz</button>':'')+
          (['WAITING_FOR_HUMAN','APPROVED','SCHEDULED','ERROR'].includes(p.status)?'<button class="button secondary" data-manual-cancel="'+p.id+'">Usuń z planu</button>':'')+
          '</div></article>';
      }).join(''):'';
  }
  async function handlePostCardClick(e){
    const manage=e.target.closest('[data-manual-manage]');
    if(manage){window.openDailyPost(Number(manage.dataset.manualManage));return;}
    const approve=e.target.closest('[data-manual-approve]');
    const publish=e.target.closest('[data-manual-publish]');
    const cancel=e.target.closest('[data-manual-cancel]');
    if(!approve&&!publish&&!cancel)return;
    const action=approve?'manualApprove':publish?'manualPublish':'manualCancel';
    const id=Number((approve||publish||cancel).dataset[action]);
    const post=c().state.posts.find(x=>x.id===id);
    if(!post||post.profile_id!==c().state.profileId)return;
    const button=approve||publish||cancel;
    button.disabled=true;
    try{
      // Do not trust an old card: another user or scheduler may have changed
      // this post since the last Review refresh.
      const current=await c().api('/api/posts/'+id);
      if(current.profile_id!==c().state.profileId){
        throw new Error('Wybrany profil zmienił się. Odśwież Review.');
      }
      const allowed=approve?['WAITING_FOR_HUMAN']:publish?['APPROVED','SCHEDULED']:['WAITING_FOR_HUMAN','APPROVED','SCHEDULED','ERROR'];
      if(!allowed.includes(current.status)){
        throw new Error('Status posta #'+id+' zmienił się na '+current.status+'. Odśwież Review; nic nie zostało opublikowane przez ten przycisk.');
      }
      if(publish&&!confirm('Opublikować teraz post #'+id+' na Facebooku?'))return;
      if(cancel&&!confirm('Usunąć post #'+id+' z planu? Jeśli był zaplanowany w Meta, usuniemy też termin w Facebooku.'))return;
      if(approve)await c().api('/api/posts/'+id+'/status',{method:'PATCH',body:JSON.stringify({status:'APPROVED'})});
      else if(cancel)await c().api('/api/posts/'+id+'/cancel',{method:'POST'});
      else{
        const endpoint=current.status==='SCHEDULED'?'/publish-now':'/publish';
        const result=await c().api('/api/posts/'+id+endpoint,{method:'POST'});
        if(!result.ok)throw new Error('Publikacja nie została potwierdzona. Sprawdź status przed ponowieniem.');
      }
      c().toast(approve?'Post zatwierdzony':cancel?'Usunięto z planu':'Post opublikowany');
    }catch(err){window.showError?.(err,{title:'Nie udało się wykonać operacji na poście',context:'Review / publikacja'});}
    finally{
      await c().refresh().catch(()=>{});
      button.disabled=false;
    }
  }

  function openImageGenerator(){
    if(!$('libraryGenerationMount'))return;
    resumePost=!$('postComposerDialog').hidden;
    $('postComposerDialog').hidden=true;
    c().switchView('library');
    const mount=$('libraryGenerationMount');
    mount.hidden=false;
    renderGenerator();
    if($('quickImageReturn'))$('quickImageReturn').hidden=!resumePost;
    $('quickImagePrompt')?.focus();
  }
  function renderGenerator(){
    const root=$('libraryGenerationMount'),state=c()?.state;
    if(!root||!state)return;
    if(root.dataset.ready==='true')return;
    root.dataset.ready='true';
    root.innerHTML='<div class="quick-image-card"><div class="section-head"><div><h2>Wygeneruj zdjęcie</h2><p>Opisz dokładnie obraz. Ten brief jest nadrzędny i nie zostanie zastąpiony tematyką profilu.</p></div><button class="button secondary" type="button" id="quickImageClose">Zamknij</button></div>'+
      '<label>Brief obrazu<textarea id="quickImagePrompt" rows="4" placeholder="Np. Carbonara na drewnianym stole, ciepłe światło, bez napisów"></textarea></label>'+
      '<label>Format<select id="quickImageFormat"><option value="post">Post 4:5</option><option value="square">Kwadrat 1:1</option><option value="story">Relacja 9:16</option><option value="landscape">Poziomy 16:9</option></select></label>'+
      '<div class="integration-actions"><button id="quickImageGenerate" class="button primary" type="button">Generuj obraz</button>'+
      '<button id="quickImageReturn" class="button secondary" type="button" '+(resumePost?'':'hidden')+'>Wróć do posta</button>'+
      '<span id="quickImageStatus" role="status">Gotowe do generacji</span></div></div>';
    $('quickImageClose').addEventListener('click',()=>{root.hidden=true;root.dataset.ready='false';root.innerHTML='';});
    $('quickImageGenerate').addEventListener('click',generateImage);
    $('quickImageReturn').addEventListener('click',resumeComposer);
  }
  async function generateImage(){
    if(generatorBusy)return;
    const state=c()?.state;
    const prompt=$('quickImagePrompt').value.trim();
    if(!prompt){$('quickImageStatus').textContent='Podaj brief obrazu.';return;}
    generatorBusy=true;
    const btn=$('quickImageGenerate'),status=$('quickImageStatus');
    btn.disabled=true;
    status.textContent='Asystent przygotowuje obraz z briefu…';
    const profileId=state.profileId,api=c().api;
    try{
      const queued=await api('/api/profiles/'+encodeURIComponent(profileId)+'/comfy/generate',{
        method:'POST',body:JSON.stringify({
          user_brief:prompt,format:$('quickImageFormat').value
        })
      });
      $('quickImagePrompt').value='';
      for(let attempt=0;attempt<90;attempt++){
        if(c().state.profileId!==profileId){status.textContent='Przełączono profil. Sprawdź Library poprzedniego profilu.';return;}
        await new Promise(resolve=>setTimeout(resolve,2500));
        const result=await api('/api/profiles/'+encodeURIComponent(profileId)+'/comfy/prompts/'+encodeURIComponent(queued.prompt_id));
        status.textContent='Generowanie: '+(result.status||'w kolejce')+'…';
        if(result.outputs?.length){
          const collected=await api('/api/profiles/'+encodeURIComponent(profileId)+'/comfy/prompts/'+encodeURIComponent(queued.prompt_id)+'/collect',{
            method:'POST',body:JSON.stringify({template_id:queued.template_id})
          });
          await c().refresh();
          lastGeneratedAssetId=collected.registered_assets?.[0]?.id||null;
          status.textContent='Gotowe. Zapisano '+(collected.registered_assets||[]).length+' plików do Biblioteki. Możesz je dodać do posta.';
          return;
        }
        if(['error','failed','completed_no_outputs'].includes(result.status)){
          throw new Error('ComfyUI zakończyło zadanie bez obrazu: '+result.status);
        }
      }
      status.textContent='Generowanie trwa dłużej niż zwykle. Sprawdź ComfyUI i historię jobów w System.';
    }catch(e){status.textContent='Generowanie zatrzymane.';window.showError?.(e,{title:'Nie udało się wygenerować obrazu',context:'Library / ComfyUI'});}
    finally{generatorBusy=false;btn.disabled=false;}
  }
  function init(){
    if(!c())return;
    $('createPostBtn')?.addEventListener('click',openComposer);
    $('postComposerClose')?.addEventListener('click',closeComposer);
    $('postComposerSave')?.addEventListener('click',()=>savePost('review'));
    $('postComposerSchedule')?.addEventListener('click',()=>{
      const input=$('postComposerDate');
      if(!input?.value){
        composerFeedback('Wybierz datę i godzinę publikacji.');
        try{input?.showPicker?.();}catch(_){}
        input?.focus();
        return;
      }
      savePost('schedule');
    });
    $('postComposerPublish')?.addEventListener('click',()=>savePost('publish'));
    $('postComposerGenerate')?.addEventListener('click',openImageGenerator);
    $('postComposerAsset')?.addEventListener('change',()=>{updateImagePreview();$('postCopyStatus').textContent='';});
    $('postComposerDate')?.addEventListener('change',()=>{updateComposerActions();composerFeedback('');});
    $('postCopySuggest')?.addEventListener('click',suggestCopy);
    $('libraryGenerateBtn')?.addEventListener('click',openImageGenerator);
    $('manualPostQueue')?.addEventListener('click',handlePostCardClick);
    $('postComposerDialog')?.addEventListener('click',event=>{if(event.target===$('postComposerDialog'))closeComposer();});
    document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!$('postComposerDialog')?.hidden)closeComposer();});
    window.renderManualPosts=renderManualPosts;
    window.openPostComposer=openComposer;
    renderManualPosts();
  }
  init();
})();
