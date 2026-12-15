"""Post-pass: give Netflix titles their portrait boxshot (harvested from other title pages, state/NF.boxshots.json).
Idempotent; titles without a known boxshot keep the landscape image as poster and as backdrop."""
import glob
import json

try:
    boxes = json.load(open("state/NF.boxshots.json"))
except (OSError, ValueError):
    boxes = {}
n = total = 0
for f in glob.glob("data/NF/*.json"):
    if f.endswith("index.json"):
        continue
    t = json.load(open(f))
    total += 1
    b = boxes.get(str(t.get("id")))
    if not b:
        continue
    if t.get("poster") == b:
        n += 1
        continue
    if not t.get("backdrop"):
        t["backdrop"] = t.get("poster")
    t["poster"] = b
    json.dump(t, open(f, "w"), ensure_ascii=False, indent=2)
    n += 1
    idx = None
print("NF portrait posters: %d of %d titles" % (n, total))
