"""Generic source: public sitemap -> public title page -> JSON-LD + OpenGraph metadata.

Used for platforms whose title pages are server-rendered with schema.org / OpenGraph data. Gives the title
URL, name, description, poster and (when the page publishes them) season/episode counts and cast.
"""
import atexit
import base64
import html
import json
import os
import re
import threading
import time

from core import (GONE, Http, HttpError, TransientError, need_ok, new_title, from_page, sitemap_urls, finalize, episode, 
                  json_ld, _int)

CONFIGS = {
    # code: sitemaps, regex (group 1 = id), url rewrite, notes
    "STARZ": {"sitemaps": ["https://starzplay.com/tv-shows-sitemap-ar.xml", "https://starzplay.com/movies-sitemap-ar.xml"],
              "re": r"starzplay\.com/ar/(?:[^/]+/)?(?:series|movies?)/[^/]+/(\d+)", "schema": 4},  # v4: series cast/crew/year from page asset + season-1 episodes
    "YANGO": {"sitemaps": ["https://play.yango.com/sitemap.xml"], "re": r"/ar/movies/film/([0-9a-f]{32})", "schema": 5},  # v5: genres/cast/crew from page state
    "WCHT": {"sitemaps": ["https://www.watchit.com/watch-assets/sitemaps/series.xml",
                          "https://www.watchit.com/watch-assets/sitemaps/movie.xml",
                          "https://www.watchit.com/watch-assets/sitemaps/show.xml",
                          "https://www.watchit.com/watch-assets/sitemaps/play.xml"],
             # the sitemap ids are series-N, movies-N, shows-N, plays-N (the old movie-/show- pattern matched none)
             "re": r"watchit\.com/watch/ar/[^/]+/[^/]+/((?:series|movies|shows|plays)-\d+)", "schema": 5, "list_version": 2},
    "NP": {"sitemaps": ["https://noorplay.com/sitemap.xml"], "re": r"noorplay\.com/(?:en|ar)/(?:show|movie)/(\d+)",
           "rewrite": ("/en/", "/ar/"), "harvest_pages": [
               "https://noorplay.com/ar", "https://noorplay.com/ar/kids",
               "https://noorplay.com/ar/%D9%85%D8%B3%D9%84%D8%B3%D9%84%D8%A7%D8%AA/371",
               "https://noorplay.com/ar/%D8%A3%D9%81%D9%84%D8%A7%D9%85/372",
               "https://noorplay.com/ar/%D8%B9%D8%B1%D9%88%D8%B6-%D8%AA%D9%84%D9%81%D8%B2%D9%8A%D9%88%D9%86%D9%8A%D8%A9/373",
               "https://noorplay.com/ar/%D8%A3%D8%B7%D9%81%D8%A7%D9%84/381"], "schema": 5},  # v5: year/genres from hero labels
    "TOD": {"sitemaps": ["https://www.tod.tv/sitemap-ar-series.xml", "https://www.tod.tv/sitemap-ar-movies.xml",
                         "https://www.tod.tv/sitemap-ar-kids.xml"],
            "re": r"tod\.tv/ar/(?:series|movies?)/[^?#]*?-(\d+)/?(?:[?#]|$)", "browser": True, "schema": 4,  # v4: year, cast/crew, episode durations
            "skip": r"/subcategory/"},  # promo banners + category listing pages, not titles
}

BROWSER_HEADERS = {"Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
                   "Sec-Fetch-Dest": "document", "Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "none",
                   "Sec-Fetch-User": "?1", "Upgrade-Insecure-Requests": "1",
                   "sec-ch-ua": '"Chromium";v="131", "Not_A Brand";v="24"', "sec-ch-ua-mobile": "?0",
                   "sec-ch-ua-platform": '"Windows"'}


TOD_NOT_FOUND = re.compile(r"تعذ.{0,3}ر إيجاد الصفحة|page not found", re.I)


def _tod_portrait(t, page, src=None):
    if TOD_NOT_FOUND.search(t["title"]["ar"] or ""):
        return "drop"  # the sitemap still lists a removed title
    _tod_art(t, page)
    _tod_details(t, page)
    _tod_durations(t, page)


def _tod_details(t, page):
    """TOD's page embeds its own content object (Next.js flight data): "id":"<id>","title":...,"urlSlug":...,
    "releaseDate":<year>,...,"directors":[...],"actors":[...]. Movies' actors are not in the JSON-LD."""
    u = page.replace('\\"', '"')
    m = None
    for mm in re.finditer(r'"id":"%s","title":"' % re.escape(t["id"]), u):
        seg = u[mm.end():mm.end() + 6000]
        k = seg.find('"urlSlug":"')
        if k < 0 or '"summary":"' not in seg[:k]:
            continue  # not the title's own content object (e.g. the seasons rail header)
        y = re.match(r'"urlSlug":"[^"]*","releaseDate":(\d{4})', seg[k:])
        if y:
            m = y
            end = mm.end() + k + y.end()
            break
    if not m:
        return
    if not t["year"]:
        t["year"] = int(m.group(1))
    tail = u[end:end + 1500]
    if not t["cast"]:
        a = re.search(r'"actors":\[(.*?)\]', tail)
        if a:
            t["cast"] = [{"name": html.unescape(n).strip()} for n in re.findall(r'"((?:[^"\\]|\\.)*)"', a.group(1))
                         if n.strip()]
    if not t["crew"]:
        d = re.search(r'"directors":\[(.*?)\]', tail)
        if d:
            t["crew"] = [{"name": html.unescape(n).strip(), "job": "Director"}
                         for n in re.findall(r'"((?:[^"\\]|\\.)*)"', d.group(1)) if n.strip()]


