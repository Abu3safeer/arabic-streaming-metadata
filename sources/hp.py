"""Hilal Play (Arabic): public sitemap of /ar/detail/<code> pages + the web app's public content API
(x-lang: ar): title, storyline, posters, genres, cast, director; seasons and episodes with thumbnails."""
import re

from core import Http, need_ok, new_title, episode, sitemap_urls, finalize

B = "https://content.hilalplay.com/"
H = {"platform": "web", "x-platform": "web", "x-lang": "ar", "x-app-version": "6.6.25", "Accept": "application/json"}


# Verified platform poster errors (2026-12-18): for these titles verticalPoster/mobileVerticalThumbnailUrl is only a
# portrait crop of the landscape still/backdrop with a title overlay (or a collage of stills), not a genuine portrait
# poster; no other image field of the API publishes one either. Keep the backdrop, set poster to null.
NO_GENUINE_POSTER = {
    "all-felicities-are-possible", "black-box-of-the-earth-antarctica", "children-of-heaven",
    "eshna-w-shifna", "exporter", "hide-and-seek", "his-name-is-yunus", "mysteries-of-history",
    "new-life", "of-beliefs-and-lives", "parole", "rikki-in-turkiye", "seddulbahir-32-hours",
    "sustain-the-tradition", "the-journey-of-turkish-archery", "the-last-celebration",
    "the-lost-silhouettes-of-the-east", "the-new-addition-to-the-family", "water-walk",
}


class Source:
    code, name = "HP", "Hilal Play"
    SCHEMA = 3  # v3: drop verified non-poster portrait crops (NO_GENUINE_POSTER); bump makes the daily run re-fetch existing titles

    def __init__(self):
        self.http = Http(min_interval=0.35, headers=H)

    def list_titles(self):
        seen = set()
        for u in sitemap_urls(self.http, "https://www.hilalplay.com/sitemap-ar.xml"):
            m = re.search(r"/ar/detail/([^/?#]+)$", u)
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                yield m.group(1), "https://hilalplay.com/ar/detail/" + m.group(1), None

    def fetch_title(self, tid, url):
        r = self.http.get(B + "series/findById?code=" + tid)
        if r.status_code in (400, 404, 410):
            return None
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        x = r.json().get("data") or {}
        if not x.get("title"):
            return None
        is_movie = bool(x.get("movie")) and not x.get("seasonCount")
        t = new_title(self.code, tid, url, source="hilalplay-public-api", type="movie" if is_movie else "series")
        t["title"]["ar"] = x.get("title")
        t["description"]["ar"] = x.get("storyline") or x.get("info")
        # English name/storyline: the same public API with x-lang: en (the site's English UI)
        try:
            re_ = self.http.get(B + "series/findById?code=" + tid, headers={"x-lang": "en"})
            xe = (re_.json().get("data") or {}) if need_ok(re_, "English details") else {}
        except ValueError:
            xe = {}
        te, de = (xe.get("title") or "").strip() or None, (xe.get("storyline") or xe.get("info") or "").strip() or None
        t["title"]["en"] = te if te and te != (x.get("title") or "").strip() else None
        t["description"]["en"] = de if de and de != (t["description"]["ar"] or "").strip() else None
        t["poster"] = None if tid in NO_GENUINE_POSTER else \
            (x.get("verticalPoster") or x.get("mobileVerticalThumbnailUrl") or x.get("webThumbnailUrl"))
        t["backdrop"] = x.get("horizontalPoster") or x.get("hdImage")
        y = str(x.get("productionDate") or "")[:4]
        t["year"] = int(y) if y.isdigit() else None
        t["genres"] = [g.get("title") for g in x.get("genres") or [] if g.get("title")]
        t["cast"] = [{"name": c.get("fullName")} for c in x.get("cast") or [] if c.get("fullName")]
        for k, job in (("director", "Director"), ("producer", "Producer")):
            v = x.get(k)
            if v and v not in ("Director", "Licensor", "Producer"):
                t["crew"].append({"name": v, "job": job})
        if is_movie:
            t["duration_sec"] = (x.get("movie") or {}).get("duration")
            return finalize(t)
        t["seasons_count"] = x.get("seasonCount") or None
        seasons = self.http.json(B + "series/seasons?seriesId=%s" % x["id"]).get("data") or []
        for s in seasons:
            eps, off = [], 0
            while off < 1000:
                d = self.http.json(B + "video/episodesOfSeason?seasonId=%s&offset=%d&limit=50" % (s["id"], off)).get("data") or []
                for e in d:
                    eps.append(episode(number=e.get("videoIndex"), id=e.get("id"), title=e.get("title"),
                                       description=e.get("storyline") or e.get("info"),
                                       thumbnail=e.get("webThumbnailUrl") or e.get("hdImage"), duration=e.get("duration"),
                                       url="https://hilalplay.com/ar/watch/%s" % e["code"] if e.get("code") else None))
                if len(d) < 50:
                    break
                off += 50
            t["seasons"].append({"number": s.get("seasonIndex"), "id": s.get("id"), "title": (s.get("title") or "").strip(),
                                 "episodes": sorted(eps, key=lambda z: z["number"] or 0)})
        return finalize(t)
