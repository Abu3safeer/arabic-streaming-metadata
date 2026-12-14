# Arabic streaming metadata

Automatic, self-running scraper of title metadata from streaming platforms available in Saudi Arabia / MENA
(Arabic first). Updated daily by GitHub Actions (`.github/workflows/scrape.yml`).

For each title: page URL, poster, description (ar/en), seasons & episodes count, episode thumbnails,
episode descriptions and cast/crew where the platform publishes them. Images are stored as URLs.

* Data: `data/<PLATFORM>/<id>.json` (one file per title) + `data/<PLATFORM>/index.json`
* Run status per platform: `status/<PLATFORM>.json` · incremental state: `state/<PLATFORM>.json`
* Every run fetches only new titles + titles not refreshed for 14 days, capped per platform.

Total titles: **1164** · last README build: 2026-12-14 21:06 UTC

| Code | Platform | Status | Titles saved | Titles in catalog | Last run (UTC) |
|---|---|---|---|---|---|
| AMZN | Amazon Prime Video | ✅ working | 56 | 351 | 2026-12-14 21:05 |
| APTV | Apple TV | ✅ working | 123 | 153444 | 2026-12-14 21:04 |
| ARBY | Alarabyplus | ✅ working | 84 | 271 | 2026-12-14 21:05 |
| DP | Dubai Plus | ✅ working | 56 | 716 | 2026-12-14 21:05 |
| DSNP | Disney+ | ✅ working | 56 | 1156 | 2026-12-14 21:04 |
| HP | Hilal Play | ✅ working | 56 | 165 | 2026-12-14 21:05 |
| IT | iTunes | ⛔ not scraped: iTunes Search API returns no TV seasons for the Saudi store (country=sa); Apple catalog is covered by APTV. | 0 | – | – |
| MRYA | Maraya | ✅ working | 56 | 1537 | 2026-12-14 21:06 |
| NF | Netflix | ✅ working | 109 | 26614 | 2026-12-14 21:05 |
| NP | Noor Play | ✅ working | 108 | 200 | 2026-12-14 21:04 |
| ORBIT | Orbit Now | ✅ working | 8 | 1 | 2026-12-14 21:04 |
| OSN | OSN+ | ⚠️ RuntimeError: 25 consecutive failures, first: 7607: RuntimeError: GET https://osnplus.com/sitemaps/sitemap_ar_sa_movies.xml -> HTTP 406 | 12 | 1098 | 2026-12-14 21:05 |
| OULA | Aloula | ✅ working | 56 | 452 | 2026-12-14 21:05 |
| SHA | Shasha | ✅ working | 56 | 174 | 2026-12-14 21:04 |
| SHAHID | Shahid | ✅ working | 108 | 4109 | 2026-12-14 21:05 |
| STARZ | STARZPLAY | ⚠️ RuntimeError: sitemap https://starzplay.com/tv-shows-sitemap-ar.xml -> HTTP 403 | 0 | 0 | 2026-12-14 21:04 |
| STC | STC TV | ✅ working | 56 | 5091 | 2026-12-14 21:04 |
| TOD | TOD | ⚠️ RuntimeError: 25 consecutive failures, first: 5069007: RuntimeError: HTTP 403 | 8 | 964 | 2026-12-14 21:04 |
| VIU | Viu | ⚠️ no titles yet | 0 | 306 | 2026-12-14 21:04 |
| WCHT | Watch It | ✅ working | 48 | 680 | 2026-12-14 21:04 |
| WK | Wide Khaliji | ⛔ not scraped: No web service: widekhaliji.com has no DNS record (dig returns nothing) and wide.sa is an unrelated agency; Wide exists only as the Android app 'واجد Wide' (com.ims.widekhaliji). | 0 | – | – |
| YANGO | Yango Play | ✅ working | 108 | 2068 | 2026-12-14 21:04 |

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
