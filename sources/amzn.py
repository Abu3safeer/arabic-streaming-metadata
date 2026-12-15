"""Amazon Prime Video (Arabic): public storefront pages list titles; each public detail page embeds its data
(dv-web-page-hydration-data: header detail, seasons, episode list with synopsis/thumbnails)."""
import json
import os
import re
import threading

from core import Http, new_title, episode, finalize

BASE = "https://www.primevideo.com"
PREFIX = "/-/ar/region/eu"
FRONTS = ["/storefront", "/storefront/tv", "/storefront/movie", "/storefront/kids"]
SHOWS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "AMZN.shows.json")
SEEN = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "AMZN.discovered.json")
DET = re.compile(r"/detail/([0-9A-Z]{10,})")


def _hydration(page):
    m = re.search(r'<script[^>]*id="dv-web-page-hydration-data"[^>]*>(.*?)<\/script>', page, re.S)
    if not m:
        return None
    d = json.loads(m.group(1))
    return d.get("init", {}).get("preparations", {}).get("body") or d


class Source:
    code, name = "AMZN", "Amazon Prime Video"
    SCHEMA = 3

    def __init__(self):
        self.http = Http(min_interval=0.8)
        self.known, self.queue, self.lock = set(), [], threading.Lock()

    def _claim(self, key, tid):
        """Prime reaches one show/movie through many ids (season pages, episode pages, ASIN and GTI forms).
        Record it once: the first id that resolves to a given show key owns the record, later ids are duplicates."""
        with self.lock:
            if not hasattr(self, "owners"):
                try:
                    self.owners = json.load(open(SHOWS))
                except (OSError, ValueError):
                    self.owners = {}
            if self.owners.setdefault(key, tid) != tid:
                return False
            os.makedirs(os.path.dirname(SHOWS), exist_ok=True)
            json.dump(self.owners, open(SHOWS, "w"), sort_keys=True)
            return True

    def pop_new(self):
        with self.lock:
            out, self.queue = self.queue, []
        return out

    def list_titles(self):
        ids = []
        try:
            ids = json.load(open(SEEN))
        except (OSError, ValueError):
            pass
        for f in FRONTS:
            try:
                ids += DET.findall(self.http.text(BASE + PREFIX + f))
            except Exception:  # noqa: BLE001
                pass
        seen = self.known
        for i in ids:
            if i not in seen:
                seen.add(i)
                yield i, BASE + PREFIX + "/detail/" + i, None

    def _remember(self, page):
        """Breadth-first discovery: every /detail/ link on a fetched page is a title to fetch too."""
        with self.lock:
            new = set(DET.findall(page)) - self.known
            if not new:
                return
            self.known |= new
            self.queue += [(i, BASE + PREFIX + "/detail/" + i, None) for i in sorted(new)]
            try:
                old = set(json.load(open(SEEN)))
            except (OSError, ValueError):
                old = set()
            os.makedirs(os.path.dirname(SEEN), exist_ok=True)
            with open(SEEN, "w") as f:
                json.dump(sorted(old | new), f)

    def _page(self, url):
        r = self.http.get(url)
        if r.status_code in (404, 410):
            return None, None
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        return r.text, _hydration(r.text)

    def fetch_title(self, tid, url):
        page, b = self._page(url)
        if not b:
            return None
        self._remember(page)
        atf, btf = b.get("atf", {}).get("state", {}), b.get("btf", {}).get("state", {})
        gti = atf.get("pageTitleId")
        hd = (atf.get("detail", {}).get("headerDetail") or {}).get(gti) or {}
        if not hd.get("title"):
            return None
        is_series = hd.get("titleType") in ("season", "series", "SEASON") or bool((atf.get("seasons") or {}).get(gti))
        t = new_title(self.code, tid, url, source="primevideo-page", type="series" if is_series else "movie")
        name = hd.get("parentTitle") or hd.get("title")
        t["title"]["ar"] = re.sub(r"\s*[-–]\s*الموسم\s*\S+$", "", name) if is_series else name
        t["description"]["ar"] = hd.get("synopsis")
        im = hd.get("images") or {}
        t["poster"] = im.get("packshot") or im.get("covershot")  # packshot = portrait key art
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
                sb = b if s.get("isSelected") else self._page(BASE + s["seasonLink"].split("?")[0])[1]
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
        return finalize(t)
