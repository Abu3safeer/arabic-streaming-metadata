"""STC TV (Saudi, Arabic): the app's public mpx (thePlatform) catalog feeds. Series/movies with Arabic titles,
descriptions, posters, year, genres, credits; episodes per series (season/episode numbers, thumbnails, runtime)."""
import base64
from urllib.parse import quote

from core import Http, new_title, episode, finalize

PA = "http://data.entertainment.tv.theplatform.eu/entertainment/data/ProgramAvailability/"


def web_url(typ, num, guid):
    """The title's details overlay on the public web app, opened as a signed-out guest:
    https://web.stctv.com/ar?<movie|series>=<base64 ProgramAvailability URI>&guid=<base64 guid>&guestExplore=1.
    guestExplore=1 is the web app's own guest-browse switch (what its "Explore" button sets); without it a fresh
    load is sent to /en/login. The root path "/" with a query string returns an empty file, so the /ar path is used."""
    b = lambda v: quote(base64.b64encode(str(v).encode()).decode(), safe="")
    return "https://web.stctv.com/ar?%s=%s&guid=%s&guestExplore=1" % (
        "movie" if typ == "movie" else "series", b(PA + str(num)), b(guid or ""))

FEED = "https://feed.entertainment.tv.theplatform.eu/f/BgsWgC/p-gm-all-vods?form=cjson&count=true"
PAGE = 500


def feed_url(num):
    """Public catalog feed entry (JSON); used as url only when an entry has no guid."""
    return FEED + "&byId=" + str(num)


def _thumb(e, *kinds):
    th = e.get("thumbnails") or {}
    for k in kinds:
        u = (th.get(k + "-highestResolution") or th.get(k) or {}).get("url")
        if u:
            return u
    return None


def _loc(e, k):
    return (e.get(k + "Localized") or {}).get("ar")


class Source:
    code, name = "STC", "STC TV"

    def __init__(self):
        self.http = Http(min_interval=0.3)

    def list_titles(self):
        for typ in ("series", "movie"):
            start = 1
            while True:
                d = self.http.json(FEED + "&byProgramType=%s&range=%d-%d" % (typ, start, start + PAGE - 1))
                ents = d.get("entries") or []
                for e in ents:
                    num = e["id"].rsplit("/", 1)[-1]
                    yield "%s-%s" % (typ, num), FEED + "&byId=" + num, str(e.get("updated") or "")
                start += PAGE
                if not ents or start > (d.get("totalResults") or 0):
                    break

    def fetch_title(self, tid, url):
        typ, num = tid.split("-", 1)
        ents = self.http.json(url).get("entries") or []
        if not ents:
            return None
        e = ents[0]
        t = new_title(self.code, tid, web_url(typ, num, e.get("guid")) if e.get("guid") else feed_url(num),
                      source="stctv-mpx-feed", type=typ)
        t["title"]["ar"], t["title"]["en"] = _loc(e, "title") or _loc(e, "sortTitle"), e.get("title")
        t["description"]["ar"] = _loc(e, "longDescription") or _loc(e, "description")
        t["description"]["en"] = e.get("longDescription") or e.get("description")
        t["poster"] = _thumb(e, "portrait", "poster")
        t["backdrop"] = _thumb(e, "landscape")
        t["year"] = e.get("year")
        t["genres"] = [x.get("titleLocalized", {}).get("ar") or x.get("title") for x in e.get("tags") or []
                       if x.get("scheme") == "Genre"]
        t["guid"] = e.get("guid")
        for c in e.get("credits") or []:
            n = c.get("personName") or c.get("name")
            if not n:
                continue
            if (c.get("creditType") or "").lower() in ("actor", "cast"):
                t["cast"].append({"name": n, "character": c.get("characterName")})
            else:
                t["crew"].append({"name": n, "job": c.get("creditType")})
        if typ == "movie":
            t["duration_sec"] = e.get("runtime")
            return finalize(t)
        seasons, start = {}, 1
        while True:
            d = self.http.json(FEED + "&byProgramType=episode&bySeriesId=%s&range=%d-%d" % (num, start, start + PAGE - 1))
            for x in d.get("entries") or []:
                if x.get("seriesId") and not x["seriesId"].endswith("/" + str(e.get("guid"))):
                    continue  # safety: filter not applied
                sn = x.get("tvSeasonNumber") or 1
                seasons.setdefault(sn, []).append(episode(
                    number=x.get("tvSeasonEpisodeNumber") or x.get("seriesEpisodeNumber"), id=x["id"].rsplit("/", 1)[-1],
                    title=_loc(x, "title") or x.get("title"), description=_loc(x, "description") or x.get("description"),
                    thumbnail=_thumb(x, "landscape", "portrait"), duration=x.get("runtime")))
            start += PAGE
            if not d.get("entries") or start > (d.get("totalResults") or 0):
                break
        t["seasons"] = [{"number": n, "id": None, "title": None,
                         "episodes": sorted(v, key=lambda z: z["number"] or 0)} for n, v in sorted(seasons.items())]
        return finalize(t)
