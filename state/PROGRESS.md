# Progress (shared; each executor edits only its own section)

## DSNP
Root cause: catalog (1156) came from a partial listing on 2026-12-14 (old list_titles silently skipped failed child sitemaps), cached 3 days by run.py. Full sitemap scan = 3064 ar-sa entities. Medalist = entity bb33d0c2-b077-4bc0-a549-d2ca27d4afa8 (ar-sa title "البطلة", 2 seasons 13+9 eps); the Eng Dub entity da70811f... is US-only (not in SA).
Done:
- 64061eac full sitemap streaming discovery + LIST_VERSION forced relist (run.py)
- b3021201 title.en from en-sa page, SCHEMA 3
Current step: waiting for chained run 49494938084 (started 08:11 UTC) to finish its chain step, then dispatch DSNP run.
Next steps:
1. When run 49494938084 completes: read its chain log line "platforms with queue left: X (chain=N)".
2. gh workflow run scrape.yml -f platforms="DSNP,X" -f chain=N+1 (replaces the pending chain run; keeps chain alive). If X empty: platforms=DSNP chain=1.
3. Repeat until state/DSNP.json catalog ~3064 and status/DSNP.json remaining 0 (DSNP in "left" list keeps chain going).
4. Verify data/DSNP/bb33d0c2-b077-4bc0-a549-d2ca27d4afa8.json exists, and on site https://abu3safeer.github.io/arabic-streaming-metadata/ (search Medalist).
