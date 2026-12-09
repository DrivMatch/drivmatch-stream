const {chromium}=require("playwright"),fs=require("node:fs"),assert=require("node:assert/strict");
(async()=>{
 const b=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox","--autoplay-policy=no-user-gesture-required"]});
 const report={network:[],console:[],scope:"Real YouTube IFrame API in published Stream Now LAB; official documentation sample VOD, not a live certification",status:"FAIL",errors:[]};
 let page;
 try{
  page=await b.newPage({viewport:{width:1440,height:1000}});page.on("pageerror",e=>report.errors.push(e.message));
  page.on("console",m=>{if(["error","warning"].includes(m.type())&&report.console.length<40)report.console.push(m.text().slice(0,300));});
  const isYT=u=>/^(?:www\.youtube\.com|s\.ytimg\.com|[^.]+\.googlevideo\.com)$/.test(new URL(u).hostname);
  page.on("requestfailed",r=>{if(isYT(r.url())&&report.network.length<80)report.network.push({host:new URL(r.url()).hostname,path:new URL(r.url()).pathname,error:r.failure()?.errorText});});
  page.on("response",r=>{if(isYT(r.url())&&report.network.length<80)report.network.push({host:new URL(r.url()).hostname,path:new URL(r.url()).pathname,status:r.status()});});
  
  await page.goto("https://sn-ui-fixture.streamnow-2o1.pages.dev/stream/tv/",{waitUntil:"domcontentloaded"});
  assert.ok(await page.locator("#lab-warning").isVisible());
  // Execute the exact delivered adapter, with only its UI dependencies wired to original DOM.
  // The official YT.Player, iframe, network and playback are NOT mocked.
  await page.addScriptTag({url:"/lab-youtube-adapter.js"});
  await page.waitForFunction(()=>!!window.labYT,{},{timeout:10000});
  // Stop on authoritative API failure; do not misclassify an unavailable video as an app defect.
  await page.waitForFunction(()=>{try{const s=window.labYT.sample();return (s.ready&&s.state===1&&s.time>0)||s.trace.some(e=>["player_error","api_script_error","api_ready_timeout","constructor_error","autoplay_blocked"].includes(e.kind));}catch(e){return false;}},{},{timeout:45000});
  const initial=await page.evaluate(()=>window.labYT.sample());
  report.initial=initial;
  const terminal=initial.trace.find(e=>["player_error","api_script_error","api_ready_timeout","constructor_error","autoplay_blocked"].includes(e.kind));
  if(terminal)throw Error("YouTube event: "+terminal.kind+" "+JSON.stringify(terminal.value));
  report.before=await page.evaluate(()=>window.labYT.sample());
  await page.waitForTimeout(3500);
  report.after=await page.evaluate(()=>window.labYT.sample());
  assert.ok(report.after.time-report.before.time>=2,"real playback clock must advance");
  await page.evaluate(()=>window.labYT.seekEnd());
  await page.waitForFunction(()=>window.labYT.sample().ended,{},{timeout:30000});
  report.ended=await page.evaluate(()=>window.labYT.sample());report.status="PASS";
 }catch(e){report.error=String(e);if(page)try{report.last=await page.evaluate(()=>window.labYT?window.labYT.sample():null);const frame=page.frames().find(x=>x.url().includes("youtube.com/embed/"));if(frame){report.embedText=(await frame.locator("body").innerText({timeout:3000})).slice(0,500);}}catch(err){report.sampleError=String(err);}process.exitCode=1;}finally{fs.writeFileSync("published-youtube-evidence.json",JSON.stringify(report,null,2));console.log(JSON.stringify(report));await b.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
