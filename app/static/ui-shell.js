/* Premium shell enhancement. No domain writes; reads existing UI state + Brand Kit only. */
(()=>{
  const $=s=>document.querySelector(s);
  let appliedProfile='';
  let token=0;
  const kitCache=new Map();

  function initials(name=''){
    const parts=String(name).trim().split(/\s+/).filter(Boolean);
    return (parts.slice(0,2).map(x=>x[0]).join('')||'CO').toUpperCase();
  }

  function safeVisualUrl(value=''){
    const v=String(value||'').trim();
    if(!v)return '';
    if(v.startsWith('/api/')||v.startsWith('/static/')||v.startsWith('http://')||v.startsWith('https://'))return v;
    return '';
  }

  function chooseAmbient(assets=[]){
    return [...assets]
      .filter(a=>a&&a.media_type==='image'&&a.id)
      .sort((a,b)=>Number(b.ai_score||0)-Number(a.ai_score||0)||Number(b.id||0)-Number(a.id||0))[0]||null;
  }

  async function syncPremiumShell(force=false){
    const app=window.contentOS;
    const profileId=app?.state?.profileId||$('#profileSelect')?.value||'';
    if(!profileId)return;
    if(!force&&profileId===appliedProfile)return;
    const profileChanged=profileId!==appliedProfile;
    appliedProfile=profileId;
    const run=++token;

    const profile=app?.state?.profiles?.find(p=>p.id===profileId);
    const name=profile?.name||$('#profileSelect option:checked')?.textContent||profileId;
    const workspace=app?.state?.workspaces?.find(w=>w.id===(profile?.workspace_id||app?.state?.workspaceId));
    const workspaceEl=$('#workspaceContextName');
    if(workspaceEl)workspaceEl.textContent=workspace?.name||workspace?.slug||'Workspace';
    const nameEl=$('#profileHeadName');
    const avatar=$('#profileAvatar');
    if(nameEl)nameEl.textContent=name;
    if(avatar){
      const profileLabel=window.ContentOSI18n?.t?.('shell.profile')||'Profil';
      avatar.setAttribute('aria-label',profileLabel+': '+name);
      if(profileChanged&&!avatar.querySelector('img'))avatar.textContent=initials(name);
    }

    let kit=kitCache.get(profileId)||null;
    if(!kit||force){
      try{kit=await app?.api?.('/api/profiles/'+encodeURIComponent(profileId)+'/brand-kit');if(kit)kitCache.set(profileId,kit);}catch(_){}
    }
    if(run!==token)return;

    const logo=safeVisualUrl(kit?.logo_path);
    if(avatar){
      const current=avatar.querySelector('img')?.getAttribute('src')||'';
      if(logo&&current!==logo){
        const img=document.createElement('img');img.alt='';img.src=logo;
        img.onload=()=>{if(run===token)avatar.replaceChildren(img);};
        img.onerror=()=>{if(run===token&&!avatar.querySelector('img'))avatar.textContent=initials(name);};
      }else if(!logo&&!avatar.querySelector('img'))avatar.textContent=initials(name);
    }

    const assets=app?.state?.assets||[];
    const ambient=chooseAmbient(assets);
    if(ambient){
      document.documentElement.style.setProperty('--profile-ambient-image','url("/api/assets/'+ambient.id+'/preview")');
      document.documentElement.classList.add('profile-ambient-ready');
    }else{
      document.documentElement.style.setProperty('--profile-ambient-image','none');
      document.documentElement.classList.remove('profile-ambient-ready');
    }
  }

  window.ContentOSShell={sync:syncPremiumShell};

  function bind(){
    $('#profileSelect')?.addEventListener('change',()=>setTimeout(()=>syncPremiumShell(true),220));
    setTimeout(()=>syncPremiumShell(false),300);
  }

  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',bind,{once:true});
  else bind();
})();
