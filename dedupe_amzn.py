"""Remove duplicate Prime Video records (same show/movie reached through several ids) and seed state/AMZN.shows.json."""
import glob, json, os
files = [f for f in sorted(glob.glob("data/AMZN/*.json")) if not f.endswith("index.json")]
owners, drop = {}, []
for f in files:
    t = json.load(open(f, encoding="utf-8"))
    first = t["seasons"][0]["id"] if t.get("seasons") else None
    key = ("s|%s" % first) if first else ("m|%s|%s" % (t["title"]["ar"], t["poster"]))
    if key in owners:
        drop.append((f, t["id"]))
    else:
        owners[key] = t["id"]
for f, _ in drop:
    os.remove(f)
json.dump(owners, open("state/AMZN.shows.json", "w", encoding="utf-8"), sort_keys=True)
st = json.load(open("state/AMZN.json", encoding="utf-8"))
gone = {i for _, i in drop}
for i in gone:
    st["titles"].pop(i, None)
json.dump(st, open("state/AMZN.json", "w", encoding="utf-8"))
print("before", len(files), "after", len(files) - len(drop), "removed", len(drop))
from run import build_index  # noqa: E402
print("index rebuilt:", build_index("AMZN"))

# Titles the last SA run found unavailable in Saudi Arabia (or that turned out to be another id of a saved show)
# keep no data file.
st = json.load(open("state/AMZN.json", encoding="utf-8"))
stale = [f for f in glob.glob("data/AMZN/*.json") if not f.endswith("index.json")
         and st["titles"].get(os.path.basename(f)[:-5], {}).get("status") == "unavailable"]
for f in stale:
    os.remove(f)
# public link form (Prime Video picks the viewer's region itself): fix records saved with /region/eu/
for f in glob.glob("data/AMZN/*.json"):
    if f.endswith("index.json") or f in stale:
        continue
    t = json.load(open(f, encoding="utf-8"))
    good = "https://www.primevideo.com/-/ar/detail/%s" % t["id"]
    if t.get("url") != good:
        t["url"] = good
        json.dump(t, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("removed %d records not available in SA" % len(stale), "index:", build_index("AMZN"))
