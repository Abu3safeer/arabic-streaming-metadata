"""OSN+ (Saudi storefront, Arabic): title pages answer HTTP 406 to any scripted client, so this uses the public
video sitemap only: movies get Arabic title, description, artwork, duration, release date and tags (cast + genre).
Series are not included: their sitemap has only URLs, and episode entries carry no link to their series."""
import atexit
import html
import json
import os
import re
import threading

from core import Http, new_title, finalize

SM = "https://osnplus.com/sitemaps/sitemap_ar_sa_movies.xml"
PORTRAITS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "OSN.portraits.json")
# the site rejects default library/browser-impersonating clients with 406 but serves clients that identify themselves
BOT_UA = "ArabicStreamingMetadataBot/1.0 (+https://github.com/Abu3safeer/arabic-streaming-metadata)"
PORTRAIT_RX = re.compile(r"https://osn-artwork\.anghcdn\.co/(portrait_[a-z]+_[A-Z0-9-]+/([A-Za-z0-9-]+)_[A-Za-z0-9]+\.(?:jpg|png))")
CODE_RX = re.compile(r"/([A-Za-z0-9-]+)_[^/_]*$")


def _tag(block, name):
    m = re.search(r"<video:%s>(.*?)</video:%s>" % (name, name), block, re.S)
    return html.unescape(m.group(1)).strip() if m else None


class Source:
    code, name = "OSN", "OSN+"
    SCHEMA = 2

    def __init__(self):
        self.http = Http(min_interval=0.5)
        self.web = Http(min_interval=0.5, headers={"User-Agent": BOT_UA})
        self.cache, self.lock, self.dirty = None, threading.Lock(), 0
        try:
            self.portraits = json.load(open(PORTRAITS))
        except (OSError, ValueError):
            self.portraits = {}
        atexit.register(self._save)

    def _save(self):
        with self.lock:
            if self.dirty:
                os.makedirs(os.path.dirname(PORTRAITS), exist_ok=True)
                json.dump(self.portraits, open(PORTRAITS, "w"), sort_keys=True)
                self.dirty = 0

    def _harvest(self, tid, url):
        """Title page 'similar titles' cards carry other titles' portrait artwork (code -> url)."""
        try:
            r = self.web.get(url)
        except Exception:  # noqa: BLE001  (page not reachable from this network: keep sitemap data)
            return
        if r.status_code != 200:
            return
        found = {c: "https://osn-artwork.anghcdn.co/" + p for p, c in PORTRAIT_RX.findall(r.text)}
        with self.lock:
            new = {k: v for k, v in found.items() if k not in self.portraits}
            self.portraits.update(new)
            self.dirty += len(new)
        if self.dirty > 200:
            self._save()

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
        t["backdrop"] = img
        self._harvest(tid, url)
        code = CODE_RX.search(img or "")
        t["poster"] = self.portraits.get(code.group(1)) if code else None
        t["poster"] = t["poster"] or img  # no portrait published for this title yet: landscape fallback
        d = _tag(b, "duration")
        t["duration_sec"] = int(d) if d and d.isdigit() else None
        pub = _tag(b, "publication_date")
        t["release_date"] = pub
        t["tags"] = [html.unescape(x).strip() for x in re.findall(r"<video:tag>(.*?)</video:tag>", b)]
        return finalize(t)
