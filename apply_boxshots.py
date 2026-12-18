"""Post-pass: give Netflix titles their portrait boxshot (harvested from other title pages, state/NF.boxshots.json).
Idempotent; titles without a known boxshot keep the landscape image as poster and as backdrop."""
import glob
import json

try:
    boxes = json.load(open("state/NF.boxshots.json", encoding="utf-8"))
except (OSError, ValueError):
    boxes = {}
n = total = 0
for f in glob.glob("data/NF/*.json"):
    if f.endswith("index.json"):
        continue
    t = json.load(open(f, encoding="utf-8"))
    total += 1
    b = boxes.get(str(t.get("id")))
    if not b:
        # no portrait boxshot known: never keep the landscape fallback as poster; keep it as backdrop if missing
        if t.get("poster"):
            if not t.get("backdrop"):
                t["backdrop"] = t.get("poster")
            t["poster"] = None
            json.dump(t, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        continue
    if t.get("poster") == b:
        n += 1
        continue
    if not t.get("backdrop"):
        t["backdrop"] = t.get("poster")
    t["poster"] = b
    json.dump(t, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n += 1
    idx = None
print("NF portrait posters: %d of %d titles" % (n, total))


# --- OSN: portrait artwork harvested from other title pages (state/OSN.portraits.json: item code -> url)
import re
try:
    por = json.load(open("state/OSN.portraits.json", encoding="utf-8"))
except (OSError, ValueError):
    por = {}
n = total = 0
for f in glob.glob("data/OSN/*.json"):
    if f.endswith("index.json"):
        continue
    t = json.load(open(f, encoding="utf-8"))
    total += 1
    m = re.search(r"/([A-Za-z0-9-]+)_[^/_]*$", t.get("backdrop") or t.get("poster") or "")
    p = por.get(m.group(1)) if m else None
    if not p:
        # no portrait artwork known: never keep the landscape fallback as poster
        if t.get("poster") and t.get("poster") == t.get("backdrop"):
            t["poster"] = None
            json.dump(t, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        continue
    n += 1
    if t.get("poster") != p:
        t["backdrop"] = t.get("backdrop") or t.get("poster")
        t["poster"] = p
        json.dump(t, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("OSN portrait posters: %d of %d titles" % (n, total))
