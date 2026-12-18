"""Viu (Saudi storefront, Arabic): public sitemap of episode pages, grouped per series; series metadata
(poster, description, cast, genres) comes from the server-rendered page data (__NEXT_DATA__ / JSON-LD)."""
import json
import re
import threading
import urllib.parse
import uuid

from core import Http, HttpError, need_ok, new_title, episode, sitemap_urls, finalize

SM = "https://www.viu.com/ott/sa/v1/sitemap/sa-ar-vod-01.xml"
RX = re.compile(r"viu\.com/ott/sa/ar/vod/(\d+)/([^/?#]+)")


GW = "https://api-gateway-global.viu.com/api/"
GW_PARAMS = {"platform_flag_label": "web", "language_flag_id": "6", "ut": "0", "area_id": "1002", "os_flag_id": "1",
             "countryCode": "SA"}


class Source:
    """Episode list: the web app's own gateway call (/vod/product-list by series_id) with the anonymous guest token
    every visitor gets from /auth/token (no account). Falls back to the sitemap episode URLs."""
    code, name = "VIU", "Viu"
    SCHEMA = 3  # v3: genres from series_tag chips

    def __init__(self):
        self.http = Http(min_interval=0.5, headers={"Origin": "https://www.viu.com", "Referer": "https://www.viu.com/"})
        self.groups = None
        self._tok, self._lock = None, threading.Lock()

    def _token(self, renew=False):
        with self._lock:
            if self._tok is None or renew:
                r = self.http.s.post(GW + "auth/token", params=GW_PARAMS, timeout=30, json={
                    "countryCode": "SA", "platform": "browser", "platformFlagLabel": "web", "language": "ar",
                    "uuid": str(uuid.uuid4()), "carrierId": "0"})
                self._tok = r.json().get("token") if r.status_code == 200 else ""
            return self._tok

    def _products(self, series_id):
        """[] only when the gateway itself says so. A failing gateway raises: the sitemap fallback has no episode titles."""
        r = None
        for renew in (False, True):
            tok = self._token(renew)
            if not tok:
                continue
            r = self.http.get(GW + "mobile", params=dict(GW_PARAMS, r="/vod/product-list", series_id=series_id, size="1000"),
                              headers={"Authorization": "Bearer " + tok})
            if r.status_code in (401, 403):
                continue  # expired guest token: once more with a new one
            return (r.json().get("data") or {}).get("product_list") or [] if need_ok(r, "episode list") else []
        raise HttpError("episode list HTTP %s" % r.status_code if r is not None else "no guest token",
                        r.status_code if r is not None else None)

    def _load(self):
        g = {}
        for u in sitemap_urls(self.http, SM):
            m = RX.search(u)
            if m:
                g.setdefault(urllib.parse.unquote(m.group(2)), []).append((int(m.group(1)), u))
        self.groups = {min(v)[0]: sorted(v) for v in g.values()}

    def list_titles(self):
        self._load()
        for k, v in self.groups.items():
            yield str(k), v[0][1], str(len(v))  # lastmod = episode count -> refetch when it changes

    def fetch_title(self, tid, url):
        if self.groups is None:
            self._load()
        eps_urls = self.groups.get(int(tid)) or [(int(tid), url)]
        r = self.http.get(eps_urls[-1][1])
        if r.status_code != 200:
            return None if r.status_code in (404, 410) else (_ for _ in ()).throw(RuntimeError("HTTP %s" % r.status_code))
        m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)<\/script>', r.text, re.S)
        fb = json.loads(m.group(1))["props"]["pageProps"]["fallback"] if m else {}
        det = next((v.get("data", v) for k, v in fb.items() if "PRODUCT_DETAIL" in k), {})
        s, cur = det.get("series") or {}, det.get("current_product") or {}
        if not s:
            return None
        t = new_title(self.code, tid, url, source="viu-page", type="movie" if str(cur.get("is_movie")) == "1" else "series")
        t["title"]["ar"], t["description"]["ar"] = s.get("name"), s.get("description")
        t["poster"] = s.get("cover_portrait_image_url") or None  # never fall back to the landscape cover
        t["backdrop"] = s.get("cover_landscape_image_url")
        t["genres"] = [x.strip() for x in (s.get("genre") or "").split(",") if x.strip()]
        if not t["genres"]:
            # "genre" is blank on many series; the page shows the genre chips from series_tag entries of type "tag"
            for tag in s.get("series_tag") or []:
                if tag.get("type") == "tag":
                    t["genres"] += [x.get("name").strip() for x in tag.get("tags") or []
                                    if (x.get("name") or "").strip() and x.get("name").strip() not in t["genres"]]
        t["series_id"] = s.get("series_id")
        try:
            import datetime
            t["year"] = datetime.datetime.utcfromtimestamp(int(s["release_time"])).year
        except Exception:  # noqa: BLE001
            pass
        t["cast"] = [{"name": a.get("name")} for a in s.get("actor") or [] if a.get("name")]
        for tag in s.get("series_tag") or []:
            if tag.get("type") in ("director", "writer", "producer"):
                t["crew"] += [{"name": x.get("name"), "job": tag["type"].title()} for x in tag.get("tags") or []]
        try:
            t["episodes_count"] = int(s.get("released_product_total") or 0) or None
        except ValueError:
            pass
        eps = [episode(id=pid, url=u) for pid, u in eps_urls]
        last = eps[-1]
        last.update(number=cur.get("number"), title=cur.get("synopsis"), description=cur.get("description"),
                    thumbnail=cur.get("cover_image_url"), duration=cur.get("time_duration"))
        prods = self._products(s.get("series_id")) if s.get("series_id") else []
        if prods:
            urls = {str(pid): u for pid, u in eps_urls}
            slug = RX.search(url).group(2) if RX.search(url) else ""
            sd = (s.get("description") or "").strip()
            eps = []
            for p in prods:
                if (num_raw := str(p.get("number") or "0")) in ("0", "") and "إعلان" in (p.get("synopsis") or ""):
                    continue  # trailer clip, not an episode
                pid = str(p.get("product_id"))
                d = (p.get("description") or "").strip()
                try:
                    num = int(p.get("number"))
                except (TypeError, ValueError):
                    num = None
                try:
                    dur = int(p.get("time_duration")) or None
                except (TypeError, ValueError):
                    dur = None
                eps.append(episode(number=num, id=pid, title=(p.get("synopsis") or "").strip() or None,
                                   description=d if d and d != sd else None,  # most episodes repeat the show synopsis
                                   thumbnail=p.get("cover_image_url"), duration=dur,
                                   url=urls.get(pid) or "https://www.viu.com/ott/sa/ar/vod/%s/%s" % (pid, slug)))
            eps.sort(key=lambda e: e["number"] or 0)
        t["seasons"] = [{"number": 1, "id": s.get("series_id"), "title": None, "episodes": eps}]
        return finalize(t)