def _iso_secs(v):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", v or "")
    if not m:
        return None
    h, mi, se = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + se or None


def _tod_durations(t, page):
    """Episode durations are in the page JSON-LD (containsSeason[].episode[].duration, ISO 8601); core.ld_seasons
    does not copy them. Episode thumbnails are not in the server-rendered page."""
    durs = {}
    for ld in json_ld(page):
        seasons = ld.get("containsSeason") or []
        for se in (seasons if isinstance(seasons, list) else [seasons]):
            if not isinstance(se, dict):
                continue
            eps = se.get("episode") or []
            for e in (eps if isinstance(eps, list) else [eps]):
                if isinstance(e, dict) and e.get("duration"):
                    durs[(_int(se.get("seasonNumber")) or 1, _int(e.get("episodeNumber")))] = _iso_secs(e.get("duration"))
    for se in t["seasons"]:
        for e in se.get("episodes") or []:
            if not e.get("duration_sec"):
                e["duration_sec"] = durs.get((se.get("number") or 1, e.get("number")))


def _tod_image_obj(tid, page):
    """TOD's server-rendered content object carries the title's own renditions
    (poster / wallpaper / thumbnail / tile); JSON-LD only exposes one image URL."""
    u = page.replace('\\"', '"')
    for mm in re.finditer(r'"id":"%s","title":"' % re.escape(str(tid)), u):
        seg = u[mm.start():mm.start() + 8000]
        mi = re.search(r'"image":\{', seg)
        if not mi:
            continue
        start = mm.start() + mi.end() - 1
        depth = 0
        in_str = False
        esc = False
        for i in range(start, min(len(u), start + 20000)):
            c = u[i]
            if in_str:
                if esc:
                    esc = False
                elif c == "\\":
                    esc = True
                elif c == '"':
                    in_str = False
            else:
                if c == '"':
                    in_str = True
                elif c == "{":
                    depth += 1
                elif c == "}":
                    depth -= 1
                    if depth == 0:
                        try:
                            img = json.loads(u[start:i + 1])
                        except ValueError:
                            img = None
                        if isinstance(img, dict) and ("poster" in img or "wallpaper" in img):
                            return img
                        break
    return {}


def _tod_render(img, w, h):
    """Build a TOD resizer URL for one image rendition at the requested size."""
    if not isinstance(img, dict) or not img.get("id") or not img.get("fullName"):
        return None
    base = img["fullName"].rsplit(".", 1)[0]
    return "https://img.tod.tv/resources/images/link/%s/%s/%s/%s:%s:%s:%s/%sx%s/%s.webp" % (
        img["id"], img.get("mediaSettingsId"), img.get("timeStamp"),
        img.get("x1", 0), img.get("y1", 0), img.get("x2"), img.get("y2"), w, h, base)


def _tod_art(t, page):
    """TOD's ld image is a portrait crop rendered at a landscape size; the resizer path
    segment sets the output size. The embedded content object also has the real 16:9
    wallpaper; use it for the backdrop instead of a centre crop of the portrait poster."""
    u = t["poster"] or ""
    n = re.sub(r"/\d+(?:\.\d+)?x\d+(?:\.\d+)?/([^/]+)$", r"/400x600/\1", u)
    if n != u:
        t["backdrop"], t["poster"] = u, n
    imgs = _tod_image_obj(t["id"], page)
    poster = _tod_render(imgs.get("poster"), 400, 600)
    if poster:
        t["poster"] = poster
    for k in ("wallpaper", "thumbnail", "tile"):
        wall = _tod_render(imgs.get(k), 1280, 720)
        if wall:
            t["backdrop"] = wall
            break


