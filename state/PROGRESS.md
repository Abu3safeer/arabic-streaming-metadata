# Progress

## Gaps (OSN/ORBIT/WCHT/NP)
Updated 2026-12-15 ~11:55 Riyadh.

### Done (pushed)
- SHA links: 6d059146 used /videoDetails/s<id>, which the browser shows as "page not found" (app has no such route; any unknown path redirects to notFound). Correct link is the one the app itself pushes: https://shasha.com/?id=s<id> (details open over home page). Fixed in data + scraper (see commit below).
- WCHT portraits (1284x1716 phone <source> in title page; 680/680) + NP portraits (165/200 from show cards): 8f0a41c0
- ORBIT links -> home?contentId=<id>&contentType=VOD (web app share link): 2da557dc
- NF IncompleteRead retry: 14566bef
- OSN series: sources/osn.py + data (1136 series, 26,644 episodes, 20,245 with descriptions, 1,027 portrait posters; 1098 movies): 22c122de. Site builds (41,695 titles).

### Current step
- Browser check done: ORBIT home?contentId=..&contentType=VOD opens the title details dialog (screenshot "Kings of Sects") -> OK. Shasha /videoDetails/s<id> -> not found; replaced by /?id=s<id>.

### Browser verification (2026-12-15 ~11:56 Riyadh)
- ORBIT: /vod/<id> = not-found page; home?contentId=..&contentType=VOD opens the details modal as guest (URL then drops the query). OK.
- SHA: /videoDetails/s<id> and /videoDetails/<id> both redirect to /notFound. https://shasha.com/?id=s112240811197729 opens the show details - verified with headless Chrome (screenshot /workspace/linkcheck/sha_root_id.png). Clicking a card on /series gives /series?id=s<id>&title=...; the id query works the same on /.
- All gap items done.

### Next steps
1. Done: ORBIT share link verified in browser.
2. NP: 35 titles still without portrait (not on any harvested listing page); optional more harvest pages.
3. OSN re-seed from the box occasionally (geo-blocked from Actions): python run.py --platform OSN --workers 8

### ORBIT follow-up (user t142u, 2026-12-15 ~13:05 Riyadh) - 4ce326c9
- Movies (375): links now https://watch.orbit-now.com/watch/<contentId>/VOD (the app's player route). Guest cannot play: app code canPlayContent() returns false for guests; clicking play on movie Um Ratiba opened the "Stream more! Enjoy more!" sign-up/subscribe page (screenshot /workspace/linkcheck/orbit_movie_play.png). Headless Chrome: /watch/<id>/VOD ends at /home.
- Series (398): API /content/details contentId == stored series id for all 398 (vodType 1, no parent); links stay home?contentId=<series contentId>&contentType=VOD, which opens series details as guest (verified earlier for Kings of Sects).
- Browser result (computerUse): pressing play on Um Ratiba goes to https://watch.orbit-now.com/auth/offers (subscription page); direct /watch/<id>/VOD redirects to plain https://watch.orbit-now.com/home; movie details link opens "Um Ratiba"; series details link opens "Kings of Sects".
- Decision 77ca3ffb: movie links reverted to home?contentId=<id>&contentType=VOD (375 movies), the only public link that opens the movie. Series unchanged (398).
- Update c54c2915 (parent instruction, user explicitly asked for the playback link): 375 movie links set back to https://watch.orbit-now.com/watch/<contentId>/VOD; 398 series stay on home?contentId=<series contentId>&contentType=VOD. Site rebuilt.

## DSNP
Root cause: catalog (1156) came from a partial listing on 2026-12-14 (old list_titles silently skipped failed child sitemaps), cached 3 days by run.py. Full sitemap scan = 3064 ar-sa entities. Medalist = entity bb33d0c2-b077-4bc0-a549-d2ca27d4afa8 (ar-sa title "البطلة", 2 seasons 13+9 eps); Eng Dub entity da70811f... is US-only.
Done: 64061eac full sitemap streaming discovery + LIST_VERSION forced relist (run.py); b3021201 title.en from en-sa page (SCHEMA 3).
Current step: DONE 12:52 Riyadh. Run 49503235949: DSNP catalog 3064 (list_version 2), 3057 fetched, 6 unavailable, 0 failed, remaining 0. Medalist bb33d0c2 in data/DSNP and live site feed.json (t=البطلة, te=Medalist, 2 seasons, 22 eps); site search matches te.
Next steps: none.

## Bot-facing data guide (README + schema/) - started 2026-12-15 ~15:00 Riyadh
- Done: schema/title.schema.json d180c6a5; schema/index.schema.json b640098a; schema/platforms.json 979a7970 (validated: 50,554 data files, 0 errors).
- Current step: write README.md data guide.
- Next steps: README.md (then make build_readme.py keep the guide and only refresh the stats table), push, final check.
- Note: work happens in worktree /workspace/readme-guide (detached, pushed to origin/main); /workspace/arabic-streaming-metadata has old uncommitted local changes and was left untouched.
- Done: README.md guide sections 1-4 796bac29; section 5 a585406b; sections 6-7 0da0ed08; sections 8-10 175683af; section 11 per-platform cc7a32dc; STARZ wording b998a7ff, 18ef7b2f.
- Done: build_readme.py no longer overwrites README.md when it contains the data guide (725710a4). Scraper behavior unchanged.
- Checked: all 50,554 data/index files validate against the schemas; every platform id matches its pattern in platforms.json.
- Current step: DONE.
- Next steps: none for the guide. (Percentages in README are a snapshot of 1ba3e52f; refresh them if needed.)

