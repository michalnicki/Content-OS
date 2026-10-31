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
    root.innerHTML='<div class="review-empty"><strong>Wszystko przejrzane ✓</strong><span>Nie ma teraz gotowych treści czekających na decyzję.</span></div>';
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
