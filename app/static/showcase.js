(()=>{async function hydrate(){
  const c=window.contentOS;if(!c?.state?.workspaceId)return setTimeout(hydrate,250);
  const workspace=c.state.workspaceId;
  try{
    const campaigns=await c.api('/api/workspaces/'+encodeURIComponent(workspace)+'/campaigns');
    const root=document.querySelector('#liveCampaignList');
    if(root){
      root.innerHTML=(campaigns.length?campaigns.slice(0,4):[{name:'Black Friday 2026',status:'PLANNED',objective:'conversion'},{name:'Always-on Social',status:'ACTIVE',objective:'awareness'}]).map(x=>
        '<div class="showcase-row"><div><strong>'+esc(x.name)+'</strong><small>'+esc(x.objective||'campaign')+'</small></div><span class="showcase-state '+(x.status==='ACTIVE'?'ok':'demo')+'">'+esc(x.status||'DEMO')+'</span></div>'
      ).join('');
    }
  }catch(_){}
}
function esc(v){return String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));}
hydrate();})();