YANGO_GQL = "https://kp-graphql-api.movies.yango.com/graphql/"
# the web app's own (allow-listed) anonymous queries, copied verbatim from its bundle
YANGO_Q_SEASONS = "query SeasonsMetadata($contentId: String!, $limit: Int = 10000, $offset: Int = 0, $source: Source = ONLINE_WITH_ANNOUNCEMENTS) { movieByContentUuid(contentUuid: $contentId) { contentId ... on Series { seasons(offset: $offset, limit: $limit, source: $source) { items { number contentId episodes(limit: 1, source: $source) { total } } } } viewOption { purchasabilityStatus } } }"
YANGO_Q_EPISODES = "query SeasonWithEpisodes($contentId: String!, $limit: Int!, $offset: Int!, $withUserData: Boolean!, $source: Source = ONLINE_WITH_ANNOUNCEMENTS) { seasonByContentId(contentId: $contentId) { id contentId number viewOption { purchaseOptionCustomProperties } episodes(limit: $limit, offset: $offset, source: $source) { total items { ...Episode } } } } fragment Episode on Episode { id contentId number synopsis(override: OTT_WHEN_EXISTS) title { ...Title } season { ...Season } cover { ...Image } ott { duration editorAnnotation plannedAvailabilityDate viewOption { availabilityStatus availabilityEndDate } timing @include(if: $withUserData) { current } } viewOption { ...EpisodeViewOption } } fragment Title on Title { localized original } fragment Season on Season { id contentId number } fragment Image on Image { avatarsUrl fallbackUrl } fragment EpisodeViewOption on ViewOption { purchasabilityStatus watchabilityStatus contentPackageToBuy { billingFeatureName } subscriptionBadge { image { ...Image } } }"


def _yango_gql(src, name, query, variables):
    last = None
    for k in range(4):
        try:
            r = src.http.s.post(YANGO_GQL + "?operationName=" + name, timeout=30,
                                json={"operationName": name, "variables": variables, "query": query},
                                headers={"service-id": "100025", "content-type": "application/json",
                                         "x-preferred-language": "ar", "accept-language": "ar",
                                         "Origin": "https://play.yango.com", "Referer": "https://play.yango.com/"})
            if r.status_code not in (429, 500, 502, 503, 504):
                return (r.json() or {}).get("data") or {} if need_ok(r, name) else {}
            last = "HTTP %s" % r.status_code
        except HttpError:
            raise
        except (OSError, ValueError) as e:  # requests' exceptions are OSErrors; ValueError = body cut off
            last = repr(e)
        time.sleep(2 ** (k + 1))
    raise TransientError("%s failed: %s" % (name, last))


def _yango_episodes(t, src):
    try:
        m = _yango_gql(src, "SeasonsMetadata", YANGO_Q_SEASONS, {"contentId": t["id"]}).get("movieByContentUuid") or {}
        seasons = []
        for s in ((m.get("seasons") or {}).get("items") or []):
            eps, off = [], 0
            while off < 2000:
                d = _yango_gql(src, "SeasonWithEpisodes", YANGO_Q_EPISODES, {"contentId": s["contentId"], "limit": 50,
                                                                             "offset": off, "withUserData": False})
                e = ((d.get("seasonByContentId") or {}).get("episodes") or {})
                items = e.get("items") or []
                for x in items:
                    ti = (x.get("title") or {})
                    cov = (x.get("cover") or {}).get("avatarsUrl")
                    eps.append(episode(number=x.get("number"), id=x.get("contentId"), title=ti.get("localized") or ti.get("original"),
                                       description=x.get("synopsis"), thumbnail=("https:" + cov + "/640x360") if cov else None,
                                       duration=(x.get("ott") or {}).get("duration"),
                                       air_date=((x.get("ott") or {}).get("plannedAvailabilityDate") or "")[:10] or None))
                off += 50
                if not items or off >= (e.get("total") or 0):
                    break
            seasons.append({"number": s.get("number"), "id": s.get("contentId"), "title": None, "episodes": eps,
                            "episodes_count": len(eps) or None})
        if any(x["episodes"] for x in seasons):
            t["seasons"], t["seasons_count"] = seasons, len(seasons)
    except (HttpError, TransientError):
        raise
    except Exception:  # noqa: BLE001  (an odd answer: the episode list is optional)
        pass


def _yango_details(t, page):
    """Yango's server-rendered page state (Apollo cache) carries genres and the cast/crew lists of the title."""
    if not t["genres"]:
        m = re.search(r'"genres":\[(.*?)\]', page)
        if m:
            t["genres"] = list(dict.fromkeys(html.unescape(x) for x in re.findall(r'"name":"([^"]+)"', m.group(1))))
    for key, dst, job in (("actors", "cast", None), ("directors", "crew", "Director")):
        if t[dst]:
            continue
        m = re.search(r'"%s":\{"items":\[(.*?)\]\}' % key, page)
        if not m:
            continue
        for n in re.findall(r'"name":(?:"([^"]+)"|null),"originalName":(?:"([^"]+)"|null)', m.group(1)):
            name = html.unescape(n[0] or n[1]).strip()
            if name:
                t[dst].append({"name": name} if job is None else {"name": name, "job": job})


