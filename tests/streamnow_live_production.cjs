// Opt-in production probe. Inject only an approved, dedicated QA viewer's credentials.
const {chromium, request}=require("playwright");
const {performance}=require("node:perf_hooks");
const {setTimeout:sleep}=require("node:timers/promises");

const site="https://streamnow-2o1.pages.dev";
const catalogPath="/stream/youtube-hourly.json";
const sessionPath="/stream/session";
const minute=60000;
const cooldown=9*minute;
const expiry=20*minute;
const videoId=/^[A-Za-z0-9_-]{11}$/;

function check(condition) {
  if(!condition) throw new Error("QA assertion failed");
}

async function verifiedSession(api,email) {
  const response=await api.get(site+sessionPath,{maxRedirects:0});
  check(response.status()===200);
  const session=await response.json();
  check(session.allowed===true && session.role==="viewer" &&
    typeof session.user_id==="string" && session.user_id.length>0 && session.email===email);
  return session.user_id;
}

async function snapshot(response) {
  check(response.status()===200 && response.headers()["x-streamnow-youtube-source"]==="cloudflare-revalidation");
  const body=await response.json();
  const time=Date.parse(body.run_utc);
  const meter=body.revalidation;
  check(body.schema===1 && body.health?.state==="verified" && Date.parse(body.health.last_verified_at)===time &&
    time<=Date.now()+5000 && Date.now()-time<expiry && meter?.source==="cloudflare" &&
    Number.isInteger(meter.used) && Number.isInteger(meter.limit) && meter.used>0 && meter.used<=meter.limit &&
    /^\d{4}-\d{2}-\d{2}$/.test(meter.day) && Array.isArray(body.api_eligible_curated_lives));
  return {time,day:meter.day,used:meter.used,limit:meter.limit,rows:body.api_eligible_curated_lives};
}

function evidence(sample) {
  return {runUtc:new Date(sample.time).toISOString(),quotaUsed:sample.used,quotaLimit:sample.limit};
}

function oneDebit(before,after) {
  const units=before.day===after.day?after.used-before.used:after.used;
  return after.time>before.time && before.limit===after.limit && units>=1 && units<=3;
}

function scheduled(sample) {
  // The deployed trigger targets UTC minutes 03, 08, …, 58. Allow one minute of delivery delay.
  const minuteOfHour=new Date(sample.time).getUTCMinutes();
  return minuteOfHour%5===3 || minuteOfHour%5===4;
}

async function pauseUntil(deadline,action) {
  while(performance.now()<deadline) {
    const result=await action();
    if(result) return result;
    await sleep(15000);
  }
  throw new Error("QA observation window expired");
}

async function observeCron(api,rounds) {
  const read=async()=>snapshot(await api.get(site+catalogPath,{timeout:10000,maxRedirects:0}));
  let previous=await pauseUntil(performance.now()+expiry,()=>read().catch(()=>null));
  await pauseUntil(performance.now()+28*minute,async()=>{
    const current=await read().catch(()=>null);
    if(!current || current.time===previous.time) return null;
    const follows=oneDebit(previous,current) && current.time-previous.time>=cooldown &&
      current.time-previous.time<=12*minute;
    previous=current;
    if(!scheduled(current) || !follows) rounds.length=0;
    else rounds.push(evidence(current));
    return rounds.length===2?true:null;
  });
}

async function openGuide(context) {
  const page=await context.newPage();
  await page.goto(site+"/stream/tv/",{timeout:25000,waitUntil:"domcontentloaded"});
  const reports=Promise.all([catalogPath,"/stream/youtube-report.json"].map(path=>
    page.waitForResponse(res=>res.url()===site+path && res.request().method()==="GET",{timeout:18000})));
  await Promise.all([reports,page.locator("#guide-youtube").click({timeout:15000})]);
  await page.waitForFunction(()=>document.querySelectorAll("#channel-items .channel-btn").length>0,null,{timeout:15000});
  await page.locator('#guide-youtube[aria-pressed="true"]').waitFor({timeout:10000});
  return page;
}

async function refreshGuide(context) {
  const page=await openGuide(context);
  try {
    const freshResponse=page.waitForResponse(res=>res.url().startsWith(site+catalogPath+"?refresh=") &&
      res.request().method()==="GET",{timeout:18000});
    await Promise.all([freshResponse,page.locator("#refresh").click({timeout:10000})]);
    const fresh=await snapshot(await freshResponse);
    // Advance only the browser's wall clock to exercise its expired-catalog branch.
    // The Worker, its cooldown, quota, API calls and report stay on real time.
    await page.clock.setFixedTime(new Date(fresh.time+expiry+5000));
    const baseline=await pauseUntil(performance.now()+14*minute,async()=>{
      const current=await snapshot(await context.request.get(site+catalogPath,{timeout:10000})).catch(()=>null);
      if(!current) return null;
      const age=Date.now()-current.time;
      return age>=cooldown+5000 && age<cooldown+50000?current:null;
    });
    await page.clock.setFixedTime(new Date(baseline.time+expiry+5000));
    const requested=page.waitForResponse(res=>res.url()===site+"/stream/youtube-refresh" &&
      res.request().method()==="POST",{timeout:20000});
    await Promise.all([requested,page.locator("#refresh").click({timeout:10000})]);
    const refreshed=await snapshot(await requested);
    check(oneDebit(baseline,refreshed));
    const published=await snapshot(await context.request.get(site+catalogPath,{timeout:10000}));
    check(published.time===refreshed.time && published.used===refreshed.used);
    if(refreshed.rows.length) {
      await page.locator("#channel-items .channel-btn:not([aria-disabled=true])").first().waitFor({timeout:12000});
    }
    return {fresh:evidence(fresh),before:evidence(baseline),after:evidence(refreshed),
      browserExpirySimulated:true};
  } finally {await page.close();}
}

