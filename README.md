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