## AMZN + NF fixes (worker T-22, started 2026-12-15 ~16:00 Riyadh)
Findings (evidence):
- AMZN: GitHub runners get Prime Video territory US / region na (probe run 49547229722: "currentTerritory" US, url /region/na/). From the Saudi box: territory SA, region eu. The 72k queue was the US catalog via BFS (every /detail/ link incl. episode/season ids and recommendations). Not-in-SA titles show only the message "هذا الفيديو غير متاح حاليًا" and English metadata -> the low Arabic share. ?language=, cookies, Accept-Language change nothing (tested).
- NF: the no-login GraphQL answers for the caller IP country. From Actions (US) series 81610895 has 0 seasons, from the SA box 1 season / 12 episodes -> cause of the 2,487 series without episodes. The 174 empty records are complete when fetched from SA. IncompleteRead came from the warm-up page (probe log).
Done:
- 6ddafc2d NF: no empty records saved; keep SA episode lists when a non-SA runner gets none; harvest_nf_boxshots.py (genre pages).
- e96e7c86 NF: warm-up tolerates IncompleteRead (cookies already set).
- 8dea08dc NF: +2576 portrait boxshots, portrait posters 3,978 -> 6,311 of 13,171.
- 07846196 AMZN: SA-only (territory check, not-available titles skipped), links https://www.primevideo.com/-/ar/detail/<id>, discovery only from SA-available titles minus own season/episode ids, B0 ASIN ids ignored; queue reset 88,875 -> 7,984 (saved titles, re-verified with SCHEMA 4).
- e2548cfc NF: blank SA shells not saved; removed 766 records Netflix SA no longer offers (404 from SA) + 71 blank shells (Netflix SA serves name " ", placeholder art).
- NF box backfill runs 9372963e..fecfd785: 2,752 targeted ids refetched from SA (1,978 fetched, 773 unavailable in SA, 1 error). Series without episodes 2,487 -> 492; all 492 have numberOfSeasons 0 on Netflix SA's own page (nothing published).
- b6c6f701 NF boxshots from title pages; 47d16cfa AMZN/NF notes in schema/platforms.json + dedupe_amzn.py rewrites stored AMZN links to /-/ar/detail/<id>.
- AMZN box loop: run 1 01df4276 (1,648 not-in-SA records removed), run 2 6d4f443f. ~46% of newly discovered ids are SA-available unique titles; catalog grows by BFS until the SA catalog is covered.
- 1a3894c2 NF boxshots applied: portrait posters 3,978 -> 6,914 exact boxshot (+764 older boxshot URLs); landscape-only 3,165; no image 1,603 (Netflix shows only the grey placeholder). ad4c8fd1: last NF error (81747803) resolved -> NF errors 119 -> 0.
- AMZN SA-verified records so far (1,966): title.ar Arabic 57% (was 14%), description 68% (was 19%), episode descriptions 79% (was 13%). Not-yet-reverified old records: 9% / 13% / 8%.
- Background: /workspace/asm-amzn-nf-tools/loop.sh AMZN (bounded, 12 x 20-min runs, ends by ~20:15 Riyadh or when remaining = 0), log /workspace/asm-amzn-nf-tools/amzn.log; each run commits "AMZN: SA box backfill run N".
Next steps: when the loop ends, check status/AMZN.json remaining; if > 0, run it again from the box: cd /workspace/asm-amzn-nf && /workspace/asm-amzn-nf-tools/loop.sh AMZN 6 20. AMZN cannot run on Actions (US territory) without a Saudi IP.
Current step: one-time SA box backfill loops (AMZN: run.py 20-min runs x<=12 + dedupe_amzn.py removes not-in-SA files; NF: 2,752 targeted ids). Each loop iteration commits "AMZN|NF: SA box backfill run N".
Next steps: when loops end -> measure Arabic %, episodes, posters; update README AMZN/NF sections + schema/platforms.json; AMZN must be re-seeded from a Saudi IP (Actions refuses non-SA territory).


## Review fixes (worker T-21, user t145u "fix all problems") - started 2026-12-15 ~16:00 Riyadh
AMZN + NF belong to worker T-22 (section above). Worktree for commits: /workspace/asm-code (branch code -> origin/main). Logs /workspace/asm-logs.
### Done
- 07e866cc workflow: merge_run.py 3-way merge commit job + postfix.py; discard only geo-block signatures; chain max 40, no parallel chains. cb9bcd0e: commit job pip install (run 49547955072 failed on missing requests).
- 07e866cc postfix.py: STARZ 1992 hero->portrait https, 27 placeholders dropped; STC 12 https; YANGO 10 '//'; WCHT type; SHAHID 1973 titles ep desc==title emptied; TOD 54 promo/not-found dropped.
- 923fd8d2 / 64f6a9f0 / 08fc0aa9 generic.py: STARZ episodes API, NP title/type/episodes, YANGO type + GraphQL episodes, WCHT type, TOD skip.
- 78237b35 SHAHID 15 HTTP-400 -> unavailable; ep desc != title. 3f9133f9 VIU gateway episode list.
- Data: eac159ef NP+WCHT, 7925e756 TOD+VIU, 08fc0aa9 YANGO, 427136f4 STARZ (987/987 series, 34,582 eps, 2069 portrait).
- ced72799, 2964bb89 README + schema/platforms.json.
- Not possible: WCHT episodes (api.watchit.com 401 without app-signed headers; bodies AES-encrypted). TOD Arabic titles (Arabic page only has Latin names).
### Current step
- Run 49556336405 (dispatched 13:54 UTC) to verify merge; STC web link check in browser.
### Next steps
1. STC: if https://web.stctv.com/play?id=<b64 num>&guid=<b64 guid> opens the title as guest -> sources/stc.py + postfix.py url, README STC + platforms.json link_templates. Else keep feed url, document.
2. Check run 49556336405 commit job log (merge_run applied/kept/SKIPPED) and data not clobbered.

