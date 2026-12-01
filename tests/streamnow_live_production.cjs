// Manual opt-in probe. Use a dedicated approved member's authenticated browser state.
// The file path is provided out of band and must be outside the checkout.
const assert=require("node:assert/strict");
const {chromium}=require("playwright");
const site="https://streamnow-2o1.pages.dev";

async function main() {
  const storageState=process.env.STREAMNOW_QA_STORAGE_STATE;
  if(!storageState) throw new Error("A dedicated QA member's authenticated browser state is needed.");
  const browser=await chromium.launch({args:["--autoplay-policy=no-user-gesture-required"]});
  try {
    const context=await browser.newContext({storageState});
    const session=await context.request.get(site+"/stream/session");
    assert.equal(session.status(),200,"The dedicated QA member session must be accepted.");
    assert.equal((await session.json()).allowed,true);
    const response=await context.request.get(site+"/stream/youtube-hourly.json");
    assert.equal(response.status(),200);
    assert.equal(response.headers()["x-streamnow-youtube-source"],"cloudflare-revalidation");
    const feed=await response.json();
    const ids=[...new Set(feed.api_eligible_curated_lives.filter(row=>Date.parse(row.expires_at)>Date.now()).map(row=>row.videoId))];
    const page=await context.newPage();
    await page.goto(site+"/stream/tv/?guide=youtube");
    const played=[];
    for(const id of ids) {
      if(played.length===5) break;
      const candidate=page.locator(`.channel-btn[data-channel-id="youtube-video:${id}"]`);
      if(!await candidate.count()) continue;
      try {
        await candidate.click({timeout:5000});
        const frame=page.frames().find(f=>f.url().startsWith("https://www.youtube.com/embed/"+id+"?")) ??
          await page.waitForEvent("framenavigated",{predicate:f=>f.url().startsWith("https://www.youtube.com/embed/"+id+"?"),timeout:10000});
        const video=frame.locator("video").first();
        await video.waitFor({timeout:20000});
        const start=await video.evaluate(v=>v.currentTime);
        await frame.waitForFunction(t=>{
          const v=document.querySelector("video");
          return v && !v.paused && !v.ended && v.currentTime>=t+2 &&
            v.videoWidth>0 && !document.querySelector(".ad-showing");
        },start,{timeout:35000});
        await page.waitForTimeout(1500);
        assert(await video.evaluate(v=>!v.paused&&!v.ended&&v.currentTime>=start+3));
        played.push(id);
        console.log(JSON.stringify({id,verifiedAt:new Date().toISOString(),videoAdvanced:true}));
      } catch {
        console.log(JSON.stringify({id,videoAdvanced:false}));
      }
    }
    assert.equal(played.length,5,"Five different live streams must actually render and advance.");
  } finally {await browser.close();}
}

main().catch(error=>{console.error(error.message);process.exitCode=1;});
