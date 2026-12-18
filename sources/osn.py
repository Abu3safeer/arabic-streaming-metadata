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

from core import Http, need_ok, new_title, episode, finalize

SM = "https://osnplus.com/sitemaps/sitemap_ar_sa_movies.xml"
SM_SERIES = "https://osnplus.com/sitemaps/sitemap_ar_sa_series.xml"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PORTRAITS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "OSN.portraits.json")
# the site rejects default library/browser-impersonating clients with 406 but serves clients that identify themselves
BOT_UA = "ArabicStreamingMetadataBot/1.0 (+https://github.com/Abu3safeer/arabic-streaming-metadata)"
# code-named portrait files (9160_PP.jpg, MV014698_PTTOL.jpg) and hash-named ones
# (portrait_ttob_SR9883/<hex>, optional extension), whose key is their folder token
PORTRAIT_RX = re.compile(r"https://osn-artwork\.anghcdn\.co/(portrait_[a-z]+_([A-Z0-9-]+)/(?:([A-Za-z0-9-]+)_[A-Za-z0-9]+\.(?:jpe?g|png)|[0-9a-f]{20,}(?:\.(?:jpe?g|png))?))", re.I)
CODE_RX = re.compile(r"/([A-Za-z0-9-]+)_[^/_]*$")
FOLDER_RX = re.compile(r"/landscape_[a-z]+_([A-Z0-9-]+)/", re.I)


def _portrait_folder(img):
    """Artwork folder of a landscape URL (PR703146-PRW-MV018219 -> PR703146)."""
    m = FOLDER_RX.search(img or "")
    return m.group(1).split("-")[0] if m else None


def _portrait_candidates(backdrop):
    """Portrait artwork URLs derived from the landscape artwork URL's CDN naming scheme."""
    m = re.search(r"/landscape_[a-z]+_([A-Z0-9-]+)/([^/?#]+)$", backdrop or "")
    if not m:
        return []
    pr, fn = m.group(1).split("-")[0], m.group(2)
    stem, ext = os.path.splitext(fn)
    ext = ext.lstrip(".") or "jpg"
    exts = list(dict.fromkeys([ext, "jpeg", "JPEG", "jpg", "png"]))
    out = []
    mm = re.match(r"^(.*?)_(LC|lc)(\d*)$", stem)
    if mm:
        base, digits = mm.group(1), mm.group(3)
        bases = [base]
        if base.startswith("BX-"):
            bases.append(base[3:])
        for b in bases:
            for pref in ("portrait_tt", "portrait_ttol"):
                for tag in ("PTT", "PTTOL", "PP", "PPOL", "P", "pp", "ptt", "pttol", "ppol"):
                    for d in ([digits, ""] if digits else [""]):
                        for e in exts:
                            out.append("https://osn-artwork.anghcdn.co/%s_%s/%s_%s%s.%s" % (pref, pr, b, tag, d, e))
        return list(dict.fromkeys(out))
    mm = re.match(r"^(.*?)_(?:LTT|LT|L|TT|tt|lt)(\d*)$", stem)
    if mm:
        base, digits = mm.group(1), mm.group(2)
        for pref in ("portrait_ttol", "portrait_tt"):
            for tag in ("PPOL", "PTTOL", "PP", "PTT", "P", "POL", "pp", "ptt", "ppol", "pttol"):
                for d in ([digits, ""] if digits else [""]):
                    for e in exts:
                        out.append("https://osn-artwork.anghcdn.co/%s_%s/%s_%s%s.%s" % (pref, pr, base, tag, d, e))
        return list(dict.fromkeys(out))
    for pref in ("portrait_tt", "portrait_ttol", "portrait_cl"):
        for e in exts:
            out.append("https://osn-artwork.anghcdn.co/%s_%s/%s.%s" % (pref, pr, stem, e))
    return list(dict.fromkeys(out))


def _tag(block, name):
    m = re.search(r"<video:%s>(.*?)</video:%s>" % (name, name), block, re.S)
    return html.unescape(m.group(1)).strip() if m else None


def _img(v):
    """schema.org image: a URL string, a list of them, or an ImageObject."""
    if isinstance(v, list):
        v = v[0] if v else None
    if isinstance(v, dict):
        v = v.get("url") or v.get("contentUrl")
    return v.strip() if isinstance(v, str) and v.strip() else None


