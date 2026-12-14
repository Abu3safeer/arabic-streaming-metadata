"""OSN+ (Saudi storefront, Arabic): title pages answer HTTP 406 to any scripted client, so this uses the public
video sitemap only: movies get Arabic title, description, artwork, duration, release date and tags (cast + genre).
Series are not included: their sitemap has only URLs, and episode entries carry no link to their series."""
import html
import re
import threading

from core import Http, new_title, finalize

SM = "https://osnplus.com/sitemaps/sitemap_ar_sa_movies.xml"


def _tag(block, name):
    m = re.search(r"<video:%s>(.*?)</video:%s>" % (name, name), block, re.S)
    return html.unescape(m.group(1)).strip() if m else None


class Source:
    code, name = "OSN", "OSN+"

    def __init__(self):
        self.http = Http(min_interval=0.5)
        self.cache, self.lock = None, threading.Lock()

    def _load(self):
        body = self.http.text(SM)
        out = {}
        for b in body.split("<url>")[1:]:
            m = re.search(r"<loc>(https://osnplus\.com/ar-sa/movie/[^<]*?-(\d+))</loc>", b)
            if not m or "<video:video>" not in b:
                continue
            out[m.group(2)] = (m.group(1), b)
        self.cache = out

    def list_titles(self):
        with self.lock:
            self._load()
        for tid, (url, b) in self.cache.items():
            lm = re.search(r"<lastmod>([^<]+)", b)
            yield tid, url, lm.group(1) if lm else None

    def fetch_title(self, tid, url):
        with self.lock:
            if self.cache is None:
                self._load()
        if tid not in self.cache:
            return None
        url, b = self.cache[tid]
        t = new_title(self.code, tid, url, source="osn-video-sitemap", type="movie")
        t["title"]["ar"], t["description"]["ar"] = _tag(b, "title"), _tag(b, "description")
        img = _tag(b, "thumbnail_loc")
        t["poster"] = t["backdrop"] = img
        d = _tag(b, "duration")
        t["duration_sec"] = int(d) if d and d.isdigit() else None
        pub = _tag(b, "publication_date")
        t["release_date"] = pub
        t["tags"] = [html.unescape(x).strip() for x in re.findall(r"<video:tag>(.*?)</video:tag>", b)]
        return finalize(t)
