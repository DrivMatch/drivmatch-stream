const source = "https://raw.githubusercontent.com/DrivMatch/drivmatch-stream/main/data/";
const files = {
  "/stream/youtube-hourly.json": "youtube-hourly-report.json",
  "/stream/youtube-report.json": "youtube-live-report.json"
};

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
    const upstream = local
      ? await assets.fetch(new Request(new URL("/" + files[url.pathname], url.origin), {method:request.method}))
      : await fetch(upstreamURL, {
          method:request.method,
          headers:hourly ? {"Cache-Control":"no-cache"} : {},
          signal:AbortSignal.timeout(5000),
          cf:{cacheEverything:true,cacheTtlByStatus:{"200":60,"404":30,"500-599":0}}
        });
    if (!upstream.ok)
      return new Response(null, {status:upstream.status === 404 ? 404 : 502, headers:{"Cache-Control":"no-store"}});
    return new Response(request.method === "HEAD" ? null : upstream.body, {headers:{
      "Content-Type":"application/json",
      "X-Content-Type-Options":"nosniff",
      "X-StreamNow-YouTube-Guide":"live-events-v21",
      "Cache-Control":local ? "no-cache" : "public, max-age=60"
    }});
  } catch {
    return new Response(null, {status:502, headers:{"Cache-Control":"no-store"}});
  }
}
