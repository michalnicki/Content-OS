let reviewItems = [];
let reviewPosition = 0;
let optionPosition = 0;

function activeGroup(){ return reviewItems[reviewPosition] || null; }
function activeOption(){
  const group=activeGroup();
  if(!group||!group.options?.length) return null;
  if(optionPosition>=group.options.length) optionPosition=0;
  return group.options[optionPosition];
}
function reviewMedia(option){
  const assets=(option?.assets||[]).filter(a=>["image","video"].includes(a.media_type));
  if(!assets.length) return '<div class="review-card-media empty">Brak podglądu materiału</div>';
  const first=assets[0];
  const thumbs=assets.length>1?'<div class="review-thumbs">'+assets.map((a,i)=>'<img src="'+a.preview_url+'" alt="'+esc(a.filename)+'" class="'+(i===0?'active':'')+'">').join('')+'</div>':'';
  const video=assets.some(a=>a.media_type==="video");
  const counter=video?'<div class="review-counter">REEL / VIDEO</div>':(assets.length>1?'<div class="review-counter">'+assets.length+' zdjęć</div>':'');
  return '<div class="review-card-media"><img src="'+first.preview_url+'" alt="'+esc(first.filename)+'">'+counter+'</div>'+thumbs;
}
function renderReviewDeck(groups){
  reviewItems=(groups||[]).filter(g=>g.options?.length);
  reviewPosition=0;optionPosition=0;renderCurrentReview();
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
  const progress=((reviewPosition+1)/reviewItems.length)*100;
  const optionTabs=group.options.map((x,i)=>'<button class="review-option-tab '+(i===optionPosition?'active':'')+'" onclick="selectReviewOption('+i+')">'+(i+1)+'</button>').join('');
  const when=fmtDate(group.scheduled_for);
  root.innerHTML=
    '<div class="review-deck">'+
      '<article class="review-card" id="activeReviewCard">'+
        '<div class="review-progress"><span style="width:'+progress+'%"></span></div>'+
        reviewMedia(option)+
        '<div class="review-card-body">'+
          '<div class="review-card-head"><div class="review-card-title">'+
            '<h3>'+esc(group.theme||"Bez tematu")+'</h3>'+
            '<span>'+esc(group.platform||"instagram")+' · '+esc(group.format||"photo")+' · '+esc(when)+'</span>'+
          '</div><span class="pill">QA '+Math.round((option.score||0)*100)+'/100</span></div>'+
          '<div class="review-option-tabs">'+optionTabs+'</div>'+
          '<div class="review-copy">'+esc(option.caption||"Brak copy")+'</div>'+
          '<div class="review-context"><span>'+esc(group.objective||"")+'</span><span>'+esc(group.rationale||"")+'</span></div>'+
        '</div>'+
        '<div class="review-actions-bar">'+
          '<button class="review-action decline" onclick="declineCurrent()">✕ Odrzuć</button>'+
          '<button class="review-action edit" onclick="editCurrentCopy()">✎ Edytuj copy</button>'+
          '<button class="review-action more" onclick="moreLikeCurrent()">↻ Więcej podobnych</button>'+
          '<button class="review-action approve" onclick="approveCurrent()">✓ Akceptuj</button>'+
        '</div>'+
      '</article>'+
      '<div class="review-shortcuts">← odrzuć · E edytuj copy · M więcej podobnych · → akceptuj · 1–3 wariant</div>'+
    '</div>';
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
  return '<div class="review-deck"><article class="review-state-card idle"><div class="state-orbit muted">···</div><span class="eyebrow">GOTOWY DO PRACY</span><h3>Review jest puste</h3><p>System działa, ale nie ma jeszcze gotowych propozycji. Możesz uruchomić uzupełnianie kalendarza.</p><button class="button primary" onclick="buildCalendarNow()">Uzupełnij kalendarz</button></article></div>';
}

function selectReviewOption(index){optionPosition=index;renderCurrentReview();}
async function approveCurrent(){
  const option=activeOption();if(!option)return;
  try{
    await api('/api/review/options/'+option.id+'/approve',{method:'POST'});
    toast('Zaakceptowane i zaplanowane');
    reviewItems.splice(reviewPosition,1);
    if(reviewPosition>=reviewItems.length)reviewPosition=Math.max(0,reviewItems.length-1);
    optionPosition=0;
    await refresh();
  }catch(e){toast(e.message||'Błąd akceptacji');}
}
async function declineCurrent(){
  const group=activeGroup(),option=activeOption();if(!group||!option)return;
  try{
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
    renderCurrentReview();
  }catch(e){toast(e.message||'Błąd odrzucenia');}
}
async function editCurrentCopy(){
  const option=activeOption();if(!option)return;
  const updated=prompt('Edytuj copy przed akceptacją:',option.caption||'');
  if(updated===null)return;
  const caption=updated.trim();
  if(!caption){toast('Copy nie może być puste');return;}
  try{
    const result=await api('/api/review/options/'+option.id,{
      method:'PATCH',
      headers:{'Content-Type':'application/json'},
      body:JSON.stringify({caption,note:'Manual edit in Review'})
    });
    option.caption=result.caption||caption;
    toast('Copy zaktualizowane');
    renderCurrentReview();
  }catch(e){toast(e.message||'Nie udało się zapisać copy');}
}
async function moreLikeCurrent(){
  const option=activeOption();if(!option)return;
  try{
    await api('/api/review/options/'+option.id+'/feedback?action=MORE_LIKE_THIS',{method:'POST'});
    toast('Zapisano: więcej podobnych');
  }catch(e){toast(e.message||'Błąd feedbacku');}
}
document.addEventListener('keydown',e=>{
  if(!document.querySelector('#dashboardView')?.classList.contains('active'))return;
  if(e.key==='ArrowLeft')declineCurrent();
  if(e.key==='ArrowRight')approveCurrent();
  if(e.key.toLowerCase()==='e')editCurrentCopy();
  if(e.key.toLowerCase()==='m')moreLikeCurrent();
  if(['1','2','3'].includes(e.key)){
    const i=Number(e.key)-1;
    if(activeGroup()?.options?.[i])selectReviewOption(i);
  }
});
renderQueue=renderReviewDeck;
window.approveCurrent=approveCurrent;
window.declineCurrent=declineCurrent;
window.moreLikeCurrent=moreLikeCurrent;
window.editCurrentCopy=editCurrentCopy;
window.selectReviewOption=selectReviewOption;
