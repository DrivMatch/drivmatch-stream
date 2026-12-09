const {test}=require("node:test"),assert=require("node:assert/strict"),fs=require("node:fs"),vm=require("node:vm");
const source=fs.readFileSync("site/tv.js","utf8");
function extract(name,next){return source.slice(source.indexOf("function "+name+"("),source.indexOf("function "+next+"("));}
test("YouTube alternative strictly same verified broadcaster and fresh",()=>{
 const ctx={};vm.createContext(ctx);vm.runInContext(extract("nextYoutubeSignal","recoverYoutubeSignal"),ctx);
 const e=(id,channelId,rank,extra={})=>({id,channelId,rank,expires:100,verifiedSource:true,...extra});
 const events={a:e("a","UC1",1),b:e("b","UC1",2),c:e("c","UC2",20),d:e("d","UC1",30,{external:true}),f:e("f","UC1",40,{expires:10})};
 assert.equal(ctx.nextYoutubeSignal(events,"UC1",{b:true},50).id,"a");
 assert.equal(ctx.nextYoutubeSignal(events,"UC1",{a:true,b:true},50),null);
});
test("HLS failover keeps selection and ignores duplicate or stale callback",()=>{
 let scheduled=[],starts=[];
 const ctx={selected:{id:"a",urls:["one","two"]},video:{hidden:false},playbackConfirmed:true,autoplayBlocked:false,failoverPending:false,activeSignalIndex:0,playbackToken:1,playbackTimers:[],switchToVerifiedYoutube:()=>false,setTimeout:f=>{scheduled.push(f);return 1},clearPlaybackWatch:()=>{},startPlaybackWatch:(c,i)=>starts.push([c.id,i]),T:()=>{},D:()=>({}),visibleEl:()=>{}};
 vm.createContext(ctx);vm.runInContext(extract("recoverActiveSignal","startPlaybackWatch"),ctx);
 ctx.recoverActiveSignal();ctx.recoverActiveSignal();assert.equal(scheduled.length,1);scheduled[0]();assert.deepEqual(starts,[["a",1]]);
 ctx.failoverPending=false;ctx.recoverActiveSignal();ctx.playbackToken++;scheduled[1]();assert.equal(starts.length,1);
});

test("cross-mode identity requires exact reviewed URLs and country",()=>{
 const ctx={};vm.createContext(ctx);vm.runInContext(extract("hasVerifiedCrossModeBinding","verifiedCrossModeEvent"),ctx);
 const c={code:"BR",urls:["https://publisher.example/live.m3u8"],embed:{channelId:"UC1"},identityBinding:{level:"PUBLISHER_CONFIRMED",activation:"APPROVED",reviewed:true,country:"BR",youtubeChannelId:"UC1",evidence:"publisher reference",urls:["https://publisher.example/live.m3u8"]}};
 assert.equal(ctx.hasVerifiedCrossModeBinding(c),true);
 assert.equal(ctx.hasVerifiedCrossModeBinding({...c,urls:["https://other.example/live.m3u8"]}),false);
 assert.equal(ctx.hasVerifiedCrossModeBinding({...c,identityBinding:{...c.identityBinding,reviewed:false}}),false);
 assert.equal(ctx.hasVerifiedCrossModeBinding({...c,code:"ES"}),false);
});

test("real catalog candidates remain disabled even if accidentally passed as bindings",()=>{
 const ctx={};vm.createContext(ctx);vm.runInContext(extract("hasVerifiedCrossModeBinding","verifiedCrossModeEvent"),ctx);
 const d=JSON.parse(fs.readFileSync("site/official-access.json","utf8"));
 const candidates=d.free.filter(x=>x.identityCandidate);
 assert.equal(candidates.length,5);
 for(const x of candidates){const b=x.identityCandidate;assert.equal(b.activation,"BLOCKED");assert.equal(b.reviewed,false);assert.equal(b.country,x.code);assert.equal(b.youtubeChannelId,x.embed.channelId);assert.equal(ctx.hasVerifiedCrossModeBinding({code:x.code,embed:x.embed,urls:b.urls,identityBinding:{...b,reviewed:true}}),false);}
});

test("integrated cross-mode transition preserves selected channel and prevents a second transition",()=>{
 const c={id:"one",code:"US",urls:["https://publisher.example/live.m3u8"],embed:{channelId:"UC1"},identityBinding:{level:"PUBLISHER_CONFIRMED",activation:"APPROVED",reviewed:true,country:"US",youtubeChannelId:"UC1",evidence:"fixture",urls:["https://publisher.example/live.m3u8"]}};
 const e={id:"live",channelId:"UC1",verifiedSource:true,expires:Date.now()+60000,rank:1};
 const calls=[],elements={},video={pause(){},removeAttribute(){},load(){}};
 const ctx={selected:c,crossModeUsed:false,youtubeVideos:{live:e},video,D:id=>elements[id]||(elements[id]={}),visibleEl:(el,on)=>{el.hidden=!on},clearPlaybackWatch:()=>calls.push("clear-hls"),clearOfficialFrame:()=>calls.push("clear-youtube"),startYoutubeSignal:x=>calls.push(x.id),startPlaybackWatch:(x,i)=>calls.push(x.id+":"+i)};
 vm.createContext(ctx);
 vm.runInContext(extract("hasVerifiedCrossModeBinding","recoverActiveSignal"),ctx);
 vm.runInContext(extract("nextYoutubeSignal","recoverYoutubeSignal"),ctx);
 assert.equal(ctx.switchToVerifiedYoutube(c),true);
 assert.equal(ctx.selected,c);
 assert.equal(ctx.switchToVerifiedHls(c),false);
 ctx.crossModeUsed=false;
 assert.equal(ctx.switchToVerifiedHls(c),true);
 assert.equal(ctx.selected,c);
 assert.equal(ctx.switchToVerifiedYoutube(c),false);
 assert.deepEqual(calls,["clear-hls","clear-youtube","live","clear-youtube","clear-hls","one:0"]);
});
