# Arabic streaming metadata — data guide for programs and bots

> التشغيل على ويندوز (بدل GitHub Actions): [windows/README.md](windows/README.md)

This file is the contract for reading this repository. It describes every file, every field and every platform, so a program never has to guess. Machine-readable companions are in [`schema/`](schema/): [`title.schema.json`](schema/title.schema.json), [`index.schema.json`](schema/index.schema.json) and [`platforms.json`](schema/platforms.json).

## 1. What this repository is

Metadata of movies and series offered by streaming platforms available in Saudi Arabia, collected automatically from each platform's public pages, sitemaps and guest APIs. Arabic first. Images are stored as URLs, never as files. GitHub Actions refreshes the data (`.github/workflows/scrape.yml`).

Total titles: **50292** · last README build: 2026-12-15 13:53 UTC

| Code | Platform | Status | Titles saved | Titles in catalog | Queue left | Last run (UTC) |
|---|---|---|---|---|---|---|
| AMZN | Amazon Prime Video | 6959 | 14785 | movie 4838, series 2121 | 100% | 0% | 100% | 100% | 100% | 100% | local |
| APTV | Apple TV | 6043 | 153444 | series 5930, movie 113 | 100% | 0% | 98% | 99% | 99% | 100% | github-actions |
| ARBY | Alarabyplus | 246 | 271 | series 173, movie 73 | 100% | 70% | 100% | 100% | 100% | 100% | github-actions |
| DP | Dubai Plus | 498 | 716 | series 493, movie 5 | 100% | 100% | 95% | 100% | 100% | 100% | github-actions |
| DSNP | Disney+ | 3057 | 3064 | movie 2016, series 1041 | 100% | 100% | 100% | 100% | 100% | 100% | github-actions |
| HP | Hilal Play | 165 | 165 | series 130, movie 35 | 100% | 0% | 100% | 100% | 100% | 98% | github-actions |
| MRYA | Maraya | 1534 | 1537 | series 1096, movie 302, audio 136 | 100% | 0% | 100% | 100% | 100% | 100% | github-actions |
| NF | Netflix | 12446 | 26614 | movie 8801, series 3645 | 100% | 100% | 99% | 87% | 78% | 88% | local |
| NP | Noor Play | 200 | 200 | series 167, movie 33 | 100% | 0% | 100% | 100% | 82% | 100% | local |
| ORBIT | Orbit Now | 773 | 773 | series 398, movie 375 | 100% | 0% | 99% | 100% | 100% | 100% | github-actions |
| OSN | OSN+ | 2234 | 2234 | series 1136, movie 1098 | 100% | 0% | 100% | 100% | 100% | 100% | local |
| OULA | Aloula | 452 | 452 | series 402, movie 50 | 100% | 0% | 100% | 100% | 100% | 100% | github-actions |
| SHA | Shasha | 174 | 174 | series 174 | 100% | 100% | 52% | 100% | 100% | 99% | github-actions |
| SHAHID | Shahid | 4094 | 4109 | series 2734, movie 1360 | 100% | 0% | 97% | 100% | 43% | 100% | github-actions |
| STARZ | STARZPLAY | 2070 | 2097 | movie 1083, series 987 | 100% | 0% | 100% | 100% | 100% | 100% | local |
| STC | STC TV | 5089 | 5091 | movie 4237, series 852 | 100% | 100% | 100% | 100% | 100% | 100% | github-actions |
| TOD | TOD | 1204 | 1258 | movie 744, series 460 | 100% | 0% | 100% | 100% | 100% | 100% | local |
| VIU | Viu | 306 | 306 | series 249, movie 57 | 100% | 0% | 100% | 100% | 100% | 100% | local |
| WCHT | Watch It | 680 | 680 | series 680 | 100% | 0% | 100% | 100% | 100% | 0% | local |
| YANGO | Yango Play | 2068 | 2068 | movie 1264, series 804 | 100% | 0% | 100% | 100% | 100% | 59% | local |

```
https://raw.githubusercontent.com/Abu3safeer/arabic-streaming-metadata/main/data/<CODE>/index.json
https://raw.githubusercontent.com/Abu3safeer/arabic-streaming-metadata/main/data/<CODE>/<file>
https://abu3safeer.github.io/arabic-streaming-metadata/            (viewer site)
https://abu3safeer.github.io/arabic-streaming-metadata/data/<CODE>/index.json   (same data via GitHub Pages)
https://abu3safeer.github.io/arabic-streaming-metadata/feed.json
```

All JSON is UTF-8. Raw GitHub URLs can be cached for a few minutes; use the `generated` field of an index to see when it was built. To read a consistent snapshot, clone the repository or read a specific commit SHA instead of `main`.

## 3. Directory layout

| Path | What it is | For consumers |
|---|---|---|
| `data/<CODE>/<file>.json` | One title. `<CODE>` is the platform code (section 8). | Main data. |
| `data/<CODE>/index.json` | List of all titles saved for that platform, with summary fields. | Start here. |
| `status/<CODE>.json` | Result of the platform's last run (counts, errors, queue left). | Health check. |
| `state/<CODE>.json` | Scraper bookkeeping: cached catalog and per-title fetch status (`ok`, `unavailable`, `error`). | Tells which catalog ids have no data and why. |
| `state/<CODE>.*.json` | Helper caches (e.g. `AMZN.shows.json`, `NF.boxshots.json`, `OSN.portraits.json`, `NP.portraits.json`, `AMZN.discovered.json`). | Internal; not needed to read titles. |
| `site/history.json` | First-seen and last-change time per title, key `"<CODE>/<id>"`. | Incremental sync. |
| `site/feed.json` | All platforms merged into one list for the viewer (short keys). | Optional shortcut. |
| `site/index.html`, `site/app.js`, `site/style.css` | Viewer web page (GitHub Pages). | Humans. |
| `schema/` | JSON Schemas and platform manifest. | Validation. |
| `state/PROGRESS.md` | Work log of the maintainer bots. | Informational. |
| `run.py`, `core.py`, `sources/`, `dedupe_amzn.py`, `apply_boxshots.py`, `build_site.py`, `build_readme.py` | Scraper and build scripts. | Do not need to run them to read data. |

File names: `<file>` is the title `id` with every character outside `[0-9A-Za-z._-]` replaced by `_`, cut to 120 characters, plus `.json`. Today every file name equals `<id>.json`. Always use the `file` field from the index instead of building the name.

## 4. Update schedule

- `.github/workflows/scrape.yml` runs on schedule at **00:23 UTC** and **12:41 UTC** (03:23 and 15:41 Riyadh), and can be started manually.
- Each run scrapes platforms in parallel, then a commit job merges results onto the newest `main` with `merge_run.py` (3-way merge against the commit the run started from: a platform is skipped when its parser changed on `main` since then, files deleted on `main` stay deleted, a title changed on both sides keeps the newer `fetched_at` / state `ts`), runs the Amazon dedupe, the Netflix/OSN poster pass and `postfix.py` (data fixes applied with the current code), rebuilds the site and pushes one commit `data: update <date> <time> UTC`. If the push is rejected because `main` moved, the merge is redone on the new `main` (no blind overwrite).
- A platform run has a time budget of about 47 minutes. If titles are still queued (`status/<CODE>.json` → `remaining` > 0 and something was fetched), the workflow starts the next run itself, up to 40 chained runs; it does not start one while another scrape run is queued or running, and each scheduled run starts a new chain. Large catalogs (AMZN, APTV) are still being backfilled, so their title counts grow.
- Inside a platform, new titles are fetched first, then titles whose sitemap date changed, then titles fetched with an older parser version, then titles not refreshed for 14 days. The catalog list itself is re-listed about every 3 days.
- A title file is rewritten only when its content changed; `fetched_at` is the time of that last change.
- Some platforms are geo-blocked from GitHub's US runners (workflow flag `geo: true`: NF, STARZ, WCHT, VIU, TOD, AMZN, ORBIT, MRYA, OULA, DP, OSN). A run's output is discarded (previous data stays) only when it looks blocked: nothing fetched and every error is HTTP 403/451, everything came back unavailable (geo-blocked), or the catalog listing itself failed. Ordinary per-title errors are kept in state and retried after a day. `status/<CODE>.json` → `runner` says whether the last run was `github-actions` or `local`. OSN, STARZ, VIU, TOD and WCHT are seeded from a machine with a Saudi IP, so their data can lag behind the platform. AMZN runs on Actions in remote mode (Saudi availability from JustWatch SA, see the AMZN section); its full Saudi check runs from a machine with a Saudi IP.


