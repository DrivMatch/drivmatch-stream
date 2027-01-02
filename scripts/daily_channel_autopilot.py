#!/usr/bin/env python3
"""Stream Now daily public-channel discovery and HLS availability sampler.

This runner does NOT claim Samsung compatibility, legal licensing certification
or free access to subscription services. It never proxies media and never
changes the original playlists or locally stored TV favorites.
Only predefined curated/public sources may contribute playable URLs.
Community catalogues are searched for research but NOT auto-published.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
from collections import deque
import datetime as dt
import hashlib
import http.client
import ipaddress
import json
import os
import random
import re
import socket
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# Work when executed directly by GitHub Actions and imported in offline tests.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from global_channel_discovery import describe_channel
STATE = ROOT / "site" / "daily-autopilot-state.json"
OUTPUT = ROOT / "site" / "daily-autopilot.m3u8"
REPORT = ROOT / "site" / "daily-autopilot-report.json"
MAX_CHECKS = min(15000, max(1, int(os.getenv("DM_DAILY_MAX_CHECKS", "1200"))))
MAX_WORKERS = min(48, max(1, int(os.getenv("DM_DAILY_WORKERS", "32"))))
VALID_DAYS = 8
MAX_LIVE = 15000  # Never truncate currently verified healthy channels after full audit.
PROBE_SECONDS = 60
CATALOG_LIMIT = 8_000_000
UA = "StreamNow-Public-TV-Health/1.0 (+https://streamnow.pages.dev/)"
SENSITIVE = re.compile(r"(?:^|[&?])(?:token|sig|signature|key|auth|secret|session|jwt|hdnts|expires|expiry|policy|apikey|access_token)=", re.I)
PAID = re.compile(
    r"\b(?:espn(?:\s*\d+)?|dazn|premiere|sportv|spor\s*tv|"
    r"fox\s*news|fox\s*sports?|hbo|max\s*originals?|netflix|"
    r"amazon\s*prime|prime\s*video|disney\s*\+?|paramount\s*\+?|"
    r"universal\s*\+|telecine|multishow|globo\s*news|globonews|"
    r"sky\s*sports?|tnt\s*sports?|bein\s*sports?|pay.per.view|"
    r"ppv|adult|xxx|18\+|premium\s*tv)\b", re.I
)
CATEGORY_RULES = (
    ("sports", re.compile(r"esport|sport|futebol|football|soccer|deport|formula.?1|nba|nfl|tennis", re.I)),
    ("news", re.compile(r"news|not[ií]cia|jornal|informativ|nieuws|nachrichten|actualidad|actualit[eé]", re.I)),
    ("movies", re.compile(r"movies?|films?|cinema|filmes?|pel[ií]cula|s[eé]ries|series", re.I)),
    ("kids", re.compile(r"kids?|infantil|children|junior|cartoon|desenho", re.I)),
    ("music", re.compile(r"music|m[uú]sica|concert|entertainment|variedades", re.I)),
    ("education", re.compile(r"educa|cultur|learn|school|documentar", re.I)),
    ("religion", re.compile(r"relig|church|faith|gospel|crist[aã]|igreja", re.I)),
)
LANGUAGES = {"portuguese": "pt", "português": "pt", "english": "en",
             "spanish": "es", "español": "es", "french": "fr",
             "german": "de", "italian": "it"}

# Auto-publication is limited to these free/public source collections, with
# no guarantee of country rights or playback. Treat unknown sources as RESEARCH.
SOURCES = (
    ("biskyt-open", "https://biskyt.github.io/legalFreeIPTVplaylist/live.m3u", "", "", True),
    ("freetv-main", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlist.m3u8", "", "", True),
    ("freetv-br", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_brazil.m3u8", "BR", "", True),
    ("freetv-pt", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_portugal.m3u8", "PT", "", True),
    ("freetv-us", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_usa.m3u8", "US", "", True),
    ("freetv-movies", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_zz_movies.m3u8", "", "movies", True),
    ("freetv-news", "https://raw.githubusercontent.com/Free-TV/IPTV/master/playlists/playlist_zz_news_en.m3u8", "", "news", True),
    ("nexonic-open", "https://nexonic-technologies.github.io/nexonic-iptv/playlists/verified.m3u", "", "", True),
    ("freecasthub", "https://raw.githubusercontent.com/freecasthub/public-iptv/main/playlist.m3u", "", "", True),
    # Community playlists are for daily research/reporting only, not auto-add.
    ("iptv-com-br-research", "https://github.com/iptv-com/iptv/raw/refs/heads/main/lists/brazil.m3u", "BR", "", False),
    ("iptv-org-world-research", "https://iptv-org.github.io/iptv/index.m3u", "", "", False),
    ("iptv-org-br", "https://iptv-org.github.io/iptv/countries/br.m3u", "BR", "", False),
    ("iptv-org-pt", "https://iptv-org.github.io/iptv/countries/pt.m3u", "PT", "", False),
    ("iptv-org-es", "https://iptv-org.github.io/iptv/countries/es.m3u", "ES", "", False),
    ("iptv-org-us", "https://iptv-org.github.io/iptv/countries/us.m3u", "US", "", False),
    ("iptv-org-ar", "https://iptv-org.github.io/iptv/countries/ar.m3u", "AR", "", False),
    ("iptv-org-uk", "https://iptv-org.github.io/iptv/countries/uk.m3u", "UK", "", False),
    ("iptv-org-fr", "https://iptv-org.github.io/iptv/countries/fr.m3u", "FR", "", False),
    ("iptv-org-de", "https://iptv-org.github.io/iptv/countries/de.m3u", "DE", "", False),
    ("iptv-org-it", "https://iptv-org.github.io/iptv/countries/it.m3u", "IT", "", False),
    # New sources not previously integrated into the Stream; official/public
    # provenance is claimed by their maintainers, not independently certified.
    ("teleonline-official", "https://teleonline.github.io/listas/tv.m3u8", "", "", True),
    ("nexonic-all", "https://nexonic-technologies.github.io/nexonic-iptv/playlists/all.m3u", "", "", True),
    ("biskyt-open-all", "https://biskyt.github.io/legalFreeIPTVplaylist/playlist.m3u", "", "", True),
    # Repackaged FAST and unreviewed community feeds are research candidates,
    # not sources for automatic promotion to the live TV player.
    ("rw1986-fast-research", "https://raw.githubusercontent.com/RW1986/IPTV/main/lineup.m3u8", "", "", False),
    ("iptv-org-mx", "https://iptv-org.github.io/iptv/countries/mx.m3u", "MX", "", False),
    ("iptv-org-ca", "https://iptv-org.github.io/iptv/countries/ca.m3u", "CA", "", False),
    ("iptv-org-co", "https://iptv-org.github.io/iptv/countries/co.m3u", "CO", "", False),
    ("iptv-org-cl", "https://iptv-org.github.io/iptv/countries/cl.m3u", "CL", "", False),
    ("iptv-org-uy", "https://iptv-org.github.io/iptv/countries/uy.m3u", "UY", "", False),
    ("iptv-org-world", "https://iptv-org.github.io/iptv/index.m3u", "", "", False),
    ("iptv-org-in", "https://iptv-org.github.io/iptv/countries/in.m3u", "IN", "", False),
    # Public directory feeds: independent manifest/segment checks remain mandatory.
    # Doubo Public Channel Directory, CC BY 4.0 on selection/index data, not video.
    ("doubo-public", "https://raw.githubusercontent.com/streamline-iptv/iptv-playlists/dist/index.m3u", "", "", True),
    ("m3uplayerpro-public", "https://m3uplayerpro.com/free-streams/all/playlist.m3u", "", "", True),
    ("openiptvitaly-public", "https://raw.githubusercontent.com/xN1ckuz/OpenIPTVItaly/main/OpenIPTVItaly.m3u", "", "", True),
    ("sfiorini-italy-research", "https://raw.githubusercontent.com/sfiorini/IPTV-Italy/main/iptvitaly.m3u", "", "", False),
    ("nanobuo-italy-research", "https://raw.githubusercontent.com/Nanobuo/iptv-italia/main/lista_italia.m3u", "", "", False),
)

# These source IDs are part of the published technical guide and are already
# allowed by the daily scanner. Read their URLs from the shared source registry.
EXTERNAL_FEEDS = {
    "lista-13": ("coldopen-publisher", "https://iptv.coldopen.dev/channels.m3u"),
    "lista-14": ("broadcastatlas-official", "https://broadcastatlas.com/official.m3u"),
}


def configured_sources() -> tuple:
    directory = json.loads((ROOT / "site" / "playlist-sources.json").read_text(encoding="utf-8"))
    entries = {item["id"]: item for item in directory["sources"]}
    external = []
    for list_id, (source_id, approved_url) in EXTERNAL_FEEDS.items():
        urls = entries[list_id]["urls"]
        if urls != [approved_url]:
            raise ValueError(f"Source URL changed for {list_id}; publication authorization requires review")
        external.append((source_id, approved_url, "", "", True))
    return SOURCES + tuple(external)


def normalized(value: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", value.lower())
                   if not unicodedata.combining(c)).strip()

def safe_url(url: str, check_dns: bool = True) -> bool:
    if not isinstance(url, str) or len(url) > 1900 or not url.isascii():
        return False
    p = urllib.parse.urlsplit(url)
    if p.scheme != "https" or not p.hostname or p.username or p.password:
        return False
    try:
        port = p.port
    except ValueError:
        return False
    if port not in (None, 443) or not re.fullmatch(r"[a-zA-Z0-9._-]+", p.hostname):
        return False
    if p.hostname in ("localhost", "localhost.localdomain") or p.hostname.endswith((".local", ".internal")):
        return False
    if SENSITIVE.search("?" + p.query):
        return False
    if not check_dns:
        return True
    try:
        ips = {item[4][0] for item in socket.getaddrinfo(p.hostname, 443, type=socket.SOCK_STREAM)}
        return bool(ips) and all(ipaddress.ip_address(v).is_global for v in ips)
    except (socket.gaierror, ValueError, OSError):
        return False

class SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not safe_url(newurl):
            raise urllib.error.URLError("unapproved redirect target")
        return super().redirect_request(req, fp, code, msg, headers, newurl)

OPENER = urllib.request.build_opener(SafeRedirect())

def fetch_bytes(url: str, limit: int, deadline: float | None = None, segment: bool = False) -> bytes:
    if not safe_url(url):
        raise ValueError("unsafe or unreachable URL")
    seconds = 12 if deadline is None else max(1.0, min(12.0, deadline - time.monotonic()))
    if deadline is not None and time.monotonic() >= deadline:
        raise TimeoutError("probe exceeded 60 seconds")
    request = urllib.request.Request(url, headers={
        "User-Agent": UA, "Accept": "*/*",
        **({"Range": f"bytes=0-{min(limit, 131072)-1}"} if segment else {}),
    })
    with OPENER.open(request, timeout=seconds) as response:
        if int(response.status) not in (200, 206):
            raise OSError("bad HTTP status")
        data = response.read(limit + 1)
        if len(data) > limit:
            if not segment:
                raise ValueError("source above size cap")
            data = data[:limit]
        return data

def attr(line: str, name: str) -> str:
    match = re.search(r"(?:^|\s)" + re.escape(name) + r'="([^"]*)"', line, re.I)
    return match.group(1) if match else ""

def country_of(info: str, forced: str) -> str:
    if forced:
        return forced
    country = re.split(r"[;,\s]", attr(info, "tvg-country"))[0].upper()
    if not country:
        match = re.search(r"\.([A-Za-z]{2})(?:@|$)", attr(info, "tvg-id"))
        country = match.group(1).upper() if match else ""
    if country == "GB":
        country = "UK"
    return country if re.fullmatch(r"[A-Z]{2}", country) else "OTHER"

def genre_of(info: str, name: str, suggested: str) -> str:
    text = name + " " + attr(info, "group-title")
    for genre, pat in CATEGORY_RULES:
        if pat.search(text):
            return genre
    return suggested or "other"

def language_of(info: str) -> str:
    raw = attr(info, "tvg-language").split(";")[0].strip().lower()
    if raw in LANGUAGES:
        return LANGUAGES[raw]
    return raw if re.fullmatch(r"[a-z]{2}", raw) else ""

def parse_playlist(raw: str, source: tuple) -> list[dict]:
    sid, _, forced, group, eligible = source
    rows, info = [], ""
    for value in raw.splitlines():
        line = value.strip()
        if line.startswith("#EXTINF:"):
            info = line
            continue
        if not info or not line or line.startswith("#"):
            continue
        header, info = info, ""
        name = header.rsplit(",", 1)[-1].strip()[:120]
        if not name or PAID.search(name) or not safe_url(line, False):
            continue
        if sid in ("doubo-public", "m3uplayerpro-public", "openiptvitaly-public") and re.search(r"\[(?:geo.blocked|blocked)\]", name, re.I):
            continue
        if not re.search(r"\.m3u8(?:[?#]|$)", line, re.I):
            continue
        code = country_of(header, forced)
        if sid == "openiptvitaly-public" and code == "OTHER":
            code = "IT"
        if sid == "teleonline-official" and code == "OTHER" and "España" in attr(header, "group-title"):
            code = "ES"
        genre = genre_of(header, name, group)
        lang = language_of(header)
        fingerprint = hashlib.sha256((code + "|" + normalized(name) + "|" + line).encode()).hexdigest()[:24]
        rows.append({"id": fingerprint, "name": name, "country": code,
                     "genre": genre, "language": lang,
                     "url": line, "source": sid, "eligible": eligible})
    return rows

def media_segment_valid(data: bytes) -> bool:
    if len(data) < 188 or b"<html" in data[:400].lower() or data.lstrip().startswith(b"{"):
        return False
    # TS or fMP4 (some CDNs send ID3 before TS/AAC audio).
    return data[0] == 0x47 or data[4:8] in (b"ftyp", b"moof", b"mdat") or data[:3] == b"ID3"

def media_segment(playlist: str) -> str | None:
    for row in playlist.splitlines():
        row = row.strip()
        if not row or row.startswith("#"):
            continue
        return row
    return None

def probe_once(url: str, deadline: float, getter=fetch_bytes) -> bool:
    current = url
    for _ in range(3):
        data = getter(current, 192_000, deadline=deadline)
        text = data.decode("utf-8", "replace")
        if not text.lstrip().startswith("#EXTM3U"):
            return False
        if "#EXT-X-KEY:" in text or "#EXT-X-SESSION-KEY:" in text:
            return False  # encrypted/DRM streams are not independently verified
        next_path = media_segment(text)
        if not next_path:
            return False
        next_url = urllib.parse.urljoin(current, next_path)
        if not safe_url(next_url):
            return False
        if "#EXT-X-STREAM-INF" in text or next_url.lower().split("?")[0].endswith(".m3u8"):
            current = next_url
            continue
        if "#EXTINF:" in text or "#EXT-X-PART" in text:
            return media_segment_valid(getter(next_url, 131_072, deadline=deadline, segment=True))
        return False
    return False

def check_channel(item: dict, budget: float = PROBE_SECONDS) -> tuple[str, bool]:
    deadline = time.monotonic() + budget
    # A fast HTTP failure is not enough to remove a channel. Retry for the
    # whole minute, unless proof of a video segment is obtained.
    for attempt in range(5):
        if time.monotonic() >= deadline:
            break
        try:
            if probe_once(item["url"], deadline):
                return item["id"], True
        except (OSError, ValueError, TimeoutError, urllib.error.URLError,
                http.client.IncompleteRead, http.client.HTTPException):
            # Broken chunked stream response is a failed probe, not a fatal batch crash.
            pass
        left = deadline - time.monotonic()
        if left <= 0:
            break
        time.sleep(min(15.0, left))
    # Give an unsuccessful candidate the full 60-second opportunity to start.
    remaining = deadline - time.monotonic()
    if remaining > 0:
        time.sleep(remaining)
    return item["id"], False

# Additional search surfaces are research-only: publisher channels on
# YouTube/Twitch, Github public projects and Reddit public discussion.
# HTML/search pages are NOT playable streams and never auto-added to M3U.
RESEARCH_SEARCHES = (
    ("github-new-free-tv", "https://api.github.com/search/repositories?q=official+free+iptv+m3u&sort=updated&per_page=10"),
    ("github-official-hls", "https://api.github.com/search/repositories?q=free+official+live+tv+m3u8&sort=updated&per_page=10"),
    ("reddit-legal-iptv", "https://www.reddit.com/search.json?q=legal%20free%20iptv%20m3u8&sort=new&limit=12"),
    ("reddit-public-tv", "https://www.reddit.com/search.json?q=official%20free%20tv%20channels&sort=new&limit=12"),
    ("youtube-official-live", "https://www.youtube.com/results?search_query=official+free+news+live+TV"),
    ("youtube-free-movies", "https://www.youtube.com/results?search_query=official+free+movies+live+channel"),
    ("twitch-broadcaster-live", "https://www.twitch.tv/search?term=official%20tv%20live"),
)
def research_pages(fetcher=fetch_bytes) -> dict:
    # Search results are *candidates for verification*, not playable media.
    # Never auto-promote anonymous Reddit / GitHub / YouTube / Twitch links.
    result = {"pages_attempted": len(RESEARCH_SEARCHES), "pages_responded": 0,
              "pages_unavailable": [], "surfaces_reached": [],
              "candidate_sources": [],
              "note": "Public search results only; approval/provenance pending; not included in playable catalog"}
    seen = set()
    def add(url: str, from_label: str) -> None:
        if len(seen) >= 50 or not safe_url(url, False):
            return
        p = urllib.parse.urlsplit(url)
        if p.hostname not in ("github.com", "raw.githubusercontent.com",
                              "www.youtube.com", "youtube.com",
                              "www.twitch.tv", "twitch.tv"):
            return
        if PAID.search(url) or "/login" in p.path.lower() or url in seen:
            return
        seen.add(url)
        result["candidate_sources"].append({"url": url, "discovered_from": from_label,
                                             "state": "REVIEW_REQUIRED_NOT_PLAYABLE"})
    for label, url in RESEARCH_SEARCHES:
        try:
            # bounded requests, no embedded video following, no credentials
            data = fetcher(url, 1_200_000)
            if len(data) < 20:
                raise ValueError("no search results body")
            result["pages_responded"] += 1
            result["surfaces_reached"].append(label)
            body = data.decode("utf-8", "replace")
            if label.startswith("github"):
                try:
                    for item in json.loads(body).get("items", [])[:25]:
                        add(str(item.get("html_url", "")), label)
                except (ValueError, AttributeError, TypeError):
                    pass
            elif label.startswith("reddit"):
                try:
                    for child in json.loads(body).get("data", {}).get("children", [])[:20]:
                        for field in ("url", "url_overridden_by_dest"):
                            add(str(child.get("data", {}).get(field, "")), label)
                except (ValueError, AttributeError, TypeError):
                    pass
            else:
                # Only link identity, never scrape protected video/media URLs.
                for path in re.findall(r'https?://(?:www\.)?(?:youtube\.com/(?:@|channel/)[a-zA-Z0-9_.%-]+|twitch\.tv/[a-zA-Z0-9_]{3,25})', body)[:40]:
                    add(path, label)
        except (OSError, ValueError, urllib.error.URLError, TimeoutError):
            result["pages_unavailable"].append(label)
    return result

def read_json(path: Path, default: dict) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else default
    except (FileNotFoundError, ValueError):
        return default

def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, sort_keys=True) + "\n", encoding="utf-8")

def priority(item: dict) -> tuple:
    p = {"BR": 0, "PT": 1, "ES": 2, "US": 3}.get(item["country"], 4)
    g = {"news": 0, "sports": 1, "movies": 2}.get(item["genre"], 3)
    return (p, g)

def geographically_balanced(items: list[dict], limit: int) -> list[dict]:
    """Balance verification by BOTH country and category; never privilege news/sports.

    All unknown genres keep a separate OTHER bucket, not a silent discard.
    The original function name is retained for caller/API compatibility.
    """
    groups = {}
    for row in items:
        key=(row.get("country") or "OTHER", row.get("genre") or "other")
        groups.setdefault(key, deque()).append(row)
    result = []
    while groups and len(result) < limit:
        for key in sorted(list(groups)):
            if len(result) >= limit: break
            result.append(groups[key].popleft())
            if not groups[key]: del groups[key]
    return result

def select_for_check(candidates: dict, previous: dict, now: dt.datetime, priority_ids=()) -> list[dict]:
    """Daily quotas stop repeated failures starving new discoveries forever."""
    day = now.strftime("%Y%m%d")
    randomizer = random.Random(int(day))
    items = list(candidates.values())
    randomizer.shuffle(items)
    cutoff = (now - dt.timedelta(days=3)).strftime("%Y-%m-%d")
    buckets = {"new": [], "stale": [], "failed": [], "recent": []}
    priority_ids = set(priority_ids)
    # Founder-requested Spanish Teleonline subset. Bound the reservation so the
    # remaining worldwide discovery and revalidation continue within the same budget.
    preferred = [item for item in items if item["id"] in priority_ids]
    preferred.sort(key=lambda item: (not bool(re.search(r"telemadrid", item.get("name", ""), re.I)),
                                     previous.get(item["id"], {}).get("checked", "")))
    result = preferred[:MAX_CHECKS // 3]
    selected = {item["id"] for item in result}
    remaining_budget = MAX_CHECKS - len(result)
    for item in items:
        if item["id"] in selected:
            continue
        old = previous.get(item["id"])
        if not old or old.get("status", "unverified") == "unverified":
            buckets["new"].append(item)
        elif old.get("status") == "failed":
            buckets["failed"].append(item)
        elif old.get("checked", "") < cutoff:
            buckets["stale"].append(item)
        else:
            buckets["recent"].append(item)
    # Never consume every slot rechecking streams known to have failed.
    # Reserve capacity for new public broadcasters and healthy recertification.
    quotas = {"new": (remaining_budget * 50) // 100,
              "stale": (remaining_budget * 30) // 100,
              "failed": (remaining_budget * 20) // 100}
    for name in ("new", "stale", "failed"):
        pool = geographically_balanced(buckets[name], quotas[name])
        for item in pool:
            if item["id"] not in selected:
                selected.add(item["id"])
                result.append(item)
    # Backfill unused quotas from all remaining, including OTHER countries.
    remaining = [v for v in items if v["id"] not in selected]
    for item in geographically_balanced(remaining, max(0, MAX_CHECKS-len(result))):
        result.append(item)
    return result[:MAX_CHECKS]

def as_extinf(item: dict) -> str:
    def clean(s: str) -> str:
        return str(s).replace('"', "'").replace("\r", " ").replace("\n", " ")[:120]
    original = clean(item.get("original_name", item["name"]))
    display = clean(item.get("display_name_pt") or item["name"])
    aliases = clean(" | ".join(item.get("aliases", [])[:4]))
    upstream = {"doubo-public": "Doubo Public Channel Directory",
                "m3uplayerpro-public": "M3UPlayer Pro",
                "openiptvitaly-public": "OpenIPTVItaly"}.get(item.get("source"), "")
    upstream_attr = ' dm-upstream="' + clean(upstream) + '"' if upstream else ""
    return ('#EXTINF:-1 tvg-country="' + item["country"] +
            '" tvg-language="' + item.get("language", "") +
            '" group-title="' + clean(item["genre"]) +
            '" dm-source="lista-12" dm-auto-checked="' + clean(item["checked"]) +
            '" dm-original-name="' + original +
            '" dm-aliases="' + aliases + '"' + upstream_attr +
            ',' + display)

def published_channel_signatures(playlist_text: str) -> set[tuple[str, str]]:
    """Exact published entries. An updated URL is counted as one exit and one entry.

    Compare emitted EXTINF metadata and the following URL, not research candidates
    or the size of the durable channel-state cache. Do not edit personal favorites.
    """
    lines = [line.strip() for line in playlist_text.splitlines() if line.strip()]
    return {(re.sub(r' dm-auto-checked="[^"]*"', '', lines[i]), lines[i + 1])
            for i in range(len(lines) - 1)
            if lines[i].startswith("#EXTINF:") and not lines[i + 1].startswith("#")}


def run(now: dt.datetime | None = None, fetch=fetch_bytes, probe=check_channel) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    today = now.strftime("%Y-%m-%d")
    prev = read_json(STATE, {"schema": 1, "channels": {}})
    previous = prev.get("channels", {}) if isinstance(prev.get("channels"), dict) else {}
    discovered: dict[str, dict] = {}
    scans, errors, researched = {}, {}, 0
    spanish_priority_ids = set()
    expansion_ids = set()
    expansion_duplicates = 0
    seen_urls = set()
    sources = configured_sources()
    for source in sources:
        sid, url, _, _, allowed = source
        try:
            raw = fetch(url, CATALOG_LIMIT).decode("utf-8", "replace")
            rows = parse_playlist(raw, source)
            scans[sid] = len(rows)
            for row in rows:
                if allowed:
                    # Favor metadata from first trusted source; do not overwrite.
                    signature = (row["country"], row["url"])
                    if sid in ("doubo-public", "m3uplayerpro-public", "openiptvitaly-public"):
                        if signature in seen_urls:
                            expansion_duplicates += 1
                            continue
                        expansion_ids.add(row["id"])
                    discovered.setdefault(row["id"], row)
                    seen_urls.add(signature)
                    if sid == "teleonline-official" and row["country"] == "ES":
                        spanish_priority_ids.add(row["id"])
                else:
                    researched += 1
        except (OSError, ValueError, urllib.error.URLError, TimeoutError) as exc:
            errors[sid] = type(exc).__name__
    if not scans:
        raise RuntimeError("All source feeds failed; do not update the published channel list")
    chosen = select_for_check(discovered, previous, now, spanish_priority_ids)
    checks = {}
    with cf.ThreadPoolExecutor(max_workers=MAX_WORKERS) as pool:
        futures = [pool.submit(probe, item) for item in chosen]
        for future in cf.as_completed(futures):
            key, ok = future.result()
            checks[key] = ok
    state = {}
    for key, item in discovered.items():
        old = previous.get(key, {})
        checked = key in checks
        successful = checks.get(key, False)
        record = {k: item[k] for k in ("id", "name", "country", "genre", "language", "url", "source")}
        profile = describe_channel(item["name"], item["country"])
        record.update(profile)
        record["language_codes"] = [item["language"]] if item["language"] else []
        if checked:
            record["status"] = "ok" if successful else "failed"
            record["checked"] = today
            record["last_ok"] = today if successful else old.get("last_ok", "")
            record["failures"] = 0 if successful else int(old.get("failures", 0)) + 1
        else:
            record["status"] = old.get("status", "unverified")
            record["checked"] = old.get("checked", "")
            record["last_ok"] = old.get("last_ok", "")
            record["failures"] = old.get("failures", 0)
        state[key] = record
    # Only currently discovered, recently segment-tested channels qualify.
    earliest = (now - dt.timedelta(days=VALID_DAYS)).strftime("%Y-%m-%d")
    live = [row for row in state.values()
            if row.get("status") == "ok" and row.get("last_ok", "") >= earliest]
    live.sort(key=lambda x: (priority(x), normalized(x["name"]), x["id"]))
    live = live[:MAX_LIVE]
    playlist = ["#EXTM3U", "#DM_AUTO_SOURCE:CURATED_PUBLIC_FEEDS",
                "#DM_AUTO_PLAYBACK:REMOTE_HLS_SEGMENT_ONLY_NOT_SAMSUNG",
                "#DM_AUTO_DATE:" + today]
    for item in live:
        playlist += [as_extinf(item), item["url"]]
    # Do not overwrite an earlier nonempty file if every feed succeeded but
    # no video could be tested (e.g. a GitHub network outage).
    failures = sum(1 for good in checks.values() if not good)
    research=research_pages()
    # Actual catalog delta, distinct from verification results and candidate discovery.
    previous_playlist = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
    before_published = published_channel_signatures(previous_playlist)
    after_published = published_channel_signatures("\n".join(playlist))
    published_added = len(after_published - before_published)
    published_removed = len(before_published - after_published)
    report = {"schema": 1, "date_utc": today, "state": "COMPLETED",
              "published_added": published_added, "published_removed": published_removed,
              "published_unchanged": len(before_published & after_published),
              "published_delta_basis": "exact EXTINF metadata plus stream URL; URL change counts as exit and entry",
              "sources_responded": len(scans), "sources_total": len(sources),
              "source_counts": scans, "source_errors": errors,
              "community_candidates_research_only": researched,
              "open_web_research": research,
              "expansion_unique_signals": len(expansion_ids),
              "expansion_exact_url_duplicates": expansion_duplicates,
              "expansion_tested": sum(key in checks for key in expansion_ids),
              "expansion_passed": sum(checks.get(key, False) for key in expansion_ids),
              "teleonline_spain_candidates": len(spanish_priority_ids),
              "teleonline_spain_tested": sum(key in checks for key in spanish_priority_ids),
              "teleonline_spain_passed": sum(checks.get(key, False) for key in spanish_priority_ids),
              "curated_candidates": len(discovered), "tested": len(checks),
              "tested_ok": len(checks) - failures, "tested_failed": failures,
              "not_tested_this_run": max(0, len(discovered) - len(checks)),
              "published_healthy": len(live),
              "last_validation_note": "HTTP manifest and first media segment; not Samsung playback, geographical rights or license certification"}
    if len(checks) == 0 and previous:
        raise RuntimeError("No candidates tested; fail safely instead of wiping the list")
    STATE.parent.mkdir(parents=True, exist_ok=True)
    write_json(STATE, {"schema": 1, "last_run": today, "channels": state})
    OUTPUT.write_text("\n".join(playlist) + "\n", encoding="utf-8")
    write_json(REPORT, report)
    return report

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.dry_run:
        print(json.dumps({"sources": len(configured_sources()), "limit": MAX_CHECKS,
                          "schedule": "daily", "stream_probe_seconds": PROBE_SECONDS}))
    else:
        report = run()
        print(json.dumps(report, ensure_ascii=False, sort_keys=True))
