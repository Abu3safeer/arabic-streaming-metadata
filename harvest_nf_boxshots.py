"""Netflix portrait boxshots from public genre pages (no login).

Every https://www.netflix.com/sa/browse/genre/<id> page embeds rows of titles, each with its BOXSHOT artwork
(portrait, 300px wide). Crawl genre pages breadth-first (genre links found on each page) and store
videoId -> boxshot url in state/NF.boxshots.json, which sources/nf.py and apply_boxshots.py use as poster.

  python harvest_nf_boxshots.py [--max-pages 800]
"""
import argparse
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from core import Http  # noqa: E402

BOX = os.path.join(ROOT, "state", "NF.boxshots.json")
RX = re.compile(r'videoId\\*":(\d+)\}\\*"\},\\*"artwork\(\{[^)]{0,300}?BOXSHOT[^)]{0,300}\)\\*":\{\\*"__typename'
                r'\\*":\\*"Image\\*",\\*"url\\*":\\*"(https:[^"\\]+(?:\\x2F[^"\\]*)*)')
GENRE = re.compile(r"/browse/genre/(\d+)")
SEEDS = ["83", "34399", "7424", "6839", "1365", "5763", "6548", "8711", "8933", "10118", "783", "11881",
         "64849", "26835", "7077", "31574", "10673", "2243108", "1819174", "89814", "107985", "67879"]


def unesc(u):
    return re.sub(r"\\x([0-9A-Fa-f]{2})", lambda m: chr(int(m.group(1), 16)), u)


def harvest(max_pages=800, budget_s=3600, http=None, log=print):
    http = http or Http(min_interval=0.4)
    try:
        boxes = json.load(open(BOX, encoding="utf-8"))
    except (OSError, ValueError):
        boxes = {}
    before, t0 = len(boxes), time.time()
    queue, seen, pages = list(SEEDS), set(SEEDS), 0
    while queue and pages < max_pages and time.time() - t0 < budget_s:
        g = queue.pop(0)
        try:
            r = http.get("https://www.netflix.com/sa/browse/genre/%s" % g)
        except Exception as e:  # noqa: BLE001
            log("genre %s failed: %s" % (g, e))
            continue
        pages += 1
        if r.status_code != 200:
            continue
        for vid, url in RX.findall(r.text):
            url = unesc(url)
            if "U6_eu_lw5TPOkLCYXBHQsUANDp0" in url:
                continue  # Netflix grey GRAY_BOX placeholder, not real artwork
            if not boxes.get(vid):
                boxes[vid] = url
        for ng in GENRE.findall(r.text):
            if ng not in seen:
                seen.add(ng)
                queue.append(ng)
        if pages % 50 == 0:
            log("genre pages %d, queue %d, boxshots %d (+%d)" % (pages, len(queue), len(boxes), len(boxes) - before))
            json.dump(boxes, open(BOX, "w", encoding="utf-8"), sort_keys=True)
    json.dump(boxes, open(BOX, "w", encoding="utf-8"), sort_keys=True)
    log("done: %d genre pages, %d boxshots (+%d)" % (pages, len(boxes), len(boxes) - before))
    return len(boxes) - before


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-pages", type=int, default=800)
    ap.add_argument("--budget-min", type=float, default=60)
    a = ap.parse_args()
    harvest(a.max_pages, a.budget_min * 60)
