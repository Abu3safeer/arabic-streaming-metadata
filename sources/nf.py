"""Netflix (SA catalog): public title page JSON-LD (ar + en) + no-login web GraphQL for seasons/episodes."""
import re

from core import Http, new_title, episode, from_page, sitemap_urls, finalize
from sources._netflix_client import NetflixClient, season_list, season_number


# Generic grey artwork Netflix serves to non-SA (e.g. US runner) IPs for some titles; never keep it as a poster.
PLACEHOLDERS = ("37QsK15PXaizta7bPDhtTdm9IUKiyJvPI0TZ", "cPKQ_PL7t8lKv5ILdrygtmygLL")


class Source:
    code, name = "NF", "Netflix"

    def __init__(self):
        self.http = Http(min_interval=0.3)
        self.nf = NetflixClient(country="sa")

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
        from_page(t, r.text, "ar")
        if t["poster"] and any(p in t["poster"] for p in PLACEHOLDERS):
            t["poster"] = None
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
            if t["seasons"]:
                t["type"] = "series"
        return finalize(t)
