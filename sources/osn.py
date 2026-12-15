"""OSN+ (Saudi storefront, Arabic).
Movies: the public video sitemap (Arabic title, description, artwork, duration, release date, tags).
Series: the public series sitemap -> each series page (served to a client that identifies itself honestly):
schema.org TVSeries data (Arabic name, description, genres, cast, director, rating, year), the season list,
every season's numbered episode titles, the opened season's episode cards (description, thumbnail, duration),
and the other seasons' episodes from their public episode pages (schema.org Episode: description, image, date).
Portraits are collected from the 'similar titles' cards on fetched pages (state/OSN.portraits.json)."""
import atexit
import html
import json
import os
import re
import threading

from core import Http, new_title, episode, finalize

SM = "https://osnplus.com/sitemaps/sitemap_ar_sa_movies.xml"
SM_SERIES = "https://osnplus.com/sitemaps/sitemap_ar_sa_series.xml"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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
    SCHEMA = 3

    def __init__(self):
        self.http = Http(min_interval=0.5)
        self.web = Http(min_interval=0.5, headers={"User-Agent": BOT_UA})
        self.epweb = Http(min_interval=0.1, headers={"User-Agent": BOT_UA})
        self.series = None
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
        self._harvest_text(r.text)

    def _harvest_text(self, text):
        found = {c: "https://osn-artwork.anghcdn.co/" + p for p, c in PORTRAIT_RX.findall(text)}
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

    def _load_series(self):
        body = self.http.text(SM_SERIES)
        out = {}
        for b in body.split("<url>")[1:]:
            m = re.search(r"<loc>(https://osnplus\.com/ar-sa/series/[^<]*?-(\d+))</loc>", b)
            if m:
                lm = re.search(r"<lastmod>([^<]+)", b)
                out["series-" + m.group(2)] = (m.group(1), lm.group(1) if lm else None)
        self.series = out

    def list_titles(self):
        with self.lock:
            self._load()
            self._load_series()
        for tid, (url, b) in self.cache.items():
            lm = re.search(r"<lastmod>([^<]+)", b)
            yield tid, url, lm.group(1) if lm else None
        for tid, (url, lm) in self.series.items():
            yield tid, url, lm

    def fetch_title(self, tid, url):
        if tid.startswith("series-"):
            return self._fetch_series(tid, url)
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


# ----------------------------------------------------------------------------------------------- series
def _rsc(page):
    """Concatenated React Server Components payload of a Next.js page."""
    out = []
    for c in re.findall(r'self\.__next_f\.push\(\[1,"((?:[^"\\]|\\.)*)"\]\)', page):
        try:
            out.append(json.loads('"' + c + '"'))
        except ValueError:
            pass
    return "".join(out)


def _ld(full, typ):
    dec = json.JSONDecoder()
    for m in re.finditer(r'\{"@context":"https://schema\.org","@type":"%s"' % typ, full):
        try:
            return dec.raw_decode(full[m.start():])[0]
        except ValueError:
            continue
    # some pages embed the schema.org block as an escaped JSON string ("__html":"{\"@context\":...}")
    dec2 = json.JSONDecoder()
    for m in re.finditer(r'"__html":', full):
        try:
            raw = dec2.raw_decode(full[m.end():])[0]
            obj = json.loads(raw)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict) and obj.get("@type") == typ:
            return obj
    return None


def _jstr(raw):
    try:
        return json.loads('"' + raw + '"')
    except ValueError:
        return raw


def _dur(txt):
    """'24د' / '1س 5د' -> seconds."""
    if not txt:
        return None
    h = re.search(r"(\d+)\s*س", txt)
    m = re.search(r"(\d+)\s*د", txt)
    if not (h or m):
        return None
    return (int(h.group(1)) if h else 0) * 3600 + (int(m.group(1)) if m else 0) * 60


EP_LINK = re.compile(r'\["\$","a","(\d+)",\{"className":"small-3","href":"(/ar-sa/episode/[^"]+)","children":"((?:[^"\\]|\\.)*)"')
EP_INFO = re.compile(r'"children":\[" ","((?:[^"\\]|\\.)*)"\]\}\],\["\$","p",null,\{"className":"small-3 [A-Za-z0-9]+_episode_description",'
                     r'"children":"((?:[^"\\]|\\.)*)"\}\](?:,\["\$","span",null,\{"className":"super-small-3 [A-Za-z0-9]+_episode_duration_and_date",'
                     r'"children":\[((?:[^\]])*)\])?')
EP_CARD = re.compile(r'\["\$","\$L[0-9a-z]+","(\d+)",\{"title":"((?:[^"\\]|\\.)*)","className":"all-unset","href":"(/ar-sa/episode/[^"]+)"')
EP_THUMB = re.compile(r'"href":"(/ar-sa/episode/[^"]+)","children":.{0,400}?"source":"episode-thumbnail","src":"([^"]+)"', re.S)


def _split_ep(label):
    m = re.match(r"\s*حلقة\s*(\d+)\s*•\s*(.*)$", label or "", re.S)
    return (int(m.group(1)), m.group(2).strip() or None) if m else (None, (label or "").strip() or None)


def _old_episodes(tid):
    try:
        old = json.load(open(os.path.join(ROOT, "data", "OSN", tid + ".json")))
    except (OSError, ValueError):
        return {}
    return {e.get("id"): e for s in old.get("seasons") or [] for e in s.get("episodes") or [] if e.get("id")}