def _yango_portrait(t, page, src=None):
    """Yango publishes the vertical poster as an avatars base URL; the landscape one stays as backdrop.
    Without a vertical poster poster stays null; the page state's horizontal cover is the title's own
    landscape artwork (og:image is the generic Yango Play share image in that case)."""
    m = re.search(r'"posters":\{"vertical":\{"avatarsUrl":"(?:https?:)?(//[^"]+)"', page)
    if m:
        t["backdrop"], t["poster"] = t["poster"], "https:" + m.group(1) + "/600x900"
    else:
        t["poster"] = None
        h = re.search(r'"covers":\{"horizontal":\{"avatarsUrl":"(?:https?:)?(//[^"]+)"', page)
        if h:
            t["backdrop"] = "https:" + h.group(1) + "/816x459"
        else:
            t["backdrop"] = _https(t["backdrop"] or t["poster"])
    t["poster"], t["backdrop"] = _https(t["poster"]), _https(t["backdrop"])
    _yango_details(t, page)
    # all titles live under /movies/film/<id>; the page's Apollo state says what it is
    m = re.search(r'"__typename":"(Film|TvSeries|MiniSeries|TvShow)"', page)
    if m:
        t["type"] = "movie" if m.group(1) == "Film" else "series"
        if t["type"] == "series":
            n = re.search(r'"seasonsAll":\{"total":(\d+)', page)
            t["seasons_count"] = int(n.group(1)) if n and int(n.group(1)) else t["seasons_count"]
            if src is not None:
                _yango_episodes(t, src)


STARZ_API = "https://static-api.aws.playco.com/api/"
STARZ_GENERIC = re.compile(r"\| *(STARZPLAY|ADMN on)|أونلاين على STARZPLAY|^شاهد افضل|^مشاهدة مسلسلات أجنبية", re.I)
STARZ_BAD_POSTER_IDS = frozenset("""836705320179 836705320232 836705320238 836707368052 837654056248 838478888407 838489128235 762454056415 837594152134 837594664194 837594664195 837594664236 837865512361 837866024017 837866536125 837868072098 837868072099 837868072100 837868072134 837868584119 837868584161 837868584162 837868584163 837869096048 837869096049 837869096063 837869608368 837869608390 838524456254 838524456255 838526504138 838527016176 838527527991 838527527992 838530088084 838530088085 839140904430 839141928217 839143464179 839143464180 839791656436 839792168106 839792168107 839793704422 839793704423 839795752299 236276264229 360196136048 422146600308 422149160267 460049959967 460050472021 460050472022 460869672233 460869672258 460871719977 460871719981 460872744016 462076456406 491982376315 497912359959 524255784372 524611624145 534335528385 546513448261 546516520035 551191592244 558369320039 559865896371 666427944412 705949224430 705949224431 711149096447 711151656135 720095784150 720247848352 720333864333 720334376237 720334376238 720334376239 720334376240 720334376241 720335400125 720335400126 720335400127 720335400128 720335400130 720335400131 720335400132 720335400133 720335400238 720335400239 743718440268 743721512232 744863272432 744863784271 744863784272 744867368010 744867368011 744867368012 752644648261 752644648263 755362856441 755370536327 758277672165 769623592381 769623592382 769623592383 769623592384 769627175953 769627175955 769872424315 769877032339 770557480315 770557992240 770559016378 770559016379 770738728162 775252520426 775260200087 779016232322 779016232323 779018792381 779019304384 780808744214 780811816096 780814888237 788725288003 789990440241 789990440242 811097640257 811097640258 811097640260 811099176169 811099176170 811099176171 811100199996 812961831972 812965416238 812966440256 818304040261 818306088440 818309672031 820863528316 823913000413 839544872343 705291816424 705295400249 725144616176 725149224356 725189160138 733441064148 734460968283 801411112143 801412135972 801670696402 801676840042 801678376009 808277544212 808277544217 812013095990 815795240037 817304616285 817786920031 820796456014 822374440128 824640552255 830533160292 832349736258 833840168136 837641256193 839203880434""".split())


def _https(u):
    if u and u.startswith("//"):
        return "https:" + u
    return "https://" + u[7:] if u and u.startswith("http://") else u


def _starz_portrait(t, page, src=None):
    """STARZPLAY's CDN serves <asset>-portrait-poster-v2.jpg next to the <asset>-hero-main-v2-ar.jpg used by og:image.
    Series: seasons + episodes from the public catalog API the website itself calls (no login; header client-type)."""
    u = _https(t["poster"] or "")
    if "/default/images/social/" in u:  # site default share image = generic page, not a title
        if not t["type"] or STARZ_GENERIC.search(t["title"]["ar"] or ""):
            return "drop"
        u = ""
    if not t["type"] and STARZ_GENERIC.search(t["title"]["ar"] or ""):
        return "drop"
    t["poster"] = u or None
    if "-hero-main-v2-" in u:
        t["backdrop"], t["poster"] = u, re.sub(r"-hero-main-v2-[a-z]+\.jpg$", "-portrait-poster-v2.jpg", u)
    if t["id"] in STARZ_BAD_POSTER_IDS:
        t["poster"] = None  # news clips / channel logos / placeholder cards, not genuine posters
    if src is not None:
        _starz_details(t, page)
    if t["type"] == "series" and src is not None:
        _starz_episodes(t, src)
        if not t["year"]:
            # series pages carry the latest season's productionYear; the platform's asset guid
            # (<NAME>Y<year>S...) and season-1 episode productionYear carry the first-release year
            t["year"] = t.pop("_starz_year_hint", None) or _starz_guid_year(t.get("backdrop") or t.get("poster"))
        t.pop("_starz_year_hint", None)


