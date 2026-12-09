import {serveCatalog} from "./stream-proxy.mjs";
// Isolated UI fixture. Never uses production service bindings or user data.
const json=(data,status=200)=>new Response(JSON.stringify(data),{status,headers:{"Content-Type":"application/json","Cache-Control":"no-store"}});
const assets={"/lab-youtube-adapter.js":"lab-youtube-adapter.js","/stream/tv/":"tv.html","/stream/tv/tv.js":"tv.js","/stream/tv/country-live-policy.js":"country-live-policy.js","/stream/tv/tv.css":"tv.css","/stream/favorites-safety.js":"favorites-safety.js","/stream/streamnow-i18n.js":"streamnow-i18n.js","/stream/graphite.css":"streamnow-graphite.css","/stream/brand.webp":"streamnow-brand.webp","/stream/icon.webp":"streamnow-icon.webp"};
export default {async fetch(request,env){
 const u=new URL(request.url),p=u.pathname;
 if(!["GET","HEAD"].includes(request.method))return json({error:"READ_ONLY_FIXTURE"},405);
 if(p==="/health")return json({status:"ok",scope:"isolated-ui-fixture",realAccounts:false,catalog:"review-only"});
 if(p==="/"||p==="/stream/"||p==="/stream/tv")return Response.redirect(new URL("/stream/tv/",u),302);
 if(p==="/stream/session")return json({allowed:true,user_id:"isolated-fixture-only"});
 if(p==="/stream/favorites")return json({favorites:[]});
 if(p==="/stream/listas/sources.json")return json({sources:[{id:"lista-2",title:"LAB — catálogo em revisão"}]});
 if(p==="/stream/official-access.json"){
  const r=await env.ASSETS.fetch(new Request(new URL("/official-access.json",u)));return r.ok?json(await r.json()):json({error:"OFFICIAL_CATALOG_UNAVAILABLE"},503);
 }
 if(p==="/stream/youtube-report.json"||p==="/stream/youtube-hourly.json"){
  const file=p.includes("hourly")?"youtube-hourly-report.json":"youtube-live-report.json";
  // Fixed public GitHub report, read only: no credentials or arbitrary URL proxy.
  try{const r=await fetch("https://raw.githubusercontent.com/DrivMatch/drivmatch-stream/main/data/"+file,{headers:{Accept:"application/json"},redirect:"error",signal:AbortSignal.timeout(6000)});
   if(r.ok){const d=await r.json();if(d.schema===1&&Array.isArray(d.api_eligible_curated_lives))return json(d);}
  }catch{}
  const backup=await env.ASSETS.fetch(new Request(new URL("/"+file,u)));
  return backup.ok?json(await backup.json()):json({error:"YOUTUBE_REPORT_UNAVAILABLE"},503);
 }
 if(p==="/stream/countries"||p==="/stream/catalog"||p==="/stream/search"){
  const response=await env.ASSETS.fetch(new Request(new URL("/lab-catalog.json",u)));
  if(!response.ok)return json({error:"LAB_CATALOG_UNAVAILABLE"},503);
  const data=await response.json();
  const code=(u.searchParams.get("country")||"ALL").toUpperCase(),q=(u.searchParams.get("q")||"").toLowerCase();
  const rows=data.rows.filter(r=>(code==="ALL"||r.country===code)&&(!q||r.name.toLowerCase().includes(q)));
  // Reuse the original catalog machine with its existing public-source rules.
  // No production account binding; only a local playlist asset and public feeds.
  let base=null;
  try{const requestUrl=new URL(u);requestUrl.searchParams.set("list","lista-2");base=await serveCatalog(new Request(requestUrl,{method:"GET"}),{ASSETS:env.ASSETS},true);}catch{}
  if(p==="/stream/countries"){
   const countries=new Map(data.countries.map(c=>[c.code,c]));
   if(base&&base.ok){const original=await base.json();for(const c of original.countries||[])countries.set(c.code,{...countries.get(c.code),...c});}
   return json({countries:[...countries.values()],originalLoaded:!!(base&&base.ok)});
  }
  const original=base&&base.ok?await base.text():"#EXTM3U";
  const lines=original.split(/\r?\n/),seen=new Set();let info="";
  for(const line of lines){if(line.startsWith("#EXTINF:")){info=line;continue;}if(!info||!line||line.startsWith("#"))continue;
   const m=/(?:dm-country|tvg-country)="([^"]+)"/.exec(info);seen.add((m?m[1]:code)+"|"+line);info="";
  }
  let added=0;
  for(const r of rows){const key=r.country+"|"+r.url;if(!seen.has(key)){seen.add(key);lines.push(r.extinf,r.url);added++;}}
  return new Response(lines.join("\n")+"\n",{headers:{"Content-Type":"text/plain; charset=utf-8","Cache-Control":"no-store","X-Lab-Added-Signals":String(added),"X-Lab-Original-Loaded":String(!!(base&&base.ok))}});

 }
 if(p==="/lab-fixture/catalog"&&!["BR","ALL",null].includes(u.searchParams.get("country")))return new Response("#EXTM3U\n");
 if(p==="/lab-fixture/catalog"||p==="/lab-fixture/search")return new Response('#EXTM3U\n#EXTINF:-1 tvg-id="fixture-test" tvg-country="BR" group-title="General",STREAM NOW TEST - synthetic AV (not live)\n'+u.origin+'/fixture-media/index.m3u8\n#EXTINF:-1 tvg-id="fixture-test" tvg-country="BR" group-title="General",STREAM NOW TEST - synthetic AV (not live)\n'+u.origin+'/fixture-media/backup.m3u8\n#EXTINF:-1 tvg-id="fixture-test-b" tvg-country="BR" group-title="General",STREAM NOW TEST B - synthetic AV (not live)\n'+u.origin+'/fixture-media/backup.m3u8\n',{headers:{"Content-Type":"text/plain","Cache-Control":"no-store"}});
 if(/^\/fixture-media\/(?:(?:index|backup)\.m3u8|segment[0-9]+\.ts)$/.test(p))return env.ASSETS.fetch(request);
 if(Object.hasOwn(assets,p)){const r=await env.ASSETS.fetch(new Request(new URL("/"+assets[p],u),{method:request.method}));const h=new Headers(r.headers);h.set("Cache-Control","no-store");h.set("X-Robots-Tag","noindex, nofollow");h.set("Content-Security-Policy","default-src 'self'; script-src 'self' https://cdn.jsdelivr.net https://www.youtube.com https://s.ytimg.com; worker-src blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' https:; media-src 'self' https: blob:; frame-src https://www.youtube.com https://www.youtube-nocookie.com; frame-ancestors 'none'");if(p==="/stream/tv/"&&request.method==="GET"&&r.ok){const html=(await r.text()).replace("<title>Stream Now | TV Samsung</title>","<title>STREAM NOW LAB — TESTES</title>").replace('<header class="topbar">','<header class="topbar"><strong id="lab-warning" style="background:#ffcf40;color:#111;padding:6px 10px;font-size:14px;flex-shrink:0">LAB — AMBIENTE DE TESTES · SEM CONTAS REAIS</strong>');h.delete("Content-Length");return new Response(html,{status:200,headers:h});}return new Response(r.body,{status:r.status,headers:h});}
 return json({error:"NOT_FOUND"},404);
}};
