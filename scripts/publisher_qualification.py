"""Match YouTube identities against publisher-owned sites in the editorial directory."""
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
import re
from urllib.parse import unquote, urlsplit
from urllib.request import Request, build_opener

try:
    from .global_channel_discovery import SafeRedirect, safe_url
except ImportError:
    from global_channel_discovery import SafeRedirect, safe_url

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com"}
CHANNEL = re.compile(r"UC[A-Za-z0-9_-]{22}")
HANDLE = re.compile(r"@[^\s/?#%\\@]{3,30}")
IDENTITY_TAGS = {"header", "footer", "nav"}
RULE = "official_site_identity_link_and_channel_site_match_v1"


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

    def handle_starttag(self, tag, attrs):
        if tag in IDENTITY_TAGS:
            self.landmarks.append(tag)
        if tag != "a":
            return
        attrs = dict(attrs)
        if self.landmarks or "me" in (attrs.get("rel") or "").lower().split():
            href = attrs.get("href") or ""
            ident = youtube_identity(href)
            if ident:
                parsed = urlsplit(href)
                self.links[ident] = "https://" + parsed.hostname + parsed.path

    def handle_endtag(self, tag):
        if tag in self.landmarks:
            index = len(self.landmarks) - 1 - self.landmarks[::-1].index(tag)
            del self.landmarks[index:]


class PublisherRedirect(SafeRedirect):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if domain(req.full_url) != domain(newurl):
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_publisher(url):
    if not safe_url(url, resolve=True):
        raise ValueError("Unsafe publisher site")
    req = Request(url, headers={"User-Agent": "StreamNow-Publisher-Discovery", "Accept": "text/html"})
    with build_opener(PublisherRedirect()).open(req, timeout=8) as response:
        if response.headers.get_content_type() not in ("text/html", "application/xhtml+xml"):
            raise ValueError("Publisher page is not HTML")
        raw = response.read(1_500_001)
        if len(raw) > 1_500_000:
            raise ValueError("Publisher page is too large")
        return raw


def profile_evidence(snippet, trusted_domains):
    custom = snippet.get("customUrl", "")
    hosts = set()
    for url in re.findall(r'https://[^\s<>"\]\)]+', snippet.get("description", "")):
        url = url.rstrip(".,!?")
        try:
            if safe_url(url) and domain(url) in trusted_domains:
                hosts.add(domain(url))
        except ValueError:
            continue
    return {"publisher_domains": sorted(hosts),
            "handle": custom.casefold() if HANDLE.fullmatch(custom) else None}


def qualify(now, profiles, previous, sites, *, fetch=None, limit=10, active_channels=None):
    """Refresh publisher pages in rotation and recompute matches from current evidence."""
    day = now.date().toordinal()
    cache = {url: snapshot for url, snapshot in previous.items() if url in sites}
    active = profiles.keys() if active_channels is None else active_channels
    target_hosts = {host for channel in active for host in profiles.get(channel, {}).get("publisher_domains", [])}

    def due(url):
        snapshot = cache.get(url, {})
        interval = 7 if snapshot.get("links") else 1
        return day - snapshot.get("day", 0) >= interval

    checked = []
    if fetch:
        expired = sorted((url for url in sites if due(url)), key=lambda url: cache.get(url, {}).get("day", 0))
        priority = [url for url in expired if domain(url) in target_hosts]
        batch = list(dict.fromkeys(priority[:limit // 2] + expired))[:limit]

        def inspect(url):
            try:
                parser = PublisherLinks()
                parser.feed(fetch(url).decode("utf-8", "replace"))
                return {"day": day, "checked_at": now.isoformat(), "status": "REACHABLE", "links": parser.links}
            except (OSError, ValueError, TimeoutError) as exc:
                return {"day": day, "checked_at": now.isoformat(), "status": type(exc).__name__, "links": {}}

        with ThreadPoolExecutor(max_workers=5) as pool:
            for url, snapshot in zip(batch, pool.map(inspect, batch)):
                cache[url] = snapshot
                checked.append({"url": url, "country": sites[url].get("code"),
                                "status": snapshot["status"], "identity_links": len(snapshot["links"])})

    by_domain = {}
    for url, snapshot in cache.items():
        if snapshot.get("links") and not due(url):
            by_domain.setdefault(domain(url), []).append((url, snapshot))

    verified = {}
    for channel, profile in profiles.items():
        matches = []
        for host in profile.get("publisher_domains", []):
            for url, snapshot in by_domain.get(host, []):
                official_link = snapshot["links"].get(channel) or snapshot["links"].get(profile.get("handle"))
                if official_link:
                    matches.append({"publisher_site": url, "publisher_domain": host,
                                    "youtube_url": official_link, "channel_id": channel,
                                    "checked_at": snapshot["checked_at"], "profile_checked_at": profile.get("checked_at"),
                                    "criteria": RULE,
                                    "distribution_rights": "UNVERIFIED"})
        if matches:
            verified[channel] = sorted(matches, key=lambda match: match["publisher_site"])
    return verified, cache, checked
