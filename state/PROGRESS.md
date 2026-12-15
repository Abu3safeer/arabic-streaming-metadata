# Progress

## Gaps (OSN/ORBIT/WCHT/NP)
Updated 2026-12-15 ~11:45 Riyadh.

### Done (pushed)
- SHA links -> /videoDetails/s<id>: 6d059146 (also SHAHID HTTP 400 -> unavailable)
- WCHT portraits (1284x1716 phone <source> in title page; 680/680) + NP portraits (165/200 from show cards): 8f0a41c0
- ORBIT links -> home?contentId=<id>&contentType=VOD (web app's own share link): 2da557dc
- NF IncompleteRead retry: 14566bef

### In progress (OSN data pushed 1136 series; remaining = site check)
- OSN series (sources/osn.py): series sitemap -> page RSC -> TVSeries LD (also escaped __html variant), seasons + episodes (opened season cards, other seasons via episode pages). Local run on the box (geo-blocked from Actions): `python run.py --platform OSN --workers 8` writes data/OSN/series-<id>.json. 2234 catalog (1098 movies + 1136 series).

### Next steps
1. Finish OSN local run, push data/OSN + state/OSN*.json + status/OSN.json.
2. Verify ORBIT/Shasha links in a browser (computerUse subagent was asked).
3. NP: 35 titles without portrait found yet (state/NP.portraits.json); optional more harvest pages.
4. Update README/site check: site renders series detail (build_site.py), run python build_readme.py.
5. Final report: counts + commits.
