import {serveYouTubeReport} from "./youtube-reports.mjs";

export const hourlyPath = "/stream/youtube-hourly.json";
export const refreshPath = "/stream/youtube-refresh";
const policy = 3;
const minute = 60000;
const budget = 500;
const maxBatches = 3;
const lists = ["api_eligible_curated_lives", "confirmed_external_lives", "discovered_live_links"];
const pacific = new Intl.DateTimeFormat("en-CA", {timeZone:"America/Los_Angeles",year:"numeric",month:"2-digit",day:"2-digit"});

function approvedRows(report) {
  if (report?.schema !== 1 || report.editorial?.policy_version !== policy ||
      report.editorial?.parliamentary_rule_revision !== policy || report.sports_discovery?.policy_revision !== policy) return [];
  const excluded = new Set(report.ended_video_ids ?? []);
  const rows = new Map();
  for (const list of lists) {
    for (const row of [...(report[list] ?? []), ...(report.last_known_good?.[list] ?? [])]) {
      if (row.editorial_status === "approved" && /^[\w-]{11}$/.test(row.videoId) &&
          /^UC[\w-]{22}$/.test(row.channelId) && !excluded.has(row.videoId) &&
          !Object.hasOwn(report.editorial.held_video_ids ?? {},row.videoId) && !rows.has(row.videoId)) {
        rows.set(row.videoId,row);
      }
    }
  }
  return [...rows.values()];
}

export function revalidatedReport(seed, rows, videos, timestamp, units, day, ledger) {
  const byId = new Map(videos.map(video => [video.id,video]));
  const report = {...seed, ended_video_ids:[], run_utc:new Date(timestamp).toISOString(),
    last_known_good:undefined, errors:[], revalidation:{source:"cloudflare",used:units,limit:budget,day}};
  for (const list of lists) report[list] = [];
  for (const row of rows) {
    const video = byId.get(row.videoId);
    const details = video?.liveStreamingDetails;
    if (details?.actualEndTime) report.ended_video_ids.push(row.videoId);
    const start = Date.parse(details?.actualStartTime);
    if (video?.snippet?.channelId !== row.channelId || video.snippet.title !== row.title ||
        video.snippet.liveBroadcastContent !== "live" || !(start <= timestamp) || details.actualEndTime ||
        video.status?.privacyStatus !== "public" || ["deleted","failed","rejected"].includes(video.status.uploadStatus)) continue;
    const regions = video.contentDetails?.regionRestriction ?? {};
    const canEmbed = row.embed_status !== "EXTERNAL_ONLY" && video.status.embeddable === true &&
      !(regions.allowed && !regions.allowed.includes("BR")) && !regions.blocked?.includes("BR");
    const list = canEmbed ? lists[0] : lists[1];
    report[list].push({...row,started_utc:details.actualStartTime,live_api_checked_at:report.run_utc,
      expires_at:new Date(timestamp+20*minute).toISOString(),region_restrictions:regions,
      embed_status:canEmbed?"API_ELIGIBLE_NOT_PHYSICAL_DEVICE_VERIFIED":"EXTERNAL_ONLY"});
  }
  const embeds=report[lists[0]].length, links=report[lists[1]].length;
  report.coverage={...seed.coverage,confirmed_lives:embeds+links,eligible_embeds:embeds,available_links:links};
  report.player_share={...seed.player_share,confirmed_lives:embeds+links,eligible_embeds:embeds,available_links:links};
  report.health={state:"verified",last_verified_at:report.run_utc,verified_video_details:videos.length};
  report.ended_video_ids=[...new Set([...(ledger?.ended_video_ids ?? []),...report.ended_video_ids])].slice(-500);
  return report;
}

export async function readCatalog(env) {
  if (!env.STREAMNOW_YOUTUBE_DATA_API_KEY) return null;
  try {
    const row=await env.STREAM_USERS_DB.prepare("SELECT report FROM stream_youtube_catalog WHERE id=1").first();
    return row?.report ? JSON.parse(row.report) : null;
  } catch { return null; }
}