def _starz_rsc(page):
    out = []
    for c in re.findall(r'self\.__next_f\.push\(\[1,("(?:[^"\\]|\\.)*")\]\)', page or ""):
        try:
            out.append(json.loads(c))
        except ValueError:
            pass
    return "".join(out)


def _starz_details(t, page):
    """Series JSON-LD has no year/actors/directors, but the page's React payload embeds the catalog asset
    (asset.cast, asset.directors, asset.productionYear). Fill only fields the JSON-LD left empty."""
    full = _starz_rsc(page)
    tid = str(t["id"])
    asset = None
    dec = json.JSONDecoder()
    for m in re.finditer(r'"asset":\{', full):
        try:
            obj = dec.raw_decode(full[m.end() - 1:])[0]
        except ValueError:
            continue
        if isinstance(obj, dict) and str(obj.get("id")) == tid:
            asset = obj
            break
    if not asset:
        return
    if not t["cast"]:
        t["cast"] = [{"name": n.strip()} for n in asset.get("cast") or [] if isinstance(n, str) and n.strip()]
    if not t["crew"]:
        t["crew"] = [{"name": n.strip(), "job": "Director"} for n in asset.get("directors") or []
                     if isinstance(n, str) and n.strip()]
    if t["type"] == "movie" and not t["year"] and str(asset.get("productionYear") or "").isdigit():
        t["year"] = int(asset["productionYear"])
    if not t.get("content_rating") and asset.get("pgRating") is not None:
        t["content_rating"] = str(asset["pgRating"])


def _starz_guid_year(u):
    m = re.search(r"/([^/?]+?)Y((?:19|20)\d\d)[SM][^/]*/", u or "")
    return int(m.group(2)) if m else None


def _starz_episodes(t, src):
    sid = t["id"]
    try:
        seasons = src.http.json(STARZ_API + "v1.0/mediaCatalog/titles/series/%s/seasons?lang=ar" % sid).get("titles") or []
    except HttpError as e:
        if e.status in GONE:
            return  # no season list for this series
        raise
    out = []
    for s in seasons:
        n = s.get("tvSeasonNumber")
        if not n:
            continue
        r = src.http.get(STARZ_API + "v1.1/mediaCatalog/titles/series/%s/seasons/%s/episodes?lang=ar" % (sid, n),
                         headers={"client-type": "website"})
        if not need_ok(r, "season %s" % n):
            continue
        eps = r.json()
        lst = []
        for e in eps if isinstance(eps, list) else []:
            pi, im, sy = e.get("programInfo") or {}, e.get("images") or {}, e.get("synopsis") or {}
            ti = (e.get("title") or "").strip()
            if ti == (t["title"]["ar"] or "").strip():
                ti = None  # the catalog repeats the show name as episode title
            d = (sy.get("long") or sy.get("short") or "").strip() or None
            lst.append(episode(number=pi.get("episodeNumber"), id=e.get("id"), title=ti or None,
                               description=d if d != ti else None,
                               thumbnail=_https(im.get("thumbnailLandscape") or im.get("screenshot") or im.get("bg")),
                               duration=e.get("duration")))
            if n == 1 and not t.get("_starz_year_hint"):
                yrs = [e.get("productionYear") for e in eps if isinstance(e, dict)
                       and isinstance(e.get("productionYear"), int) and 1900 < e["productionYear"] < 2100]
                if yrs:
                    t["_starz_year_hint"] = min(yrs)
        lst.sort(key=lambda x: x["number"] or 0)
        out.append({"number": n, "id": None, "title": None, "episodes": lst, "episodes_count": len(lst) or None})
    if any(s["episodes"] for s in out):
        t["seasons"] = out
        t["seasons_count"] = len(out)
        t["episodes_count"] = None


WCHT_TYPES = {"series": "series", "shows": "series", "movies": "movie", "plays": "movie"}


def _wcht_portrait(t, page, src=None):
    t["type"] = WCHT_TYPES.get(t["id"].split("-")[0], t["type"])
    _wcht_art(t, page)
    _wcht_details(t, html.unescape(page))


