"""Alaraby Plus (Arabic): public sitemap of show/movie ids + the website's own data API with the anonymous guest
session every visitor gets (portrait + landscape artwork, genres, rating, seasons with every episode)."""
import io
import re
import threading
import time

import requests
from PIL import Image

from core import UA, Http, new_title, episode, sitemap_urls, finalize

WEB = "https://www.alarabyplus.com"
API = "https://api.alarabyplus.com/"
# public web-client configuration (sent by the site's own JS to every visitor)
KEYS = {"API_KEY": "6ba7b811-9dad-11d1-80b4-00c04fd430c8", "x-api-key": "iams-primary", "x-tenant": "araby",
        "platform": "web", "Accept-Language": "ar"}
RX = re.compile(r"alarabyplus\.com/en/((?:shows|movies)/[0-9a-z]+)")
# Titles whose own platform record carries artwork of a different work (verified against the title page, cast and
# external sources). No genuine portrait is published for them, so the poster is kept empty (backdrop is kept).
BAD_ARTWORK = {
    "shows-6ac1f6bf09e80a49b62e4e2c",  # خريف عمر: poster/backdrop/logo are the artwork of the series "ضحى"
}


def _u(x):
    return (x or {}).get("url") if isinstance(x, dict) else None


def _is_portrait(dims):
    """True only for a real portrait image (height > width, between 1:2 and ~4:5)."""
    if not dims:
        return False
    w, h = dims
    return bool(w and h and h > w and 0.5 <= w / h <= 0.85)


class Source:
    code, name = "ARBY", "Alarabyplus"
    SCHEMA = 2

    def __init__(self):
        self.http = Http(min_interval=0.3)
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Origin": WEB, "Referer": WEB + "/"})
        self.lock, self.session_id, self.ts = threading.Lock(), None, 0
        self._dims = {}

    def _image_dims(self, url):
        """Reads only the first bytes of an image (Range request) to learn its real dimensions; None if unknown."""
        if url in self._dims:
            return self._dims[url]
        dims = None
        for a in range(3):
            try:
                r = self.s.get(url, headers={"Range": "bytes=0-131071", "Accept": "image/*,*/*;q=0.8"}, timeout=25)
                if r.status_code in (200, 206) and r.content:
                    im = Image.open(io.BytesIO(r.content))
                    dims = (im.width, im.height)
                    break
            except Exception:
                time.sleep(1 + a)
        self._dims[url] = dims
        return dims

    def _poster(self, d, fields):
        """First candidate field whose image is verified portrait; never returns a landscape/square image."""
        for k in fields:
            u = _u(d.get(k))
            if u and _is_portrait(self._image_dims(u)):
                return u
        return None

    def list_titles(self):
        seen = set()
        for u in sitemap_urls(self.http, WEB + "/sitemap.xml"):
            m = RX.search(u)
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                yield m.group(1).replace("/", "-"), u.replace("/en/", "/ar/"), None

    def _guest(self, force=False):
        with self.lock:
            if self.session_id and not force and time.time() - self.ts < 1200:
                return
            r = self.s.post(WEB + "/api/auth/guest", json={}, timeout=30)
            self.session_id, self.ts = r.json().get("guestSession"), time.time()

    def _get(self, path):
        self._guest()
        for a in range(3):
            r = self.s.get(API + path, headers={**KEYS, "x-session-id": self.session_id}, timeout=30)
            if r.status_code in (401, 403):
                self._guest(force=True)
                continue
            if r.status_code in (429, 500, 502, 503):
                time.sleep(2 ** (a + 1))
                continue
            return r
        return r

    def fetch_title(self, tid, url):
        kind, oid = tid.split("-", 1)
        ep = "tv-show-details" if kind == "shows" else "movie-details"
        r = self._get("data-source/%s?id=%s&platform=web" % (ep, oid))
        if r.status_code in (400, 404):
            return None
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        data = (r.json().get("result") or {}).get("data") or []
        d = data[0] if data else None
        if not d or not d.get("title"):
            return None
        is_show = kind == "shows"
        t = new_title(self.code, tid, WEB + "/ar/%s/%s" % (kind, d.get("slug") or oid), source="alarabyplus-api",
                      type="series" if is_show else "movie")
        titles = d.get("titles") or {}
        t["title"]["ar"], t["title"]["en"] = d.get("title") or titles.get("ar"), titles.get("en")
        t["description"]["ar"] = d.get("description")
        if tid in BAD_ARTWORK:
            t["poster"] = None
        elif is_show:
            t["poster"] = self._poster(d, ("cardPortraitThumbnail", "mobileCardPortraitThumbnail", "mobileThumbnail"))
        else:
            t["poster"] = self._poster(d, ("imagePortrait", "mobileImagePortrait", "mobileThumbnail"))
        if is_show:
            t["backdrop"] = _u(d.get("thumbnail")) or _u(d.get("featuredThumbnail"))
        else:
            t["backdrop"] = _u(d.get("thumbnail")) or _u(d.get("featuredThumbnail"))
            t["duration_sec"] = d.get("duration")
        y = str(d.get("releaseDate") or "")[:4]
        t["year"] = int(y) if y.isdigit() else None
        t["genres"] = [g.get("label") or g.get("name") for g in d.get("genres") or [] if g.get("label") or g.get("name")]
        t["content_rating"] = d.get("rating")
        t["tags"] = [g.get("name") for g in d.get("tags") or [] if g.get("name")]

        def people(src):
            for role, job in (("actors", None), ("hosts", "Host"), ("artists", "Artist"), ("directors", "Director"),
                              ("authors", "Writer")):
                for p in src.get(role) or []:
                    n = p.get("name") or p.get("title") or p.get("fullName") if isinstance(p, dict) else p
                    if not n:
                        continue
                    if job is None:
                        if {"name": n} not in t["cast"]:
                            t["cast"].append({"name": n})
                    elif {"name": n, "job": job} not in t["crew"]:
                        t["crew"].append({"name": n, "job": job})
        people(d)
        if is_show:
            t["seasons_count"] = d.get("seasonCount")
            for s in d.get("seasons") or []:
                people(s)
                eps = []
                for e in s.get("episodes") or []:
                    eps.append(episode(number=e.get("episodeNumber"), id=e.get("_id"), title=e.get("title"),
                                       description=e.get("shortDescription") or e.get("longDescription") or None,
                                       thumbnail=_u(e.get("cardThumbnail")) or _u(e.get("mobileCardThumbnail")),
                                       duration=e.get("duration"),
                                       url="%s/ar/shows/%s?season=%s" % (WEB, d.get("slug"), s.get("_id"))))
                t["seasons"].append({"number": s.get("seasonNumber"), "id": s.get("_id"), "title": s.get("title"),
                                     "episodes": sorted(eps, key=lambda z: z["number"] or 0)})
        return finalize(t)