def _fetch_series(self, tid, url):
    r = self.web.get(url)
    if r.status_code in (404, 410):
        return None
    if r.status_code != 200:
        raise RuntimeError("HTTP %s" % r.status_code)
    full = _rsc(r.text)
    ld = _ld(full, "TVSeries")
    if not ld or not ld.get("name"):
        return None
    self._harvest_text(full)
    t = new_title(self.code, tid, url, source="osn-series-page", type="series")
    t["title"]["ar"], t["description"]["ar"] = ld.get("name"), ld.get("description")
    img = ld.get("image")
    t["backdrop"] = img
    code = CODE_RX.search(img or "")
    t["poster"] = (self.portraits.get(code.group(1)) if code else None) or img
    t["genres"] = [g.strip() for g in (ld.get("genre") or "").split(",") if g.strip()]
    t["content_rating"] = ld.get("contentRating")
    y = str(ld.get("startDate") or ld.get("datePublished") or "")[:4]
    t["year"] = int(y) if y.isdigit() else None
    t["cast"] = [{"name": a["name"]} for a in ld.get("actor") or [] if a.get("name")]
    t["crew"] = ([{"name": a["name"], "job": "Director"} for a in ld.get("director") or [] if a.get("name")] +
                 [{"name": a["name"], "job": "Creator"} for a in ld.get("creator") or [] if a.get("name")])
    t["seasons_count"] = ld.get("numberOfSeasons")
    # season list (id + names) as passed to the season selector
    seasons = []
    m = re.search(r'"seasons":(\[\{"contentId".*?\}\])', full)
    if m:
        try:
            seasons = json.loads(m.group(1))
        except ValueError:
            seasons = []
    # every season's numbered episode links
    groups = {}
    for g in re.finditer(r'\["\$","\$1","(\d+)",\{"children":\[(\["\$","a".*?)\]\}\]', full):
        groups[g.group(1)] = [(i, h, _jstr(lab)) for i, h, lab in EP_LINK.findall(g.group(2))]
    # the opened season's full cards
    info = {}
    for lab, desc, extra in EP_INFO.findall(full):
        n, ttl = _split_ep(_jstr(lab))
        parts = re.findall(r'"((?:[^"\\]|\\.)*)"', extra or "")
        info[(n, ttl)] = (_jstr(desc), _dur(parts[0]) if parts else None, parts[-1] if len(parts) > 2 else None)
    thumbs = {h: src for h, src in EP_THUMB.findall(full)}
    by_title = {k[1]: (k[0], v) for k, v in info.items()}
    cards, seen_c = [], set()
    for eid, ttl, href in EP_CARD.findall(full):
        if eid not in seen_c:
            seen_c.add(eid)
            ttl = _jstr(ttl)
            n = by_title.get(ttl, (None,))[0]
            cards.append((eid, href, "حلقة %s • %s" % (n, ttl) if n is not None else ttl))
    old = _old_episodes(tid)
    if not seasons and groups:
        seasons = [{"contentId": k, "title": {"ar": None}} for k in groups]
    for si, s in enumerate(seasons):
        sid = str(s.get("contentId"))
        name = (s.get("title") or {}).get("ar")
        sn = re.search(r"(\d+)", name or "")
        eps = []
        links = groups.get(sid)
        if links is None and cards:  # the season opened on the page is rendered as full cards instead of links
            links, cards = cards, []
        for eid, href, lab in links or []:
            n, ttl = _split_ep(lab)
            eu = "https://osnplus.com" + href
            e = episode(number=n, id=eid, title=ttl, url=eu, thumbnail=thumbs.get(href))
            if (n, ttl) in info:
                e["description"], e["duration_sec"], yr = info[(n, ttl)]
                e["air_date"] = yr if yr and yr.isdigit() else None
            if not e["description"] or not e["thumbnail"]:
                o = old.get(eid)
                if o and (o.get("description") or o.get("thumbnail")):
                    for k in ("description", "thumbnail", "air_date", "duration_sec"):
                        e[k] = e[k] or o.get(k)
                else:
                    self._episode_page(e)
            eps.append(e)
        t["seasons"].append({"number": int(sn.group(1)) if sn else si + 1, "id": sid, "title": name, "episodes": eps})
    return finalize(t)


def _episode_page(self, e):
    try:
        r = self.epweb.get(e["url"])
    except Exception:  # noqa: BLE001
        return
    if r.status_code != 200:
        return
    ld = _ld(_rsc(r.text), "Episode")
    if not ld:  # fall back to the page's OpenGraph tags ("شاهد <title> - <description>")
        d = re.search(r'<meta property="og:description" content="([^"]*)"', r.text)
        d = html.unescape(d.group(1)) if d else ""
        if e["title"] and d.startswith("شاهد %s - " % e["title"]):
            e["description"] = e["description"] or d[len("شاهد %s - " % e["title"]):].strip() or None
        return
    e["description"] = e["description"] or (ld.get("description") or "").strip() or None
    e["thumbnail"] = e["thumbnail"] or ld.get("image")
    e["air_date"] = e["air_date"] or ld.get("datePublished")
    e["title"] = e["title"] or ld.get("name")


Source._fetch_series = _fetch_series
Source._episode_page = _episode_page
