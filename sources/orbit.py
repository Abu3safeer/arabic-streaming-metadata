"""Orbit Now (OSN-owned, Arabic): the web app's public API with the anonymous guest session every visitor gets
(no account). Full VOD catalog with Arabic names/descriptions, posters, cast; seasons and episodes via /children."""
import re
import threading
import time
import urllib.parse
import uuid

import requests

from core import UA, TransientError, new_title, episode, finalize

B = "https://watch.orbit-now.com/vcs/v1"
WEB = "https://watch.orbit-now.com"


def share_url(cid, ctype="VOD"):
    """The link the web app itself copies for 'share' (helper.getShareLink): home?contentId=..&contentType=..,
    which opens the title's details over the home page. (There is no /vod/<id> route: it redirects to not-found.)"""
    return "%s/home?%s" % (WEB, urllib.parse.urlencode({"contentId": cid, "contentType": ctype or "VOD"}))


def title_url(cid, is_series, ctype="VOD"):
    """Movies: the player route /watch/<contentId>/VOD (where the app goes when the movie is played; playback itself
    needs a subscription, a guest is sent on to the sign-up/offers page).
    Series: the details link built from the series' own contentId (from the API details response), never a season or
    episode id."""
    if is_series:
        return share_url(cid, ctype)
    return "%s/watch/%s/VOD" % (WEB, urllib.parse.quote(cid, safe="-_"))


def _loc(x, name, lang="AR"):
    for l in x.get("localization") or []:
        if l.get("name") == name and l.get("language") == lang:
            return (l.get("value") or "").strip() or None
    return None


def _asset(x, typ, lang="AR"):
    best = None
    for a in x.get("assets") or []:
        if a.get("type") == typ:
            if a.get("language") == lang:
                return a.get("path")
            best = best or a.get("path")
    return best


def _cdn_url(cid, name):
    return "https://cache3.orbit-now.com/content/%s/images/%s" % (cid, name)


def _abs_url(x, u):
    """The API sometimes lists an artwork asset as a bare file name (e.g. 'ar_poster.jpg', on the asset entry that
    carries a typeId) instead of its full CDN URL. Resolve it against the title's own images folder; never return a
    relative URL (the site would reject it as not a valid poster)."""
    if not isinstance(u, str) or not u.strip():
        return None
    u = u.strip()
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("http://") or u.startswith("https://"):
        return u
    cid = x.get("contentId") or x.get("id")
    if not cid:
        return None
    return _cdn_url(cid, u.lstrip("/"))


def _image_ok(sess, u):
    if not isinstance(u, str) or not u.startswith(("http://", "https://")):
        return False
    try:
        # only a "no such file" answer drops the artwork, not a busy server
        return sess.head(u, timeout=20, allow_redirects=True).status_code not in (403, 404, 410)
    except requests.RequestException:
        return True  # network hiccup: keep the URL rather than drop it


def _art(sess, x, typ):
    """First artwork of this type that actually exists. The API lists ar_<typ>.jpg for every title, but for some
    titles only the English file was uploaded (ar_poster.jpg -> 404 on the CDN while en_poster.jpg -> 200), and for a
    few newer titles the API carries no artwork entry at all although the CDN already has the file (probe the
    canonical <lang>_<typ> paths as a last resort). Relative asset paths are resolved to the CDN first."""
    cands = []

    def add(u):
        u = _abs_url(x, u)
        if u and u not in cands:
            cands.append(u)

    for u in ((x.get("images") or {}).get(typ), _asset(x, typ, "AR"), _asset(x, typ, "EN"), _asset(x, typ, None)):
        add(u)
    cid = x.get("contentId") or x.get("id")
    if cid:
        for name in ("ar_%s.jpg" % typ, "en_%s.jpg" % typ, "ar_%s.png" % typ, "en_%s.png" % typ):
            add(_cdn_url(cid, name))
    for u in cands:
        if _image_ok(sess, u):
            return u
    return None


_CDN = re.compile(r"//cache\d+\.orbit-now\.com/")


def _one_cdn(t):
    """The API hands out the same file on cache3/cache4 at random, which rewrote ~half the files on every run with no
    real change. All cacheN hosts serve the same paths, so keep one host."""
    fix = lambda u: _CDN.sub("//cache3.orbit-now.com/", u) if isinstance(u, str) else u
    t["poster"], t["backdrop"] = fix(t["poster"]), fix(t["backdrop"])
    for se in t["seasons"]:
        for e in se.get("episodes") or []:
            e["thumbnail"] = fix(e.get("thumbnail"))
    return t