def _genres(v):
    """schema.org genre: a comma separated string, a list of strings, or name objects."""
    parts = []
    for x in (v if isinstance(v, list) else [v]):
        if isinstance(x, str):
            parts.extend(x.split(","))
        elif isinstance(x, dict) and isinstance(x.get("name"), str):
            parts.append(x["name"])
    return [x.strip() for x in parts if x.strip()]


def _people(v, job=None):
    """schema.org actor/director/creator: one object or a list, each with a name (or a plain string)."""
    out = []
    for p in (v if isinstance(v, list) else [v] if v is not None else []):
        n = p.get("name") if isinstance(p, dict) else p
        if isinstance(n, str) and n.strip():
            item = {"name": n.strip()}
            if job:
                item["job"] = job
            out.append(item)
    return out


def _str(v):
    if isinstance(v, str):
        return v.strip() or None
    if isinstance(v, list):
        return "".join(x for x in v if isinstance(x, str)).strip() or None
    return None


def _year(*vals):
    for v in vals:
        m = re.search(r"(\d{4})", str(v or ""))
        if m:
            return int(m.group(1))
    return None


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


class Source:
    code, name = "OSN", "OSN+"
    SCHEMA = 5  # v5: every season's resolved flight links (all episodes), robust JSON-LD shapes, one page GET per movie

    def __init__(self):
        # OSN's edge answers plain requests (any headers) with 403; a browser TLS/HTTP2 handshake (curl_cffi) is served
        self.http = Http(min_interval=0.5, timeout=300, impersonate="chrome")
        self.web = Http(min_interval=0.5, timeout=120, headers={"User-Agent": BOT_UA}, impersonate="chrome")
        self.epweb = Http(min_interval=0.1, timeout=120, headers={"User-Agent": BOT_UA}, impersonate="chrome")
        self.series = None
        self.cache, self.lock, self.dirty = None, threading.Lock(), 0
        try:
            self.portraits = json.load(open(PORTRAITS, encoding="utf-8"))
        except (OSError, ValueError):
            self.portraits = {}
        atexit.register(self._save)

    def _save(self):
        with self.lock:
            if self.dirty:
                os.makedirs(os.path.dirname(PORTRAITS), exist_ok=True)
                json.dump(self.portraits, open(PORTRAITS, "w", encoding="utf-8"), sort_keys=True)
                self.dirty = 0

    def _harvest_text(self, text):
        found = {}
        for p, folder, code in PORTRAIT_RX.findall(text):
            found.setdefault(code or folder, "https://osn-artwork.anghcdn.co/" + p)
        with self.lock:
            new = {k: v for k, v in found.items() if k and not self.portraits.get(k)}
            self.portraits.update(new)
            self.dirty += len(new)
        if self.dirty > 200:
            self._save()

    def _portrait(self, img):
        """Portrait artwork for this title: known state entry, else a candidate URL verified on the CDN."""
        code = CODE_RX.search(img or "")
        key = code.group(1) if code else None
        folder = _portrait_folder(img)
        keys = []
        if key:
            keys.append(key)
            if key.startswith("BX-"):
                keys.append(key[3:])
        if folder:
            keys.append(folder)
            if key and folder[:2] in ("SR", "SN"):
                keys.extend([p + key for p in ("SR", "SN")])
        for k in dict.fromkeys(keys):
            v = self.portraits.get(k)
            if v:
                return v
        if folder:  # hashed landscape filename or portrait stored under another artwork code: same folder
            pat = re.compile(r"/portrait_[a-z]+_%s/" % re.escape(folder))
            with self.lock:
                known = next((v for v in self.portraits.values() if v and pat.search(v)), None)
            if known:
                if key and not self.portraits.get(key):
                    with self.lock:
                        self.portraits[key] = known
                        self.dirty += 1
                return known
        if key and key in self.portraits:
            return self.portraits.get(key) or None
        for u in _portrait_candidates(img):
            try:
                r = self.web.get(u, headers={"Range": "bytes=0-0"}, tries=1, stream=True)
                try:
                    ok = r.status_code in (200, 206) and "image" in (r.headers.get("Content-Type") or "")
                finally:
                    try:
                        r.close()
                    except Exception:  # noqa: BLE001
                        pass
            except Exception:  # noqa: BLE001
                continue
            if ok:
                store = key or folder
                if store:
                    with self.lock:
                        self.portraits[store] = u
                        self.dirty += 1
                return u
        if key:
            with self.lock:
                self.portraits[key] = ""  # remember that no portrait artwork was found
                self.dirty += 1
        return None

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
        t["poster"] = self._portrait(img) if img else None  # never fall back to the landscape image
        d = _tag(b, "duration")
        t["duration_sec"] = int(d) if d and d.isdigit() else None
        pub = _tag(b, "publication_date")
        t["release_date"] = pub
        t["tags"] = [html.unescape(x).strip() for x in re.findall(r"<video:tag>(.*?)</video:tag>", b)]
        self._movie_page(t, url)
        return finalize(t)

    def _movie_page(self, t, url):
        """The public movie page carries schema.org Movie data (production year, genres, cast, directors,
        content rating) that the video sitemap does not: the sitemap's publication_date is the date the title
        was published on OSN+, and its tags mix cast names with genres. The same page also carries the
        'similar titles' cards with other titles' portrait artwork, so it is fetched only once.
        A blocked page (403) raises: the sitemap data alone would replace a complete record."""
        r = self.web.get(url)
        if not need_ok(r):
            return
        page = r.text
        self._harvest_text(page)
        ld = _ld(_rsc(page), "Movie")
        if not ld:
            return
        t["year"] = _year(ld.get("dateCreated"), ld.get("datePublished")) or t["year"]
        t["genres"] = _genres(ld.get("genre")) or t["genres"]
        t["cast"] = _people(ld.get("actor"))
        t["crew"] = _people(ld.get("director"), "Director") + _people(ld.get("creator"), "Creator")
        rating = _str(ld.get("contentRating"))
        if rating:
            t["content_rating"] = rating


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


