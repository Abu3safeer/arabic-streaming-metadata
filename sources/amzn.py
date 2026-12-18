"""Amazon Prime Video (Arabic): public storefront pages list titles; each public detail page embeds its data
(dv-web-page-hydration-data: header detail, seasons, episode list with synopsis/thumbnails).

Two modes, picked from the territory Prime Video gives the caller's IP:
- SA (a Saudi IP, e.g. the maintainer machine): storefront + breadth-first discovery, and the page's own play/
  "غير متاح" buttons decide Saudi availability (full catalog, incl. rent/buy titles).
- KW (a Kuwaiti IP: the maintainer's home PC) works like SA with the Kuwaiti catalog (LOCAL_TERRITORIES); records
  get source "primevideo-page-kw", and a title missing/unavailable in KW keeps its existing record (only add/update).
- remote (any other territory, e.g. GitHub's US runners): Prime pages still return the Arabic text (the /-/ar/
  path sets the language), but their availability is the caller's country, not Saudi Arabia. Saudi availability
  then comes from JustWatch's public catalog API for country SA (package prv = Prime Video, flatrate + free),
  which links each title by its Prime GTI. Records saved by an SA run are left untouched (can't re-check them
  here); JustWatch titles are fetched/refreshed; no discovery from US pages."""
import json
import os
import re
import threading

import requests

from core import Http, TransientError, new_title, episode, finalize

BASE = "https://www.primevideo.com"
PREFIX = "/-/ar/region/eu"
FRONTS = ["/storefront", "/storefront/tv", "/storefront/movie", "/storefront/kids"]
SHOWS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "AMZN.shows.json")
SEEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "AMZN.discovered.json")
DET = re.compile(r"/detail/(0[0-9A-Z]{25})")  # GTI-form ids only; B0 ASIN ids never resolve to a title page
TERR = re.compile(r'"currentTerritory":"(\w+)"')
# Territories whose Prime Video pages are scraped directly (storefront + discovery). SA = Saudi Arabia; KW = Kuwait
# (the maintainer's home PC has a Kuwaiti IP; the user accepts that catalog). Any other territory -> remote mode.
LOCAL_TERRITORIES = {x.strip().upper() for x in os.environ.get("AMZN_LOCAL_TERRITORIES", "SA,KW").split(",") if x.strip()}
LINK = "https://www.primevideo.com/-/ar/detail/%s"  # public link; Prime Video picks the viewer's region itself
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JW = "https://apis.justwatch.com/graphql"
JW_Q = """query($after:String,$t:[ObjectType!]){popularTitles(country:SA,first:100,after:$after,
filter:{packages:["prv"],objectTypes:$t}){pageInfo{hasNextPage endCursor} edges{node{
offers(country:SA,platform:WEB){standardWebURL package{shortName}}}}}}"""
B36 = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
JW_MIN = 500  # sanity floor: fewer SA Prime titles than this from JustWatch = broken answer, not a real catalog


def gti_to_id(gti):
    """amzn1.dv.gti.<uuid> -> the 26-char page id: base36 of (1 << 128 | uuid), zero-padded."""
    x, o = (1 << 128) | int(gti.split(".")[-1].replace("-", ""), 16), ""
    while x:
        x, r = divmod(x, 36)
        o = B36[r] + o
    return o.zfill(26)


_MOJI = re.compile("\u00e2\u20ac|\u00c3[\u0080-\u00bf]")


def unmoji(x):
    """Some Prime descriptions arrive double-encoded (UTF-8 read as cp1252, e.g. 'â€™' for an apostrophe): undo it."""
    if isinstance(x, str):
        if _MOJI.search(x):
            x = x.replace("\u00e2\u20ac\"", "\u2014")  # the em dash's last byte arrives as a plain quote
            try:
                return x.encode("cp1252").decode("utf-8")
            except (UnicodeEncodeError, UnicodeDecodeError):
                return x
        return x
    if isinstance(x, list):
        return [unmoji(i) for i in x]
    if isinstance(x, dict):
        return {k: unmoji(v) for k, v in x.items()}
    return x


