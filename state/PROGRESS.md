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

## Review fixes (user t145u "fix all problems") - started 2026-12-15 ~16:00 Riyadh
AMZN + NF are handled by another worker: do not touch. Worktrees: /workspace/asm-code (code commits, clean), /workspace/asm-fix (STARZ box run), /workspace/asm-yango (YANGO box run). Logs /workspace/asm-logs.
### Done
- 07e866cc workflow: merge_run.py 3-way merge commit job + postfix.py, discard only geo-block signatures, chain max 40 without parallel chains.
- 07e866cc postfix.py data fixes: STARZ 1992 portraits/https + 27 placeholders dropped; STC 12 https; YANGO 10 '//'; WCHT type; SHAHID 1973 titles ep desc==title emptied; TOD 54 promo/not-found dropped.
- 923fd8d2 generic.py: STARZ episodes API, NP title/type/episodes, YANGO type, WCHT type, TOD skip.
- 78237b35 SHAHID: 15 HTTP-400 ids -> unavailable; parser ep desc != title.
- 3f9133f9 VIU episode list via gateway product-list (guest token).
- 64f6a9f0 YANGO episodes via the app's GraphQL queries.
- eac159ef NP (4,666 eps, clean titles, 167 series/33 movies) + WCHT (type) data.
- 7925e756 TOD (50 errors retried, 1204 titles) + VIU (6,305 eps) data.
- Not possible: WCHT episodes (api.watchit.com answers 401 without app-signed headers, responses AES-encrypted -> would need breaking the app's crypto). TOD Arabic titles: the /ar/ page itself (title, og:title, page data) only carries the Latin name (e.g. 'Alimny Hubak').
### Current step
- STARZ (asm-fix) + YANGO (asm-yango) box runs; STC link check in browser (candidate https://web.stctv.com/play?id=<b64 id>&guid=<b64 guid>).
### Next steps
1. When STARZ/YANGO runs finish: copy data/<P>, state/<P>.json, status/<P>.json into asm-code, python3 postfix.py, commit, push.
2. STC url fix (sources/stc.py + data) after browser check. 3. README sections 5.3/5.4/9/11 + schema/platforms.json. 4. gh workflow run scrape.yml; verify merge log.
