let reviewItems = [];
let reviewPosition = 0;
let optionPosition = 0;
let mediaPosition = 0;
let reviewEditing = false;
let copyChatState = null;
let reviewBusy = false;
let reviewRemaining = 0;
let reviewPublishing = false;

function activeGroup(){ return reviewItems[reviewPosition] || null; }
function activeOption(){
  const group=activeGroup();
  if(!group||!group.options?.length) return null;
  if(optionPosition>=group.options.length) optionPosition=0;
  return group.options[optionPosition];
}
function reviewMedia(option){
  const assets=(option?.assets||[]).filter(a=>["image","video"].includes(a.media_type));
  if(!assets.length) return '<div class="review-card-media empty"><div><strong>Materiał niedostępny</strong><span>Opcja istnieje, ale nie ma jeszcze podglądu assetu.</span></div></div>';
  if(mediaPosition>=assets.length)mediaPosition=0;
  const selected=assets[mediaPosition]||assets[0];
  const counter=assets.length>1?'<div class="review-counter">'+(mediaPosition+1)+' / '+assets.length+'</div>':(selected.media_type==="video"?'<div class="review-counter">VIDEO</div>':'');
  const media=selected.media_type==="video"
    ? '<video class="review-video" src="/api/assets/'+selected.id+'/media" controls autoplay muted loop playsinline poster="'+selected.preview_url+'"></video>'
    : '<img src="'+selected.preview_url+'" alt="'+esc(selected.filename)+'">';
  const carousel=assets.length>1
    ? '<button class="review-media-nav prev" type="button" onclick="stepReviewMedia(-1)" aria-label="Poprzedni slajd">‹</button>'+
      '<button class="review-media-nav next" type="button" onclick="stepReviewMedia(1)" aria-label="Następny slajd">›</button>'
    : '';
  return '<div class="review-card-media">'+media+counter+carousel+'</div>';
}
function decisionNotice(result){
  const notice=document.querySelector('#reviewDecisionNotice');if(!notice||!result)return;
  notice.textContent=result.scheduling_error
    ? 'Zaakceptowano. Planowanie wymaga uwagi: '+result.scheduling_error
    : 'Zaakceptowano. '+(result.publish_at?'Termin: '+fmtDate(result.publish_at)+'. ':'')+(reviewPublishing?'Publikacja podlega ustawieniom profilu.':'Publikacja zewnętrzna jest wyłączona w profilu.');
  notice.dataset.profile=state.profileId;
  notice.hidden=false;
}
function renderReviewDeck(feed){
  const notice=document.querySelector('#reviewDecisionNotice');
  if(notice&&notice.dataset.profile!==state.profileId){notice.hidden=true;notice.textContent='';}
  reviewPublishing=!!feed.publishing_enabled;
  const current=activeGroup(),currentKey=current?(current.manual_post_id?'post-'+current.manual_post_id:'slot-'+current.slot_id):null;
  const groups=Array.isArray(feed)?feed:feed.items||[];
  reviewItems=groups.filter(g=>g.options?.length);
  reviewRemaining=Array.isArray(feed)?groups.length:feed.remaining;
  if(feed.last_decision)decisionNotice(feed.last_decision);
  const preserved=currentKey?reviewItems.findIndex(g=>(g.manual_post_id?'post-'+g.manual_post_id:'slot-'+g.slot_id)===currentKey):-1;
  if(preserved>=0)reviewPosition=preserved;else{reviewPosition=0;optionPosition=0;mediaPosition=0;reviewEditing=false;}
  renderCurrentReview();
}
function setReviewBusy(value){
  reviewBusy=value;
  document.querySelectorAll('#queue .review-actions-bar button').forEach(button=>button.disabled=value);
  document.querySelector('#activeReviewCard')?.setAttribute('aria-busy',String(value));
}
function renderCurrentReview(){
  const root=document.querySelector("#queue");if(!root)return;
  if(!reviewItems.length){
    root.innerHTML=renderReviewSystemState();
    return;
  }
  if(reviewPosition>=reviewItems.length)reviewPosition=0;
  const group=activeGroup(),option=activeOption();
  if(!group||!option){root.innerHTML='<div class="review-empty">Brak poprawnej opcji Review.</div>';return;}
  const queue=reviewItems.map((item,index)=>{
    const selected=index===reviewPosition,first=item.options?.[0]?.assets?.[0],thumb=first?'<img src="'+first.preview_url+'" alt="">':'<span class="review-queue-empty">'+(index+1)+'</span>';
    return '<button type="button" class="review-queue-item '+(selected?'active':'')+'" onclick="selectReviewGroup('+index+')" aria-current="'+selected+'">'+
      '<span class="review-queue-thumb">'+thumb+'</span><span class="review-queue-copy"><strong>'+esc(item.theme||item.options?.[0]?.caption||'Bez tematu')+'</strong><small>'+esc(item.profile_name||item.profile_id||state.profileId)+' · '+esc(item.format||'post')+'</small></span></button>';
  }).join('');
  const variants=group.options.length>1?group.options.map((x,i)=>{
    const first=(x.assets||[])[0];
    const visual=first?'<img src="'+first.preview_url+'" alt="">':'<span class="variant-empty">'+(i+1)+'</span>';
    const score=Math.round((x.score||0)*100);
    return '<button class="review-variant '+(i===optionPosition?'active':'')+'" onclick="selectReviewOption('+i+')">'+
      '<span class="review-variant-media">'+visual+'</span>'+
      '<span class="review-variant-copy"><strong>Wariant '+(i+1)+'</strong><small>QA '+score+'/100</small></span>'+
    '</button>';
  }).join(''):'';
  const when=fmtDate(group.scheduled_for);
  const optionRationale=option.rationale?'<div class="review-ai-note"><span>Dlaczego ten wariant</span><p>'+esc(option.rationale)+'</p></div>':'';
  root.innerHTML='<div class="review-workspace">'+
    '<aside class="review-queue-panel"><header><div><span class="ui-label">KOLEJKA</span><h3>'+reviewRemaining+' do decyzji</h3></div><span>'+(reviewPosition+1)+' / '+reviewItems.length+'</span></header><div class="review-queue-list">'+queue+'</div></aside>'+
    '<article class="review-card '+(reviewEditing?'review-editing':'')+'" id="activeReviewCard">'+
      '<div class="review-visual-column">'+reviewMedia(option)+'</div>'+
      '<aside class="review-inspector"><div class="review-card-body">'+
        '<div class="review-card-head"><div class="review-card-title"><span class="eyebrow">WYBRANA PROPOZYCJA</span><p class="review-provenance">'+esc(group.profile_name||group.profile_id||state.profileId)+' · '+esc(group.origin==='content_run'?'Content Run #'+group.session_id:group.origin==='manual'?'Utworzono ręcznie':'Sesja #'+group.session_id)+'</p><h3>'+esc(group.theme||"Bez tematu")+'</h3><span>'+esc(group.platform||"instagram")+' · '+esc(group.format||"photo")+' · '+esc(group.content_tier||"STANDARD")+' · '+esc(when)+'</span></div><span class="pill">'+(option.score==null?'Ocena ręczna':'QA '+Math.round(option.score*100)+'/100')+'</span></div>'+
        (group.options.length>1?'<div class="review-variants"><div class="review-subhead"><span>Warianty</span><small>'+group.options.length+' propozycje</small></div>'+variants+'</div>':'')+
        '<div class="review-subhead"><span>Copy</span><button type="button" class="review-copy-assist" onclick="openCopyChat()">Warianty AI</button></div><div class="review-copy">'+esc(option.caption||"Brak copy")+'</div><textarea id="reviewCopyEditor" class="review-copy-editor" maxlength="20000">'+esc(option.caption||"")+'</textarea>'+optionRationale+'<div class="review-context"><span>'+esc(group.objective||"")+'</span><span>'+esc(group.rationale||"")+'</span></div></div>'+
        '<div class="review-actions-bar"><button class="review-action decline" onclick="declineCurrent()">Odrzuć</button><button class="review-action edit" onclick="editCurrentCopy()">Poproś o zmiany / edytuj</button><button class="review-action cancel" onclick="cancelCurrentEdit()">Anuluj</button><button class="review-action save" onclick="saveCurrentCopy()">Zapisz zmiany</button><button class="review-action approve" onclick="approveCurrent()">Akceptuj</button></div><p class="review-decision-boundary">Akceptacja tworzy trwały obiekt wewnętrzny. Publikacja nadal zależy od polityki profilu.</p>'+
      '</aside></article></div>';
  if(reviewEditing){
    requestAnimationFrame(()=>setTimeout(()=>{const editor=document.querySelector('#reviewCopyEditor');if(editor){editor.focus();editor.setSelectionRange(editor.value.length,editor.value.length);}},0));
  }
}
function renderReviewSystemState(){
  const assets=(state.assets||[]);
  const sessions=(state.sessions||[]);
  const active=sessions.find(x=>['NEW','QUEUED','RUNNING','STRATEGY_READY','PLANNED'].includes(String(x.status||'')));
  const failed=sessions.find(x=>['FAILED','ERROR'].includes(String(x.status||'')));
  const bootstrap=state.bootstrap||{};
  const coverage=(bootstrap.calendar||{}).coverage_days||0;
  const analyzed=(bootstrap.media||{}).ai_analyzed||0;
  if(failed){
    return '<div class="review-deck"><article class="review-state-card blocked"><div class="state-orbit danger">!</div><span class="eyebrow">WYMAGA UWAGI</span><h3>Produkcja została zatrzymana</h3><p>Jedna z sesji zakończyła się błędem. Automat nie udaje, że wszystko działa.</p><div class="review-state-meta"><span>Sesja #'+esc(failed.id)+'</span><span>'+esc(failed.status)+'</span></div><button class="button secondary" onclick="switchView(\'settings\')">Otwórz System</button></article></div>';
  }
  if(active){
    const jobs=active.jobs||[];
    const running=jobs.find(j=>['RUNNING','WAITING_EXTERNAL'].includes(String(j.status||'')));
    const done=jobs.filter(j=>String(j.status||'')==='DONE').length;
    const total=jobs.length||1;
    const stage=running?.type||'Przygotowanie';
    const pct=Math.max(8,Math.round((done/total)*100));
    return '<div class="review-deck"><article class="review-state-card working"><div class="state-orbit"><span></span></div><span class="eyebrow">CONTENT OS PRACUJE</span><h3>Przygotowuję kolejne propozycje</h3><p>Nie musisz nic robić. Karta Review pojawi się tutaj, gdy materiał przejdzie selekcję i Quality Gate.</p><div class="production-progress"><div><span style="width:'+pct+'%"></span></div><strong>'+pct+'%</strong></div><div class="review-state-meta"><span>Teraz: '+esc(stage)+'</span><span>'+done+'/'+total+' etapów</span></div><div class="review-state-foot">'+assets.length+' materiałów · '+analyzed+' przeanalizowanych przez AI</div></article></div>';
  }
  if(!assets.length){
    return '<div class="review-deck"><article class="review-state-card no-media"><div class="state-orbit muted">＋</div><span class="eyebrow">BRAK MATERIAŁÓW</span><h3>Najpierw zbuduj bibliotekę</h3><p>Po dodaniu zdjęć lub wideo Content OS zacznie je indeksować, oceniać i dopasowywać do planu.</p><button class="button primary" onclick="switchView(\'library\')">Przejdź do Biblioteki</button></article></div>';
  }
  if(coverage>=21){
    return '<div class="review-deck"><article class="review-state-card covered"><div class="state-orbit ok">✓</div><span class="eyebrow">WSZYSTKO POD KONTROLĄ</span><h3>Nic nie czeka na decyzję</h3><p>Kalendarz ma obecnie około '+coverage+' dni pokrycia. Gdy pojawią się nowe propozycje, zobaczysz je dokładnie tutaj.</p><div class="review-state-foot">'+assets.length+' materiałów w bibliotece</div></article></div>';
  }
  return '<div class="review-deck"><article class="review-state-card idle"><div class="state-orbit muted">···</div><span class="eyebrow">KOLEJKA REVIEW</span><h3>Brak kandydatów do decyzji</h3><p>W tej chwili żaden gotowy materiał nie czeka na kontrolę. Nowe propozycje pojawią się tutaj po przejściu produkcji i QA.</p><button class="button primary" onclick="buildCalendarNow()">Uruchom produkcję kandydatów</button></article></div>';
}