### T-21 follow-up (STC link + verification run)
- 7b1a0749 switched STC url to the web.stctv.com details link (/?series=<b64>&guid=<b64>). Browser test as a guest: loading it directly returns an empty binary/octet-stream file (any query on / does); /home?.. and /index.html?.. redirect to the home page. The link only works inside a running app session, so the url was switched back to the public JSON feed entry (feed_url in sources/stc.py; postfix enforces it). README / platforms.json / title schema document this. STC has no directly openable title page.
- Verification run 49556336405 (workflow_dispatch): all 20 scrape jobs succeeded. The commit job retried after a push race, logged "STC: SKIPPED, parser changed on main" as expected, applied APTV (2 files) and pushed 46b68c7e2. Data on main was unchanged afterwards (STARZ 2070 / 34,582 eps / 0 hero; NP 4,666 eps; YANGO 17,463 eps; VIU 6,305 eps; SHAHID 111,829 eps). deploy-pages first failed with GitHub "Fetching artifact metadata failed"; a rerun of the failed jobs succeeded. The chain ran and started no new run: no platform has remaining>0 with fetched>0, so the backfill is finished (AMZN is owned by T-22).
- All 50,312 data files validate against schema/title.schema.json and schema/index.schema.json.

## Windows home PC runner (T-24, started 2026-12-15 ~21:45 Riyadh)
Plan change (user t160u): scraper runs on the HOME PC DESKTOP-BNK8GBF (Kuwaiti IP, user accepts KW catalogs), not the shop PC.
- Done: windows/ (cycle.py, status.py, install.ps1/.bat, run.bat, status.bat, signin.bat, Arabic README); AMZN accepts SA+KW local territories (source primevideo-page-kw; a title missing in KW keeps its record). Commit: see next line.
- dceb51d0: windows/ runner + AMZN KW. Installed on home PC (Python 3.12.10 per-user via winget, clone C:/Users/Abu3safeer/arabic-streaming-metadata, .venv, task ArabicStreamingMetadata daily 04:00 + at logon, pythonw, --skip-if-recent-hours 12).
- Smoke run on PC (max 5/platform, no push): all 20 platforms ok, none blocked; local commit 28cdcebf.
- Full run started 21:57 Riyadh on PC with --no-push (PC has no GitHub credentials yet; user must run windows/signin.bat once).
- scrape.yml removed (it also deployed Pages); new .github/workflows/pages.yml = deploy-only on push to main (site/data). Commit: this one.
- Next steps: user signs in on PC (signin.bat) -> push local commits (run.bat or next scheduled run); verify full-run results.

### Home PC: unattended-run proof + integrity (2026-12-16 ~01:20 Riyadh)
- User signed in to GitHub (GCM); full run pushed (5 data commits, last e942499b).
- Task ArabicStreamingMetadata proof: started via Start-ScheduledTask (pythonw, no console). With the 12h guard it logged the skip in logs/skips.log (c95087f9); with a limited real run (VIU,WCHT,AMZN max 3) it did pull -> scrape -> post -> build -> commit -> push headless: pushed e4200ab2, LastTaskResult 0, no processes left. Pages deploy-pages ran after the push.
- Task settings now: WakeToRun, runs on battery, StartWhenAvailable, guard --skip-if-recent-hours 1 (12h would have skipped the 04:00 run after the late-night full run).
- Integrity: all 20 platforms validate against schema/title.schema.json (0 errors), index == files (no orphans/missing), no duplicate ids, counts identical to before the move (AMZN 7,635 -> 8,067, 0 removed, +433 added; 774 records source primevideo-page-kw). URL formats OK (AMZN/SHA/ORBIT). Mojibake only in 7 AMZN English descriptions -> fixed ffe9769a (+ repaired on fetch). Pre-existing blank titles (source has none): NF 81351074/81351075, ORBIT vod-WalBPHJQeucJl5lSU_CCX, SHAHID show-1037929.

