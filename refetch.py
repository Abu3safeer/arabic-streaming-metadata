#!/usr/bin/env python3
"""Fetch a few titles of one platform now (same save/state logic as run.py), e.g. after a parser fix:

  python refetch.py --platform NF 81351074 81351075
"""
import argparse
import hashlib
import json
import os
import time

from run import ROOT, load, save, safe, now, build_index
from sources import get_source


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", required=True)
    ap.add_argument("ids", nargs="+")
    a = ap.parse_args()
    code = a.platform
    sp = os.path.join(ROOT, "state", code + ".json")
    state = load(sp, {"catalog": [], "listed_at": None, "titles": {}})
    urls = {c[0]: (c[1], c[2] if len(c) > 2 else None) for c in state.get("catalog") or []}
    src = get_source(code)
    schema = getattr(src, "SCHEMA", 1)
    for tid in a.ids:
        fp = os.path.join(ROOT, "data", code, safe(tid) + ".json")
        old = load(fp, {}) or {}
        url, lastmod = urls.get(tid, (old.get("url"), None))
        res = src.fetch_title(tid, url)
        if res is None:
            print(tid, "unavailable (kept the old record)")
            continue
        body = json.dumps({k: v for k, v in res.items() if k != "fetched_at"}, ensure_ascii=False, sort_keys=True)
        h = hashlib.sha1(body.encode()).hexdigest()[:16]
        res["fetched_at"] = now()
        save(fp, res, indent=1)
        state["titles"][tid] = {"ts": time.time(), "lastmod": lastmod, "hash": h, "status": "ok", "v": schema}
        print(tid, "title:", json.dumps(res["title"], ensure_ascii=False), "url:", res.get("url"))
    save(sp, state)
    print("index:", build_index(code), "titles")


if __name__ == "__main__":
    main()