_REF = re.compile(r"^\$L?([0-9a-f]+)$")


def _flight_rows(full):
    """React flight rows {id: parsed JSON}. Rows are newline separated, except text rows 'id:T<hex bytes>,'
    whose payload has a byte length and may contain newlines."""
    b = full.encode("utf-8")
    rows, i, n = {}, 0, len(b)
    while i < n:
        j = b.find(b":", i)
        if j < 0:
            break
        rid = b[i:j].decode("latin1").strip()
        k = j + 1
        if b[k:k + 1] == b"T":
            c = b.find(b",", k)
            try:
                ln = int(b[k + 1:c], 16)
            except ValueError:
                ln = None
            if ln is not None:
                i = c + 1 + ln
                if b[i:i + 1] == b"\n":
                    i += 1
                continue
        e = b.find(b"\n", k)
        e = n if e < 0 else e
        if re.fullmatch(r"[0-9a-f]+", rid):
            try:
                rows[rid] = json.loads(b[k:e].decode("utf-8"))
            except ValueError:
                pass
        i = e + 1
    return rows


def _resolve(o, rows, depth=0):
    """Inline flight references ('$L84' / '$84') that React uses to de-duplicate repeated elements."""
    if depth > 80:
        return o
    if isinstance(o, str):
        m = _REF.match(o)
        if m and m.group(1) in rows:
            return _resolve(rows[m.group(1)], rows, depth + 1)
        return o
    if isinstance(o, list):
        return [_resolve(x, rows, depth + 1) for x in o]
    if isinstance(o, dict):
        return {k: _resolve(v, rows, depth + 1) for k, v in o.items()}
    return o


def _walk(o):
    yield o
    if isinstance(o, list):
        for x in o:
            yield from _walk(x)
    elif isinstance(o, dict):
        for x in o.values():
            yield from _walk(x)


def _text(v):
    if isinstance(v, str):
        return v
    if isinstance(v, list):
        return "".join(_text(x) for x in v if isinstance(x, (str, list)))
    return ""


def _resolved_rows(full):
    """Every flight row with its '$Lxx' references resolved once (shared by cards and season groups)."""
    rows = _flight_rows(full)
    return [_resolve(row, rows) for row in rows.values()]


