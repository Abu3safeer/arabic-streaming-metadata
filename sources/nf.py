"""Netflix (SA catalog): public title page JSON-LD (ar + en) + no-login web GraphQL for seasons/episodes."""
import atexit
import json
import os
import re
import threading

from core import Http, new_title, episode, from_page, sitemap_urls, finalize, _people
from sources._netflix_client import NetflixClient, season_list, season_number


# Generic grey artwork Netflix serves to non-SA (e.g. US runner) IPs for some titles; never keep it as a poster.
BOX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "NF.boxshots.json")
# "similar titles" rows on every title page carry that title's portrait boxshot (videoId -> url)
BOX_RX = re.compile(r'"videoId":(\d+),"title":"(?:[^"\\]|\\.)*","boxshot300":\{[^}]*?"url":"(https:[^"]+)"')


def _unescape(s):
    return re.sub(r"\\x([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), s)


PLACEHOLDERS = ("37QsK15PXaizta7bPDhtTdm9IUKiyJvPI0TZ", "cPKQ_PL7t8lKv5ILdrygtmygLL")


class Source:
    code, name = "NF", "Netflix"
    SCHEMA = 2  # v2: crew from JSON-LD directors/creators, movie year from latestYear, en episode fallback

    def __init__(self):
        self.http = Http(min_interval=0.3)
        self.nf = NetflixClient(country="sa")
        self.lock, self.dirty = threading.Lock(), 0
        try:
            self.boxes = json.load(open(BOX))
        except (OSError, ValueError):
            self.boxes = {}
        atexit.register(self._save)

    def _save(self):
        with self.lock:
            if self.dirty:
                os.makedirs(os.path.dirname(BOX), exist_ok=True)
                json.dump(self.boxes, open(BOX, "w"), sort_keys=True)
                self.dirty = 0

    def _harvest(self, page):
        found = {vid: _unescape(u) for vid, u in BOX_RX.findall(page)}
        with self.lock:
            new = {k: v for k, v in found.items() if k not in self.boxes}
            self.boxes.update(new)
            self.dirty += len(new)
        if self.dirty > 300:
            self._save()

    def list_titles(self):
        seen = set()
        page = self.http.text("https://www.netflix.com/sitemap/index")  # HTML list of every title id
        for tid in re.findall(r"sitemap/title/(\d+)", page):
            if tid not in seen:
                seen.add(tid)
                yield tid, "https://www.netflix.com/sa/title/%s" % tid, None

    def fetch_title(self, tid, url):
        t = new_title(self.code, tid, url, source="netflix-web+graphql")
        r = self.http.get(url)
        if r.status_code != 200:
            return None  # not available in SA
        ld = from_page(t, r.text, "ar")
        self._harvest(r.text)
        # Netflix JSON-LD uses the plural keys "directors"/"creators" (core.from_page only reads "director"/"creator")
        if not t["crew"]:
            t["crew"] = [{"name": n, "job": "Director"} for n in _people(ld.get("directors"))] + \
                       [{"name": n, "job": "Creator"} for n in _people(ld.get("creators"))]
        # Movies: latestYear is the release year, while JSON-LD dateCreated is when the movie was added to Netflix.
        # Series keep the existing value (JSON-LD dateCreated/startDate): there latestYear follows startDate, which
        # moves with the newest season, so it is not the first release year.
        m = re.search(r'"latestYear":(\d{4})', r.text)
        if m and (ld.get("@type") == "Movie" or not t["year"]):
            t["year"] = int(m.group(1))
        if not (t["title"]["ar"] or "").strip() and not (t["description"]["ar"] or "").strip():
            if '"name": " "' in r.text or '"name":" "' in r.text or "numberOfSeasons" in r.text or '"@type"' in r.text:
                return None  # Netflix SA publishes this id as a blank shell (name " ", placeholder art): nothing to save
            # page came back without its title data (cut off / wrong variant): retry later, never save an empty record
            raise RuntimeError("title page without title/description")
        if t["poster"] and any(p in t["poster"] for p in PLACEHOLDERS):
            t["poster"] = None
        land, t["poster"] = t["poster"], self.boxes.get(tid)  # portrait boxshot when known, else landscape fallback
        t["backdrop"] = land
        if not t["poster"]:
            t["poster"] = land
        r_en = self.http.get("https://www.netflix.com/sa-en/title/%s" % tid,
                             headers={"Accept-Language": "en-US,en;q=0.9"})
        if r_en.status_code == 200:
            en = new_title(self.code, tid, url)
            from_page(en, r_en.text, "en")
            t["title"]["en"], t["description"]["en"] = en["title"]["en"], en["description"]["en"]
        if t["type"] != "movie":
            v = self.nf.seasons(tid, "ar-SA")
            for i, sn in enumerate(season_list(v), 1):
                eps = []
                for e in self.nf.season_episodes(sn["videoId"], "ar-SA"):
                    art = e.get("artwork") or {}
                    syn = e.get("contextualSynopsis") or {}
                    eps.append(episode(number=e.get("number"), id=e.get("videoId"), title=e.get("title"),
                                       description=syn.get("text") if isinstance(syn, dict) else None,
                                       thumbnail=art.get("url") if isinstance(art, dict) else None,
                                       duration=e.get("runtimeSec"),
                                       air_date=(e.get("availabilityStartTime") or "")[:10] or None,
                                       url="https://www.netflix.com/watch/%s" % e.get("videoId")))
                t["seasons"].append({"number": season_number(sn, i), "id": str(sn["videoId"]),
                                     "title": sn.get("title"), "episodes": eps})
            if not t["seasons"] and r_en.status_code == 200 and '"__typename":"Episode"' in r_en.text:
                # Some shows have no seasons in the ar-SA GraphQL/page (Arabic episode metadata missing) while the
                # English page and the en locale GraphQL list them: take that list (English titles/synopses).
                v = self.nf.seasons(tid, "en-US")
                for i, sn in enumerate(season_list(v), 1):
                    eps = []
                    for e in self.nf.season_episodes(sn["videoId"], "en-US"):
                        art = e.get("artwork") or {}
                        syn = e.get("contextualSynopsis") or {}
                        eps.append(episode(number=e.get("number"), id=e.get("videoId"), title=e.get("title"),
                                           description=syn.get("text") if isinstance(syn, dict) else None,
                                           thumbnail=art.get("url") if isinstance(art, dict) else None,
                                           duration=e.get("runtimeSec"),
                                           air_date=(e.get("availabilityStartTime") or "")[:10] or None,
                                           url="https://www.netflix.com/watch/%s" % e.get("videoId")))
                    t["seasons"].append({"number": season_number(sn, i), "id": str(sn["videoId"]),
                                         "title": sn.get("title"), "episodes": eps})
            if t["seasons"]:
                t["type"] = "series"
            else:
                # The no-login GraphQL answers for the caller's IP country: from a non-SA runner (GitHub Actions)
                # SA-only series come back with no seasons. Keep the episode lists fetched earlier from an SA IP.
                old = self._old(tid)
                if old and old.get("seasons"):
                    t["seasons"], t["type"] = old["seasons"], old.get("type") or "series"
        return finalize(t)

    @staticmethod
    def _old(tid):
        try:
            return json.load(open(os.path.join(os.path.dirname(BOX), "..", "data", "NF", "%s.json" % tid)))
        except (OSError, ValueError):
            return None
