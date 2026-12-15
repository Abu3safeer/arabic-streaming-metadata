# Arabic streaming metadata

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

Total titles: **32311** · last README build: 2026-12-15 07:21 UTC

| Code | Platform | Status | Titles saved | Titles in catalog | Queue left | Last run (UTC) |
|---|---|---|---|---|---|---|
| AMZN | Amazon Prime Video | ✅ working | 1590 | 16022 | 22699 | 2026-12-15 07:20 |
| APTV | Apple TV | ✅ working | 1419 | 153444 | 126303 | 2026-12-15 07:20 |
| ARBY | Alarabyplus | ✅ working | 246 | 271 | 0 | 2026-12-15 05:30 |
| DP | Dubai Plus | ✅ working | 498 | 716 | 0 | 2026-12-15 05:38 |
| DSNP | Disney+ | ✅ working | 1155 | 1156 | 0 | 2026-12-15 05:41 |
| HP | Hilal Play | ✅ working | 165 | 165 | 0 | 2026-12-15 05:33 |
| IT | iTunes | ⛔ not scraped: iTunes Search API returns no TV seasons for the Saudi store (country=sa); Apple catalog is covered by APTV. | 0 | – | – | – |
| MRYA | Maraya | ✅ working | 1534 | 1537 | 0 | 2026-12-15 06:00 |
| NF | Netflix | ✅ working | 8097 | 26614 | 10151 | 2026-12-15 07:20 |
| NP | Noor Play | ✅ working | 200 | 200 | 0 | 2026-12-15 05:31 |
| ORBIT | Orbit Now | ✅ working | 773 | 773 | 0 | 2026-12-15 05:33 |
| OSN | OSN+ | ✅ working | 1098 | 1098 | 0 | 2026-12-15 05:32 |
| OULA | Aloula | ✅ working | 452 | 452 | 0 | 2026-12-15 05:39 |
| SHA | Shasha | ✅ working | 174 | 174 | 0 | 2026-12-15 05:30 |
| SHAHID | Shahid | ✅ working | 4094 | 4109 | 15 | 2026-12-15 06:48 |
| STARZ | STARZPLAY | ✅ working | 2097 | 2097 | 0 | 2026-12-15 05:47 |
| STC | STC TV | ✅ working | 5089 | 5091 | 0 | 2026-12-15 05:59 |
| TOD | TOD | ⚠️ RuntimeError: 25 consecutive failures, first: 5065946: RuntimeError: HTTP 403 | 92 | 964 | 0 | 2026-12-15 05:30 |
| VIU | Viu | ⚠️ every title unavailable from this runner (geo-blocked?) | 60 | 306 | 0 | 2026-12-15 05:32 |
| WCHT | Watch It | ⚠️ RuntimeError: 25 consecutive failures, first: series-50: RuntimeError: HTTP 403 | 48 | 680 | 0 | 2026-12-15 05:30 |
| WK | Wide Khaliji | ⛔ not scraped: No web service: widekhaliji.com has no DNS record (dig returns nothing) and wide.sa is an unrelated agency; Wide exists only as the Android app 'واجد Wide' (com.ims.widekhaliji). | 0 | – | – | – |
| YANGO | Yango Play | ✅ working | 2068 | 2068 | 0 | 2026-12-15 05:47 |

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