## 5. Title files: `data/<CODE>/<file>.json`

Every title file has the same 17 base keys, on every platform. Platform-specific optional keys are listed after the table. A value the platform does not provide is `null` (or `[]` for lists). Schema: [`schema/title.schema.json`](schema/title.schema.json).

### 5.1 Base fields

| Field | Type | Null? | Missing? | Meaning |
|---|---|---|---|---|
| `platform` | string | no | never | Platform code, equal to the folder name. |
| `id` | string | no | never | Platform title id. Always a string, even if numeric. Unique within the platform. Stable key: (`platform`, `id`). |
| `url` | string | no | never | Link to the title on the platform. Format differs per platform (section 8). For STC it opens the title's details on web.stctv.com as a signed-out guest (section 8). |
| `type` | string or null | yes | never | `movie`, `series`, `audio` (MRYA radio programs only), or `null` when the platform does not say (a few NF titles). |
| `title` | object `{ar, en}` | — | never | Title. `ar` and `en` are string or null. `ar` is the text of the Arabic storefront and is sometimes still Latin script (most AMZN titles, many APTV/NF/SHAHID/TOD titles). `en` is filled only on ARBY (series), DP, DSNP, NF, SHA, STC. |
| `description` | object `{ar, en}` | — | never | Synopsis, same language rules. `en` is filled only on NF, SHA, STC. |
| `poster` | string or null | yes | never | Portrait artwork URL. Null when the platform publishes no portrait artwork for the title (see 5.4). |
| `backdrop` | string or null | yes | never | Landscape artwork URL. |
| `year` | integer or null | yes | never | Release year. Never filled on NP, TOD, WCHT. |
| `genres` | array of strings | no (can be `[]`) | never | Genre names, usually Arabic. |
| `seasons_count` | integer or null | yes | never | Number of seasons. If the platform gives no count and `seasons` is non-empty, it is `seasons.length`. |
| `episodes_count` | integer or null | yes | never | Number of episodes: the larger of the platform's count and the number of episodes listed in `seasons`. |
| `seasons` | array of season objects | no | never | Seasons with their episodes. Always an array in current data (never null). `[]` for movies and whenever no episode list was collected. |
| `cast` | array of objects | no (can be `[]`) | never | `{"name": string}`; APTV may add `"character"`. |
| `crew` | array of objects | no (can be `[]`) | never | `{"name": string, "job": string}`, e.g. Director, Producer, or the platform's Arabic role label. |
| `source` | string | no | never | Scraper path that produced the record (e.g. `shahid-api`, `page-jsonld/og`, `osn-video-sitemap`). |
| `fetched_at` | string | no | never | UTC ISO 8601 time the file was last written = when its content last changed, e.g. `2026-12-15T10:03:06+00:00`. Unchanged re-fetches do not update it. |

### 5.2 Optional platform fields

These keys exist only on the platforms named. On those platforms the key is present but can be null or empty.

| Field | Type | Platforms | Meaning |
|---|---|---|---|
| `content_rating` | string or null | ARBY, DP, DSNP, SHA, OSN (series only) | Age rating as written by the platform, e.g. `7+`, `PG-13`, `PG 15`. |
| `tags` | array of strings | ARBY, OSN (movies only) | ARBY tags; OSN video sitemap tags (include cast names). |
| `duration_sec` | number | ARBY, DP, HP, ORBIT, OSN (movies), STC (movies) | Movie runtime in seconds. STC values can be floats. |
| `channels` | array of strings | MRYA, OULA | Channel names, e.g. `تلفزيون  الشارقة`. Can be `[]`. |
| `release_date` | string | OSN (movies) | Publication date from the video sitemap. |
| `guid` | string | STC | thePlatform guid of the entry. |
| `series_id` | string | VIU | Viu series id. The record `id` is the lowest episode product id of the series. |

### 5.3 Seasons and episodes

Season object:

| Field | Type | Null? | Meaning |
|---|---|---|---|
| `number` | integer or null | yes | Season number. |
| `id` | string, integer or null | yes | Platform season id. Integer on HP; always null on STC, STARZ and TOD. |
| `title` | string or null | yes | Season title. |
| `description` | string or null | yes | Optional, DP only. |
| `episodes_count` | integer | no | Optional, DP, MRYA, OULA, TOD. |
| `episodes` | array of episode objects | no | Can be `[]`. |

Episode object (all 8 keys always present):

| Field | Type | Null? | Meaning |
|---|---|---|---|
| `number` | integer or null | yes | Episode number (VIU trailers are not included; a VIU title whose episode list could not be loaded keeps one detailed episode with a string number). |
| `id` | string or null | yes | Platform episode id. Always null on TOD. |
| `title` | string or null | yes | Episode title. Can be a blank string (`" "`) on SHAHID. |
| `description` | string or null | yes | Episode synopsis. Can be blank. Never just a copy of the episode title (such copies are stored as null). On VIU only set when it differs from the show synopsis. |
| `thumbnail` | string or null | yes | Episode image URL. |
| `url` | string or null | yes | Episode link where the platform exposes one. |
| `duration_sec` | number or null | yes | Seconds (float on STC). |
| `air_date` | string or null | yes | `YYYY-MM-DD` on NF and SHAHID; Arabic date text such as `4 سبتمبر 1997` on AMZN; `YYYY-MM-DD` or year only `YYYY` on OSN; null on other platforms. |
| `duration` | string | — | Optional extra key, VIU only, and only on the single detailed episode of a title whose episode list could not be loaded: seconds as a string. |

Movies: `seasons` is `[]` and `seasons_count`/`episodes_count` are null, except VIU, where every title (movies too) has one season. MRYA `audio` titles have seasons like series.

