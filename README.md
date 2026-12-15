# Arabic streaming metadata — data guide for programs and bots

This file is the contract for reading this repository. It describes every file, every field and every platform, so a program never has to guess. Machine-readable companions are in [`schema/`](schema/): [`title.schema.json`](schema/title.schema.json), [`index.schema.json`](schema/index.schema.json) and [`platforms.json`](schema/platforms.json).

## 1. What this repository is

Metadata of movies and series offered by streaming platforms available in Saudi Arabia, collected automatically from each platform's public pages, sitemaps and guest APIs. Arabic first. Images are stored as URLs, never as files. GitHub Actions refreshes the data (`.github/workflows/scrape.yml`).

Titles saved: **50534** across 20 platforms (snapshot of commit `1ba3e52f`, 2026-12-15 11:29 UTC). Counts change with every run; read `data/<CODE>/index.json` → `count` for the current number.

## 2. Where to fetch files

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
- Each run scrapes platforms in parallel, then a commit job merges results, runs the Amazon dedupe and the Netflix/OSN poster pass, rebuilds the site and pushes one commit `data: update <date> <time> UTC`.
- A platform run has a time budget of about 47 minutes. If titles are still queued (`status/<CODE>.json` → `remaining` > 0 and something was fetched), the workflow starts the next run itself, up to 10 chained runs. Large catalogs (AMZN, APTV) are still being backfilled, so their title counts grow.
- Inside a platform, new titles are fetched first, then titles whose sitemap date changed, then titles fetched with an older parser version, then titles not refreshed for 14 days. The catalog list itself is re-listed about every 3 days.
- A title file is rewritten only when its content changed; `fetched_at` is the time of that last change.
- Some platforms are geo-blocked from GitHub's US runners (workflow flag `geo: true`: NF, STARZ, WCHT, VIU, TOD, AMZN, ORBIT, MRYA, OULA, DP, OSN). If a run fetches nothing, its output is discarded and the previous data stays. `status/<CODE>.json` → `runner` says whether the last run was `github-actions` or `local` (seeded from a machine with a Saudi IP).


## 5. Title files: `data/<CODE>/<file>.json`

Every title file has the same 17 base keys, on every platform. Platform-specific optional keys are listed after the table. A value the platform does not provide is `null` (or `[]` for lists). Schema: [`schema/title.schema.json`](schema/title.schema.json).

### 5.1 Base fields

| Field | Type | Null? | Missing? | Meaning |
|---|---|---|---|---|
| `platform` | string | no | never | Platform code, equal to the folder name. |
| `id` | string | no | never | Platform title id. Always a string, even if numeric. Unique within the platform. Stable key: (`platform`, `id`). |
| `url` | string | no | never | Link to the title on the platform. Format differs per platform (section 8). For STC it is the public catalog feed entry (JSON), not a viewer page. |
| `type` | string or null | yes | never | `movie`, `series`, `audio` (MRYA radio programs only), or `null` when the platform page does not say (all NP, WCHT and YANGO titles; a few NF, STARZ, TOD titles). |
| `title` | object `{ar, en}` | — | never | Title. `ar` and `en` are string or null. `ar` is the text of the Arabic storefront and is sometimes still Latin script (most AMZN titles, many APTV/NF/SHAHID/TOD titles). `en` is filled only on ARBY (series), DP, DSNP, NF, SHA, STC. |
| `description` | object `{ar, en}` | — | never | Synopsis, same language rules. `en` is filled only on NF, SHA, STC. |
| `poster` | string or null | yes | never | Portrait artwork URL. If the platform publishes no portrait for the title, it holds the landscape image (see 5.4). |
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
| `id` | string, integer or null | yes | Platform season id. Integer on HP; always null on STC and TOD. |
| `title` | string or null | yes | Season title. |
| `description` | string or null | yes | Optional, DP only. |
| `episodes_count` | integer | no | Optional, DP, MRYA, OULA, TOD. |
| `episodes` | array of episode objects | no | Can be `[]`. |

Episode object (all 8 keys always present):

| Field | Type | Null? | Meaning |
|---|---|---|---|
| `number` | integer, string or null | yes | Episode number. String on the one VIU episode per title that carries details. |
| `id` | string or null | yes | Platform episode id. Always null on TOD. |
| `title` | string or null | yes | Episode title. Can be a blank string (`" "`) on SHAHID. |
| `description` | string or null | yes | Episode synopsis. Can be blank. |
| `thumbnail` | string or null | yes | Episode image URL. |
| `url` | string or null | yes | Episode link where the platform exposes one. |
| `duration_sec` | number or null | yes | Seconds (float on STC). |
| `air_date` | string or null | yes | `YYYY-MM-DD` on NF and SHAHID; Arabic date text such as `4 سبتمبر 1997` on AMZN; `YYYY-MM-DD` or year only `YYYY` on OSN; null on other platforms. |
| `duration` | string | — | Optional extra key, VIU only: seconds as a string. |

Movies: `seasons` is `[]` and `seasons_count`/`episodes_count` are null, except VIU, where every title (movies too) has one season. MRYA `audio` titles have seasons like series.

Series without episode lists: STARZ series have `seasons_count`/`episodes_count` but `seasons` is always `[]`. On NF only part of the series have episodes (see section 8). NP, WCHT and YANGO never have seasons.

### 5.4 Posters: `poster` vs `backdrop`

- `poster` = portrait image, `backdrop` = landscape image.
- If no portrait is available for a title, the landscape image is stored in `poster`. Then `poster == backdrop` (NF, OSN, and some MRYA, OULA, DP, VIU titles), or `backdrop` is null (most STARZ titles).
- Rule for consumers: treat `poster` as portrait unless `poster == backdrop`, or unless the platform section says its posters are landscape (STARZ). Use `backdrop` when you need a landscape image; if `backdrop` is null, fall back to `poster`.
- Either field can be null; a few titles have no image at all (mostly NF).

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

