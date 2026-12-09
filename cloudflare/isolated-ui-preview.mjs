// Isolated UI fixture. Never uses production service bindings or user data.
const json=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{"Content-Type":"application/json","Cache-Control":"no-store"}});
const assets={"/stream/tv/":"tv.html","/stream/tv/tv.js":"tv.js","/stream/tv/country-live-policy.js":"country-live-policy.js","/stream/tv/tv.css":"tv.css","/stream/favorites-safety.js":"favorites-safety.js","/stream/streamnow-i18n.js":"streamnow-i18n.js","/stream/graphite.css":"streamnow-graphite.css","/stream/brand.webp":"streamnow-brand.webp","/stream/icon.webp":"streamnow-icon.webp"};
export default {async fetch(request,env){
 const u=new URL(request.url),p=u.pathname;
 if(!["GET","HEAD"].includes(request.method))return json({error:"READ_ONLY_FIXTURE"},405);
 if(p==="/health")return json({status:"ok",scope:"isolated-ui-fixture",realAccounts:false});
 if(p==="/"||p==="/stream/"||p==="/stream/tv")return Response.redirect(new URL("/stream/tv/",u),302);
 if(p==="/stream/session")return json({allowed:true,user_id:"isolated-fixture-only"});
 if(p==="/stream/favorites")return json({favorites:[]});
 if(p==="/stream/listas/sources.json")return json({sources:[{id:"lista-2",title:"Fixture only"}]});
 if(p==="/stream/official-access.json")return json({free:[{"id":"ba-rtrs-plus-official","name":"RTRS PLUS","code":"BA","genre":"other","lang":"sr","url":"https://plus.rtrs.tv/","access":"Site oficial externo","notes":"Internet broadcast subject to publisher rights restrictions; no HLS embedding approved."},{"id":"bb-cbc-tv8-official","name":"CBC TV8","code":"BB","genre":"other","lang":"en","url":"https://www.cbc.bb/tv8-guide/","access":"Programação oficial externa","notes":"Official schedule only; continuous online live stream not confirmed."},{"id":"ae-ajman-tv-official","name":"Ajman TV","code":"AE","genre":"other","lang":"ar","url":"https://www.ajmantv.com/","access":"Site oficial externo","notes":"Official publisher site; direct HLS intermittently decoded in browser, no binding or live guarantee."}],paid:[]});
 if(p==="/stream/youtube-report.json"||p==="/stream/youtube-hourly.json")return json({schema:1,api_eligible_curated_lives:[]});
 if(p==="/stream/countries")return json({countries:[{code:"BR",count:2},{code:"BA",name:"Bósnia e Herzegovina",count:1},{code:"BB",name:"Barbados",count:1},{code:"AE",name:"Emirados Árabes Unidos",count:1}]});
 if(p==="/stream/catalog"&&!["BR","ALL",null].includes(u.searchParams.get("country")))return new Response("#EXTM3U\n");
 if(p==="/stream/catalog"||p==="/stream/search")return new Response('#EXTM3U\n#EXTINF:-1 tvg-id="fixture-test" tvg-country="BR" group-title="General",STREAM NOW TEST - synthetic AV (not live)\n'+u.origin+'/fixture-media/index.m3u8\n#EXTINF:-1 tvg-id="fixture-test" tvg-country="BR" group-title="General",STREAM NOW TEST - synthetic AV (not live)\n'+u.origin+'/fixture-media/backup.m3u8\n#EXTINF:-1 tvg-id="fixture-test-b" tvg-country="BR" group-title="General",STREAM NOW TEST B - synthetic AV (not live)\n'+u.origin+'/fixture-media/backup.m3u8\n',{headers:{"Content-Type":"text/plain","Cache-Control":"no-store"}});
 if(/^\/fixture-media\/(?:(?:index|backup)\.m3u8|segment[0-9]+\.ts)$/.test(p))return env.ASSETS.fetch(request);
 if(Object.hasOwn(assets,p)){const r=await env.ASSETS.fetch(new Request(new URL("/"+assets[p],u),{method:request.method}));const h=new Headers(r.headers);h.set("Cache-Control","no-store");h.set("X-Robots-Tag","noindex, nofollow");h.set("Content-Security-Policy","default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; worker-src blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; media-src 'self' blob:; frame-src 'none'; frame-ancestors 'none'");return new Response(r.body,{status:r.status,headers:h});}
 return json({error:"NOT_FOUND"},404);
}};