Series without episode lists: WCHT series never have `seasons` (Watch It's episode API needs app-signed requests and returns encrypted data). YANGO series have episodes only where Yango lists them (about 60%; the rest have only `seasons_count`). On NF only part of the series have episodes (see section 8).

### 5.4 Posters: `poster` vs `backdrop`

- `poster` = portrait image, `backdrop` = landscape image.
- If no portrait is available for a title, `poster` is null. The landscape image, when published, stays in `backdrop`.
- Portraits are used on every platform where one is published: STARZ (`-portrait-poster-v2.jpg`), WCHT (1284x1716 phone rendition), NP (portrait show cards), OSN (harvested portraits plus portraits derived from the artwork CDN naming scheme), TOD, YANGO, NF (boxshots), DSNP, VIU, MRYA/OULA and the API platforms. Use `backdrop` when you need a landscape image; if `backdrop` is null, fall back to `poster`.
- Either field can be null; a few titles have no image at all (mostly NF). `poster == backdrop` can still happen when a platform publishes only one image and that image is portrait (e.g. one MRYA title and a few DP titles).

### 5.5 Examples

Series — `data/DSNP/bb33d0c2-b077-4bc0-a549-d2ca27d4afa8.json` (lists shortened)

```json
{
 "platform": "DSNP",
 "id": "bb33d0c2-b077-4bc0-a549-d2ca27d4afa8",
 "url": "https://www.disneyplus.com/ar-sa/browse/entity-bb33d0c2-b077-4bc0-a549-d2ca27d4afa8",
 "type": "series",
 "title": {
  "ar": "البطلة",
  "en": "Medalist"
 },
 "description": {
  "ar": "يلتقي \"تسوكاسا أكيوراجي\"، المتزلج خائب الأمل، بفتاة تُدعى \"إينوري يوتسوكا\"، التو…",
  "en": null
 },
 "poster": "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/019d7782-ead7-7c07-b983-2ae694f2eab8/compose?format=jpeg&width=600",
 "backdrop": "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/01a0ce34-c2d5-7f77-a743-111f56fab731/compose?format=webp&width=2880",
 "year": 2025,
 "genres": [
  "دراما",
  "رسوم متحركة",
  "أنيمي",
  "رياضة"
 ],
 "seasons_count": 2,
 "episodes_count": 22,
 "seasons": [
  {
   "number": 1,
   "id": "f8d056c0-1180-4474-9c4b-fed8f2c4217d",
   "title": "الموسم 1",
   "episodes": [
    {
     "number": 1,
     "id": "bbd81eb3-3487-4520-b463-129f6c0e0585",
     "title": "عبقرية على الجليد",
     "description": "يلتقي المتزلج الفني السابق \"تسوكاسا\" بـ\"إينوري\".",
     "thumbnail": "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/1bd11c42-a73e-43e8-a917-bca6199e4991/compose?format=webp&width=640",
     "url": null,
     "duration_sec": null,
     "air_date": null
    },
    {
     "number": 2,
     "id": "8dd81d6c-f71f-4ec2-bbd6-134c139d4a38",
     "title": "اختبار الشارة التمهيدي",
     "description": "يشجع \"تسوكاسا\" و\"هيتومي\" \"إينوري\" لخوض اختبار الشارة.",
     "thumbnail": "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/b1117788-4df3-4892-8ff3-6525c79e5f0f/compose?format=webp&width=640",
     "url": null,
     "duration_sec": null,
     "air_date": null
    }
   ]
  }
 ],
 "cast": [
  {
   "name": "ناتسومي هاروس"
  },
  {
   "name": "تاكيو أوتسوكا"
  }
 ],
 "crew": [],
 "source": "disneyplus-page",
 "content_rating": "13+",
 "fetched_at": "2026-12-15T09:20:06+00:00"
}
```

Movie — `data/ORBIT/vod--GXKs55MMqJ2bAsosemRR.json`

```json
{
 "platform": "ORBIT",
 "id": "vod--GXKs55MMqJ2bAsosemRR",
 "url": "https://watch.orbit-now.com/watch/vod--GXKs55MMqJ2bAsosemRR/VOD",
 "type": "movie",
 "title": {
  "ar": "أم رتيبة",
  "en": null
 },
 "description": {
  "ar": "عبد الصبور رجل متشدد مع شقيقته أم رتيبه ويعالج شقيقه المريض سليمان بطرق غريبة. ل…",
  "en": null
 },
 "poster": "https://cache4.orbit-now.com/content/vod--GXKs55MMqJ2bAsosemRR/images/ar_poster.jpg?v=3",
 "backdrop": "https://cache4.orbit-now.com/content/vod--GXKs55MMqJ2bAsosemRR/images/ar_background.jpg?v=3",
 "year": 1959,
 "genres": [
  "غموض وتشويق",
  "إجتماعي",
  "مصري",
  "مصري",
  "كلاسيكي",
  "دراما",
  "تشويق"
 ],
 "seasons_count": null,
 "episodes_count": null,
 "seasons": [],
 "cast": [],
 "crew": [],
 "source": "orbitnow-guest-api",
 "duration_sec": 6034,
 "fetched_at": "2026-12-14T21:17:24+00:00"
}
```


## 6. Index files: `data/<CODE>/index.json`

One per platform, rebuilt at the end of every run of that platform. Schema: [`schema/index.schema.json`](schema/index.schema.json).

| Field | Type | Null? | Meaning |
|---|---|---|---|
| `platform` | string | no | Platform code. |
| `name` | string | no | Platform display name. |
| `count` | integer | no | Number of entries in `titles` = number of title files in the folder. |
| `generated` | string | no | UTC ISO 8601 time the index was rebuilt. |
| `titles` | array | no | One entry per title file, sorted by file name. |

Each entry in `titles`:

| Field | Type | Null? | Meaning |
|---|---|---|---|
| `id` | string | no | Title id. |
| `file` | string | no | File name inside `data/<CODE>/`. Load `data/<CODE>/<file>`. |
| `type` | string or null | yes | Copy of `type`. |
| `title_ar` | string or null | yes | Copy of `title.ar`. |
| `title_en` | string or null | yes | Copy of `title.en`. |
| `url` | string | no | Copy of `url`. |
| `poster` | string or null | yes | Copy of `poster`. |
| `seasons` | integer or null | yes | Copy of `seasons_count`. |
| `episodes` | integer or null | yes | Copy of `episodes_count`. |
| `updated` | string or null | yes | Copy of `fetched_at`: when the title's content last changed. |

The index has no `backdrop`, description, episodes or cast; load the title file for those.

Example — `data/DSNP/index.json` (one entry shown):

```json
{
 "platform": "DSNP",
 "name": "Disney+",
 "count": 3057,
 "generated": "2026-12-15T09:30:13+00:00",
 "titles": [
  {
   "id": "bb33d0c2-b077-4bc0-a549-d2ca27d4afa8",
   "file": "bb33d0c2-b077-4bc0-a549-d2ca27d4afa8.json",
   "type": "series",
   "title_ar": "البطلة",
   "title_en": "Medalist",
   "url": "https://www.disneyplus.com/ar-sa/browse/entity-bb33d0c2-b077-4bc0-a549-d2ca27d4afa8",
   "poster": "https://disney.images.edge.bamgrid.com/ripcut-delivery/v2/variant/disney/019d7782-ead7-7c07-b983-2ae694f2eab8/compose?format=jpeg&width=600",
   "seasons": 2,
   "episodes": 22,
   "updated": "2026-12-15T09:20:06+00:00"
  }
 ]
}
```

## 7. Status, state, history and feed files

### 7.1 `status/<CODE>.json` — last run of a platform

| Field | Type | Meaning |
|---|---|---|
| `platform`, `name` | string | Code and display name. |
| `started_at`, `finished_at` | string | UTC ISO 8601 run times. |
| `runner` | string | `github-actions` or `local`. |
| `ok` | boolean | `false` if the run failed (e.g. blocked, listing failed). |
| `error` | string or null | Error message when the run failed. |
| `catalog` | integer | Titles in the platform's discovered catalog. |
| `fetched` | integer | Titles fetched successfully in this run. |
| `changed` | integer | Title files written (new or changed content) in this run. |
| `unavailable` | integer | Titles this run found unavailable (see 7.2). |
| `held` | integer | Titles whose new result had lost a field or over 20% of its episodes; the saved file was kept. Accepted on the third such fetch in a row. Samples in `held_sample`. |
| `stopped` | boolean | Optional. The platform was stopped after 25 blocked answers (HTTP 403/451) in a row. |
| `blocked`, `blocked_since`, `last_attempt` | boolean, string, string | Optional. The last run got nothing (blocked, crashed or timed out), so its output was dropped: `ok` is false, the saved data stays, and the counts are those of the last good run. |
| `failed` | integer | Titles whose fetch failed with an error in this run. |
| `errors_sample` | array of strings | Up to 5 error messages. |
| `remaining` | integer | New titles, or titles fetched by an older parser version, still queued. `0` means the backfill of that platform is complete. |
| `titles_total` | integer | Title files saved after the run (= index `count`). |
| `duration_s` | integer | Run duration in seconds. |

### 7.2 `state/<CODE>.json` — per-title fetch status

| Field | Type | Meaning |
|---|---|---|
| `catalog` | array of `[id, url, lastmod]` | Discovered catalog. `url` and `lastmod` can be null. |
| `listed_at` | string | When the catalog was last listed. |
| `list_version` | integer | Optional (DSNP). |
| `titles` | object id → record | One record per catalog id that was tried. |

Record fields: `ts` (number, Unix seconds of the last attempt), `status` (`ok`, `unavailable` or `error`), `lastmod` (string or null), `hash` (only when `ok`), `v` (parser version, only when `ok`).

- `ok`: the title is saved; a file exists.
- `unavailable`: the platform answered that the title is not available (not found, not offered in Saudi Arabia, or, for AMZN, a duplicate of a show already saved). No file exists.
- `error`: the fetch failed (network or parse error). No file exists unless an earlier successful fetch saved one. It is retried later.

Unavailable and failed entries are therefore **not** in `data/` and not in the index. There is no "unavailable" flag inside title files.

### 7.3 `site/history.json` — first seen and last change

`{"titles": {"<CODE>/<id>": {"added": ..., "commit": ..., "updated": ...}}}`

| Field | Type | Null? | Meaning |
|---|---|---|---|
| `added` | string | no | When the title file first appeared (git commit time, or `fetched_at` if git history is unavailable). |
| `commit` | string or null | yes | Commit time of the last git commit that touched the file. |
| `updated` | string | no | When the content last changed. |

Entries of titles that no longer exist are removed. Note `commit` uses git's own offset (e.g. `...Z`).

### 7.4 `site/feed.json` — merged list for the viewer

`{"generated", "platforms": [{"code","name","count"}], "status": [...], "titles": [...]}`. Each title: `p` (code), `id`, `file`, `t` (Arabic title, or English, or id), `te` (English title if different), `type` (inferred by the site when the data has none), `poster`, `year`, `seasons`, `episodes`, `added`, `updated`. Convenient for a single download, but the per-platform index files are the authoritative listing.


## 8. How to read the data (recommended algorithm)

1. **Discover platforms.** Read `schema/platforms.json`. Use entries with `"scraped": true`; each has a `code`. (`IT` and `WK` are listed but not scraped and have no folder.)
2. **List titles.** For each code, GET `data/<CODE>/index.json`. Iterate `titles`. Each entry gives `id`, `file`, titles, `type`, `url`, `poster`, counts and `updated`.
3. **Load details.** For each entry, GET `data/<CODE>/<file>` (URL-encode the file name). Do not build the file name from `id` yourself.
4. **Handle missing values.** Treat `null`, missing optional keys and blank strings as "unknown". Never assume `type`; when it is null, use the platform section (e.g. WCHT ids start with `series-`) or leave it unknown.
5. **Unavailable / failed titles.** They have no file. To know why a catalog id is missing, read `state/<CODE>.json` → `titles[id].status` (`unavailable` or `error`). Catalog ids never tried yet are absent from `titles`.
6. **Incremental sync.** Keep your own copy keyed by `(platform, id)`, plus the `updated` value of each index entry (or `site/history.json`):
   - new `id` in the index → new title, download it;
   - same `id` with a different `updated` → changed, download it again;
   - `id` that was in your copy but is no longer in the index → removed from the published data (see section 10).
   - `index.generated` tells you when the listing was rebuilt; it changes on every run even if nothing changed.
7. **Check freshness.** `status/<CODE>.json`: `ok`, `finished_at`, `remaining`, `runner`.

Python sketch:

```python
import json, urllib.request, urllib.parse
RAW = "https://raw.githubusercontent.com/Abu3safeer/arabic-streaming-metadata/main/"
def get(path):
    with urllib.request.urlopen(RAW + urllib.parse.quote(path)) as r:
        return json.load(r)

manifest = get("schema/platforms.json")
known = {}  # your stored {(code, id): updated}
for p in manifest["platforms"]:
    if not p["scraped"]:
        continue
    code = p["code"]
    index = get(f"data/{code}/index.json")
    seen = set()
    for e in index["titles"]:
        key = (code, e["id"]); seen.add(key)
        if known.get(key) != e["updated"]:
            title = get(f"data/{code}/{e['file']}")
            # ... store title ...
            known[key] = e["updated"]
    for key in [k for k in known if k[0] == code and k not in seen]:
        # removed from published data
        del known[key]
```

## 9. Platform overview

Percentages are the share of saved titles (or of episodes, where marked) where the field has a non-empty value. Snapshot: commit `6d4f443f`, 2026-12-15 13:53 UTC.

| Code | Platform | Saved titles | Catalog ids | Types | title.ar | title.en | desc.ar | poster | backdrop | seasons listed (series) | Last run runner |
|---|---|---|---|---|---|---|---|---|---|---|---|
| AMZN | Amazon Prime Video | 7758 | 85298 | movie 5198, series 2560 | 100% | 0% | 100% | 100% | 100% | 100% | github-actions |
| APTV | Apple TV | 4730 | 153444 | series 4617, movie 113 | 100% | 0% | 98% | 99% | 99% | 100% | github-actions |
| ARBY | Alarabyplus | 246 | 271 | series 173, movie 73 | 100% | 70% | 100% | 100% | 100% | 100% | github-actions |
| DP | Dubai Plus | 498 | 716 | series 493, movie 5 | 100% | 100% | 95% | 100% | 100% | 100% | github-actions |
| DSNP | Disney+ | 3057 | 3064 | movie 2016, series 1041 | 100% | 100% | 100% | 100% | 100% | 100% | github-actions |
| HP | Hilal Play | 165 | 165 | series 130, movie 35 | 100% | 0% | 100% | 100% | 100% | 98% | github-actions |
| MRYA | Maraya | 1534 | 1537 | series 1096, movie 302, audio 136 | 100% | 0% | 100% | 100% | 100% | 100% | github-actions |
| NF | Netflix | 13171 | 26614 | movie 8857, series 4312, null 2 | 99% | 99% | 98% | 79% | 70% | 42% | github-actions |
| NP | Noor Play | 200 | 200 | null 200 | 100% | 0% | 100% | 100% | 82% | – | local |
| ORBIT | Orbit Now | 773 | 773 | series 398, movie 375 | 100% | 0% | 99% | 100% | 100% | 100% | github-actions |
| OSN | OSN+ | 2234 | 2234 | series 1136, movie 1098 | 100% | 0% | 100% | 100% | 100% | 100% | local |
| OULA | Aloula | 452 | 452 | series 402, movie 50 | 100% | 0% | 100% | 100% | 100% | 100% | github-actions |
| SHA | Shasha | 174 | 174 | series 174 | 100% | 100% | 52% | 100% | 100% | 99% | github-actions |
| SHAHID | Shahid | 4094 | 4109 | series 2734, movie 1360 | 100% | 0% | 97% | 100% | 43% | 100% | github-actions |
| STARZ | STARZPLAY | 2097 | 2097 | movie 1083, series 987, null 27 | 100% | 0% | 100% | 100% | 4% | 0% | github-actions |
| STC | STC TV | 5089 | 5091 | movie 4237, series 852 | 100% | 100% | 100% | 100% | 100% | 100% | github-actions |
| TOD | TOD | 1208 | 1258 | movie 789, series 415, null 4 | 100% | 0% | 100% | 100% | 100% | 100% | local |
| VIU | Viu | 306 | 306 | series 249, movie 57 | 100% | 0% | 100% | 100% | 100% | 100% | local |
| WCHT | Watch It | 680 | 680 | null 680 | 100% | 0% | 100% | 100% | 100% | – | local |
| YANGO | Yango Play | 2068 | 2068 | null 2068 | 100% | 0% | 100% | 100% | 100% | – | github-actions |

"seasons listed (series)" = share of series (and MRYA audio) titles that have a non-empty `seasons` list. Catalog ids include ids that turned out unavailable.

## 10. Stability and removed titles

- **Stable key:** `(platform, id)`. `id` is stable for a platform except VIU, where the id is the lowest episode product id of the series and can change (see VIU). Use `series_id` on VIU to follow a series.
- **AMZN:** one show can be reached by several Prime ids; only the first one is kept. If that id disappears from Prime, the show can reappear under another id. Match AMZN shows by title + artwork if you need to follow them.
- **WCHT:** subtitled versions (`... مترجم`) are separate ids from the original show.
- **Not stable:** `url` can change when a platform changes its slug; `fetched_at`/`updated` change when content changes; image URLs can change.
- **Removed titles:** the index lists exactly the title files present. A title that is no longer in `data/<CODE>/index.json` is no longer published. The scraper does not delete a saved file when a later fetch finds the title unavailable, so removal from the platform is not always reflected immediately; treat absence from the index as the removal signal, and compare with `state/<CODE>.json` for the reason an id has no data.
- **Additive changes:** new optional fields may appear. Readers should ignore unknown keys (the schemas allow them).

## 11. Platforms in detail

Each section lists the id format, the link format, quirks and how completely fields are filled (snapshot `1ba3e52f`). "Series with episode list" counts series (plus MRYA `audio`) titles whose `seasons` is non-empty. Episode percentages are over all episodes of the platform.

### AMZN — Amazon Prime Video

- **Saved titles:** 6959 (catalog ids: 14785). **Types:** movie 4838, series 2121.
- **Id format:** `^[0-9A-Z]{26}$` (example `0F5PIYIVMRFRAKPMMOQG9U53CG`).
- **Link format:** `https://www.primevideo.com/-/ar/detail/<id>`.
- **Source values:** `primevideo-page` (fetched from a Saudi IP) or `primevideo-page+justwatch-sa` (fetched by GitHub Actions, Saudi availability from JustWatch SA). **Last run:** 2026-12-15T13:52:37+00:00, runner `local`, queue left 10904.
- **State statuses:** ok 6959, unavailable 2362.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 69%, backdrop 100%, year 100%, genres 100%, cast 96%, crew 97%. `poster == backdrop`: 0%. No image at all: 3. One title uses a verified official TMDB poster (`state/external_posters.json`).
- **Series with episode list:** 2121 of 2121 (100%); 5995 seasons, 83037 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 100%, thumbnail 100%, url 0%, duration_sec 100%, air_date 100%.
- A series or movie can be reached through many Prime ids (season pages, episode pages, ASIN/GTI forms). Each show is stored once, under the first id that resolved to it: series are keyed by the id of their first season, movies by (title.ar, poster). Other ids are recorded as unavailable in state/AMZN.json and have no file.
- title.ar and description.ar hold the Arabic-storefront text, which is often in English (title.ar is Latin-script for most titles). title.en and description.en are always null.
- Series title is the parent show title with a trailing ' - الموسم N' removed.
- poster is the portrait packshot for movies; for series it is Prime Video's own 2:3 `poster2x3` art when published, or a portrait packshot when the original is portrait; otherwise null (never a 4:3/landscape crop). backdrop is the landscape heroshot.
- Episode air_date is Arabic date text, e.g. '4 سبتمبر 1997', not ISO.
- Saudi availability: a `primevideo-page` record was checked on the Prime page from a Saudi IP (titles marked 'هذا الفيديو غير متاح حاليًا' are unavailable, no file). On GitHub Actions Prime Video answers with US availability, so there the source runs in remote mode: Saudi availability comes from JustWatch's public API for country SA (package `prv`, flatrate + free, about 1,770 titles) and the Arabic text from the same public Prime page (`/-/ar/` sets the language). Those records have source `primevideo-page+justwatch-sa`.
- Remote mode never changes or removes `primevideo-page` records and does no discovery from US pages; a `primevideo-page+justwatch-sa` record becomes unavailable when JustWatch SA drops it. Rent/buy-only titles and titles JustWatch does not list are found only by a run from a Saudi IP. Episode lists of justwatch-sa series are the ones the US page shows.
- JustWatch gives the GTI `amzn1.dv.gti.<uuid>`; the record id is base36(1<<128 | uuid), zero-padded to 26 characters (the id form of Prime Video /detail/ links).
- Catalog is still being backfilled (large queue); the count grows with every run.

### APTV — Apple TV

- **Saved titles:** 6043 (catalog ids: 153444). **Types:** series 5930, movie 113.
- **Id format:** `^(show|movie)-umc\.cmc\.[0-9a-z]+$` (example `show-umc.cmc.103uvcrrghttyn93pwq9ctqnd`).
- **Link format:** `https://tv.apple.com/sa/show/<slug>/<umc id>`; `https://tv.apple.com/sa/movie/<slug>/<umc id>`.
- **Source value:** `apple-uts`. **Last run:** 2026-12-15T13:07:57+00:00, runner `github-actions`, queue left 129.
- **State statuses:** ok 6043, unavailable 147272.
- **Filled:** title.ar 100%, title.en 0%, description.ar 98%, description.en 0%, poster 99%, backdrop 99%, year 71%, genres 96%, cast 57%, crew 61%. `poster == backdrop`: 0%. No image at all: 53. 23 titles use verified official TMDB posters.
- **Series with episode list:** 5925 of 5930 (100%); 9581 seasons, 147209 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 100%, thumbnail 100%, url 100%, duration_sec 100%, air_date 0%.
- id = 'show-' or 'movie-' + the Apple umc.cmc id; the URL ends with the umc.cmc id.
- Covers the Apple catalog; IT (iTunes) is not scraped separately.
- Most of the listed catalog is marked unavailable (titles not offered on the Saudi storefront), so saved titles are far fewer than catalog entries.
- poster is Apple's own 2:3 poster art `posterArt` (`CA.TVA23C01`, 600x900) from UTS v102, or `contentImageTall` tall art (`nr`), or a square portrait (`sr`); null when Apple publishes no genuine portrait art (75 titles; 23 of them filled with verified official TMDB posters). backdrop 1920x1080.
- Catalog is still being backfilled.

### ARBY — Alarabyplus

- **Saved titles:** 246 (catalog ids: 271). **Types:** series 173, movie 73.
- **Id format:** `^(shows|movies)-[0-9a-f]{24}$` (example `shows-0816c2c34101fe0ecc87ec9e`).
- **Link format:** `https://www.alarabyplus.com/ar/shows/<slug>`; `https://www.alarabyplus.com/ar/movies/<slug>`.
- **Source value:** `alarabyplus-api`. **Last run:** 2026-12-15T05:30:35+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 246, unavailable 25.
- **Filled:** title.ar 100%, title.en 70%, description.ar 100%, description.en 0%, poster 100%, backdrop 100%, year 100%, genres 100%, cast 37%, crew 57%. `poster == backdrop`: 0%. No image at all: 0.
- poster is verified to be a genuine portrait artwork; every title has a poster (خريف عمر poster restored).
- **Optional fields filled:** content_rating 80% (present on 246), duration_sec 30% (present on 73), tags 70% (present on 246).
- **Series with episode list:** 173 of 173 (100%); 230 seasons, 5256 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 92%, thumbnail 100%, url 100%, duration_sec 100%, air_date 0%.
- The URL uses a slug, not the id; always use the stored url.
- Optional fields: content_rating, tags, and duration_sec (movies).

### DP — Dubai Plus

- **Saved titles:** 498 (catalog ids: 716). **Types:** series 493, movie 5.
- **Id format:** `^(series|movie)-\d+$` (example `series-691618344307`).
- **Link format:** `https://www.dubaiplus.net/web/ar-AE/s/series/<numeric id>_<slug>`; `https://www.dubaiplus.net/web/ar-AE/m/movie/<numeric id>_<slug>`.
- **Source value:** `dubaiplus-public-api`. **Last run:** 2026-12-15T05:38:18+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 498, unavailable 218.
- **Filled:** title.ar 100%, title.en 100%, description.ar 95%, description.en 0%, poster 97%, backdrop 100%, year 90%, genres 95%, cast 53%, crew 0%. `poster == backdrop`: 0%. No image at all: 0.
- poster is a genuine portrait artwork only; 16 titles with generic/logo/landscape assets keep poster null.
- **Optional fields filled:** content_rating 95% (present on 498), duration_sec 1% (present on 5).
- **Series with episode list:** 492 of 493 (100%); 615 seasons, 15370 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 30%, thumbnail 100%, url 0%, duration_sec 99%, air_date 0%.
- Seasons carry description and episodes_count.
- Optional fields: content_rating, duration_sec (movies).

### DSNP — Disney+

- **Saved titles:** 3057 (catalog ids: 3064). **Types:** movie 2016, series 1041.
- **Id format:** `^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$` (example `bb33d0c2-b077-4bc0-a549-d2ca27d4afa8`).
- **Link format:** `https://www.disneyplus.com/ar-sa/browse/entity-<id>`.
- **Source value:** `disneyplus-page`. **Last run:** 2026-12-15T09:30:13+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 3057, unavailable 7.
- **Filled:** title.ar 100%, title.en 100%, description.ar 100%, description.en 0%, poster 99%, backdrop 100%, year 100%, genres 100%, cast 85%, crew 73%. `poster == backdrop`: 0%. No image at all: 0.
- **Optional fields filled:** content_rating 100% (present on 3057).
- **Series with episode list:** 1038 of 1041 (100%); 1845 seasons, 24775 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 100%, thumbnail 100%, url 0%, duration_sec 0%, air_date 0%.
- title.ar is the ar-sa page title; title.en is the en-sa page title (often identical to title.ar when Disney keeps the Latin title).
- Optional field: content_rating (always filled).
- Episodes have no url, duration or air_date.
- poster is the portrait artwork (ripcut image id from twitter:image); when the page publishes no poster id, it checks the en-us page for a genuine portrait image (one title found) and otherwise keeps poster null (32 titles). backdrop is the landscape image.

### HP — Hilal Play

- **Saved titles:** 165 (catalog ids: 165). **Types:** series 130, movie 35.
- **Id format:** `^[a-z0-9-]+$` (example `a-bunch-of-lives`).
- **Link format:** `https://hilalplay.com/ar/detail/<id>`.
- **Source value:** `hilalplay-public-api`. **Last run:** 2026-12-15T05:33:24+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 165.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 100%, backdrop 100%, year 100%, genres 100%, cast 69%, crew 88%. `poster == backdrop`: 0%. No image at all: 0.
- poster is the platform verticalPoster/mobileVerticalThumbnailUrl (565x810 portrait artwork) for every title.
- **Optional fields filled:** duration_sec 21% (present on 35).
- **Series with episode list:** 128 of 130 (98%); 209 seasons, 7436 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 100%, thumbnail 100%, url 100%, duration_sec 100%, air_date 0%.
- id is a slug.
- Season id is an integer (other platforms use strings).
- Optional field: duration_sec (movies).

### IT — iTunes

Not scraped: iTunes Search API returns no TV seasons for the Saudi store (country=sa); Apple catalog is covered by APTV. No `data/IT/` folder.

### MRYA — Maraya

- **Saved titles:** 1534 (catalog ids: 1537). **Types:** series 1096, movie 302, audio 136.
- **Id format:** `^\d+$` (example `104`).
- **Link format:** `https://maraya.sba.net.ae/ar/title/<id>`.
- **Source value:** `faulio-public-api`. **Last run:** 2026-12-15T06:00:23+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 1534, unavailable 3.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 97%, backdrop 100%, year 100%, genres 99%, cast 13%, crew 46%. `poster == backdrop`: 0%. No image at all: 1.
- **Optional fields filled:** channels 85% (present on 1534).
- **Series with episode list:** 1232 of 1232 (100%); 2244 seasons, 53450 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 39%, thumbnail 100%, url 100%, duration_sec 100%, air_date 0%.
- type can be 'audio' (radio programs) besides movie and series.
- Optional field: channels.
- Seasons carry episodes_count.
- Long daily shows are capped at 300 episodes per season by the scraper.
- poster is the portrait artwork when the API publishes one distinct from the landscape image (or on a season cover in v1.1); otherwise null (never the landscape image). backdrop is the landscape image. Platform data errors are corrected: id 1507 poster is null (wrong-work art) and id 4905 backdrop is null (wrong-work art); id 557 uses its real landscape slot for backdrop.
- Marked geo-blocked in the workflow (needs SA_PROXY on Actions).
- Ids are numeric strings of 1-4 digits; MRYA and OULA ids are independent namespaces.

### NF — Netflix

- **Saved titles:** 12471 (catalog ids: 26676). **Types:** movie 8820, series 3651.
- **Id format:** `^\d+$` (example `81676358`).
- **Link format:** `https://www.netflix.com/sa/title/<id>`.
- **Source value:** `netflix-web+graphql`. **Last run:** 2026-12-15T13:39:20+00:00, runner `local`, queue left 0.
- **State statuses:** error 1, ok 12445, unavailable 14168.
- **Filled:** title.ar 100%, title.en 100%, description.ar 99%, description.en 99%, poster 94%, backdrop 89%, year 48%, genres 100%, cast 91%, crew 0%. `poster == backdrop`: 0%. No image at all: 1376. 2,030 titles use verified official TMDB posters (1,134 never-had + 896 landscape-only); 113 titles use JustWatch posters matched by exact Netflix title URL.
- **Series with episode list:** 3196 of 3645 (88%); 5501 seasons, 54840 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 93%, thumbnail 100%, url 100%, duration_sec 100%, air_date 100%.
- poster is a genuine portrait boxshot when known (state/NF.boxshots.json, harvested from genre/similar rows and the title-page GraphQL `Boxshot600` query; GRAY_BOX placeholders and wrong-videoId answers are rejected); otherwise null (never the landscape image); 2,030 titles use verified official TMDB posters (including 896 landscape-only titles), and 113 use JustWatch posters matched by exact netflix.com/title/<id> offer URL from `state/external_posters.json`. backdrop is the landscape image. Many titles have no image at all (poster and backdrop null).
- Only part of the series have a season/episode list.
- Episode url is https://www.netflix.com/watch/<episode id>; air_date is YYYY-MM-DD.
- About half of the catalog is marked unavailable (not offered in Saudi Arabia).
- Marked geo-blocked in the workflow.

### NP — Noor Play

- **Saved titles:** 200 (catalog ids: 200). **Types:** series 167, movie 33.
- **Id format:** `^\d+$` (example `238440`).
- **Link format:** `https://noorplay.com/ar/show/<id>/<slug>`.
- **Source value:** `page-jsonld/og`. **Last run:** 2026-12-15T13:18:57+00:00, runner `local`, queue left 0.
- **State statuses:** ok 200.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 87%, backdrop 100%, year 0%, genres 0%, cast 0%, crew 0%. `poster == backdrop`: 0%. No image at all: 0.
- **Series with episode list:** 167 of 167 (100%); 204 seasons, 4666 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 57%, thumbnail 100%, url 100%, duration_sec 100%, air_date 0%.
- type: `series` when the page lists episodes, otherwise `movie`.
- title.ar is the show name from the page heading (`<h1>`, without the suffix ' - جميع المواسم').
- Seasons come from the page's season list (promo/trailer seasons skipped); all episodes of each season are read through the page's own "load more" endpoint. Season `id` is Noor Play's season id and `title` its label (e.g. 'الموسم 1'). Episodes have id, title ('حلقة N'), synopsis when given, thumbnail, url (`https://noorplay.com/ar/video/<id>/<slug>`) and duration.
- poster is the portrait show card found on harvested listing pages and /ar/blocks rows; otherwise null when Noor Play publishes no genuine portrait card (26 titles). backdrop is the landscape image.
- year, genres, cast and crew are never filled.

### ORBIT — Orbit Now

- **Saved titles:** 773 (catalog ids: 773). **Types:** series 398, movie 375.
- **Id format:** `^vod-[A-Za-z0-9_-]+$` (example `vod-MLuExn3205uRb7sHgAJhM`).
- **Link format:** `movies: https://watch.orbit-now.com/watch/<contentId>/VOD`; `series: https://watch.orbit-now.com/home?contentId=<series contentId>&contentType=VOD`.
- **Source value:** `orbitnow-guest-api`. **Last run:** 2026-12-15T05:33:54+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 773.
- **Filled:** title.ar 100%, title.en 0%, description.ar 99%, description.en 0%, poster 100%, backdrop 100%, year 100%, genres 100%, cast 18%, crew 42%. `poster == backdrop`: 0%. No image at all: 0.
- **Optional fields filled:** duration_sec 49% (present on 375).
- **Series with episode list:** 398 of 398 (100%); 506 seasons, 10352 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 100%, thumbnail 100%, url 0%, duration_sec 100%, air_date 0%.
- Movie links are playback links (the player route). A guest opening one is redirected to the home page; playback needs a subscription. This is intentional, per the owner.
- Series links use the series' own contentId from the API details and open the series details.
- id == contentId.
- Optional field: duration_sec (movies).
- Marked geo-blocked in the workflow.

### OSN — OSN+

- **Saved titles:** 2234 (catalog ids: 2234). **Types:** series 1136, movie 1098.
- **Id format:** `^(\d+|series-\d+)$` (example `series-77762`).
- **Link format:** `movies: https://osnplus.com/ar-sa/movie/<slug>-<id>`; `series: https://osnplus.com/ar-sa/series/<slug>-<numeric series id>`.
- **Source value:** `osn-series-page`, `osn-video-sitemap`. **Last run:** 2026-12-15T08:48:41+00:00, runner `local`, queue left 0.
- **State statuses:** ok 2234.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 100%, backdrop 100%, year 51%, genres 51%, cast 46%, crew 32%. `poster == backdrop`: 0%. No image at all: 4.
- **Optional fields filled:** content_rating 51% (present on 1136), duration_sec 49% (present on 1098), release_date 49% (present on 1098), tags 49% (present on 1098).
- **Series with episode list:** 1136 of 1136 (100%); 2338 seasons, 26644 episodes.
- **Episodes filled:** number 98%, id 100%, title 100%, description 82%, thumbnail 82%, url 100%, duration_sec 47%, air_date 80%.
- Movie ids are numeric strings; series ids are 'series-<number>' and the file is series-<number>.json.
- Movies come from the video sitemap (source osn-video-sitemap); series from series pages (source osn-series-page).
- poster is portrait artwork harvested from other title pages or derived from the landscape artwork CDN naming scheme (jpg/jpeg/png, hash-named and SR/SN artwork codes); null when OSN publishes no portrait artwork (1 title; the other 4 use verified official TMDB posters). backdrop is the landscape image.
- Optional fields: content_rating (series); duration_sec, release_date, tags (movies).
- Episode air_date is YYYY-MM-DD or a year only (YYYY).
- OSN's edge answers plain `requests` calls with HTTP 403 regardless of headers; the scraper uses `curl_cffi` with a browser TLS/HTTP2 fingerprint (see `requirements.txt`).
- Every season's episode links are read from the resolved React flight rows, including links de-duplicated into `$Lxx` rows; the season opened on the series page is read from its full episode cards.
- Geo-blocked from GitHub Actions: data is seeded from a machine with a Saudi IP and can lag behind the platform.

### OULA — Aloula

- **Saved titles:** 452 (catalog ids: 452). **Types:** series 402, movie 50.
- **Id format:** `^\d+$` (example `12`).
- **Link format:** `https://aloula.sba.sa/ar/title/<id>`.
- **Source value:** `faulio-public-api`. **Last run:** 2026-12-15T05:39:08+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 452.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 89%, backdrop 100%, year 100%, genres 99%, cast 1%, crew 0%. `poster == backdrop`: 0%. No image at all: 0.
- **Optional fields filled:** channels 100% (present on 452).
- **Series with episode list:** 402 of 402 (100%); 687 seasons, 22048 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 50%, thumbnail 100%, url 100%, duration_sec 100%, air_date 0%.
- Same platform software as MRYA.
- Optional field: channels.
- Seasons carry episodes_count.
- poster is the portrait artwork when the API publishes one distinct from the landscape image; otherwise null (never the landscape image). backdrop is the landscape image.
- Long daily shows are capped at 300 episodes per season.
- Marked geo-blocked in the workflow.

### SHA — Shasha

- **Saved titles:** 174 (catalog ids: 174). **Types:** series 174.
- **Id format:** `^\d+$` (example `112240811197729`).
- **Link format:** `https://shasha.com/?id=s<id>`.
- **Source value:** `shasha-api`. **Last run:** 2026-12-15T05:30:55+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 174.
- **Filled:** title.ar 100%, title.en 100%, description.ar 52%, description.en 52%, poster 100%, backdrop 100%, year 100%, genres 100%, cast 27%, crew 36%. `poster == backdrop`: 0%. No image at all: 0.
- poster comes only from the portrait fields; landscape fields are never used as poster.
- **Optional fields filled:** content_rating 59% (present on 174).
- **Series with episode list:** 173 of 174 (99%); 174 seasons, 3226 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 17%, thumbnail 100%, url 0%, duration_sec 100%, air_date 0%.
- Only series. The 's' prefix in the link is not part of the id.
- Arabic and English titles and descriptions.
- Optional field: content_rating.

### SHAHID — Shahid

- **Saved titles:** 4094 (catalog ids: 4109). **Types:** series 2734, movie 1360.
- **Id format:** `^(show|movie)-\d+$` (example `show-1000112`).
- **Link format:** `series: https://shahid.mbc.net/ar/series/<slug>/series-<n> or https://shahid.mbc.net/ar/shows/<slug>/show-<n>`; `movies: https://shahid.mbc.net/ar/player/movies/<slug>/id-<n>`.
- **Source value:** `shahid-api`. **Last run:** 2026-12-15T06:48:14+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 4094, unavailable 15.
- **Filled:** title.ar 100%, title.en 0%, description.ar 97%, description.en 0%, poster 100%, backdrop 43%, year 92%, genres 100%, cast 58%, crew 73%. `poster == backdrop`: 0%. No image at all: 0.
- poster is checked to be a genuine portrait image (actual dimensions); 4 landscape candidates replaced and 31 background/title-pattern fields replaced by the real `posterImage`; 1 title keeps poster null.
- **Series with episode list:** 2734 of 2734 (100%); 3719 seasons, 111829 episodes.
- **Episodes filled:** number 100%, id 100%, title 26%, description 0%, thumbnail 100%, url 100%, duration_sec 100%, air_date 100%.
- Episode title and description are often null or blank. An episode description that only repeated the episode title is stored as null.
- Ids that the API answers with HTTP 400 ('content could not be shown' for SA) are recorded as `unavailable` in state and not retried every run.
- backdrop is missing for most titles.
- Episode air_date is YYYY-MM-DD.

### STARZ — STARZPLAY

- **Saved titles:** 2070 (catalog ids: 2097). **Types:** movie 1083, series 987.
- **Id format:** `^\d+$` (example `129170472357`).
- **Link format:** `https://starzplay.com/ar/series/<slug>/<id>`; `https://starzplay.com/ar/movies/<slug>/<id>`; some URLs add a channel segment, e.g. `https://starzplay.com/ar/admn/movies/<slug>/<id>` or `https://starzplay.com/ar/jiohotstar/series/<slug>/<id>`.
- **Source value:** `page-jsonld/og`. **Last run:** 2026-12-15T13:50:15+00:00, runner `local`, queue left 0.
- **State statuses:** excluded 27, ok 2069, unavailable 1.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 92%, backdrop 100%, year 52%, genres 97%, cast 44%, crew 44%. `poster == backdrop`: 0%. No image at all: 2.
- **Series with episode list:** 987 of 987 (100%); 1395 seasons, 34582 episodes.
- **Episodes filled:** number 100%, id 100%, title 96%, description 100%, thumbnail 100%, url 0%, duration_sec 100%, air_date 0%.
- Seasons and episodes come from STARZPLAY's public catalog API (the one its website calls, `static-api.aws.playco.com`). Episode title is null when the catalog only repeats the show name; description is the episode synopsis; thumbnail is the landscape still; duration in seconds. Season `id` is null.
- poster is the portrait artwork `<asset>-portrait-poster-v2.jpg` (https); backdrop is the landscape hero image `<asset>-hero-main-v2-<lang>.jpg`. News clips, channel logos, placeholder cards and test assets keep poster null (172 ids; `STARZ_BAD_POSTER_IDS` in `sources/generic.py`). One title uses a verified official TMDB poster.
- Generic pages listed in the sitemap (site default share image plus a generic title such as 'شاهد افضل واحدث الأفلام اونلاين | STARZPLAY', ADMN 'news-NN' clips, 'coming soon' placeholders) are not saved; they are `excluded` in state.
- Geo-blocked from GitHub Actions: seeded from a machine with a Saudi IP; can lag.

### STC — STC TV

- **Saved titles:** 5089 (catalog ids: 5091). **Types:** movie 4237, series 852.
- **Id format:** `^(movie|series)-\d+$` (example `movie-106833448347`).
- **Link format:** `https://feed.entertainment.tv.theplatform.eu/f/BgsWgC/p-gm-all-vods?form=cjson&count=true&byId=<numeric id>` (public JSON catalog entry).
- **Source value:** `stctv-mpx-feed`. **Last run:** 2026-12-15T05:59:26+00:00, runner `github-actions`, queue left 0.
- **State statuses:** ok 5089, unavailable 2.
- **Filled:** title.ar 100%, title.en 100%, description.ar 100%, description.en 100%, poster 100%, backdrop 100%, year 100%, genres 100%, cast 0%, crew 0%. `poster == backdrop`: 0%. No image at all: 0.
- poster rejects non-portrait thumbnails; 10 titles keep poster null (1 landscape, 8 wrong/duplicate-episode, 1 had no poster). Four previously-nulled genuine portrait posters (incl. حقيقة كسل الشعب السوداني) restored.
- **Optional fields filled:** duration_sec 83% (present on 4237), guid 100% (present on 5089).
- **Series with episode list:** 850 of 852 (100%); 1282 seasons, 16800 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 100%, thumbnail 100%, url 0%, duration_sec 100%, air_date 0%.
- url opens the title's details pop-up on the web app for a signed-out guest: `https://web.stctv.com/ar?<movie|series>=<base64 ProgramAvailability URI>&guid=<base64 guid>&guestExplore=1`. `guestExplore=1` is the web app's own guest-browse switch (what its Explore button sets); without it a fresh load goes to the login page, and `/` with a query string returns an empty file. The public JSON feed entry is `https://feed.entertainment.tv.theplatform.eu/f/BgsWgC/p-gm-all-vods?form=cjson&byId=<numeric id>`. Episode url is null (play links need a subscription).
- Optional fields: guid (always), duration_sec (movies, may be a float).
- Season id and title are always null.
- Arabic and English titles and descriptions.

### TOD — TOD

- **Saved titles:** 1204 (catalog ids: 1258). **Types:** movie 744, series 460.
- **Id format:** `^\d+$` (example `101450`).
- **Link format:** `https://www.tod.tv/ar/series/<category>/<slug>-<id>`; `https://www.tod.tv/ar/movies/<category>/<slug>-<id>`.
- **Source value:** `page-jsonld/og`. **Last run:** 2026-12-15T13:23:11+00:00, runner `local`, queue left 0.
- **State statuses:** excluded 54, ok 1199, unavailable 5.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 100%, backdrop 100%, year 0%, genres 100%, cast 12%, crew 58%. `poster == backdrop`: 0%. No image at all: 0.
- **Series with episode list:** 459 of 460 (100%); 459 seasons, 4138 episodes.
- **Episodes filled:** number 100%, id 0%, title 100%, description 100%, thumbnail 0%, url 100%, duration_sec 0%, air_date 0%.
- year is never filled.
- Seasons carry episodes_count; season id/title and episode id/thumbnail/duration are null.
- poster is the portrait rendition (400x600) from the page's embedded content object; backdrop is the real 16:9 wallpaper/landscape rendition. Sports posters are kept (all 1,204 titles have a poster).
- Geo-blocked from GitHub Actions: seeded from a machine with a Saudi IP; can lag.
- `/subcategory/` pages (promo banners and category listings) and removed titles whose page says 'تعذَّر إيجاد الصفحة' are not saved (`excluded` / unavailable in state).
- title.ar is often a Latin name: TOD's Arabic page itself (title, og:title, page data) gives only the Latin title for many titles (e.g. 'Alimny Hubak'), so there is no Arabic name to take.

### VIU — Viu

- **Saved titles:** 314 (catalog ids: 306). **Types:** series 257, movie 57.
- **Id format:** `^\d+$` (example `1116589`).
- **Link format:** `https://www.viu.com/ott/sa/ar/vod/<id>/<slug>`.
- **Source value:** `viu-page`. **Last run:** 2026-12-15T13:24:16+00:00, runner `local`, queue left 0.
- **State statuses:** ok 306.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 97%, backdrop 100%, year 100%, genres 54%, cast 99%, crew 74%. `poster == backdrop`: 0%. No image at all: 0.
- **Optional fields filled:** series_id 100% (present on 306).
- **Series with episode list:** 249 of 249 (100%); 306 seasons, 6305 episodes.
- **Episodes filled:** number 100%, id 100%, title 100%, description 33%, thumbnail 89%, url 100%, duration_sec 100%, air_date 0%.
- Episodes of a series are grouped by slug; the record id is the lowest episode product id in the group, so the id of a series can change if an episode with a lower id appears.
- series_id holds Viu's series id.
- Every title (movies too) has one season (number 1). The full episode list comes from Viu's own web gateway (`/vod/product-list` by series_id, anonymous guest token, no account): number, id, title (Viu's episode title, usually '<show> - الحلقة N'), description (only when it differs from the show synopsis), thumbnail, duration_sec and url. Trailers are skipped. If the list cannot be loaded, the old fallback applies: episodes from the sitemap, only the last one with details (extra key 'duration').
- poster is cover_portrait_image_url; null when Viu publishes no portrait cover (9 titles). backdrop is the landscape image.
- Geo-blocked from GitHub Actions: seeded from a machine with a Saudi IP; can lag.

