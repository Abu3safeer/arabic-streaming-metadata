"""Disney+ (Saudi storefront, Arabic): public sitemap of entity pages -> public, server-rendered title page
(__NEXT_DATA__ stitchDocument: hero, MediaDetails, Episodes with every season, schema.org TVSeries)."""
import json
import re

from core import Http, new_title, episode, finalize

SM = "https://www.disneyplus.com/sitemap.xml"
RX = re.compile(r"/browse/entity-([0-9a-f-]{36})")
IMG = "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/%s/compose?format=webp&width=%d"

IMG_P = "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/%s/compose?format=jpeg&width=600"


def _num(s, word):
    m = re.search(word + r"\s*(\d+)", s or "")
    return int(m.group(1)) if m else None


class Source:
    code, name = "DSNP", "Disney+"
    SCHEMA = 2

    def __init__(self):
        self.http = Http(min_interval=0.6)

    def list_titles(self):
        """Only entities whose sitemap entry has an ar-sa alternate (= offered in Saudi Arabia)."""
        seen = set()
        maps = re.findall(r"<loc>([^<]+)</loc>", self.http.text(SM))
        for sm in maps:
            try:
                body = self.http.text(sm)
            except Exception:  # noqa: BLE001
                continue
            for block in body.split("<url>")[1:]:
                if "/ar-sa/" not in block:
                    continue
                m = RX.search(block)
                if m and m.group(1) not in seen:
                    seen.add(m.group(1))
                    yield m.group(1), "https://www.disneyplus.com/ar-sa/browse/entity-" + m.group(1), None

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
        desc = md.get("summary") or hero.get("synopsisText") or ld.get("description")
        t["description"]["ar"] = re.sub(r"<br\s*/?>", "\n", desc) if desc else None
        # the page's og/twitter image is the portrait artwork (ripcut id); ld.image is the landscape one
        tw = next((x.get("content") for x in meta.get("metaTags") or []
                   if x.get("property") == "twitter:image" and "ripcut-delivery" in str(x.get("content"))), None)
        pid = re.search(r"/disney/([0-9a-f-]{36})", tw or "")
        bg = (hero.get("backgroundImage") or {}).get("defaultImage") or {}
        t["backdrop"] = bg.get("source") or ld.get("image")
        t["poster"] = (IMG_P % pid.group(1)) if pid else ld.get("image")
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