## Re-verify limits from home PC (T-25, started 2026-12-16 ~06:05 Riyadh)
User t169u: re-test the "limits" hands-on from the home PC (Kuwaiti IP), no old conclusions.
Findings:
- WCHT episodes: series page HTML (www.watchit.com/watch/ar/series/x/series-1000, 200 from PC; 403 Cloudflare from box) is server-rendered with no JSON-LD/embedded data and no episode list; its "الحلقات" button goes to the SPA /#/details/series/<id>. sitemap.xml lists series/movie/play/clip/show only (episode.xml/season.xml 403). The SPA (main.5dae66acac4df6b9.js) gets episodes from api.watchit.com/api/series/seasons/episodes with HMAC-signed headers and decrypts AES-CFB responses; plain GET from PC -> 401 {"message":"UnAuthorized!"}. Still impossible without forging the app signature/decrypting -> not done.
- WCHT discovery bug found: sitemap ids are movies-N/shows-N/plays-N, old regex wanted movie-/show- -> 969 movies, 197 shows, 47 plays were never listed (only 680 series). Fixed + details tab parsed (full description, year, seasons count, genres, cast, writer/director): b6fda600.
- NF 81351074/81351075: source now gives names ("المصير: ملحمة وينكس - الاحتفالية", "ماما وصندوقها الأسود - الاحتفالية").
- ORBIT vod-WalBPHJQeucJl5lSU_CCX: series object has no name localization; its season child has AR name "تلت التلاتة". Fix: nameless series take first season name (b6fda600).
- SHAHID show-1037929: Arabic API title "" (Shahid's own Arabic page og:title "شاهد undefined"); language=en gives "Pure Japan Season 1" and slug pure-japan-season-1. Fix: empty Arabic name -> title.en + slug in link (b6fda600).
- TOD: Arabic page SSR data (web-content.tod.tv/api/v1/contents/... record embedded in /ar page) has title "Alawela Fe Algharam" with an Arabic summary; visible heading and JSON-LD same; /en page same title. TOD's own Arabic record holds the Latin name -> nothing to fix from TOD.
- STC: https://web.stctv.com/?series=.. still returns empty binary/octet-stream; /ar?series=..&guid=.. returns the SPA HTML (200) but the browser shows the Log In page for a guest. No public title page.
- refetch.py added (fetch a few ids now with run.py save/state logic).
Current step: run on home PC: refetch NF x2, ORBIT x1, SHAHID x1; windows/cycle.py --platforms WCHT (relist v2 + schema 5). PC went offline at ~06:40 Riyadh before this ran.

Results (home PC, 2026-12-16):
- Refetched on PC with refetch.py, committed by the cycle as e4454c7b: NF 81351074 / 81351075 named; ORBIT vod-WalBPHJQeucJl5lSU_CCX = "تلت التلاتة"; SHAHID show-1037929 title.en "Pure Japan Season 1", link https://shahid.mbc.net/ar/shows/pure-japan-season-1/show-1037929. Blank-title records 4 -> 0 (Shahid one has an English name only, the Arabic one is empty at the source).
- WCHT cycle on PC fc49e837: 680 -> 1893 titles (series 680, movies 969, shows 197, plays 47), 0 failed; year+genres on all 1893, cast 1683, crew 1762, seasons_count 877. All validate against the schema. platforms.json updated.
- STC browser check: /ar?series=..&guid=.. and /ar?movie=.. show the Log In page to a guest -> url stays the public feed entry.
- Current step: DONE. Next: none (WCHT episodes, STC title pages, TOD Arabic names remain source-side limits; evidence above).
STC follow-up (user t172u/t173u: find another route, stc tv's own sources only):
- Checked: www.stctv.com robots/sitemap*.xml (all return the Next.js marketing HTML, no sitemap), build manifest = one CMS catch-all route, no title pages; .well-known/apple-app-site-association + assetlinks.json on web./www./subscribe.stctv.com = HTML (none); stctv.page.link "Invalid Dynamic Link", stctv.app.link 404; feed entry has no slug/share/deeplink field; web app bundle has no share-link code.
- Found in the web app bundle (bundle-113-d50oDyfh.js): GUEST_EXPLORE_QUERY = "guestExplore"; ?guestExplore=1 sets the guest-browse session (what the Explore button does), then the guest is logged in anonymously (identity-v2 login/guest/user) and the details overlay opens.
- Browser test (fresh incognito, signed out): /ar?series=..&guid=..&guestExplore=1 opened "قلبت جد" details with الحلقات tab (season 1, 20 episodes); /ar?movie=..&guid=..&guestExplore=1 opened "ولاد رزق" details; parameter order irrelevant. Without guestExplore a fresh load goes to /en/login.
- Done: STC url = https://web.stctv.com/ar?<movie|series>=<b64 PA URI>&guid=<b64 guid>&guestExplore=1 (scraper + all 5089 records, schema-valid; README/platforms.json updated). Feed URL kept only as fallback when an entry has no guid (none now).

## Continue scraping (user t175u, 2026-12-16 ~06:45-07:55 Riyadh)
- WCHT cycle pid 1468 had finished and pushed (fc49e837): 1893 titles. Details complete: year/genres/description on all 1893; cast 1683. The 210 without cast have no cast on the source page (checked shows-117, shows-211, movies-707, series-1064, plays-13 from PC: 0 actor links, only director/writer).
- STC enrichment: the web app's details panel loads cast & crew from the public person feed https://feed.entertainment.tv.theplatform.eu/f/BgsWgC/p-gm-all-person?form=cjson&byCredits=byProgramId%3D<id> (from its public gateway config; no guest token needed). Added to sources/stc.py (SCHEMA 2): 660406008. Episodes already had titles/descriptions/durations (16797/16800 durations), year/genres already 100%.
- STC cycle on PC: round 1 f0108469 (3558 fetched), round 2 0b95aead (1531), 0 failed. Cast 0 -> 2434, crew 0 -> 2078, any cast/crew 2607 of 5089 (the rest, mostly sports/short movies, have no persons in the feed: checked 5 ids, empty).
- Regression found: postfix.py (runs every cycle) reset STC url to the feed entry, undoing 91d34335. Fixed postfix to write the guest details link and restored all 5089 urls.
- Full cycle on PC (all 20 platforms) d804d720: all ok, 0 failed, remaining 0; deploy-pages success. Counts unchanged vs before (total 52,615, 0 schema errors).

## T-26 audit: NF English episode fallback (approved by Abdulaziz 2026-12-16, "إيه، نجيبها بالإنجليزي") - branch audit-fixes only
- sources/nf.py: series whose ar-SA GraphQL list has no episodes now take the en-US list (English episode titles/synopses). Arabic keeps priority: English only when Arabic has no episodes. English-sourced seasons and episodes are marked `"lang": "en"`. The earlier en-page `"__typename":"Episode"` gate was dropped (the en GraphQL list itself decides). If Arabic is empty now but the saved file already has Arabic (unmarked) episodes, the saved Arabic episodes are kept instead of switching to English. NF SCHEMA 2 -> 3.
- Tested from the box (KW IP) on all 448 NF series that have no seasons in main data: 298 get English episodes, 150 still have none (no episode list in en either). All 448 outputs validate against schema/title.schema.json. Control series with Arabic episodes (81130576, 81312464, 81975106, 81018709) stay Arabic and unchanged, no lang field. Samples: /workspace/audit/nf-en/ (scan_all.json, *.after.json).
- No data/ files changed; main untouched; not merged (merge needs Abdulaziz's approval).

## T-26 NF: Arabic episodes check after Abdulaziz said "ولكنها تفتح في الوطن العربي" (2026-12-16 ~11:50 Riyadh) - branch audit-fixes only
- Live re-check of 15 sampled series (8 with English fallback, 7 still empty), from the box and from the home PC (both KW):
  - Title pages /kw /sa /ae /eg (all redirect to /kw), ?locale=ar, /title/ID?locale=ar: Arabic pages (lang ar-KW) list 0 seasons/episodes for all 15. Control 81130576 Arabic page lists its 4 episodes.
  - /sa-en, /kw-en pages: English episode lists for the 8; 0 for the 7 (those 7 have isAvailable:false on the public page).
  - GraphQL show query with ar, ar-SA, ar-EG, ar-KW, ar-AE, ar-LB, ar-MA: 0 seasons for all 15.
  - GraphQL season query by season id (season ids from the en list) with ar-SA/ar: returns Arabic episode text for some shows, e.g. 81766555 "Love Is A Poison" -> "حلقة 1"..; 80176842 Arabic synopses.
- sources/nf.py: when the ar-SA show list has no episodes, take the English season/episode list, then query each season id with ar-SA and use the Arabic title/description per episode id where the text is Arabic. Episodes without Arabic text stay English with lang "en"; seasons keep lang "en" only if all their episodes are English. NF SCHEMA 3 -> 4.
- Re-run over all 448: 63 series now have Arabic episode text (57 all episodes, 6 partly), 235 English only, 150 none. 7,533 episodes: 1,299 with Arabic text, 6,234 English. All 448 schema-valid. No episodes lost vs the English fallback. Controls with Arabic episodes unchanged.
- Evidence: /workspace/audit/nf-ar/. No data/ files changed; main untouched.

## Poster audit + portrait-only fix (home PC, 2026-12-18 ~03:30 Riyadh)
- Reviewed every platform's poster source and verified actual image dimensions on samples; all platforms publish portrait artwork for at least some titles.
- Code fixes (never keep the landscape image as `poster`; use `null` when no portrait is published):
  - `sources/nf.py`: `poster` = portrait boxshot from `state/NF.boxshots.json` only, no landscape fallback; `apply_boxshots.py` clears landscape posters and keeps the landscape image in `backdrop` when missing.
  - `sources/osn.py`: portrait from `state/OSN.portraits.json`, else portrait URLs derived from the landscape artwork CDN naming scheme (verified with a range request and cached in state); no landscape fallback. `state/OSN.portraits.json`: +113 derived portrait URLs, +46 empty markers for titles with no portrait artwork.
  - `sources/dsnp.py`: `poster` = portrait ripcut id from `twitter:image`; `null` when the page publishes none (33 titles had `twitter:image` with id `undefined`).
  - `sources/viu.py`: `poster` = `cover_portrait_image_url`; `null` when empty (9 titles).
  - `sources/generic.py` (`_yango_portrait`): vertical `600x900` poster only; when `posters.vertical` is null keep the landscape image in `backdrop` and set `poster` to `null` (10 titles).
  - `sources/_faulio.py` (MRYA/OULA): pick a portrait slot that is not also a landscape slot; for ambiguous titles check the image's real dimensions (pure-Python JPEG/PNG/WebP/GIF header parser, no Pillow dependency); `null` when no portrait exists. `backdrop` falls back to `allimages` when `covers_own` lacks a landscape slot.
- Data updated (via `refetch.py`, `apply_boxshots.py` and a one-off project-script maintenance pass using the fixed `_covers`):
  - NF: 7,090 portrait boxshots, 5,381 `poster: null` (was 7,430 portrait incl. 340 landscape posters with null backdrop, 3,664 landscape `poster == backdrop`); 2 remaining non-HNFR posters checked 300x420 portrait.
  - OSN: 2,170 portrait, 64 `null` (173 landscape posters fixed: 113 portrait, 60 null; 4 already null).
  - DSNP: 3,024 portrait, 33 `null` (was 33 landscape 1200x674).
  - MRYA: 1,488 portrait + 1 portrait same as backdrop (id 557), 45 `null` (was 45 landscape).
  - OULA: 403 portrait (57 fixed with a portrait alternative), 49 `null` (was 106 landscape).
  - VIU: 305 portrait, 9 `null` (was 9 landscape).
  - YANGO: 2,058 portrait (`/600x900`), 10 `null` (was 10 landscape `/1200x630`).
- Rebuilt `data/<CODE>/index.json` for DSNP, VIU, YANGO, OSN, MRYA, OULA, NF (poster field included).
- Docs updated: `README.md` (5.1, 5.4 and affected platform notes), `build_readme.py` template, `schema/title.schema.json`, `schema/platforms.json`.
- No landscape `poster` remains in any platform's data. Titles without any published portrait keep `poster: null`; `backdrop` still holds the landscape image where published.

## NF missing posters recovered via Netflix title-page GraphQL (2026-12-18)
- Found the missing source: Netflix's own persisted query `LodpTitleAndPlansPageQuery` (version 102) returns the title's own portrait boxshot as `customThumbnail[0].Boxshot600.url` (600x972) when called with `videoId = thumbnailVideoId = id`.
- `sources/nf.py`: added `_boxshot(tid)` (uses the existing `NetflixClient.graphql`); when a title id is not in `state/NF.boxshots.json`, the poster comes from `Boxshot600`; titles with no boxshot in Netflix's catalogue are cached as `""` (empty marker) so they are not queried again. `_harvest` and `harvest_nf_boxshots.py` can replace empty markers if a real boxshot is found later.
- Backfill of all 5,381 NF titles with `poster: null`: 2,556 new portrait boxshots recovered; 2,825 titles confirmed to have no boxshot in Netflix's catalogue (`""` marker). NF data now: 9,646 portrait posters (was 7,090), 2,825 `null` (was 5,381), no-image 1,360 (was 1,377).
- Rebuilt NF index, site feed, and updated README/schema/platforms.json notes.

## Landscape poster audit + fixes (2026-12-18)
- Sampled 12+ posters per platform by actual image dimensions (Range download + PIL) after the user noticed landscape posters on the live site:
  - AMZN: 2,496 of 2,527 series posters were 4:3 landscape packshots (2560x1920 / 1600x1200); 12 were portrait; 19 timed out.
  - APTV: 2,820 titles had `600x900.jpg` URLs without Apple's `sr` crop suffix and actually returned 600x338 landscape; 3,171 had `600x900sr.jpg` portrait.
  - NP: 35 posters were 1920x1080 landscape (fallback to the page's og:image when state/NP.portraits.json had no portrait); 165 portrait.
  - Other sampled platforms (AMZN movies, ARBY, DP, DSNP, HP, MRYA, NF, ORBIT, OSN, OULA, SHA, SHAHID, STARZ, STC, TOD, VIU, WCHT, YANGO) were portrait.
- Fixes:
  - `sources/amzn.py`: series packshots get Amazon CDN suffix `._UR600,900_` (600x900 portrait crop). Applied to all 2,527 series posters (jpg + png).
  - `sources/aptv.py`: poster uses `coverArt` or `contentImageTall` or `contentImage`/`coverArt16X9` with Apple's `sr` crop suffix (600x900 portrait). Applied to 2,822 titles; 904 used contentImageTall, 1,918 used sr crop of contentImage.
  - `sources/generic.py` (`_np_portrait`): when no portrait card is in state, set poster null and keep the page image as backdrop. Applied to 35 NP titles (now 165 portrait, 35 null, 100% backdrop).
- Rebuilt indexes for AMZN, APTV, NP; updated README/platforms.json notes.

## Remaining poster sources + OSN deeper search (2026-12-18)
- OSN: expanded portrait URL derivation to jpg/jpeg/png extensions and more CDN prefixes; found 5 additional true portrait posters (2000x3000) for ids 61105, 61595, 62847, series-59905, series-77862; OSN now 2,175 portrait, 59 null.
- Disney+ (33 titles without poster id): poster is now a 2:3 ripcut crop of the title's background artwork from Disney+'s own image CDN (`aspectRatio=0.67&format=jpeg&width=600`, 600x896). DSNP now 3,057 portrait, 0 null.
- NP (35 titles without a harvested portrait card): poster is now a 600x900 crop of the page image via Mangomolo CDN (`?width=600&height=900`). NP now 200 portrait, 0 null.
- YANGO (10 titles with `posters.vertical: null`): poster is now a 400x600 avatars-CDN portrait crop of the landscape image. YANGO now 2,068 portrait, 0 null.
- Remaining null posters: OSN 59, OULA 49, MRYA 45, VIU 9, NF 2,825 (Netflix confirms no boxshot in its catalogue).

## Per-platform poster verification (10 dedicated agents, 2026-12-18)
- AMZN: all 2,527 series had 4:3 packshots cropped with `._UR600,900_` (bad center crops). Source now uses Prime Video's own `poster2x3` art from storefront rows (19 titles), portrait packshots only when original is portrait (12), otherwise null (2,496). Movies unchanged. SCHEMA 5.
- APTV: UTS v102 exposes Apple's real 2:3 `posterArt` (`CA.TVA23C01`); 5,732 titles now use it, 120 use tall `nr`, 96 use square `sr`, 45 have no genuine portrait -> null (98 null incl. 53 no images). Removed 16:9 `sr` crops.
- DSNP: the 33 background-crop posters were invalid; only The Polar Express has a real portrait on en-us; 32 set to null. Source adds en-us portrait lookup; no background crops. 3,025 portrait, 32 null.
- NP: /ar/blocks harvest added to source; 9 official portrait cards recovered; 26 crop-fallback posters set to null (no genuine portrait on Noor Play). 174 portrait, 26 null.
- YANGO: 2,058 vertical posters valid; 10 titles had a crop of the shared Yango Play default image -> poster null, backdrop replaced with the title's own horizontal cover (816x459). Source `_yango_portrait` updated.
- OSN: 54 more true portraits recovered (hash names, jpeg/png, season/artwork code matching); 2,229 portrait, 5 null.
- NF: 21 GRAY_BOX placeholder posters removed (poster null); 22 placeholder entries and 2,825 negative markers removed from boxshots; `_real_boxshot` rejects placeholders/wrong videoId and no negative caching. 9,625 portrait, 2,846 null.
- OULA: 381 season-cover portrait added; 404 portrait, 48 null. `_faulio.py` now checks v1.1 season covers for missing posters.
- MRYA: fixed platform wrong-work data: 1507 poster null, 4905 backdrop null, 4214 refreshed URLs, 557 real landscape backdrop; 1,488 portrait, 46 null. `_faulio.py` backdrop fix + `postfix.py` MRYA guard.
- VIU: 305 posters verified valid, 9 null; no changes.
- Remaining null total: 5,617 titles across all 20 platforms (NF 2,846, AMZN 2,497, APTV 98, OULA 48, MRYA 46, DSNP 32, NP 26, YANGO 10, VIU 9, OSN 5).

## Second poster verification batch (10 remaining platforms, 2026-12-18)
- ARBY: 246 checked; the earlier خريف عمر (shows-6ac1f6bf09e80a49b62e4e2c) poster was verified correct at user request and restored (portrait 1066x1592); rby.py SCHEMA 3.
- DP: 499 checked with TMDB/IMDb/Bing; 16 posters null (12 repeated AWAN logo, 1 landscape, 3 logo/background only); 75 upgraded to larger artwork; 9 backdrops fixed; `dp.py` chooses portrait assets only.
- HP: 165 checked; 19 verticalPoster images were briefly set null, then restored at user request (platform portrait artwork 565x810 is kept); `hp.py` SCHEMA 4.
- ORBIT: 773 checked; 3 relative art URLs fixed to CDN, 2 missing posters recovered from CDN, 4 backdrops restored; `orbit.py` CDN fallback.
- SHA: 208 checked; no wrong posters; `sha.py` uses portrait fields only (SCHEMA 2).
- SHAHID: 4,106 checked; 4 landscape posters fixed, 31 background/title-pattern fields replaced by `posterImage`, 12 refreshed; `shahid.py` verifies actual portrait dimensions.
- STARZ: 2,092 checked; 172 non-poster assets (7 placeholder cards, 1 test asset, 38 news clips, 100 channel logos, 28 logo cards) -> poster null; `generic.py` `STARZ_BAD_POSTER_IDS`.
- STC: 5,191 checked; 13 landscape/duplicate/wrong-episode posters -> poster null; `stc.py` rejects non-portrait thumbnails.
- TOD: 1,204 checked; no wrong-work posters; 21 sports logo cards -> poster null; `_tod_art` now uses embedded content object poster + real 16:9 wallpaper for backdrop.
- WCHT: 1,893 checked; 162 posters that are only landscape crops/logos/stills -> poster null; `state/WCHT.bad_posters.json` + `generic.py` `_wcht_art` guard.
- All 20 platforms now reviewed by dedicated agents; remaining null total after second batch: 6,020 titles (previous 5,617 + ARBY 1, DP 16, HP 19, STARZ 172, STC 13, TOD 21, WCHT 162 - ORBIT 2 + SHAHID 1).

## External official posters (TMDB) for titles that never had a poster (2026-12-19)
- Searched TMDB for the 1,434 titles that were already poster-null before the poster fixes: NF 1,374, APTV 53, OSN 4, AMZN 1, STARZ 1, STC 1.
- Strict matching: exact normalized title tokens (roman numerals normalized; no sequel-number mismatch), type match, year ±1 when known, and confirmation by cast overlap and/or plot similarity; manual verification for OSN/STARZ; every poster image downloaded and checked portrait.
- 1,055 posters applied: NF 1,026, APTV 23, OSN 4, AMZN 1, STARZ 1. Mapping and provenance in `state/external_posters.json`; `postfix.py` reapplies them after every merge/refetch.
- Remaining null total: 4,950 titles (4,172 with genuine landscape artwork only + 399 rejected/wrong artwork + 379 never-had-poster still unmatched/ambiguous after external search).

## External poster recovery pass 2 (2026-12-19)
- Recovered 108 additional NF titles previously left unmatched/ambiguous, including Papillon (id 80235276 -> TMDB 433498, Arabic overview exact match), Mouse Hunt, Eragon, We Bought a Zoo, Seven Psychopaths, Booksmart, Promising Young Woman, The Post, Detroit, Stillwater, Decision to Leave, Men, Demon Slayer Mugen Train, etc.
- Rules: exact normalized title tokens (compact/roman-normalized), Arabic overview exact match, or unique/dominant TMDB candidate with >=100 votes and clear vote dominance; all poster images verified portrait.
- NF now has 1,134 verified TMDB posters; total external posters 1,163; remaining null total 4,842 titles.

## STC poster restore (2026-12-19)
- Restored 4 genuine portrait posters that had been nulled by the duplicate/wrong-episode cleanup: movie-701157416137 (حقيقة كسل الشعب السوداني), movie-719365672040, movie-719365672078, movie-793678887968.
- Remaining STC nulls: 10 (1 landscape, 8 wrong/duplicate-episode, 1 originally missing).

## TOD sports posters approved (2026-12-19)
- Restored all 21 TOD sports poster images (400x600) at user request: ATP Masters Review, Premier Padel Highlights, PL Stories, PL Rewind, Ligue 1 Show, The Big Interview, Ligue 1 Preview, T100 Highlights, Ligue 1 Highlights, Netbusters, Review, Match Officials Mic'd Up, UEFA Europa & Conference League Magazine, UEFA Women's Champions League Highlights, NBA Action, FIFA World Cup 2026 highlights, FIFA World Cup Unseen, Doha 2030 - Asian Games, Doha 2030 Host City, UEFA Nations League Highlights, PL Moments.
- TOD now has 1,204/1,204 posters (0 null).

## WCHT poster + logo merge (2026-12-19)
- Watch It separates the portrait poster art from the title logo. Extracted both URLs from 163 title pages (162 previously-null titles + series-48).
- Merged logo onto poster (placement for series-48 chosen by a low-cost subagent: top-center, warm ivory recolored logo + soft shadow; others: quiet top/bottom band with contrast-aware recoloring/shadow) into site/derived/WCHT/<id>.webp.
- Applied 162 merged posters to data/WCHT + index via state/external_posters.json (postfix reapplies). Excluded series-1234 because the platform poster is a completely black placeholder.
- WCHT now has 1,892/1,893 posters; remaining null: 1 (series-1234).

## YANGO cropped posters (2026-12-19)
- Yango's 2016x1134 canvas for 10 titles has the 4:5 portrait poster in x=105..973 with dark padding on the right. Cropped into site/derived/YANGO/<id>.webp and applied via state/external_posters.json.
- YANGO now has 2,068/2,068 posters (0 null).

## WCHT full logo merge + NF JustWatch batch (2026-12-19)
- WCHT: merged platform logo onto all 1,892 posters (480x642 WebP, site/derived/WCHT), mapped in state/external_posters.json; series-1234 remains null (black placeholder).
- NF: applied 113 JustWatch posters matched by exact netflix.com/title/<id> offer URL (state/external_posters.json); NF now 10,872 posters / 1,599 nulls.
- Started TMDB strict matching for 1,364 remaining NF landscape-only titles.

## NF landscape TMDB batch (2026-12-19)
- Strict-matched 1,364 landscape-only NF titles against TMDB; accepted 896 (824 strong cast/overview, 45 unique, 27 dominant), all poster images verified portrait.
- NF now has 11,768/12,471 posters (703 null: 468 landscape-only unmatched + 231 never matched + 4 placeholder).

## NF recovery pass 3 (2026-12-19)
- Fixed C4 Cinta (82028366) from JustWatch exact Netflix URL match.
- Improved TMDB query variants (compact titles like C 4 -> C4) for remaining 702 NF nulls; recovered 26 JustWatch exact-link posters + 2 strict TMDB posters (Naruto 2, Naruto 3, Dear John, Carrie, Security, The Foreigner, UnBroken, Alone, Animal Crackers, etc.).
- NF now 11,797/12,471 posters; remaining null 674.

## WCHT logo merge reverted (2026-12-19)
- At user request, removed merged-logo derived WCHT posters and restored WCHT data/index to the pre-merge state (1,731 raw platform posters, 162 null per state/WCHT.bad_posters.json). Removed site/derived/WCHT and the WCHT mapping from state/external_posters.json.

## WCHT raw platform posters restored (2026-12-19)
- Restored the 162 previously-null WCHT titles with their raw platform 3:4 mobile poster URLs (no logo composited), including series-1193.
- Emptied state/WCHT.bad_posters.json and removed the exclusion from _wcht_art (WCHT schema 6). WCHT now 1,893/1,893 posters.

## AMZN TMDB poster batch (2026-12-19)
- Matched the 2,496 AMZN null (4:3 key-art) titles against TMDB with strict title/type/year/cast/overview rules.
- Accepted 1,195 posters (1,184 strong cast/overview + 11 unique high-vote); all images verified portrait.
- AMZN now 6,766/8,067 posters; remaining null 1,301.

## STC remaining portrait posters restored (2026-12-19)
- Restored 8 more platform portrait posters (movie-711137320184 and 7 others) per user request; STC now 5,189/5,191 posters; remaining null: movie-648640040054 (no poster published) and movie-762409512329 (landscape 1920x1080).

## AMZN cast-based TMDB matching (2026-12-19)
- Added cast-based TMDB matching for localized titles (e.g. Breaking News -> Última Hora, tv/152327).
- Matched 215 additional AMZN titles via cast credits (all posters verified portrait); AMZN now 6,981/8,067 posters, remaining null 1,086.

## AMZN original-title + year TMDB matching (2026-12-19)
- For remaining 1,086 AMZN nulls: find work on JustWatch by localized title + year + type to read originalTitle, then search TMDB by originalTitle + year only.
- Matched 336 additional posters (all verified portrait); AMZN now 7,317/8,067 posters, remaining null 750.