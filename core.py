"""Shared helpers: polite HTTP session, common title schema, JSON-LD / meta extraction, sitemaps."""
import html
import json
import logging
import random
import re
import threading
import time

import requests

log = logging.getLogger("meta")
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")


class HttpError(RuntimeError):
    """The server answered with a definitive, unexpected HTTP status."""

    def __init__(self, msg, status=None):
        super().__init__(msg)
        self.status = status


class TransientError(RuntimeError):
    """Network trouble or a busy/failing server after all retries: says nothing about the title, so a source must let
    it through (the saved file is kept and the title retried later) instead of saving the title without that part."""


GONE = (400, 404, 410)  # "this item does not exist / is not offered"; anything else but 200 is a failure


def need_ok(r, what="", gone=GONE):
    """True = usable answer, False = the item does not exist; raises for everything else (403 block, 406, ...)."""
    if r.status_code == 200:
        return True
    if r.status_code in gone:
        return False
    raise HttpError("%s HTTP %s" % (what, r.status_code) if what else "HTTP %s" % r.status_code, r.status_code)


class Http:
    """requests.Session with a minimum interval between calls, retries and exponential backoff.
    impersonate='chrome' (etc.) uses curl_cffi's browser TLS/HTTP2 fingerprint when that package is installed:
    some edges answer plain requests with HTTP 403 regardless of headers and only serve a real browser handshake."""

    def __init__(self, min_interval=0.4, lang="ar-SA,ar;q=0.9,en;q=0.6", timeout=30, headers=None, impersonate=None):
        curl_requests = None
        if impersonate:
            try:
                from curl_cffi import requests as curl_requests
            except ImportError:
                curl_requests = None
        if curl_requests is not None:
            self.s = curl_requests.Session(impersonate=impersonate)
            self._net_errors = (curl_requests.RequestsError, OSError)
        else:
            self.s = requests.Session()
            self._net_errors = (requests.RequestException, OSError)
        if not curl_requests:
            self.s.headers.update({"User-Agent": UA})
        self.s.headers.update({"Accept-Language": lang,
                               "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8"})
        if headers:
            self.s.headers.update(headers)
        import os
        self.min_interval = min_interval * float(os.environ.get("INTERVAL_SCALE", "1"))
        self.timeout = timeout
        self._lock, self._last = threading.Lock(), 0.0

    def _wait(self):
        with self._lock:
            d = self._last + self.min_interval - time.time()
            if d > 0:
                time.sleep(d)
            self._last = time.time()

    def get(self, url, tries=4, **kw):
        kw.setdefault("timeout", self.timeout)
        last = None
        for a in range(tries):
            self._wait()
            try:
                r = self.s.get(url, **kw)
                if r.status_code in (429, 500, 502, 503, 504):
                    last = "HTTP %s" % r.status_code
                    time.sleep(min(60, 2 ** (a + 1)) + random.random())
                    continue
                if r.encoding is None or r.encoding.lower() == "iso-8859-1":
                    r.encoding = "utf-8"
                return r
            except self._net_errors as e:
                last = repr(e)
                time.sleep(2 ** (a + 1))
        raise TransientError("GET %s failed: %s" % (url, last))

    def text(self, url, **kw):
        r = self.get(url, **kw)
        if r.status_code != 200:
            raise HttpError("GET %s -> HTTP %s" % (url, r.status_code), r.status_code)
        return r.text

    def json(self, url, **kw):
        r = self.get(url, **kw)
        if r.status_code != 200:
            raise HttpError("GET %s -> HTTP %s %s" % (url, r.status_code, r.text[:150]), r.status_code)
        return r.json()


def new_title(platform, tid, url, **kw):
    """Common schema used by every platform."""
    t = {"platform": platform, "id": str(tid), "url": url, "type": None,
         "title": {"ar": None, "en": None}, "description": {"ar": None, "en": None},
         "poster": None, "backdrop": None, "year": None, "genres": [],
         "seasons_count": None, "episodes_count": None, "seasons": [],
         "cast": [], "crew": [], "source": None}
    t.update(kw)
    return t


def episode(number=None, title=None, description=None, thumbnail=None, url=None, duration=None,
            air_date=None, id=None, **kw):
    e = {"number": number, "id": str(id) if id is not None else None, "title": title, "description": description,
         "thumbnail": thumbnail, "url": url, "duration_sec": duration, "air_date": air_date}
    e.update(kw)
    return e


def finalize(t):
    """Fill derived counts and drop empty dict values."""
    if t["seasons"]:
        t["seasons_count"] = t["seasons_count"] or len(t["seasons"])
        n = sum(len(s.get("episodes") or []) for s in t["seasons"])
        if n:
            t["episodes_count"] = max(n, t["episodes_count"] or 0)
    for k in ("title", "description"):
        for lang in list(t[k]):
            if isinstance(t[k][lang], str):
                t[k][lang] = html.unescape(t[k][lang]).strip() or None
    return t


# ----------------------------------------------------------------- page parsing
LD_RE = re.compile(r'<script[^>]*application/ld\+json[^>]*>(.*?)<\/script>', re.S | re.I)


def json_ld(page):
    out = []
    for raw in LD_RE.findall(page):
        try:
            d = json.loads(raw.strip())
        except ValueError:
            continue
        for x in (d if isinstance(d, list) else d.get("@graph", [d]) if isinstance(d, dict) else []):
            if isinstance(x, dict):
                out.append(x)
    return out


