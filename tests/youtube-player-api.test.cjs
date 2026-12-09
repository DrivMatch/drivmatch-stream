const {test}=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const s=fs.readFileSync("site/tv.js","utf8");
test("YT.Player lifecycle rejects stale callbacks and handles ended and autoplay",()=>{
 const callbacks=[],labels=[],ended={},videos={},frame={hidden:false},now=Date.now();
 const ctx={window:{location:{origin:"https://example.test"},YT:{Player:function(el,opts){callbacks.push(opts.events);}}},youtubePlayer:null,youtubeAttempted:{},youtubeActiveId:"",youtubeApiEpoch:0,youtubeEnded:ended,youtubeVideos:videos,officialFrame:frame,resetYoutubeFrame:()=>{},visibleEl:(el,on)=>{el.hidden=!on},D:()=>({}),T:(el,v)=>labels.push(v),updateYouTubeRanking:()=>{},recoverYoutubeSignal:()=>false};
 vm.createContext(ctx);
 vm.runInContext(s.slice(s.indexOf("function loadOfficialYoutubeAPI("),s.indexOf("function resetYoutubeFrame("))+s.slice(s.indexOf("function startYoutubeSignal("),s.indexOf("function clearOfficialFrame(")),ctx);
 const a={id:"abcdefghijk",expires:now+60000},b={id:"lmnopqrstuv",expires:now+60000};
 videos[a.id]=a;videos[b.id]=b;ctx.startYoutubeSignal(a);ctx.startYoutubeSignal(b);
 callbacks[0].onStateChange({data:0});assert.equal(ended[a.id],undefined);
 callbacks[1].onAutoplayBlocked();assert.match(labels.at(-1),/Pressione Play/);
 callbacks[1].onStateChange({data:1});assert.ok(labels.includes("● Reproduzindo"));
 callbacks[1].onStateChange({data:0});assert.equal(ended[b.id],true);assert.equal(videos[b.id],undefined);
});
