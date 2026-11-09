/* Content OS i18n foundation.
   Do not show a language selector until a view has complete key coverage. */
(()=>{
  const SUPPORTED=['pl','en','de','fr','es'];
  const DEFAULT='pl';
  const dictionaries={
    pl:{
      'shell.profile':'Profil',
      'shell.online':'System online',
      'shell.loadingProfile':'Ładowanie profilu…'
    },
    en:{
      'shell.profile':'Profile',
      'shell.online':'System online',
      'shell.loadingProfile':'Loading profile…'
    },
    de:{
      'shell.profile':'Profil',
      'shell.online':'System online',
      'shell.loadingProfile':'Profil wird geladen…'
    },
    fr:{
      'shell.profile':'Profil',
      'shell.online':'Système en ligne',
      'shell.loadingProfile':'Chargement du profil…'
    },
    es:{
      'shell.profile':'Perfil',
      'shell.online':'Sistema en línea',
      'shell.loadingProfile':'Cargando perfil…'
    }
  };

  function normalize(locale=''){
    const base=String(locale||'').trim().toLowerCase().split(/[-_]/)[0];
    return SUPPORTED.includes(base)?base:DEFAULT;
  }
  function getLocale(){
    let stored='';
    try{stored=localStorage.getItem('contentOsLocale')||'';}catch(_){}
    return normalize(stored||document.documentElement.lang||navigator.language||DEFAULT);
  }
  function t(key,vars={},locale=getLocale()){
    const lang=normalize(locale);
    let value=dictionaries[lang]?.[key]??dictionaries[DEFAULT]?.[key]??key;
    for(const [name,replacement] of Object.entries(vars||{})){
      value=String(value).replaceAll('{'+name+'}',String(replacement));
    }
    return value;
  }
  function setLocale(locale){
    const lang=normalize(locale);
    try{localStorage.setItem('contentOsLocale',lang);}catch(_){}
    document.documentElement.lang=lang;
    window.dispatchEvent(new CustomEvent('contentos:localechange',{detail:{locale:lang}}));
    return lang;
  }
  function register(locale,entries={}){
    const lang=normalize(locale);
    dictionaries[lang]={...(dictionaries[lang]||{}),...entries};
  }

  window.ContentOSI18n={
    supported:[...SUPPORTED],
    defaultLocale:DEFAULT,
    getLocale,
    setLocale,
    t,
    register
  };
})();
