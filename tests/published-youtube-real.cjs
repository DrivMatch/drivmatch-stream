const {chromium}=require("playwright"),fs=require("node:fs"),assert=require("node:assert/strict");
(async()=>{
 const b=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox","--autoplay-policy=no-user-gesture-required"]});
 const report={scope:"Real YouTube IFrame API in published Stream Now LAB; official documentation sample VOD, not a live certification",status:"FAIL",errors:[]};
 try{
  const page=await b.newPage();page.on("pageerror",e=>report.errors.push(e.message));
  await page.goto("https://sn-ui-fixture.streamnow-2o1.pages.dev/stream/tv/",{waitUntil:"domcontentloaded"});
  assert.ok(await page.locator("#lab-warning").isVisible());
  // Execute the exact delivered adapter, with only its UI dependencies wired to original DOM.
  // The official YT.Player, iframe, network and playback are NOT mocked.
  const result=await page.evaluate(async()=>{
   const source=await (await fetch("/stream/tv/tv.js")).text();
   const block=source.slice(source.indexOf("function loadOfficialYoutubeAPI("),source.indexOf("function attachOfficial("));
   const invoke=new Function(block+`
    var youtubeApiWaiters=[],youtubeApiLoading=false,youtubePlayer=null,youtubeAttempted={},youtubeActiveId="",youtubeApiEpoch=0,youtubeEnded={},youtubeVideos={};
    var officialFrame=document.getElementById("official-embed"),youtubeExpiryTimer;
    function D(id){return document.getElementById(id)}
    function T(el,t){if(el)el.textContent=t;}
    function visibleEl(el,on){if(el)el.hidden=!on;}
    function updateYouTubeRanking(){}
    function recoverYoutubeSignal(){return false;}
    D("player-empty").hidden=true;D("video").hidden=true;
    startYoutubeSignal({id:"M7lc1UVf-VE",expires:Date.now()+120000});
    return {sample:function(){return {ready:!!youtubePlayer&&typeof youtubePlayer.getCurrentTime==="function",time:youtubePlayer&&youtubePlayer.getCurrentTime?youtubePlayer.getCurrentTime():0,state:youtubePlayer&&youtubePlayer.getPlayerState?youtubePlayer.getPlayerState():null,label:D("play-status").textContent,ended:!!youtubeEnded["M7lc1UVf-VE"]};},seekEnd:function(){youtubePlayer.seekTo(Math.max(0,youtubePlayer.getDuration()-2),true);}};
   `);window.labYT=invoke();return true;
  });
  assert.equal(result,true);
  await page.waitForFunction(()=>{try{const s=window.labYT.sample();return s.ready&&s.state===1&&s.time>0;}catch(e){return false;}},{},{timeout:45000});
  report.before=await page.evaluate(()=>window.labYT.sample());
  await page.waitForTimeout(3500);
  report.after=await page.evaluate(()=>window.labYT.sample());
  assert.ok(report.after.time-report.before.time>=2,"real playback clock must advance");
  await page.evaluate(()=>window.labYT.seekEnd());
  await page.waitForFunction(()=>window.labYT.sample().ended,{},{timeout:30000});
  report.ended=await page.evaluate(()=>window.labYT.sample());report.status="PASS";
 }catch(e){report.error=String(e);process.exitCode=1;}finally{fs.writeFileSync("published-youtube-evidence.json",JSON.stringify(report,null,2));console.log(JSON.stringify(report));await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