def jw_sa_ids():
    """Page ids of every title JustWatch lists on Prime Video in Saudi Arabia (public GraphQL API, country=SA)."""
    ids = set()
    for typ in (["MOVIE"], ["SHOW"]):
        after = None
        while True:
            for k in range(4):
                try:
                    r = requests.post(JW, json={"query": JW_Q, "variables": {"after": after, "t": typ}},
                                      headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
                    d = r.json()["data"]["popularTitles"]
                    break
                except Exception:  # noqa: BLE001
                    if k == 3:
                        raise
            for e in d["edges"]:
                for o in e["node"]["offers"] or []:
                    m = re.search(r"amzn1\.dv\.gti\.[0-9a-f-]{36}", o.get("standardWebURL") or "")
                    if o["package"]["shortName"] == "prv" and m:
                        ids.add(gti_to_id(m.group(0)))
            if not d["pageInfo"]["hasNextPage"]:
                break
            after = d["pageInfo"]["endCursor"]
    if len(ids) < JW_MIN:
        raise RuntimeError("JustWatch returned only %d SA Prime Video titles" % len(ids))
    return ids


def _hydration(page):
    m = re.search(r'<script[^>]*id="dv-web-page-hydration-data"[^>]*>(.*?)<\/script>', page, re.S)
    if not m:
        return None
    d = json.loads(m.group(1))
    return d.get("init", {}).get("preparations", {}).get("body") or d


class Source:
    code, name = "AMZN", "Amazon Prime Video"
    SCHEMA = 4  # 4: SA availability check, region-free links, discovery only from SA-available titles

    def __init__(self):
        self.http = Http(min_interval=0.8)
        self.known, self.queue, self.lock = set(), [], threading.Lock()
        self._terr, self._jw = None, None

    @property
    def territory(self):
        if self._terr is None:
            m = TERR.search(self.http.text(BASE + PREFIX + "/storefront"))
            if not m:  # never guess: "unknown" would switch to the remote mode and drop titles
                raise TransientError("Prime Video storefront did not say its territory")
            self._terr = m.group(1)
        return self._terr

    @property
    def remote(self):
        return self.territory not in LOCAL_TERRITORIES

    @property
    def LIST_VERSION(self):  # noqa: N802  (run.py relists when this changes, i.e. also when the mode switches)
        return "3-remote" if self.remote else "3-" + self.territory.lower()

    def jw(self):
        with self.lock:
            if self._jw is None:
                self._jw = jw_sa_ids()
            return self._jw

    def _claim(self, key, tid):
        """Prime reaches one show/movie through many ids (season pages, episode pages, ASIN and GTI forms).
        Record it once: the first id that resolves to a given show key owns the record, later ids are duplicates."""
        with self.lock:
            if not hasattr(self, "owners"):
                try:
                    self.owners = json.load(open(SHOWS, encoding="utf-8"))
                except (OSError, ValueError):
                    self.owners = {}
            if self.owners.setdefault(key, tid) != tid:
                return False
            os.makedirs(os.path.dirname(SHOWS), exist_ok=True)
            json.dump(self.owners, open(SHOWS, "w", encoding="utf-8"), sort_keys=True)
            return True

    def pop_new(self):
        with self.lock:
            out, self.queue = self.queue, []
        return out

    def list_titles(self):
        if self.remote:
            # Saudi availability from JustWatch (SA); plus every record an SA run already saved, kept as-is
            st = {}
            try:
                st = json.load(open(os.path.join(ROOT, "state", self.code + ".json"), encoding="utf-8")).get("titles", {})
            except (OSError, ValueError):
                pass
            ids = sorted(self.jw()) + sorted(i for i, v in st.items() if v.get("status") == "ok")
            for i in dict.fromkeys(ids):
                yield i, BASE + PREFIX + "/detail/" + i, None
            return
        ids = []
        try:
            ids = json.load(open(SEEN, encoding="utf-8"))
        except (OSError, ValueError):
            pass
        failed = None
        for f in FRONTS:
            try:
                page = self.http.text(BASE + PREFIX + f)
            except Exception as e:  # noqa: BLE001
                failed = e
                continue
            m = TERR.search(page)
            if m and m.group(1) != self.territory:
                raise RuntimeError("Prime Video territory changed to %s during the run (was %s)" % (m.group(1), self.territory))
            ids += DET.findall(page)
        seen = self.known
        for i in ids:
            if i not in seen:
                seen.add(i)
                yield i, BASE + PREFIX + "/detail/" + i, None
        if failed:
            raise TransientError("storefront page failed: %s" % failed)

    def _remember(self, page, covered=()):
        """Breadth-first discovery: /detail/ links on an SA-available title page are titles to fetch too.
        Ids of this title's own seasons/episodes (covered) are skipped: they resolve to the same show."""
        with self.lock:
            self.known |= set(covered)
            new = set(DET.findall(page)) - self.known
            if not new:
                return
            self.known |= new
            self.queue += [(i, BASE + PREFIX + "/detail/" + i, None) for i in sorted(new)]
            try:
                old = set(json.load(open(SEEN, encoding="utf-8")))
            except (OSError, ValueError):
                old = set()
            os.makedirs(os.path.dirname(SEEN), exist_ok=True)
            with open(SEEN, "w", encoding="utf-8") as f:
                json.dump(sorted(old | new), f)

    def _page(self, url):
        r = self.http.get(url)
        if r.status_code in (404, 410):
            return None, None
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        m = TERR.search(r.text)
        if m and m.group(1) != self.territory and not self.remote:
            # Prime Video serves the catalog of the caller's IP country; a local-mode run must never mix two countries.
            raise RuntimeError("Prime Video territory changed to %s during the run (was %s)" % (m.group(1), self.territory))
        return r.text, _hydration(r.text)

    def _keep(self, tid):
        """Unavailable/empty page. In Saudi Arabia that means gone (None). From another local territory (KW) it only
        means not offered there: keep an existing record unchanged instead of dropping it."""
        if self.territory == "SA" or self.remote:
            return None
        try:
            return json.load(open(os.path.join(ROOT, "data", self.code, tid + ".json"), encoding="utf-8"))
        except (OSError, ValueError):
            return None

    def fetch_title(self, tid, url):
        sa = not self.remote
        if not sa:
            fp = os.path.join(ROOT, "data", self.code, tid + ".json")
            try:
                old = json.load(open(fp, encoding="utf-8"))
            except (OSError, ValueError):
                old = None
            if old and str(old.get("source", "")).startswith("primevideo-page") and "justwatch" not in old.get("source", ""):
                return old  # saved by an SA run (page-checked availability): keep, a US page can't re-check it
            if tid not in self.jw():
                return None  # not on Prime Video in Saudi Arabia (per JustWatch SA), or not a JustWatch id
        page, b = self._page(url)
        if not b:
            return self._keep(tid)
        atf, btf = b.get("atf", {}).get("state", {}), b.get("btf", {}).get("state", {})
        gti = atf.get("pageTitleId")
        hd = (atf.get("detail", {}).get("headerDetail") or {}).get(gti) or {}
        if not hd.get("title"):
            return self._keep(tid)
        is_series = hd.get("titleType") in ("season", "series", "SEASON") or bool((atf.get("seasons") or {}).get(gti))
        act = ((atf.get("action") or {}).get("atf") or {}).get(gti) or {}
        if sa and not any("message" not in (a.get("payload") or {}) for a in act.get("primaryActions") or []):
            # "هذا الفيديو غير متاح حاليًا": listed on Prime Video but not available in this territory
            return self._keep(tid)
        src = ("primevideo-page" if self.territory == "SA" else "primevideo-page-" + self.territory.lower()) if sa \
            else "primevideo-page+justwatch-sa"
        t = new_title(self.code, tid, LINK % tid, source=src,
                      type="series" if is_series else "movie")
        name = hd.get("parentTitle") or hd.get("title")
        t["title"]["ar"] = re.sub(r"\s*[-–]\s*الموسم\s*\S+$", "", name) if is_series else name
        t["description"]["ar"] = hd.get("synopsis")
        im = hd.get("images") or {}
        po = im.get("packshot") or im.get("covershot")
        if po and is_series and "." in po.rsplit("/", 1)[-1]:
            # Prime Video's series packshot is 4:3 landscape; Amazon's image CDN crops it to a 2:3 portrait
            base, ext = po.rsplit(".", 1)
            po = base + "._UR600,900_." + ext
        t["poster"] = po
        t["backdrop"] = im.get("heroshot") or im.get("covershot")
        t["year"] = hd.get("releaseYear")
        t["genres"] = [g.get("text") if isinstance(g, dict) else g for g in hd.get("genres") or []]
        con = hd.get("contributors") or {}
        t["cast"] = [{"name": c["name"]} for c in con.get("cast") or [] if c.get("name")]
        for k, job in (("directors", "Director"), ("producers", "Producer"), ("writers", "Writer")):
            t["crew"] += [{"name": c["name"], "job": job} for c in con.get(k) or [] if c.get("name")]
        if is_series:
            seasons = sorted((atf.get("seasons") or {}).get(gti) or [], key=lambda s: s.get("sequenceNumber") or 0)
            t["seasons_count"] = len(seasons) or None
            for s in seasons or [{"seasonId": gti, "isSelected": True, "sequenceNumber": hd.get("seasonNumber")}]:
                spage, sb = (page, b) if s.get("isSelected") else self._page(BASE + s["seasonLink"].split("?")[0])
                if spage and not sb:
                    raise TransientError("season page without its data")  # cut off or a robot check, not a missing season
                if not sb:
                    continue
                sbtf = sb.get("btf", {}).get("state", {})
                det = sbtf.get("detail", {}).get("detail") or {}
                eps = []
                for eid in (sbtf.get("episodeList") or {}).get("cardTitleIds") or []:
                    e = det.get(eid) or {}
                    if not e:
                        continue
                    eim = e.get("images") or {}
                    eps.append(episode(number=e.get("episodeNumber"), id=eid, title=e.get("title"),
                                       description=e.get("synopsis"), duration=e.get("duration"),
                                       thumbnail=eim.get("packshot") or eim.get("covershot") or eim.get("heroshot"),
                                       air_date=e.get("releaseDate")))
                t["seasons"].append({"number": s.get("sequenceNumber"), "id": s.get("seasonId"),
                                     "title": s.get("displayName"), "episodes": eps})
        first = t["seasons"][0]["id"] if t["seasons"] else None
        key = ("s|%s" % first) if first else ("m|%s|%s" % (t["title"]["ar"], t["poster"]))
        if not self._claim(key, tid):
            return None  # same show/movie already saved under another id
        if sa:  # breadth-first discovery only from local-territory pages (a US page links US titles)
            own = json.dumps(atf.get("seasons") or {}) + json.dumps((btf.get("episodeList") or {}))
            self._remember(page, covered=DET.findall(own))
        return finalize(unmoji(t))
