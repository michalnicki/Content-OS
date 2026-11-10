/* Facebook Page history: explicit, read-only batches and real date filters. */
(()=>{
 const $=id=>document.getElementById(id);
 const c=()=>window.contentOS;
 let busy=false;
 const cursorKey=profileId=>'contentOsFacebookHistoryCursor:'+profileId;
 async function analyticsReady(profileId){
   try{return await c().api('/api/facebook/'+encodeURIComponent(profileId)+'/history/status');}
   catch(_){return {ready:false,reason:'Nie udało się sprawdzić gotowości połączenia Meta.'};}
 }
 async function sync({quiet=false}={}){
   if(busy||!c()?.state.profileId)return;
   const button=$('facebookHistorySync'),status=$('facebookHistoryStatus');
   const profileId=c().state.profileId,api=c().api;
   let cursor='';
   try{cursor=sessionStorage.getItem(cursorKey(profileId))||'';}catch(_){}
   busy=true;if(button)button.disabled=true;
   let received=0,created=0,updated=0,pages=0,hasMore=false,degraded=false;
   try{
     for(let page=0;page<10;page++){
       const query=cursor?'?after='+encodeURIComponent(cursor):'';
       const data=await api('/api/facebook/'+encodeURIComponent(profileId)+'/history/sync'+query,{method:'POST'});
       pages++;received+=data.received||0;created+=data.created||0;updated+=data.updated||0;
       degraded=degraded||!!data.degraded_fields;
       cursor=data.next_cursor||'';hasMore=!!cursor;
       status.textContent='Pobrano '+received+' wpisów w '+pages+' partiach. Nowe: '+created+', odświeżone: '+updated+'.';
       if(!cursor||c().state.profileId!==profileId)break;
     }
     try{
       if(hasMore)sessionStorage.setItem(cursorKey(profileId),cursor);
       else sessionStorage.removeItem(cursorKey(profileId));
     }catch(_){}
     if(c().state.profileId===profileId){
       try{localStorage.setItem('contentOsFacebookHistoryLastSync:'+profileId,String(Date.now()));}catch(_){}
       await c().refresh();
       const range=Number($('facebookAnalyticsRange')?.value||90);
       c().state.analytics=await api('/api/analytics/'+encodeURIComponent(profileId)+'?days='+range);
       window.renderAnalyticsDashboard?.();
       status.textContent+=' '+(hasMore?'Pozostały kolejne wpisy. Kliknij ponownie, aby kontynuować.':'Wszystkie udostępnione strony historii zostały pobrane.')+
         (degraded?' Meta udostępniło tylko podstawowe pola; część metryk może być niedostępna.':'');
     }
   }catch(err){
     status.textContent='Import przerwany. Pobrane wcześniej wpisy pozostają zapisane.';
     if(quiet){
       status.textContent='Automatyczna synchronizacja nie jest dostępna: '+(err?.message||'Meta odrzuciło odczyt danych.')+' Ręczne dane pozostają bez zmian.';
     }else window.showError?.(err,{
       title:'Nie udało się zsynchronizować historii Facebooka',
       context:'Analytics / Facebook',
       action:'Meta odrzuciło odczyt historii lub wymaganych pól.',
       hint:'Sprawdź szczegóły techniczne. Content OS nie usunie wcześniej pobranych danych.'
     });
   }finally{busy=false;if(button)button.disabled=false;}
 }
 async function selectRange(){
   if(!c()?.state.profileId)return;
   const profileId=c().state.profileId;
   const days=Number($('facebookAnalyticsRange')?.value||90);
   try{
     c().state.analytics=await c().api('/api/analytics/'+encodeURIComponent(profileId)+'?days='+days);
     if(c().state.profileId===profileId)window.renderAnalyticsDashboard?.();
   }catch(e){window.showError?.(e,{title:'Nie udało się pobrać analityki Facebooka',context:'Analytics / Facebook'});}
 }
 $('facebookHistorySync')?.addEventListener('click',()=>sync({quiet:false}));
 $('facebookAnalyticsRange')?.addEventListener('change',selectRange);
 window.addEventListener('contentos:viewchange',event=>{
   if(event.detail?.view!=='analytics'||!c()?.state.profileId)return;
   const profileId=c().state.profileId;
   let last=0;try{last=Number(localStorage.getItem('contentOsFacebookHistoryLastSync:'+profileId)||0);}catch(_){}
   if(Date.now()-last>6*60*60*1000){
     setTimeout(async()=>{
       const readiness=await analyticsReady(profileId);
       if(readiness.ready)sync({quiet:true});
       else{
         const status=$('facebookHistoryStatus');
         if(status)status.textContent='Automatyczna synchronizacja: '+(readiness.reason||'brak gotowego połączenia Meta Analytics');
         selectRange();
       }
     },120);
   }else setTimeout(selectRange,60);
 });
})();
