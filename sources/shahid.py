"""Shahid (SA): the same anonymous JSON API the shahid.mbc.net web app calls (api2.shahid.net/proxy/v2.1)."""
import json
import re

from core import Http, HttpError, TransientError, new_title, episode, finalize

API = "https://api2.shahid.net/proxy/v2.1/"


def img(u, w=600, h=900):
    return u.replace("{height}", str(h)).replace("{width}", str(w)).replace("{croppingPoint}", "mc") if u else None


class Source:
    code, name = "SHAHID", "Shahid"
    SCHEMA = 2  # v2: audit-fixes (see git log); bump makes the daily run re-fetch existing titles

    def __init__(self):
        self.http = Http(min_interval=0.35, headers={"language": "ar", "Origin": "https://shahid.mbc.net",
                                                     "Referer": "https://shahid.mbc.net/"})

    def _get(self, path, key, obj, lang=None):
        return self.http.json(API + path, params={key: json.dumps(obj), "country": "SA"},
                              headers={"language": lang} if lang else None)

    def list_titles(self):
        for ptype, sub in (("SHOW", "SERIES"), ("SHOW", "PROGRAM"), ("MOVIE", None)):
            page = 0
            while True:
                f = {"pageNumber": page, "pageSize": 100, "productType": ptype}
                if sub:
                    f["productSubType"] = sub
                pl = self._get("product/filter", "filter", f)["productList"]
                for p in pl.get("products") or []:
                    u = ((p.get("productUrl") or {}).get("url"))
                    yield "%s-%s" % (ptype.lower(), p["id"]), u, (p.get("modifiedDate") or "")[:19] or None
                if not pl.get("hasMore") or not pl.get("products"):
                    break
                page += 1

    def fetch_title(self, tid, url):
        ptype, pid = tid.split("-", 1)
        try:
            pm = self._get("product/id", "request", {"id": pid, "productType": ptype.upper()})["productModel"]
        except HttpError as e:
            if e.status == 400:  # sitemap entry the API no longer serves for SA ("content could not be shown")
                return None
            raise
        im = pm.get("image") or {}
        t = new_title(self.code, tid, url or (pm.get("productUrl") or {}).get("url"), source="shahid-api",
                      type="movie" if ptype == "movie" else "series")
        t["title"]["ar"], t["description"]["ar"] = (pm.get("title") or "").strip() or None, pm.get("description")
        # English name/synopsis: the same API with language=en (always fetched; also used when Shahid left the
        # Arabic name empty, where its Arabic page shows "undefined" and the link has an empty slug)
        try:
            en = self._get("product/id", "request", {"id": pid, "productType": ptype.upper()}, lang="en")["productModel"]
        except HttpError:
            en = {}
        t["title"]["en"] = (en.get("title") or "").strip() or None
        t["description"]["en"] = (en.get("description") or "").strip() or None
        if t["description"]["en"] and t["description"]["en"] == (t["description"]["ar"] or "").strip():
            t["description"]["en"] = None  # untranslated: same text as the Arabic one
        if not t["title"]["ar"] or "/shows//" in (t["url"] or "") or "/movies//" in (t["url"] or ""):
            m = re.search(r"/(shows|movies)/([^/]+)/", ((en.get("productUrl") or {}).get("url") or ""))
            if m and t["url"]:
                t["url"] = re.sub(r"/(shows|movies)//", "/%s/%s/" % (m.group(1), m.group(2)), t["url"])
        t["poster"] = img(im.get("posterClean") or im.get("posterImage") or pm.get("thumbnailImage"))
        # landscape art: hero slider, else main image, else the clean landscape / 16:9 thumbnail the app shows on rows
        t["backdrop"] = img(im.get("heroSliderImage") or pm.get("mainImage") or im.get("landscapeClean")
                            or im.get("thumbnailImage") or pm.get("thumbnailImage"), 1920, 1080)
        t["genres"] = [g.get("title") for g in pm.get("genres") or [] if g.get("title")]
        yr = str(pm.get("productionDate") or "")[:4]
        t["year"] = int(yr) if yr.isdigit() else None
        t["cast"] = [{"name": p.get("fullName")} for p in pm.get("persons") or [] if p.get("fullName")]
        for role, job in (("directors", "Director"), ("writers", "Writer"), ("producers", "Producer"),
                          ("presenters", "Presenter")):
            t["crew"] += [{"name": p.get("fullName"), "job": job} for p in pm.get(role) or [] if p.get("fullName")]
        t["episodes_count"] = pm.get("totalNumberOfEpisodes")
        for s in pm.get("seasons") or []:
            try:
                sm = self._get("product/id", "request", {"id": str(s["id"]), "productType": "SEASON"})["productModel"]
            except HttpError:
                sm = {}
            pls = [p for p in sm.get("playlists") or [] if p.get("type") == "EPISODE" and not p.get("playlistType")]
            # a season often lists two "episodes" playlists, one of them empty (count 0): use the fullest one
            pls.sort(key=lambda p: -(p.get("count") or 0))
            eps = []
            if pls:
                page = 0
                while page < 200:  # the API returns 30 per page whatever pageSize says (old cap of 20 pages = 600)
                    try:
                        pl = self._get("product/playlist", "request", {
                        "pageNumber": page, "pageSize": 50, "playListId": pls[0]["id"],
                        "sorts": [{"order": "ASC", "type": "SORTDATE"}], "isDynamicPlaylist": False})["productList"]
                    except HttpError as e:
                        if page:  # the first pages worked: an incomplete list, not an unavailable one
                            raise TransientError("playlist page %d: %s" % (page, e))
                        break  # playlist not available in this country
                    for e in pl.get("products") or []:
                        # the playlist gives the episode synopsis as longDescription ("description" is empty)
                        ed = (e.get("description") or e.get("longDescription") or e.get("shortDescription") or "").strip()
                        eps.append(episode(number=e.get("number"), id=e.get("id"), title=e.get("title") or None,
                                           description=(ed or None) if ed != (e.get("title") or "").strip() else None,
                                           thumbnail=img(e.get("thumbnailImage"), 640, 360),
                                           url=(e.get("productUrl") or {}).get("url"), duration=e.get("duration"),
                                           air_date=(e.get("createdDate") or "")[:10] or None))
                    if not pl.get("hasMore"):
                        break
                    page += 1
            sn = s.get("seasonNumber")
            t["seasons"].append({"number": int(sn) if str(sn).isdigit() else sn, "id": str(s["id"]),
                                 "title": s.get("title"), "episodes": eps})
        return finalize(t)
