"""Faulio-based platforms (Maraya / Sharjah, Aloula / SBA): public sitemap of /title/<id> pages, and the
public JSON API the website itself calls as a guest (program details, seasons, episodes, cast, genres)."""
import re

from core import Http, TransientError, need_ok, new_title, episode, finalize

MAX_PAGES = 50  # per season, 100 episodes per page (was 3 = 300 per season, which cut 23.5k MRYA + 0.8k OULA episodes)


def _img(imgs, *kinds):
    for k in kinds:
        v = (imgs or {}).get(k) or {}
        u = v.get("orig") or v.get("fullhd") if isinstance(v, dict) else v
        if u:
            return u
    return None


def _dims_from_head(data):
    """Width/height from the first bytes of a JPEG/PNG/WebP/GIF image (no Pillow needed)."""
    if not data:
        return None
    if data[:8] == b"\x89PNG\r\n\x1a\n" and len(data) >= 24:
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    if data[:6] in (b"GIF87a", b"GIF89a") and len(data) >= 10:
        return int.from_bytes(data[6:8], "little"), int.from_bytes(data[8:10], "little")
    if data[:2] == b"\xff\xd8":
        i, n = 2, len(data)
        while i + 3 < n:
            if data[i] != 0xFF:
                i += 1
                continue
            while i < n and data[i] == 0xFF:
                i += 1
            if i >= n:
                break
            m = data[i]
            i += 1
            if m in (0xD8, 0xD9) or 0xD0 <= m <= 0xD7:
                continue
            if i + 2 > n:
                break
            seglen = int.from_bytes(data[i:i + 2], "big")
            if m in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if i + 7 <= n:
                    return int.from_bytes(data[i + 5:i + 7], "big"), int.from_bytes(data[i + 3:i + 5], "big")
                break
            if seglen < 2:
                break
            i += seglen
        return None
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X" and len(data) >= 30:
            return 1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little")
        if chunk == b"VP8 " and len(data) >= 30:
            return (int.from_bytes(data[26:28], "little") & 0x3FFF), (int.from_bytes(data[28:30], "little") & 0x3FFF)
        if chunk == b"VP8L" and len(data) >= 25:
            b = int.from_bytes(data[21:25], "little")
            return (b & 0x3FFF) + 1, ((b >> 14) & 0x3FFF) + 1
    return None


def _covers(po):
    """(poster, backdrop, ambiguous): poster is a portrait slot not reused as landscape; ambiguous is a portrait
    slot that is also a landscape slot (some titles only publish one image; its orientation must be checked)."""
    covers, allimgs = po.get("covers_own") or {}, po.get("allimages") or {}
    imgs = covers or allimgs
    backdrop = _img(imgs, "ilandscape", "landscape", "tvlandscape") \
        or _img(allimgs, "ilandscape", "landscape", "tvlandscape")
    landscape = set()
    for src in (covers, allimgs):
        for k in ("ilandscape", "landscape", "tvlandscape", "tvlandscapebig"):
            u = _img(src, k)
            if u:
                landscape.add(u)
    ambiguous = None
    for src in (covers, allimgs):
        for k in ("portrait", "poster23", "tvportrait"):
            u = _img(src, k)
            if not u:
                continue
            if u not in landscape:
                return u, backdrop, None
            if ambiguous is None:
                ambiguous = u
    return None, backdrop, ambiguous


