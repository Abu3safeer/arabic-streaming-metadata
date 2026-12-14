# Arabic streaming metadata

Automatic, self-running scraper of title metadata from streaming platforms available in Saudi Arabia / MENA
(Arabic first). Updated daily by GitHub Actions (`.github/workflows/scrape.yml`).

For each title: page URL, poster, description (ar/en), seasons & episodes count, episode thumbnails,
episode descriptions and cast/crew where the platform publishes them. Images are stored as URLs.

* Data: `data/<PLATFORM>/<id>.json` (one file per title) + `data/<PLATFORM>/index.json`
* Run status per platform: `status/<PLATFORM>.json` · incremental state: `state/<PLATFORM>.json`
* Every run fetches only new titles + titles not refreshed for 14 days, capped per platform.

Total titles: **451** · last README build: 2026-12-14 21:03 UTC

| Code | Platform | Status | Titles saved | Titles in catalog | Last run (UTC) |
|---|---|---|---|---|---|
| AMZN | Amazon Prime Video | ✅ working | 8 | 351 | 2026-12-14 20:45 |
| APTV | Apple TV | ✅ working | 77 | 153444 | 2026-12-14 18:58 |
| ARBY | Alarabyplus | ✅ working | 36 | 271 | 2026-12-14 18:53 |
| DP | Dubai Plus | ✅ working | 8 | 716 | 2026-12-14 21:02 |
| DSNP | Disney+ | ✅ working | 8 | 1156 | 2026-12-14 20:45 |
| HP | Hilal Play | ✅ working | 8 | 165 | 2026-12-14 21:02 |
| IT | iTunes | ⛔ not scraped: iTunes Search API returns no TV seasons for the Saudi store (country=sa); Apple catalog is covered by APTV. | 0 | – | – |
| MRYA | Maraya | ✅ working | 8 | 1537 | 2026-12-14 20:58 |
| NF | Netflix | ✅ working | 66 | 26614 | 2026-12-14 18:54 |
| NP | Noor Play | ✅ working | 60 | 200 | 2026-12-14 18:53 |
| ORBIT | Orbit Now | ✅ working | 8 | 1 | 2026-12-14 20:48 |
| OSN | OSN+ | ✅ working | 12 | 1098 | 2026-12-14 21:03 |
| OULA | Aloula | ✅ working | 8 | 452 | 2026-12-14 20:55 |
| SHA | Shasha | ✅ working | 8 | 174 | 2026-12-14 20:47 |
| SHAHID | Shahid | ✅ working | 60 | 4109 | 2026-12-14 18:55 |
| STARZ | STARZPLAY | ⚠️ RuntimeError: sitemap https://starzplay.com/tv-shows-sitemap-ar.xml -> HTTP 403 | 0 | 0 | 2026-12-14 18:53 |
| STC | STC TV | ✅ working | 8 | 5091 | 2026-12-14 20:46 |
| TOD | TOD | ✅ working | 8 | 964 | 2026-12-14 20:42 |
| VIU | Viu | ⚠️ no titles yet | 0 | 306 | 2026-12-14 18:55 |
| WCHT | Watch It | ⚠️ RuntimeError: 25 consecutive failures, first: series-709: RuntimeError: HTTP 403 | 0 | 680 | 2026-12-14 18:53 |
| WK | Wide Khaliji | ⛔ not scraped: No web service: widekhaliji.com has no DNS record (dig returns nothing) and wide.sa is an unrelated agency; Wide exists only as the Android app 'واجد Wide' (com.ims.widekhaliji). | 0 | – | – |
| YANGO | Yango Play | ✅ working | 60 | 2068 | 2026-12-14 18:53 |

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
