/* Workspace Character Library. Declarative configuration; no generation controls. */
let characterItems=[];
const characterImageReadiness={};
let charactersProfile=null;
let characterDefault=null;
let characterEditing=null;
let characterBusy=false;
let characterLoadVersion=0;
const characterRoles=['MASTER_IDENTITY','FACE','BODY','FULL_BODY','STYLE','OUTFIT','REFERENCE'];
const identityLabels={
  OWNER:'Właściciel / twórca',EMPLOYEE:'Członek zespołu',LICENSED_TALENT:'Licencjonowana osoba',
  FICTIONAL_AI:'Postać AI',VIRTUAL_CREATOR:'Wirtualny twórca',BRAND_MASCOT:'Maskotka marki',
  SYNTHETIC:'Syntetyczna',REAL:'Osoba rzeczywista',
  NOT_REQUIRED:'Nie wymaga zgody',PENDING:'Do potwierdzenia',AUTHORIZED:'Zgoda aktywna',REVOKED:'Zgoda cofnięta',
  ALLOWED:'Dozwolone',PROHIBITED:'Zabronione'
};
function characterLabel(value){return identityLabels[value]||value||'—';}
function characterSelectLabeled(name,label,values,value){
  return '<label>'+label+'<select name="'+name+'">'+values.map(v=>'<option value="'+esc(v)+'" '+(value===v?'selected':'')+'>'+esc(characterLabel(v))+'</option>').join('')+'</select></label>';
}
function characterNotice(text){document.querySelector('#characterMessage').textContent=text;}
function characterProfileName(id){return state.profiles.find(p=>p.id===id)?.name||id;}
function characterOptions(value='PROFILE_DEFAULT',keep=null){
  const allowed=characterItems.filter(c=>c.allowed_profile_ids.includes(state.profileId));
  return (keep?'<option value="CURRENT">Zachowaj: '+esc(keep.display_name||'Historyczna postać')+' · v'+keep.revision+'</option>':'')+
    '<option value="PROFILE_DEFAULT" '+(value==='PROFILE_DEFAULT'?'selected':'')+'>Domyślna profilu'+(characterDefault?' · '+esc(characterItems.find(c=>c.id===characterDefault)?.display_name||'#'+characterDefault):' · brak')+'</option>'+
    '<option value="NONE" '+(value==='NONE'?'selected':'')+'>Bez postaci</option>'+
    allowed.map(c=>'<option value="id:'+c.id+'" '+(value==='id:'+c.id?'selected':'')+(c.selection_blockers.length?' disabled':'')+'>'+esc(c.display_name)+(c.selection_blockers.length?' · niedostępna':'')+'</option>').join('');
}
function characterSelection(value){
  return value.startsWith('id:')?{identity_mode:'EXPLICIT',identity_profile_id:Number(value.slice(3))}:{identity_mode:value,identity_profile_id:null};
}
async function loadCharacters(){
  const profileId=state.profileId,version=++characterLoadVersion;
  if(charactersProfile!==profileId){
    for(const id of ['productionIdentity','productionCreate','productionGenerate'])document.querySelector('#'+id).disabled=true;
  }
  try{
    const [items,defaultIdentity]=await Promise.all([api('/api/identities'),api('/api/profiles/'+encodeURIComponent(profileId)+'/default-identity')]);
    if(state.profileId!==profileId||version!==characterLoadVersion)return;
    const select=document.querySelector('#productionIdentity');
    const changedProfile=charactersProfile!==profileId;
    const previous=!changedProfile?select.value:'PROFILE_DEFAULT';
    characterItems=items;characterDefault=defaultIdentity.identity_profile_id;charactersProfile=profileId;
    select.innerHTML=characterOptions(previous);
    document.querySelector('#characterDefaultLabel').textContent='Domyślna postać dla '+characterProfileName(profileId)+': '+(items.find(c=>c.id===characterDefault)?.display_name||'brak');
    renderCharacters();
    if(document.querySelector('#productionBoard').dataset.profileId===profileId){
      document.querySelectorAll('[data-production-identity]').forEach(picker=>{
        const row=productionItems.find(a=>a.id===Number(picker.closest('[data-artifact-id]').dataset.artifactId));
        if(!row)return;
        const value=picker.value;
        picker.innerHTML=characterOptions(value,row.identity);
        if(![...picker.options].some(option=>option.value===value))picker.add(new Option('Niedostępny wcześniejszy wybór',value));
        picker.value=value;
      });
    }
    if(changedProfile&&document.querySelector('#characterEditor').children.length)openCharacter();
  }catch(error){
    characterNotice(error.message||String(error));
    if(state.profileId===profileId&&charactersProfile!==profileId)productionMessage('Nie udało się wczytać dostępności postaci: '+(error.message||String(error)));
  }finally{
    if(state.profileId===profileId&&version===characterLoadVersion&&charactersProfile===profileId){
      for(const id of ['productionIdentity','productionCreate','productionGenerate'])document.querySelector('#'+id).disabled=false;
    }
  }
}
function characterExecution(c){const checked=characterImageReadiness[c.id];return checked?.profile_id===state.profileId&&checked?.revision===c.revision?checked:{};}
function renderCharacters(){
  document.querySelector('#characterCards').innerHTML=characterItems.length?characterItems.map(c=>'<article class="character-card" data-character-id="'+c.id+'">'+
    (c.portrait_url?'<img src="'+esc(c.portrait_url)+'" alt="Referencja: '+esc(c.display_name)+'" loading="lazy">':'<div class="character-portrait-placeholder" aria-label="Brak portretu">'+esc(c.display_name.slice(0,2))+'</div>')+
    '<div><h3>'+esc(c.display_name)+'</h3><p>'+esc(characterLabel(c.identity_type))+' · '+esc(characterLabel(c.classification))+' · '+(c.active?'Aktywna':'Wyłączona')+'</p><p>'+esc(c.description||c.personality_guidance||'Brak opisu postaci')+'</p><details class="character-card-details"><summary>Szczegóły i zgody</summary><p>Zgoda na wizerunek: '+esc(characterLabel(c.visual_authorization))+' · Głos: '+esc(characterLabel(c.voice_authorization))+'</p><p>Użycie komercyjne: '+esc(characterLabel(c.commercial_use))+'</p><p>Gotowość: obraz '+esc(c.readiness.image)+' · głos '+esc(c.readiness.voice)+' · wideo '+esc(c.readiness.video)+'</p><p>Referencje: '+c.references.length+' · rewizja '+c.revision+'</p><p>Profile: '+(c.allowed_profile_ids.map(characterProfileName).map(esc).join(', ')||'brak')+'</p></details>'+
    (c.selection_blockers.length?'<p class="character-blocker">'+esc(c.selection_blockers.join(', '))+'</p>':'')+
    '<p data-character-image-readiness>'+esc(characterExecution(c).status||'Wykonanie obrazu: niesprawdzone')+(characterExecution(c).blockers?.length?' · '+esc(characterExecution(c).blockers.join('; ')):'')+'</p><button type="button" data-character-action="imageReadiness" data-id="'+c.id+'">Sprawdź generowanie obrazu</button><button type="button" data-character-action="edit" data-id="'+c.id+'">Otwórz / edytuj</button>'+(!c.selection_blockers.length&&c.allowed_profile_ids.includes(state.profileId)?'<button type="button" data-character-action="default" data-id="'+c.id+'">Ustaw domyślną dla profilu</button>':'')+'</div></article>').join(''):'<p>Brak postaci. Dodaj postać i jawnie udostępnij ją wybranemu profilowi. Konfiguracja nie uruchamia generowania.</p>';
}
function characterField(name,label,value='',textarea=false){
  return '<label>'+label+(textarea?'<textarea name="'+name+'">'+esc(value)+'</textarea>':'<input name="'+name+'" value="'+esc(value)+'">')+'</label>';
}
function characterSelect(name,label,values,value){
  return '<label>'+label+'<select name="'+name+'">'+values.map(v=>'<option '+(value===v?'selected':'')+'>'+esc(v)+'</option>').join('')+'</select></label>';
}
function openCharacter(id=null){
  characterEditing=id===null?null:characterItems.find(c=>c.id===Number(id));
  const c=characterEditing||{display_name:'',slug:'',identity_type:'FICTIONAL_AI',classification:'SYNTHETIC',active:true,visual_authorization:'NOT_REQUIRED',voice_authorization:'NOT_REQUIRED',commercial_use:'PENDING',generation_config:{}};
  const editor=document.querySelector('#characterEditor');
  editor.innerHTML='<h3>'+(characterEditing?'Edytuj: '+esc(c.display_name)+' · v'+c.revision:'Nowa postać')+'</h3><p>Zmiany zapisują nową rewizję. Istniejące artefakty zachowują definicję używaną przy utworzeniu.</p><div class="character-fields">'+
    characterField('display_name','Nazwa',c.display_name)+
    characterSelectLabeled('identity_type','Kim jest ta postać?',['OWNER','EMPLOYEE','LICENSED_TALENT','FICTIONAL_AI','VIRTUAL_CREATOR','BRAND_MASCOT'],c.identity_type)+
    characterSelectLabeled('classification','Typ tożsamości',['SYNTHETIC','REAL'],c.classification)+
    characterField('default_language','Język',c.default_language||'pl')+
    (!characterEditing?'<div class="developer-only">'+characterField('slug','Techniczny klucz',c.slug)+'</div>':'')+'</div>'+
    '<details class="character-rights"><summary>Prawa i zgody</summary><div class="character-fields">'+
    characterSelectLabeled('visual_authorization','Wizerunek',['NOT_REQUIRED','PENDING','AUTHORIZED','REVOKED'],c.visual_authorization)+
    characterSelectLabeled('voice_authorization','Głos',['NOT_REQUIRED','PENDING','AUTHORIZED','REVOKED'],c.voice_authorization)+
    characterSelectLabeled('commercial_use','Użycie komercyjne',['PENDING','ALLOWED','PROHIBITED'],c.commercial_use)+'</div></details>'+
    '<label class="character-toggle"><input type="checkbox" name="active" '+(c.active?'checked':'')+'> Postać włączona</label>'+
    (!characterEditing?'<label class="character-toggle"><input type="checkbox" name="initial_profile" checked> Udostępnij profilowi '+esc(characterProfileName(state.profileId))+'</label>':'')+
    characterField('description','Kim jest ta postać?',c.description||'',true)+characterField('personality_guidance','Osobowość i sposób mówienia',c.personality_guidance||'',true)+
    characterField('appearance_guidance','Wygląd i styl',c.appearance_guidance||'',true)+characterField('notes','Notatki',c.notes||'',true)+
    '<div class="developer-only">'+characterField('provenance','Pochodzenie / upoważnienie',c.provenance||'operator',true)+'</div>'+ 
    '<details class="developer-only"><summary>Konfiguracja obrazu / głosu / wideo</summary><p>Wyłącznie metadane. Bez tokenów i sekretów. Dostawcy nie są uruchamiani; konfiguracja nie jest weryfikacją.</p><p>Obraz/wideo: adapter_id, version, provider_type, base_model, trigger_token, workflow_key, model_reference, strength. Głos: voice_reference, provider_type, version, languages.</p>'+['image','voice','video'].map(k=>characterField(k+'Config',k+' — JSON lub null',JSON.stringify(c.generation_config[k]||null,null,2),true)).join('')+'</details><button type="submit" id="characterSave">Zapisz postać</button>';
  document.querySelector('#characterRelations').innerHTML=characterEditing?
    '<h4>Referencje — istniejące pliki Biblioteki</h4><div id="characterReferences">'+c.references.map(r=>'<p>'+esc(r.filename)+' · '+esc(r.role)+' · priorytet '+r.priority+' <button type="button" data-character-action="detach" data-asset-id="'+r.asset_id+'" data-role="'+r.role+'">Odłącz</button></p>').join('')+'</div><label>Biblioteka profilu<select id="characterAssetProfile">'+state.profiles.map(p=>'<option value="'+esc(p.id)+'" '+(p.id===state.profileId?'selected':'')+'>'+esc(p.name)+'</option>').join('')+'</select></label><label>Plik<select id="characterAsset"></select></label><label>Rola<select id="characterReferenceRole">'+characterRoles.map(r=>'<option>'+r+'</option>').join('')+'</select></label><label>Priorytet<input type="number" id="characterReferencePriority" min="0" max="1000" value="0"></label><button type="button" data-character-action="attach">Dołącz referencję</button>'+
    '<h4>Dostępność dla Profiles</h4>'+c.allowed_profile_ids.map(id=>'<p>'+esc(characterProfileName(id))+' <button type="button" data-character-action="disallow" data-profile-id="'+esc(id)+'">Odbierz dostęp</button></p>').join('')+
    '<label>Udostępnij profilowi<select id="characterAllowProfile">'+state.profiles.map(p=>'<option value="'+esc(p.id)+'">'+esc(p.name)+'</option>').join('')+'</select></label><button type="button" data-character-action="allow">Udostępnij</button>':'<p>Po zapisaniu postaci możesz powiązać referencje i zarządzać dostępnością.</p>';
  if(characterEditing)loadCharacterAssets();
}
async function loadCharacterAssets(){
  const select=document.querySelector('#characterAssetProfile');if(!select)return;
  const profileId=select.value,identityId=characterEditing?.id;
  try{
    const assets=await api('/api/assets?profile_id='+encodeURIComponent(profileId));
    if(characterEditing?.id!==identityId||document.querySelector('#characterAssetProfile')?.value!==profileId)return;
    document.querySelector('#characterAsset').innerHTML='<option value="">Wybierz plik</option>'+assets.map(a=>'<option value="'+a.id+'">'+esc(a.filename)+'</option>').join('');
  }catch(error){characterNotice(error.message||String(error));}
}
async function saveCharacter(event){
  event.preventDefault();if(characterBusy)return;
  const form=event.currentTarget,data=new FormData(form),profileId=state.profileId;
  const payload={};
  for(const name of ['display_name','description','identity_type','classification','visual_authorization','voice_authorization','commercial_use','default_language','personality_guidance','appearance_guidance','notes','provenance'])payload[name]=String(data.get(name)||'').trim();
  payload.active=data.get('active')==='on';
  characterBusy=true;
  try{
    payload.generation_config=Object.fromEntries(['image','voice','video'].map(k=>[k,JSON.parse(String(data.get(k+'Config')||'null'))]));
    let result;
    if(characterEditing){payload.revision=characterEditing.revision;result=await api('/api/identities/'+characterEditing.id,{method:'PATCH',body:JSON.stringify(payload)});}
    else{payload.slug=String(data.get('slug')||'').trim();payload.initial_profile_id=data.get('initial_profile')==='on'?profileId:null;result=await api('/api/identities',{method:'POST',body:JSON.stringify(payload)});}
    if(state.profileId!==profileId)return;
    await loadCharacters();openCharacter(result.id);characterNotice('Zapisano postać. Konfiguracja pozostaje NOT VALIDATED.');
  }catch(error){characterNotice(error.message||String(error));}
  finally{characterBusy=false;}
}
async function characterAction(event){
  const button=event.target.closest('[data-character-action]');if(!button||characterBusy)return;
  const action=button.dataset.characterAction;
  if(action==='edit'){openCharacter(button.dataset.id);return;}
  characterBusy=true;
  const profileId=state.profileId;
  try{
    let result;
    if(action==='imageReadiness'){characterImageReadiness[button.dataset.id]={...await api('/api/identities/'+button.dataset.id+'/image-readiness?profile_id='+encodeURIComponent(profileId)),profile_id:profileId,revision:characterItems.find(c=>c.id===Number(button.dataset.id))?.revision};await loadCharacters();characterNotice('Możliwość wykonania sprawdzona. Jakość i zgodność tożsamości pozostają NOT VALIDATED.');return;}
    if(action==='default')await api('/api/profiles/'+encodeURIComponent(profileId)+'/default-identity',{method:'PUT',body:JSON.stringify({identity_profile_id:Number(button.dataset.id)})});
    else if(action==='clearDefault')await api('/api/profiles/'+encodeURIComponent(profileId)+'/default-identity',{method:'PUT',body:JSON.stringify({identity_profile_id:null})});
    else{
      const c=characterEditing;if(!c)throw new Error('Otwórz postać.');
      const base='/api/identities/'+c.id;
      if(action==='attach'){
        const asset=document.querySelector('#characterAsset').value;if(!asset)throw new Error('Wybierz plik z Biblioteki.');
        result=await api(base+'/references/'+asset,{method:'POST',body:JSON.stringify({revision:c.revision,role:document.querySelector('#characterReferenceRole').value,priority:Number(document.querySelector('#characterReferencePriority').value)})});
      }
      if(action==='detach')result=await api(base+'/references/'+button.dataset.assetId+'/'+button.dataset.role,{method:'DELETE',body:JSON.stringify({revision:c.revision})});
      if(action==='allow'||action==='disallow')result=await api(base+'/profiles/'+encodeURIComponent(action==='allow'?document.querySelector('#characterAllowProfile').value:button.dataset.profileId),{method:action==='allow'?'PUT':'DELETE',body:JSON.stringify({revision:c.revision})});
    }
    if(state.profileId!==profileId)return;
    await loadCharacters();if(result)openCharacter(result.id);characterNotice('Zapisano relacje postaci.');
  }catch(error){characterNotice(error.message||String(error));}
  finally{characterBusy=false;}
}
document.addEventListener('DOMContentLoaded',()=>{
  document.querySelector('#openCharacterLibrary').addEventListener('click',()=>{
    const panel=document.querySelector('#characterLibrary');panel.hidden=!panel.hidden;
    if(!panel.hidden){loadCharacters();if(!document.querySelector('#characterEditor').children.length)openCharacter();}
  });
  document.querySelector('#characterNew').addEventListener('click',()=>openCharacter());
  document.querySelector('#characterEditor').addEventListener('submit',saveCharacter);
  document.querySelector('#characterLibrary').addEventListener('click',characterAction);
  document.querySelector('#characterRelations').addEventListener('change',event=>{if(event.target.id==='characterAssetProfile')loadCharacterAssets();});
});
