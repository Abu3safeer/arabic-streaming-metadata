#!/usr/bin/env python3
"""Rebuild README.md stats table from status/*.json and data/*/index.json."""
import datetime as dt
import json
import os

from sources import PLATFORMS
from sources.unsupported import REASONS

ROOT = os.path.dirname(os.path.abspath(__file__))


def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


README_PATH = os.path.join(ROOT, "README.md")
GUIDE_MARKER = "data guide for programs and bots"
try:
    with open(README_PATH, encoding="utf-8") as f:
        if GUIDE_MARKER in f.read(2000):
            # README.md is the hand-written data guide for consumers; do not overwrite it.
            print("README: data guide present, left unchanged")
            raise SystemExit(0)
except OSError:
    pass

rows, total = [], 0
for code, name in PLATFORMS.items():
    st = load(os.path.join(ROOT, "status", code + ".json"))
    idx = load(os.path.join(ROOT, "data", code, "index.json")) or {}
    n = idx.get("count", 0)
    total += n
    if st:
        state = "✅ working" if st.get("ok") and n else ("⚠️ " + (st.get("error") or "no titles yet"))
        rows.append("| %s | %s | %s | %d | %s | %s | %s |" % (code, name, state, n, st.get("catalog") or 0, st.get("remaining") or 0,
                                                   (st.get("finished_at") or "")[:16].replace("T", " ")))
    else:
        rows.append("| %s | %s | ⛔ not scraped: %s | 0 | – | – | – |" % (code, name, REASONS.get(code, "not implemented")))

readme = """# Arabic streaming metadata

Automatic, self-running scraper of title metadata from streaming platforms available in Saudi Arabia / MENA
(Arabic first). Updated daily by GitHub Actions (`.github/workflows/scrape.yml`).

For each title: page URL, poster, description (ar/en), seasons & episodes count, episode thumbnails,
episode descriptions and cast/crew where the platform publishes them. Images are stored as URLs.

* Data: `data/<PLATFORM>/<id>.json` (one file per title) + `data/<PLATFORM>/index.json`
* Run status per platform: `status/<PLATFORM>.json` · incremental state: `state/<PLATFORM>.json`
* Every run fetches new titles first, then titles whose parser version is old, then titles not refreshed for 14 days.
  No per-run title cap, only a ~47 min time budget; while a queue is left the workflow starts the next run itself (full backfill).
* `poster` is the portrait image and `backdrop` the landscape one. Platforms that publish no portrait artwork keep the
  landscape image as `poster` (see "Posters" below).

Total titles: **%d** · last README build: %s UTC

| Code | Platform | Status | Titles saved | Titles in catalog | Queue left | Last run (UTC) |
|---|---|---|---|---|---|---|
%s

## Posters
Portrait `poster` + landscape `backdrop`: ARBY, DSNP, TOD, YANGO, NF (portrait where Netflix shows the title's boxshot in
another title's page; others fall back to landscape), AMZN (movies; series only have a 4:3 key art), and the platforms whose
own API/page publishes a vertical image (SHAHID, STC, ORBIT, SHA, DP, HP, MRYA, OULA, STARZ, VIU, APTV).
No public portrait artwork: WCHT (its API is signed/encrypted, not used), OSN (title pages answer 406, only the sitemap thumbnail
exists), NP.

## Schema (`data/<PLATFORM>/<id>.json`)
```json
{"platform": "NF", "id": "81676358", "url": "https://www.netflix.com/sa/title/81676358", "type": "series",
 "title": {"ar": "...", "en": "..."}, "description": {"ar": "...", "en": "..."},
 "poster": "https://...", "backdrop": null, "year": 2024, "genres": ["..."],
 "seasons_count": 3, "episodes_count": 37,
 "seasons": [{"number": 1, "id": "...", "title": "...", "episodes": [
   {"number": 1, "id": "...", "title": "...", "description": "...", "thumbnail": "https://...",
    "url": "https://...", "duration_sec": 3408, "air_date": "2024-08-07"}]}],
 "cast": [{"name": "...", "character": "..."}], "crew": [{"name": "...", "job": "Director"}],
 "source": "netflix-web+graphql", "fetched_at": "2026-12-14T18:49:45+00:00"}
```

Run locally: `pip install requests && python run.py --platform SHAHID --max 20`
""" % (total, dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), "\n".join(rows))

with open(README_PATH, "w", encoding="utf-8") as f:
    f.write(readme)
print("README: %d titles" % total)
