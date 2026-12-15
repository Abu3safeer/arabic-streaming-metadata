# Progress

## Gaps (OSN/ORBIT/WCHT/NP)
Updated 2026-12-15 ~11:50 Riyadh.

### Done (pushed)
- SHA links -> /videoDetails/s<id>: 6d059146 (also SHAHID HTTP 400 -> unavailable)
- WCHT portraits (1284x1716 phone <source> in title page; 680/680) + NP portraits (165/200 from show cards): 8f0a41c0
- ORBIT links -> home?contentId=<id>&contentType=VOD (web app share link): 2da557dc
- NF IncompleteRead retry: 14566bef
- OSN series: sources/osn.py + data (1136 series, 26,644 episodes, 20,245 with descriptions, 1,027 portrait posters; 1098 movies): 22c122de. Site builds (41,695 titles).

### Current step
- Waiting for browser verification of ORBIT share link and Shasha /videoDetails/s<id> (computerUse subagent).

### Next steps
1. If browser shows ORBIT share link does not open details, document guest-app-only (no public per-title URL) in sources/orbit.py.
2. NP: 35 titles still without portrait (not on any harvested listing page); optional more harvest pages.
3. OSN re-seed from the box occasionally (geo-blocked from Actions): python run.py --platform OSN --workers 8
