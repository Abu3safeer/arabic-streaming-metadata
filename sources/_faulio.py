"""Faulio-based platforms (Maraya / Sharjah, Aloula / SBA): public sitemap of /title/<id> pages, and the
public JSON API the website itself calls as a guest (program details, seasons, episodes, cast, genres)."""
import re

from core import Http, new_title, episode, finalize

MAX_PAGES = 50  # per season, 100 episodes per page (was 3 = 300 per season, which cut 23.5k MRYA + 0.8k OULA episodes)


def _img(imgs, *kinds):
    for k in kinds:
        v = (imgs or {}).get(k) or {}
        u = v.get("orig") or v.get("fullhd") if isinstance(v, dict) else v
        if u:
            return u
    return None


class FaulioSource:
    SCHEMA = 2  # v2: English texts (lang: en) + episode cap 300 -> 5000 per season
    code = name = API = SITE = SITEMAP = None

    def __init__(self):
        self.http = Http(min_interval=0.35, headers={"Accept": "application/json"})

    def list_titles(self):
        seen = set()
        idx = self.http.text(self.SITEMAP)
        maps = [m for m in re.findall(r"<loc>([^<]+)</loc>", idx) if "vod" in m] or [self.SITEMAP]
        for sm in maps:
            try:
                body = self.http.text(sm)
            except Exception:  # noqa: BLE001
                continue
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
            be = {b.get("block_type"): b for b in ((re_.json() or {}).get("blocks") or [])} if re_.status_code == 200 else {}
            pe = (be.get("block_project") or {}).get("project") or {}
        except (RuntimeError, ValueError):
            pe = {}
        te = (pe.get("title") or "").strip() or None
        de = (pe.get("description") or "").strip() or None
        t["title"]["en"] = te if te and te != (po.get("title") or "").strip() else None
        t["description"]["en"] = de if de and de != (t["description"]["ar"] or "").strip() else None
        imgs = po.get("covers_own") or po.get("allimages") or {}
        t["poster"] = _img(imgs, "portrait", "poster23", "tvportrait", "ilandscape") or po.get("image")
        t["backdrop"] = _img(imgs, "ilandscape", "landscape", "tvlandscape")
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
        except Exception:  # noqa: BLE001
            pass
        seasons = po.get("seasons") or [{"id": po.get("id"), "title": None}]
        api11 = self.API.replace("/api/v1", "/api/v1.1")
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
