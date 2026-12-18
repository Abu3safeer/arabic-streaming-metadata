"""STC TV (Saudi, Arabic): the app's public mpx (thePlatform) catalog feeds. Series/movies with Arabic titles,
descriptions, posters, year, genres, credits; episodes per series (season/episode numbers, thumbnails, runtime)."""
import base64
from urllib.parse import quote

from core import Http, TransientError, new_title, episode, finalize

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
PERSONS = "https://feed.entertainment.tv.theplatform.eu/f/BgsWgC/p-gm-all-person?form=cjson"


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


def _poster(e):
    """Portrait key art only: the feed sometimes files a landscape 16:9 graphic under the portrait thumbnail
    (e.g. ESCL0030400_STARZ.jpg, 1920x1080); the thumbnail's own width/height expose that, so skip it and
    let the title keep its landscape backdrop with poster=null instead of showing a landscape as a poster."""
    th = e.get("thumbnails") or {}
    for k in ("portrait", "poster"):
        for kk in (k + "-highestResolution", k):
            x = th.get(kk) or {}
            u = x.get("url")
            if not u:
                continue
            w, h = x.get("width") or 0, x.get("height") or 0
            if w and h and w >= h:
                continue
            return u
    return None


def _loc(e, k):
    return (e.get(k + "Localized") or {}).get("ar")


class Source:
    code, name = "STC", "STC TV"
    SCHEMA = 3  # v2: cast/crew from the web app's own cast & crew feed (p-gm-all-person?byCredits=byProgramId=<id>)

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

    def cast_crew(self, num, prog_guid, t):
        """Cast & crew the web app's details panel shows: the public person feed filtered by the program's credits.
        Person names in Arabic (titleLocalized.ar), role = creditType of that person's credit on this program."""
        start = 1
        while True:
            d = self.http.json("%s&byCredits=byProgramId%%3D%s&range=%d-%d" % (PERSONS, num, start, start + 99))
            ents = d.get("entries") or []
            for p in ents:
                cr = [c for c in p.get("credits") or []
                      if str(c.get("programId") or "").rsplit("/", 1)[-1] in (str(num), str(prog_guid))]
                if not cr:
                    continue
                cr.sort(key=lambda c: c.get("order") if isinstance(c.get("order"), (int, float)) else 999)
                name = (p.get("titleLocalized") or {}).get("ar") or p.get("title")
                if not name:
                    continue
                role = cr[0].get("creditType") or ""
                if role.lower() in ("actor", "cast", "voice"):
                    if {"name": name} not in t["cast"]:
                        t["cast"].append({"name": name})
                elif {"name": name, "job": role or None} not in t["crew"]:
                    t["crew"].append({"name": name, "job": role or None})
            start += 100
            if not ents or start > (d.get("totalResults") or len(ents)):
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
        t["poster"] = _poster(e)
        t["backdrop"] = _thumb(e, "landscape")
        t["year"] = e.get("year")
        t["genres"] = [x.get("titleLocalized", {}).get("ar") or x.get("title") for x in e.get("tags") or []
                       if x.get("scheme") == "Genre"]
        t["guid"] = e.get("guid")
        # age rating the feed carries (scheme urn:www.citc.gov.sa, e.g. "family", "+15")
        t["content_rating"] = next((r.get("rating") for r in e.get("ratings") or [] if r.get("rating")), None)
        for c in e.get("credits") or []:
            n = c.get("personName") or c.get("name")
            if not n:
                continue
            if (c.get("creditType") or "").lower() in ("actor", "cast"):
                t["cast"].append({"name": n, "character": c.get("characterName")})
            else:
                t["crew"].append({"name": n, "job": c.get("creditType")})
        try:
            self.cast_crew(num, e.get("guid"), t)
        except TransientError:
            raise
        except Exception:  # noqa: BLE001  (cast is optional: an odd answer never fails the title)
            pass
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