### WCHT — Watch It

- **Saved titles:** 680 (catalog ids: 680). **Types:** series 680.
- **Id format:** `^series-\d+$` (example `series-1184`).
- **Link format:** `https://www.watchit.com/watch/ar/series/<slug>/<id>`.
- **Source value:** `page-jsonld/og`. **Last run:** 2026-12-15T13:18:32+00:00, runner `local`, queue left 0.
- **State statuses:** ok 680.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 100%, backdrop 100%, year 0%, genres 0%, cast 0%, crew 0%. `poster == backdrop`: 0%. No image at all: 0.
- type comes from the id prefix (`series-` → series, `movie-` → movie, `show-` → series); the sitemaps currently list only series.
- seasons are always empty: Watch It's episode API (`api.watchit.com`) answers 401 without app-signed headers and returns AES-encrypted bodies, so episodes are not read. year, genres, cast, crew are never filled.
- Geo-blocked from GitHub Actions: seeded from a machine with a Saudi IP; can lag.
- The same show can appear as two ids: the original and a subtitled version whose title ends with 'مترجم' (e.g. series-1184 'زوجين شابين' and series-1185 'زوجين شابين - مترجم'). They are separate records.
- poster is the 3:4 mobile rendition with the platform logo composited onto it for all 1,892 titles (local derived WebP under site/derived/WCHT, mapped in state/external_posters.json). Only series-1234 (completely black placeholder) keeps poster null. backdrop is the landscape image.