def _wcht_txt(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _wcht_details(t, page):
    """The server-rendered title page (no JSON-LD) has a details tab: full description, year, season count, genres,
    cast and writer/director."""
    d = re.search(r'<div class="details">(.*?)</div>\s*</div>\s*</div>\s*</section>', page, re.S)
    if d:
        ps = re.findall(r"<p>(.*?)</p>", d.group(1), re.S)
        if ps and not ps[0].strip().startswith("<span"):
            full = _wcht_txt(ps[0])
            if len(full) > len(t["description"]["ar"] or "") or (t["description"]["ar"] or "").endswith("..."):
                t["description"]["ar"] = full
        for p in ps:
            m = re.match(r'\s*<span class="detailhead">([^<]+)</span>(.*)', p, re.S)
            if not m:
                continue
            head, names = m.group(1).strip().rstrip(":"), [n.strip() for n in _wcht_txt(m.group(2)).split(",") if n.strip()]
            if head in ("ممثل", "تمثيل", "بطولة") and not t["cast"]:
                t["cast"] = [{"name": n} for n in names]
            elif head in ("مؤلف", "تأليف"):
                t["crew"] += [{"name": n, "job": "Writer"} for n in names]
            elif head in ("إخراج", "اخراج", "مخرج"):
                t["crew"] += [{"name": n, "job": "Director"} for n in names]
    y = re.search(r'<p class="year[^"]*">\s*(\d{4})\s*</p>', page)
    if y and not t["year"]:
        t["year"] = int(y.group(1))
    s = re.search(r'<p class="season[^"]*">\s*(\d+)\s', page)
    if s and t["type"] == "series":
        t["seasons_count"] = int(s.group(1))
    g = re.search(r'<div class="genre">(.*?)</div>', page, re.S)
    if g and not t["genres"]:
        t["genres"] = [_wcht_txt(x) for x in re.findall(r'<p class="genre">(.*?)</p>', g.group(1), re.S) if _wcht_txt(x)]


WCHT_BAD_STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "WCHT.bad_posters.json")
_wcht_bad = {"ids": None}


def _wcht_bad_ids():
    if _wcht_bad["ids"] is None:
        try:
            _wcht_bad["ids"] = set(json.load(open(WCHT_BAD_STATE, encoding="utf-8")))
        except (OSError, ValueError):
            _wcht_bad["ids"] = set()
    return _wcht_bad["ids"]


def _wcht_art(t, page):
    """Watch It's title page serves a 3:4 mobile rendition (1284x1716, crop position=top) via <picture><source>.
    For many titles this is only a crop of the landscape key art, a logo/title card, or a still, not a genuine
    portrait poster; those ids live in state/WCHT.bad_posters.json and keep poster=None (landscape stays in backdrop)."""
    m = re.search(r'<source media="\(max-width: 550px\)"[^>]*?(?:lazyload|srcset)="(https://[^"]+)"', html.unescape(page))
    if m:
        t["backdrop"] = t["backdrop"] or t["poster"]
        t["poster"] = None if t["id"] in _wcht_bad_ids() else m.group(1)


# Noor Play: a title's own page only shows its landscape art, but the show cards of other pages ("related shows",
# home rows) use each show's portrait (640x960). Collected here (show id -> url) and applied on the next fetch.
NP_STATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "state", "NP.portraits.json")
NP_CARD = re.compile(r'<a href="https://noorplay\.com/(?:ar|en)/(?:show|movie)/(\d+)/[^"]*"[^>]*>\s*(?:<div[^>]*>\s*)?<img[^>]*?data-src="'
                     r'(https://admango\.cdn\.mangomolo\.com/analytics/uploads/\d+/([A-Za-z0-9=]+)\.(?:jpg|jpeg|png))"')
_np = {"map": None, "lock": threading.Lock(), "dirty": False}


def _np_load():
    if _np["map"] is None:
        try:
            _np["map"] = json.load(open(NP_STATE, encoding="utf-8"))
        except (OSError, ValueError):
            _np["map"] = {}
        atexit.register(_np_save)
    return _np["map"]


def _np_save():
    with _np["lock"]:
        if _np["dirty"]:
            json.dump(_np["map"], open(NP_STATE, "w", encoding="utf-8"), sort_keys=True, indent=0)
            _np["dirty"] = False


def _is_portrait_name(b):
    try:
        return base64.b64decode(b + "=" * (-len(b) % 4)).decode().upper().endswith(("_PORTRAIT_SD", "_PORTRAIT_HD", "_PORTRAIT"))
    except Exception:  # noqa: BLE001  (newer uploads use opaque names)
        return False


def _img_size(data):
    """(width, height) from the first bytes of a JPEG or PNG."""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
    i = 2
    while i + 9 < len(data) and data[:2] == b"\xff\xd8":
        if data[i] != 0xFF:
            i += 1
            continue
        mk = data[i + 1]
        if mk in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return int.from_bytes(data[i + 7:i + 9], "big"), int.from_bytes(data[i + 5:i + 7], "big")
        if mk in (0xD8, 0x01) or 0xD0 <= mk <= 0xD7:
            i += 2
            continue
        i += 2 + int.from_bytes(data[i + 2:i + 4], "big")
    return None


def _np_is_portrait(url):
    """Newer uploads have opaque names: check the image's own dimensions (cached in the state file)."""
    dims = _np_load().setdefault("_dims", {})
    if url not in dims:
        try:
            import requests
            r = requests.get(url, headers={"Range": "bytes=0-131071"}, timeout=20)
            wh = _img_size(r.content) if r.status_code in (200, 206) else None
        except Exception:  # noqa: BLE001
            wh = None
        if wh is None:
            return False
        dims[url], _np["dirty"] = list(wh), True
    w, h = dims[url]
    return h > w * 1.2


