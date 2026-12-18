"""Shasha (Arabic): the web app's public JSON API (no login). Lists all series and shows; details include
Arabic/English names and descriptions, portrait poster, genres, seasons with every episode (title, thumbnail, duration) and crew."""
from core import Http, new_title, episode, finalize

A = "https://api.shasha.com/api/"
H = {"Origin": "https://shasha.com", "Referer": "https://shasha.com/", "platform": "web", "Accept": "application/json"}


class Source:
    code, name = "SHA", "Shasha"
    SCHEMA = 2  # v2: portrait-only posters (never fall back to landscape large/image artwork)

    def __init__(self):
        self.http = Http(min_interval=0.4, headers=H)

    def list_titles(self):
        seen = set()
        for series in ("true", "false"):
            page = 1
            while True:
                r = self.http.json(A + "video/shows?filter=0&page=%d&limit=24&isSeries=%s" % (page, series))
                res = r["data"]["result"]
                for x in res.get("data") or []:
                    if x["id"] not in seen:
                        seen.add(x["id"])
                        yield str(x["id"]), "https://shasha.com/?id=s%s" % x["id"], None
                if page >= (res.get("totalPages") or 0):
                    break
                page += 1

    def fetch_title(self, tid, url):
        # the web app opens a show's details over the home page with ?id=s<id> (no "s" = looked up as a movie id).
        # /videoDetails/<id> is listed in its route names but has no route: the app redirects it to "page not found".
        url = "https://shasha.com/?id=s%s" % tid
        r = self.http.get(A + "video/detailsElastic/s" + tid)
        if r.status_code in (404, 410):
            return None
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        x = (r.json().get("data") or {}).get("result") or {}
        if not x.get("name"):
            return None
        t = new_title(self.code, tid, url, source="shasha-api", type="series")
        names, descs = x.get("names") or {}, x.get("descriptions") or {}
        t["title"]["ar"], t["title"]["en"] = names.get("ar") or x.get("name"), names.get("en")
        t["description"]["ar"], t["description"]["en"] = descs.get("ar") or x.get("description"), descs.get("en")
        # only the portrait artwork fields are posters; large/image are landscape artwork (never use them as poster)
        landscape = {x.get("featuredImageLandscape"), x.get("image"), x.get("large")}
        poster = x.get("portraitImage") or x.get("portraitMedium") or x.get("portraitThumbnail")
        t["poster"] = poster if poster and poster not in landscape else None
        t["backdrop"] = x.get("featuredImageLandscape") or x.get("image") or None
        t["genres"] = [g.get("name") for g in x.get("genres") or [] if g.get("name")]
        t["content_rating"] = x.get("rating") or None
        y = str(x.get("date") or "")[:4]
        t["year"] = int(y) if y.isdigit() else None
        try:
            t["seasons_count"] = int(x.get("nbrOfSeasons") or 0) or None
        except ValueError:
            pass
        seen = set()
        for key, s in sorted((x.get("seasons") or {}).items(), key=lambda kv: int(kv[0]) if str(kv[0]).isdigit() else 0):
            for role, job in (("artists", None), ("hosts", "Host"), ("directors", "Director"), ("authors", "Writer"),
                              ("crew", None)):
                for p in s.get(role) or []:
                    n = p.get("name") if isinstance(p, dict) else p
                    if not n or (n, role) in seen:
                        continue
                    seen.add((n, role))
                    if job:
                        t["crew"].append({"name": n, "job": p.get("role") if isinstance(p, dict) and p.get("role") else job})
                    else:
                        t["cast"].append({"name": n})
            eps = []
            for e in s.get("episodes") or []:
                et, ed = e.get("titles") or {}, e.get("descriptions") or {}
                eps.append(episode(number=e.get("episode"), id=e.get("id"), title=et.get("ar") or e.get("title"),
                                   description=ed.get("ar") or e.get("description") or None,
                                   thumbnail=e.get("image") or e.get("medium"), duration=e.get("duration") or None))
            t["seasons"].append({"number": s.get("seasonNumber") or (int(key) if str(key).isdigit() else None),
                                 "id": s.get("id"), "title": (s.get("titles") or {}).get("ar") or s.get("title"),
                                 "episodes": eps})
        return finalize(t)
