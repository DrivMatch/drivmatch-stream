const {chromium}=require("playwright");
const assert=require("node:assert/strict");
const fs=require("node:fs");
(async()=>{
 const browser=await chromium.launch({channel:"chrome",headless:true,args:["--no-sandbox","--autoplay-policy=no-user-gesture-required"]});
 const report={scope:"published original UI, generated HLS fixture, no broadcaster rights or Samsung certification",status:"FAIL",errors:[]};
 try{
  const page=await browser.newPage({viewport:{width:1440,height:1000}});
  page.on("pageerror",e=>report.errors.push(e.message));
  const origin="https://sn-ui-fixture.streamnow-2o1.pages.dev";
  await page.goto(origin+"/stream/tv/",{waitUntil:"domcontentloaded"});
  await page.locator("button.country-btn[data-country=BR]").click({timeout:20000});
  await page.locator("#channel-items button").filter({hasText:"STREAM NOW TEST"}).first().click({timeout:20000});
  await page.waitForFunction(()=>{const v=document.getElementById("video");return v&&!v.hidden&&v.videoWidth>0&&v.getVideoPlaybackQuality().totalVideoFrames>0&&v.webkitAudioDecodedByteCount>0},{},{timeout:35000});
  const sample=()=>page.evaluate(()=>{const v=document.getElementById("video");return {time:v.currentTime,frames:v.getVideoPlaybackQuality().totalVideoFrames,audioBytes:v.webkitAudioDecodedByteCount,width:v.videoWidth,height:v.videoHeight,paused:v.paused,visible:!v.hidden};});
  report.before=await sample();
  await page.waitForTimeout(3500);
  report.after=await sample();
  assert.ok(report.after.time-report.before.time>=2.5,"continuous media time");
  assert.ok(report.after.frames-report.before.frames>=30,"decoded video frame growth");
  assert.ok(report.after.audioBytes>report.before.audioBytes,"decoded audio byte growth");
  assert.equal(report.after.visible,true);
  assert.equal(report.after.paused,false);
  assert.equal(await page.locator("#official-embed").isVisible(),false);
  report.status="PASS";
 }catch(e){report.error=String(e);process.exitCode=1;}finally{fs.writeFileSync("published-ui-av.json",JSON.stringify(report,null,2));console.log(JSON.stringify(report));await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1});
