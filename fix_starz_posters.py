"""One-off/idempotent: apply the STARZ portrait poster rule to already saved titles (no re-fetch)."""
import glob, json, re
n = 0
for f in glob.glob("data/STARZ/*.json"):
    if f.endswith("index.json"):
        continue
    t = json.load(open(f))
    u = t.get("poster") or ""
    if "-hero-main-v2-" not in u:
        continue
    u = u.replace("http://", "https://")
    t["backdrop"], t["poster"] = u, re.sub(r"-hero-main-v2-[a-z]+\.jpg$", "-portrait-poster-v2.jpg", u)
    json.dump(t, open(f, "w"), ensure_ascii=False, indent=2)
    n += 1
print("STARZ posters converted:", n)
