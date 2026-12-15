"""No-login Netflix web GraphQL client (copied from Abu3safeer/tmdb-arabic-feeder sources/netflix.py)."""
import http.client
import http.cookiejar
import json
import logging
import re
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("sync")

GRAPHQL = "https://web.prod.cloud.netflix.com/graphql"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
SEASONS_QID = "b1213a1e-19d0-42e6-aeed-7a29d855346c"
EPISODES_QID = "314df063-5a11-4b60-87d5-765ea6e3fc91"


class NetflixError(Exception):
    pass


class NetflixClient:
    """Thread-safe enough for a ThreadPoolExecutor: one shared cookie jar, urllib openers are stateless."""

    def __init__(self, country="sa", timeout=30, warm_id="80097594"):
        self.country = country
        self.timeout = timeout
        self.jar = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))
        self._warm_lock = threading.Lock()
        self._warmed = False
        self.warm_id = warm_id

    def _get(self, url, lang="ar-SA,ar;q=0.9"):
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": lang,
                                                   "Accept": "text/html,application/xhtml+xml"})
        last = None
        for attempt in range(4):  # large title pages are sometimes cut off mid-body (IncompleteRead): retry
            try:
                with self.opener.open(req, timeout=self.timeout) as r:
                    return r.read().decode("utf-8", "replace")
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504):
                    raise
                last = e
            except (http.client.IncompleteRead, http.client.HTTPException, OSError) as e:
                last = e
            time.sleep(2 * (attempt + 1))
        raise last

    def warm(self, title_id=None):
        with self._warm_lock:
            if self._warmed and not title_id:
                return
            try:
                self._get("https://www.netflix.com/%s/title/%s" % (self.country, title_id or self.warm_id))
            except (http.client.IncompleteRead, http.client.HTTPException, OSError) as e:
                # Only the session cookies from the response headers are needed; a body cut off mid-way
                # (IncompleteRead, common on large title pages from GitHub runners) still set them.
                if not any(c.domain.endswith("netflix.com") for c in self.jar):
                    raise
                log.info("warm page cut off (%r), cookies already set", e)
            self._warmed = True

    def page(self, path, lang="ar-SA,ar;q=0.9"):
        return self._get("https://www.netflix.com/%s" % path.lstrip("/"), lang)

    def graphql(self, payload, locale):
        self.warm()
        body = json.dumps(payload).encode()
        headers = {"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json",
                   "Origin": "https://www.netflix.com", "Referer": "https://www.netflix.com/",
                   "Accept-Language": locale, "x-netflix-user-locale": locale}
        last = None
        for attempt in range(4):
            try:
                req = urllib.request.Request(GRAPHQL, data=body, headers=headers, method="POST")
                with self.opener.open(req, timeout=self.timeout) as r:
                    return json.loads(r.read().decode("utf-8"))
            except urllib.error.HTTPError as e:
                last = e
                if e.code in (429, 500, 502, 503, 504):
                    time.sleep(3 * (attempt + 1) ** 2)
                    continue
                raise NetflixError("HTTP %s" % e.code)
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(2 * (attempt + 1))
        raise NetflixError("graphql kept failing: %r" % last)

    # ------------------------------------------------------------------ queries
    def seasons(self, show_id, locale="ar-SA"):
        """Return the raw video node (title, seasons...) or None when the id is not a series."""
        payload = {"operationName": "PreviewModalEpisodeSelector",
                   "variables": {"seasonCount": 100, "showId": int(show_id), "locale": locale},
                   "extensions": {"persistedQuery": {"id": SEASONS_QID, "version": 102}}}
        data = self.graphql(payload, locale)
        vids = (data.get("data") or {}).get("videos") or []
        return vids[0] if vids and vids[0] else None

    def season_episodes(self, season_id, locale="ar-SA"):
        payload = {"operationName": "PreviewModalEpisodeSelectorSeasonEpisodes",
                   "variables": {"seasonId": int(season_id), "count": 100, "opaqueImageFormat": "JPG",
                                 "artworkContext": {}, "locale": locale},
                   "extensions": {"persistedQuery": {"id": EPISODES_QID, "version": 102}}}
        data = self.graphql(payload, locale)
        vids = (data.get("data") or {}).get("videos") or []
        edges = ((vids[0] or {}).get("episodes") or {}).get("edges") if vids else None
        return [e["node"] for e in (edges or []) if e and e.get("node")]


def season_list(video):
    out = []
    for edge in ((video or {}).get("seasons") or {}).get("edges") or []:
        node = (edge or {}).get("node")
        if node and node.get("videoId"):
            out.append(node)
    return out


def season_number(node, idx):
    """Netflix season nodes may carry 'number'; else parse 'Season 2'/'الموسم 2'/'Part 2'; else position."""
    for k in ("number", "seasonNumber"):
        if isinstance(node.get(k), int) and node[k] > 0:
            return node[k]
    t = node.get("title") or ""
    m = re.search(r"(?:season|series|part|volume|vol\.?|book|موسم|الموسم|الجزء)\s*(\d+)", t, re.I)
    return int(m.group(1)) if m else idx


