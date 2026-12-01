const source = "https://raw.githubusercontent.com/DrivMatch/drivmatch-stream/main/data/";
const files = {
  "/stream/youtube-hourly.json": "youtube-hourly-report.json",
  "/stream/youtube-report.json": "youtube-live-report.json"
};

const contents = "https://api.github.com/repos/DrivMatch/drivmatch-stream/contents/data/youtube-hourly-report.json";

async function reportTime(response) {
  if (!response?.ok) return NaN;
  try {
    const data = await response.clone().json();
    return data.schema === 1 && Array.isArray(data.api_eligible_curated_lives) ? Date.parse(data.run_utc) : NaN;
  } catch {
    return NaN;
  }
}

export async function serveYouTubeReport(request, {assets} = {}) {
  const url = new URL(request.url);
  if (!Object.hasOwn(files, url.pathname)) return null;
  if (request.method !== "GET" && request.method !== "HEAD")
    return new Response(null, {status:405, headers:{Allow:"GET, HEAD"}});

  const hourly = url.pathname === "/stream/youtube-hourly.json";
  const local = assets && !hourly;
  // Bound the upstream cache key to one shared URL per minute. GitHub's raw
  // branch URL can otherwise cache an older snapshot longer than our own TTL.
  const upstreamURL = source + files[url.pathname] + (hourly ? "?minute=" + Math.floor(Date.now()/60000) : "");
  try {
    let reportSource=local?"pages-asset":"github-raw";
    let upstream = local
      ? await assets.fetch(new Request(new URL("/" + files[url.pathname], url.origin), {method:request.method}))
      : await fetch(upstreamURL, {
          method:request.method,
          headers:hourly ? {"Cache-Control":"no-cache"} : {},
          signal:AbortSignal.timeout(5000),
          cf:{cacheEverything:true,cacheTtlByStatus:{"200":60,"404":30,"500-599":0}}
        }).catch(()=>null);
    if(hourly&&request.method==="GET"){
      const primaryTime=await reportTime(upstream);
      if(!Number.isFinite(primaryTime)||Date.now()-primaryTime>=20*60000){
        // One alternate lookup per shared five-minute cache key, only when
        // the normal GitHub edge is stale or unavailable.
        const alternate=await fetch(contents+"?ref=main&slot="+Math.floor(Date.now()/300000),{
          headers:{Accept:"application/vnd.github.raw+json"},
          signal:AbortSignal.timeout(3500),
          cf:{cacheEverything:true,cacheTtlByStatus:{"200":300,"400-499":60,"500-599":10}}
        }).catch(()=>null);
        const alternateTime=await reportTime(alternate);
        if(Number.isFinite(alternateTime)&&(!Number.isFinite(primaryTime)||alternateTime>primaryTime)){
          upstream=alternate;
          reportSource="github-contents";
        }
      }
    }
    if (!upstream?.ok)
      return new Response(null, {status:upstream?.status === 404 ? 404 : 502, headers:{"Cache-Control":"no-store"}});
    return new Response(request.method === "HEAD" ? null : upstream.body, {headers:{
      "Content-Type":"application/json",
      "X-Content-Type-Options":"nosniff",
      "X-StreamNow-YouTube-Guide":"live-events-v22",
      "X-StreamNow-YouTube-Source":reportSource,
      "Cache-Control":local ? "no-cache" : "public, max-age=60"
    }});
  } catch {
    return new Response(null, {status:502, headers:{"Cache-Control":"no-store"}});
  }
}