### WK — Wide Khaliji

Not scraped: No web service: widekhaliji.com has no DNS record (dig returns nothing) and wide.sa is an unrelated agency; Wide exists only as the Android app 'واجد Wide' (com.ims.widekhaliji). No `data/WK/` folder.

### YANGO — Yango Play

- **Saved titles:** 2068 (catalog ids: 2068). **Types:** movie 1264, series 804.
- **Id format:** `^[0-9a-f]{32}$` (example `002d1ffb3b7d480ca21f72d1d98592b7`).
- **Link format:** `https://play.yango.com/ar/movies/film/<id>`.
- **Source value:** `page-jsonld/og`. **Last run:** 2026-12-15T13:41:39+00:00, runner `local`, queue left 0.
- **State statuses:** ok 2068.
- **Filled:** title.ar 100%, title.en 0%, description.ar 100%, description.en 0%, poster 100%, backdrop 100%, year 99%, genres 0%, cast 0%, crew 0%. `poster == backdrop`: 0%. No image at all: 0.
- **Series with episode list:** 477 of 804 (59%); 790 seasons, 17463 episodes.
- **Episodes filled:** number 100%, id 100%, title 63%, description 66%, thumbnail 100%, url 0%, duration_sec 100%, air_date 42%.
- Every title uses the path `/movies/film/`; type comes from the page data (`__typename` Film → movie, TvSeries/MiniSeries → series).
- Series: seasons_count from the page; seasons and episodes from Yango's own anonymous GraphQL queries (SeasonsMetadata, SeasonWithEpisodes). Episode title/synopsis are often null (Yango has none for many local series); thumbnail is `https://ott-avatars.akamaized.net/.../640x360`; air_date is the planned availability date. Series that Yango lists without episodes keep `seasons` empty.
- genres, cast, crew never filled. Posters are https (protocol-relative `//` URLs are prefixed).
- poster is the vertical poster (600x900) when published; for 10 titles Yango publishes no separate vertical poster but its 2016x1134 canvas has the 4:5 portrait poster at x=105..973, cropped into site/derived/YANGO/<id>.webp. backdrop is the title's own horizontal cover (816x459) or landscape image.