async function playFive(context,played) {
  const page=await openGuide(context);
  const feed=await snapshot(await context.request.get(site+catalogPath,{timeout:10000}));
  const ids=[...new Set(feed.rows.filter(row=>videoId.test(row.videoId) &&
    Date.parse(row.expires_at)>Date.now()).map(row=>row.videoId))];
  await page.locator("#channel-items .channel-btn").first().waitFor({timeout:12000});
  for(const id of ids.slice(0,15)) {
    if(played.length===5) break;
    const candidate=page.locator(`.channel-btn[data-channel-id="youtube-video:${id}"]`);
    if(!await candidate.count()) continue;
    try {
      await candidate.click({timeout:5000});
      const matches=frame=>frame.url().startsWith("https://www.youtube.com/embed/"+id+"?");
      const frame=page.frames().find(matches) ??
        await page.waitForEvent("framenavigated",{predicate:matches,timeout:10000});
      await frame.waitForFunction(()=>{
        const video=document.querySelector("video");
        return video && !video.paused && !video.ended && video.readyState>=2 &&
          video.videoWidth>0 && !document.querySelector(".ad-showing");
      },null,{timeout:25000});
      const video=frame.locator("video").first();
      const start=await video.evaluate(element=>element.currentTime);
      const wallStart=performance.now();
      await sleep(3500);
      const end=await video.evaluate(element=>{
        if(element.paused || element.ended || element.videoWidth===0 || document.querySelector(".ad-showing")) return null;
        return element.currentTime;
      });
      check(end!==null && end-start>=3 && end-start<=(performance.now()-wallStart)/1000+2);
      played.push({videoId:id,verifiedAtUtc:new Date().toISOString(),secondsAdvanced:Number((end-start).toFixed(2))});
    } catch {
      // A provider may reject a particular video. Only successful, distinct IDs count.
    }
  }
  check(played.length===5);
}

async function revoke(context,email,userId) {
  const before=await context.storageState();
  const replay=await request.newContext({storageState:before,timeout:10000});
  try {
    let originalAccepted=false;
    try {originalAccepted=await verifiedSession(replay,email)===userId;} catch {}
    const logout=await context.request.post(site+"/stream/logout",{headers:{Origin:site},maxRedirects:0,timeout:10000});
    check(logout.status()===303);
    const [signedOut,oldSession]=await Promise.all([context.request,replay].map(api=>
      api.get(site+sessionPath,{maxRedirects:0,timeout:10000})));
    check(originalAccepted && signedOut.status()===401 && oldSession.status()===401);
  } finally {await replay.dispose();}
}

async function main() {
  const report={status:"failed",viewerVerified:false,cron:[],guideOpened:false,refresh:null,
    playback:[],sessionRevoked:false,failedChecks:[]};
  const email=process.env.STREAMNOW_QA_EMAIL?.trim().toLowerCase();
  const password=process.env.STREAMNOW_QA_PASSWORD;
  const storageState=process.env.STREAMNOW_QA_STORAGE_STATE;
  let browser,context,userId,stage="qa-configuration";
  try {
    check(email && Boolean(password)!==Boolean(storageState));
    stage="browser";
    browser=await chromium.launch();
    context=await browser.newContext({storageState,locale:"pt-BR"});
    stage="qa-session";
    if(password) {
      const login=await context.newPage();
      await login.goto(site+"/stream/login",{timeout:25000,waitUntil:"domcontentloaded"});
      await login.locator('input[name="email"]').fill(email);
      await login.locator('input[name="password"]').fill(password);
      const submitted=login.waitForResponse(res=>res.url()===site+"/stream/login" &&
        res.request().method()==="POST",{timeout:20000});
      await Promise.all([submitted,login.locator("form").getByRole("button",{name:"Entrar",exact:true}).click()]);
      check((await submitted).status()===303);
      await login.close();
    }
    userId=await verifiedSession(context.request,email);
    report.viewerVerified=true;
    for(const [name,run] of [
      ["youtube-guide",async()=>{const page=await openGuide(context);report.guideOpened=true;await page.close();}],
      ["automatic-revalidation",()=>observeCron(context.request,report.cron)],
      ["refresh-button",async()=>{report.refresh=await refreshGuide(context);}],
      ["real-playback",()=>playFive(context,report.playback)]
    ]) {
      try {await run();} catch {report.failedChecks.push(name);}
    }
  } catch {report.failedChecks.push(stage);}
  finally {
    if(userId) {
      try {await revoke(context,email,userId);report.sessionRevoked=true;}
      catch {report.failedChecks.push("logout-and-old-session-replay");}
    }
    if(browser) {
      try {await browser.close();} catch {report.failedChecks.push("browser-cleanup");}
    }
    if(!report.failedChecks.length && report.viewerVerified && report.guideOpened &&
      report.cron.length===2 && report.refresh && report.playback.length===5 && report.sessionRevoked) report.status="passed";
    console.log(JSON.stringify(report));
    if(report.status!=="passed") process.exitCode=1;
  }
}

async function publicCheck() {
  const report={status:"failed",mode:"public",cron:[],failedChecks:[]};
  let api;
  try {
    api=await request.newContext({timeout:10000});
    await observeCron(api,report.cron);
    report.status="passed";
  } catch {report.failedChecks.push("automatic-revalidation");}
  finally {
    if(api) await api.dispose().catch(()=>{report.status="failed";report.failedChecks.push("request-cleanup");});
    console.log(JSON.stringify(report));
    if(report.status!=="passed") process.exitCode=1;
  }
}

if(process.argv.includes("--public")) publicCheck();
else main();