function selectReviewGroup(index){reviewPosition=index;optionPosition=0;mediaPosition=0;reviewEditing=false;renderCurrentReview();}
function selectReviewOption(index){
  optionPosition=index;mediaPosition=0;reviewEditing=false;renderCurrentReview();
}
function selectReviewMedia(index){mediaPosition=index;renderCurrentReview();}
function stepReviewMedia(delta){
  const assets=(activeOption()?.assets||[]).filter(a=>["image","video"].includes(a.media_type));
  if(assets.length<2)return;
  mediaPosition=(mediaPosition+delta+assets.length)%assets.length;
  renderCurrentReview();
}
async function approveCurrent(){
  clearCopyChat();
  const group=activeGroup(),option=activeOption();if(!group||!option||reviewBusy)return;
  setReviewBusy(true);
  try{
    if(group.manual_post_id){
      const result=await api('/api/review/posts/'+group.manual_post_id+'/approve',{method:'POST'});
      decisionNotice(result);
      toast('Post zaakceptowany');
    }else{
      const result=await api('/api/review/options/'+option.id+'/approve',{method:'POST'});
      decisionNotice(result);
      toast(result.scheduling_error?'Zaakceptowano; sprawdź termin':'Zaakceptowano');
    }
    reviewItems.splice(reviewPosition,1);
    if(reviewPosition>=reviewItems.length)reviewPosition=Math.max(0,reviewItems.length-1);
    optionPosition=0;mediaPosition=0;
    await refresh();
  }catch(e){window.showError?.(e,{title:'Nie udało się zaakceptować propozycji',context:'Review'});}
  finally{setReviewBusy(false);}
}
async function declineCurrent(){
  clearCopyChat();
  const group=activeGroup(),option=activeOption();if(!group||!option||reviewBusy)return;
  setReviewBusy(true);
  try{
    if(group.manual_post_id){
      await api('/api/posts/'+group.manual_post_id+'/status',{method:'PATCH',body:JSON.stringify({status:'REJECTED'})});
      reviewItems.splice(reviewPosition,1);
      if(reviewPosition>=reviewItems.length)reviewPosition=Math.max(0,reviewItems.length-1);
      optionPosition=0;mediaPosition=0;
      toast('Post odrzucony');
      await refresh();
      return;
    }
    await api('/api/review/options/'+option.id+'/reject',{method:'POST'});
    group.options.splice(optionPosition,1);
    if(!group.options.length){
      reviewItems.splice(reviewPosition,1);
      if(reviewPosition>=reviewItems.length)reviewPosition=Math.max(0,reviewItems.length-1);
      optionPosition=0;
    }else if(optionPosition>=group.options.length){
      optionPosition=group.options.length-1;
    }
    toast('Wariant odrzucony');
    await refresh();
  }catch(e){window.showError?.(e,{title:'Nie udało się odrzucić propozycji',context:'Review'});}
  finally{setReviewBusy(false);}
}
function copyChatAssetId(option){
  const asset=(option?.assets||[]).find(a=>a.media_type==='image');
  return asset?.id||null;
}
function copyChatProfileId(){
  return state.profileId||activeGroup()?.profile_id||'';
}
function copyChatConversationPrompt(){
  if(!copyChatState)return '';
  const lines=(copyChatState.messages||[]).slice(-8).map(m=>(m.role==='user'?'Użytkownik: ':'AI: ')+m.text);
  return lines.join('\n');
}
function renderCopyChat(){
  const dialog=document.querySelector('#copyChatDialog');
  if(!dialog||!copyChatState)return;
  const variants=document.querySelector('#copyChatVariants');
  const messages=document.querySelector('#copyChatMessages');
  const apply=document.querySelector('#copyChatApply');
  const selected=copyChatState.options?.[copyChatState.selectedIndex];
  variants.innerHTML=
    '<div class="copy-chat-tabs">'+
      (copyChatState.options||[]).map((o,i)=>
        '<button type="button" class="copy-chat-tab '+(copyChatState.selectedIndex===i?'active':'')+'" onclick="selectCopyChatVariant('+i+')">'+
          '<span>Wariant '+(i+1)+'</span><strong>'+esc(o.angle||'Propozycja')+'</strong>'+
        '</button>'
      ).join('')+
    '</div>'+
    (selected
      ? '<article class="copy-chat-preview">'+
          '<div class="copy-chat-preview-head"><span>Wybrany wariant</span><strong>'+esc(selected.angle||'Propozycja')+'</strong></div>'+
          '<p>'+esc(selected.caption||'')+'</p>'+
        '</article>'
      : '<div class="copy-chat-preview empty">Generuję warianty…</div>');
  messages.innerHTML=(copyChatState.messages||[]).map(m=>
    '<div class="copy-chat-message '+(m.role==='user'?'user':'assistant')+'"><span>'+(m.role==='user'?'Ty':'AI')+'</span><p>'+esc(m.text)+'</p></div>'
  ).join('');
  if(messages)messages.scrollTop=messages.scrollHeight;
  if(apply)apply.disabled=!selected?.caption||copyChatState.loading;
  const send=document.querySelector('#copyChatSend');
  if(send){send.disabled=copyChatState.loading;send.textContent=copyChatState.loading?'Piszę…':'Wyślij';}
  const input=document.querySelector('#copyChatInput');if(input)input.disabled=copyChatState.loading;
}
async function generateCopyChatOptions(instruction,initial=false){
  if(!copyChatState)return;
  const option=activeOption();if(!option)return;
  copyChatState.loading=true;renderCopyChat();
  const history=copyChatConversationPrompt();
  const topic=initial
    ? 'Zaproponuj 3 wyraźnie różne alternatywne wersje tego copy. Zachowaj wszystkie potwierdzone fakty i sens posta.'
    : instruction;
  const prompt=history ? topic+'\n\nKontekst rozmowy roboczej:\n'+history : topic;
  try{
    const result=await api('/api/profiles/'+encodeURIComponent(copyChatProfileId())+'/copy/suggest',{
      method:'POST',
      body:JSON.stringify({
        topic:prompt,
        existing_copy:copyChatState.currentCaption||option.caption||'',
        asset_id:copyChatState.assetId
      })
    });
    copyChatState.options=result.options||[];
    copyChatState.selectedIndex=copyChatState.options.length?0:-1;
    if(copyChatState.options[0]?.caption)copyChatState.currentCaption=copyChatState.options[0].caption;
    copyChatState.messages.push({
      role:'assistant',
      text:initial
        ? 'Przygotowałem 3 alternatywne warianty. Wybierz bazę albo napisz, co mam zmienić.'
        : 'Gotowe. Przygotowałem 3 nowe warianty zgodnie z Twoją instrukcją.'
    });
  }catch(e){
    window.showError?.(e,{title:'Nie udało się przygotować wariantów copy',context:'Review / Copy Chat'});
  }finally{
    if(copyChatState){copyChatState.loading=false;renderCopyChat();}
  }
}
async function openCopyChat(){
  const option=activeOption();if(!option)return;
  copyChatState={
    optionId:option.id,
    manualPostId:activeGroup()?.manual_post_id||null,
    currentCaption:option.caption||'',
    assetId:copyChatAssetId(option),
    options:[],
    selectedIndex:-1,
    messages:[],
    loading:false
  };
  const dialog=document.querySelector('#copyChatDialog');if(!dialog)return;
  dialog.hidden=false;document.body.classList.add('copy-chat-open');
  renderCopyChat();
  await generateCopyChatOptions('',true);
  setTimeout(()=>document.querySelector('#copyChatInput')?.focus(),0);
}
function closeCopyChat(){
  const dialog=document.querySelector('#copyChatDialog');if(dialog)dialog.hidden=true;
  document.body.classList.remove('copy-chat-open');
  copyChatState=null;
}
function selectCopyChatVariant(index){
  if(!copyChatState?.options?.[index])return;
  copyChatState.selectedIndex=index;
  copyChatState.currentCaption=copyChatState.options[index].caption||copyChatState.currentCaption;
  renderCopyChat();
}
async function applyCopyChatSelection(){
  const group=activeGroup(),option=activeOption();
  const selected=copyChatState?.options?.[copyChatState.selectedIndex];
  if(!group||!option||!selected?.caption)return;
  try{
    let result;
    if(group.manual_post_id){
      result=await api('/api/posts/'+group.manual_post_id,{method:'PATCH',body:JSON.stringify({caption:selected.caption})});
    }else{
      result=await api('/api/review/options/'+option.id,{
        method:'PATCH',
        body:JSON.stringify({caption:selected.caption,note:'Selected from Copy Chat'})
      });
    }
    option.caption=result.caption||selected.caption;
    closeCopyChat();
    toast('Wybrano nowe copy');
    renderCurrentReview();
  }catch(e){window.showError?.(e,{title:'Nie udało się zapisać wybranego copy',context:'Review / Copy Chat'});}
}
function clearCopyChat(){
  if(copyChatState)closeCopyChat();
}
document.addEventListener('DOMContentLoaded',()=>{
  document.querySelector('#copyChatClose')?.addEventListener('click',closeCopyChat);
  document.querySelector('#copyChatApply')?.addEventListener('click',applyCopyChatSelection);
  const form=document.querySelector('#copyChatForm');
  const input=document.querySelector('#copyChatInput');
  form?.addEventListener('submit',async e=>{
    e.preventDefault();
    if(!copyChatState||copyChatState.loading)return;
    const text=(input?.value||'').trim();if(!text)return;
    copyChatState.messages.push({role:'user',text});
    if(input)input.value='';
    renderCopyChat();
    await generateCopyChatOptions(text,false);
  });
  input?.addEventListener('keydown',e=>{
    if(e.key==='Enter'&&!e.shiftKey){
      e.preventDefault();
      form?.requestSubmit();
    }
  });
});

