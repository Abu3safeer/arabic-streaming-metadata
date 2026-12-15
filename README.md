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

Percentages are the share of saved titles (or of episodes, where marked) where the field has a non-empty value. Snapshot: commit `1ba3e52f`, 2026-12-15 11:29 UTC.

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

