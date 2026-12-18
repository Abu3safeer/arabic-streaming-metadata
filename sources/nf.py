"""Netflix (SA catalog): public title page JSON-LD (ar + en) + no-login web GraphQL for seasons/episodes."""
import atexit
import json
import os
import re
import threading

ARABIC_RX = re.compile(r"[\u0600-\u06FF]")

from core import Http, need_ok, new_title, episode, from_page, sitemap_urls, finalize, _people
from sources._netflix_client import NetflixClient, season_list, season_number


# Generic grey artwork Netflix serves to non-SA (e.g. US runner) IPs for some titles; never keep it as a poster.
BOX = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "NF.boxshots.json")
# "similar titles" rows on every title page carry that title's portrait boxshot (videoId -> url)
BOX_RX = re.compile(r'"videoId":(\d+),"title":"(?:[^"\\]|\\.)*","boxshot300":\{[^}]*?"url":"(https:[^"]+)"')


def _unescape(s):
    return re.sub(r"\\x([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), s)


PLACEHOLDERS = ("37QsK15PXaizta7bPDhtTdm9IUKiyJvPI0TZ", "cPKQ_PL7t8lKv5ILdrygtmygLL",
                "U6_eu_lw5TPOkLCYXBHQsUANDp0")  # last one = Netflix's grey "unavailable" boxshot (status GRAY_BOX)
# Netflix web app's own title-page persisted query: customThumbnail[0].Boxshot600 is the title's portrait boxshot
LODP_QID = "eb2fd9da-b94d-40d2-b470-a04c7b93fca7"
LODP_VERSION = 102


def _real_boxshot(b):
    """True when a GraphQL image object is a genuine resolved boxshot (not the grey placeholder Netflix serves
    for titles without artwork: status GRAY_BOX / available false / key unavailable)."""
    if not isinstance(b, dict) or not b.get("url"):
        return False
    if b.get("available") is False or b.get("status") not in (None, "RESOLVED") or b.get("key") == "unavailable":
        return False
    return not any(p in b["url"] for p in PLACEHOLDERS)


class Source:
    code, name = "NF", "Netflix"
    SCHEMA = 4  # v4: crew/year fixes, en episode fallback (lang "en"), Arabic text via direct ar-SA season query

    def __init__(self):
        self.http = Http(min_interval=0.3)
        self.nf = NetflixClient(country="sa")
        self.lock, self.dirty = threading.Lock(), 0
        try:
            self.boxes = json.load(open(BOX, encoding="utf-8"))
        except (OSError, ValueError):
            self.boxes = {}
        atexit.register(self._save)

    def _save(self):
        with self.lock:
            if self.dirty:
                os.makedirs(os.path.dirname(BOX), exist_ok=True)
                json.dump(self.boxes, open(BOX, "w", encoding="utf-8"), sort_keys=True)
                self.dirty = 0

    def _harvest(self, page):
        found = {vid: _unescape(u) for vid, u in BOX_RX.findall(page)
                 if not any(p in _unescape(u) for p in PLACEHOLDERS)}
        with self.lock:
            new = {k: v for k, v in found.items() if not self.boxes.get(k)}
            self.boxes.update(new)
            self.dirty += len(new)
        if self.dirty > 300:
            self._save()

    def _boxshot(self, tid):
        """Own portrait boxshot from Netflix's title-page GraphQL (Boxshot600); empty marker when none exists."""
        try:
            payload = {"operationName": "LodpTitleAndPlansPageQuery",
                       "variables": {"videoId": int(tid), "titleId": str(tid), "opaqueImageFormat": "JPG",
                                     "transparentImageFormat": "PNG", "thumbnailVideoId": int(tid),
                                     "hasValidThumbnailVideoId": True, "useBakedInPlayThumbnail": False,
                                     "useFromWatchSupplements": False, "isModernizedSignup": False},
                       "extensions": {"persistedQuery": {"id": LODP_QID, "version": LODP_VERSION}}}
            d = self.nf.graphql(payload, "ar-SA")
        except Exception:  # noqa: BLE001 - transient failure: leave unknown so the next refresh retries
            return None
        if d.get("errors"):
            return None
        ct = ((d.get("data") or {}).get("customThumbnail") or [])
        url = None
        if ct and ct[0]:
            # Never accept a thumbnail that Netflix returned for another videoId (mapping guard).
            vid = ct[0].get("videoId")
            if vid is not None and str(vid) != str(tid):
                return None
            b = ct[0].get("Boxshot600") or {}
            if _real_boxshot(b):
                url = _unescape(b["url"])
        if not url:
            # GraphQL answers for the caller's IP country (videos[0] missing / blank-shell title " " / grey GRAY_BOX
            # for titles outside that country's catalogue). Never cache a negative marker from such an answer:
            # return unknown so a fetch from the SA catalogue retries and can still find the real boxshot.
            return None
        with self.lock:
            self.boxes[tid] = url  # only genuine RESOLVED boxshots are cached; no "" negative markers
            self.dirty += 1
        if self.dirty > 300:
            self._save()
        return url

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
        if not need_ok(r):
            return None  # not available in SA (a block such as 403 raises instead)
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
        land = t["poster"]
        if tid not in self.boxes:
            self._boxshot(tid)
        t["poster"] = self.boxes.get(tid) or None  # portrait boxshot when known; never a landscape poster
        t["backdrop"] = land
        r_en = self.http.get("https://www.netflix.com/sa-en/title/%s" % tid,
                             headers={"Accept-Language": "en-US,en;q=0.9"})
        if need_ok(r_en, "English page"):
            en = new_title(self.code, tid, url)
            from_page(en, r_en.text, "en")
            t["title"]["en"], t["description"]["en"] = en["title"]["en"], en["description"]["en"]
        if t["type"] != "movie":
            t["seasons"] = self._seasons(tid, "ar-SA")
            if not any(sn["episodes"] for sn in t["seasons"]):
                # Approved by Abdulaziz (2026-12-16): shows with no Arabic seasons/episodes take the English list
                # (en locale GraphQL; English episode titles/synopses). Arabic stays the priority: English is used
                # only when the ar-SA list has no episodes. English-sourced seasons/episodes are marked lang "en".
                old = self._old(tid)
                old_eps = [e for sn in (old or {}).get("seasons") or [] for e in sn.get("episodes") or []]
                if old_eps and not all(e.get("lang") == "en" for e in old_eps):
                    # Arabic episodes saved earlier (e.g. ar-SA list empty only temporarily / from a non-SA runner):
                    # keep them rather than replacing Arabic with English.
                    t["seasons"] = old["seasons"]
                else:
                    en_seasons = self._seasons(tid, "en-US", lang="en")
                    if any(sn["episodes"] for sn in en_seasons):
                        # The ar-SA show query lists no seasons for these shows, but asking a season id directly
                        # with locale ar-SA returns Arabic episode titles/synopses for some of them (verified
                        # 2026-12-16 from the box and the home PC). Take the Arabic text per episode id; episodes
                        # without Arabic text keep the English text and lang "en".
                        self._arabic_by_season(en_seasons)
                        t["seasons"] = en_seasons
            if t["seasons"]:
                t["type"] = "series"
            else:
                # The no-login GraphQL answers for the caller's IP country: from a non-SA runner (GitHub Actions)
                # SA-only series come back with no seasons. Keep the episode lists fetched earlier from an SA IP.
                old = self._old(tid)
                if old and old.get("seasons"):
                    t["seasons"], t["type"] = old["seasons"], old.get("type") or "series"
        return finalize(t)

    def _arabic_by_season(self, seasons):
        for sn in seasons:
            if not sn["episodes"] or not sn.get("id"):
                continue
            ar = {}
            for e in self.nf.season_episodes(sn["id"], "ar-SA"):
                ar[str(e.get("videoId"))] = e
            if not ar:
                continue
            for ep in sn["episodes"]:
                a = ar.get(ep["id"])
                if not a:
                    continue
                got = False
                if ARABIC_RX.search(a.get("title") or ""):
                    ep["title"] = a["title"]
                    got = True
                syn = a.get("contextualSynopsis") or {}
                text = syn.get("text") if isinstance(syn, dict) else None
                if text and ARABIC_RX.search(text):
                    ep["description"] = text
                    got = True
                if got:
                    ep.pop("lang", None)
            if not all(ep.get("lang") == "en" for ep in sn["episodes"]):
                sn.pop("lang", None)

    def _seasons(self, tid, locale, lang=None):
        out = []
        for i, sn in enumerate(season_list(self.nf.seasons(tid, locale)), 1):
            eps = []
            for e in self.nf.season_episodes(sn["videoId"], locale):
                art = e.get("artwork") or {}
                syn = e.get("contextualSynopsis") or {}
                ep = episode(number=e.get("number"), id=e.get("videoId"), title=e.get("title"),
                             description=syn.get("text") if isinstance(syn, dict) else None,
                             thumbnail=art.get("url") if isinstance(art, dict) else None,
                             duration=e.get("runtimeSec"),
                             air_date=(e.get("availabilityStartTime") or "")[:10] or None,
                             url="https://www.netflix.com/watch/%s" % e.get("videoId"))
                if lang:
                    ep["lang"] = lang
                eps.append(ep)
            season = {"number": season_number(sn, i), "id": str(sn["videoId"]),
                      "title": sn.get("title"), "episodes": eps}
            if lang:
                season["lang"] = lang
            out.append(season)
        return out

    @staticmethod
    def _old(tid):
        try:
            return json.load(open(os.path.join(os.path.dirname(BOX), "..", "data", "NF", "%s.json" % tid), encoding="utf-8"))
        except (OSError, ValueError):
            return None
