/* Samsung TV guide: pure ES5 to work in older Tizen Web browsers. No private secrets or CORS bypass. */
(function(){
"use strict";
var D=function(id){return document.getElementById(id);};
/* Desktop uses the Samsung three-column guide but its own streaming engine.
 * Detect with ES5 syntax so Samsung's older Tizen runtime stays compatible. */
var agent=navigator.userAgent||"";
var samsungTV=/SMART-TV|SmartTV|Tizen|TV Safari|NetCast|Web0S|WebOS/i.test(agent);
var portable=/Android|iPhone|iPad|iPod|Mobi|Mobile/i.test(agent);
var mobileMode=portable&&!samsungTV;
var desktopMode=!samsungTV; // Browsers, including Android, need HLS.js; Samsung remains native.
if(mobileMode)document.documentElement.className+=" dm-mobile-guide";
else if(desktopMode)document.documentElement.className+=" dm-desktop-compact";
var desktopHls=null,desktopHlsLoading=false,desktopHlsWaiters=[];
var desktopSourceGeneration=0,desktopFailureReason="",activeSignalIndex=0,failoverPending=false;
var COUNTRY=[["ALL","Todos os países"],["BR","Brasil"],["US","Estados Unidos"],["PT","Portugal"],
 ["ES","Espanha"],["AR","Argentina"],["JP","Japão"],["CN","China"],["UK","Reino Unido"],
 ["BE","Bélgica"],["IT","Itália"],["FR","França"],["DE","Alemanha"],["QA","Catar"],["OTHER","Outros / não identificados"]];
var SOURCES=[],source="lista-2",country="ALL",category="all",search="",channels=[],visible=[],selected=null;
var openCountries={},openGenres={},treeLimits={},treeErrors={};
var officialFree=[],officialPaid=[];
var youtubeMode=false,youtubeEvents={},youtubeExpiryTimer;
var globalSearchMode=false,globalResults=[],globalStatus="",globalSearchTimer=null,globalSearchSeq=0;
var favorites=[],recent=[],favoriteMeta={},limit=60,serial=0,session=false,
 cache={},MAX_CHANNELS=15000,video=D("video");
var STORE="drivmatch-tv-guide-favorites-v1";
var HISTORY_STORE="drivmatch-tv-recent-25-v1",FAV_META_STORE="drivmatch-tv-favorite-meta-v1";
var HIDDEN_STORE="drivmatch-tv-hidden-failed-60s-v1",HIDDEN_TTL=24*60*60*1000;
var hiddenFailed={},playbackToken=0,playbackTimers=[],playbackConfirmed=false,autoplayBlocked=false;
var officialFrame=D("official-embed");
var youtubeAttempted={},youtubeActiveId="",youtubeApiEpoch=0,crossModeUsed=false;
var youtubePlayer=null,youtubeApiLoading=false,youtubeApiWaiters=[],youtubeEnded=Object.create(null);
var NEWS=/news|not[ií]cias|jornal|noticiero|journal|nieuws|nachrichten|actualidad|actualit[eé]s|新闻|ニュース|報道/i;
var SPORTS=/sports?|esport|deport|futebol|football|soccer|calcio|体育|スポーツ/i;
var PREMIUM=/\b(espn|premiere|combate|sky\s*sports?|bein\s*sports?|tnt\s*sports?|(?:spor\s*tv|sport\s*tv)|dazn|canal\+|fox\s*sports?|ppv|pay.per.view)\b/i;

var TREE_GENRES=[
 ["sports","Esportes"],["news","Notícias"],
 ["movies_pt","Filmes em português"],["movies_otherlanguage","Filmes em outros idiomas"],
 ["movies_unknown","Filmes — idioma não informado"],
 ["kids","Infantil"],["music","Música e entretenimento"],
 ["religion","Religião"],["education","Educação"],["other","Outros / sem categoria"]
];
var MOVIES=/movies?|film|filmes?|cinema|telecine|s[eé]ries|series|pel[ií]culas/i;
var KIDS=/kids?|children|infantil|crian[cç]as|cartoon|desenhos?|junior/i;
var MUSIC=/music|m[uú]sica|show|entreten|variedades|entertainment/i;
var RELIGION=/relig|gospel|crist[aã]|igreja|evangel|cat[oó]lic|faith/i;
var EDUCATION=/educa|educat|learning|ensino|cultur|documentar/i;
function channelGenre(name,group,origin){
 var text=name+" "+group;
 if(origin==="lista-4"||SPORTS.test(text)||/\b(espn|premiere|combate|dazn|sportv|spor\s*tv)\b/i.test(name))return "sports";
 if(origin==="lista-3"||NEWS.test(text))return "news";
 if(MOVIES.test(text))return "movies";
 if(KIDS.test(text))return "kids";
 if(RELIGION.test(text))return "religion";
 if(EDUCATION.test(text))return "education";
 if(MUSIC.test(text))return "music";
 return "other";
}
function genreFits(c,id){
 if(id==="movies_pt")return c.genre==="movies"&&c.lang==="pt";
 if(id==="movies_otherlanguage")return c.genre==="movies"&&c.lang&&c.lang!=="pt";
 if(id==="movies_unknown")return c.genre==="movies"&&!c.lang;
 return c.genre===id;
}
function classificationName(c){
  return c.code==="OTHER"?"Outros":countryName(c.code);
}
function genreName(id){
 for(var i=0;i<TREE_GENRES.length;i++)if(TREE_GENRES[i][0]===id)return TREE_GENRES[i][1];
 return "Todos os canais";
}
function T(el,s){if(el)el.textContent=s;}
function E(tag,cl,s){var x=document.createElement(tag);if(cl)x.className=cl;if(typeof s==="string")T(x,s);return x;}
function clear(el){while(el.firstChild)el.removeChild(el.firstChild);}
function visibleEl(el,on){el.style.display=on?"":"none";el.hidden=!on;}
function on(el,k,fn){if(el&&el.addEventListener)el.addEventListener(k,fn,false);}
function http(path,cb,timeout,method){var x=new XMLHttpRequest(),done=false;x.onreadystatechange=function(){if(x.readyState===4&&!done){done=true;
cb(x.status,x.responseText||"");}};
x.onerror=x.ontimeout=function(){if(!done){done=true;cb(0,"");}};
try{x.open(method||"GET",path,true);if(method==="POST")x.setRequestHeader("X-StreamNow-Refresh","youtube");if(timeout)x.timeout=timeout;x.send();}catch(e){if(!done){done=true;cb(0,"");}}}
function trim(s){return String(s||"").replace(/^\s+|\s+$/g,"");}
function lower(s){return trim(s).toLowerCase();}
function has(arr,k){return arr.indexOf(k)>=0;}
function favorKey(c){
  return (c.source||(String(c.id||"").indexOf("paid:")===0?"paid":"lista-2"))+
    ":"+c.code+":"+lower(c.originalName||c.name);
}
/* Alias only for Lista 02 Brazil; playback URL and original metadata stay unchanged. */
function channelAlias(name,code){
  if(source==="lista-2"&&code==="BR"&&/^TV Guar[aá](?:\s*\([^)]*\))?$/i.test(name))
    return "Record News";
  return name;
}

/* Only a chosen native stream is tested. An unplayed stream is hidden locally
 * after sixty seconds, for up to 24h. Favorites and playlists stay intact.
 * Official-site/paid entries never get treated as failed video streams. */
function hiddenKey(c){return favorKey(c);}
function isHidden(c){
 var key=hiddenKey(c),t=hiddenFailed[key];
 if(!t)return false;
 if(new Date().getTime()-t>=HIDDEN_TTL){
  delete hiddenFailed[key];saveHidden();updateHiddenRestore();return false;
 }
 return true;
}
function countHidden(){var n=0;for(var k in hiddenFailed)
 if(Object.prototype.hasOwnProperty.call(hiddenFailed,k))n++;return n;}
function saveHidden(){try{localStorage.setItem(HIDDEN_STORE,JSON.stringify(hiddenFailed));}catch(e){}}
function updateHiddenRestore(){
 var n=countHidden(),btn=D("restore-hidden");
 if(!btn)return;
 visibleEl(btn,n>0);
 T(btn,"↺ Restaurar canais ocultos ("+n+")");
}
function loadHidden(){
 var now=new Date().getTime(),obj;
 try{obj=JSON.parse(localStorage.getItem(HIDDEN_STORE)||"{}");}catch(e){obj={};}
 hiddenFailed={};
 if(obj&&typeof obj==="object"&&
    Object.prototype.toString.call(obj)!=="[object Array]"){
   var count=0;
   for(var k in obj)if(Object.prototype.hasOwnProperty.call(obj,k)){
     var t=Number(obj[k]);
     if(k.length<260&&t>0&&t<=now&&now-t<HIDDEN_TTL&&count<500){
       hiddenFailed[k]=t;count++;
     }
   }
 }
 saveHidden();updateHiddenRestore();
}
function hideFailed(c){
 if(!c||c.premium||c.officialUrl&&(!c.urls||!c.urls.length))return;
 hiddenFailed[hiddenKey(c)]=new Date().getTime();
 saveHidden();updateHiddenRestore();
 T(D("play-status"),"Ocultado após 60 s");
 T(D("player-error"),"Este canal não iniciou a reprodução após testar as fontes disponíveis. "+
   "Foi ocultado apenas nesta TV por 24 horas. Você pode restaurá-lo pelo botão no guia. "+
   "A lista original e os favoritos foram preservados.");
 visibleEl(D("player-error"),true);
 try{video.pause();video.removeAttribute("src");video.load();}catch(e){}
 visibleEl(video,false);visibleEl(D("player-empty"),true);
 D("player-fullscreen").disabled=true;
 renderChannels();drawCountries();drawQuickLists();
}
function restoreHidden(){
 hiddenFailed={};saveHidden();updateHiddenRestore();
 renderChannels();drawCountries();drawQuickLists();
 T(D("catalog-status"),"Canais ocultos restaurados. Você pode tentar reproduzi-los novamente.");
}
function destroyDesktopHls(){
 if(desktopHls){try{desktopHls.destroy();}catch(e){}desktopHls=null;}
}
function loadDesktopHls(callback){
 if(window.Hls){callback(null,window.Hls);return;}
 desktopHlsWaiters.push(callback);
 if(desktopHlsLoading)return;
 desktopHlsLoading=true;
 var script=document.createElement("script");
 script.src="https://cdn.jsdelivr.net/npm/hls.js@1.6.15/dist/hls.min.js";
 script.async=true;script.crossOrigin="anonymous";
 function finish(err){
  desktopHlsLoading=false;
  var waiting=desktopHlsWaiters.slice(0);desktopHlsWaiters=[];
  if(err&&script.parentNode)script.parentNode.removeChild(script);
  for(var i=0;i<waiting.length;i++)waiting[i](err,window.Hls);
 }
 script.onload=function(){finish(window.Hls?null:Error("HLS_NOT_READY"));};
 script.onerror=function(){finish(Error("HLS_LIBRARY_UNAVAILABLE"));};
 document.getElementsByTagName("head")[0].appendChild(script);
}
function isCurrentDesktop(c,token,generation){
 return desktopMode&&selected&&selected.id===c.id&&
  token===playbackToken&&generation===desktopSourceGeneration&&
  !playbackConfirmed&&!autoplayBlocked;
}
function desktopError(message){
 desktopFailureReason=message;
 T(D("play-status"),"Não foi possível reproduzir");
 T(D("player-error"),message);visibleEl(D("player-error"),true);
}
function startDesktopHls(c,url,token,generation,playNative){
 loadDesktopHls(function(err,Hls){
  if(!isCurrentDesktop(c,token,generation))return;
  if(err||!Hls){
   desktopError("O componente HLS do desktop não carregou. Confira a conexão "+
    "ou o bloqueio de scripts externos e tente Recarregar. O sinal não foi testado.");
   return;
  }
  if(!Hls.isSupported()){
   if(video.canPlayType("application/vnd.apple.mpegurl")||
      video.canPlayType("application/x-mpegURL")){
     video.src=url;video.load();playNative();return;
   }
   desktopError("Este navegador não oferece suporte HLS/Media Source necessário "+
    "para este sinal. Experimente Chrome, Edge ou Safari atualizado.");
   return;
  }
  try{
   var player=new Hls();desktopHls=player;
   player.on(Hls.Events.MEDIA_ATTACHED,function(){
    if(isCurrentDesktop(c,token,generation))player.loadSource(url);
   });
   player.on(Hls.Events.MANIFEST_PARSED,function(){
    if(isCurrentDesktop(c,token,generation))playNative();
   });
   player.on(Hls.Events.ERROR,function(event,data){
    if(!data||!data.fatal||token!==playbackToken||generation!==desktopSourceGeneration||!selected||selected.id!==c.id)return;
    if(playbackConfirmed){recoverActiveSignal();return;}
    if(!isCurrentDesktop(c,token,generation))return;
    var detail=String(data.details||"");
    var kind=String(data.type||"");
    var msg=/manifestParsing|manifestIncompatible/i.test(detail)?
      "A fonte retornou um manifesto HLS inválido ou incompatível.":
      /network/i.test(kind)||/loadError|timeout/i.test(detail)?
      "O navegador não conseguiu acessar o sinal. A origem pode estar indisponível, "+
      "bloqueada por CORS ou região, ou exigir autorização.":
      "O navegador não conseguiu decodificar o sinal. Formato ou codec pode ser incompatível.";
    desktopError(msg+" O Stream verificará alternativas, quando disponíveis.");
   });
   player.attachMedia(video);
   T(D("play-status"),"Carregando HLS…");
  }catch(e){
   destroyDesktopHls();
   desktopError("Não foi possível iniciar o player HLS neste navegador.");
  }
 });
}
function clearPlaybackWatch(){
 if(desktopMode){desktopSourceGeneration++;destroyDesktopHls();desktopFailureReason="";}
 for(var i=0;i<playbackTimers.length;i++)clearTimeout(playbackTimers[i]);
 playbackTimers=[];playbackToken++;playbackConfirmed=false;autoplayBlocked=false;failoverPending=false;activeSignalIndex=0;
}
function completePlayback(){
 if(!selected||playbackConfirmed||selected.premium)return;
 playbackConfirmed=true;
 for(var i=0;i<playbackTimers.length;i++)clearTimeout(playbackTimers[i]);
 playbackTimers=[];
 if(isHidden(selected)){
   delete hiddenFailed[hiddenKey(selected)];
   saveHidden();updateHiddenRestore();
   renderChannels();drawCountries();drawQuickLists();
 }
}
function hasVerifiedCrossModeBinding(c){
 if(!c||c.premium||!c.identityBinding||!c.embed)return false;
 var b=c.identityBinding;
 if(b.level!=="PUBLISHER_CONFIRMED"||b.activation!=="APPROVED"||b.reviewed!==true||b.country!==c.code||b.youtubeChannelId!==c.embed.channelId||!b.evidence||!Array.isArray(b.urls)||!Array.isArray(c.urls)||!c.urls.length)return false;
 for(var i=0;i<c.urls.length;i++)if(b.urls.indexOf(c.urls[i])<0)return false;
 return true;
}
function verifiedCrossModeEvent(c,events,now){
 return hasVerifiedCrossModeBinding(c)?nextYoutubeSignal(events,c.embed.channelId,{},now):null;
}
function switchToVerifiedYoutube(c){
 if(crossModeUsed||!selected||selected.id!==c.id)return false;
 var e=verifiedCrossModeEvent(c,youtubeVideos,Date.now());
 if(!e)return false;
 crossModeUsed=true;clearPlaybackWatch();clearOfficialFrame();
 try{video.pause();video.removeAttribute("src");video.load();}catch(err){}
 visibleEl(video,false);visibleEl(D("player-empty"),false);
 D("player-frame").className="player-frame youtube-frame";startYoutubeSignal(e);
 return true;
}
function recoverActiveSignal(){
 if(!selected||selected.premium||video.hidden||!playbackConfirmed||autoplayBlocked||failoverPending)return;
 var c=selected,next=activeSignalIndex+1;
 if(next>=Math.min(6,(c.urls||[]).length)){
  if(switchToVerifiedYoutube(c))return;
  T(D("play-status"),"Sinal interrompido");T(D("player-error"),"Sem outro sinal disponível para este canal. Pressione Recarregar.");visibleEl(D("player-error"),true);return;
 }
 failoverPending=true;
 var token=playbackToken;
 playbackTimers.push(setTimeout(function(){
  if(token!==playbackToken||!selected||selected.id!==c.id)return;
  clearPlaybackWatch();startPlaybackWatch(c,next);
 },500));
}
function startPlaybackWatch(c,startIndex){
 var token=playbackToken,urls=c.urls||[],n=Math.min(6,urls.length),first=startIndex||0,budget=Math.max(60000,(n-first)*20000);
 if(!n)return;
 function tryUrl(idx){
  if(token!==playbackToken||playbackConfirmed||autoplayBlocked||
     !selected||selected.id!==c.id)return;
  T(D("play-status"),idx?"Tentando sinal alternativo…":"Conectando…");
  activeSignalIndex=idx;
  var generation=++desktopSourceGeneration;
  function playVideo(){
   if(desktopMode&&!isCurrentDesktop(c,token,generation))return;
   try{
    var task=video.play();
    if(task&&typeof task.catch==="function")task.catch(function(err){
     if(token!==playbackToken||playbackConfirmed||
        (desktopMode&&generation!==desktopSourceGeneration))return;
     var name=String(err&&err.name||""),msg=String(err&&err.message||"");
     if(name==="NotAllowedError"||/autoplay|user gesture|not allowed/i.test(msg)){
       autoplayBlocked=true;
       for(var i=0;i<playbackTimers.length;i++)clearTimeout(playbackTimers[i]);
       playbackTimers=[];
       T(D("play-status"),"Pressione Play");
       T(D("player-error"),"O navegador bloqueou a reprodução automática. "+
         "Pressione Play no vídeo; este canal não será ocultado por esse bloqueio.");
       visibleEl(D("player-error"),true);
     }else if(desktopMode){
       desktopError("A reprodução não iniciou neste navegador. "+
        "Pode haver bloqueio de fonte, formato ou codec incompatível.");
     }else{
       T(D("player-error"),"Aguardando o sinal…");
       visibleEl(D("player-error"),true);
     }
    });
   }catch(e){
    if(desktopMode)desktopError("Erro ao iniciar a reprodução neste navegador.");
    else{
     T(D("player-error"),"Sinal ainda não disponível; verificando alternativas.");
     visibleEl(D("player-error"),true);
    }
   }
  }
  try{
   video.pause();
   if(desktopMode)destroyDesktopHls();
   video.removeAttribute("src");video.load();
   if(desktopMode&&/\.m3u8(?:[?#]|$)/i.test(urls[idx])&&
     !(mobileMode&&(video.canPlayType("application/vnd.apple.mpegurl")||
                     video.canPlayType("application/x-mpegURL")))){
     startDesktopHls(c,urls[idx],token,generation,playVideo);
   }else{
     video.src=urls[idx];video.load();playVideo();
   }
  }catch(e){
   if(desktopMode)desktopError("Não foi possível preparar o sinal neste navegador.");
   else{
    T(D("player-error"),"Sinal ainda não disponível; verificando alternativas.");
    visibleEl(D("player-error"),true);
   }
  }
 }
 // Preserve the 20-second attempt interval; allow up to six distinct signals.
 tryUrl(first);
 for(var i=first+1;i<n;i++)(function(index){
   playbackTimers.push(setTimeout(function(){tryUrl(index);},(index-first)*20000));
 }(i));
 playbackTimers.push(setTimeout(function(){
  if(token!==playbackToken||playbackConfirmed||autoplayBlocked||
     !selected||selected.id!==c.id)return;
  if(switchToVerifiedYoutube(c))return;
  if(desktopMode){
   T(D("play-status"),mobileMode?"Sem reprodução neste celular":"Sem reprodução neste desktop");
   T(D("player-error"),desktopFailureReason||
     "Não houve reprodução após testar as alternativas. Pode haver bloqueio CORS, região, "+
     "codec incompatível ou indisponibilidade na origem. Nenhum canal foi ocultado.");
   visibleEl(D("player-error"),true);
   return;
  }
  hideFailed(c);
 },budget));
}

/* Recovery is user-initiated and additive. Never clear previous browser keys,
 * never overwrite a nonempty modern list with an empty legacy list. */
var LEGACY_FAV_STORE="drivmatch-stream-favorites-v1";
var FAV_RECOVERY_BACKUP="drivmatch-tv-favorites-recovery-backup-v1";
function readLegacyFavoriteKeys(){
 var out=[];
 try{
  var raw=localStorage.getItem(LEGACY_FAV_STORE);
  if(!raw)return out;
  var arr=JSON.parse(raw);
  if(Object.prototype.toString.call(arr)!=="[object Array]")return out;
  for(var i=0;i<arr.length&&i<1500;i++){
   var old=arr[i];
   if(typeof old!=="string"||old.length>240)continue;
   var colon=old.indexOf(":");
   if(colon<2||colon>6)continue;
   var code=old.slice(0,colon).toUpperCase();
   var name=trim(old.slice(colon+1)).toLowerCase().replace(/\s+/g," ");
   if(!/^[A-Z]{2,5}$/.test(code)||!name)continue;
   var key="lista-2:"+code+":"+name;
   if(!has(out,key))out.push(key);
  }
 }catch(e){}
 return out;
}
function updateFavoriteRecovery(){
 var btn=D("recover-legacy-favorites"),status=D("recover-favorites-status");
 if(!btn)return;
 var legacy=readLegacyFavoriteKeys(),missing=0;
 for(var i=0;i<legacy.length;i++)if(!has(favorites,legacy[i]))missing++;
 btn.hidden=missing===0;
 if(missing)T(btn,"↺ Recuperar "+missing+" favorito(s) antigo(s) desta TV");
 if(status&&favorites.length===0&&missing===0){
  status.hidden=false;
  T(status,"Nenhum favorito salvo foi encontrado neste endereço. Favoritos de outro navegador ou endereço não são acessíveis automaticamente; não foram apagados aqui.");
 }
}
function recoverLegacyFavorites(){
 var status=D("recover-favorites-status"),legacy=readLegacyFavoriteKeys(),missing=[];
 for(var i=0;i<legacy.length;i++)if(!has(favorites,legacy[i]))missing.push(legacy[i]);
 if(!missing.length){updateFavoriteRecovery();return;}
 try{
  if(!localStorage.getItem(FAV_RECOVERY_BACKUP)){
   localStorage.setItem(FAV_RECOVERY_BACKUP,JSON.stringify({
    capturedAt:new Date().toISOString(),current:localStorage.getItem(STORE),
    previous:localStorage.getItem(LEGACY_FAV_STORE),
    metadata:localStorage.getItem(FAV_META_STORE)}));
  }
  var merged=favorites.slice(0);
  for(i=0;i<missing.length;i++)merged.push(missing[i]);
  if(!persistFavoriteChange(merged))return;
  if(status){status.hidden=false;T(status,missing.length+" favorito(s) antigo(s) recuperado(s) deste navegador. Nenhum dado antigo foi excluído.");}
  drawQuickLists();updateFavoriteRecovery();
 }catch(e){
  if(status){status.hidden=false;T(status,"Não foi possível salvar a recuperação nesta TV. Os dados antigos não foram alterados.");}
 }
}

/* CRITICAL: account favorites are the durable source after authenticated login.
 * Never assume localStorage=[] is the state of the account. The account D1
 * endpoint is user-scoped. A local browser list has no known owner until the
 * current user EXPLICITLY consents to import it into their account.
 * Account GET failure must never trigger an empty POST/import/removal. */
var accountFavoritesReady=false,accountFavoritesUser="",accountFavoritesLocal=[],
    accountFavoritesMissing=[],accountFavoritesImporting=false,
    accountOwnerKey="streamnow-tv-favorites-owner-v1",
    accountMetaPrefix="streamnow-tv-account-favorite-meta-v1:",accountLegacyMeta={};
function noteAccountFav(message){
 var el=D("account-favorites-status");
 if(el){el.hidden=false;T(el,message);}
}
function accountRequest(method,payload,callback){
 var xhr=new XMLHttpRequest(),done=false;
 xhr.onreadystatechange=function(){
  if(xhr.readyState!==4||done)return;done=true;
  var data=null;
  try{data=JSON.parse(xhr.responseText||"");}catch(e){}
  callback(xhr.status,data);
 };
 xhr.onerror=function(){if(!done){done=true;callback(0,null);}};
 try{
  xhr.open(method,"/stream/favorites",true);
  xhr.setRequestHeader("X-Stream-Account",accountFavoritesUser);
  if(method==="POST")xhr.setRequestHeader("Content-Type","application/json");
  xhr.send(method==="POST"?JSON.stringify(payload):null);
 }catch(e){if(!done){done=true;callback(0,null);}}
}
function accountFavKeys(list){
 if(Object.prototype.toString.call(list)!=="[object Array]"||list.length>15000)return null;
 var out=[],seen={};
 for(var i=0;i<list.length;i++){
  if(typeof list[i]!=="string"||!list[i]||list[i].length>400)return null;
  if(!Object.prototype.hasOwnProperty.call(seen,"!"+list[i])){
   seen["!"+list[i]]=true;out.push(list[i]);
  }
 }
 return out;
}
function updateAccountImport(){
 var b=D("account-import-favorites");
 if(!b)return;
 var n=accountFavoritesMissing.length;
 b.hidden=!accountFavoritesReady||!n||accountFavoritesImporting;
 if(n)T(b,"Vincular "+n+" favorito(s) locais a esta conta (sem apagar nenhum)");
}
function loadAccountFavorites(userId){
 if(typeof userId!=="string"||!userId){
  noteAccountFav("Identidade da conta não confirmada. Nenhuma alteração de favoritos é permitida.");
  return;
 }
 if(!accountFavoritesUser){accountLegacyMeta=favoriteMeta;accountFavoritesLocal=favorites.slice(0);}
 accountFavoritesUser=userId;accountFavoritesReady=false;
 // Metadata is local and per-user; never display another user's browser names.
 favoriteMeta={};
 try{
  var savedMeta=localStorage.getItem(accountMetaPrefix+userId);
  if(savedMeta){
   var parsedMeta=JSON.parse(savedMeta);
   if(parsedMeta&&typeof parsedMeta==="object"&&
      Object.prototype.toString.call(parsedMeta)!=="[object Array]")
     favoriteMeta=parsedMeta;
  }
 }catch(e){noteAccountFav("Metadados locais da conta indisponíveis; favoritos do servidor continuam protegidos.");}
 T(D("favorite-count"),"...");
 accountRequest("GET",null,function(code,data){
  if(accountFavoritesUser!==userId)return;
  if(code!==200||!data){
   noteAccountFav("Não foi possível consultar os favoritos da conta. Dados locais preservados; alterações bloqueadas.");
   T(D("favorite-count"),"—");return;
  }
  var fromServer=accountFavKeys(data.favorites);
  if(!fromServer){
   noteAccountFav("Resposta inválida do servidor. Dados locais preservados e alterações bloqueadas.");
   T(D("favorite-count"),"—");return;
  }
  accountFavoritesReady=true;
  favorites=fromServer.slice(0);
  accountFavoritesMissing=[];
  var owner=null;
  try{owner=localStorage.getItem(accountOwnerKey);}catch(e){}
  // Unbound local data may belong to another login; user must opt in.
  // Local keys remain available for an explicit additive import.
  if(owner===null||owner===userId){
   for(var i=0;i<accountFavoritesLocal.length;i++)
    if(!has(favorites,accountFavoritesLocal[i]))
     accountFavoritesMissing.push(accountFavoritesLocal[i]);

  }
  if(owner!==null&&owner!==userId){
   noteAccountFav("Há favoritos locais associados a outra conta neste navegador. Eles não serão copiados nem apagados.");
  }else if(accountFavoritesMissing.length){
   noteAccountFav(accountFavoritesMissing.length+" favoritos locais disponíveis para vinculação. O contador mostra os favoritos confirmados na conta.");
  }else if(!favorites.length){
   noteAccountFav("Esta conta não retornou favoritos e não há lista local vinculada confirmada. Isso NÃO prova exclusão: verifique backups e outros aparelhos. Nenhuma lista foi reinicializada.");
  }else{
   noteAccountFav("Favoritos consultados da conta ("+fromServer.length+"). Nenhuma exclusão ou substituição foi executada.");
  }
  updateAccountImport();drawQuickLists();updateFavButton();
  // drawQuickLists owns the one deduplicated channel count.
 });
}
function importLocalAccountFavorites(){
 if(!accountFavoritesReady||!accountFavoritesUser||accountFavoritesImporting||
    !accountFavoritesMissing.length)return;
 if(!window.confirm("Adicionar "+accountFavoritesMissing.length+
   " favoritos deste navegador à conta conectada? Apenas acrescentar, sem excluir nenhum. Confirme que esta lista é sua."))return;
 accountFavoritesImporting=true;updateAccountImport();
 var todo=accountFavoritesMissing.slice(0),position=0;
 function next(){
  if(position>=todo.length){
   accountFavoritesImporting=false;
   // Verify server result before binding ownership of the local source.
   accountRequest("GET",null,function(code,data){
    var verified=code===200&&data?accountFavKeys(data.favorites):null;
    var all=!!verified;
    if(all)for(var i=0;i<todo.length;i++)
      if(!has(verified,todo[i])){all=false;break;}
    if(all){
     try{
      localStorage.setItem(accountOwnerKey,accountFavoritesUser);
      for(var mi=0;mi<todo.length;mi++)
       if(accountLegacyMeta[todo[mi]])favoriteMeta[todo[mi]]=accountLegacyMeta[todo[mi]];
      localStorage.setItem(accountMetaPrefix+accountFavoritesUser,JSON.stringify(favoriteMeta));
     }catch(e){noteAccountFav("Favoritos importados; metadados deste navegador não puderam ser copiados.");}
     noteAccountFav(todo.length+" favoritos adicionados à conta e confirmados pela leitura do servidor. Lista original preservada.");
     loadAccountFavorites(accountFavoritesUser);
    }else{
     noteAccountFav("A importação não pôde ser confirmada por completo. Nenhum favorito local foi excluído. Tente novamente após conferir sua conta.");
     updateAccountImport();
    }
   });return;
  }
  var batch=todo.slice(position,position+20);
  accountRequest("POST",{operation:"import",keys:batch},function(code,data){
   if(code!==200||!data||data.ok!==true){
    accountFavoritesImporting=false;updateAccountImport();
    noteAccountFav("Importação interrompida na etapa "+(position+1)+
      ". Nenhuma lista foi apagada; itens já aceitos permanecem na conta.");
    return;
   }
   position+=batch.length;next();
  });
 }
 next();
}

/* FAVORITES DATA SAFETY GATE: data is user property, never a cache.
 * Main, foundation and previous snapshots use independent keys on this origin.
 * No background catalog refresh, migration or login state may reset this store.
 * If stored data is malformed or inaccessible, block writes instead of
 * interpreting an unknown state as an empty list. */
var FAV_FOUNDATION_BACKUP="drivmatch-tv-guide-favorites-foundation-v1";
var FAV_PREVIOUS_BACKUP="drivmatch-tv-guide-favorites-previous-v1";
var favStorageSafe=false;
function isFavoriteArray(a){
 if(Object.prototype.toString.call(a)!=="[object Array]"||a.length>15000)return false;
 var seen={};
 for(var i=0;i<a.length;i++){
  if(typeof a[i]!=="string"||a[i].length>300||!a[i]||
     Object.prototype.hasOwnProperty.call(seen,"!"+a[i]))return false;
  seen["!"+a[i]]=true;
 }
 return true;
}
function noteFavStorage(text){
 var el=D("recover-favorites-status");if(el){el.hidden=false;T(el,text);}
}
function loadFav(){
 favStorageSafe=false;
 try{
  var raw=localStorage.getItem(STORE);
  if(raw===null){
   // An empty list is valid only when no previous list survives in snapshots.
   var foundation=localStorage.getItem(FAV_FOUNDATION_BACKUP);
   var previous=localStorage.getItem(FAV_PREVIOUS_BACKUP);
   if(foundation||previous){
    noteFavStorage("Lista principal ausente, mas há uma cópia de segurança. Nenhum favorito será sobrescrito. Use a recuperação de backup.");
    favorites=[];return;
   }
   favorites=[];favStorageSafe=true;return;
  }
  var a=JSON.parse(raw);
  if(!isFavoriteArray(a))throw Error("Invalid favorites list");
  favorites=a;
  if(!a.length){
   var oldSnapshots=[localStorage.getItem(FAV_PREVIOUS_BACKUP),localStorage.getItem(FAV_FOUNDATION_BACKUP)];
   for(var si=0;si<oldSnapshots.length;si++){
    if(oldSnapshots[si]===null)continue;
    var oldList=JSON.parse(oldSnapshots[si]);
    if(!isFavoriteArray(oldList))throw Error("Old favorites backup unreadable");
    if(oldList.length){
     favStorageSafe=false;
     noteFavStorage("A lista ficou vazia, mas há favoritos salvos em backup. Nenhuma gravação será permitida; use Restaurar favoritos.");
     return;
    }
   }
  }
  if(a.length){
   // Snapshot immediately on first visit after upgrading, before any user action.
   if(!localStorage.getItem(FAV_FOUNDATION_BACKUP)){
    localStorage.setItem(FAV_FOUNDATION_BACKUP,raw);
    if(localStorage.getItem(FAV_FOUNDATION_BACKUP)!==raw)throw Error("Initial snapshot not verified");
   }
   if(!localStorage.getItem(FAV_PREVIOUS_BACKUP)){
    localStorage.setItem(FAV_PREVIOUS_BACKUP,raw);
    if(localStorage.getItem(FAV_PREVIOUS_BACKUP)!==raw)throw Error("Initial previous snapshot not verified");
   }
  }
  favStorageSafe=true;
 }catch(e){
  // Preserve the already read display list even if backing up was blocked.
  // A failed snapshot must NOT erase or overwrite its main stored source.
  if(!isFavoriteArray(favorites))favorites=[];
  noteFavStorage("Falha ao ler favoritos. Escrita bloqueada para proteger os dados existentes.");
 }
}
function persistFavoriteChange(next){
 if(!favStorageSafe||!isFavoriteArray(next)){
  noteFavStorage("Alteração bloqueada: os favoritos armazenados precisam ser verificados.");return false;
 }
 try{
  var raw=localStorage.getItem(STORE);
  if(raw===null){
   if(localStorage.getItem(FAV_FOUNDATION_BACKUP)||localStorage.getItem(FAV_PREVIOUS_BACKUP)){
    noteFavStorage("Alteração bloqueada: há um backup antigo que deve ser recuperado.");return false;
   }
  }else{
   var existing=JSON.parse(raw);
   if(!isFavoriteArray(existing)){
    noteFavStorage("Alteração bloqueada: formato original inválido.");return false;
   }
   // Never replace a different stored snapshot with a stale in-memory copy.
   if(JSON.stringify(existing)!==JSON.stringify(favorites)){
    noteFavStorage("Alteração bloqueada: outro acesso atualizou os favoritos. Reabra a página.");return false;
   }
   if(!existing.length){
    var backups=[localStorage.getItem(FAV_PREVIOUS_BACKUP),localStorage.getItem(FAV_FOUNDATION_BACKUP)];
    for(var bi=0;bi<backups.length;bi++){
     if(backups[bi]===null)continue;
     var candidate=JSON.parse(backups[bi]);
     if(!isFavoriteArray(candidate)||candidate.length){
      noteFavStorage("Lista vazia suspeita com backup existente: alteração bloqueada.");return false;
     }
    }
   }
   var removed=0;
   for(var i=0;i<existing.length;i++)if(!has(next,existing[i]))removed++;
   if(removed>1){
    noteFavStorage("Alteração bloqueada: remoção em massa não é permitida.");return false;
   }
   // Preserve the first non-empty snapshot forever on this origin.
   if(existing.length&&!localStorage.getItem(FAV_FOUNDATION_BACKUP)){
    localStorage.setItem(FAV_FOUNDATION_BACKUP,raw);
    if(localStorage.getItem(FAV_FOUNDATION_BACKUP)!==raw)throw Error("Foundation backup not confirmed");
   }
   localStorage.setItem(FAV_PREVIOUS_BACKUP,raw);
   if(localStorage.getItem(FAV_PREVIOUS_BACKUP)!==raw)throw Error("Previous backup not confirmed");
  }
  localStorage.setItem(STORE,JSON.stringify(next));
  if(localStorage.getItem(STORE)!==JSON.stringify(next))throw Error("Favorites write not confirmed");
  favorites=next;return true;
 }catch(e){
  favStorageSafe=false;
  noteFavStorage("Não foi possível confirmar o salvamento. Nenhuma nova alteração será feita até verificar o armazenamento.");
  return false;
 }
}
function saveFav(){
 /* For legacy callers: never write a mutated in-memory list directly. */
 noteFavStorage("Salvamento direto não permitido. Use a operação protegida de favoritos.");
 return false;
}
function recoverFavoriteBackup(){
 if(favStorageSafe)return false;
 try{
  var original=localStorage.getItem(STORE);
  if(original!==null){
   var current=JSON.parse(original);
   if(isFavoriteArray(current)&&current.length){
    favorites=current;favStorageSafe=true;drawQuickLists();return true;
   }
   if(!isFavoriteArray(current)){
    noteFavStorage("Registro principal inválido: preservar para análise antes de restaurar.");return false;
   }
  }
  // Select the longest verified local snapshot when the main list is empty.
  var variants=[localStorage.getItem(FAV_PREVIOUS_BACKUP),localStorage.getItem(FAV_FOUNDATION_BACKUP)];
  var raw=null,list=[];
  for(var k=0;k<variants.length;k++){
   if(!variants[k])continue;
   var candidate=JSON.parse(variants[k]);
   if(isFavoriteArray(candidate)&&candidate.length>list.length){
    raw=variants[k];list=candidate;
   }
  }
  if(!raw||!list.length)return false;
  localStorage.setItem(STORE,raw);
  if(localStorage.getItem(STORE)!==raw)throw Error("Recovery write not verified");
  favorites=list;favStorageSafe=true;drawQuickLists();
  noteFavStorage(list.length+" favoritos restaurados da cópia deste navegador.");
  return true;
 }catch(e){
  noteFavStorage("Recuperação não concluída. Os backups foram preservados.");return false;
 }
}
function exportFavoritesBackup(){
 try{
  var raw=localStorage.getItem(STORE);
  var localList=raw!==null?JSON.parse(raw):[];
  if(!isFavoriteArray(localList))throw Error("Invalid local favorites");
  var exportList=localList.slice(0);
  if(accountFavoritesReady)
   for(var bi=0;bi<favorites.length;bi++)
    if(!has(exportList,favorites[bi]))exportList.push(favorites[bi]);
  if(!isFavoriteArray(exportList))throw Error("Invalid backup list");
  if(!exportList.length)throw Error("No saved favorites visible");
  var payload=JSON.stringify({schema:"streamnow.favorites.backup.v2",
    createdAt:new Date().toISOString(),origin:window.location.origin,
    accountReadVerified:accountFavoritesReady,
    favorites:exportList,metadata:favoriteMeta},null,2);
  var blob=new Blob([payload],{type:"application/json"});
  var URLAPI=window.URL||window.webkitURL;
  if(!URLAPI||!URLAPI.createObjectURL)throw Error("Browser does not support downloading backups");
  var url=URLAPI.createObjectURL(blob);
  var a=E("a");a.href=url;a.download="streamnow-favoritos-backup.json";
  document.body.appendChild(a);a.click();document.body.removeChild(a);
  noteFavStorage("Backup solicitado. Confirme que o arquivo foi salvo fora do navegador antes de limpar qualquer dado.");
 }catch(e){noteFavStorage("Este navegador não conseguiu exportar o backup. Não limpe os dados da TV.");}
}


/* Only minimal channel identity is persisted locally; never keep stream URLs
 * or authentication tokens. Saved favorites use the preexisting key format. */
function safeSnapshot(c){
 return {key:favorKey(c),name:trim(c.name).slice(0,140),
  code:String(c.code||"OTHER").slice(0,8),genre:String(c.genre||"other").slice(0,32)};
}
function oldFavoriteSnapshot(key){
 var parts=String(key||"").split(":"),code="OTHER",name="",origin="lista-2";
 // Legacy favorites were stored as "BR:channel"; new ones use "lista-N:BR:channel".
 // Normalize only the display/lookup metadata. Never rewrite or delete the original key.
 if(parts.length>=2&&/^[A-Za-z]{2}$/.test(parts[0])){
  code=parts[0].toUpperCase();name=parts.slice(1).join(":");
 }else if(parts.length>=3){
  origin=parts[0];code=parts[1].toUpperCase();name=parts.slice(2).join(":");
 }
 if(!/^[A-Z]{2}$/.test(code)&&code!=="OTHER")code="OTHER";
 return {key:key,name:name||key,code:code,origin:origin,genre:"other"};
}
function loadQuickHistory(){
 try{
  var arr=JSON.parse(localStorage.getItem(HISTORY_STORE)||"[]");
  if(Object.prototype.toString.call(arr)==="[object Array]"){
   recent=[];
   for(var i=0;i<arr.length&&recent.length<25;i++)
    if(arr[i]&&typeof arr[i].key==="string"&&typeof arr[i].name==="string"&&
      !hasRecent(arr[i].key))recent.push({
       key:arr[i].key,name:arr[i].name.slice(0,140),
       code:String(arr[i].code||"OTHER").slice(0,8),
       genre:String(arr[i].genre||"other").slice(0,32)
      });
  }
 }catch(e){}
 try{
  var data=JSON.parse(localStorage.getItem(FAV_META_STORE)||"{}");
  if(data&&typeof data==="object"&&
     Object.prototype.toString.call(data)!=="[object Array]")
    favoriteMeta=data;
 }catch(e){}
}
function hasRecent(key){
 for(var i=0;i<recent.length;i++)if(recent[i].key===key)return true;
 return false;
}
function recordVisit(c){
 if(!c||!c.name||!c.code)return;
 var data=safeSnapshot(c),next=[data];
 if(c.discovered&&c.embed)data.key="youtube:"+c.code+":"+c.embed.channelId;
 for(var i=0;i<recent.length&&next.length<25;i++)
  if(recent[i].key!==data.key)next.push(recent[i]);
 recent=next;
 try{localStorage.setItem(HISTORY_STORE,JSON.stringify(recent));}catch(e){}
 drawQuickLists();
}
function favoriteIdentity(key){
 var p=oldFavoriteSnapshot(key);
 return p.code+":"+lower(p.name);
}
function favoriteNames(c){
 var names=[c.name,c.originalName].concat(c.aliases||[]),out=[];
 for(var i=0;i<names.length;i++)if(names[i]&&!has(out,lower(names[i])))out.push(lower(names[i]));
 return out;
}
function favoriteMatches(c,key){
 var p=oldFavoriteSnapshot(key);
 return !!c&&String(c.code).toUpperCase()===p.code&&has(favoriteNames(c),lower(p.name));
}
function isFavorited(c){
 if(!c)return false;
 for(var i=0;i<favorites.length;i++)if(favoriteMatches(c,favorites[i])||favorKey(c)===favorites[i])return true;
 return false;
}
function findKnown(key,code,name){
 var repaired=oldFavoriteSnapshot(key),match=null;
 if(repaired.code!=="OTHER")code=repaired.code;
 function consider(c){
  if(!c||c.premium||String(c.code).toUpperCase()!==code)return;
  if(favorKey(c)!==key&&!favoriteMatches(c,key)&&!has(favoriteNames(c),lower(name)))return;
  if(!match||(c.urls&&c.urls.length&&(!match.urls||!match.urls.length)))match=c;
 }
 consider(selected);
 for(var x in cache)if(Object.prototype.hasOwnProperty.call(cache,x)){
  var items=cache[x]||[];
  for(var j=0;j<items.length;j++)consider(items[j]);
 }
 return match;
}
function drawQuickGroup(id,items,kind){
 var target=D(id);if(!target)return;clear(target);
 if(!items.length){
  target.appendChild(E("p","quick-empty",kind==="recent"?
   "Nenhum canal visitado ainda.":"Marque ☆ nos canais que quiser guardar."));
  return;
 }
 for(var i=0;i<items.length;i++){(function(item){
  if(!item||!item.key)return;
  var b=E("button","quick-entry-btn"+
    (selected&&favorKey(selected)===item.key?" active":""));
  b.type="button";b.setAttribute("data-quick-key",item.key);
  b.setAttribute("data-quick-kind",kind);
  b.appendChild(E("span","quick-entry-name",
    (kind==="favorite"?"★ ":"")+item.name));
  b.appendChild(E("span","quick-entry-meta",classificationName(item)+(hiddenFailed[item.key]?" · Oculto":"")));
  on(b,"click",function(){openQuickChannel(item,kind);});
  target.appendChild(b);
 }(items[i]));}
}
function drawQuickLists(){
 T(D("recent-count"),recent.length+"/25");
 drawQuickGroup("recent-items",recent,"recent");
 if(accountFavoritesUser&&!accountFavoritesReady){
  T(D("favorite-count"),"—");
  clear(D("favorite-items"));
  return;
 }
 var list=[];
 for(var i=0;i<favorites.length;i++){
  var key=favorites[i],legacy=oldFavoriteSnapshot(key),meta=favoriteMeta[key]||{};
  list.push({key:key,name:meta.name||legacy.name,
   code:legacy.code!=="OTHER"?legacy.code:(meta.code||"OTHER"),genre:meta.genre||legacy.genre});
 }
 T(D("favorite-count"),String(list.length));
 drawQuickGroup("favorite-items",list,"favorite");
}
function focusQuickItem(key,kind){
 var buttons=D(kind==="favorite"?"favorite-items":"recent-items").getElementsByTagName("button");
 for(var i=0;i<buttons.length;i++)if(buttons[i].getAttribute("data-quick-key")===key){
  focusTV(buttons[i]);return;
 }
}
function playFromQuick(c,record,kind){
 if(youtubeMode&&!youtubeProvider(c.embed))setGuideMode(false);
 cancelGlobalSearch();
 // Premium service entries are never turned into free HLS links.
 if(c.source!=="paid"&&c.id&&String(c.id).indexOf("paid:")!==0){
  country=c.code;category="all";openCountries[c.code]=true;closeAllGenres();
  search="";D("search").value="";limit=60;
  channels=cache[c.source+":"+c.code]||cache["lista-2:"+c.code]||[];
  T(D("catalog-title"),countryName(c.code));T(D("catalog-subtitle"),"Todos os canais");
  renderChannels();drawCountries();
 }
 play(c);
 focusQuickItem(record.key,kind);
}
var quickOpenGeneration=0;
function openQuickChannel(record,kind){
 var generation=++quickOpenGeneration,repaired=oldFavoriteSnapshot(record.key);
 var code=repaired.code!=="OTHER"?repaired.code:String(record.code||"OTHER").toUpperCase();
 if(!/^[A-Z]{2}$/.test(code))code="OTHER";
 var name=repaired.name||record.name;
 if(repaired.origin==="youtube"&&/^UC[A-Za-z0-9_-]{22}$/.test(name)){
  var streams=youtubeChannels();
  for(var i=0;i<streams.length;i++)if(streams[i].embed.channelId===name){
   playFromQuick(streams[i],record,kind);return;
  }
  T(D("catalog-status"),"Este canal não tem uma live confirmada agora.");return;
 }
 if(repaired.origin==="paid"){
  T(D("catalog-status"),"Favorito de plataforma externa preservado; não é canal IPTV.");return;
 }
 function current(){return generation===quickOpenGeneration;}
 function tryPlay(){
  var c=findKnown(record.key,code,name);
  if(c&&(c.urls&&c.urls.length||c.embed)){playFromQuick(c,record,kind);return true;}
  return false;
 }
 if(tryPlay())return;
 T(D("catalog-status"),"Localizando "+name+" em "+countryName(code)+"…");
 var preferred=/^lista-[0-9]+$/.test(repaired.origin)?repaired.origin:"lista-2";
 var ids=preferred==="lista-2"?["lista-2"]:[preferred,"lista-2"];
 function next(i){
  if(!current())return;
  if(i>=ids.length){
   http("/stream/search?q="+encodeURIComponent(name),function(st,body){
    if(!current())return;
    if(st===200){cache["favorite-search:"+code+":"+lower(name)]=parse(body,"ALL","lista-2");if(tryPlay())return;}
    T(D("catalog-status"),"Sinal indisponível nas fontes atuais. Seu favorito permanece salvo.");
   });return;
  }
  var id=ids[i];
  http("/stream/catalog?list="+encodeURIComponent(id)+"&country="+encodeURIComponent(code),function(st,body){
   if(!current())return;
   if(st===200){cache[id+":"+code]=attachOfficial(code,parse(body,code,id));if(tryPlay())return;}
   next(i+1);
  });
 }
 next(0);
}
function detectLanguage(info,group){
 var raw=lower(dataAttr(info,"tvg-language")||dataAttr(info,"language"));
 if(/^(pt|portuguese|portugu[eê]s)/i.test(raw))return "pt";
 if(/^(en|english|ingl[eê]s)/i.test(raw))return "en";
 if(/^(es|spanish|espa[nñ]ol)/i.test(raw))return "es";
 if(/^(fr|french)/i.test(raw))return "fr";
 if(/^(de|german)/i.test(raw))return "de";
 if(/^(it|italian)/i.test(raw))return "it";
 if(/\b(?:movies?|films?)\s*\((EN|PT|ES)\)/i.test(group))
  return /\(PT\)/i.test(group)?"pt":/\(ES\)/i.test(group)?"es":"en";
 return "";
}
function validOfficialUrl(url){return /^https:\/\/[^/@\s]+(?:\/|$)/i.test(String(url||""));}
/* Only publisher-backed providers with a validated channel ID may be framed.
 * Never embed arbitrary links, scrape streaming URLs or bypass restrictions. */
var youtubeRecoveryWindow=6*60*60*1000;
function youtubeEvent(channelId,videoId){
 var event=videoId?youtubeVideos[videoId]:youtubeEvents[channelId];
 return event&&!youtubeEnded[event.id]&&Date.now()<event.expires+youtubeRecoveryWindow?event:null;
}
var youtubeVideos={},youtubeReportVersion=0,youtubeHourlyVersion=0,youtubeRankSignature="";
var youtubeFeedLoading=false,youtubeFeedState="loading",youtubeFeedValidUntil=0;
var youtubeRetryTimer,youtubeRetryAttempt=0,youtubeFeedDegraded=false,youtubeManualQueued=false;
function youtubeStatus(){
 if(Date.now()<youtubeFeedValidUntil&&!youtubeFeedDegraded)return "Selecione um canal para assistir no player.";
 if(youtubeFeedLoading&&youtubeMode)return "Revalidando o catálogo do YouTube…";
 for(var id in youtubeVideos)if(youtubeEvent(null,id))return "Último catálogo disponível · aguardando revalidação.";
 if(youtubeFeedLoading||youtubeFeedState==="loading")return "Consultando transmissões ao vivo do YouTube…";
 if(youtubeFeedState==="incompatible")return "O guia do YouTube está sendo atualizado. Tente Atualizar.";
 if(youtubeFeedState==="expired"||youtubeFeedValidUntil)return "O catálogo do YouTube expirou. Aguarde nova verificação ou tente Atualizar.";
 return "Catálogo do YouTube indisponível. Tente Atualizar.";
}
function updateYouTubeRanking(){
 var active=[];
 for(var id in youtubeVideos)if(youtubeEvent(null,id))active.push(id+":"+youtubeVideos[id].rank+":"+youtubeVideos[id].external+":"+youtubeVideos[id].language+":"+youtubeVideos[id].verifiedSource+":"+youtubeVideos[id].genre+":"+(Date.now()<youtubeVideos[id].expires));
 var signature=active.sort().join("|");
 if(youtubeMode)noteYouTubeStatus();
 if(signature===youtubeRankSignature)return;
 youtubeRankSignature=signature;
 var focus=document.activeElement,channel=focus&&focus.getAttribute("data-channel-id");
 if(youtubeMode||globalSearchMode||source==="lista-2"){
   if(!youtubeMode&&!globalSearchMode&&country==="ALL")drawOfficialHome();else renderChannels();
   if(!youtubeMode&&country!=="ALL")drawCountries();
   if(channel)focusChannelAfterRender(channel,(" "+focus.className+" ").indexOf(" fav-btn ")>=0);
 }
}
function loadYouTubeEvents(manual){
 if(manual){clearTimeout(youtubeRetryTimer);youtubeRetryAttempt=0;}
 if(youtubeFeedLoading){if(manual)youtubeManualQueued=true;return;}
 clearTimeout(youtubeRetryTimer);
 youtubeFeedLoading=true;
 if(youtubeMode)noteYouTubeStatus();
 var pending=2, outcomes=[];
 function receive(status,body,hourly){
  if(status!==200)return "unavailable";
  try{
   var report=JSON.parse(body),rows=report.api_eligible_curated_lives,now=Date.now();
   var version=Date.parse(report.run_utc);
   if(report.schema!==1||!Array.isArray(rows)||!(version<=now)||
      !report.editorial||report.editorial.policy_version!==3||report.editorial.parliamentary_rule_revision!==3||
      !report.sports_discovery||(report.sports_discovery.policy_revision!==2&&report.sports_discovery.policy_revision!==3))return "incompatible";
   var degraded=report.health&&report.health.state==="degraded";
   if(!degraded&&Array.isArray(report.errors)&&has(report.errors,"YOUTUBE_API_KEY_NOT_CONFIGURED"))return "unavailable";
   if(version<youtubeReportVersion||(!hourly&&now-youtubeHourlyVersion<1200000))return "older";
   if(Array.isArray(report.confirmed_external_lives))rows=rows.concat(report.confirmed_external_lives);
   if(Array.isArray(report.discovered_live_links))rows=rows.concat(report.discovered_live_links);
   var events={},videos={},validUntil=version+(hourly?1200000:7200000);
   if(degraded){
    validUntil=0;
    if(report.last_known_good)for(var kind in report.last_known_good)
     if(Array.isArray(report.last_known_good[kind]))rows=rows.concat(report.last_known_good[kind]);
   }
   if(!degraded&&now>=validUntil+youtubeRecoveryWindow)return "expired";
   var heldIds=report.editorial.held_video_ids||{};
   var endedIds=Array.isArray(report.ended_video_ids)?report.ended_video_ids:[];
   for(var i=0;i<rows.length;i++){
    if(!rows[i]||typeof rows[i]!=="object")continue;
    var row=rows[i],checked=Date.parse(row.live_api_checked_at),expires=Date.parse(row.expires_at);
    if(Object.prototype.hasOwnProperty.call(heldIds,row.videoId)||has(endedIds,row.videoId))continue;
    var started=Date.parse(row.started_utc);
    if(row.editorial_status==="approved"&&/^UC[A-Za-z0-9_-]{22}$/.test(row.channelId)&&/^[A-Za-z0-9_-]{11}$/.test(row.videoId)&&
       (row.identity==="CURATED_OFFICIAL"||row.identity==="PUBLISHER_EVIDENCE_VERIFIED"||(row.identity==="YOUTUBE_CHANNEL_UNREVIEWED"&&(row.embed_status==="EXTERNAL_ONLY"||
         (row.playback_basis==="public_youtube_embed"&&!(row.region_restrictions&&((Array.isArray(row.region_restrictions.allowed)&&row.region_restrictions.allowed.indexOf("BR")<0)||(Array.isArray(row.region_restrictions.blocked)&&row.region_restrictions.blocked.indexOf("BR")>=0)))))))&&
       (row.embed_status==="API_ELIGIBLE_NOT_PHYSICAL_DEVICE_VERIFIED"||row.embed_status==="EXTERNAL_ONLY")&&
       checked<=now&&now<expires+youtubeRecoveryWindow&&expires-checked<=7200000){
      var rank=started<=checked?started:checked;
      var current=events[row.channelId];
      var event={id:row.videoId,channelId:row.channelId,expires:expires,rank:rank,
        external:row.embed_status==="EXTERNAL_ONLY",discovered:row.identity!=="CURATED_OFFICIAL",
        language:String(row.language||"und"),sport:row.sport&&row.sport.kind,verifiedSource:row.identity!=="YOUTUBE_CHANNEL_UNREVIEWED",
        name:String(row.name||row.channelId),title:String(row.title||""),genre:String(row.genre||"other"),
        code:/^[A-Z]{2}$/.test(row.code)?(row.code==="GB"?"UK":row.code):"OTHER",
        restricted:!!(row.region_restrictions&&(row.region_restrictions.allowed||row.region_restrictions.blocked))};
      if(degraded&&expires>now)validUntil=Math.max(expires,validUntil);
      videos[event.id]=event;
      if(!current||current.rank<rank)events[row.channelId]=event;
    }
   }
   youtubeReportVersion=version;
   if(hourly)youtubeHourlyVersion=version;
   youtubeFeedValidUntil=validUntil;
   youtubeFeedDegraded=degraded;
   youtubeFeedState=degraded?"expired":"ready";
   youtubeEvents=events;youtubeVideos=videos;
   var activeId=youtubeActiveId;
   var held=activeId&&report.editorial.held_video_ids&&
     Object.prototype.hasOwnProperty.call(report.editorial.held_video_ids,activeId);
   if(activeId&&(held||(Array.isArray(report.ended_video_ids)&&has(report.ended_video_ids,activeId)))){
    clearOfficialFrame();visibleEl(D("player-empty"),true);
    T(D("play-status"),held?"Transmissão indisponível no guia":"Transmissão encerrada");
    visibleEl(D("official-open"),false);
    D("player-retry").disabled=true;D("player-fullscreen").disabled=true;
   }
   if(activeId&&videos[activeId]&&videos[activeId].external&&
      officialFrame&&officialFrame.getAttribute("src")){
    clearOfficialFrame();visibleEl(D("player-empty"),true);visibleEl(D("official-open"),true);
    T(D("play-status"),"Disponível no YouTube");
    D("player-fullscreen").disabled=true;
   }
   updateYouTubeRanking();
   return degraded?"degraded":"ready";
  }catch(e){return "incompatible";}
 }
 function complete(status,body,hourly){
  outcomes.push(receive(status,body,hourly));
  if(--pending)return;
  youtubeFeedLoading=false;
  if(youtubeManualQueued){
   youtubeManualQueued=false;
   loadYouTubeEvents(true);
   return;
  }
  if(Date.now()>=youtubeFeedValidUntil)
   youtubeFeedState=(has(outcomes,"expired")||has(outcomes,"degraded"))?"expired":has(outcomes,"incompatible")?"incompatible":"unavailable";
  if(has(outcomes,"ready"))youtubeRetryAttempt=0;
  else if(youtubeMode&&Date.now()>=youtubeFeedValidUntil&&youtubeRetryAttempt<3)
   youtubeRetryTimer=setTimeout(function(){if(youtubeMode&&!document.hidden)loadYouTubeEvents(false);},2000*Math.pow(2,youtubeRetryAttempt++));
  if(youtubeMode){
   noteYouTubeStatus();
   var empty=D("channel-items").querySelector(".loading");
   if(empty&&Date.now()>=youtubeFeedValidUntil)T(empty,youtubeStatus());
  }else if(!globalSearchMode&&source==="lista-2"&&country==="ALL"&&!youtubeChannels().length){
   T(D("catalog-status"),youtubeStatus());
  }
 }
 function latest(){
  http("/stream/youtube-hourly.json"+(manual?"?refresh="+Date.now():""),function(status,body){complete(status,body,true);},8000);
 }
 if(manual&&Date.now()>=youtubeFeedValidUntil){
  http("/stream/youtube-refresh",function(status,body){
   if(status===200)complete(status,body,true);else latest();
  },15000,"POST");
 }else latest();
 http("/stream/youtube-report.json",function(status,body){complete(status,body,false);},8000);
}

function youtubeGenreName(genre){
 var labels={animals:"Animais",travel:"Viagens",games:"Jogos",varieties:"Variedades",comedy:"Humor",
   entertainment:"Entretenimento",lifestyle:"Estilo de vida",technology:"Tecnologia",community:"Comunidade"};
 return labels[genre]||(genre==="movies"?"Filmes e séries":genreName(genre));
}
function youtubeRank(entry){
 var event=entry.embed&&youtubeEvent(entry.embed.channelId,entry.liveId);
 return event?event.rank:0;
}
function setGuideMode(youtube){
 youtubeMode=youtube;
 if(!youtube&&D("youtube-category-filter"))D("youtube-category-filter").style.display="none";
 D("guide-tv").setAttribute("aria-pressed",youtube?"false":"true");
 D("guide-youtube").setAttribute("aria-pressed",youtube?"true":"false");
 D("guide-tv").className="filter-btn"+(youtube?"":" active");
 D("guide-youtube").className="filter-btn"+(youtube?" active":"");
 D("search").placeholder=youtube?"Buscar canais do YouTube…":"Buscar em todos os países e listas…";
}
function openYouTube(){
 cancelGlobalSearch();serial++;search="";limit=60;D("search").value="";
 setGuideMode(true);switchMobilePane("guide");renderChannels();loadYouTubeEvents();
}
function youtubeProvider(embed){
 return embed&&(embed.provider==="youtube_live_channel"||embed.provider==="youtube_verified_video");
}
var telemadridChannelId="UCv2BcgqxHSrl2QQfIkjR5Eg";
function youtubeChannels(code,query){
 var results=[],known={},i,entry;
 for(i=0;i<officialFree.length;i++){
  entry=officialFree[i];
  if(youtubeProvider(entry.embed))known[entry.embed.channelId]=entry;
 }
 for(var id in youtubeVideos){
  var event=youtubeEvent(null,id);
  if(!event||Date.now()>=event.expires)continue;
  entry=known[event.channelId];
  var market=entry?entry.code:event.code,genre=(event.genre==="all"||event.genre==="other")?(entry?entry.genre:"other"):event.genre;
  var name=entry?entry.name:event.name;
  if(event.channelId===telemadridChannelId&&!/telemadrid\s*(?:int\b|internacional)/i.test(event.title||""))name="Telemadrid — YouTube";
  if(code&&market!==code)continue;
  if(query&&lower(name+" "+event.title+" "+countryName(market)+" "+youtubeGenreName(genre)).indexOf(query)<0)continue;
  results.push({id:"youtube-video:"+id,source:entry?"official":"youtube",name:name,code:market,
   genre:genre,urls:[],officialUrl:"https://www.youtube.com/watch?v="+id,
   officialAccess:"Fonte: YouTube",embed:{provider:"youtube_verified_video",channelId:event.channelId},
   liveId:id,liveTitle:event.title,regionRestricted:event.restricted,
   discovered:event.discovered&&!entry,language:event.language,
   external:event.external,sport:event.sport,verifiedSource:event.verifiedSource});
 }
 var languages=["pt-BR","pt-PT","es","en"];
 var relevant=["sports","news","general","tv"];
 results.sort(function(a,b){
   var x=languages.indexOf(a.language),y=languages.indexOf(b.language);
   x=x<0?(a.language==="und"?5:4):x;y=y<0?(b.language==="und"?5:4):y;
   return youtubeRank(b)-youtubeRank(a)||(Number(a.external)-Number(b.external))||(x-y)||
     (Number(b.sport==="event")-Number(a.sport==="event"))||
     (Number(relevant.indexOf(b.genre)>=0)-Number(relevant.indexOf(a.genre)>=0))||
     (Number(b.verifiedSource)-Number(a.verifiedSource))||
     youtubeRank(b)-youtubeRank(a)||(a.id<b.id?-1:a.id>b.id?1:0);
 });
 var seen=Object.create(null);
 return results.filter(function(c){var k=c.code+"|"+c.embed.channelId;if(seen[k])return false;seen[k]=true;return true;});
}
function telemadridWidget(c){
 return false; // no third-party exception to verified live policy
}
function officialEmbedUrl(c){
 if(!c||c.premium||(c.urls&&c.urls.length&&!hasVerifiedCrossModeBinding(c))||!c.embed)return "";
 // Explicitly offered third-party widget; it preserves YouTube controls and restrictions.
 // An available iframe is not proof that a live is playing.
 if(c.pinnedReference)return "";
 var e=c.embed;
 if(c.liveId&&!youtubeEvent(e.channelId,c.liveId))return "";
 if(youtubeProvider(e)&&/^UC[A-Za-z0-9_-]{22}$/.test(e.channelId||"")){
   var event=youtubeEvent(e.channelId,c.liveId);
   if(event)return event.external||Date.now()>=event.expires?"":"https://www.youtube.com/embed/"+event.id+"?autoplay=1&playsinline=1";
   return "";
 }
 if(e.provider==="twitch_channel"&&/^[A-Za-z0-9_]{3,25}$/.test(e.channel||"")){
   var host=window.location.hostname||"";
   if(!/^[A-Za-z0-9.-]{1,120}$/.test(host))return "";
   return "https://player.twitch.tv/?channel="+encodeURIComponent(e.channel)+
     "&parent="+encodeURIComponent(host)+"&autoplay=false";
 }
 return "";
}
function nextYoutubeSignal(events,channelId,attempted,now){
 var best=null;
 for(var key in events)if(Object.prototype.hasOwnProperty.call(events,key)){
  var e=events[key];
  if((typeof youtubeEnded!=="undefined"&&youtubeEnded[e.id])||e.channelId!==channelId||!e.verifiedSource||e.external||e.restricted||now>=e.expires||attempted[e.id])continue;
  if(!best||e.rank>best.rank)best=e;
 }
 return best;
}
function switchToVerifiedHls(c){
 if(crossModeUsed||!selected||selected.id!==c.id||!hasVerifiedCrossModeBinding(c))return false;
 crossModeUsed=true;clearOfficialFrame();clearPlaybackWatch();
 visibleEl(D("player-empty"),false);visibleEl(video,true);visibleEl(D("player-error"),false);
 startPlaybackWatch(c,0);return true;
}
function recoverYoutubeSignal(){
 if(!selected||!youtubeProvider(selected.embed)||!youtubeActiveId||officialFrame.hidden)return false;
 var candidate=nextYoutubeSignal(youtubeVideos,selected.embed.channelId,youtubeAttempted,Date.now());
 if(!candidate)return switchToVerifiedHls(selected);
 startYoutubeSignal(candidate);return true;
}
function youtubeTrace(kind,value){
 if(typeof window.__streamNowLabTrace==="function")try{window.__streamNowLabTrace(kind,value);}catch(e){}
}
function loadOfficialYoutubeAPI(done){
 if(window.YT&&typeof window.YT.Player==="function"){youtubeTrace("api_ready_cached",true);done(true);return;}
 youtubeApiWaiters.push(done);if(youtubeApiLoading)return;
 youtubeApiLoading=true;var finished=false,script,timer;
 var previous=window.onYouTubeIframeAPIReady;
 function finish(ok,reason){
  if(finished)return;finished=true;clearTimeout(timer);youtubeApiLoading=false;
  if(window.onYouTubeIframeAPIReady===ready)window.onYouTubeIframeAPIReady=previous;
  if(!ok&&script&&script.parentNode)script.parentNode.removeChild(script);
  youtubeTrace(reason,ok);var list=youtubeApiWaiters.splice(0);for(var i=0;i<list.length;i++)list[i](ok);
 }
 function ready(){if(typeof previous==="function")try{previous();}catch(e){}finish(!!(window.YT&&typeof window.YT.Player==="function"),"api_ready");}
 window.onYouTubeIframeAPIReady=ready;
 script=document.createElement("script");script.src="https://www.youtube.com/iframe_api";
 script.onload=function(){youtubeTrace("api_script_loaded",true);};
 script.onerror=function(){finish(false,"api_script_error");};
 timer=setTimeout(function(){finish(false,"api_ready_timeout");},15000);
 youtubeTrace("api_requested",true);document.head.appendChild(script);
}
function resetYoutubeFrame(){
 if(!officialFrame)return;
 var old=officialFrame,parent=old.parentNode||D("player-frame");
 // Road TV lifecycle: destroy prior player, mount a fresh root, let YT create its iframe.
 if(youtubePlayer){try{youtubePlayer.destroy();}catch(e){}youtubePlayer=null;}
 var copy=document.createElement("iframe");
 copy.id="official-embed";copy.title="Player oficial da transmissão";
 copy.setAttribute("referrerpolicy","strict-origin-when-cross-origin");
 copy.setAttribute("allow","autoplay; encrypted-media; fullscreen; picture-in-picture");
 copy.setAttribute("allowfullscreen","");copy.hidden=true;
 if(old.parentNode)old.parentNode.replaceChild(copy,old);else if(parent)parent.appendChild(copy);
 officialFrame=copy;
}
function startYoutubeSignal(event){
 if(!event||!/^[A-Za-z0-9_-]{11}$/.test(event.id)||event.external||Date.now()>=event.expires)return false;
 youtubeAttempted[event.id]=true;youtubeActiveId=event.id;var epoch=++youtubeApiEpoch;
 resetYoutubeFrame();
 var old=officialFrame,root=document.createElement("div");
 root.id="official-embed";old.parentNode.replaceChild(root,old);officialFrame=root;
 visibleEl(root,true);youtubeTrace("embed_started",event.id);T(D("play-status"),"YouTube · conectando sinal");
 function current(){return epoch===youtubeApiEpoch&&youtubeActiveId===event.id;}
 function failed(ended){
  if(!current())return;
  if(ended){youtubeEnded[event.id]=true;delete youtubeVideos[event.id];updateYouTubeRanking();}
  if(!recoverYoutubeSignal()){T(D("play-status"),ended?"Transmissão encerrada":"YouTube · sinal indisponível");T(D("player-error"),"Use Abrir no YouTube ou tente outro canal.");visibleEl(D("player-error"),true);}
 }
 loadOfficialYoutubeAPI(function(ok){
  if(!current())return;
  if(!ok){T(D("play-status"),"YouTube · controle automático indisponível");return;}
  try{
   // Exact Road TV construction pattern, without its cross-broadcaster rotation.
   youtubePlayer=new window.YT.Player(root,{host:"https://www.youtube.com",width:"100%",height:"100%",videoId:event.id,
    playerVars:{autoplay:1,mute:1,playsinline:1,controls:1,rel:0,origin:window.location.origin},
    events:{
     onReady:function(e){if(!current())return;youtubeTrace("player_ready",true);
      try{officialFrame=e.target.getIframe();officialFrame.id="official-embed";e.target.mute();e.target.playVideo();}catch(err){youtubeTrace("play_exception",String(err));}},
     onStateChange:function(e){if(!current())return;youtubeTrace("player_state",e.data);if(e.data===0)failed(true);else if(e.data===1){T(D("play-status"),"● Reproduzindo");visibleEl(D("player-error"),false);}},
     onError:function(e){if(current()){youtubeTrace("player_error",e&&e.data);failed(false);}},
     onAutoplayBlocked:function(){if(current()){youtubeTrace("autoplay_blocked",true);T(D("play-status"),"Pressione Play no YouTube");}}
    }});
   if(youtubePlayer.getIframe){officialFrame=youtubePlayer.getIframe();officialFrame.id="official-embed";}
  }catch(e){if(current()){youtubeTrace("constructor_error",String(e));T(D("play-status"),"YouTube · controle automático indisponível");}}
 });
 return true;
}
function clearOfficialFrame(){
 youtubeActiveId="";youtubeAttempted={};youtubeApiEpoch++;
 clearTimeout(youtubeExpiryTimer);
 D("player-frame").className="player-frame";
 resetYoutubeFrame();
}
function attachOfficial(code,items){
 var out=items.slice(0);
 for(var i=0;i<officialFree.length;i++){
  var x=officialFree[i];if(x.code!==code||!validOfficialUrl(x.url))continue;
  var match=lower(x.matchName||x.name),existing=null;
  for(var j=0;j<out.length;j++){
   var clean=lower(out[j].originalName||out[j].name).replace(/\s*[ⓈⒼⓎ]|\s*\(\d+p\)/g,"");
   var binding=x.identityBinding;
   if(binding&&binding.level==="PUBLISHER_CONFIRMED"&&binding.activation==="APPROVED"&&binding.reviewed===true&&binding.country===code&&x.embed&&binding.youtubeChannelId===x.embed.channelId&&binding.evidence&&Array.isArray(binding.urls)&&out[j].urls&&out[j].urls.length&&out[j].urls.every(function(u){return binding.urls.indexOf(u)>=0;})){existing=out[j];break;}
   if(!binding&&clean===match){existing=out[j];break;}
  }
  if(existing){
   if(!existing.officialUrl){existing.officialUrl=x.url;
     existing.officialAccess=x.access;existing.officialNotes=x.notes;}
   if(x.embed&&!existing.embed)existing.embed=x.embed;
   if(x.identityBinding&&x.identityBinding.reviewed===true)existing.identityBinding=x.identityBinding;
   if(!existing.lang&&x.lang)existing.lang=x.lang;
  }else{
   out.push({id:"official:"+x.id,source:"official",name:x.name,code:code,
    genre:x.genre||"other",group:"Site/app oficial",origins:["Emissora"],
    premium:false,urls:[],lang:x.lang||"",officialUrl:x.url,
    officialAccess:x.access,officialNotes:x.notes,embed:x.embed||null});
  }
 }
 return out;
}
function loadOfficialDirectory(){
 http("/stream/official-access.json",function(st,body){
  if(st!==200)return;
  var data;try{data=JSON.parse(body);}catch(e){return;}
  if(!data||Object.prototype.toString.call(data.free)!=="[object Array]")return;
  officialFree=data.free;officialPaid=data.paid||[];
  for(var key in cache)if(Object.prototype.hasOwnProperty.call(cache,key)&&
    key.indexOf("lista-2:")===0){
    cache[key]=attachOfficial(key.substring(8),cache[key].filter(function(c){
      return c.source!=="official";
    }));
    if(cache[key].length)treeErrors[key.substring(8)]=false;
  }
  var id="lista-2:"+country;
  if(cache[id])channels=cache[id];
  if(country==="ALL"&&!globalSearchMode&&!youtubeMode)drawOfficialHome();
  else renderChannels();
  drawCountries();drawQuickLists();
 });
}
/* Providers are official external destinations, not playable channels.
 * Show the actual verified catalog URL as an accessible, visible link. */
function drawPaidProviders(){
 var area=D("provider-items");if(!area)return;clear(area);
 area.appendChild(E("p","provider-note",
   "Sites oficiais externos. Clique em Abrir site oficial. "+
   "Pode exigir assinatura; o vídeo não abre neste player."));
 for(var i=0;i<officialPaid.length;i++){(function(x){
   if(!validOfficialUrl(x.url))return;
   var link=E("a","provider-entry");
   link.href=x.url;
   link.rel="noopener noreferrer";
   if(desktopMode)link.target="_blank";
   link.setAttribute("aria-label",countryName(x.code)+" · "+x.name+
     " · Abrir site oficial (acesso pode exigir assinatura)");
   link.appendChild(E("span","provider-name",countryName(x.code)+" · "+x.name));
   link.appendChild(E("span","provider-open","↗ Abrir site oficial"));
   area.appendChild(link);
 }(officialPaid[i]));}
}
function sourceName(){for(var i=0;i<SOURCES.length;i++)if(SOURCES[i].id===source)return SOURCES[i].title;return "Lista IPTV";}
function countryName(code){for(var i=0;i<COUNTRY.length;i++)if(COUNTRY[i][0]===code)return COUNTRY[i][1];return code;}
/* Fixed priority: Brasil, Portugal, Espanha, Estados Unidos; rest alphabetical. */
var PRIORITY_COUNTRIES=["BR","PT","ES","US"];
function compareCountries(a,b){
 if(a[0]==="ALL")return -1;if(b[0]==="ALL")return 1;
 if(a[0]==="OTHER")return 1;if(b[0]==="OTHER")return -1;
 var x=PRIORITY_COUNTRIES.indexOf(a[0]),y=PRIORITY_COUNTRIES.indexOf(b[0]);
 if(x>=0&&y>=0)return x-y;
 if(x>=0)return -1;if(y>=0)return 1;
 var aa=lower(a[1]),bb=lower(b[1]);return aa<bb?-1:aa>bb?1:0;
}
function dataAttr(s,k){var m=new RegExp("(?:^|\\s)"+k+'="([^"]*)"',"i").exec(s);return m?m[1]:"";}
function inferCountry(meta,group,name,defaultCode){
  var merged=dataAttr(meta,"dm-country");
  if(merged)return merged==="GB"?"UK":merged;
  if(defaultCode && defaultCode!=="ALL")return defaultCode;
  var code=dataAttr(meta,"tvg-country").toUpperCase().split(/[;, ]/)[0];
  if(!code){var m=/\.([A-Za-z]{2})(?:@|$)/.exec(dataAttr(meta,"tvg-id"));if(m)code=m[1].toUpperCase();}
  if(!code){
    var text=group+" "+name;
    var candidates=[["BR",/brasil|brazil/i],["US",/usa|united states|estados unidos/i],["PT",/portugal/i],
      ["ES",/espa[nñ]a|spain/i],["AR",/argentina/i],["JP",/japan|jap[aã]o/i],
      ["CN",/china/i],["UK",/united kingdom|england|great britain/i],["FR",/france|fran[cç]a/i],
      ["DE",/germany|deutschland|alemanha/i],["IT",/italy|italia/i],["BE",/belgium|belgique/i]];
    for(var i=0;i<candidates.length;i++)if(candidates[i][1].test(text)){code=candidates[i][0];break;}
  }
  if(code==="GB")code="UK";
  if(/^[A-Z]{2}$/.test(code))return code;
  return "OTHER";
}
function parse(raw,forcedCode,forcedSource){
  var result=[],dedupe={},inf="",lines=raw.split(/\r?\n/),marker=forcedCode||"ALL";
  for(var i=0;i<lines.length&&result.length<MAX_CHANNELS;i++){
    var ln=trim(lines[i]);
    if(ln.indexOf("#DM_COUNTRY:")===0){marker=trim(ln.substring(12)).toUpperCase();continue;}
    if(ln.indexOf("#EXTINF:")===0){inf=ln;continue;}
    if(!inf||!ln||ln.charAt(0)==="#")continue;
    var m=inf.lastIndexOf(","),name=m>=0?trim(inf.substring(m+1)):"";
    var group=dataAttr(inf,"group-title");
    var sourceMeta=inf;inf="";
    if(!name||/\[(geo.blocked|blocked)\]/i.test(name))continue;
    if(!/^https:\/\//i.test(ln)||!/\.(?:m3u8|mp4)(?:[?#]|$)/i.test(ln))continue;
    var code=inferCountry(sourceMeta,group,name,marker);
    var origin=dataAttr(sourceMeta,"dm-source")||source;
    var genre=channelGenre(name,group,origin);
    var premium=PREMIUM.test(name),k=code+"|"+lower(name),orig=dedupe[k];
    if(orig){
      if(!orig.premium&&orig.urls.length<6&&!has(orig.urls,ln))orig.urls.push(ln);
      if(!has(orig.origins,origin))orig.origins.push(origin);
      continue;
    }
    var display=channelAlias(name,code);
    var sourceOriginal=dataAttr(sourceMeta,"dm-original-name");
    var rawAliases=dataAttr(sourceMeta,"dm-aliases");
    var entryAliases=rawAliases?rawAliases.split(/\s*\|\s*/):[];
    var resolvedSource=forcedSource||source;
    var item={id:resolvedSource+":"+k,source:resolvedSource,name:display,
      originalName:sourceOriginal|| (display!==name?name:""),
      aliases:entryAliases,code:code,genre:genre,group:group,
      premium:premium,urls:premium?[]:[ln],origins:[origin],
      lang:detectLanguage(sourceMeta,group)};
    dedupe[k]=item;result.push(item);
  }
  return result;
}
function drawSources(){
  var area=D("source-items");clear(area);
  for(var i=0;i<SOURCES.length;i++){(function(s,j){
    var btn=E("button","source-btn"+(s.id===source?" active":""));
    btn.type="button";btn.setAttribute("data-source",s.id);
    btn.appendChild(E("span","source-label",s.title||("Lista "+(j+1))));
    on(btn,"click",function(){selectSource(s.id);});area.appendChild(btn);
  }(SOURCES[i],i));}
  T(D("source-count"),SOURCES.length+" listas");
}
function addCountryOptions(){
  http("/stream/countries?list=lista-2",function(status,raw){
    if(status!==200)return;
    var values;
    try{values=JSON.parse(raw).countries||[];}catch(e){return;}
    var added=0;
    for(var j=0;j<values.length;j++){
      var c=values[j],id=String(c.code||"").toUpperCase();
      if(!/^[A-Z]{2}$/.test(id)||id==="UK"&&hasCountry("UK")||hasCountry(id))continue;
      COUNTRY.splice(COUNTRY.length-1,0,[id,String(c.name||id).slice(0,80)]);
      added++;
    }
    COUNTRY.sort(compareCountries);
    if(added){var focus=document.activeElement,
        current=focus&&focus.getAttribute("data-country");
      drawCountries();
      if(current)selectNewCountryFocus(current);
    }
    T(D("country-caption"),String(COUNTRY.length-2)+" países");
  });
}
function hasCountry(code){
  for(var i=0;i<COUNTRY.length;i++)if(COUNTRY[i][0]===code)return true;
  return false;
}

function countryLiveLookup(id){return youtubeEvent(null,id);}
function compareCountryChannels(a,b){return window.StreamNowCountryLive.compare(a,b,countryLiveLookup,Date.now());}
function countryCatalog(items,code){
 return window.StreamNowCountryLive.merge(items||[],youtubeChannels(code),countryLiveLookup,Date.now());
}
function treeKey(code,genre){return code+":"+genre;}
function treeGroups(code,genre){
 var src=countryCatalog(cache["lista-2:"+code],code),items=[];
 for(var i=0;i<src.length;i++)if(genreFits(src[i],genre)&&!isHidden(src[i]))items.push(src[i]);
 items.sort(compareCountryChannels);
 return items;
}
function switchMobilePane(name){
 if(!mobileMode)return;
 var countryPane=name!=="guide",left=D("mobile-countries-panel"),
     right=D("mobile-guide-panel");
 document.documentElement.className=document.documentElement.className
   .replace(/\s*dm-mobile-pane-(?:countries|guide)/g,"")+
   (countryPane?" dm-mobile-pane-countries":" dm-mobile-pane-guide");
 left.setAttribute("aria-hidden",countryPane?"false":"true");
 right.setAttribute("aria-hidden",countryPane?"true":"false");
 D("mobile-countries").setAttribute("aria-pressed",countryPane?"true":"false");
 D("mobile-guide").setAttribute("aria-pressed",countryPane?"false":"true");
}
function drawCountries(){
 var area=D("country-items");clear(area);
 // "Todos" is a search/filter, not a geographical country.
 for(var i=1;i<COUNTRY.length;i++){(function(entry){
  var code=entry[0],opened=!!openCountries[code],cached=cache["lista-2:"+code];
  var items=(opened||cached)?countryCatalog(cached,code):null;
  var wrap=E("div","tree-country");area.appendChild(wrap);
  var btn=E("button","country-btn tree-country-btn"+(country===code?" active":""));
  btn.type="button";btn.setAttribute("data-country",code);
  btn.setAttribute("aria-expanded",opened?"true":"false");
  btn.appendChild(E("span","tree-chevron",opened?"▾":"▸"));
  btn.appendChild(E("span","tree-label",entry[1]));
  if(items){var count=0;for(var n=0;n<items.length;n++)if(!isHidden(items[n]))count++;
   btn.appendChild(E("span","tree-count",String(count)));}
  on(btn,"click",function(){chooseCountry(code);});wrap.appendChild(btn);
  if(!opened)return;
  var subtree=E("div","tree-categories");wrap.appendChild(subtree);
  if(treeErrors[code]&&!items.length){subtree.appendChild(E("p","tree-error","Falha no catálogo. Selecione novamente."));return;}
  if(!items){subtree.appendChild(E("p","tree-loading","Carregando canais…"));return;}
  if(!items.length){subtree.appendChild(E("p","tree-loading","Nenhum canal encontrado."));return;}
  var genres=TREE_GENRES.slice(),genreIds={};
  for(var m=0;m<genres.length;m++)genreIds[genres[m][0]]=true;
  for(m=0;m<items.length;m++)if(items[m].liveId&&!genreIds[items[m].genre]){
   genreIds[items[m].genre]=true;genres.push([items[m].genre,youtubeGenreName(items[m].genre)]);
  }
  for(var g=0;g<genres.length;g++){(function(genre){
    var id=genre[0],filtered=treeGroups(code,id);
    if(!filtered.length)return;
    var key=treeKey(code,id),expanded=!!openGenres[key];
    var cat=E("button","tree-genre-btn"+(country===code&&category===id?" active":""));
    cat.type="button";cat.setAttribute("data-country",code);
    cat.setAttribute("data-genre",id);cat.setAttribute("aria-expanded",expanded?"true":"false");
    cat.appendChild(E("span","tree-chevron",expanded?"▾":"▸"));
    cat.appendChild(E("span","tree-label",genre[1]));
    cat.appendChild(E("span","tree-count",String(filtered.length)));
    on(cat,"click",function(){chooseGenre(code,id);});subtree.appendChild(cat);
    if(!expanded)return;
    var list=E("div","tree-channel-list");subtree.appendChild(list);
    var max=treeLimits[key]||20;
    for(var n=0;n<filtered.length&&n<max;n++){(function(channel){
      var ch=E("button","tree-channel-btn"+(selected&&selected.id===channel.id?" active":""));
      ch.type="button";ch.setAttribute("data-channel-id",channel.id);
      ch.setAttribute("data-country",code);
      ch.appendChild(E("span","tree-channel-name",
        (channel.liveTitle||channel.name)+(channel.officialUrl&&(!channel.urls||!channel.urls.length)?" ↗":"")));
      ch.appendChild(E("span","tree-channel-class",classificationName(channel)));
      if(channel.officialUrl&&(!channel.urls||!channel.urls.length))
        ch.setAttribute("title","Site/app oficial externo — "+channel.name);
      on(ch,"click",function(){chooseTreeChannel(code,id,channel);});list.appendChild(ch);
    }(filtered[n]));}
    if(filtered.length>max){
      var more=E("button","tree-more-btn","Mostrar mais "+Math.min(20,filtered.length-max));
      more.type="button";more.setAttribute("data-country",code);
      on(more,"click",function(){
        var next=filtered[max];treeLimits[key]=max+20;drawCountries();
        if(next)focusTreeChannel(code,next.id);
      });
      list.appendChild(more);
    }
  }(genres[g]));}
 }(COUNTRY[i]));}
}
function focusTreeChannel(code,id){
 var list=D("country-items").getElementsByTagName("button");
 for(var i=0;i<list.length;i++)
  if(list[i].getAttribute("data-country")===code &&
    list[i].getAttribute("data-channel-id")===id){focusTV(list[i]);return;}
}
function focusTreeGenre(code,genre){
 var list=D("country-items").getElementsByTagName("button");
 for(var i=0;i<list.length;i++)
  if(list[i].getAttribute("data-country")===code &&
    list[i].getAttribute("data-genre")===genre){focusTV(list[i]);return;}
}
/* At most one category stays expanded across the navigation tree.
 * Expand another category without scrolling through the previous channel list. */
function closeAllGenres(){
 openGenres={};
}
/* Countries start closed, including Brazil; the guide only shows channels
 * after a country is intentionally opened. The video remains untouched. */
/* On the landing screen expose real selectable publisher sources, not
 * research-only leads. A YouTube channel may have no embeddable live now. */
function drawOfficialHome(){
 var area=D("channel-items");if(!area)return;
 clear(area);
 var priority=["br-cazetv","br-getv","br-cnn-brasil-live",
   "br-times-brasil-cnbc-live","us-bloomberg-tv-live",
   "br-goat","br-xsports","br-sbtnews-youtube",
   "world-dw-news-youtube","world-aljazeera-english-youtube",
   "world-athletics-youtube","olympics-youtube-official",
   "br-tvbrasil","pt-rtp1","br-euronews","us-abcnews","uk-skynews"];
 var entries=[],i,j,x;
 for(i=0;i<priority.length;i++){
  for(j=0;j<officialFree.length;j++){
   x=officialFree[j];
   if(x.id===priority[i]&&validOfficialUrl(x.url)){entries.push(x);break;}
  }
 }
 var active=youtubeChannels();
 entries=active.concat(entries.filter(function(entry){return !youtubeProvider(entry.embed);}));
 T(D("catalog-title"),"Canais oficiais para assistir");
 T(D("catalog-subtitle"),"Escolha um canal. Lives do YouTube só reproduzem se estiverem ativas e permitirem incorporação; outras fontes abrem no site oficial.");
 T(D("result-count"),entries.length+" fontes oficiais");
 T(D("catalog-status"),active.length?
   "Selecione um canal. O sinal pode estar fora do ar ou indisponível em sua região.":
   youtubeStatus());
 visibleEl(D("show-more"),false);
 for(i=0;i<entries.length;i++){(function(entry){
  var c=entry.liveId?entry:{id:"official:"+entry.id,source:"official",name:entry.name,
   code:entry.code,genre:entry.genre||"other",group:"Emissora oficial",discovered:entry.discovered,
   origins:["Fonte oficial"],premium:false,urls:[],lang:entry.lang||"",
   officialUrl:entry.url,officialAccess:entry.access,
   officialNotes:entry.notes,embed:entry.embed||null};
  var row=E("div","channel-row");
  var btn=E("button","channel-btn");btn.type="button";
  btn.setAttribute("data-channel-id",c.id);
  btn.appendChild(E("strong","channel-title",c.liveTitle||c.name));
  btn.appendChild(E("span","channel-classification",
   entry.liveId?(youtubeEvent(null,entry.liveId)&&Date.now()<youtubeEvent(null,entry.liveId).expires?
     "● Ao vivo · ":"Aguardando revalidação · ")+entry.name+" · YouTube":entry.embed?"YouTube oficial · live conforme programação":"Site oficial · assistir na emissora"));
  on(btn,"click",function(){play(c);});
  row.appendChild(btn);
  var starred=isFavorited(c);
  var star=E("button","fav-btn"+(starred?" marked":""),starred?"★":"☆");
  star.type="button";star.setAttribute("aria-label","Favoritar "+c.name);
  on(star,"click",function(){toggleFavorite(c);drawOfficialHome();});
  if(!c.discovered)row.appendChild(star);area.appendChild(row);
 }(entries[i]));}
}
function showCountryPrompt(){
 if(youtubeMode)setGuideMode(false);
 cancelGlobalSearch();
 country="ALL";category="all";search="";limit=60;
 D("search").value="";
 channels=[];visible=[];
 drawOfficialHome();
}
function chooseCountry(code){
 if(youtubeMode)setGuideMode(false);
 if(openCountries[code]){
  openCountries[code]=false;closeAllGenres();
  if(country===code){serial++;showCountryPrompt();}
  drawCountries();selectNewCountryFocus(code);return;
 }
 closeAllGenres();
 cancelGlobalSearch();
 openCountries[code]=true;country=code;category="all";search="";
 D("search").value="";limit=60;drawCountries();
 selectNewCountryFocus(code);loadChannels();switchMobilePane("guide");
}
function chooseGenre(code,genre){
 if(youtubeMode)setGuideMode(false);
 var k=treeKey(code,genre),expanding=!openGenres[k];
 closeAllGenres();
 if(expanding)openGenres[k]=true;
 cancelGlobalSearch();
 country=code;category=expanding?genre:"all";
 search="";D("search").value="";limit=60;
 openCountries[code]=true;
 drawCountries();focusTreeGenre(code,genre);loadChannels();switchMobilePane("guide");
}
function chooseTreeChannel(code,genre,c){
 if(youtubeMode)setGuideMode(false);
 cancelGlobalSearch();
 country=code;category=genre;search="";limit=60;D("search").value="";
 channels=cache["lista-2:"+code]||[];renderChannels();play(c,true);
 switchMobilePane("guide");
}
function drawCategories(){
  var area=D("category-items"),btns=area.getElementsByTagName("button");
  for(var i=0;i<btns.length;i++){
    var b=btns[i];
    b.className="filter-btn"+(b.getAttribute("data-category")===category?" active":"");
  }
}
function refresh(){
 if(youtubeMode){loadOfficialDirectory();loadYouTubeEvents(true);return;}
  if(globalSearchMode){runGlobalSearch();return;}
  closeAllGenres();category="all";cache={};treeErrors={};
  if(source==="lista-2"&&country==="ALL"){
    showCountryPrompt();drawCountries();return;
  }
  loadChannels();
}
function selectSource(id){
 if(youtubeMode)setGuideMode(false);
  cancelGlobalSearch();
  if(source===id&&channels.length)return;
  source=id;country=(id==="lista-2"||id==="lista-8"||id==="lista-9")?"BR":"ALL";
  category="all";search="";D("search").value="";limit=60;
  T(D("head-source"),sourceName());
  drawSources();drawCountries();drawCategories();
  selectNewSourceFocus(id);
  loadChannels();
}
function loadChannels(){
  serial++;var seq=serial,code=(source==="lista-2"||source==="lista-8"||source==="lista-9")?country:"ALL";
  var cacheKey=source+":"+code;
  T(D("catalog-title"),countryName(country));
  T(D("catalog-subtitle"),category==="all"?"Todos os canais":genreName(category));
  T(D("catalog-status"),"Organizando canais de "+countryName(country)+"…");
  T(D("result-count"),"Carregando");
  clear(D("channel-items"));visibleEl(D("show-more"),false);
  if(cache[cacheKey]){
    channels=attachOfficial(code,cache[cacheKey]);cache[cacheKey]=channels;
    T(D("catalog-status"),"Canais por país · sinais não verificados e sites oficiais identificados");
    renderChannels();drawCountries();return;
  }
  treeErrors[code]=false;drawCountries();
  http("/stream/catalog?list="+encodeURIComponent(source)+"&country="+encodeURIComponent(code),function(st,body){
    if(seq!==serial){
      // Keep independently expanded countries usable even after switching focus.
      if(st===200)cache[cacheKey]=attachOfficial(code,parse(body,code));
      else {cache[cacheKey]=attachOfficial(code,[]);treeErrors[code]=!cache[cacheKey].length;}
      drawCountries();return;
    }
    if(st!==200){
      channels=attachOfficial(code,[]);cache[cacheKey]=channels;
      treeErrors[code]=!channels.length;renderChannels();drawCountries();
      T(D("catalog-status"),"Fontes M3U não carregaram (erro "+st+"). "+
        channels.length+" acessos oficiais externos estão disponíveis.");
      return;
    }
    var parsed=parse(body,(source==="lista-2"||source==="lista-8"||source==="lista-9")&&code!=="ALL"?code:"ALL");
    channels=attachOfficial(code,parsed);
    cache[cacheKey]=channels;
    if(source==="lista-2"){
      var count=/#DM_SOURCES_LOADED:([^\r\n]+)/.exec(body),
        missing=/#DM_PARTIAL:([^\r\n]+)/.exec(body),
        cut=/#DM_TRUNCATED:1/.test(body);
      T(D("catalog-status"),"Canais do país"+
        (count?" · Fontes: "+count[1]:"")+
        (missing?" · Fontes indisponíveis: "+missing[1]:"")+
        (cut?" · Catálogo geral parcial; selecione um país":"")+
        " · Reprodução não garantida.");
    }else T(D("catalog-status"),"Lista pública · reprodução ainda não verificada nesta TV.");
    renderChannels();drawCountries();
  });
}
function fits(c){
  if(isHidden(c))return false;
  if(country!=="ALL" && c.code!==country)return false;
  if(category!=="all"&&category!=="fav"&&!genreFits(c,category))return false;
  if(category==="fav"&&!isFavorited(c))return false;
  if(search && lower(c.name+" "+(c.originalName||"")+" "+
    ((c.aliases||[]).join(" "))+" "+c.group).indexOf(search)<0)return false;
  return true;
}

/* Global search is independent of the expanded country. It reads one
 * authenticated cross-country server endpoint, plus official-site listings.
 * The country tree, active player and favorites remain unchanged. */
function cancelGlobalSearch(){
 globalSearchSeq++;
 if(globalSearchTimer!==null){clearTimeout(globalSearchTimer);globalSearchTimer=null;}
 globalSearchMode=false;globalResults=[];globalStatus="";
}
function globalSearchMatches(serverItems,query){
 var found=[],seen={},i,k,c,code;
 function append(item){
  if(!item||!item.code||isHidden(item))return;
  k=item.code+"|"+lower(item.originalName||item.name);
  if(seen[k])return;
  seen[k]=true;found.push(item);
 }
 for(var a=0;a<serverItems.length;a++)append(serverItems[a]);
 for(var key in cache)if(Object.prototype.hasOwnProperty.call(cache,key)&&
     key.indexOf("lista-2:")===0){
  var list=cache[key]||[];
  for(i=0;i<list.length;i++){
   c=list[i];
   if(lower(c.name+" "+(c.originalName||"")+" "+((c.aliases||[]).join(" "))).indexOf(query)>=0)append(c);
  }
 }
 for(i=0;i<officialFree.length;i++){
  var x=officialFree[i];
  if(!validOfficialUrl(x.url)||lower(x.name).indexOf(query)<0)continue;
  append({id:"official:"+x.id,source:"official",name:x.name,code:x.code,
   genre:x.genre||"other",group:"Site/app oficial",origins:["Emissora"],
   premium:false,urls:[],lang:x.lang||"",officialUrl:x.url,
   officialAccess:x.access,officialNotes:x.notes,embed:x.embed||null});
 }
 return found;
}
function runGlobalSearch(){
 if(youtubeMode){search=lower(D("search").value);limit=60;renderChannels();return;}
 var value=lower(D("search").value),token=++globalSearchSeq;
 if(globalSearchTimer!==null){clearTimeout(globalSearchTimer);globalSearchTimer=null;}
 search=value;limit=60;
 if(!value){
  globalSearchMode=false;globalResults=[];globalStatus="";
  if(country==="ALL"){showCountryPrompt();return;}
  channels=cache[source+":"+country]||channels;
  T(D("catalog-title"),countryName(country));
  T(D("catalog-subtitle"),category==="all"?"Todos os canais":genreName(category));
  T(D("catalog-status"),"Exibindo novamente os canais de "+countryName(country)+".");
  renderChannels();return;
 }
 globalSearchMode=true;
 globalResults=globalSearchMatches([],value);
 globalStatus=value.length<2?"Digite pelo menos 2 caracteres para pesquisar todos os países.":
   "Pesquisando canais em todos os países e listas…";
 renderChannels();
 if(value.length<2)return;
 globalSearchTimer=setTimeout(function(){
  globalSearchTimer=null;
  http("/stream/search?q="+encodeURIComponent(value),function(st,body){
   if(token!==globalSearchSeq||!globalSearchMode||lower(D("search").value)!==value)return;
   if(st!==200){
    globalStatus="Busca geral indisponível. Mostrando apenas resultados locais já conhecidos.";
    renderChannels();return;
   }
   var results=parse(body,"ALL");
   globalResults=globalSearchMatches(results,value);
   var sources=/#DM_SOURCES_LOADED:([^\r\n]+)/.exec(body),
       partial=/#DM_PARTIAL:([^\r\n]+)/.exec(body),
       cut=/#DM_TRUNCATED:1/.test(body);
   globalStatus="Busca global"+(sources?" · Fontes consultadas: "+sources[1]:"")+
     (partial?" · Alguns catálogos indisponíveis":"")+
     (cut?" · Resultados limitados; refine a busca":"");
   renderChannels();
  });
 },450);
}

function toggleFavorite(c){
  if(!c||c.discovered)return;
  if(!accountFavoritesReady){
   noteAccountFav("Alteração bloqueada: não foi possível confirmar os favoritos da conta.");
   return;
  }
  // Canonical channel identity is independent of a playlist/source change.
  var k=String(c.code)+":"+lower(c.originalName||c.name);
  if(isFavorited(c)){
   noteAccountFav("Remoção temporariamente bloqueada para proteger seus favoritos. Nenhum canal foi excluído.");
   return;
  }
  accountRequest("POST",{operation:"add",key:k},function(code,data){
   if(code!==200||!data||data.ok!==true){
    noteAccountFav("Não foi possível confirmar o favorito no servidor. Nenhum dado existente foi alterado.");
    return;
   }
   if(!has(favorites,k))favorites.push(k);
   favoriteMeta[k]=safeSnapshot(c);
   favoriteMeta[k].key=k;
   // Preserve display names only in account-scoped metadata. Never overwrite
   // legacy favorite lists or copy another viewer's metadata.
   try{localStorage.setItem(accountMetaPrefix+accountFavoritesUser,JSON.stringify(favoriteMeta));}catch(e){}
   updateFavButton();renderChannels();drawQuickLists();
   noteAccountFav("Novo favorito salvo na conta. Listas anteriores preservadas.");
  });
}
function updateFavButton(){
  var b=D("player-favorite");b.disabled=!selected||!!selected.discovered;
  T(b,selected&&isFavorited(selected)?"★ Favoritado":"☆ Favoritar");
}
function noteYouTubeStatus(){
 T(D("catalog-status"),youtubeStatus());
}
var youtubeCategory="all";
function youtubeCategoryGroup(c){
 var g=c.genre;
 if(g==="sports"||g==="news"||g==="music"||g==="travel")return g;
 if(g==="webcam"||g==="webcams"||g==="camera"||g==="cameras")return "cameras";
 if(g==="animals"||g==="nature")return "nature";
 if(g==="culture"||g==="documentary"||g==="documentaries"||g==="education")return "culture";
 if(g==="general"||g==="tv"||g==="varieties"||g==="entertainment"||g==="movies"||g==="comedy")return "varieties";
 return "other";
}
function youtubeCategoryControl(area,rows){
 var control=D("youtube-category-filter");
 if(!control){
   control=E("select","filter-btn");control.id="youtube-category-filter";
   control.setAttribute("aria-label","Categoria de transmissões do YouTube");
   control.style.width="100%";control.style.marginBottom="8px";
   control.onchange=function(){youtubeCategory=control.value;limit=60;renderChannels();};
   area.parentNode.insertBefore(control,area);
 }
 control.style.display=youtubeMode?"":"none";
 if(!youtubeMode)return;
 var groups=[["all","Todas as transmissões"],["sports","Esportes"],["news","Notícias"],["varieties","Variedades"],["music","Música"],["travel","Turismo e viagens"],["cameras","Câmeras ao vivo"],["culture","Cultura e educação"],["nature","Natureza"],["other","Outras categorias"]];
 var counts={all:rows.length};
 for(var i=0;i<rows.length;i++){var g=youtubeCategoryGroup(rows[i]);counts[g]=(counts[g]||0)+1;}
 clear(control);
 for(var j=0;j<groups.length;j++){
   var option=E("option","",groups[j][1]+" ("+(counts[groups[j][0]]||0)+")");
   option.value=groups[j][0];control.appendChild(option);
 }
 control.value=youtubeCategory;
}
function renderChannels(){
  if(!youtubeMode&&D("youtube-category-filter"))D("youtube-category-filter").style.display="none";
  if(!youtubeMode&&!globalSearchMode&&source==="lista-2"&&country==="ALL"){showCountryPrompt();return;}
  var all=[],i,area=D("channel-items");clear(area);
  if(youtubeMode){
    all=youtubeChannels(null,search);
    youtubeCategoryControl(area,all);
    if(youtubeCategory!=="all")all=all.filter(function(c){return youtubeCategoryGroup(c)===youtubeCategory;});
    T(D("catalog-title"),"YouTube");
    T(D("catalog-subtitle"),Date.now()<youtubeFeedValidUntil?"Transmissões confirmadas ao vivo":"Últimas transmissões encontradas");
    noteYouTubeStatus();
  }else if(globalSearchMode){
    all=youtubeChannels(null,search);
    for(i=0;i<globalResults.length;i++){
      if(!isHidden(globalResults[i])&&(!youtubeProvider(globalResults[i].embed)||globalResults[i].urls.length))
        all.push(globalResults[i]);
    }
    var rank={BR:0,PT:1,US:2};
    all.sort(function(a,b){
      var ar=Object.prototype.hasOwnProperty.call(rank,a.code)?rank[a.code]:3;
      var br=Object.prototype.hasOwnProperty.call(rank,b.code)?rank[b.code]:3;
      if(ar!==br)return ar-br;
      if(a.code!==b.code)return a.code<b.code?-1:1;
      var x=lower(a.originalName||a.name),y=lower(b.originalName||b.name);
      return x<y?-1:x>y?1:0;
    });
    T(D("catalog-title"),"Resultados em todos os países");
    T(D("catalog-subtitle"),"Busca global: "+D("search").value);
    T(D("catalog-status"),globalStatus);
  }else{
    var countryRows=source==="lista-2"?countryCatalog(channels,country):channels;
    for(i=0;i<countryRows.length;i++)if(fits(countryRows[i]))all.push(countryRows[i]);
    all.sort(compareCountryChannels);
  }
  visible=all;
  var videos=0,external=0;
  for(i=0;i<visible.length;i++){
    if(visible[i].urls&&visible[i].urls.length)videos++;
    else if(visible[i].officialUrl)external++;
  }
  if(youtubeMode){
    var liveCount=0;
    for(i=0;i<all.length;i++)if(youtubeEvent(null,all[i].liveId)&&Date.now()<youtubeEvent(null,all[i].liveId).expires)liveCount++;
    T(D("result-count"),liveCount+" transmissões ao vivo"+(all.length>liveCount?" · "+(all.length-liveCount)+" sem live verificada":""));
  }
  else if(globalSearchMode){
    var codes={},countries=0;
    for(i=0;i<all.length;i++)if(!codes[all[i].code]){codes[all[i].code]=true;countries++;}
    T(D("result-count"),all.length+" resultados em "+countries+" países · "+
      videos+" sinais · "+external+" sites oficiais");
  }else T(D("result-count"),videos+" sinais · "+external+" sites oficiais");
  if(!all.length){
    var emptyText=youtubeMode?(Date.now()>=youtubeFeedValidUntil?youtubeStatus():"Nenhum canal do YouTube encontrado.") :globalSearchMode?(search.length<2?"Digite 2 ou mais caracteres.":globalStatus.indexOf("Pesquisando")===0?"Buscando canais em todos os países…":globalStatus.indexOf("indisponível")>=0?"Não foi possível consultar todas as listas. Tente novamente.":"Nenhum canal encontrado para esta busca."):channels.length?"Nenhum canal nesta categoria ou busca.":"Nenhum canal catalogado neste país.";
    area.appendChild(E("p","loading",emptyText));
  }
  for(i=0;i<all.length&&i<limit;i++){(function(c,j){
    var row=E("div","channel-row"+(selected&&selected.id===c.id?" current":""));
    row.appendChild(E("span","channel-number",String(j+1)));
    var btn=E("button","channel-btn");btn.type="button";
    var staleEvent=c.liveId&&youtubeEvent(null,c.liveId);
    if(staleEvent&&Date.now()>=staleEvent.expires)btn.setAttribute("aria-disabled","true");
    var extra=(!youtubeMode&&c.officialUrl&&(!c.urls||!c.urls.length)&&!officialEmbedUrl(c)?" ↗":"");
    btn.appendChild(E("strong","channel-title",(youtubeMode?(c.liveTitle||c.name):c.name)+extra));
    var sportLabel={event:"Evento esportivo",commentary_only:"Acompanhamento sem imagens",
                    program:"Programa esportivo",unverified_format:"Formato esportivo sem confirmação"};
    btn.appendChild(E("span","channel-classification",classificationName(c)+(sportLabel[c.sport]?" · "+sportLabel[c.sport]:"")+(c.liveId?" · "+c.name+(c.regionRestricted?" · Restrições territoriais":""):"")+(youtubeMode?
      " · "+youtubeGenreName(c.genre)+" · "+(c.pinnedReference?"Canal oficial · live não confirmada":youtubeEvent(c.embed.channelId,c.liveId)&&Date.now()<youtubeEvent(c.embed.channelId,c.liveId).expires?"Ao vivo verificado":"Aguardando revalidação"):"")));
    var from="";
    if((source==="lista-2"||globalSearchMode)&&c.origins&&c.origins.length){
      from="Origem: "+c.origins.map(function(x){return x.replace(/^lista-/,"Lista ");}).join(", ");
    }
    var details=(c.genre==="news"?"Notícias":c.genre==="sports"?"Esportes":genreName(c.genre))+
      (c.premium?" · Assinatura":"")+
      (c.originalName?" · Nome da fonte: "+c.originalName:"")+
      (youtubeMode?" · Fonte: YouTube":c.officialUrl?" · Site/app oficial externo":"")+
      (from?" · "+from:"");
    btn.setAttribute("title",details);
    btn.setAttribute("aria-label",(c.liveTitle||c.name)+" · "+c.name+" · "+classificationName(c)+" · "+details);
    btn.setAttribute("data-channel-id",c.id);
    on(btn,"click",function(){play(c);});row.appendChild(btn);
    var starred=isFavorited(c);
    var star=E("button","fav-btn"+(starred?" marked":""),starred?"★":"☆");
    star.type="button";star.setAttribute("aria-label","Favoritar "+c.name);
    star.setAttribute("data-channel-id",c.id);
    on(star,"click",function(){toggleFavorite(c);focusChannelAfterRender(c.id,true);});if(!c.discovered)row.appendChild(star);
    area.appendChild(row);
  }(all[i],i));}
  visibleEl(D("show-more"),all.length>limit);
  T(D("show-more"),"Mostrar mais "+Math.min(60,Math.max(0,all.length-limit))+" canais");
}
function play(c,fromTree){
  if(c.liveId){
    var live=youtubeEvent(c.embed.channelId,c.liveId);
    if(!live||Date.now()>=live.expires){renderChannels();return;}
  }
  crossModeUsed=false;clearPlaybackWatch();clearOfficialFrame();recordVisit(c);
  visibleEl(D("official-open"),!!c.officialUrl&&(!c.liveId||!!youtubeEvent(null,c.liveId)));
  T(D("official-open"),c.discovered?"Assistir no YouTube":c.premium?"Abrir plataforma oficial":"Abrir no site/app oficial");
  if(c.officialUrl&&(!c.urls||!c.urls.length||(c.liveId&&hasVerifiedCrossModeBinding(c)))&&!c.premium){
    try{video.pause();video.removeAttribute("src");video.load();}catch(e){}
    selected=c;T(D("now-name"),c.liveTitle||c.name);
    T(D("now-meta"),countryName(c.code)+" · "+(c.officialAccess||"Site oficial"));
    var url=officialEmbedUrl(c),framed=!!url&&!!officialFrame;
    if(framed){
      if(youtubeProvider(c.embed))D("player-frame").className="player-frame youtube-frame";
      if(telemadridWidget(c))T(D("now-meta"),"Espanha · Player GlobeNow / YouTube · transmissão sujeita a disponibilidade");
      var initialEvent=youtubeProvider(c.embed)&&youtubeEvent(c.embed.channelId,c.liveId);
      if(initialEvent&&!telemadridWidget(c)&&!initialEvent.external&&Date.now()<initialEvent.expires)startYoutubeSignal(initialEvent);else officialFrame.src=url;
      officialFrame.title="Player oficial · "+c.name;
      visibleEl(officialFrame,true);
      var event=youtubeProvider(c.embed)&&youtubeEvent(c.embed.channelId,c.liveId);
      T(D("play-status"),telemadridWidget(c)?"GlobeNow / YouTube · player incorporado":event&&Date.now()<event.expires?"YouTube · Ao vivo verificado":"Player oficial · aguardando revalidação");
      if(event)youtubeExpiryTimer=setTimeout(function expireSelected(){
        if(youtubeActiveId!==event.id)return;
        var refreshed=youtubeEvent(c.embed.channelId,youtubeActiveId);
        if(refreshed&&refreshed.id===event.id&&Date.now()<refreshed.expires){
          youtubeExpiryTimer=setTimeout(expireSelected,Math.max(1,refreshed.expires-Date.now()));
          return;
        }
        T(D("play-status"),"Player oficial · aguardando revalidação");
        if(youtubeMode)renderChannels();
      },Math.max(0,event.expires-Date.now()));
      T(D("player-error"),event?"Se o player do YouTube recusar a reprodução, tente abrir a live no YouTube.":"Player oficial incorporado. O Stream não confirma "+
        "se há transmissão agora. Se não houver imagem, pode estar encerrada, "+
        "restrita ou com incorporação bloqueada. Tente Abrir no site/app oficial.");
    }else{
      var liveLink=youtubeProvider(c.embed)&&youtubeEvent(c.embed.channelId,c.liveId);
      T(D("play-status"),liveLink?(Date.now()<liveLink.expires?"YouTube · Ao vivo":"YouTube · Aguardando revalidação"):"Acesso oficial externo");
      T(D("player-error"),"Este serviço abre no site ou aplicativo oficial; "+
        "não há player incorporável verificado para esta fonte.");
    }
    visibleEl(D("player-empty"),!framed);visibleEl(video,false);
    if(telemadridWidget(c)&&framed)T(D("player-error"),"Fonte alternativa incorporada. Pressione Play dentro do player, se necessário. A disponibilidade do vídeo ao vivo depende da emissora.");
    visibleEl(D("player-error"),!framed||telemadridWidget(c)||(!event&&!youtubeMode));
    D("player-retry").disabled=!framed;D("player-fullscreen").disabled=!framed;
    updateFavButton();renderChannels();drawCountries();
    if(fromTree)focusTreeChannel(c.code,c.id);else focusChannelAfterRender(c.id,false);
    return;
  }
  if(c.premium){
    try{video.pause();video.removeAttribute("src");video.load();}catch(e){}
    selected=c;T(D("now-name"),c.name);
    T(D("now-meta"),countryName(c.code)+" · Listado, sem autorização de transmissão verificada");
    T(D("play-status"),"Acesso oficial necessário");
    visibleEl(D("player-empty"),true);visibleEl(video,false);
    T(D("player-error"),"Canal ou serviço por assinatura. Não existe acesso gratuito "+
      "ao sinal integral dentro deste player. Consulte o provedor oficial.");
    visibleEl(D("player-error"),true);
    D("player-retry").disabled=true;D("player-fullscreen").disabled=true;
    updateFavButton();renderChannels();drawCountries();
    if(fromTree)focusTreeChannel(c.code,c.id);else focusChannelAfterRender(c.id,false);
    return;
  }
  selected=c;T(D("now-name"),c.name);
  T(D("now-meta"),countryName(c.code)+" · "+
    (c.originalName?"Fonte: "+c.originalName+" · ":"")+
    (c.group||"Ao vivo")+" · verificando reprodução…");
  T(D("play-status"),"Conectando…");updateFavButton();
  visibleEl(D("player-empty"),false);visibleEl(video,true);visibleEl(D("player-error"),false);
  D("player-retry").disabled=false;D("player-fullscreen").disabled=false;
  startPlaybackWatch(c);
  renderChannels();drawCountries();
  if(fromTree)focusTreeChannel(c.code,c.id);else focusChannelAfterRender(c.id,false);
}
/* Directional navigation stays inside the focused column on UP/DOWN.
 * LEFT/RIGHT changes columns; only that column scrolls, never the video.
 * ES5-compatible for older Samsung Tizen browsers.
 */
function columnOf(el){
  while(el&&el!==document.body){
    if(el.className&&typeof el.className==="string"&&(" "+el.className+" ").indexOf(" column ")>=0)return el;
    el=el.parentNode;
  }
  return null;
}
function focusableItems(col){
  var nodes=col.querySelectorAll(".quick-toggle,.quick-entry-btn,.country-btn,.tree-genre-btn,.tree-channel-btn,.tree-more-btn,.channel-btn,.fav-btn,#youtube-shortcut,#guide-tv,#guide-youtube,#search,#clear-search,#refresh,#restore-hidden,#show-more,#official-open,#provider-toggle,#technical-toggle,.provider-entry,#player-favorite,#player-retry,#player-fullscreen,#video");
  var out=[];
  for(var i=0;i<nodes.length;i++){
    var x=nodes[i];
    if(x.offsetHeight>0&&x.offsetWidth>0&&!x.disabled&&x.hidden!==true)out.push(x);
  }
  return out;
}
function keepVisibleInColumn(col,item){
  if(!col||!item)return;
  var a=col.getBoundingClientRect(),b=item.getBoundingClientRect();
  var top=a.top+12,bottom=a.bottom-12;
  if(b.top<top)col.scrollTop-=top-b.top;
  else if(b.bottom>bottom)col.scrollTop+=b.bottom-bottom;
}
function focusTV(item){
  if(!item)return;
  item.focus();
  keepVisibleInColumn(columnOf(item),item);
}
function selectNewCountryFocus(code){
  var all=D("country-items").getElementsByTagName("button");
  for(var i=0;i<all.length;i++)if(all[i].getAttribute("data-country")===code){focusTV(all[i]);break;}
}
function selectNewSourceFocus(code){
  var all=D("source-items").getElementsByTagName("button");
  for(var i=0;i<all.length;i++)if(all[i].getAttribute("data-source")===code){focusTV(all[i]);break;}
}
function focusChannelAfterRender(channelId,star){
  var all=D("channel-items").getElementsByTagName("button");
  for(var i=0;i<all.length;i++)if(all[i].getAttribute("data-channel-id")===channelId &&
     (star?all[i].className.indexOf("fav-btn")>=0:all[i].className.indexOf("channel-btn")>=0)){
    focusTV(all[i]);return;
  }
}
function zapChannel(delta){
 var list=visible.filter(function(c){
  if(c.premium||isHidden(c))return false;
  if(c.liveId){var event=youtubeEvent(c.embed.channelId,c.liveId);return !!event&&Date.now()<event.expires&&!event.external;}
  return !!(c.urls&&c.urls.length)||!!officialEmbedUrl(c);
 });
 if(!list.length)return false;
 var at=-1;for(var i=0;i<list.length;i++)if(selected&&list[i].id===selected.id){at=i;break;}
 var next=at<0?(delta>0?0:list.length-1):(at+delta+list.length)%list.length;
 if(at===next)return false;
 play(list[next]);return true;
}
function initRemote(){
  on(document,"keydown",function(e){
    var code=e.keyCode||e.which;
    if(e.target&&/^(INPUT|TEXTAREA|SELECT)$/.test(e.target.tagName))return;
    if(code===427||code===428||e.key==="ChannelUp"||e.key==="ChannelDown"){if(e.preventDefault)e.preventDefault();zapChannel(code===428||e.key==="ChannelDown"?-1:1);return;}
    if(code!==37&&code!==38&&code!==39&&code!==40&&code!==33&&code!==34&&code!==35&&code!==36)return;
    if(e.target&&e.target.tagName==="INPUT")return;
    var current=document.activeElement;
    var cols=[document.querySelector(".sidebar"),document.querySelector(".catalog"),document.querySelector(".player-column")];
    var col=columnOf(current)||cols[0],list=focusableItems(col),idx=-1,i;
    for(i=0;i<list.length;i++)if(list[i]===current){idx=i;break;}
    if(code===37||code===39){
      var pos=cols.indexOf(col),next=cols[pos+(code===39?1:-1)];
      if(next){
        var options=focusableItems(next),chosen=null,score=1e20;
        var point=current&&current.getBoundingClientRect?current.getBoundingClientRect():col.getBoundingClientRect();
        var y=point.top+point.height/2;
        for(i=0;i<options.length;i++){
          var rect=options[i].getBoundingClientRect();
          // Prefer same vertical row, but allow off-screen channel entries.
          var distance=Math.abs(rect.top+rect.height/2-y);
          if(distance<score){score=distance;chosen=options[i];}
        }
        if(chosen){if(e.preventDefault)e.preventDefault();focusTV(chosen);}
      }
      return;
    }
    if(!list.length)return;
    if(e.preventDefault)e.preventDefault();
    if(code===33||code===34){
      col.scrollTop+=(code===34?1:-1)*Math.max(180,col.clientHeight*0.75);
      return;
    }
    if(code===36||code===35){focusTV(list[code===36?0:list.length-1]);return;}
    if(idx<0){focusTV(list[code===38?list.length-1:0]);return;}
    var nextIndex=idx+(code===40?1:-1);
    if(code===40&&current.id==="show-more"&&visible.length>limit){
      var nextChannel=visible[limit],oldLimit=limit;
      limit+=60;renderChannels();
      if(nextChannel)focusChannelAfterRender(nextChannel.id,false);
      return;
    }
    if(nextIndex>=0&&nextIndex<list.length){focusTV(list[nextIndex]);return;}
    // Stay in the same column at the boundary, do not jump to another column.
    if(code===40&&idx===list.length-1){col.scrollTop=col.scrollHeight;}
    if(code===38&&idx===0){col.scrollTop=0;}
  });
}
function toggleQuickGroup(kind){
  var id=kind==="recent"?"recent":"favorite";
  var list=D(id+"-items"),button=D(id+"-toggle");
  var expanded=list.hidden;
  list.hidden=!expanded;
  button.setAttribute("aria-expanded",expanded?"true":"false");
  T(button.getElementsByTagName("span")[0],expanded?"▾":"▸");
}
function init(){
  COUNTRY.sort(compareCountries);
  T(D("country-caption"),String(COUNTRY.length-2)+" países");
  loadHidden();loadFav();loadQuickHistory();drawQuickLists();initRemote();
  if(mobileMode){
   switchMobilePane("countries");
   on(D("mobile-countries"),"click",function(){switchMobilePane("countries");});
   on(D("mobile-guide"),"click",function(){switchMobilePane("guide");});
  }
  on(D("recent-toggle"),"click",function(){toggleQuickGroup("recent");});
  on(D("favorite-toggle"),"click",function(){toggleQuickGroup("favorite");});
  on(D("recover-legacy-favorites"),"click",recoverLegacyFavorites);
  on(D("account-import-favorites"),"click",importLocalAccountFavorites);
  on(D("recover-backup-favorites"),"click",recoverFavoriteBackup);
  on(D("export-favorites-backup"),"click",exportFavoritesBackup);
  on(D("search"),"input",runGlobalSearch);
  on(D("search"),"keyup",function(e){if(!("oninput" in D("search")))runGlobalSearch();});
  on(D("clear-search"),"click",function(){D("search").value="";runGlobalSearch();});
  on(D("refresh"),"click",refresh);
  on(D("guide-youtube"),"click",openYouTube);
  on(D("youtube-shortcut"),"click",openYouTube);
  on(D("guide-tv"),"click",function(){showCountryPrompt();drawCountries();});
  on(D("restore-hidden"),"click",restoreHidden);
  on(D("show-more"),"click",function(){
    var next=visible[limit];
    limit+=60;renderChannels();
    if(next)focusChannelAfterRender(next.id,false);
  });
  on(D("player-favorite"),"click",function(){if(selected)toggleFavorite(selected);});
  on(D("player-retry"),"click",function(){if(selected)play(selected);});
  on(D("official-open"),"click",function(){
    if(selected&&validOfficialUrl(selected.officialUrl))
      {
        var event=youtubeProvider(selected.embed)&&youtubeEvent(selected.embed.channelId,youtubeActiveId||selected.liveId);
        window.location.href=event?"https://www.youtube.com/watch?v="+event.id:selected.officialUrl;
      }
  });
  on(D("technical-toggle"),"click",function(){
    var open=D("technical-items").hidden;D("technical-items").hidden=!open;
    D("technical-toggle").setAttribute("aria-expanded",open?"true":"false");
    T(D("technical-toggle"),(open?"▾":"▸")+" Fontes técnicas (listas)");
  });
  on(D("player-fullscreen"),"click",function(){
    var target=officialFrame&&!officialFrame.hidden?officialFrame:video;
    var fn=target.requestFullscreen||target.webkitRequestFullscreen||target.webkitRequestFullScreen||target.webkitEnterFullscreen;
    if(fn)try{fn.call(target);}catch(e){}
  });
  on(video,"playing",function(){
    completePlayback();
    T(D("play-status"),"● Reproduzindo");
    if(selected&&!selected.premium)T(D("now-meta"),countryName(selected.code)+" · Reprodução confirmada nesta sessão");
    visibleEl(D("player-error"),false);
  });
  on(video,"error",function(){
    if(!selected||selected.premium||video.hidden)return;
    if(playbackConfirmed){recoverActiveSignal();return;}
    if(desktopMode&&desktopFailureReason)return;
    T(D("play-status"),"Verificando sinal…");
    T(D("player-error"),"Sinal ainda sem reprodução. "+
      "O Stream verificará até seis sinais disponíveis (até 120 segundos).");
    visibleEl(D("player-error"),true);
  });
  on(video,"ended",function(){if(playbackConfirmed)recoverActiveSignal();});
  // When Samsung denies automatic play, the sixty-second watch starts only
  // after the viewer actually presses Play.
  on(video,"play",function(){
    if(!autoplayBlocked||playbackConfirmed||!selected||selected.premium)return;
    autoplayBlocked=false;
    var token=playbackToken,c=selected;
    if(!desktopMode)playbackTimers.push(setTimeout(function(){
      if(token===playbackToken&&!playbackConfirmed&&selected&&selected.id===c.id)
        hideFailed(c);
    },60000));
  });
  var btns=D("category-items").getElementsByTagName("button");
  for(var i=0;i<btns.length;i++){(function(b){
    on(b,"click",function(){category=b.getAttribute("data-category");limit=60;drawCategories();renderChannels();});
  }(btns[i]));}
  http("/stream/session",function(code,body){
    if(code!==200||body.indexOf('"allowed":true')<0){
      visibleEl(D("tv-layout"),false);visibleEl(D("tv-error"),true);return;
    }
    session=true;
    try{
     var accountData=JSON.parse(body);
     loadAccountFavorites(accountData.user_id);
    }catch(e){
     noteAccountFav("Erro de identificação da conta: alterações bloqueadas.");
    }
    http("/stream/listas/sources.json",function(st,raw){
      if(st!==200){T(D("catalog-status"),"Não foi possível abrir a biblioteca. Tente Atualizar.");return;}
      try{var d=JSON.parse(raw);SOURCES=d.sources||[];}catch(e){SOURCES=[];}
      var verified=[];for(var j=0;j<SOURCES.length;j++)if(/^lista-(?:[1-9]|1[0-4])$/.test(SOURCES[j].id))verified.push(SOURCES[j]);
      SOURCES=verified;drawSources();drawCountries();drawCategories();
      var tech=D("technical-items");clear(tech);
      for(var n=0;n<SOURCES.length;n++)
        tech.appendChild(E("p","technical-source-name",SOURCES[n].title||SOURCES[n].id));
      addCountryOptions();loadOfficialDirectory();loadYouTubeEvents();
      setInterval(function(){
        updateYouTubeRanking();
        if(!document.hidden)loadYouTubeEvents();
      },120000);
      on(document,"visibilitychange",function(){
        if(!document.hidden){updateYouTubeRanking();loadYouTubeEvents();}
      });
      if(!SOURCES.length){T(D("catalog-status"),"Biblioteca sem fontes cadastradas.");return;}
      source="lista-2";
      if(window.location.search==="?guide=youtube")openYouTube();else showCountryPrompt();
    });
  });
}
init();
}());