def meta(page, name):
    for pat in (r'<meta[^>]+(?:property|name)="%s"[^>]+content="([^"]*)"' % re.escape(name),
                r'<meta[^>]+content="([^"]*)"[^>]+(?:property|name)="%s"' % re.escape(name)):
        m = re.search(pat, page, re.I)
        if m:
            return html.unescape(m.group(1)).replace("&#x2F;", "/").strip() or None
    return None


def _img(v):
    if isinstance(v, list):
        v = v[0] if v else None
    if isinstance(v, dict):
        v = v.get("url") or v.get("contentUrl")
    if isinstance(v, str) and v.startswith("//"):
        v = "https:" + v
    return v or None


def _people(v):
    out = []
    for p in (v if isinstance(v, list) else [v] if v else []):
        n = p.get("name") if isinstance(p, dict) else p
        if n:
            out.append(str(n))
    return out


MAIN_TYPES = ("TVSeries", "Movie", "TVSeason", "VideoObject", "TVEpisode", "CreativeWorkSeries")


def from_page(t, page, lang="ar"):
    """Fill title fields from JSON-LD + OpenGraph. Returns the main JSON-LD node (or {})."""
    lds = [x for x in json_ld(page) if x.get("@type") in MAIN_TYPES]
    ld = lds[0] if lds else {}
    typ = ld.get("@type")
    if typ in ("TVSeries", "TVSeason", "CreativeWorkSeries"):
        t["type"] = t["type"] or "series"
    elif typ == "Movie":
        t["type"] = t["type"] or "movie"
    t["title"][lang] = t["title"][lang] or ld.get("name") or meta(page, "og:title")
    t["description"][lang] = t["description"][lang] or ld.get("description") or meta(page, "og:description") \
        or meta(page, "description")
    t["poster"] = t["poster"] or _img(ld.get("image")) or _img(ld.get("thumbnailUrl")) or meta(page, "og:image")
    g = ld.get("genre")
    if g and not t["genres"]:
        t["genres"] = g if isinstance(g, list) else [g]
    for k in ("numberOfSeasons", "numberOfEpisodes"):
        v = ld.get(k)
        try:
            v = int(v)
        except (TypeError, ValueError):
            v = None
        if v:
            t["seasons_count" if k == "numberOfSeasons" else "episodes_count"] = v
    yr = str(ld.get("dateCreated") or ld.get("datePublished") or ld.get("startDate") or ld.get("uploadDate") or "")[:4]
    if yr.isdigit():
        t["year"] = t["year"] or int(yr)
    if not t["cast"]:
        t["cast"] = [{"name": n} for n in _people(ld.get("actor") or ld.get("actors"))]
    if not t["crew"]:
        t["crew"] = [{"name": n, "job": "Director"} for n in _people(ld.get("director"))] + \
                    [{"name": n, "job": "Creator"} for n in _people(ld.get("creator"))]
    ld_seasons(t, ld)
    return ld


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def ld_seasons(t, ld):
    """Fill t['seasons'] from schema.org containsSeason / episode lists when the page publishes them."""
    if t["seasons"] or not isinstance(ld, dict):
        return
    seasons = ld.get("containsSeason") or []
    if isinstance(seasons, dict):
        seasons = [seasons]
    if not seasons and ld.get("episode"):
        seasons = [{"seasonNumber": 1, "episode": ld.get("episode")}]
    for i, s in enumerate(seasons):
        if not isinstance(s, dict):
            continue
        eps = s.get("episode") or s.get("episodes") or []
        if isinstance(eps, dict):
            eps = [eps]
        out = []
        for j, e in enumerate(eps):
            if not isinstance(e, dict):
                continue
            out.append(episode(number=_int(e.get("episodeNumber")) or j + 1, title=e.get("name"),
                               description=e.get("description"), url=e.get("url"),
                               thumbnail=_img(e.get("image")) or _img(e.get("thumbnailUrl")),
                               air_date=e.get("datePublished") or e.get("uploadDate")))
        t["seasons"].append({"number": _int(s.get("seasonNumber")) or i + 1, "id": None, "title": s.get("name"),
                             "episodes": out, "episodes_count": _int(s.get("numberOfEpisodes")) or len(out) or None})


# ----------------------------------------------------------------- sitemaps
LOC_RE = re.compile(r"<loc>\s*(?:<!\[CDATA\[)?\s*([^<\s\]]+)", re.I)


def sitemap_urls(http, url, depth=0, max_maps=200, _seen=None, shuffle=False):
    """Yield every <loc> page URL reachable from a sitemap (index files are followed, lazily)."""
    _seen = _seen if _seen is not None else set()
    if url in _seen or len(_seen) >= max_maps:
        return
    _seen.add(url)
    r = http.get(url)
    if r.status_code != 200:
        raise HttpError("sitemap %s -> HTTP %s" % (url, r.status_code), r.status_code)
    raw = r.content
    if raw[:2] == b"\x1f\x8b":
        import gzip
        raw = gzip.decompress(raw)
    body = raw.decode("utf-8", "replace")
    locs = [html.unescape(x) for x in LOC_RE.findall(body)]
    if "<sitemapindex" in body[:2000] and depth < 3:
        if shuffle:
            random.shuffle(locs)
        failed = []
        for l in locs:
            try:
                yield from sitemap_urls(http, l, depth + 1, max_maps, _seen, shuffle)
            except Exception as e:  # noqa: BLE001
                log.warning("sitemap %s failed: %s", l, e)
                if getattr(e, "status", None) not in (404, 410):  # a removed child map is not a failure
                    failed.append("%s: %s" % (l, e))
        if failed:  # after the readable maps were listed: tell the caller that the list is incomplete
            raise TransientError("%d child sitemap(s) failed, first: %s" % (len(failed), failed[0]))
        return
    yield from locs
