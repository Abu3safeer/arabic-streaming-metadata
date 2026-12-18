"""Apple TV (SA storefront, Arabic): public tv.apple.com sitemaps + the anonymous UTS JSON API the
tv.apple.com web app itself calls (static public web caller key embedded in the page)."""
import re

from core import Http, need_ok, new_title, episode, sitemap_urls, finalize

UTS = "https://tv.apple.com/api/uts/v3/"
EP_PAGE = 500  # max page size accepted by the episodes endpoint
# v102 is the version the current tv.apple.com web app uses: its images.posterArt carries Apple's genuine 2:3
# cover art (CA.TVA23C01 template) and images.contentImageTall carries the portrait crop suffix ("nr").
P = {"caller": "web", "sf": "143479", "v": "102", "pfm": "web", "locale": "ar-SA", "utscf": "OjAAAAAAAAA~",
     "utsk": "6e3013c6d6fae3c2::::::235656c069bb0efb"}


def img(i, w=600, h=900, crop=None):
    u = (i or {}).get("url")
    if not u:
        return None
    u = u.replace("{w}", str(w)).replace("{h}", str(h)).replace("{c}", "").replace("{f}", "jpg")
    if crop:
        # Apple's CDN crop suffixes: "sr" scales/crops the source to exactly w x h, "nr" is the portrait
        # (2:3) crop Apple uses for tall artwork. Only add one when the template does not already carry one.
        u = re.sub(r"(/\d+x\d+)(\.[a-z0-9]+)$", r"\1%s\2" % crop, u)
    return u


def poster_url(im):
    """Genuine portrait poster only: Apple's 2:3 cover art (posterArt with the CA.TVA23C01 template) when
    published, else the portrait "tall" artwork (contentImageTall) when it is square/portrait. Never a 2:3
    crop of the 16:9/4:3 landscape still (contentImage / posterArt with CA.TVA23CF1 is a padded landscape)."""
    pa = im.get("posterArt") or {}
    pu, pw, ph = pa.get("url") or "", pa.get("width"), pa.get("height")
    if "CA.TVA23C01" in pu and isinstance(pw, int) and isinstance(ph, int) and ph > pw:
        return img(pa, 600, 900)
    tall = im.get("contentImageTall") or {}
    tu, tw, th = tall.get("url") or "", tall.get("width"), tall.get("height")
    if tu and isinstance(tw, int) and isinstance(th, int) and th >= tw and th > 0 and tw <= th * 1.05:
        # 9:16 tall art already has Apple's portrait crop suffix (e.g. "{w}x{h}nr.{f}"); square cover art
        # (1400x1400, 2000x2000, ...) needs the CDN "sr" crop to reach 2:3.
        if re.search(r"/\{w\}x\{h\}[A-Za-z0-9]+\.\{f\}", tu):
            return img(tall, 600, 900)
        return img(tall, 600, 900, crop="sr")
    return None


class Source:
    code, name = "APTV", "Apple TV"
    SCHEMA = 4  # v4: episode pagination (was capped at the first 100 episodes)
    INDEXES = ["https://tv.apple.com/sitemaps_tv_index_original-show_1.xml",
               "https://tv.apple.com/sitemaps_tv_index_original-movie_1.xml"]
    # Scope: Apple TV+ originals (shows + movies), all of them. The general licensed-show sitemap (~150k titles,
    # mostly not offered in Saudi Arabia) is deliberately not crawled: it would add ~1 GB of repo data.

    def __init__(self):
        self.http = Http(min_interval=0.3)

    def list_titles(self):
        seen = set()
        for idx in self.INDEXES:
            for u in sitemap_urls(self.http, idx, max_maps=120, shuffle=True):
                m = re.search(r"/(show|movie)/[^/]*/(umc\.cmc\.[a-z0-9]+)", u)
                if m and m.group(2) not in seen:
                    seen.add(m.group(2))
                    yield "%s-%s" % (m.group(1), m.group(2)), None, None  # url rebuilt in fetch_title (smaller state)

    def fetch_title(self, tid, url):
        kind, cid = tid.split("-", 1)
        url = url or "https://tv.apple.com/sa/%s/%s" % (kind, cid)
        r = self.http.get(UTS + ("shows/" if kind == "show" else "movies/") + cid, params=P)
        if not need_ok(r):
            return None  # not on the Saudi storefront
        d = r.json().get("data") or {}
        c = d.get("content") or {}
        if not c:
            return None
        t = new_title(self.code, tid, c.get("url") or url, source="apple-uts",
                      type="series" if kind == "show" else "movie")
        t["title"]["ar"], t["description"]["ar"] = c.get("title"), c.get("description")
        im = c.get("images") or {}
        t["poster"] = poster_url(im)
        t["backdrop"] = img(im.get("contentImage") or im.get("previewFrame"), 1920, 1080)
        t["genres"] = [g.get("name") for g in c.get("genres") or [] if g.get("name")]
        try:
            import datetime
            t["year"] = datetime.datetime.utcfromtimestamp(int(c["releaseDate"]) / 1000).year
        except Exception:  # noqa: BLE001
            pass
        for sh in (d.get("canvas") or {}).get("shelves") or []:
            if "CastAndCrew" in (sh.get("id") or ""):
                for p in sh.get("items") or []:
                    role = p.get("roleTitle") or p.get("role")
                    if p.get("characterName") or (role or "").lower() in ("actor", "cast", "ممثل"):
                        t["cast"].append({"name": p.get("title") or p.get("name"), "character": p.get("characterName")})
                    else:
                        t["crew"].append({"name": p.get("title") or p.get("name"), "job": role})
        if not t["cast"]:
            t["cast"] = [{"name": n} for n in (c.get("rolesSummary") or {}).get("cast") or []]
        if kind == "show":
            seasons, offset, seen_eps = {}, 0, set()
            # the episodes endpoint pages by offset: "nextToken=<offset>:<limit>" (limit capped at 500) and never
            # returns a nextToken, so advance the offset ourselves until totalEpisodeCount is reached
            for _ in range(60):
                er = self.http.json(UTS + "shows/%s/episodes" % cid, params={**P, "nextToken": "%d:%d" % (offset, EP_PAGE)})
                ed = er.get("data") or {}
                batch = ed.get("episodes") or []
                fresh = 0
                for e in batch:
                    if e.get("id") in seen_eps:
                        continue
                    seen_eps.add(e.get("id"))
                    fresh += 1
                    sn = e.get("seasonNumber")
                    s = seasons.setdefault(sn, {"number": sn, "id": e.get("seasonId"), "title": None, "episodes": []})
                    s["episodes"].append(episode(number=e.get("episodeNumber"), id=e.get("id"), title=e.get("title"),
                                                 description=e.get("description"),
                                                 thumbnail=img((e.get("images") or {}).get("contentImage"), 640, 360),
                                                 url=e.get("url"), duration=e.get("duration")))
                offset += len(batch)
                total = ed.get("totalEpisodeCount")
                if not batch or not fresh or (isinstance(total, int) and offset >= total):
                    break
                if not isinstance(total, int) and len(batch) < EP_PAGE:
                    break
            t["seasons"] = [seasons[k] for k in sorted(seasons, key=lambda x: (x is None, x))]
        return finalize(t)
