"""Disney+ (Saudi storefront, Arabic): public sitemap of entity pages -> public, server-rendered title page
(__NEXT_DATA__ stitchDocument: hero, MediaDetails, Episodes with every season, schema.org TVSeries)."""
import json
import logging
import re
import time

from core import Http, TransientError, new_title, episode, finalize

SM = "https://www.disneyplus.com/sitemap.xml"
RX = re.compile(r"/browse/entity-([0-9a-f-]{36})")
SA_RX = re.compile(rb"/ar-sa/browse/entity-([0-9a-f-]{36})")
log = logging.getLogger("meta")
IMG = "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/%s/compose?format=webp&width=%d"

IMG_P = "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/%s/compose?format=jpeg&width=600"


def _num(s, word):
    m = re.search(word + r"\s*(\d+)", s or "")
    return int(m.group(1)) if m else None


class Source:
    code, name = "DSNP", "Disney+"
    SCHEMA = 3  # v3: title.en from the en-sa page
    LIST_VERSION = 2  # v2: full ar-sa sitemap scan (v1 silently skipped failed child sitemaps -> 1156 of ~3060)

    def __init__(self):
        self.http = Http(min_interval=0.6)

    def _sitemap_ids(self, sm):
        """Stream one (~45 MB) child sitemap and return every entity id that has an ar-sa URL, either as the
        entry's own <loc> or as its hreflang alternate (an alternate lists every storefront that offers it)."""
        last = None
        for attempt in range(4):
            try:
                r = self.http.get(sm, stream=True)
                if r.status_code != 200:
                    raise RuntimeError("HTTP %s" % r.status_code)
                ids, tail = set(), b""
                for chunk in r.iter_content(chunk_size=1 << 20):
                    buf = tail + chunk
                    ids.update(m.decode() for m in SA_RX.findall(buf))
                    tail = buf[-160:]
                ids.update(m.decode() for m in SA_RX.findall(tail))
                return ids
            except Exception as e:  # noqa: BLE001
                last = e
                time.sleep(3 * (attempt + 1))
        log.warning("DSNP sitemap %s failed after retries: %r", sm, last)
        return None

    def list_titles(self):
        """Every entity that Disney+ publishes for the Saudi storefront (ar-sa), across all 490+ child sitemaps
        (movies, series, kids, anime, Star, Hulu, ...). Page-level availability is re-checked in fetch_title."""
        seen = set()
        maps = re.findall(r"<loc>([^<]+)</loc>", self.http.text(SM))
        failed = 0
        for sm in maps:
            ids = self._sitemap_ids(sm)
            if ids is None:
                failed += 1
                continue
            for i in sorted(ids - seen):
                seen.add(i)
                yield i, "https://www.disneyplus.com/ar-sa/browse/entity-" + i, None
        log.info("DSNP listing: %d child sitemaps, %d failed, %d ar-sa entities", len(maps), failed, len(seen))
        if failed:
            raise TransientError("%d of %d child sitemaps failed" % (failed, len(maps)))

    def _english_title(self, url, ar_title):
        """Arabic storefront titles are often translated (Medalist -> البطلة); the en-sa page of the same entity carries
        the original name so the catalog can be found by it. Best effort, one extra request only when needed."""
        if not ar_title or re.search(r"[A-Za-z]", ar_title):
            return ar_title or None
        try:
            r = self.http.get(url.replace("/ar-sa/", "/en-sa/"), tries=2)
            m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)<\/script>', r.text, re.S) if r.status_code == 200 else None
            if not m:
                return None
            doc = json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("stitchDocument") or {}
            for c in doc.get("mainContent") or []:
                if c.get("_type") == "MediaDetails" and c.get("title"):
                    return c["title"]
        except TransientError:
            raise
        except Exception:  # noqa: BLE001
            return None
        return None

    def _enus_portrait(self, url, title):
        """Some titles have no portrait id on the ar-sa page (twitter:image .../undefined). Disney+ may still publish
        portrait card artwork for the same entity on its en-us page (e.g. the 2:3 'top ranked' row). Return that image
        id only when a portrait Image node (height > width) carries the same title; otherwise None."""
        if not title:
            return None
        try:
            r = self.http.get(url.replace("/ar-sa/", "/en-us/"), tries=2)
            m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)<\/script>', r.text, re.S) if r.status_code == 200 else None
            if not m:
                return None
            doc = json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("stitchDocument") or {}
        except TransientError:
            raise
        except Exception:  # noqa: BLE001
            return None
        want = re.sub(r"\s+", " ", str(title)).strip().casefold()
        found = None

        def walk(o):
            nonlocal found
            if found or not isinstance(o, (dict, list)):
                return
            if isinstance(o, dict):
                if o.get("_type") == "Image" and o.get("_id"):
                    alt = re.sub(r"\s+", " ", str(o.get("alt") or "")).strip().casefold()
                    im = o.get("defaultImage") or {}
                    w, h = im.get("width") or 0, im.get("height") or 0
                    if alt == want and h > w * 1.1 and re.fullmatch(r"[0-9a-f-]{36}", str(o.get("_id"))):
                        found = o["_id"]
                        return
                for v in o.values():
                    walk(v)
            else:
                for v in o:
                    walk(v)

        walk(doc)
        return found

    def fetch_title(self, tid, url):
        r = self.http.get(url)
        if r.status_code in (404, 410):
            return None
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        m = re.search(r'id="__NEXT_DATA__"[^>]*>(.*?)<\/script>', r.text, re.S)
        if not m:
            raise RuntimeError("no __NEXT_DATA__")
        doc = (json.loads(m.group(1)).get("props", {}).get("pageProps", {}).get("stitchDocument") or {})
        comps = {}
        for c in doc.get("mainContent") or []:
            comps.setdefault(c.get("_type"), c)
        md, hero, eps, meta = (comps.get(k) or {} for k in ("MediaDetails", "DetailEntityHero", "Episodes", "Metadata"))
        if not md and not hero:
            return None
        ld = next((x for x in (meta.get("ldJSON") or {}).get("@graph", []) if x.get("@type") in ("TVSeries", "Movie")), {})
        t = new_title(self.code, tid, url, source="disneyplus-page",
                      type="series" if eps or ld.get("@type") == "TVSeries" else "movie")
        t["title"]["ar"] = md.get("title") or eps.get("seriesTitle")
        t["title"]["en"] = self._english_title(url, t["title"]["ar"])
        desc = md.get("summary") or hero.get("synopsisText") or ld.get("description")
        t["description"]["ar"] = re.sub(r"<br\s*/?>", "\n", desc) if desc else None
        # the page's og/twitter image is the portrait artwork (ripcut id); ld.image is the landscape one
        tw = next((x.get("content") for x in meta.get("metaTags") or []
                   if x.get("property") == "twitter:image" and "ripcut-delivery" in str(x.get("content"))), None)
        pid = re.search(r"/disney/([0-9a-f-]{36})", tw or "")
        bg = (hero.get("backgroundImage") or {}).get("defaultImage") or {}
        t["backdrop"] = bg.get("source") or ld.get("image")
        if pid:
            t["poster"] = IMG_P % pid.group(1)
        else:
            # no portrait id on the ar-sa page: use a genuine portrait card from the en-us page when Disney+ has one,
            # otherwise null (never a crop of the landscape background artwork; backdrop keeps the landscape image)
            ppid = self._enus_portrait(url, t["title"]["en"] or t["title"]["ar"])
            t["poster"] = IMG_P % ppid if ppid else None
        t["genres"] = md.get("genres") or ld.get("genre") or []
        yr = re.search(r"(19|20)\d\d", md.get("release") or str(ld.get("datePublished") or ""))
        t["year"] = int(yr.group(0)) if yr else None
        t["content_rating"] = ld.get("contentRating")
        for cr in md.get("credits") or []:
            head = (cr.get("heading") or "").strip(": ")
            names = [re.sub(r"[\u202a-\u202e]", "", i.get("displayText") or "").strip() for i in cr.get("items") or []]
            if any(w in head for w in ("بطولة", "طاقم العمل", "الممثل")) or "starring" in head.lower():
                t["cast"] += [{"name": n} for n in names if n]
            else:
                t["crew"] += [{"name": n, "job": head} for n in names if n]
        if eps:
            groups = [(s.get("seasonId"), s.get("seasonName"), s.get("episodes") or []) for s in eps.get("seoSeasons") or []]
            have = {g[0] for g in groups}
            if eps.get("selectedSeasonId") not in have and eps.get("episodes"):
                groups.append((eps.get("selectedSeasonId"), None, eps["episodes"]))
            seasons = {}
            for sid, sname, items in groups:
                out = []
                for i, e in enumerate(items):
                    title = e.get("title") or ""
                    img = (e.get("imageVariants") or {}).get("_id")
                    out.append(episode(number=_num(title, "الحلقة") or i + 1, id=e.get("_id"),
                                       title=re.sub(r"^الموسم\s*\d+:\s*الحلقة\s*\d+\s*", "", title) or title,
                                       description=(e.get("metadata") or {}).get("summary"),
                                       thumbnail=IMG % (img, 640) if img else None))
                n = _num(sname, "الموسم") or (_num(items[0].get("title"), "الموسم") if items else None)
                seasons[sid] = {"number": n, "id": sid, "title": sname, "episodes": out}
            byn = {}
            for se in seasons.values():
                k = se["number"] or se["id"]
                if k not in byn or len(se["episodes"]) > len(byn[k]["episodes"]):
                    byn[k] = se
            t["seasons"] = sorted(byn.values(), key=lambda s: s["number"] or 0)
        return finalize(t)
