(()=>{async function hydrate(){
  const c=window.contentOS;if(!c?.state?.workspaceId)return setTimeout(hydrate,250);
  const workspace=c.state.workspaceId;
  try{
    const [cc,campaigns]=await Promise.all([
      c.api('/api/workspaces/'+encodeURIComponent(workspace)+'/command-center'),
      c.api('/api/workspaces/'+encodeURIComponent(workspace)+'/campaigns')
    ]);
    const map={profiles:cc.workspace?.profiles?.length||0,campaigns:cc.campaigns?.active_count||0,review:cc.review?.waiting||0,scheduled:cc.calendar?.scheduled_posts||0};
    Object.entries(map).forEach(([k,v])=>{const el=document.querySelector('[data-live-kpi="'+k+'"]');if(el)el.textContent=v;});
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