"""Generic source: public sitemap -> public title page -> JSON-LD + OpenGraph metadata.

Used for platforms whose title pages are server-rendered with schema.org / OpenGraph data. Gives the title
URL, name, description, poster and (when the page publishes them) season/episode counts and cast.
"""
import atexit
import base64
import html
import json
import os
import re
import threading

from core import Http, new_title, from_page, sitemap_urls, finalize

CONFIGS = {
    # code: sitemaps, regex (group 1 = id), url rewrite, notes
    "STARZ": {"sitemaps": ["https://starzplay.com/tv-shows-sitemap-ar.xml", "https://starzplay.com/movies-sitemap-ar.xml"],
              "re": r"starzplay\.com/ar/(?:[^/]+/)?(?:series|movies?)/[^/]+/(\d+)"},
    "YANGO": {"sitemaps": ["https://play.yango.com/sitemap.xml"], "re": r"/ar/movies/film/([0-9a-f]{32})"},
    "WCHT": {"sitemaps": ["https://www.watchit.com/watch-assets/sitemaps/series.xml",
                          "https://www.watchit.com/watch-assets/sitemaps/movie.xml",
                          "https://www.watchit.com/watch-assets/sitemaps/show.xml"],
             "re": r"watchit\.com/watch/ar/[^/]+/[^/]+/((?:series|movie|show)-\d+)", "schema": 3},
    "NP": {"sitemaps": ["https://noorplay.com/sitemap.xml"], "re": r"noorplay\.com/(?:en|ar)/(?:show|movie)/(\d+)",
           "rewrite": ("/en/", "/ar/"), "harvest_pages": [
               "https://noorplay.com/ar", "https://noorplay.com/ar/kids",
               "https://noorplay.com/ar/%D9%85%D8%B3%D9%84%D8%B3%D9%84%D8%A7%D8%AA/371",
               "https://noorplay.com/ar/%D8%A3%D9%81%D9%84%D8%A7%D9%85/372",
               "https://noorplay.com/ar/%D8%B9%D8%B1%D9%88%D8%B6-%D8%AA%D9%84%D9%81%D8%B2%D9%8A%D9%88%D9%86%D9%8A%D8%A9/373",
               "https://noorplay.com/ar/%D8%A3%D8%B7%D9%81%D8%A7%D9%84/381"], "schema": 3},
    "TOD": {"sitemaps": ["https://www.tod.tv/sitemap-ar-series.xml", "https://www.tod.tv/sitemap-ar-movies.xml",
                         "https://www.tod.tv/sitemap-ar-kids.xml"],
            "re": r"tod\.tv/ar/(?:series|movies?)/[^?#]*?-(\d+)/?(?:[?#]|$)", "browser": True},
}

BROWSER_HEADERS = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                   "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "none",
                   "Sec-Fetch-User": "?1", "Upgrade-Insecure-Requests": "1",
                   "sec-ch-ua": '"Chromium";v="131", "Not_A Brand";v="24"', "sec-ch-ua-mobile": "?0",
                   "sec-ch-ua-platform": '"Windows"'}


def _tod_portrait(t, page):
    """TOD's ld image is a landscape rendition of a portrait crop; the resizer path segment sets the output size."""
    u = t["poster"] or ""
    n = re.sub(r"/\d+(?:\.\d+)?x\d+(?:\.\d+)?/([^/]+)$", r"/400x600/\1", u)
    if n != u:
        t["backdrop"], t["poster"] = u, n


def _yango_portrait(t, page):
    """Yango publishes the vertical poster as an avatars base URL; the landscape one stays as backdrop."""
    m = re.search(r'"posters":\{"vertical":\{"avatarsUrl":"(?:https?:)?(//[^"]+)"', page)
    if m:
        t["backdrop"], t["poster"] = t["poster"], "https:" + m.group(1) + "/600x900"


def _starz_portrait(t, page):
    """STARZPLAY's CDN serves <asset>-portrait-poster-v2.jpg next to the <asset>-hero-main-v2-ar.jpg used by og:image."""
    u = t["poster"] or ""
    if "-hero-main-v2-" in u:
        u = u.replace("http://", "https://")
        t["backdrop"], t["poster"] = u, re.sub(r"-hero-main-v2-[a-z]+\.jpg$", "-portrait-poster-v2.jpg", u)


def _wcht_portrait(t, page):
    """Watch It's title page serves a portrait rendition (1284x1716) of the key art to phones via <picture><source>."""
    m = re.search(r'<source media="\(max-width: 550px\)"[^>]*?(?:lazyload|srcset)="(https://[^"]+)"', html.unescape(page))
    if m:
        t["backdrop"], t["poster"] = t["poster"] or t["backdrop"], m.group(1)


