#!/usr/bin/env python3
"""Idempotent post-processing of saved data with the CURRENT code. Runs in the commit job after every merge
(so data written by an older parser is corrected again) and can be run by hand.

- STARZ: portrait poster (<asset>-portrait-poster-v2.jpg) instead of the landscape hero, https only; drop
  generic placeholder pages (site default share image + generic page title, e.g. "news-01" clips, "coming soon").
- STC: url = the web.stctv.com guest details link (/ar?...&guestExplore=1). STC / YANGO: https posters ("http://" -> "https://", protocol-relative "//" -> "https://").
- WCHT: type from the id prefix (series-/movie-/show-).
- SHAHID: an episode description that only repeats the episode title is emptied.
- TOD: drop /subcategory/ promo + listing pages and "page not found" pages.
Dropped titles are removed from data/ and marked {"status": "excluded"} in state so they are not fetched again.
"""
import glob
import json
import os
import re
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
STARZ_GENERIC = re.compile(r"\| *(STARZPLAY|ADMN on)|أونلاين على STARZPLAY|^شاهد افضل|^مشاهدة مسلسلات أجنبية", re.I)
TOD_NOT_FOUND = re.compile(r"تعذ.{0,3}ر إيجاد الصفحة|page not found", re.I)


def https(u):
    if not u:
        return u
    if u.startswith("//"):
        return "https:" + u
    if u.startswith("http://"):
        return "https://" + u[7:]
    return u


def starz(t):
    po = t.get("poster") or ""
    if not t.get("type") and STARZ_GENERIC.search(t["title"].get("ar") or ""):
        return "drop"
    if "/default/images/social/" in po:
        if STARZ_GENERIC.search(t["title"].get("ar") or "") or not t.get("type"):
            return "drop"
        t["poster"] = None
    for k in ("poster", "backdrop"):
        t[k] = https(t.get(k))
    po = t.get("poster") or ""
    if "-hero-main-v2-" in po:
        t["backdrop"] = t.get("backdrop") or po
        t["poster"] = re.sub(r"-hero-main-v2-[a-z]+\.jpg$", "-portrait-poster-v2.jpg", po)
    for s in t.get("seasons") or []:
        for e in s.get("episodes") or []:
            e["thumbnail"] = https(e.get("thumbnail"))


def stc(t):
    for k in ("poster", "backdrop"):
        t[k] = https(t.get(k))
    from sources.stc import feed_url, web_url
    typ, num = t["id"].split("-", 1)
    # guest details link on web.stctv.com (/ar?...&guestExplore=1); the feed entry only if the record has no guid
    t["url"] = web_url(typ, num, t["guid"]) if t.get("guid") else feed_url(num)


def yango(t):
    for k in ("poster", "backdrop"):
        t[k] = https(t.get(k))


def wcht(t):
    pre = t["id"].split("-")[0]
    t["type"] = {"series": "series", "show": "series", "movie": "movie"}.get(pre, t.get("type"))


def shahid(t):
    for s in t.get("seasons") or []:
        for e in s.get("episodes") or []:
            d, ti = (e.get("description") or "").strip(), (e.get("title") or "").strip()
            if d and d == ti:
                e["description"] = None


def tod(t):
    if "/subcategory/" in (t.get("url") or "") or TOD_NOT_FOUND.search(t["title"].get("ar") or ""):
        return "drop"


def mrya(t):
    # Verified platform data errors (2026-12-18): id 1507's portrait slot is another work's poster,
    # and id 4905's backdrop is another work's backdrop. Never re-introduce them on refetch.
    if t.get("id") == "1507" and "0b76cbe31a53" in (t.get("poster") or ""):
        t["poster"] = None
    if t.get("id") == "4905" and "5dbd57ae7e78" in (t.get("backdrop") or ""):
        t["backdrop"] = None


FIX = {"STARZ": starz, "STC": stc, "YANGO": yango, "WCHT": wcht, "SHAHID": shahid, "TOD": tod, "MRYA": mrya}
EXTERNAL = os.path.join(ROOT, "state", "external_posters.json")


def apply_external():
    """Apply verified official posters from external sources (TMDB) stored in state/external_posters.json.
    These fill titles whose platform publishes no portrait poster; kept after every merge/refetch."""
    if not os.path.exists(EXTERNAL):
        return
    from run import build_index, safe
    data = json.load(open(EXTERNAL, encoding="utf-8"))
    posters = data.get("posters") or {}
    for code, items in posters.items():
        d = os.path.join(ROOT, "data", code)
        changed = 0
        for tid, rec in items.items():
            fp = os.path.join(d, safe(tid) + ".json")
            if not os.path.exists(fp):
                continue
            t = json.loads(open(fp, encoding="utf-8").read())
            url = rec.get("poster") if isinstance(rec, dict) else rec
            if not url or t.get("poster") == url:
                continue
            t["poster"] = url
            open(fp, "w", encoding="utf-8", newline="").write(json.dumps(t, ensure_ascii=False, indent=1) + "\n")
            changed += 1
        if changed:
            build_index(code)
        print("%s: %d external posters applied" % (code, changed))


def main():
    from run import build_index
    for code, fn in FIX.items():
        files = [f for f in glob.glob(os.path.join(ROOT, "data", code, "*.json")) if not f.endswith("index.json")]
        changed = dropped = 0
        drop_ids = []
        for f in files:
            raw = open(f, encoding="utf-8").read()
            t = json.loads(raw)
            if fn(t) == "drop":
                os.remove(f)
                drop_ids.append(t["id"])
                dropped += 1
                continue
            new = json.dumps(t, ensure_ascii=False, indent=1) + "\n"
            if json.loads(new) != json.loads(raw):
                open(f, "w", encoding="utf-8").write(new)
                changed += 1
        if drop_ids:
            sp = os.path.join(ROOT, "state", code + ".json")
            st = json.load(open(sp, encoding="utf-8"))
            for i in drop_ids:
                st["titles"][i] = {"ts": time.time() + 3650 * 86400, "status": "excluded", "lastmod": (st["titles"].get(i) or {}).get("lastmod")}
            json.dump(st, open(sp, "w", encoding="utf-8"), ensure_ascii=False)
        if changed or dropped:
            build_index(code)
        print("%s: %d fixed, %d dropped (of %d)" % (code, changed, dropped, len(files)))
    apply_external()


if __name__ == "__main__":
    main()