def _cards_resolved(full, resolved=None):
    """Episode cards of the season opened on the series page, keyed by episode id, with the card's own
    'حلقة N • title' heading, description, duration and year. React de-duplicates identical description /
    duration elements into '$Lxx' references, which the plain regexes miss (episode number lost, description
    and duration dropped); resolving the references recovers them."""
    if resolved is None:
        resolved = _resolved_rows(full)
    out = {}
    for r in resolved:
        for node in _walk(r):
            if not (isinstance(node, list) and len(node) >= 4 and isinstance(node[3], dict)):
                continue
            p = node[3]
            if p.get("className") != "all-unset" or not str(p.get("href", "")).startswith("/ar-sa/episode/"):
                continue
            eid = str(node[2])
            if eid in out:
                continue
            info = {"href": p["href"], "title": p.get("title"), "label": None, "description": None,
                    "duration": None, "year": None, "thumb": None}
            for sub in _walk(p):
                if not (isinstance(sub, list) and len(sub) >= 4 and isinstance(sub[3], dict)):
                    if isinstance(sub, dict) and sub.get("source") == "episode-thumbnail" and sub.get("src"):
                        info["thumb"] = info["thumb"] or sub["src"]
                    continue
                cn = str(sub[3].get("className", ""))
                if "_episode_title" in cn:
                    info["label"] = _text(sub[3].get("children")).strip() or None
                elif "_episode_description" in cn:
                    info["description"] = _text(sub[3].get("children")).strip() or None
                elif "_episode_duration_and_date" in cn:
                    parts = sub[3].get("children")
                    parts = parts if isinstance(parts, list) else [parts]
                    strs = [x for x in parts if isinstance(x, str)]
                    info["duration"] = _dur(strs[0]) if strs else None
                    info["year"] = strs[-1] if len(strs) > 1 and strs[-1].isdigit() else None
            out[eid] = info
    return out


def _groups_resolved(full, season_ids, resolved=None):
    """Every season's episode links from the resolved flight rows, keyed by season id, in page order.
    React de-duplicates repeated episode link elements into '$Lxx' rows: long seasons keep only the first
    links inline and reference the rest, so the raw-text regex silently drops most episodes of those seasons.
    Only the simple link elements (class 'small-3') are collected here; the opened season's cards are
    handled by _cards_resolved."""
    if resolved is None:
        resolved = _resolved_rows(full)
    ids = {str(x) for x in season_ids if x is not None}
    out, seen = {}, set()
    for r in resolved:
        for node in _walk(r):
            if not (isinstance(node, list) and len(node) >= 4 and isinstance(node[3], dict)):
                continue
            sid = str(node[2]) if isinstance(node[2], (str, int)) else None
            if sid not in ids:
                continue
            ch = node[3].get("children")
            if not isinstance(ch, list):
                continue
            for c in ch:
                if not (isinstance(c, list) and len(c) >= 4 and isinstance(c[3], dict)):
                    continue
                cp = c[3]
                href = cp.get("href")
                if cp.get("className") != "small-3" or not (isinstance(href, str) and href.startswith("/ar-sa/episode/")):
                    continue
                eid, lab = str(c[2]), _text(cp.get("children"))
                if (sid, eid, href) in seen:
                    continue
                seen.add((sid, eid, href))
                out.setdefault(sid, []).append((eid, href, lab))
    return out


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
        old = json.load(open(os.path.join(ROOT, "data", "OSN", tid + ".json"), encoding="utf-8"))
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
    name = _str((ld or {}).get("name"))
    if not ld or not name:
        return None
    self._harvest_text(full)
    t = new_title(self.code, tid, url, source="osn-series-page", type="series")
    t["title"]["ar"], t["description"]["ar"] = name, _str(ld.get("description"))
    img = _img(ld.get("image"))
    t["backdrop"] = img
    t["poster"] = self._portrait(img) if img else None  # never fall back to the landscape image
    t["genres"] = _genres(ld.get("genre"))
    t["content_rating"] = _str(ld.get("contentRating"))
    t["year"] = _year(ld.get("startDate"), ld.get("datePublished"), ld.get("dateCreated"))
    t["cast"] = _people(ld.get("actor"))
    t["crew"] = _people(ld.get("director"), "Director") + _people(ld.get("creator"), "Creator")
    t["seasons_count"] = _int(ld.get("numberOfSeasons"))
    # season list (id + names) as passed to the season selector
    seasons = []
    m = re.search(r'"seasons":(\[\{"contentId".*?\}\])', full)
    if m:
        try:
            seasons = json.loads(m.group(1))
        except ValueError:
            seasons = []
    resolved_rows = _resolved_rows(full)
    resolved = _cards_resolved(full, resolved_rows)
    # every season's numbered episode links (resolved: most links of a long season are '$Lxx' references)
    groups = {}
    if seasons:
        groups = _groups_resolved(full, [s.get("contentId") for s in seasons if isinstance(s, dict)], resolved_rows)
    else:
        for g in re.finditer(r'\["\$","\$1","(\d+)",\{"children":\[(\["\$","a".*?)\]\}\]', full):
            groups[g.group(1)] = [(i, h, _jstr(lab)) for i, h, lab in EP_LINK.findall(g.group(2))]
        if groups:
            seasons = [{"contentId": k, "title": {"ar": None}} for k in groups]
    # the opened season's full cards
    info = {}
    for lab, desc, extra in EP_INFO.findall(full):
        n, ttl = _split_ep(_jstr(lab))
        parts = re.findall(r'"((?:[^"\\]|\\.)*)"', extra or "")
        info[(n, ttl)] = (_jstr(desc), _dur(parts[0]) if parts else None, parts[-1] if len(parts) > 2 else None)
    thumbs = {h: src for h, src in EP_THUMB.findall(full)}
    by_title = {k[1]: (k[0], v) for k, v in info.items()}
    cards, seen_c = [], set()
    for eid, rc in resolved.items():
        if eid in seen_c:
            continue
        seen_c.add(eid)
        href, lab = rc["href"], rc.get("label")
        ttl = rc.get("title") if isinstance(rc.get("title"), str) else None
        if lab and _split_ep(lab)[0] is not None:
            cards.append((eid, href, lab))  # the card's own heading carries the episode number
        else:
            n = by_title.get(ttl, (None,))[0]
            if lab:
                ln, lt = _split_ep(lab)
                n = n if n is not None else ln
                ttl = ttl or lt
            cards.append((eid, href, "حلقة %s • %s" % (n, ttl) if n is not None and ttl else (lab or ttl or "")))
    old = _old_episodes(tid)
    for si, s in enumerate(seasons):
        sid = str(s.get("contentId"))
        title = s.get("title") if isinstance(s.get("title"), dict) else {}
        name = title.get("ar") if isinstance(title.get("ar"), str) else None
        sn = re.search(r"(\d+)", name or "")
        eps = []
        links = groups.get(sid)
        links_are_cards = False
        if links is None and cards:  # the season opened on the page is rendered as full cards instead of links
            links, cards = cards, []
            links_are_cards = True
        for eid, href, lab in links or []:
            n, ttl = _split_ep(lab)
            eu = "https://osnplus.com" + href
            e = episode(number=n, id=eid, title=ttl, url=eu, thumbnail=thumbs.get(href))
            if (n, ttl) in info:
                e["description"], e["duration_sec"], yr = info[(n, ttl)]
                e["air_date"] = yr if yr and yr.isdigit() else None
            rc = resolved.get(eid) if links_are_cards else None
            if rc:  # opened-season card: fill what the regexes missed (deduplicated '$Lxx' elements)
                e["description"] = e["description"] or rc["description"]
                e["duration_sec"] = e["duration_sec"] or rc["duration"]
                e["air_date"] = e["air_date"] or rc["year"]
                e["thumbnail"] = e["thumbnail"] or rc["thumb"]
            o = old.get(eid)
            if o:
                for k in ("description", "thumbnail", "air_date", "duration_sec", "title"):
                    e[k] = e[k] or o.get(k)
            if not e["description"] or not e["thumbnail"] or not e["duration_sec"]:
                self._episode_page(e)
            eps.append(e)
        t["seasons"].append({"number": int(sn.group(1)) if sn else si + 1, "id": sid, "title": name, "episodes": eps})
    return finalize(t)


