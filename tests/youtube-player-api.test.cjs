const {test}=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const s=fs.readFileSync("site/tv.js","utf8");
test("YT.Player lifecycle rejects stale callbacks and handles ended and autoplay",()=>{
 const callbacks=[],labels=[],ended={},videos={},frame={hidden:false,setAttribute(){},parentNode:{replaceChild(){}}},now=Date.now();
 const ctx={document:{createElement:()=>({parentNode:{replaceChild(){}}})},window:{location:{origin:"https://example.test"},YT:{Player:function(el,opts){assert.equal(opts.playerVars.mute,1);assert.equal(opts.playerVars.autoplay,1);assert.equal(opts.host,"https://www.youtube.com");assert.equal(opts.videoId.length,11);callbacks.push(opts.events);}}},youtubePlayer:null,youtubeAttempted:{},youtubeActiveId:"",youtubeApiEpoch:0,youtubeEnded:ended,youtubeVideos:videos,officialFrame:frame,resetYoutubeFrame:()=>{},visibleEl:(el,on)=>{el.hidden=!on},D:()=>({}),T:(el,v)=>labels.push(v),updateYouTubeRanking:()=>{},recoverYoutubeSignal:()=>false};
 vm.createContext(ctx);
 vm.runInContext(s.slice(s.indexOf("function youtubeTrace("),s.indexOf("function resetYoutubeFrame("))+s.slice(s.indexOf("function startYoutubeSignal("),s.indexOf("function clearOfficialFrame(")),ctx);
 const a={id:"abcdefghijk",expires:now+60000},b={id:"lmnopqrstuv",expires:now+60000};
 videos[a.id]=a;videos[b.id]=b;ctx.startYoutubeSignal(a);ctx.startYoutubeSignal(b);
 callbacks[0].onStateChange({data:0});assert.equal(ended[a.id],undefined);
 callbacks[1].onAutoplayBlocked();assert.match(labels.at(-1),/Pressione Play/);
 callbacks[1].onStateChange({data:1});assert.ok(labels.includes("● Reproduzindo"));
 callbacks[1].onStateChange({data:0});assert.equal(ended[b.id],true);assert.equal(videos[b.id],undefined);
});

test("API loading failure times out and allows retry without stale callback",()=>{
 const timers=[],scripts=[],results=[],trace=[];const ctx={window:{__streamNowLabTrace:(k,v)=>trace.push(k)},youtubeApiWaiters:[],youtubeApiLoading:false,setTimeout:f=>{timers.push(f);return timers.length},clearTimeout:()=>{},document:{createElement:()=>({}),head:{appendChild:s=>scripts.push(s)}}};
 vm.createContext(ctx);vm.runInContext(s.slice(s.indexOf("function youtubeTrace("),s.indexOf("function resetYoutubeFrame(")),ctx);
 ctx.loadOfficialYoutubeAPI(x=>results.push(x));ctx.loadOfficialYoutubeAPI(x=>results.push(x));assert.equal(scripts.length,1);timers[0]();assert.deepEqual(results,[false,false]);assert.ok(trace.includes("api_ready_timeout"));ctx.loadOfficialYoutubeAPI(x=>results.push(x));assert.equal(scripts.length,2);scripts[0].onerror();assert.equal(results.length,2);scripts[1].onerror();assert.deepEqual(results,[false,false,false]);
});
