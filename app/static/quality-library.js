(function(){
const el=id=>document.getElementById(id);
async function request(url,opts){const r=await fetch(url,opts);const data=await r.json().catch(()=>({}));if(!r.ok)throw Error(typeof data.detail==='string'?data.detail:'HTTP '+r.status);return data;}
function profile(){return el('profileSelect').value;}
function show(msg){const root=el('qualityProgress');if(root)root.textContent=msg;}
document.addEventListener('DOMContentLoaded',()=>{
const batch=el('qualityBatchBtn');
if(batch)batch.addEventListener('click',async()=>{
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
});
})();