def _episode_page(self, e):
    r = self.epweb.get(e["url"])
    if not need_ok(r, "episode page"):
        return
    ld = _ld(_rsc(r.text), "Episode")
    if not ld:  # fall back to the page's OpenGraph tags ("شاهد <title> - <description>")
        d = re.search(r'<meta property="og:description" content="([^"]*)"', r.text)
        d = html.unescape(d.group(1)) if d else ""
        if e["title"] and d.startswith("شاهد %s - " % e["title"]):
            e["description"] = e["description"] or d[len("شاهد %s - " % e["title"]):].strip() or None
        return
    e["description"] = e["description"] or _str(ld.get("description"))
    e["thumbnail"] = e["thumbnail"] or _img(ld.get("image"))
    if not e["duration_sec"]:  # the episode page lists the season's cards with 'duration • year'
        e["duration_sec"] = _episode_duration(_rsc(r.text), e.get("id"))
    e["air_date"] = e["air_date"] or _str(ld.get("datePublished"))
    e["title"] = e["title"] or _str(ld.get("name"))


def _episode_duration(full, eid):
    """Duration of episode `eid` from the episode cards rendered on an episode page."""
    try:
        rc = _cards_resolved(full).get(str(eid))
    except Exception:  # noqa: BLE001
        return None
    return rc["duration"] if rc else None


Source._fetch_series = _fetch_series
Source._episode_page = _episode_page
