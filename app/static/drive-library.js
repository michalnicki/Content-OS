// Google Drive Library controls
(function(){
  const $ = s => document.querySelector(s);
  const info = message => { const el = $('#driveImportResult'); if(el) el.textContent = message; };
  async function request(url, options){
    const res = await fetch(url, options);
    const data = await res.json().catch(()=>({}));
    if(!res.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Błąd API ('+res.status+')');
    return data;
  }
  async function browse(parent='root'){
    info('Pobieram foldery Google Drive…');
    try {
      const folders = await request('/api/drive/folders?parent='+encodeURIComponent(parent));
      const root = $('#driveFolders');
      root.replaceChildren();
      const back = document.createElement('button');
      back.className = 'button secondary';
      back.textContent = 'Wybierz ten folder';
      back.onclick = () => { $('#driveFolderInput').value = parent; info('Folder wybrany. Kliknij Importuj zdjęcia.'); };
      root.append(back);
      for(const folder of folders){
        const row = document.createElement('div');
        row.style.cssText='display:flex;gap:8px;align-items:center;margin-top:7px';
        const choose = document.createElement('button');
        choose.className='button secondary'; choose.textContent='Wybierz';
        choose.onclick=()=>{ $('#driveFolderInput').value=folder.id; info('Wybrano: '+folder.name); };
        const open = document.createElement('button');
        open.className='button secondary'; open.textContent='Otwórz';
        open.onclick=()=>browse(folder.id);
        const name = document.createElement('span'); name.textContent=folder.name;
        row.append(choose,open,name); root.append(row);
      }
      info(folders.length ? 'Wybierz folder lub otwórz podfolder.' : 'Brak podfolderów. Możesz zaimportować bieżący folder.');
    }catch(e){info('Błąd Drive: '+e.message+'. Jeśli brakuje uprawnień, ponownie autoryzuj Google Drive.');}
  }
  document.addEventListener('DOMContentLoaded',()=>{
    $('#driveBrowseBtn')?.addEventListener('click',()=>browse());
    $('#driveImportBtn')?.addEventListener('click',async()=>{
      const folder=$('#driveFolderInput').value.trim();
      if(!folder){info('Najpierw wybierz folder lub wklej link.');return;}
      const btn=$('#driveImportBtn'); btn.disabled=true; btn.textContent='Indeksuję…';
      try{
        const profile=$('#profileSelect').value;
        const result=await request('/api/drive/'+encodeURIComponent(profile)+'/import?folder='+encodeURIComponent(folder),{method:'POST'});
        info('Znaleziono: '+result.scanned+' · Dodano: '+result.added+' · Pominięto: '+result.skipped+(result.limited?' · Limit 1000 plików na import':''));
        if(typeof refresh==='function') await refresh();
      }catch(e){info('Import nieudany: '+e.message);}
      finally{btn.disabled=false;btn.textContent='Importuj zdjęcia';}
    });
  });
})();