function editCurrentCopy(){
  const option=activeOption();if(!option)return;
  reviewEditing=true;
  renderCurrentReview();
}
function cancelCurrentEdit(){
  reviewEditing=false;
  renderCurrentReview();
}
async function saveCurrentCopy(){
  const group=activeGroup(),option=activeOption();if(!group||!option)return;
  const editor=document.querySelector('#reviewCopyEditor');
  const caption=(editor?.value||'').trim();
  if(!caption){toast('Copy nie może być puste');return;}
  try{
    let result;
    if(group.manual_post_id){
      result=await api('/api/posts/'+group.manual_post_id,{method:'PATCH',body:JSON.stringify({caption})});
    }else{
      result=await api('/api/review/options/'+option.id,{
        method:'PATCH',
        headers:{'Content-Type':'application/json'},
        body:JSON.stringify({caption,note:'Inline edit in Review'})
      });
    }
    option.caption=result.caption||caption;
    reviewEditing=false;
    toast('Copy zaktualizowane');
    renderCurrentReview();
  }catch(e){window.showError?.(e,{title:'Nie udało się zapisać copy',context:'Review'});}
}
async function moreLikeCurrent(){
  const option=activeOption();if(!option)return;
  try{
    const result=await api('/api/review/options/'+option.id+'/feedback?action=MORE_LIKE_THIS',{method:'POST'});
    const revision=result?.revision||{};
    toast(revision.created?'Generuję nowe warianty na bazie tej propozycji':'Zapisano: więcej podobnych');
  }catch(e){window.showError?.(e,{title:'Nie udało się zapisać feedbacku',context:'Review'});}
}
document.addEventListener('keydown',e=>{
  if(copyChatState){
    if(e.key==='Escape'){e.preventDefault();closeCopyChat();}
    return;
  }
  if(!document.querySelector('#dashboardView')?.classList.contains('active'))return;
  const typing=e.target instanceof HTMLInputElement||e.target instanceof HTMLTextAreaElement||e.target instanceof HTMLSelectElement||e.target?.isContentEditable;
  if(typing){
    if(e.key==='Escape'&&reviewEditing){e.preventDefault();cancelCurrentEdit();}
    if((e.ctrlKey||e.metaKey)&&e.key==='Enter'&&reviewEditing){e.preventDefault();saveCurrentCopy();}
    return;
  }
  if(e.key.toLowerCase()==='e'){e.preventDefault();editCurrentCopy();}
  if(['1','2','3'].includes(e.key)){
    const i=Number(e.key)-1;
    if(activeGroup()?.options?.[i])selectReviewOption(i);
  }
});
renderQueue=renderReviewDeck;
window.approveCurrent=approveCurrent;
window.declineCurrent=declineCurrent;
window.moreLikeCurrent=moreLikeCurrent;
window.openCopyChat=openCopyChat;
window.closeCopyChat=closeCopyChat;
window.selectCopyChatVariant=selectCopyChatVariant;
window.applyCopyChatSelection=applyCopyChatSelection;
window.editCurrentCopy=editCurrentCopy;
window.saveCurrentCopy=saveCurrentCopy;
window.cancelCurrentEdit=cancelCurrentEdit;
window.selectReviewMedia=selectReviewMedia;
window.stepReviewMedia=stepReviewMedia;
window.selectReviewOption=selectReviewOption;