# Noor Play: a title's own page only shows its landscape art, but the show cards of other pages ("related shows",
# home rows) use each show's portrait (640x960). Collected here (show id -> url) and applied on the next fetch.
NP_STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "NP.portraits.json")
NP_CARD = re.compile(r'<a href="https://noorplay\.com/(?:ar|en)/(?:show|movie)/(\d+)/[^"]*"[^>]*>\s*(?:<div[^>]*>\s*)?<img[^>]*?data-src="'
                     r'(https://admango\.cdn\.mangomolo\.com/analytics/uploads/\d+/([A-Za-z0-9=]+)\.(?:jpg|jpeg|png))"')
_np = {"map": None, "lock": threading.Lock(), "dirty": False}


def _np_load():
    if _np["map"] is None:
        try:
            _np["map"] = json.load(open(NP_STATE))
        except (OSError, ValueError):
            _np["map"] = {}
        atexit.register(_np_save)
    return _np["map"]


def _np_save():
    with _np["lock"]:
        if _np["dirty"]:
            json.dump(_np["map"], open(NP_STATE, "w"), sort_keys=True, indent=0)
            _np["dirty"] = False


def _is_portrait_name(b):
    try:
        return base64.b64decode(b + "=" * (-len(b) % 4)).decode().upper().endswith(("_PORTRAIT_SD", "_PORTRAIT_HD", "_PORTRAIT"))
    except Exception:  # noqa: BLE001  (newer uploads use opaque names)
        return False


def _img_size(data):
    """(width, height) from the first bytes of a JPEG or PNG."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    i = 2
    while i + 9 < len(data) and data[:2] == b"\xff\xd8":
        if data[i] != 0xFF:
            i += 1
            continue
        mk = data[i + 1]
        if mk in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7:
            i += 2
            continue
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


def _np_is_portrait(url):
    """Newer uploads have opaque names: check the image's own dimensions (cached in the state file)."""
    dims = _np_load().setdefault("_dims", {})
    if url not in dims:
        try:
            import requests
            r = requests.get(url, headers={"Range": "bytes=0-131071"}, timeout=20)
            wh = _img_size(r.content) if r.status_code in (200, 206) else None
        except Exception:  # noqa: BLE001
            wh = None
        if wh is None:
            return False
        dims[url], _np["dirty"] = list(wh), True
    w, h = dims[url]
    return h > w * 1.2


def np_harvest(page):
    with _np["lock"]:
        m = _np_load()
        for sid, url, name in NP_CARD.findall(page):
            if m.get(sid) == url:
                continue
            if _is_portrait_name(name) or (sid not in m and _np_is_portrait(url)):
                m[sid], _np["dirty"] = url, True


def _np_portrait(t, page):
    np_harvest(page)
    with _np["lock"]:
        p = _np_load().get(t["id"])
    if p:
        t["backdrop"], t["poster"] = t["poster"] or t["backdrop"], p


POST = {"TOD": _tod_portrait, "YANGO": _yango_portrait, "STARZ": _starz_portrait, "WCHT": _wcht_portrait,
        "NP": _np_portrait}


class GenericSource:
    SCHEMA = 2

    def __init__(self, code):
        self.code, self.cfg = code, CONFIGS[code]
        self.SCHEMA = self.cfg.get("schema", GenericSource.SCHEMA)
        self.http = Http(min_interval=self.cfg.get("interval", 0.5),
                         headers=BROWSER_HEADERS if self.cfg.get("browser") else None)

    def list_titles(self):
        for u in self.cfg.get("harvest_pages", []):
            try:
                r = self.http.get(u)
                if r.status_code == 200:
                    np_harvest(r.text)
            except Exception:  # noqa: BLE001
                pass
        seen, rx = set(), re.compile(self.cfg["re"])
        for sm in self.cfg["sitemaps"]:
            for u in sitemap_urls(self.http, sm):
                m = rx.search(u)
                if not m:
                    continue
                tid = m.group(1).replace("/", "-")
                if tid in seen:
                    continue
                seen.add(tid)
                rw = self.cfg.get("rewrite")
                yield tid, u.replace(*rw) if rw else u, None

    def fetch_title(self, tid, url):
        r = self.http.get(url)
        if r.status_code != 200:
            if r.status_code in (404, 410):
                return None
            raise RuntimeError("HTTP %s" % r.status_code)
        t = new_title(self.code, tid, url, source="page-jsonld/og")
        from_page(t, r.text, "ar")
        ph = self.cfg.get("placeholder_img")
        if ph and ph in (t["poster"] or ""):
            t["poster"] = None
            if (t["title"]["ar"] or "").strip() == self.cfg.get("placeholder_title"):
                return None  # broken redirect to the site's generic page
        if self.code in POST:
            POST[self.code](t, r.text)
        if not (t["title"]["ar"] or t["description"]["ar"]):
            raise RuntimeError("no metadata in page (client-side rendered)")
        return finalize(t)
