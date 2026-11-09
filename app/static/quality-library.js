(function(){
const el=id=>document.getElementById(id);
async function request(url,opts){const r=await fetch(url,opts);const data=await r.json().catch(()=>({}));if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'HTTP '+r.status);return data;}
function profile(){return el('profileSelect').value;}
function show(msg){el('qualityProgress').textContent=msg;}
document.addEventListener('DOMContentLoaded',()=>{
el('qualityBatchBtn').addEventListener('click',async()=>{
const btn=el('qualityBatchBtn');btn.disabled=true;show('Trwa analiza zdjęć...');
try{
const use=el('qualityVisionToggle').checked;
const data=await request('/api/quality/profile/'+encodeURIComponent(profile())+'/batch?limit=10&use_vision='+use,{method:'POST'});
show('Próby: '+(data.attempted??data.completed)+', gotowe: '+data.completed+', pominięto: '+data.skipped+', błędy: '+data.errors.length);
if(data.errors?.length){
  const first=data.errors[0];
  const details=data.errors.map(x=>'Asset #'+x.asset_id+': '+x.error).join('\n');
  window.showError?.(new Error(first.error),{
    title:'Analiza Vision nie zakończyła się poprawnie',
    context:'Library / Quality batch',
    action:'Co najmniej jedno zdjęcie nie zostało przeanalizowane przez lokalny model Vision.',
    hint:'Sprawdź LM Studio i szczegóły techniczne. Po naprawie uruchom analizę ponownie.',
    technical:details
  });
}
if(typeof refresh==='function')await refresh();
}catch(e){show('Analiza zatrzymana.');window.showError?.(e,{title:'Nie udało się przeanalizować materiałów',context:'Library / Quality'});}finally{btn.disabled=false;}
});
el('qualitySearchBtn').addEventListener('click',async()=>{
const q=el('qualitySearchInput').value.trim();if(q.length<2){show('Podaj temat wyszukiwania');return;}
try{
const data=await request('/api/quality/profile/'+encodeURIComponent(profile())+'/search?q='+encodeURIComponent(q));
const root=el('qualityResults');root.replaceChildren();
for(const item of data.results){
const card=document.createElement('div');card.className='asset';
const img=document.createElement('img');img.className='asset-thumb';img.src=item.preview_url;img.loading='lazy';
const title=document.createElement('div');title.className='file';title.textContent=item.subject;
const score=document.createElement('div');score.className='meta';score.textContent='Quality '+item.quality_score+'/100';
card.append(img,title,score);root.append(card);
}
show('Znaleziono '+data.total+' zdjęć z analizą Vision.');
}catch(e){show('Wyszukiwanie zatrzymane.');window.showError?.(e,{title:'Nie udało się wyszukać materiałów',context:'Library / Quality'});}
});
});
})();
