"""Cross-check YouTube identities against independent directory and publisher evidence."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
import ipaddress
import json
import socket
import re
from urllib.parse import urlencode, unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

try:
    from .global_channel_discovery import fetch_bytes, safe_url
except ImportError:
    from global_channel_discovery import fetch_bytes, safe_url

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}")
HANDLE = re.compile(r"@[^\s/?#%\\@]{3,30}")
IDENTITY_TAGS = {"header", "footer", "nav"}
CROSS_LINK_RULE = "official_site_identity_link_and_channel_site_match_v1"
PUBLISHER_NAME_RULE = "official_site_named_channel_link_and_api_identity_match_v1"


def normalized_name(name):
    return " ".join(name.casefold().split())


def domain(url):
    return (urlsplit(url).hostname or "").removeprefix("www.")


def youtube_identity(url):
    try:
        if not safe_url(url) or urlsplit(url).hostname not in YOUTUBE_HOSTS:
            return None
    except ValueError:
        return None
    route = unquote(urlsplit(url).path).strip("/").split("/")
    if len(route) == 2 and route[0] == "channel" and CHANNEL.fullmatch(route[1]):
        return route[1]
    if len(route) == 1 and HANDLE.fullmatch(route[0]):
        return route[0].casefold()
    return None


class PublisherLinks(HTMLParser):
    def __init__(self):
        super().__init__()
        self.landmarks = []
        self.links = {}
        self.named_links = {}
        self.anchor = None

    def handle_starttag(self, tag, attrs):
        if tag in IDENTITY_TAGS:
            self.landmarks.append(tag)
        if tag != "a":
            return
        attrs = dict(attrs)
        href = attrs.get("href") or ""
        ident = youtube_identity(href)
        if not ident:
            self.anchor = None
            return
        parsed = urlsplit(href)
        link = "https://" + parsed.hostname + parsed.path
        if self.landmarks or "me" in (attrs.get("rel") or "").lower().split():
            self.links[ident] = link
        self.anchor = (ident, link, attrs.get("aria-label") or "", [])

    def handle_data(self, data):
        if self.anchor:
            self.anchor[3].append(data)

    def handle_endtag(self, tag):
        if tag == "a" and self.anchor:
            ident, link, label, fragments = self.anchor
            for name in {normalized_name(label), normalized_name("".join(fragments))} - {""}:
                if len(name) <= 120:
                    self.named_links.setdefault(name, {})[ident] = link
            self.anchor = None
        if tag in self.landmarks:
            index = len(self.landmarks) - 1 - self.landmarks[::-1].index(tag)
            del self.landmarks[index:]


try:
    from .youtube_live_sports import calendar_signals
except ImportError:
    from youtube_live_sports import calendar_signals


DIRECTORY_URL = "https://iptv-org.github.io/api/channels.json"
WIKIDATA_URL = "https://query.wikidata.org/sparql"
DIRECTORY_TTL = 7
DIRECTORY_SITE_LIMIT = 240
INDEPENDENT_RULE = "independent_directory_and_official_site_youtube_identity_v1"


def website(url):
    """Keep only an HTTPS publisher origin; discard paths and user-supplied query data."""
    try:
        if safe_url(url) and urlsplit(url).hostname not in YOUTUBE_HOSTS | {"youtu.be"}:
            return "https://" + urlsplit(url).hostname + "/"
    except ValueError:
        pass
    return None


def directory_sites(now, previous, profiles, countries, *, fetch=None):
    day = now.date().toordinal()
    state = {**previous, "sites": {url: entry for url, entry in previous.get("sites", {}).items()
                                   if 0 <= day - entry["directory_day"] < DIRECTORY_TTL}}
    if not fetch or state.get("attempt_day") == day:
        return state
    state["attempt_day"] = day
    try:
        rows = json.loads(fetch(DIRECTORY_URL, 24_000_000))
        if not isinstance(rows, list):
            raise ValueError("Invalid station directory")
    except (OSError, ValueError, TimeoutError) as exc:
        return {**state, "status": type(exc).__name__}

    domains = {host for profile in profiles.values() for host in profile.get("candidate_domains", [])}
    groups = {}
    prioritized = {}
    for row in rows:
        if not isinstance(row, dict) or row.get("is_nsfw") is True:
            continue
        code, name, url = row.get("country"), row.get("name"), website(row.get("website"))
        if code not in countries or not isinstance(name, str) or not name.strip() or not url:
            continue
        entry = {"id": str(row.get("id") or "")[:120], "code": code, "publisherName": name[:120],
                 "directory_day": day, "directory_source": DIRECTORY_URL}
        groups.setdefault(code, {}).setdefault(url, entry)
        if domain(url) in domains:
            prioritized.setdefault(url, entry)
    # Rotate both the market and the station inside it. Station pages are leads,
    # and cannot qualify without an exact YouTube match on the publisher page.
    markets = sorted(groups)
    offset = (day * 20) % len(markets) if markets else 0
    cohort = (markets[offset:] + markets[:offset])[:20]
    selected = dict(list(prioritized.items())[:60])
    for code in cohort:
        stations = sorted(groups[code].items())
        start = (day * 2) % len(stations)
        selected.update((stations[start:] + stations[:start])[:2])
    retained = {**state["sites"], **selected}
    kept = sorted(retained.items(), key=lambda pair: pair[1]["directory_day"], reverse=True)
    return {**state, "status": "REACHABLE", "markets": cohort, "sites": dict(kept[:DIRECTORY_SITE_LIMIT])}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, url):
        return None


def fetch_entity_index(url, limit):
    target = urlsplit(url)
    if url.split("?",1)[0] != WIKIDATA_URL or len(url) > 7500:
        raise ValueError("Unexpected entity index URL")
    request = Request(WIKIDATA_URL, data=target.query.encode("ascii"),
                      headers={"User-Agent":"StreamNow-Publisher-Discovery/1.0 (+https://streamnow-2o1.pages.dev/)",
                               "Accept":"application/sparql-results+json",
                               "Content-Type":"application/x-www-form-urlencoded"})
    with build_opener(NoRedirect()).open(request, timeout=12) as response:
        raw = response.read(limit+1)
        if len(raw)>limit:
            raise ValueError("Entity index response exceeds limit")
        return raw


def entity_sites(now, previous, channels, *, fetch=None):
    day = now.date().toordinal()
    state = {**previous, "sites": {url: entry for url, entry in previous.get("sites", {}).items()
                                   if 0 <= day - entry["directory_day"] < DIRECTORY_TTL}}
    if not fetch or state.get("attempt_day") == day:
        return state
    state["attempt_day"] = day
    targets = " ".join(json.dumps(channel) for channel in sorted(channels)[:100] if CHANNEL.fullmatch(channel))
    query = f"""
        SELECT ?entity ?channel ?site WHERE {{
          {{ VALUES ?channel {{ {targets} }}
             ?entity wdt:P2397 ?channel; wdt:P856 ?site. }}
          UNION
          {{ SELECT ?entity ?channel ?site WHERE {{
               ?entity wdt:P2397 ?channel; wdt:P856 ?site.
             }} ORDER BY ?entity ?channel ?site LIMIT 30 OFFSET {(day % 64) * 30} }}
        }}
    """
    try:
        url = WIKIDATA_URL + "?" + urlencode({"format":"json", "query":query})
        rows = json.loads(fetch(url, 600_000))["results"]["bindings"]
        if not isinstance(rows, list):
            raise ValueError("Invalid entity index")
    except (OSError, ValueError, TimeoutError, KeyError) as exc:
        return {**state, "status": type(exc).__name__}

    selected = {}
    for row in rows[:150]:
        if not isinstance(row,dict):
            continue
        ident = row.get("channel",{}).get("value","")
        entity = row.get("entity",{}).get("value","")
        official = website(row.get("site",{}).get("value"))
        if official and CHANNEL.fullmatch(ident) and re.fullmatch(r"https?://www.wikidata.org/entity/Q[1-9][0-9]*",entity):
            entry = selected.setdefault(official, {"id":entity, "directory_day":day,
                                                   "directory_source":WIKIDATA_URL, "entity_channels":{}})
            entry["entity_channels"][ident]=entity
    retained = {**state["sites"], **selected}
    kept = sorted(retained.items(), key=lambda pair: pair[1]["directory_day"], reverse=True)
    return {**state, "status":"REACHABLE", "sites":dict(kept[:DIRECTORY_SITE_LIMIT])}


def discovery_sites(directory, entities, editorial):
    sites = {**directory, **editorial}
    for url, entry in entities.items():
        sites[url] = {**entry, **sites.get(url,{}), "entity_channels":entry["entity_channels"],
                      "entity_day":entry["directory_day"]}
    return sites


def fetch_publisher(url):
    # Pin public DNS results to the TLS connection. Learned publisher sites
    # must never redirect a runner to a private service or inherit credentials.
    original = domain(url)
    for _ in range(3):
        if not safe_url(url) or domain(url) != original:
            raise ValueError("Unsafe publisher site")
        parsed = urlsplit(url)
        hostname = parsed.hostname
        addresses = {entry[4][0] for entry in socket.getaddrinfo(hostname, 443, type=socket.SOCK_STREAM)}
        if not addresses or any(not ipaddress.ip_address(addr).is_global for addr in addresses):
            raise ValueError("Nonpublic publisher address")
        def connect(_address, timeout, source_address):
            # Prefer IPv4 on runners that only have IPv4 egress.
            for addr in sorted(addresses, key=lambda value: (":" in value, value))[:2]:
                try:
                    return socket.create_connection((addr, 443), timeout, source_address)
                except OSError as exc:
                    last_error = exc
            raise last_error
        connection = HTTPSConnection(hostname, timeout=5)
        connection._create_connection = connect
        try:
            path = parsed.path or "/"
            if parsed.query:
                path += "?" + parsed.query
            connection.request("GET", path, headers={"User-Agent": "StreamNow-Publisher-Discovery",
                                                     "Accept": "text/html"})
            with connection.getresponse() as response:
                if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                    url = urljoin(url, response.getheader("Location"))
                    continue
                content_type = (response.getheader("Content-Type") or "").split(";")[0].strip().lower()
                if response.status != 200 or content_type not in {"text/html", "application/xhtml+xml"}:
                    raise ValueError("Publisher did not return HTML")
                return response.read(1_500_000)
        finally:
            connection.close()
    raise ValueError("Too many publisher redirects")


def prequalification_leads(now, pages, sites, profiles, attempted):
    day = now.date().toordinal()
    known = profiles.keys() | {row.get("handle") for row in profiles.values()}
    queue = {}
    for url, page in pages.items():
        if url not in sites or not 0 <= day - page["day"] < 7:
            continue
        identities = page.get("links", {}).keys() | page.get("named_links", {}).keys()
        if identities:
            identities |= sites[url].get("entity_channels", {}).keys()
        for identity in identities:
            if identity not in known and day - attempted.get(identity, 0) >= 7:
                queue.setdefault(identity, page["day"])
    return sorted(queue, key=lambda ident: (queue[ident], ident))[:6]


def profile_evidence(snippet, trusted_domains):
    custom = snippet.get("customUrl", "")
    hosts = set()
    for url in re.findall(r'(?<![\w.])(?:https://|www\.)[^\s<>"\]\)]+', snippet.get("description", "")):
        url = url.rstrip(".,!?")
        if url.startswith("www."):
            url = "https://" + url
        try:
            if website(url):
                hosts.add(domain(url))
        except ValueError:
            continue
    return {"publisher_domains": sorted(hosts & trusted_domains),
            "candidate_domains": sorted(hosts)[:12],
            "title": normalized_name(snippet.get("title", "")),
            "handle": custom.casefold() if HANDLE.fullmatch(custom) else None}


def qualify(now, profiles, previous, sites, *, fetch=None, limit=10, active_channels=None):
    """Refresh publisher pages in rotation and recompute matches from current evidence."""
    day = now.date().toordinal()
    cache = {url: snapshot for url, snapshot in previous.items() if url in sites}
    active = profiles.keys() if active_channels is None else active_channels
    target_hosts = {host for channel in active for host in profiles.get(channel, {}).get(
        "candidate_domains", profiles.get(channel, {}).get("publisher_domains", []))}
    active_names = {profiles[channel].get("title") for channel in active if channel in profiles} - {None, ""}
    names = {url: normalized_name(entry.get("publisherName", "")) for url, entry in sites.items()}

    def due(url):
        snapshot = cache.get(url, {})
        interval = 7 if (snapshot.get("links") or snapshot.get("named_links")) and not sites[url].get("sport") else 1
        return day - snapshot.get("day", 0) >= interval

    checked = []
    if fetch:
        expired = sorted((url for url in sites if due(url)), key=lambda url: cache.get(url, {}).get("day", 0))
        priority = [url for url in expired if names[url] in active_names or domain(url) in target_hosts]
        independent = [url for url in expired if sites[url].get("directory_source")]
        sports = [url for url in expired if sites[url].get("sport")]
        batch = list(dict.fromkeys(sports[:limit // 4] + priority[:limit // 3] + independent[:limit // 4] + expired))[:limit]

        def inspect(url):
            try:
                parser = PublisherLinks()
                html = fetch(url).decode("utf-8", "replace")
                parser.feed(html)
                named_links = parser.named_links.get(names[url], {})
                return {"day": day, "checked_at": now.isoformat(), "status": "REACHABLE",
                        "links": parser.links, "named_links": named_links, "publisher_name": names[url],
                        **({"sports_calendar":calendar_signals(html)} if sites[url].get("sport") else {})}
            except (OSError, ValueError, TimeoutError, HTTPException) as exc:
                return {"day": day, "checked_at": now.isoformat(), "status": type(exc).__name__, "links": {}}

        with ThreadPoolExecutor(max_workers=5) as pool:
            for url, snapshot in zip(batch, pool.map(inspect, batch)):
                cache[url] = snapshot
                checked.append({"url": url, "country": sites[url].get("code"),
                                "status": snapshot["status"], "identity_links": len(snapshot["links"].keys() | snapshot.get("named_links", {}).keys())})

    by_domain = {}
    by_name = {}
    by_entity = {}
    for url, snapshot in cache.items():
        if not due(url):
            if snapshot.get("links"):
                by_domain.setdefault(domain(url), []).append((url, snapshot))
            for channel in sites[url].get("entity_channels", {}):
                if snapshot.get("links"):
                    by_entity.setdefault(channel, []).append((url, snapshot))
            if names[url] and (snapshot.get("links") or snapshot.get("named_links")):
                by_name.setdefault(names[url], []).append((url, snapshot))

    verified = {}
    for channel, profile in profiles.items():
        matches = {}
        observations = [
            (url, snapshot, snapshot["links"], CROSS_LINK_RULE)
            for host in profile.get("candidate_domains", profile.get("publisher_domains", []))
            for url, snapshot in by_domain.get(host, [])
        ]
        for url, snapshot in by_name.get(profile.get("title"), []):
            links = dict(snapshot.get("links", {}))
            if snapshot.get("publisher_name") == names[url]:
                links.update(snapshot.get("named_links", {}))
            observations.append((url, snapshot, links, PUBLISHER_NAME_RULE))
        observations.extend((url, snapshot, snapshot["links"], INDEPENDENT_RULE)
                            for url, snapshot in by_entity.get(channel, []))
        for url, snapshot, links, rule in observations:
            link = links.get(channel) or links.get(profile.get("handle"))
            if link:
                entry=sites[url]
                entity=entry.get("entity_channels",{}).get(channel)
                if entity:
                    directory_proof={"directory_source":WIKIDATA_URL,"directory_entry":entity,
                                     "directory_day":entry["entity_day"]}
                elif entry.get("directory_source"):
                    directory_proof={key:entry.get(source) for key,source in
                                     (("directory_source","directory_source"),("directory_entry","id"),
                                      ("directory_day","directory_day"))}
                else:
                    directory_proof={}
                if directory_proof:
                    rule=INDEPENDENT_RULE
                matches.setdefault(url, {"publisher_site": url, "publisher_domain": domain(url),
                                         "youtube_url": link, "channel_id": channel,
                                         "checked_at": snapshot["checked_at"],
                                         "profile_checked_at": profile.get("checked_at"),
                                         "criteria": rule, "distribution_rights": "UNVERIFIED",
                                         **directory_proof})
        if matches:
            verified[channel] = [matches[url] for url in sorted(matches)]
    return verified, cache, checked
