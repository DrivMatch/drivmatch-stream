#!/usr/bin/env python3
"""Stream Now YouTube LIVE discovery (official YouTube Data API only).

Research records are NOT evidence of broadcast rights or embed permission.
Publisher-page links are checked for identity. No stream extraction, conversion or HLS proxying.
No data belonging to users, favorites or watch history is read or written.
"""
from __future__ import annotations
import argparse
from collections import Counter
import datetime as dt
import json
import os
import re
import time
import tempfile
from zoneinfo import ZoneInfo
from pathlib import Path
import urllib.error
import urllib.parse
import urllib.request

try:
    from . import publisher_qualification as publishers
    from . import youtube_live_editorial as editorial
    from . import youtube_live_sports as sports
    from .global_channel_discovery import official_publisher_sites
except ImportError:
    import publisher_qualification as publishers
    import youtube_live_editorial as editorial
    import youtube_live_sports as sports
    from global_channel_discovery import official_publisher_sites

ROOT=Path(__file__).resolve().parents[1]
STATE=ROOT/"data/youtube-live-research.json"
REPORT=ROOT/"data/youtube-live-report.json"
API="https://www.googleapis.com/youtube/v3/"
MAX_SEARCHES=2
GE_TV_CHANNEL_ID = "UCgCKagVhzGnZcuP9bSMgMCg"
LIVE_TTL = dt.timedelta(hours=2)
# Terms are opportunities for discovery, NOT claims these brands are broadcasting.
# Include sports whose rights vary by country, event and period.
QUERIES=[
 ("news","BR","CNN Brasil ao vivo oficial"),
 ("news","US","CNN live official"),
 ("news","US","CNN International live official"),
 ("news","ES","CNN en Español en vivo oficial"),
 ("news","TR","CNN Türk canlı yayın"),
 ("business","US","Bloomberg Television live official"),
 ("business","BR","Bloomberg TV Brasil ao vivo oficial"),
 ("business","OTHER","Bloomberg live Europe Asia official"),
 ("news","BR","Times Brasil CNBC ao vivo oficial"),
 ("sports","BR","CazéTV ao vivo"),
 ("sports","BR","ge tv Globo Esporte ao vivo"),
 ("sports","BR","Canal GOAT ao vivo futebol"),
 ("sports","BR","CBF TV ao vivo futebol"),
 ("sports","OTHER","live official volleyball FIVB"),
 ("sports","OTHER","live official tennis ATP WTA"),
 ("sports","OTHER","live official basketball NBA FIBA"),
 ("sports","US","NFL live official"),
 ("sports","OTHER","live official football soccer federation"),
 ("sports","OTHER","live official motorsport Formula 1"),
 ("sports","OTHER","live official athletics World Athletics"),
 ("sports","OTHER","live official gymnastics FIG"),
 ("sports","OTHER","live official NASCAR racing"),
 ("sports","OTHER","live official cycling UCI"),
 ("sports","OTHER","live official swimming World Aquatics"),
 ("sports","OTHER","live official baseball MLB"),
 ("sports","OTHER","live official hockey IIHF NHL"),
 ("sports","OTHER","live official rugby World Rugby"),
 ("sports","OTHER","live official handball IHF"),
 ("news","GB","Sky News live official"),
 ("news","FR","France 24 direct officiel"),
 ("news","DE","DW News live official"),
 ("news","QA","Al Jazeera English live official"),
 ("news","JP","NHK World live official"),
 ("news","BR","Record News ao vivo oficial"),
 ("news","BR","SBT News ao vivo oficial"),
 ("news","BR","Band Jornalismo ao vivo oficial"),
 ("news","BR","noticias jornal ao vivo Brasil oficial"),
 ("sports","BR","clubes brasileiros canal oficial live futebol"),
 ("sports","BR","Flamengo TV ao vivo oficial"),
 ("sports","BR","Palmeiras TV ao vivo oficial"),
 ("sports","BR","Corinthians TV ao vivo oficial"),
 ("sports","BR","Santos TV ao vivo oficial"),
 ("sports","BR","São Paulo FC TV ao vivo oficial"),
 ("sports","BR","Grêmio TV ao vivo oficial"),
 ("sports","BR","Internacional TV ao vivo oficial"),
 ("sports","BR","Atlético Mineiro TV ao vivo oficial"),
 ("sports","BR","Cruzeiro TV ao vivo oficial"),
 ("sports","BR","Fluminense TV ao vivo oficial"),
 ("sports","BR","Botafogo TV ao vivo oficial"),
 ("sports","BR","Vasco TV ao vivo oficial"),
 ("sports","OTHER","official extreme sports live stream"),
 ("sports","OTHER","official rally motorsport live WRC"),
 ("sports","OTHER","official snooker live tournament"),
 ("sports","OTHER","official bowling live tournament"),
 ("sports","OTHER","official equestrian polo live match"),
 ("sports","OTHER","official horse racing turf live"),
 ("sports","GB","official horse racing UK live"),
 ("sports","BR","corrida de cavalo turf hipismo ao vivo oficial"),
 ("sports","OTHER","official equestrian sports live FEI"),
 ("sports","OTHER","official surfing skateboarding BMX live"),
 ("sports","OTHER","official mountain bike motocross live"),
 ("sports","OTHER","official live sports news international"),
 ("sports","OTHER","official football clubs live channels Europe"),
 ("sports","OTHER","official football clubs live channels South America"),
 ("sports","OTHER","official football clubs live Asia Africa"),
 ("sports","GB","official Premier League football club TV live"),
 ("sports","ES","clubes de fútbol canal oficial en vivo"),
 ("sports","DE","fußball vereine live offizieller kanal"),
 ("sports","IT","calcio club canale ufficiale diretta"),
 ("news","OTHER","CNN official regional channels live news worldwide"),
 ("business","OTHER","Bloomberg official regional channels live television"),
 ("news","OTHER","official news live intermittent broadcasts"),
]
REGIONAL_QUERIES = (
    ("news","MX","noticias canal oficial en vivo"),
    ("sports","AR","deportes en vivo federación oficial"),
    ("education","CA","public broadcaster education live"),
    ("news","FR","journal en direct chaîne officielle"),
    ("music","DE","musik live öffentlich rechtlich"),
    ("news","UA","новини наживо офіційний канал"),
    ("culture","EG","ثقافة بث مباشر قناة رسمية"),
    ("news","KE","habari mubashara kituo rasmi"),
    ("news","IN","समाचार लाइव आधिकारिक चैनल"),
    ("culture","JP","文化 ライブ 公式 チャンネル"),
    ("sports","ID","siaran langsung olahraga resmi"),
    ("education","AU","official live education science"),
    ("news","NZ","public broadcaster live news"),
)
# Never replace real canonical identity with unreviewed names merely because
# search terms, logos or titles contain a famous brand.
def official_ids():
    try:
        directory=json.loads((ROOT/"site/official-access.json").read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return {}
    result={}
    for entry in directory.get("free",[]):
        embed=entry.get("embed") or {}
        ident=embed.get("channelId")
        if embed.get("provider") in ("youtube_live_channel", "youtube_verified_video") and isinstance(ident,str) and len(ident)==24 and ident.startswith("UC"):
            result[ident]={"name":entry["name"],"code":entry.get("code","OTHER"),
                           "genre":entry.get("genre","other"),"url":entry["url"],"id":entry["id"],
                           "language":entry.get("lang"),
                           "live_video_candidates":entry.get("liveVideoCandidates",[])}
    # Independently reviewed identities do not automatically enter the user's
    # public TV guide. This separate registry only authorizes API examination.
    try:
        registry=json.loads((ROOT/"data/youtube-official-channel-registry.json").read_text(encoding="utf-8"))
        for channel in registry.get("channels",[]):
            ident=channel.get("channelId")
            if isinstance(ident,str) and len(ident)==24 and ident.startswith("UC"):
                result[ident]={k:channel[k] for k in ("name","code","genre","url","id")}
                if channel.get("sportModality"):
                    result[ident]["sport_modality"]=channel["sportModality"]
    except (OSError,ValueError,KeyError,TypeError):
        pass
    return result

def api_json(endpoint,params,fetch=None):
    key=os.environ.get("STREAMNOW_YOUTUBE_DATA_API_KEY","")
    if not key: raise RuntimeError("youtube-api-key-not-configured")
    q=urllib.parse.urlencode({**params,"key":key})
    url=API+endpoint+"?"+q
    if fetch: return fetch(endpoint,params)
    req=urllib.request.Request(url,headers={"User-Agent":"StreamNow-Official-Live-Research/1.0"})
    with urllib.request.urlopen(req,timeout=15) as response:
        return json.loads(response.read(1024*1024))

def selected_queries(now):
    # Continuous monitoring handles general discovery. Rotate the daily
    # themed searches so the combined schedule stays under the API quota.
    offset = (now.date().toordinal() * MAX_SEARCHES) % len(QUERIES)
    return [QUERIES[(offset+i)%len(QUERIES)] for i in range(MAX_SEARCHES)]


HOURLY_STATE = ROOT / "data/youtube-hourly-research.json"
HOURLY_REPORT = ROOT / "data/youtube-hourly-report.json"


def hourly_market_codes():
    catalog = (ROOT / "cloudflare/catalog-countries.mjs").read_text(encoding="utf-8")
    match = re.search(r'catalogCountries = "([a-z ]+)"', catalog)
    if not match:
        raise ValueError("Could not read the Stream Now country catalog")
    return ["GB" if code == "uk" else code.upper() for code in match[1].split()]


def recent_uploads(ids, fetch):
    if not ids:
        return [], 0, []
    channels=list(ids)
    candidates, responded, errors, listings = [], 0, [], []
    for offset in range(0,len(channels),50):
        batch=channels[offset:offset+50]
        try:
            result=api_json("channels",{"part":"contentDetails","id":",".join(batch)},fetch)
            listings.extend(result.get("items",[]))
        except Exception as exc: errors.append(api_failure("watchlist",exc))
    for item in listings:
        channel = item.get("id")
        playlist = item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
        if channel not in ids or not playlist:
            continue
        try:
            uploads = api_json("playlistItems", {"part":"snippet,contentDetails",
                               "playlistId":playlist,"maxResults":8}, fetch)
            responded += 1
            for upload in uploads.get("items", []):
                video = upload.get("contentDetails", {}).get("videoId", "")
                if re.fullmatch(r"[A-Za-z0-9_-]{11}",video):
                    snippet = upload.get("snippet", {})
                    candidates.append((channel, video, snippet.get("title",""), ids[channel]["name"]))
        except Exception as exc:
            errors.append(api_failure("uploads",exc))
    return candidates, responded, errors


def error_reason(exc):
    if isinstance(exc, urllib.error.HTTPError):
        if not hasattr(exc,"youtube_reason"):
            try:
                exc.youtube_reason=json.loads(exc.read(16384))["error"]["errors"][0]["reason"]
            except (KeyError,IndexError,ValueError,TypeError):
                exc.youtube_reason=None
        if exc.youtube_reason in ("quotaExceeded","dailyLimitExceeded","keyInvalid","accessNotConfigured",
                                    "rateLimitExceeded","invalidPageToken","forbidden"):
            return exc.youtube_reason
        return f"HTTP_{exc.code}"
    return type(exc).__name__


def api_failure(stage, exc):
    return f"{stage}:{error_reason(exc)}"


def atomic_json(path, value):
    fd, name=tempfile.mkstemp(prefix=path.name+".",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as stream:
            json.dump(value,stream,indent=2,ensure_ascii=False)
            stream.write("\n")
        os.replace(name,path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


CATALOG_LISTS=("api_eligible_curated_lives","confirmed_external_lives","discovered_live_links")


def retain_verified_rows(report, prior, decided, degraded, now):
    """Reuse only undecided rows. Their original verification and expiry stay intact."""
    if not degraded:
        return
    seen={row["videoId"] for key in CATALOG_LISTS for row in report.get(key,[])} | decided
    known_good={}
    for key in CATALOG_LISTS:
        for row in prior.get(key,[])+prior.get("last_known_good",{}).get(key,[]):
            if row.get("editorial_status")=="approved" and row.get("videoId") not in seen:
                seen.add(row["videoId"])
                if row.get("expires_at","")>now.isoformat():
                    report.setdefault(key,[]).append(row)
                else:
                    known_good.setdefault(key,[]).append(row)
    if known_good:
        report["last_known_good"]=known_good


def search_pages(params, fetch, budget, saved, *, continue_search):
    """Yield each page and leave the next page in the same query's cursor."""
    seen = set()
    deadline = time.monotonic() + 45
    token = saved if continue_search and saved else None
    while budget["remaining"] and time.monotonic() < deadline:
        budget["remaining"] -= 1
        budget["used"] += 1
        page = api_json("search", {**params, **({"pageToken":token} if token else {})}, fetch)
        next_token = page.get("nextPageToken")
        if isinstance(next_token, str) and next_token and next_token != token and next_token not in seen:
            seen.add(next_token)
            yield page, next_token
            token = next_token
        else:
            yield page, None
            break


def playback_policy(item):
    status=item.get("status") or {}
    restrictions=(item.get("contentDetails") or {}).get("regionRestriction") or {}
    territorial=(isinstance(restrictions.get("allowed"),list) and "BR" not in restrictions["allowed"]) or (isinstance(restrictions.get("blocked"),list) and "BR" in restrictions["blocked"])
    embed=status.get("embeddable")
    if embed is False or territorial:
        return "youtube_restriction"
    if embed is True:
        return "publisher_review_only"
    return "unknown"


def temporary_embed_policy(item):
    status=item.get("status") or {}
    details=item.get("contentDetails") or {}
    ratings=details.get("contentRating") or {}
    if playback_policy(item)=="youtube_restriction":
        return "platform_or_territorial_restriction"
    if ratings.get("ytRating")=="ytAgeRestricted" or status.get("madeForKids") is True:
        return "audience_restriction"
    if status.get("privacyStatus")!="public" or status.get("embeddable") is not True:
        return "permission_not_confirmed"
    return "public_youtube_embed"


def research_watchlist(now, profiles, qualifications, sites, ids):
    fresh = (now.date()-dt.timedelta(days=6)).isoformat()
    available = sorted(channel for channel, proof in qualifications.items()
                       if channel not in ids and channel in profiles
                       and profiles[channel].get("checked_at","")[:10]>=fresh
                       and any(match["checked_at"][:10]>=fresh and match["publisher_site"] in sites for match in proof))
    if not available:
        return {}
    offset = (int(now.timestamp())//600 * 4) % len(available)
    batch = (available[offset:] + available[:offset])[:4]
    return {channel:{"name":profiles[channel].get("name") or channel} for channel in batch}


def audit_external_sample(report, fetch):
    source={row["videoId"]:row["channelId"] for row in report.get("discovered_live_links",[])
            if re.fullmatch(r"[A-Za-z0-9_-]{11}",row.get("videoId",""))}
    totals=dict.fromkeys(("youtube_restriction","publisher_review_only","unknown","still_live"),0)
    keys=list(source)
    for pos in range(0,len(keys),50):
        batch=keys[pos:pos+50]
        result=api_json("videos",{"part":"snippet,status,liveStreamingDetails,contentDetails","id":",".join(batch)},fetch)
        items={row.get("id"):row for row in result.get("items",[])}
        for key in batch:
            item=items.get(key,{})
            snippet=item.get("snippet") or {}
            if snippet.get("channelId")!=source[key]:
                totals["unknown"]+=1
                continue
            totals[playback_policy(item)]+=1
            if snippet.get("liveBroadcastContent")=="live" and not (item.get("liveStreamingDetails") or {}).get("actualEndTime"):
                totals["still_live"]+=1
    return {"reference_run_utc":report.get("run_utc"),"sample_size":len(keys),**totals}


def outdated_institutional_hold(record):
    return (record.get("editorial_status") in editorial.INSTITUTIONAL_KEYWORD_REASONS and
            record.get("institutional_metadata_revision")!=editorial.INSTITUTIONAL_METADATA_REVISION)


def run(now=None,fetch=None,*,hourly=False,search_mode=None,audit_sample=None,reference_report=None):
    now=now or dt.datetime.now(dt.timezone.utc)
    if now.tzinfo is None: raise ValueError("timezone-aware datetime required")
    state, output = (HOURLY_STATE, HOURLY_REPORT) if hourly else (STATE, REPORT)
    ids=official_ids()
    existing={}
    data={}
    if state.exists():
        try:
            data=json.loads(state.read_text(encoding="utf-8"))
            if isinstance(data.get("candidates"),dict):existing=data["candidates"]
        except (ValueError,OSError):pass
    records=dict(existing)
    cursors=data.get("search_cursors",{}) if hourly else {}
    pacific_day=now.astimezone(ZoneInfo("America/Los_Angeles")).date().isoformat()
    meter=data.get("search_meter",{})
    used=int(meter.get("used",0)) if meter.get("day")==pacific_day else 0
    sport_used=int(meter.get("sports_used",0)) if meter.get("day")==pacific_day else 0
    try:
        sport_share=max(0,min(100,int(os.environ.get("STREAMNOW_YOUTUBE_SPORTS_SHARE") or "40")))
    except ValueError:
        sport_share=40
    sport_attempts=0
    sport_candidate_ids=set()
    sport_holds=set()
    sport_query=None
    calendar=[]
    quota=int(os.environ.get("STREAMNOW_YOUTUBE_SEARCH_DAILY_QUOTA") or "100")
    # Leave two scheduled and two recovery calls for the separate daily workflow.
    continuous_quota=max(0,quota-4)
    budget={"used":used,"remaining":max(0,continuous_quota-used)}
    watchlist_responded=0
    detail_batches=0
    ttl=dt.timedelta(minutes=20) if hourly else LIVE_TTL
    misc_meter=data.get("api_meter",{})
    misc_used=int(misc_meter.get("used",0)) if misc_meter.get("day")==pacific_day else 0
    api_counts={}
    transport=fetch
    allowance_misc=9450 if hourly else 50  # Reserve 500 read units for Cloudflare revalidation.
    breaker=data.get("api_breaker",{}) if hourly else {}
    open_circuit=breaker.get("until","")>now.isoformat()
    transient_streak=0
    def metered(endpoint,params):
        nonlocal misc_used, open_circuit, breaker, transient_streak
        if open_circuit:
            raise RuntimeError("youtube-circuit-open")
        for attempt in range(3 if endpoint!="search" else 1):
            if endpoint!="search":
                if misc_used>=allowance_misc:
                    raise RuntimeError("daily-read-quota-exhausted")
                misc_used+=1
            api_counts[endpoint]=api_counts.get(endpoint,0)+1
            try:
                payload=api_json(endpoint,params,transport)
                if not isinstance(payload,dict) or not isinstance(payload.get("items"),list):
                    raise ValueError("Invalid YouTube results")
                transient_streak=0
                return payload
            except Exception as exc:
                reason=error_reason(exc)
                if reason in {"quotaExceeded","dailyLimitExceeded","keyInvalid","accessNotConfigured","forbidden"}:
                    pacific=now.astimezone(ZoneInfo("America/Los_Angeles"))
                    reset=dt.datetime.combine(pacific.date()+dt.timedelta(days=1),dt.time(),
                                              tzinfo=pacific.tzinfo).astimezone(dt.timezone.utc)
                    until=reset if reason in {"quotaExceeded","dailyLimitExceeded"} else now+dt.timedelta(minutes=30)
                    breaker={"reason":reason,"until":until.isoformat()}
                    open_circuit=True
                    raise
                retryable=(isinstance(exc,TimeoutError) or reason=="rateLimitExceeded" or
                           isinstance(exc,urllib.error.URLError) and not isinstance(exc,urllib.error.HTTPError) or
                           isinstance(exc,urllib.error.HTTPError) and exc.code in (429,500,502,503,504))
                if endpoint!="search" and retryable and attempt<2:
                    time.sleep(2**attempt)
                    continue
                if retryable:
                    transient_streak+=1
                    if transient_streak>=2 or reason in ("rateLimitExceeded","HTTP_429"):
                        breaker={"reason":"transient","until":(now+dt.timedelta(minutes=5)).isoformat()}
                        open_circuit=True
                raise
    fetch=metered
    region_metadata=data.get("region_metadata",{}) if hourly else {}
    market_codes=set(hourly_market_codes()) if hourly else set()
    checks=0;errors=[];verified=[];scanned=[];ended=[]
    decisions={}
    decided=set()
    valid_video_details=0
    unique=[]
    try:
        prior_catalog=json.loads(output.read_text(encoding="utf-8"))
    except (ValueError,OSError):
        prior_catalog={}

    editor_counts={}
    cached_exclusions={}
    editorial_removed={}
    parliamentary_leads={}
    exclusion_languages={}
    qualifications={}
    publisher_pages=data.get("publisher_pages",{})
    scanned_publishers=[]
    directory=data.get("publisher_directory",{})
    entities=data.get("publisher_entities",{})
    attempts=data.get("publisher_profile_attempts",{})
    qualification_baseline=data.get("qualification_baseline")
    baseline_reference=data.get("qualification_baseline_reference")
    if hourly and (reference_report is not None or qualification_baseline is None):
        prior=reference_report
        if prior is None:
            try:
                prior=json.loads(output.read_text(encoding="utf-8"))
            except (OSError,ValueError):
                prior={}
        qualification_baseline=sorted({row["channelId"] for row in prior.get("discovered_live_links",[])
                                       if publishers.CHANNEL.fullmatch(row.get("channelId",""))})
        baseline_reference=prior.get("run_utc")
        if reference_report is not None:
            # Prioritize the restored cohort in the external indexes once.
            directory.pop("attempt_day",None)
            entities.pop("attempt_day",None)
    editorial_sites=official_publisher_sites() if hourly else {}
    sites=dict(editorial_sites)
    prior_pending=set(qualification_baseline or [])
    profile_checks=set()
    current_channels=set()
    proactive_checked=[]
    watch_ids=ids
    previous_qualifications=data.get("publisher_qualifications",{})
    if not os.environ.get("STREAMNOW_YOUTUBE_DATA_API_KEY"):
        errors.append("YOUTUBE_API_KEY_NOT_CONFIGURED")
    elif open_circuit:
        errors.append("YOUTUBE_API_CIRCUIT_OPEN:"+breaker.get("reason","unknown"))
    else:
        if hourly:
            utc = now.astimezone(dt.timezone.utc)
            hour = int(now.timestamp() // 3600)
            mode = search_mode
            if mode is None:
                mode = "channel" if utc.minute%20<10 else "global" if utc.minute<20 else "recheck"
            directory=publishers.directory_sites(now,directory,region_metadata,market_codes)
            entities=publishers.entity_sites(now,entities,prior_pending)
            sites=publishers.discovery_sites(directory.get("sites",{}),entities.get("sites",{}),editorial_sites)
            if mode!="recheck":
                watch_ids={**ids,**research_watchlist(now,region_metadata,previous_qualifications,sites,ids)}
            searches = []
            if mode=="release" or (mode=="global" and hour%2==0):
                searches = [("all","OTHER",None,None,None)]
            elif mode in ("global","region") or (mode == "channel" and not ids):
                markets = hourly_market_codes()
                market=markets[(hour//2)%len(markets)]
                languages={"BR":"pt","PT":"pt","MX":"es","ES":"es","AR":"es","CA":"fr","FR":"fr",
                           "DE":"de","UA":"uk","EG":"ar","IN":"en","PH":"en","JP":"ja","ID":"id","TR":"tr",
                           "VN":"vi","CN":"zh","KR":"ko","RU":"ru","BD":"en","KE":"sw"}
                searches = [("all",market,None,languages.get(market),None)]
            elif mode == "channel":
                channels = sorted(ids)
                channel = channels[(hour*3+utc.minute//20) % len(channels)]
                searches = [(ids[channel]["genre"],ids[channel]["code"],None,None,channel)]
            calendar=sports.ongoing_signals(now,publisher_pages,sites)
            if searches and sports.reserve(used,sport_used,sport_share):
                ordinal=int(now.timestamp()//86400)*40+sport_used
                sport_query=sports.query(ordinal,worldwide=mode=="release" or (mode=="global" and hour%2==0),
                                         calendar=calendar)
                _,code,term,language,_=sport_query
                searches=[("sports",code,term,language,None)]
            try:
                uploads,watchlist_responded,upload_errors=recent_uploads(watch_ids,fetch)
                errors.extend(upload_errors)
                for channel,vid,title,name in uploads:
                    key=channel+":"+vid
                    records.setdefault(key,{"videoId":vid,"channelId":channel,"title":str(title)[:180],
                        "channelTitle":str(name)[:140],"topic":ids.get(channel,{}).get("genre","other"),
                        "countryHint":ids.get(channel,{}).get("code","OTHER"),"source":"youtube-uploads",
                        "identity":"CURATED_OFFICIAL" if channel in ids else "REVIEW_PENDING",
                        "access_state":"LIVE_SEARCH_CANDIDATE",
                        "last_seen_utc":now.isoformat()})
                    verified.append((key,vid,channel))
            except Exception as exc:
                errors.append(api_failure("watchlist",exc))
        else:
            searches = [(*query, None, None) for query in selected_queries(now)]
        for genre,code,term,language,target in searches:
            scanned.append({"genre":genre,"country":code,"term":term,**({"language":language} if language else {}),
                            **({"channelId":target} if target else {})})
            try:
                params={"part":"snippet","eventType":"live","type":"video","maxResults":50 if hourly else 10}
                if target: params["channelId"]=target
                elif term: params["q"]=term
                if re.fullmatch(r"[A-Z]{2}",code):
                    params["regionCode"]=code
                if language: params["relevanceLanguage"]=language
                if sport_query:
                    modality,_,_,_,category=sport_query
                    scanned[-1].update(dedicated_sports=True,modality=modality)
                    if category:
                        params["videoCategoryId"]=category
                        scanned[-1]["video_category"]=category
                elif hourly and not target and code!="OTHER" and hour%4==3:
                    categories=("17","25","10","19","24","27","28","29","1","15","23","26")
                    params["videoCategoryId"]=categories[(hour//4)%len(categories)]
                    scanned[-1]["video_category"]=params["videoCategoryId"]
                cursor_key=target or ("world" if code=="OTHER" else code+(":"+params["videoCategoryId"] if "videoCategoryId" in params else ""))
                if sport_query:
                    cursor_key=f"sports:{code}:{term}"
                if hourly:
                    broad=not target and not sport_query
                    # Keep the inexpensive watchlist polling independent. The
                    # broad scan shares the approved surplus across 24 slots.
                    extra, remainder = divmod(max(0,continuous_quota-96),24)
                    per_round=1+extra+int(hour%24<remainder) if broad else 1
                    allowance={"used":budget["used"],"remaining":min(per_round,budget["remaining"])}
                    start_used=allowance["used"]
                    # Revisit worldwide page one regularly to detect new lives.
                    # Regional cursors are resumed when their market rotates back.
                    resume=not target and (code!="OTHER" or (hour//2)%2==1)
                    pages=search_pages(params,fetch,allowance,cursors.get(cursor_key),continue_search=resume)
                else:
                    pages=[(api_json("search",params,fetch),None)]
                try:
                    for result,next_token in pages:
                        checks+=1
                        if hourly and (resume or not cursors.get(cursor_key) or per_round>1):
                            if next_token:cursors[cursor_key]=next_token
                            else:cursors.pop(cursor_key,None)
                        for item in result.get("items",[]):
                            vid=(item.get("id") or {}).get("videoId")
                            sn=item.get("snippet") or {}
                            channel=sn.get("channelId")
                            if not re.fullmatch(r"[A-Za-z0-9_-]{11}",vid or "") or not re.fullmatch(r"UC[A-Za-z0-9_-]{22}",channel or ""):continue
                            if target and channel!=target:continue
                            if sport_query:sport_candidate_ids.add(vid)
                            key=channel+":"+vid
                            is_curated=channel in ids
                            # All non-curated identities are leads, never published.
                            records[key]={"videoId":vid,"channelId":channel,"title":str(sn.get("title",""))[:180],
                                          "channelTitle":str(sn.get("channelTitle",""))[:140],
                                          "topic":genre,"countryHint":code,"source":"youtube-data-api",
                                          "identity":"CURATED_OFFICIAL" if is_curated else "REVIEW_PENDING",
                                          "access_state":"LIVE_SEARCH_CANDIDATE",
                                          "last_seen_utc":now.isoformat(),
                                          **{k:existing.get(key,{}).get(k) for k in ("editorial_status","editorial_checked_at","parliamentary_rule_revision","institutional_metadata_revision","language") if k in existing.get(key,{})}}
                            if is_curated or hourly:verified.append((key,vid,channel))
                finally:
                    if hourly:
                        consumed=allowance["used"]-start_used
                        budget["remaining"]-=consumed
                        budget["used"]=allowance["used"]
                        if len(cursors)>160:
                            cursors.pop(next(iter(cursors)))
                        if sport_query:
                            sport_used+=consumed
                            sport_attempts+=consumed
            except Exception as exc:
                if hourly and isinstance(exc,urllib.error.HTTPError) and exc.code==400:
                    cursors.pop(cursor_key,None)
                errors.append(api_failure("search",exc))
        if hourly:
            # Explicit publisher video leads only become live after videos.list checks.
            # These are candidates, not a bypass of permission, territory or expiry.
            for channel, publisher in ids.items():
                for vid in publisher.get("live_video_candidates", [])[:4]:
                    if not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid or ""):
                        continue
                    key=channel+":"+vid
                    if existing.get(key, {}).get("access_state") == "NOT_LIVE":
                        continue
                    records.setdefault(key, {"videoId":vid,"channelId":channel,
                        "title":"","channelTitle":publisher["name"],"topic":publisher["genre"],
                        "countryHint":publisher["code"],"source":"publisher-live-lead",
                        "identity":"CURATED_OFFICIAL","access_state":"LIVE_SEARCH_CANDIDATE",
                        "last_seen_utc":now.isoformat()})
                    verified.append((key,vid,channel))
            # Recheck known live videos even when this hour's regional searches
            # do not return them. Seed from the daily scan as well.
            recent = dict(existing)
            try:
                daily = json.loads(STATE.read_text(encoding="utf-8")).get("candidates", {})
                recent = {**daily, **recent}
            except (OSError, ValueError, TypeError):
                pass
            for key, record in recent.items():
                channel, vid = record.get("channelId"), record.get("videoId")
                if (key != f"{channel}:{vid}" or
                    (record.get("access_state") not in ("LIVE_EMBED_API_ELIGIBLE","LIVE_CONFIRMED_EXTERNAL_ONLY","LIVE_CONFIRMED_REVIEW_PENDING")
                     and not outdated_institutional_hold(record)
                     and not (record.get("editorial_status")==editorial.PARLIAMENTARY
                              and record.get("parliamentary_rule_revision")!=editorial.PARLIAMENTARY_RULE_REVISION)) or
                    record.get("last_seen_utc","") < (now - LIVE_TTL).isoformat()):
                    continue
                records.setdefault(key, dict(record))
                verified.append((key, vid, channel))
        # Hourly research also confirms that new leads are actually live.
        # Video availability and publisher identity are evaluated separately.
        recent_cutoff=(now-dt.timedelta(hours=6)).isoformat()
        cached_exclusions={vid:existing[key]["editorial_status"] for key,vid,channel in verified
                           if existing.get(key,{}).get("editorial_status") in
                              editorial.EXCLUSION_REASONS
                           and (existing[key]["editorial_status"]!=editorial.PARLIAMENTARY or
                                existing[key].get("parliamentary_rule_revision")==editorial.PARLIAMENTARY_RULE_REVISION)
                           and not outdated_institutional_hold(existing[key])
                           and existing[key].get("editorial_checked_at","")>=recent_cutoff}
        editorial_removed.update(cached_exclusions)
        exclusion_languages.update({vid:existing[key].get("language","und") for key,vid,_ in verified
                                    if vid in cached_exclusions})
        unique=list({vid:(key,channel) for key,vid,channel in verified if vid not in cached_exclusions}.items())
        for offset in range(0,len(unique),50):
            batch=unique[offset:offset+50]
            try:
                detail=api_json("videos",{"part":"snippet,status,liveStreamingDetails,contentDetails",
                                         "id":",".join(vid for vid,_ in batch)},fetch)
                detail_batches+=1
                by_id={v.get("id"):v for v in detail.get("items",[])}
                if not by_id and batch:
                    errors.append("videos:EMPTY_RESPONSE")
                    continue
                for vid,(key,channel) in batch:
                    item=by_id.get(vid) or {}
                    decided.add(vid)
                    valid_video_details+=bool(item)
                    sn=item.get("snippet") or {}
                    status=item.get("status") or {}
                    timings=item.get("liveStreamingDetails") or {}
                    if not item:
                        outcome="not_returned"
                    elif sn.get("channelId")!=channel:
                        outcome="channel_mismatch"
                    elif timings.get("actualEndTime"):
                        outcome="ended"
                    elif status.get("privacyStatus","public")!="public":
                        outcome="not_public"
                    elif status.get("uploadStatus") in ("deleted","failed","rejected"):
                        outcome="unavailable"
                    elif sn.get("liveBroadcastContent")!="live":
                        outcome="not_live"
                    else:
                        outcome="confirmed"
                    live=outcome=="confirmed"
                    if records[key]["source"]=="youtube-data-api" and channel not in ids:
                        decisions[outcome]=decisions.get(outcome,0)+1
                    if live:
                        trusted=channel in ids or channel in previous_qualifications
                        verdict=editorial.classify(sn,trusted)
                        country=region_metadata.get(channel,{}).get("code") or ids.get(channel,{}).get("code")
                        if country=="OTHER":
                            country=None
                        lang,basis=editorial.language(sn,declared_country=country,
                                                     publisher_language=ids.get(channel,{}).get("language"))
                        records[key].update(language=lang,language_basis=basis)
                        if sports.SIMULATION.search(editorial.normalized(sn.get("title"))):
                            verdict="games"
                        global_hold=editorial.global_institutional_filter(sn)
                        if global_hold:
                            verdict=global_hold
                            records[key]["institutional_metadata_revision"]=editorial.INSTITUTIONAL_METADATA_REVISION
                        if verdict in ("approved","pending"):
                            direct,legislature_country=editorial.parliamentary_context(sn)
                            if direct and (legislature_country or country) in editorial.LEGISLATURE_COUNTRIES:
                                verdict=editorial.PARLIAMENTARY
                                records[key]["parliamentary_rule_revision"]=editorial.PARLIAMENTARY_RULE_REVISION
                            else:
                                verdict=editorial.exclusion_for_language(lang) or verdict
                                if direct and not country and not legislature_country and verdict=="approved":
                                    parliamentary_leads[key]=channel
                        sport_format=sports.classify(sn,trusted,ids.get(channel,{}).get("sport_modality")) if verdict=="approved" else {}
                        if sport_format.get("kind")=="unverified_format" and sport_format.get("claims_event"):
                            sport_holds.add(vid)
                            verdict="pending"
                        records[key]["sport"]=sport_format
                        editor_counts[verdict]=editor_counts.get(verdict,0)+1
                        records[key].update(editorial_status=verdict,editorial_checked_at=now.isoformat())
                        if verdict!="approved":
                            editorial_removed[vid]=verdict
                            exclusion_languages[vid]=lang
                            records[key].update(access_state="EDITORIAL_HELD",last_seen_utc=now.isoformat())
                            continue
                    if not live and existing.get(key,{}).get("access_state","").startswith(("LIVE_EMBED","LIVE_CONFIRMED")):
                        ended.append(vid)
                    embeddable=status.get("embeddable") is True
                    if records[key].get("sport") and temporary_embed_policy(item)!="public_youtube_embed":
                        embeddable=False
                    region=(item.get("contentDetails") or {}).get("regionRestriction") or {}
                    records[key]["playback_policy"]=playback_policy(item)
                    records[key]["temporary_embed_policy"]=temporary_embed_policy(item)
                    records[key]["region_restrictions"]={side:[code for code in region[side]
                        if isinstance(code,str) and re.fullmatch(r"[A-Z]{2}",code)]
                        for side in ("allowed","blocked") if isinstance(region.get(side),list)}
                    records[key]["last_seen_utc"]=now.isoformat()
                    categories={"1":"movies","10":"music","15":"animals","17":"sports",
                                "19":"travel","20":"games","22":"varieties","23":"comedy",
                                "24":"entertainment","25":"news","26":"lifestyle","27":"education",
                                "28":"technology","29":"community"}
                    records[key]["topic"]=("sports" if records[key].get("sport") else
                                            categories.get(sn.get("categoryId"), "other" if records[key]["topic"]=="sports"
                                                           else records[key]["topic"]))
                    records[key]["started_utc"]=(item.get("liveStreamingDetails") or {}).get("actualStartTime")
                    if channel not in ids:
                        records[key]["access_state"]="LIVE_CONFIRMED_REVIEW_PENDING" if live else "LIVE_NOT_CONFIRMED"
                    elif live and not embeddable:
                        records[key]["access_state"]="LIVE_CONFIRMED_EXTERNAL_ONLY"
                    else:
                        records[key]["access_state"]="LIVE_EMBED_API_ELIGIBLE" if (live and embeddable) else "NOT_LIVE_OR_EMBED_RESTRICTED"
            except Exception as exc: errors.append(api_failure("videos",exc))
    if hourly and os.environ.get("STREAMNOW_YOUTUBE_DATA_API_KEY") and not open_circuit:
        day=now.date().toordinal()
        region_metadata={channel:value for channel,value in region_metadata.items()
                         if day-value.get("day",0)<7}
        current_channels={item["channelId"] for item in records.values()
                          if item.get("last_seen_utc")==now.isoformat()
                          and item.get("access_state")=="LIVE_CONFIRMED_REVIEW_PENDING"}
        pending=sorted(channel for channel in current_channels | prior_pending | set(parliamentary_leads.values())
                       if "candidate_domains" not in region_metadata.get(channel,{})
                       and day-attempts.get(channel,0)>=1)[:150]

        def get_profiles(params, expected):
            try:
                data_api=api_json("channels",{"part":"snippet",**params},fetch)
                for row in data_api.get("items",[]):
                    channel=row.get("id","")
                    if not publishers.CHANNEL.fullmatch(channel):
                        continue
                    snippet=row.get("snippet") or {}
                    evidence=publishers.profile_evidence(snippet,{publishers.domain(url) for url in sites})
                    if channel not in expected and evidence["handle"] not in expected:
                        continue
                    code=snippet.get("country")
                    region_metadata[channel]={"code":code if code in market_codes else "OTHER","day":day,
                                              "name":str(snippet.get("title",""))[:140],
                                              "checked_at":now.isoformat(),**evidence}
                    profile_checks.add(channel)
            except Exception as exc: errors.append(api_failure("publisher-profile",exc))

        attempts={key:value for key,value in attempts.items() if day-value<7}
        for offset in range(0,len(pending),50):
            batch=pending[offset:offset+50]
            attempts.update(dict.fromkeys(batch,day))
            get_profiles({"id":",".join(batch)},set(batch))

        for key,channel in parliamentary_leads.items():
            if region_metadata.get(channel,{}).get("code") in editorial.LEGISLATURE_COUNTRIES:
                item=records[key]
                editorial_removed[item["videoId"]]=editorial.PARLIAMENTARY
                exclusion_languages[item["videoId"]]=item.get("language","und")
                item.update(editorial_status=editorial.PARLIAMENTARY,access_state="EDITORIAL_HELD",
                            parliamentary_rule_revision=editorial.PARLIAMENTARY_RULE_REVISION)
                editor_counts["approved"]-=1
                editor_counts[editorial.PARLIAMENTARY]=editor_counts.get(editorial.PARLIAMENTARY,0)+1

        publisher_fetch=publishers.fetch_publisher if transport is None and mode!="recheck" else None
        directory=publishers.directory_sites(now,directory,region_metadata,market_codes,
                                            fetch=publishers.fetch_bytes if publisher_fetch else None)
        entities=publishers.entity_sites(now,entities,prior_pending | current_channels,
                                          fetch=publishers.fetch_entity_index if publisher_fetch else None)
        sites=publishers.discovery_sites(directory.get("sites",{}),entities.get("sites",{}),editorial_sites)
        qualifications,publisher_pages,scanned_publishers=publishers.qualify(
            now,region_metadata,publisher_pages,sites,fetch=publisher_fetch,limit=15,
            active_channels=current_channels | prior_pending)
        if publisher_fetch:
            proactive_checked=publishers.prequalification_leads(now,publisher_pages,sites,region_metadata,attempts)
            attempts.update(dict.fromkeys(proactive_checked,day))
            channel_ids=[lead for lead in proactive_checked if publishers.CHANNEL.fullmatch(lead)]
            if channel_ids:
                get_profiles({"id":",".join(channel_ids)},set(channel_ids))
            for lead in proactive_checked:
                if lead.startswith("@"):
                    get_profiles({"forHandle":lead},{lead})
            if proactive_checked:
                qualifications,_,_=publishers.qualify(now,region_metadata,publisher_pages,sites)
    sample_audit = None
    if audit_sample and os.environ.get("STREAMNOW_YOUTUBE_DATA_API_KEY"):
        try:
            sample_audit=audit_external_sample(audit_sample,fetch)
        except Exception as exc: errors.append(api_failure("sample-audit",exc))
    # Research state is metadata only; never store secret API keys or HLS URLs.
    if len(records)>6000:
        # Keep every confirmed event from this round in the ranking.
        current = {key:item for key,item in records.items() if item.get("last_seen_utc")==now.isoformat()}
        older = sorted(((key,item) for key,item in records.items() if key not in current),
                       key=lambda pair:pair[1].get("last_seen_utc",""),reverse=True)
        records = {**dict(older[:max(0,6000-len(current))]), **current}
    reviewed=[]
    for key,item in records.items():
        if item.get("last_seen_utc")!=now.isoformat() or item.get("access_state") not in ("LIVE_EMBED_API_ELIGIBLE","LIVE_CONFIRMED_EXTERNAL_ONLY"):continue
        curated=ids.get(item.get("channelId"))
        if not curated:continue
        reviewed.append({"id":"ytlive:"+item["videoId"],"name":curated["name"],
                          "code":curated["code"],"genre":curated["genre"],
                          "url":"https://www.youtube.com/watch?v="+item["videoId"],
                          "videoId":item["videoId"],"channelId":item["channelId"],
                          "title":item["title"],"channel_key":curated["id"],
                          "provider":"youtube","identity":"CURATED_OFFICIAL",
                          "live_api_checked_at":now.isoformat(),
                          "started_utc":item.get("started_utc"),
                          "region_restrictions":item.get("region_restrictions",{}),
                          "expires_at":(now+ttl).isoformat(),
                          "embed_status":("EXTERNAL_ONLY" if item["access_state"]=="LIVE_CONFIRMED_EXTERNAL_ONLY"
                                          else "API_ELIGIBLE_NOT_PHYSICAL_DEVICE_VERIFIED"),
                          "rights_status":"UNVERIFIED_TERRITORY_AND_EVENT"})
    # The snapshot contains no permanent catalog entries or user data.
    state.parent.mkdir(parents=True,exist_ok=True)
    snapshot={"schema":1,"updated_at":now.isoformat(),"candidates":records,
              "api_meter":{"day":pacific_day,"used":misc_used}}
    if hourly:
        snapshot.update(search_cursors=cursors,search_meter={"day":pacific_day,"used":budget["used"],"sports_used":sport_used},
                        api_meter={"day":pacific_day,"used":misc_used},region_metadata=region_metadata,
                        publisher_pages=publisher_pages,publisher_qualifications=qualifications,
                        publisher_directory=directory,publisher_entities=entities,publisher_profile_attempts=attempts,
                        qualification_baseline=qualification_baseline,
                        qualification_baseline_reference=baseline_reference,api_breaker=breaker if open_circuit else {})
    atomic_json(state,snapshot)
    report={"schema":1,"ended_video_ids":ended,"api_calls":api_counts,"read_quota":{"day":pacific_day,"used":misc_used,"available":allowance_misc},"run_utc":now.isoformat(),"searches_attempted":checks,
            "queries":scanned,"candidates_total":len(records),
            "api_eligible_curated_lives":[item for item in reviewed if item["embed_status"]!="EXTERNAL_ONLY"],
            "confirmed_external_lives":[item for item in reviewed if item["embed_status"]=="EXTERNAL_ONLY"],
            "auto_published":0,
            "errors":errors,"mode":"RESEARCH_ONLY_NO_YOUTUBE_AUTO_PUBLICATION"}
    if hourly:
        report["search_quota"]={"day":pacific_day,"used":budget["used"],"available":continuous_quota}
        report["watchlist_responded"]=watchlist_responded
        report["detail_batches"]=detail_batches
        discovered = [
            {"id":"ytlive:"+item["videoId"],"name":item["channelTitle"] or item["title"] or item["channelId"],
             "title":item["title"],"code":region_metadata.get(item["channelId"],{}).get("code","OTHER"),
             "genre":item["topic"],
             "videoId":item["videoId"],"channelId":item["channelId"],
             "identity":"YOUTUBE_CHANNEL_UNREVIEWED","embed_status":"EXTERNAL_ONLY",
             "live_api_checked_at":now.isoformat(),"started_utc":item.get("started_utc"),
                          "region_restrictions":item.get("region_restrictions",{}),
             "expires_at":(now+ttl).isoformat()}
            for item in records.values()
            if item.get("last_seen_utc")==now.isoformat()
            and item.get("access_state")=="LIVE_CONFIRMED_REVIEW_PENDING"
        ]
        pending_channels=set()
        qualified_embeds=0
        qualified_external=0
        report["discovered_live_links"]=[]
        permission_by_video={item["videoId"]:item.get("temporary_embed_policy") for item in records.values()
                             if item.get("last_seen_utc")==now.isoformat()}
        temporary_embeds=0
        for row in discovered:
            channel=row["channelId"]
            evidence=qualifications.get(channel)
            row.update(rights_status="UNVERIFIED_TERRITORY_AND_EVENT",provider="youtube",
                       playback_basis=permission_by_video.get(row["videoId"]))
            if evidence:
                row.update(identity="PUBLISHER_EVIDENCE_VERIFIED",publisher_evidence=evidence)
            else:
                pending_channels.add(channel)
            if row["playback_basis"]=="public_youtube_embed":
                row["embed_status"]="API_ELIGIBLE_NOT_PHYSICAL_DEVICE_VERIFIED"
                report["api_eligible_curated_lives"].append(row)
                qualified_embeds+=bool(evidence)
                temporary_embeds+=not evidence
            elif evidence:
                report["confirmed_external_lives"].append(row)
                qualified_external+=1
            else:
                report["discovered_live_links"].append(row)
        report["confirmed_channels_for_review"]=len(pending_channels)
        qualified_live=len({row["channelId"] for row in discovered} & qualifications.keys())
        live_source_total=len(pending_channels)+qualified_live
        report["publisher_qualification"]={
            "sources_qualified":len(qualifications),
            "live_sources_evaluated":live_source_total,
            "live_source_qualification_rate":round(qualified_live/live_source_total,4) if live_source_total else None,
            "sources_newly_qualified":len(qualifications.keys()-previous_qualifications.keys()),
            "qualified_sources_live":qualified_live,
            "embedded_lives":qualified_embeds,
            "external_lives":qualified_external,"pending_sources":len(pending_channels),
            "official_sites_available":len(sites),
            "independent_directory_sites":len(directory.get("sites",{})),
            "directory_status":directory.get("status"),
            "directory_markets":directory.get("markets",[]),
            "entity_directory_status":entities.get("status"),
            "entity_directory_sites":len(entities.get("sites",{})),
            "baseline_reference":baseline_reference,
            "baseline_sources":len(prior_pending),
            "baseline_profiles_examined":len(prior_pending & (region_metadata.keys() | attempts.keys())),
            "baseline_sources_qualified":len(prior_pending & qualifications.keys()),
            "profiles_refreshed":len(profile_checks),
            "proactive_profile_leads_checked":len(proactive_checked),
            "proactive_qualified_sources":len(qualifications.keys()-current_channels),
            "qualified_sources_monitored":len(watch_ids.keys()-ids.keys()),
            "temporary_embeds":temporary_embeds,"sites_checked":scanned_publishers}
    live_links=report.get("discovered_live_links",[])
    report["discovery_decisions"]=decisions
    if sample_audit is not None: report["external_sample_audit"]=sample_audit
    if hourly:
        classes=("platform_or_territorial_restriction","audience_restriction","permission_not_confirmed")
        report["external_playback_policy"]={kind:sum(
            (item.get("playback_basis") or permission_by_video.get(item["videoId"]))==kind
            for item in live_links+report["confirmed_external_lives"]) for kind in classes}
    confirmed_records={item["videoId"]:item for item in records.values()
                       if item.get("last_seen_utc")==now.isoformat() and item.get("editorial_status")=="approved"}
    approved_rows=report["api_eligible_curated_lives"]+report["confirmed_external_lives"]+live_links
    for row in approved_rows:
        record=confirmed_records[row["videoId"]]
        lang,basis=record.get("language","und"),record.get("language_basis","insufficient_evidence")
        if lang=="pt" and row["code"] in ("BR","PT"):
            lang,basis=("pt-BR" if row["code"]=="BR" else "pt-PT"),"portuguese_and_country"
        row.update(editorial_status="approved",language=lang,language_basis=basis)
        if record.get("sport"):
            row.update(genre="sports",sport=record["sport"])
    report["editorial"]={
        "policy_version":editorial.POLICY_VERSION,
        "parliamentary_rule_revision":editorial.PARLIAMENTARY_RULE_REVISION,
        "confirmed_before_filter":sum(editor_counts.values()),
        "approved":editor_counts.get("approved",0),
        "excluded":sum(count for key,count in editor_counts.items() if key not in ("approved","pending")),
        "pending":editor_counts.get("pending",0),
        "cached_exclusions":len(cached_exclusions),
        "reasons":{key:editor_counts.get(key,0) for key in
                   editorial.EXCLUSION_REASONS},
        "held_video_ids":editorial_removed,
        "excluded_languages":dict(Counter(exclusion_languages[vid] for vid,reason in editorial_removed.items()
                                          if reason!="pending")),
        "languages":dict(Counter(row["language"] for row in approved_rows)),
        "categories":dict(Counter(row["genre"] for row in approved_rows))}
    sporting=[row for row in approved_rows if row.get("sport")]
    monitored_sport_sources={channel for channel in watch_ids if ids.get(channel,{}).get("genre")=="sports" or
                            any(sites.get(proof["publisher_site"],{}).get("sport")
                                for proof in previous_qualifications.get(channel,[]))}
    report["sports_discovery"]={
        "policy_revision":sports.POLICY_REVISION,
        "quota_target_percent":sport_share,"searches_attempted":sport_attempts,
        "event_claims_held":len(sport_holds),
        "quota_used_today":sport_used,"search_candidates":len(sport_candidate_ids),
        "published_sports_lives":len(sporting),
        "formats":dict(Counter(row["sport"]["kind"] for row in sporting)),
        "modalities":dict(Counter(row["sport"]["modality"] for row in sporting)),
        "countries":dict(Counter(row["code"] for row in sporting)),
        "sources_monitored":len(monitored_sport_sources),
        "sports_sites_checked":sum(bool(sites.get(page["url"],{}).get("sport")) for page in scanned_publishers),
        "active_calendar_signals":len(calendar),
        "eligible_embeds":sum(row["embed_status"]!="EXTERNAL_ONLY" for row in sporting)}
    catalog_degraded=bool(any(error.startswith(("videos:","YOUTUBE_API_")) for error in errors)
                          or (errors and not approved_rows))
    retain_verified_rows(report,prior_catalog,decided|set(editorial_removed),catalog_degraded,now)
    last_verified_at=(prior_catalog.get("health",{}).get("last_verified_at") or prior_catalog.get("run_utc")
                      if catalog_degraded else now.isoformat())
    report["health"]={"state":"degraded" if catalog_degraded else "verified",
                      "attempted_at":now.isoformat(),"last_verified_at":last_verified_at,
                      "verified_video_details":valid_video_details}
    if open_circuit:
        report["health"]["api_breaker"]=breaker
    if catalog_degraded:
        report["health"]["historical_entries"]=sum(len(rows) for rows in report.get("last_known_good",{}).values())
        report["health"]["retained_entries"]=sum(row.get("live_api_checked_at")!=now.isoformat()
            for key in CATALOG_LISTS for row in report.get(key,[]))
    live_links=report.get("discovered_live_links",[])
    embeds=len(report["api_eligible_curated_lives"])
    external=len(report["confirmed_external_lives"])+len(live_links)
    report["coverage"]={"returned_candidates":len(unique) if os.environ.get("STREAMNOW_YOUTUBE_DATA_API_KEY") else 0,
        "confirmed_lives":embeds+external,"eligible_embeds":embeds,"available_links":external}
    if hourly:
        report["player_share"]=round(embeds/(embeds+external),4) if embeds+external else None
    atomic_json(output,report)
    return report

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--hourly",action="store_true")
    parser.add_argument("--search-mode",choices=("global","region","channel","recheck","release"))
    parser.add_argument("--audit-sample",type=Path)
    parser.add_argument("--qualification-reference",type=Path)
    args=parser.parse_args()
    result=run(hourly=args.hourly,search_mode=args.search_mode,
               audit_sample=json.loads(args.audit_sample.read_text()) if args.audit_sample else None,
               reference_report=json.loads(args.qualification_reference.read_text()) if args.qualification_reference else None)
    print(json.dumps({k:v for k,v in result.items() if k!="api_eligible_curated_lives"},ensure_ascii=False))
