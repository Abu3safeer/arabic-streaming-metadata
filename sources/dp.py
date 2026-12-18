"""Dubai Plus (Arabic): public sitemap of series/movie pages + the web app's public content API (no auth):
series details with seasons, cast, posters; episodes per season; movie details via the items endpoint."""
import re
import urllib.parse

from core import Http, new_title, episode, sitemap_urls, finalize

B = "https://d1vr1mlm6fadud.cloudfront.net/content/"
Q = "region=SA&maxParentalRatings=18&language=ar-AE&platform=web"
RX = re.compile(r"/web/ar-AE/(s/series|m/movie)/(\d+)")


# Verified platform data errors (2026-12-18): these portrait assets are not genuine posters.
# - 12 titles share the byte-identical generic AWAN placeholder (podcasts, Fashion Diaries, Hala Weekend).
# - Al Mozea (226950), Walfa (226944) and TeleMed are logo/background-only title cards, not poster art.
# Refetching must never put them back; the affected titles keep their backdrop and get poster = null.
BAD_POSTER_ASSETS = {
    "224851-PODCASTS-IMAGEMOBILE-ar", "225252-PODCASTS-IMAGEMOBILE-ar",
    "225260-PODCASTS-IMAGEMOBILE-ar", "226866-PODCASTS-IMAGEMOBILE-ar",
    "235542-PODCASTS-IMAGEMOBILE-ar", "226510-PODCASTS-IMAGEMOBILE-ar",
    "226680-PODCASTS-IMAGEMOBILE-ar", "226891-PODCASTS-IMAGEMOBILE-ar",
    "226842-PODCASTS-IMAGEMOBILE-ar", "226865-PODCASTS-IMAGEMOBILE-ar",
    "205208-PROGRAMS-IMAGEMOBILE-ar", "209302-PROGRAMS-IMAGEMOBILE-ar",
    "226950-PROGRAMS-IMAGEMOBILE-ar", "226944-PROGRAMS-IMAGEMOBILE-ar",
    "telemed-mob-ar",
}


def _base(url):
    """URL without the resize suffix/extension, so resized variants of one artwork group together."""
    u = re.sub(r"_\d+x\d+_\d+\.(?:jpe?g|png)$", "", url or "", flags=re.I)
    return re.sub(r"\.(?:jpe?g|png)$", "", u, flags=re.I)


def _stem(url):
    return _base(url).rsplit("/", 1)[-1]


def _img(images, portrait=True):
    """Pick a real image of the requested orientation. Never fall back to the other orientation.
    For portraits, keep the first artwork published by the API and take its largest resized variant;
    for landscapes/backdrops, take the largest available (preferring a real backdrop over a small logo)."""
    cand = []
    for i in images or []:
        w, h = i.get("width") or 0, i.get("height") or 0
        if portrait:
            if not h > w or _stem(i.get("url")) in BAD_POSTER_ASSETS:
                continue
        elif not w > h:
            continue
        cand.append(i)
    if not cand:
        return None
    if not portrait:
        return max(cand, key=lambda i: (i.get("width") or 0) * (i.get("height") or 0)).get("url")
    first = _base(cand[0].get("url"))
    same = [i for i in cand if _base(i.get("url")) == first]
    return max(same, key=lambda i: (i.get("width") or 0) * (i.get("height") or 0)).get("url")


def _people(lst):
    return [p.get("personName") for p in lst or [] if p.get("personName")]


class Source:
    code, name = "DP", "Dubai Plus"

    def __init__(self):
        self.http = Http(min_interval=0.35, headers={"Accept": "application/json"})

    def list_titles(self):
        seen = set()
        for u in sitemap_urls(self.http, "https://www.dubaiplus.net/sitemap.xml"):
            m = RX.search(u)
            if m and m.group(2) not in seen:
                seen.add(m.group(2))
                kind = "series" if m.group(1).startswith("s") else "movie"
                yield "%s-%s" % (kind, m.group(2)), u, None

    def fetch_title(self, tid, url):
        kind, uid = tid.split("-", 1)
        if kind == "movie":
            r = self.http.get(B + "items?%s&filterBy=uid&filter=%s&type=movie&origin=mpx&size=5&page=1" % (Q, uid))
            if r.status_code != 200:
                return None if r.status_code in (400, 404) else (_ for _ in ()).throw(RuntimeError("HTTP %s" % r.status_code))
            x = next((c for c in r.json().get("content") or [] if str(c.get("uid")) == uid), None)
            if not x:
                return None
        else:
            r = self.http.get(B + "getSeriesDetails/%s?%s" % (uid, Q))
            if r.status_code != 200:
                return None if r.status_code in (400, 404) else (_ for _ in ()).throw(RuntimeError("HTTP %s" % r.status_code))
            x = r.json()
            if x.get("status") != "Success":
                return None
        t = new_title(self.code, tid, urllib.parse.unquote(url), source="dubaiplus-public-api", type=kind)
        t["title"]["ar"], t["title"]["en"] = x.get("title"), x.get("originalTitle")
        t["description"]["ar"] = x.get("description")
        t["poster"] = _img(x.get("images")) or _img(x.get("seriesImages"))
        t["backdrop"] = _img(x.get("images"), portrait=False) or _img(x.get("logos"), portrait=False)
        t["year"], t["genres"] = x.get("releaseYear"), x.get("genre") or []
        t["content_rating"] = ((x.get("parentalControl") or [{}])[0]).get("rating")
        t["cast"] = [{"name": n} for n in _people(x.get("actor"))]
        t["crew"] = [{"name": n, "job": "Director"} for n in _people(x.get("director"))]
        if kind == "movie":
            t["duration_sec"] = int(x["displayDuration"]) // 1000 if x.get("displayDuration") else None
            return finalize(t)
        t["seasons_count"] = x.get("seasonsCount")
        for s in x.get("seasons") or []:
            if not t["description"]["ar"]:
                t["description"]["ar"] = s.get("description")
            for n in _people(s.get("actor")):
                if {"name": n} not in t["cast"]:
                    t["cast"].append({"name": n})
            for n in _people(s.get("director")):
                if {"name": n, "job": "Director"} not in t["crew"]:
                    t["crew"].append({"name": n, "job": "Director"})
            eps, page = [], 1
            while page <= 10:
                d = self.http.json(B + "items?%s&filterBy=season&filter=%s&type=episode&origin=mpx&size=100&page=%d"
                                   % (Q, s["uid"], page))
                for e in d.get("content") or []:
                    eps.append(episode(number=e.get("episodeNumber"), id=e.get("uid"), title=e.get("title"),
                                       description=e.get("description") or None,
                                       thumbnail=_img(e.get("images"), portrait=False),
                                       duration=int(e["displayDuration"]) // 1000 if e.get("displayDuration") else None))
                if page >= (d.get("totalPages") or 1):
                    break
                page += 1
            t["seasons"].append({"number": s.get("seasonNumber"), "id": s.get("uid"), "title": s.get("title"),
                                 "description": s.get("description"), "episodes_count": s.get("numberOfEpisodes"),
                                 "episodes": sorted(eps, key=lambda z: z["number"] or 0)})
        return finalize(t)
