import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
const read=p=>readFileSync(new URL("../"+p,import.meta.url),"utf8");
test("TV landing screen exposes publisher-backed playable channel choices, not blank select-a-country",()=>{
 const js=read("site/tv.js");
 assert.match(js,/function drawOfficialHome\(\)/);
 assert.match(js,/Canais oficiais para assistir/);
 assert.match(js,/if\(country==="ALL"&&!globalSearchMode&&!youtubeMode\)drawOfficialHome\(\)/);
 assert.match(js,/on\(btn,"click",function\(\)\{play\(c\);\}\)/);
 assert.doesNotMatch(js,/youtube\.com\/embed\/live_stream\?channel=/);
 assert.match(js,/row\.editorial_status==="approved"/);
 assert.match(js,/youtube\.com\/embed\/"\+event\.id/);
 assert.match(js,/toggleFavorite\(c\)/);
});
test("channel directory contains official anchors and verified-source URL fallback",()=>{
 const data=JSON.parse(read("site/official-access.json"));
 for(const id of ["br-cazetv","br-getv","br-cnn-brasil-live","br-times-brasil-cnbc-live","us-bloomberg-tv-live","br-goat","br-xsports"]){
  const c=data.free.find(x=>x.id===id);
  assert.ok(c,"official source missing: "+id);
  assert.match(c.url,/^https:\/\//);
  assert.match(c.notes,/disponibilidade|live|incorporação|programação|Canal/i);
 }
 const withEmbeds=["br-cazetv","br-cnn-brasil-live","us-bloomberg-tv-live"];
 for(const id of withEmbeds){
  const c=data.free.find(x=>x.id===id);
  assert.equal(c.embed.provider,"youtube_live_channel");
  assert.match(c.embed.channelId,/^UC[A-Za-z0-9_-]{22}$/);
 }
});
test("favorites and personal storage are not erased during official-channel catalog update",()=>{
 const tv=read("site/tv.js"),api=read("cloudflare/independent-access.mjs");
 assert.match(api,/FAVORITES_DELETION_LOCKED/);
 assert.doesNotMatch(tv,/localStorage\.clear\(/);
 assert.doesNotMatch(tv,/localStorage\.removeItem\(STORE\)/);
 assert.match(tv,/accountRequest\("POST",\{operation:"add",key:k\}/);
});

test("Telemadrid preserves distinct official anchors without special live priority",()=>{
 const data=JSON.parse(read("site/official-access.json"));
 const live=data.free.find(x=>x.id==="es-telemadrid-int-youtube");
 const direct=data.free.find(x=>x.id==="es-telemadrid-direct");
 assert.equal(live.embed.channelId,"UCv2BcgqxHSrl2QQfIkjR5Eg");
 assert.equal(live.code,"ES");
 assert.equal(direct.code,"ES");
 assert.equal(direct.url,"https://www.telemadrid.es/emision-en-directo/");
 assert.equal(direct.embed,undefined);
 const js=read("site/tv.js");
 assert.match(js,/return youtubeRank\(b\)-youtubeRank\(a\)\|\|/);
 assert.doesNotMatch(js,/all\.unshift\(pinned\)/);
 assert.match(js,/if\(c\.pinnedReference\)return/);
});
test("failed GlobeNow widget cannot take precedence over native TV or verified YouTube",()=>{
 const js=read("site/tv.js");
 assert.match(js,/function telemadridWidget\(c\)\{\s*return false;\s*\}/);
 assert.match(js,/if\(!c\|\|c\.premium\|\|c\.urls&&c\.urls\.length\|\|!c\.embed\)return ""/);
 assert.match(js,/if\(c\.liveId&&!youtubeEvent\(e\.channelId,c\.liveId\)\)return ""/);
 assert.match(js,/event\.external\|\|Date\.now\(\)>=event\.expires/);
});