export async function updateCatalog(env, timestamp=Date.now(), loadSeed=serveYouTubeReport, transport=fetch) {
  if (!env.STREAMNOW_YOUTUBE_DATA_API_KEY) return "unavailable";
  const db=env.STREAM_USERS_DB;
  const day=pacific.format(timestamp);
  const lease=crypto.randomUUID();
  const acquired=await db.prepare(`UPDATE stream_youtube_catalog SET
    units=CASE WHEN pacific_day=? THEN units ELSE 0 END, pacific_day=?, retry_after=?, lease=?
    WHERE id=1 AND retry_after<=? AND (pacific_day<>? OR units<=?)`)
    .bind(day,day,timestamp+9*minute,lease,timestamp,day,budget-maxBatches).run();
  if (acquired.meta.changes!==1) return "cooldown";
  try {
    const previous=await readCatalog(env);
    const upstream=await loadSeed(new Request("https://streamnow-2o1.pages.dev"+hourlyPath)).catch(()=>null);
    const seed=upstream?.ok ? await upstream.json() : null;
    const knownEnded=new Set(previous?.ended_video_ids ?? []);
    const candidates=approvedRows(seed).filter(row=>!knownEnded.has(row.videoId));
    const seen=new Set(candidates.map(row=>row.videoId));
    for (const row of approvedRows(previous)) {
      if (!seen.has(row.videoId) && !Object.hasOwn(seed?.editorial?.held_video_ids ?? {},row.videoId) &&
          !(seed?.ended_video_ids ?? []).includes(row.videoId)) candidates.push(row);
    }
    const rows=candidates.slice(0,50*maxBatches);
    if (!rows.length) return "unavailable";
    const units=Math.ceil(rows.length/50);
    const debit=await db.prepare("UPDATE stream_youtube_catalog SET units=units+? WHERE id=1 AND lease=? AND units+?<=? RETURNING units")
      .bind(units,lease,units,budget).first();
    if (!debit) return "cooldown";
    const videos=await Promise.all(Array.from({length:units},async (_,index)=>{
      const url=new URL("https://www.googleapis.com/youtube/v3/videos");
      url.search=new URLSearchParams({part:"snippet,status,contentDetails,liveStreamingDetails",id:rows.slice(index*50,index*50+50).map(row=>row.videoId).join(",")});
      const response=await transport(url,{headers:{"X-Goog-Api-Key":env.STREAMNOW_YOUTUBE_DATA_API_KEY},signal:AbortSignal.timeout(5000)});
      if (!response.ok) throw new Error("YouTube verification unavailable");
      const result=await response.json();
      if (!Array.isArray(result.items)) throw new Error("Invalid YouTube response");
      return result.items;
    }));
    const baseline=approvedRows(seed).length ? seed : previous;
    const report=revalidatedReport(baseline,rows,videos.flat(),timestamp,debit.units,day,{
      ended_video_ids:[...(previous?.ended_video_ids ?? []),...(seed?.ended_video_ids ?? [])]
    });
    await db.prepare("UPDATE stream_youtube_catalog SET report=? WHERE id=1 AND lease=?")
      .bind(JSON.stringify(report),lease).run();
    return "verified";
  } catch {
    return "degraded";
  }
}

export async function serveOperationalCatalog(request,env) {
  const operational=await readCatalog(env);
  if (operational && Date.now()-Date.parse(operational.run_utc)<20*minute) return catalogResponse(request,operational);
  const fallback=await serveYouTubeReport(request);
  let original;
  if (fallback?.ok && request.method==="GET") {
    try {original=await fallback.clone().json();} catch {}
  }
  const originalTime=Date.parse(original?.health?.last_verified_at ?? original?.run_utc);
  if (!operational || originalTime>Date.parse(operational.run_utc)) return fallback;
  return catalogResponse(request,operational);
}

function catalogResponse(request,operational) {
  return new Response(request.method==="HEAD"?null:JSON.stringify(operational),{headers:{
    "Content-Type":"application/json",
    "Cache-Control":"no-store",
    "X-Content-Type-Options":"nosniff",
    "X-StreamNow-YouTube-Guide":"live-events-v22",
    "X-StreamNow-YouTube-Source":"cloudflare-revalidation"
  }});
}
