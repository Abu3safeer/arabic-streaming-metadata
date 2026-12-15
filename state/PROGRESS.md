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

## DSNP
Root cause: catalog (1156) came from a partial listing on 2026-12-14 (old list_titles silently skipped failed child sitemaps), cached 3 days by run.py. Full sitemap scan = 3064 ar-sa entities. Medalist = entity bb33d0c2-b077-4bc0-a549-d2ca27d4afa8 (ar-sa title "البطلة", 2 seasons 13+9 eps); Eng Dub entity da70811f... is US-only.
Done: 64061eac full sitemap streaming discovery + LIST_VERSION forced relist (run.py); b3021201 title.en from en-sa page (SCHEMA 3).
Current step: DSNP backfill run 49503235949 dispatched 09:01 UTC (platforms=DSNP,AMZN,APTV,SHAHID chain=3). Each run fetches ~45 min worth; chain continues while DSNP has remaining.
Next steps: 1) check run 49503235949 DSNP job log ("DSNP catalog: N titles" should be ~3064) 2) if chain stops before DSNP remaining=0, dispatch gh workflow run scrape.yml -f platforms=DSNP -f chain=1 3) verify data/DSNP/bb33d0c2-b077-4bc0-a549-d2ca27d4afa8.json and the site search "Medalist".
