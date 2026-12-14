"""Viu (Saudi storefront, Arabic): public sitemap of episode pages, grouped per series; series metadata
(poster, description, cast, genres) comes from the server-rendered page data (__NEXT_DATA__ / JSON-LD)."""
import json
import re
import urllib.parse

from core import Http, new_title, episode, sitemap_urls, finalize

SM = "https://www.viu.com/ott/sa/v1/sitemap/sa-ar-vod-01.xml"
RX = re.compile(r"viu\.com/ott/sa/ar/vod/(\d+)/([^/?#]+)")


class Source:
    code, name = "VIU", "Viu"

    def __init__(self):
        self.http = Http(min_interval=0.5)
        self.groups = None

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
        t["poster"] = s.get("cover_portrait_image_url") or s.get("cover_image_url")
        t["backdrop"] = s.get("cover_landscape_image_url")
        t["genres"] = [x for x in (s.get("genre") or "").split(",") if x]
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
        t["seasons"] = [{"number": 1, "id": s.get("series_id"), "title": None, "episodes": eps}]
        return finalize(t)
