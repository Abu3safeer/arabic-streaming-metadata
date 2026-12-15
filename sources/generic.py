"""Generic source: public sitemap -> public title page -> JSON-LD + OpenGraph metadata.

Used for platforms whose title pages are server-rendered with schema.org / OpenGraph data. Gives the title
URL, name, description, poster and (when the page publishes them) season/episode counts and cast.
"""
import re

from core import Http, new_title, from_page, sitemap_urls, finalize

CONFIGS = {
    # code: sitemaps, regex (group 1 = id), url rewrite, notes
    "STARZ": {"sitemaps": ["https://starzplay.com/tv-shows-sitemap-ar.xml", "https://starzplay.com/movies-sitemap-ar.xml"],
              "re": r"starzplay\.com/ar/(?:[^/]+/)?(?:series|movies?)/[^/]+/(\d+)"},
    "YANGO": {"sitemaps": ["https://play.yango.com/sitemap.xml"], "re": r"/ar/movies/film/([0-9a-f]{32})"},
    "WCHT": {"sitemaps": ["https://www.watchit.com/watch-assets/sitemaps/series.xml",
                          "https://www.watchit.com/watch-assets/sitemaps/movie.xml",
                          "https://www.watchit.com/watch-assets/sitemaps/show.xml"],
             "re": r"watchit\.com/watch/ar/[^/]+/[^/]+/((?:series|movie|show)-\d+)"},
    "NP": {"sitemaps": ["https://noorplay.com/sitemap.xml"], "re": r"noorplay\.com/(?:en|ar)/(?:show|movie)/(\d+)",
           "rewrite": ("/en/", "/ar/")},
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


POST = {"TOD": _tod_portrait, "YANGO": _yango_portrait, "STARZ": _starz_portrait}


class GenericSource:
    SCHEMA = 2

    def __init__(self, code):
        self.code, self.cfg = code, CONFIGS[code]
        self.http = Http(min_interval=self.cfg.get("interval", 0.5),
                         headers=BROWSER_HEADERS if self.cfg.get("browser") else None)

    def list_titles(self):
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
