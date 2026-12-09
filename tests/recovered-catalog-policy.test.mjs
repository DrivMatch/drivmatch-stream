import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {currentCatalogHealth,filterVerifiedFailedStreams} from "../cloudflare/catalog-health.mjs";
import {serveCatalog} from "../cloudflare/stream-proxy.mjs";
import pages from "../cloudflare/streamnow-pages.mjs";
const url="https://publisher.example/live.m3u8";
const raw='#EXTM3U\n#EXTINF:-1 tvg-country="ES",Telemadrid HD (1080p)\n'+url+'\n';
const report={schema:1,status:"COMPLETE_HLS",tested:1,hidden_urls:[url],finished_utc:"2026-11-26T13:32:14Z"};
test("old audit expires across original sources, recent audit remains effective",()=>{
 const now=Date.parse("2026-12-09T04:00:00Z");
 assert.equal(filterVerifiedFailedStreams(raw,currentCatalogHealth(report,now)),raw);
 assert.doesNotMatch(filterVerifiedFailedStreams(raw,currentCatalogHealth({...report,finished_utc:"2026-12-09T03:00:00Z"},now)),/Telemadrid HD/);
});
test("authenticated production country and search paths return recovered native signal from ORIGINAL source despite obsolete audit",async()=>{
 const saved=globalThis.fetch;
 globalThis.fetch=async()=>new Response(raw);
 const env={ASSETS:{fetch:async r=>{const path=new URL(r.url).pathname;
 if(path==="/channel-health.json")return Response.json({...report,finished_utc:new Date(Date.now()-48*3600000).toISOString()});
 if(path==="/daily-autopilot.m3u8")return new Response(raw);
 return new Response("#EXTM3U");}},STREAM_ACCOUNTS:{fetch:async()=>Response.json({allowed:true,user_id:"test-only"})}};
 try{for(const path of ["/stream/catalog?list=lista-2&country=ES","/stream/search?q=telemad"]){
 const r=await pages.fetch(new Request("https://streamnow-2o1.pages.dev"+path),env);
 assert.equal(r.status,200);assert.match(await r.text(),/Telemadrid HD/);
 }}finally{globalThis.fetch=saved;}
});
test("no synthetic Telemadrid YouTube pin",()=>{const ui=fs.readFileSync(new URL("../site/tv.js",import.meta.url),"utf8");assert.ok(!ui.includes("all.unshift(pinned)"));assert.match(ui,/function telemadridWidget\(c\)\{\s*return false;/);});
