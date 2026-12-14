# Arabic streaming metadata

Automatic, self-running scraper of title metadata from streaming platforms available in Saudi Arabia / MENA
(Arabic first). Updated daily by GitHub Actions (`.github/workflows/scrape.yml`).

For each title: page URL, poster, description (ar/en), seasons & episodes count, episode thumbnails,
episode descriptions and cast/crew where the platform publishes them. Images are stored as URLs.

* Data: `data/<PLATFORM>/<id>.json` (one file per title) + `data/<PLATFORM>/index.json`
* Run status per platform: `status/<PLATFORM>.json` · incremental state: `state/<PLATFORM>.json`
* Every run fetches only new titles + titles not refreshed for 14 days, capped per platform.

Total titles: **383** · last README build: 2026-12-14 18:58 UTC

| Code | Platform | Status | Titles saved | Titles in catalog | Last run (UTC) |
|---|---|---|---|---|---|
| AMZN | Amazon Prime Video | ⛔ not scraped: Prime Video pages are behind bot protection and geo/locale redirects; catalog API needs a signed-in session. | 0 | – | – |
| APTV | Apple TV | ✅ working | 77 | 153444 | 2026-12-14 18:58 |
| ARBY | Alarabyplus | ✅ working | 60 | 271 | 2026-12-14 18:53 |
| DP | Dubai Plus | ⛔ not scraped: Dubai Plus pages are client-side rendered (no metadata in HTML); sitemap lists ~700 titles but data needs its app API. | 0 | – | – |
| DSNP | Disney+ | ⛔ not scraped: Disney+ catalog/metadata is only served to signed-in sessions (robots.txt disallows all generic crawling). | 0 | – | – |
| HP | Hilal Play | ⛔ not scraped: Hilal Play pages are client-side rendered (no metadata in HTML); data needs its app API. | 0 | – | – |
| IT | iTunes | ⛔ not scraped: iTunes Search API returns no TV seasons for the Saudi store (country=sa); Apple catalog is covered by APTV. | 0 | – | – |
| MRYA | Maraya | ⛔ not scraped: Maraya pages are client-side rendered (no metadata in HTML); catalog is listed in a public sitemap but data needs its private API. | 0 | – | – |
| NF | Netflix | ✅ working | 66 | 26614 | 2026-12-14 18:54 |
| NP | Noor Play | ✅ working | 60 | 200 | 2026-12-14 18:53 |
| ORBIT | Orbit Now | ⛔ not scraped: orbitnow.com does not respond to scripted requests (connection refused / geo). | 0 | – | – |
| OSN | OSN+ | ⛔ not scraped: osnplus.com answers HTTP 406 (bot protection) to scripted requests; needs a real browser session or proxy. | 0 | – | – |
| OULA | Aloula | ⛔ not scraped: aloula.sa did not resolve / respond from the scraper host. | 0 | – | – |
| SHA | Shasha | ⛔ not scraped: shasha.com exposes no sitemap/public catalog endpoint without login. | 0 | – | – |
| SHAHID | Shahid | ✅ working | 60 | 4109 | 2026-12-14 18:55 |
| STARZ | STARZPLAY | ⚠️ RuntimeError: sitemap https://starzplay.com/tv-shows-sitemap-ar.xml -> HTTP 403 | 0 | 0 | 2026-12-14 18:53 |
| STC | STC TV | ⛔ not scraped: stctv.com has no usable sitemap and is a client-side app; its API needs a session token. | 0 | – | – |
| TOD | TOD | ⛔ not scraped: tod.tv rejects scripted requests (WAF 'Request Rejected'). | 0 | – | – |
| VIU | Viu | ⚠️ no titles yet | 0 | 306 | 2026-12-14 18:55 |
| WCHT | Watch It | ⚠️ RuntimeError: 25 consecutive failures, first: series-709: RuntimeError: HTTP 403 | 0 | 680 | 2026-12-14 18:53 |
| WK | Wide Khaliji | ⛔ not scraped: widekhaliji.com does not respond to scripted requests. | 0 | – | – |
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