def np_harvest(page):
    with _np["lock"]:
        m = _np_load()
        for sid, url, name in NP_CARD.findall(page):
            if m.get(sid) == url:
                continue
            if _is_portrait_name(name) or (sid not in m and _np_is_portrait(url)):
                m[sid], _np["dirty"] = url, True


NP_EP = re.compile(r'<a href="(https://noorplay\.com/ar/video/(\d+)/[^"]*)">\s*<div class="f_show_img">\s*<img data-src="([^"]+)"'
                   r'[^>]*>\s*<div class="season_wrap">(?:(?!</div>).)*?<span class="duration">([\d:]*)</span>.*?<div class="show_content">\s*'
                   r'<h3>(.*?)</h3>\s*(?:<p>(.*?)</p>)?', re.S)


def _dur(v):
    try:
        parts = [int(x) for x in v.split(":")]
    except ValueError:
        return None
    sec = 0
    for x in parts:
        sec = sec * 60 + x
    return sec or None


NP_SEASON = re.compile(r'<li data-season-id="(\d+)">([^<]*)</li>')
NP_MORE = re.compile(r'url:\s*"(https://noorplay\.com/ar/show/\d+/[^"]*?)/(\d+)",\s*data:\s*\{\s*page:\s*page,\s*season_id:\s*"(\d+)",\s*promo:\s*""')


def _np_items(page):
    eps, seen = [], set()
    for url, vid, img, dur, ti, de in NP_EP.findall(page):
        if vid in seen:
            continue
        seen.add(vid)
        ti, de = html.unescape(ti).strip() or None, html.unescape(re.sub(r"<[^>]+>", "", de or "")).strip() or None
        n = re.search(r"(\d+)\s*$", ti or "")
        eps.append(episode(number=int(n.group(1)) if n else None, id=vid, title=ti, description=de if de != ti else None,
                           thumbnail=img, url=url, duration=_dur(dur)))
    return eps


def _snum(x):
    m = re.search(r"(\d+)", x[1])
    return int(m.group(1)) if m else 0


def _np_season(src, base, sid):
    """All episodes of one season through the page's own "load more" endpoint (JSON {html, has_more})."""
    eps = []
    for pg in range(1, 60):
        r = src.http.get("%s/%s" % (base, sid), params={"page": pg, "season_id": sid, "promo": ""},
                         headers={"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"})
        if not need_ok(r, "season page"):
            break
        d = r.json()
        got = _np_items(d.get("html") or "")
        eps += got
        if not d.get("has_more") or not got:
            break
    return eps


def _np_episodes(t, page, src=None):
    """The show page lists its seasons (dropdown) and renders the first episodes; the rest come from the page's own
    "load more" endpoint. Promo/trailer seasons are skipped."""
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    if h1:
        name = re.sub(r"\s*-\s*جميع المواسم\s*$", "", html.unescape(re.sub(r"<[^>]+>", "", h1.group(1))).strip())
        if name:
            t["title"]["ar"] = name
    seasons = []
    more = NP_MORE.search(page)
    if more and src is not None:
        base = more.group(1)
        lst = NP_SEASON.findall(page) or [(more.group(3), "")]
        real = [(i, html.unescape(l).strip()) for i, l in lst if not re.search(r"promo|برومو|إعلان|اعلان", l, re.I)]
        for k, (sid, label) in enumerate(sorted(real, key=_snum), 1):
            eps = _np_season(src, base, sid)
            if not eps:
                continue
            num = re.search(r"(\d+)", label)
            seasons.append({"number": int(num.group(1)) if num else k, "id": sid, "title": label or None, "episodes": eps})
    else:
        eps = _np_items(page)
        if eps:
            seasons = [{"number": 1, "id": None, "title": None, "episodes": eps}]
    for s in seasons:
        eps = s["episodes"]
        if all(e["number"] for e in eps):
            eps.sort(key=lambda e: e["number"])
        else:
            eps.reverse()
            for i, e in enumerate(eps, 1):
                e["number"] = e["number"] or i
        s["episodes_count"] = len(eps)
    n = sum(len(s["episodes"]) for s in seasons)
    if n >= 2 or (n and re.search(r"حلقة", seasons[0]["episodes"][0]["title"] or "")):
        t["type"], t["seasons"] = "series", seasons
    else:
        t["type"] = "movie"


NP_BLOCKS_URL = "https://noorplay.com/ar/blocks"
NP_BLOCKS_GENRES = (0, 371, 372, 373, 381)


def _np_harvest_blocks(http):
    """The home/genre pages load their remaining rows (some carry shows' portrait cards) from /ar/blocks."""
    for gid in NP_BLOCKS_GENRES:
        for pg in range(1, 30):
            try:
                r = http.get(NP_BLOCKS_URL, params={"genre_id": gid, "block_page": pg, "kids_mode": ""},
                             headers={"X-Requested-With": "XMLHttpRequest", "Accept": "application/json"})
                if r.status_code != 200:
                    break
                d = r.json()
            except Exception:  # noqa: BLE001
                break
            h = d.get("html") or ""
            if not h:
                break
            np_harvest(h)
            if not d.get("load_more"):
                break