class Source:
    code, name = "ORBIT", "Orbit Now"
    SCHEMA = 2  # v2: audit-fixes (see git log); bump makes the daily run re-fetch existing titles

    def __init__(self, lang="ar"):
        self.lang = lang
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "x-version": "3.8.0", "x-app-version": "2",
                               "Accept-Language": "ar-SA" if lang == "ar" else "en-US",
                               "Content-Type": "application/json", "Origin": WEB, "Referer": WEB + "/"})
        self.lock, self.ts, self.items = threading.Lock(), 0, None
        self.list_lock = threading.Lock()

    def _auth(self):
        with self.lock:
            if time.time() - self.ts < 1800:
                return
            self.s.headers.pop("Authorization", None)
            dev = str(uuid.uuid4())
            r = self.s.post(B + "/authenticate/guest", timeout=30, json={
                "deviceInfo": {"caDeviceType": "CASTLAB", "deviceModel": "PC", "deviceName": "Windows",
                               "deviceSoftware": "web", "manufacturer": "Linux x86_64", "physicalDeviceId": dev,
                               "caDeviceId": dev}, "timezone": "-3", "readyForBarkerChannel": 0})
            if r.status_code != 200:
                raise RuntimeError("guest auth HTTP %s %s" % (r.status_code, r.text[:150]))
            d = r.json()["data"]
            self.s.headers["Authorization"] = d["accessToken"]
            prof = (d.get("profiles") or [{}])[0]
            r = self.s.post(B + "/profiles/switch/direct", timeout=30,
                            json={"id": prof.get("id"), "platform": "web", "language": self.lang})
            tok = ((r.json() or {}).get("data") or {}).get("accessToken") if r.status_code == 200 else None
            if tok:
                self.s.headers["Authorization"] = tok
            self.ts = time.time()

    def _post(self, path, body):
        self._auth()
        for a in range(4):
            time.sleep(0.3)
            try:
                r = self.s.post(B + path, json=body, timeout=30)
            except requests.RequestException:
                time.sleep(2 ** a)
                continue
            if r.status_code == 401:
                self.ts = 0
                self._auth()
                continue
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(2 ** (a + 1))
                continue
            if r.status_code != 200:
                raise RuntimeError("%s HTTP %s %s" % (path, r.status_code, r.text[:150]))
            return r.json().get("data") or {}
        raise TransientError("%s failed" % path)

    def _load(self):
        items, off = {}, 0
        while True:
            d = self._post("/videoOnDemand", {"offset": off, "count": 50})
            page = d.get("list") or []
            for x in page:
                items[x["id"]] = x
            off += len(page)
            if not page or off >= (d.get("total") or 0):
                break
        # The catalog only carries the profile language's texts (AR). The same guest catalog read with an English
        # profile (what the app's language switch does) gives the EN name/description: merge them in.
        # A failure here fails the listing: going on would save the whole catalog without its English texts.
        if self.lang == "ar":
            en, off = Source(lang="en"), 0
            while True:
                d = en._post("/videoOnDemand", {"offset": off, "count": 50})
                page = d.get("list") or []
                for y in page:
                    x = items.get(y.get("id"))
                    if x is not None:
                        x["localization"] = (x.get("localization") or []) + [
                            l for l in y.get("localization") or [] if l.get("language") == "EN"]
                off += len(page)
                if not page or off >= (d.get("total") or 0):
                    break
        self.items = items

    def list_titles(self):
        self._load()
        for x in self.items.values():
            yield x["id"], title_url(x["id"], str(x.get("vodType")) == "1", x.get("contentType")), "%s|%s" % (x.get("version") or "", x.get("vodType"))

    def _children(self, vid):
        return self._post("/children", {"id": vid, "directChildren": 1}).get("children") or []

    def fetch_title(self, tid, url):
        with self.list_lock:
            if self.items is None:
                self._load()
        x = self.items.get(tid)
        kids = self._children(tid) if x is None or str(x.get("vodType")) == "1" else []
        if x is None and not kids:
            return None
        x = x or {}
        is_series = str(x.get("vodType")) == "1" or bool(kids)
        url = title_url(x.get("contentId") or tid, is_series, x.get("contentType"))
        t = new_title(self.code, tid, url, source="orbitnow-guest-api", type="series" if is_series else "movie")
        t["title"]["ar"], t["title"]["en"] = _loc(x, "name"), _loc(x, "name", "EN")
        t["description"]["ar"], t["description"]["en"] = _loc(x, "description"), _loc(x, "description", "EN")
        t["poster"] = _art(self.s, x, "poster")
        t["backdrop"] = _art(self.s, x, "background")
        y = str(x.get("produceDate") or "")[:4]
        t["year"] = int(y) if y.isdigit() else None
        t["genres"] = [_loc(g, "name") or g.get("name") for g in x.get("genres") or [] if isinstance(g, dict)]

        def people(src):
            for c in src.get("casts") or []:
                n = _loc(c, "name") or _loc(c, "name", "EN")
                if not n:
                    continue
                if (c.get("type") or "").upper() in ("ACTOR", "CAST"):
                    if {"name": n} not in t["cast"]:
                        t["cast"].append({"name": n})
                elif {"name": n, "job": c.get("type")} not in t["crew"]:
                    t["crew"].append({"name": n, "job": (c.get("type") or "").title()})
        people(x)
        if is_series:
            for s in sorted(kids, key=lambda k: int(k.get("seasonNumber") or 0)):
                people(s)
                if not t["poster"]:
                    t["poster"] = _art(self.s, s, "poster")
                if not t["year"]:
                    y = str(s.get("produceDate") or "")[:4]
                    t["year"] = int(y) if y.isdigit() else None
                eps = []
                for e in self._children(s["id"]):
                    eps.append(episode(number=e.get("sitComNum"), id=e.get("id"),
                                       title=_loc(e, "name"), description=_loc(e, "description"),
                                       thumbnail=(e.get("images") or {}).get("thumbnail") or _asset(e, "thumbnail")
                                       or _asset(e, "expanded_thumbnail"), duration=e.get("duration")))
                t["seasons"].append({"number": int(s.get("seasonNumber") or 0) or None, "id": s.get("id"),
                                     "title": _loc(s, "name"), "episodes": sorted(eps, key=lambda z: z["number"] or 0)})
            if not t["title"]["ar"] and kids:
                # a few series objects carry no name at all; their first season holds the name the app shows
                s0 = sorted(kids, key=lambda k: int(k.get("seasonNumber") or 0))[0]
                t["title"]["ar"], t["title"]["en"] = _loc(s0, "name"), t["title"]["en"] or _loc(s0, "name", "EN")
        else:
            t["duration_sec"] = x.get("duration")
        return finalize(_one_cdn(t))
