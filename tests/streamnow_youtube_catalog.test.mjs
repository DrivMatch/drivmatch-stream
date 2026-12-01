import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {DatabaseSync} from "node:sqlite";
import {test} from "node:test";
import {readCatalog, updateCatalog} from "../cloudflare/youtube-catalog.mjs";

const now=Date.parse("2026-12-01T12:00:00Z");
const minute=60000;
const migration=readFileSync(new URL("../migrations/0010_youtube_catalog.sql",import.meta.url),"utf8");
const row={videoId:"abcdefghij0",channelId:"UC7QZIf0dta-XPXsp9Hv4dTw",title:"Approved broadcast",editorial_status:"approved"};
const seed={schema:1,run_utc:new Date(now-minute).toISOString(),
  editorial:{policy_version:3,parliamentary_rule_revision:3},
  sports_discovery:{policy_revision:3},api_eligible_curated_lives:[row]};
const live={id:row.videoId,snippet:{channelId:row.channelId,title:row.title,liveBroadcastContent:"live"},
  status:{privacyStatus:"public",embeddable:true},liveStreamingDetails:{actualStartTime:seed.run_utc}};

function fixture() {
  const db=new DatabaseSync(":memory:");
  db.exec(migration);
  return {db,env:{STREAMNOW_YOUTUBE_DATA_API_KEY:"fixture-key",STREAM_USERS_DB:{
    prepare(sql) {
      return {bind(...values) {
        const stmt=db.prepare(sql);
        return {first:async()=>stmt.get(...values),run:async()=>({meta:stmt.run(...values)})};
      },first:async()=>db.prepare(sql).get()};
    }
  }}};
}
const loadSeed=async()=>Response.json(seed);
const noGitHub=async()=>new Response(null,{status:503});
const youtube=async(url,options)=>{
  assert.equal(url.origin,"https://www.googleapis.com");
  assert.equal(url.searchParams.has("key"),false);
  assert.equal(options.headers["X-Goog-Api-Key"],"fixture-key");
  return Response.json({items:[live]});
};

test("D1 lease deduplicates calls and Cloudflare renews after a six-hour GitHub outage",async()=>{
  const {env}=fixture();
  let calls=0;
  const transport=(...args)=>{calls++;return youtube(...args);};
  const results=await Promise.all([updateCatalog(env,now,loadSeed,transport),updateCatalog(env,now,loadSeed,transport)]);
  assert.deepEqual(results.sort(),["cooldown","verified"]);
  assert.equal(calls,1);
  for(const minutes of [30,60,180,360]) {
    const time=now+minutes*minute;
    assert.equal(await updateCatalog(env,time,noGitHub,transport),"verified");
    const report=await readCatalog(env);
    assert.equal(report.coverage.confirmed_lives,1);
    assert.equal(Date.parse(report.api_eligible_curated_lives[0].expires_at),time+20*minute);
  }
  assert.equal(calls,5);
});

test("meter never refunds failed calls, preserves last-known-good and rejects exhausted budget",async()=>{
  const {env,db}=fixture();
  await updateCatalog(env,now,loadSeed,youtube);
  const old=await readCatalog(env);
  assert.equal(await updateCatalog(env,now+10*minute,noGitHub,async()=>new Response(null,{status:503})),"degraded");
  assert.deepEqual(await readCatalog(env),old);
  assert.equal(db.prepare("SELECT units FROM stream_youtube_catalog").get().units,2);
  db.exec("UPDATE stream_youtube_catalog SET units=500");
  assert.equal(await updateCatalog(env,now+20*minute,noGitHub,()=>assert.fail("quota exceeded")),"cooldown");
  assert.equal(await updateCatalog(env,now+24*60*minute,noGitHub,youtube),"verified");
  assert.equal((await readCatalog(env)).revalidation.used,1);
});

test("removes ended feeds, keeps geographic restrictions and does not re-add an ended ID", async()=>{
  const {env}=fixture();
  const geographicallyBlocked={...live,contentDetails:{regionRestriction:{blocked:["BR"]}}};
  assert.equal(await updateCatalog(env,now,loadSeed,async()=>Response.json({items:[geographicallyBlocked]})),"verified");
  assert.equal((await readCatalog(env)).confirmed_external_lives.length,1);
  const ended={...live,liveStreamingDetails:{...live.liveStreamingDetails,actualEndTime:new Date(now+minute).toISOString()}};
  assert.equal(await updateCatalog(env,now+10*minute,loadSeed,async()=>Response.json({items:[ended]})),"verified");
  assert.equal((await readCatalog(env)).coverage.confirmed_lives,0);
  assert.equal(await updateCatalog(env,now+20*minute,loadSeed,()=>assert.fail("ended video requested")),"unavailable");
});