NP_SECTIONS = {"مسلسلات", "أفلام", "أطفال", "عروض تلفزيونية"}
NP_ORIGINS = {"عربي", "تركي", "اردو", "انجليزي", "روسي", "كازاخي", "كوري", "هندي", "الماني", "صيني", "أجنبي",
              "فرنسي", "إسباني", "ياباني", "امريكي", "أمريكي", "إيراني", "إيطالي"}


def _np_details(t, page):
    """The show page hero has a row of labels (<div class="movie_category"><span>..): section, genre(s), origin
    (عربي / تركي ...), year, season count. Noor Play publishes no cast/crew on its public pages."""
    m = re.search(r'<div class="movie_category">(.*?)</div>', page, re.S)
    if not m:
        return
    spans = [html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<span>(.*?)</span>", m.group(1), re.S)]
    spans = [x for x in spans if x]
    genres = []
    for i, x in enumerate(spans):
        if re.fullmatch(r"(19|20)\d{2}", x):
            if not t["year"]:
                t["year"] = int(x)
        elif i == 0 or x in NP_ORIGINS or re.fullmatch(r"\d+\s*(مواسم|موسم|حلقة|حلقات)", x):
            continue
        elif x in NP_SECTIONS and x in genres:
            continue
        else:
            genres.append(x)
    if not genres and len(spans) > 1 and spans[0] == "أطفال" and spans[1] == "أطفال":
        genres = ["أطفال"]  # kids titles list only the kids section, repeated as their genre
    genres = [g for g in genres if not (g in NP_SECTIONS and len(genres) > 1)]
    if genres and not t["genres"]:
        t["genres"] = list(dict.fromkeys(genres))


def _np_portrait(t, page, src=None):
    _np_details(t, page)
    _np_episodes(t, page, src)
    np_harvest(page)
    with _np["lock"]:
        p = _np_load().get(t["id"])
    if p:
        t["backdrop"], t["poster"] = t["poster"] or t["backdrop"], p
    else:
        # no genuine portrait card on Noor Play: keep the page image as backdrop only, never as poster
        t["backdrop"], t["poster"] = t["backdrop"] or t["poster"], None


POST = {"TOD": _tod_portrait, "YANGO": _yango_portrait, "STARZ": _starz_portrait, "WCHT": _wcht_portrait,
        "NP": _np_portrait}


class GenericSource:
    SCHEMA = 2

    def __init__(self, code):
        self.code, self.cfg = code, CONFIGS[code]
        self.SCHEMA = self.cfg.get("schema", GenericSource.SCHEMA)
        if self.cfg.get("list_version"):
            self.LIST_VERSION = self.cfg["list_version"]  # run.py relists when this changes
        self.http = self._new_http()

    def _new_http(self):
        return Http(min_interval=self.cfg.get("interval", 0.5),
                    headers=BROWSER_HEADERS if self.cfg.get("browser") else None)

    def list_titles(self):
        # Own session: Noor Play's /ar/kids page leaves a cookie that makes the site answer 404 for every non-kids title.
        harvest = self._new_http()
        for u in self.cfg.get("harvest_pages", []):
            try:
                r = harvest.get(u)
                if r.status_code == 200:
                    np_harvest(r.text)
            except Exception:  # noqa: BLE001
                pass
        if self.code == "NP":
            _np_harvest_blocks(harvest)
        seen, rx = set(), re.compile(self.cfg["re"])
        for sm in self.cfg["sitemaps"]:
            for u in sitemap_urls(self.http, sm):
                m = rx.search(u)
                if not m or (self.cfg.get("skip") and re.search(self.cfg["skip"], u)):
                    continue
                tid = m.group(1).replace("/", "-")
                if tid in seen:
                    continue
                seen.add(tid)
                rw = self.cfg.get("rewrite")
                yield tid, u.replace(*rw) if rw else u, None

    def fetch_title(self, tid, url):
        r = self.http.get(url)
        if r.status_code != 200:
            if r.status_code in (404, 410):
                return None
            raise RuntimeError("HTTP %s" % r.status_code)
        t = new_title(self.code, tid, url, source="page-jsonld/og")
        from_page(t, r.text, "ar")
        ph = self.cfg.get("placeholder_img")
        if ph and ph in (t["poster"] or ""):
            t["poster"] = None
            if (t["title"]["ar"] or "").strip() == self.cfg.get("placeholder_title"):
                return None  # broken redirect to the site's generic page
        if self.code in POST and POST[self.code](t, r.text, self) == "drop":
            return None  # not a title page (generic/placeholder/removed)
        if not (t["title"]["ar"] or t["description"]["ar"]):
            raise RuntimeError("no metadata in page (client-side rendered)")
        return finalize(t)