class FaulioSource:
    SCHEMA = 2  # v2: English texts (lang: en) + episode cap 300 -> 5000 per season
    code = name = API = SITE = SITEMAP = None

    def __init__(self):
        self.http = Http(min_interval=0.35, headers={"Accept": "application/json"})

    def _is_portrait(self, u):
        r = self.http.get(u, headers={"Range": "bytes=0-131071"}, tries=2, stream=True)
        try:
            if r.status_code not in (200, 206):
                return False
            data = r.raw.read(131072, decode_content=True)
        finally:
            try:
                r.close()
            except Exception:  # noqa: BLE001
                pass
        d = _dims_from_head(data)
        return bool(d and d[1] > d[0])

    def list_titles(self):
        seen = set()
        idx = self.http.text(self.SITEMAP)
        maps = [m for m in re.findall(r"<loc>([^<]+)</loc>", idx) if "vod" in m] or [self.SITEMAP]
        for sm in maps:
            body = self.http.text(sm)
            for tid in re.findall(r"<loc>[^<]*?/title/(\d+)</loc>", body):
                if tid not in seen:
                    seen.add(tid)
                    yield tid, "%s/ar/title/%s" % (self.SITE, tid), None

    def fetch_title(self, tid, url):
        r = self.http.get("%s/project/%s" % (self.API, tid))
        if r.status_code in (404, 410):
            return None
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        blocks = {b.get("block_type"): b for b in (r.json() or {}).get("blocks") or []}
        po = dict((blocks.get("block_project") or {}).get("project") or {})
        if not po.get("title"):
            return None
        po["seasons"] = [{"id": x.get("id"), "title": x.get("title"), "count_episodes": x.get("count_videos")}
                         for x in (blocks.get("block_seasons") or {}).get("seasons") or []]
        typ = po.get("type")
        t = new_title(self.code, tid, url, source="faulio-public-api",
                      type="movie" if typ in ("movie", "film") else "series" if typ in ("series",) else typ)
        t["title"]["ar"], t["description"]["ar"] = po.get("title"), po.get("description") or (po.get("seo") or {}).get("description")
        # English name/synopsis: the same public endpoint with the site's "lang: en" header (its English UI)
        try:
            re_ = self.http.get("%s/project/%s" % (self.API, tid), headers={"lang": "en"})
            be = {b.get("block_type"): b for b in ((re_.json() or {}).get("blocks") or [])} if need_ok(re_, "English page") else {}
            pe = (be.get("block_project") or {}).get("project") or {}
        except ValueError:
            pe = {}
        te = (pe.get("title") or "").strip() or None
        de = (pe.get("description") or "").strip() or None
        t["title"]["en"] = te if te and te != (po.get("title") or "").strip() else None
        t["description"]["en"] = de if de and de != (t["description"]["ar"] or "").strip() else None
        api11 = self.API.replace("/api/v1", "/api/v1.1")
        t["poster"], t["backdrop"], ambiguous = _covers(po)
        if ambiguous and self._is_portrait(ambiguous):
            t["poster"] = ambiguous
            if t["backdrop"] == ambiguous:
                # Maraya sometimes stores the portrait artwork in the `ilandscape` slot (e.g. id 557):
                # use the dedicated `landscape` slot for the backdrop instead.
                covers, allimgs = po.get("covers_own") or {}, po.get("allimages") or {}
                t["backdrop"] = (_img(covers, "landscape", "tvlandscape")
                                 or _img(allimgs, "landscape", "tvlandscape"))
        if not t["poster"]:
            # Some titles (e.g. OULA 381) publish the portrait poster on a season cover in v1.1
            # (block_seasons[].covers_own.portrait), not at project level.
            try:
                r11 = self.http.get("%s/project/%s" % (api11, tid))
                b11 = {b.get("block_type"): b for b in ((r11.json() or {}).get("blocks") or [])} \
                    if r11.status_code == 200 else {}
                for s in (b11.get("block_seasons") or {}).get("seasons") or []:
                    sp, _, samb = _covers(s)
                    if sp or (samb and self._is_portrait(samb)):
                        t["poster"] = sp or samb
                        break
            except (TransientError, ValueError):
                pass
        try:
            import datetime
            t["year"] = datetime.datetime.utcfromtimestamp(int(po["release_date"])).year
        except Exception:  # noqa: BLE001
            pass
        t["seasons_count"] = int(po.get("count_seasons") or 0) or None
        t["episodes_count"] = int(po.get("count_episodes") or 0) or None
        t["channels"] = [c.get("title") for c in po.get("channels") or [] if c.get("title")]
        try:
            rel = self.http.json("%s/project/relations?id=%s&relations=actors,genres&fields[actors]=fullname,role"
                                 "&fields[genres]=titles,url" % (self.API, tid))
            rd = (rel.get(str(tid)) or {}).get("data") or {}
            for a in rd.get("actors") or []:
                n = (a.get("fullname") or {}).get("ar") or (a.get("fullname") or {}).get("en")
                if not n:
                    continue
                if (a.get("role") or "actor") in ("actor", "cast"):
                    t["cast"].append({"name": n})
                else:
                    t["crew"].append({"name": n, "job": a.get("role").title()})
            t["genres"] = [(g.get("titles") or {}).get("ar") or (g.get("titles") or {}).get("en")
                           for g in rd.get("genres") or [] if g.get("titles")]
        except TransientError:
            raise
        except Exception:  # noqa: BLE001
            pass
        seasons = po.get("seasons") or [{"id": po.get("id"), "title": None}]
        for i, s in enumerate(seasons):
            eps, page = [], 1
            while page <= MAX_PAGES:
                v = self.http.json("%s/video?page=%d&ipp=100&direction=asc&season=%s&type=regular" % (api11, page, s["id"]))
                b = (v.get("blocks") or [{}])[0]
                for e in b.get("projects") or []:
                    eps.append(episode(number=e.get("episode"), id=e.get("id"), title=e.get("title") or e.get("subtitle"),
                                       description=e.get("description") or e.get("short_description") or None,
                                       thumbnail=e.get("image") or _img(e.get("allimages"), "landscape"),
                                       duration=(e.get("duration") or {}).get("total"),
                                       url="%s/%s" % (self.SITE, ((e.get("slugs") or {}).get("own") or {}).get("ar") or "")))
                if page >= ((b.get("paging") or {}).get("last_page") or 1):
                    break
                page += 1
            sn = None
            for e in (b.get("projects") or [])[:1]:
                sn = e.get("season_number")
            t["seasons"].append({"number": sn or i + 1, "id": s.get("id"), "title": s.get("title"),
                                 "episodes_count": int(s.get("count_episodes") or 0) or len(eps), "episodes": eps})
        if not t["type"] or t["type"] == "program":
            t["type"] = "series" if (t["episodes_count"] or 0) > 1 else "movie"
        return finalize(t)
