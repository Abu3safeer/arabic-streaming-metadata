#!/usr/bin/env python3
"""Build the static site feed (site/feed.json) from data/*/ and status/*.json.

Tracks first-seen (added) and last content-change (updated) per title in site/history.json.
The scraper only rewrites a title file when its content changed, so a new git commit touching a
title file == a content update. Falls back to fetched_at when git history is unavailable.
"""
import datetime as dt
import glob
import json
import os
import subprocess

from sources import PLATFORMS
from sources.unsupported import REASONS

ROOT = os.path.dirname(os.path.abspath(__file__))
HIST = os.path.join(ROOT, "site", "history.json")


def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def git_dates():
    """path -> (first_added_iso, last_modified_iso) from git history."""
    try:
        out = subprocess.run(["git", "log", "--reverse", "--format=@@%cI", "--name-only", "--", "data"],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except Exception:
        return {}
    res, cur = {}, None
    for line in out.splitlines():
        if line.startswith("@@"):
            cur = line[2:]
        elif line.strip():
            p = line.strip()
            first = res.get(p, (cur,))[0]
            res[p] = (first, cur)
    return res


def loc(v):
    if isinstance(v, dict):
        return v.get("ar") or v.get("en") or ""
    return v or ""


def infer_type(d):
    t = d.get("type")
    if t in ("movie", "series"):
        return t
    if d.get("seasons"):
        return "series"
    u = (d.get("url") or "").lower()
    if "/movies/" in u or "/movie/" in u or "/film/" in u:
        return "movie"
    if "/shows/" in u or "/show/" in u or "/series/" in u:
        return "series"
    return None


def main():
    hist = (load(HIST) or {}).get("titles", {})
    gd = git_dates()
    titles, seen = [], set()
    for code in PLATFORMS:
        for path in sorted(glob.glob(os.path.join(ROOT, "data", code, "*.json"))):
            if os.path.basename(path) == "index.json":
                continue
            d = load(path)
            if not d:
                continue
            rel = os.path.relpath(path, ROOT)
            key = "%s/%s" % (code, d.get("id"))
            seen.add(key)
            fetched = d.get("fetched_at")
            gfirst, glast = gd.get(rel, (None, None))
            h = hist.get(key)
            if h is None:
                h = {"added": gfirst or fetched, "commit": glast, "updated": fetched or glast}
            elif glast and h.get("commit") and glast != h.get("commit"):
                h["updated"] = fetched or glast
            elif not h.get("commit") and fetched and fetched != h.get("updated"):
                h["updated"] = fetched
            h["commit"] = glast or h.get("commit")
            if not h.get("added"):
                h["added"] = fetched
            hist[key] = h
            seasons = d.get("seasons") or []
            eps = sum(len(s.get("episodes") or []) for s in seasons)
            t_ar, t_en = loc(d.get("title")), (d.get("title") or {}).get("en") if isinstance(d.get("title"), dict) else None
            titles.append({
                "p": code, "id": str(d.get("id")), "file": os.path.basename(path),
                "t": t_ar or t_en or str(d.get("id")), "te": t_en if t_en and t_en != t_ar else None,
                "type": infer_type(d), "poster": d.get("poster"), "year": d.get("year"),
                "seasons": d.get("seasons_count") or (len(seasons) or None),
                "episodes": d.get("episodes_count") or (eps or None),
                "added": h["added"], "updated": h["updated"],
            })
    for k in list(hist):
        if k not in seen:
            del hist[k]

    plats, status = [], []
    for code, name in PLATFORMS.items():
        idx = load(os.path.join(ROOT, "data", code, "index.json")) or {}
        st = load(os.path.join(ROOT, "status", code + ".json"))
        n = sum(1 for t in titles if t["p"] == code)
        plats.append({"code": code, "name": (st or {}).get("name") or idx.get("name") or name, "count": n})
        if st:
            status.append({"code": code, "name": st.get("name") or name, "ok": bool(st.get("ok")), "titles": n,
                           "catalog": st.get("catalog"), "fetched": st.get("fetched"), "changed": st.get("changed"),
                           "failed": st.get("failed"), "error": st.get("error"),
                           "finished_at": st.get("finished_at"), "duration_s": st.get("duration_s"),
                           "state": "ok" if st.get("ok") and n else ("error" if not st.get("ok") else "empty")})
        else:
            status.append({"code": code, "name": name, "ok": None, "titles": n, "state": "not_scraped",
                           "error": REASONS.get(code, "not implemented")})

    titles.sort(key=lambda t: (t["updated"] or "", t["added"] or ""), reverse=True)
    os.makedirs(os.path.join(ROOT, "site"), exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()
    with open(os.path.join(ROOT, "site", "feed.json"), "w", encoding="utf-8") as f:
        json.dump({"generated": now, "platforms": plats, "status": status, "titles": titles},
                  f, ensure_ascii=False, separators=(",", ":"))
    with open(HIST, "w", encoding="utf-8") as f:
        json.dump({"titles": hist}, f, ensure_ascii=False, indent=0, sort_keys=True)
    print("site: %d titles, feed %d KB" % (len(titles), os.path.getsize(os.path.join(ROOT, "site", "feed.json")) // 1024))


if __name__ == "__main__":
    main()
