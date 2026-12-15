#!/usr/bin/env python3
"""Commit-job merge: put one scrape run's output (downloaded artifacts in ART_DIR) on top of the CURRENT main
checkout without letting a stale run overwrite newer data or code fixes.

  python merge_run.py ART_DIR RUN_SHA

RUN_SHA = the commit the scrape jobs ran on (github.sha). Rules (3-way merge, base = RUN_SHA):
- Platform skipped entirely when the code that produced its data (its source module, the shared helpers it
  uses, core.py or run.py) changed on main after RUN_SHA: that output came from an outdated parser.
- data/<P>/<id>.json: only files the run actually changed (blob differs from RUN_SHA) are applied, and only if
  main's copy was not changed after RUN_SHA by someone else with a newer fetched_at. Files deleted on main after
  RUN_SHA stay deleted.
- state/<P>.json: per-title 3-way merge; when both sides changed a title, the newer "ts" wins. Catalog: the
  side with the newer listed_at.
- state/<P>.*.json: 3-way merge of dict keys (run wins only for keys it changed).
- status/<P>.json: taken from the run.
Then data/<P>/index.json is rebuilt. Post-processors (postfix.py etc.) run after this with main's code.
"""
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)


def git(*a, inp=None):
    return subprocess.run(["git", *a], cwd=ROOT, capture_output=True, text=True, input=inp).stdout


def load(p):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def base_json(sha, path):
    out = subprocess.run(["git", "show", "%s:%s" % (sha, path)], cwd=ROOT, capture_output=True)
    if out.returncode:
        return None
    try:
        return json.loads(out.stdout.decode("utf-8"))
    except ValueError:
        return None


def code_files(p):
    from sources import generic
    fs = ["core.py", "run.py"]
    if p in generic.CONFIGS:
        fs.append("sources/generic.py")
    else:
        fs.append("sources/%s.py" % p.lower())
        src = open(os.path.join(ROOT, "sources", p.lower() + ".py"), encoding="utf-8").read() \
            if os.path.exists(os.path.join(ROOT, "sources", p.lower() + ".py")) else ""
        for helper in ("_faulio", "_netflix_client", "generic"):
            if helper in src:
                fs.append("sources/%s.py" % helper)
    return fs


def merge3(base, ours, theirs, conflict=None):
    """ours = main now, theirs = run output. Keys the run changed vs base win unless main changed them too."""
    if not isinstance(ours, dict) or not isinstance(theirs, dict):
        return theirs if theirs != base else ours
    base = base if isinstance(base, dict) else {}
    out = dict(ours)
    for k, v in theirs.items():
        if base.get(k) == v:
            continue  # run did not touch it
        if k in ours and ours[k] != base.get(k) and ours[k] != v:
            out[k] = conflict(k, ours[k], v) if conflict else ours[k]
        elif k not in ours and k in base:
            continue  # removed on main after the run started
        else:
            out[k] = v
    return out


def newer_ts(_k, a, b):
    return b if (b or {}).get("ts", 0) > (a or {}).get("ts", 0) else a


def main():
    art, sha = sys.argv[1], sys.argv[2]
    head = git("rev-parse", "HEAD").strip()
    plats = sorted({f[:-5] for f in os.listdir(os.path.join(art, "status")) if f.endswith(".json")}
                   if os.path.isdir(os.path.join(art, "status")) else [])
    from run import build_index
    for p in plats:
        changed_code = git("diff", "--name-only", sha, head, "--", *code_files(p)).split()
        if changed_code:
            print("%s: SKIPPED, parser changed on main since %s: %s" % (p, sha[:8], changed_code))
            continue
        # data files
        ddir = os.path.join(art, "data", p)
        base_blobs = {}
        for line in git("ls-tree", "-r", sha, "--", "data/%s/" % p).splitlines():
            meta, path = line.split("\t", 1)
            base_blobs[path] = meta.split()[2]
        files = sorted(f for f in os.listdir(ddir) if f.endswith(".json") and f != "index.json") if os.path.isdir(ddir) else []
        paths = [os.path.join(ddir, f) for f in files]
        hashes = git("hash-object", "--stdin-paths", inp="\n".join(paths) + "\n").split() if paths else []
        applied = kept = 0
        for f, path, h in zip(files, paths, hashes):
            rel = "data/%s/%s" % (p, f)
            if base_blobs.get(rel) == h:
                continue  # unchanged by this run
            dst = os.path.join(ROOT, rel)
            if rel in base_blobs and not os.path.exists(dst):
                kept += 1
                continue  # deleted on main after the run started
            if os.path.exists(dst):
                cur, new = load(dst) or {}, load(path) or {}
                cur_changed = git("hash-object", dst).strip() != base_blobs.get(rel)
                if cur_changed and (cur.get("fetched_at") or "") > (new.get("fetched_at") or ""):
                    kept += 1
                    continue
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(path, dst)
            applied += 1
        # state
        sp = "state/%s.json" % p
        theirs = load(os.path.join(art, sp))
        if theirs is not None:
            base, ours = base_json(sha, sp) or {}, load(os.path.join(ROOT, sp)) or {}
            merged = dict(ours) if ours else dict(theirs)
            merged["titles"] = merge3(base.get("titles") or {}, ours.get("titles") or {}, theirs.get("titles") or {}, newer_ts)
            if (theirs.get("listed_at") or "") >= (ours.get("listed_at") or ""):
                for k in ("catalog", "listed_at", "list_version"):
                    if k in theirs:
                        merged[k] = theirs[k]
            for k, v in theirs.items():
                if k not in merged:
                    merged[k] = v
            json.dump(merged, open(os.path.join(ROOT, sp), "w", encoding="utf-8"), ensure_ascii=False)
        for f in os.listdir(os.path.join(art, "state")) if os.path.isdir(os.path.join(art, "state")) else []:
            if f.startswith(p + ".") and f != p + ".json" and f.endswith(".json"):
                rel = "state/" + f
                m = merge3(base_json(sha, rel), load(os.path.join(ROOT, rel)), load(os.path.join(art, rel)))
                if m is not None:
                    json.dump(m, open(os.path.join(ROOT, rel), "w", encoding="utf-8"), ensure_ascii=False, sort_keys=True)
        shutil.copyfile(os.path.join(art, "status", p + ".json"), os.path.join(ROOT, "status", p + ".json"))
        n = build_index(p)
        st = load(os.path.join(ROOT, "status", p + ".json"))
        st["titles_total"] = n
        json.dump(st, open(os.path.join(ROOT, "status", p + ".json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("%s: applied %d changed files, kept %d newer/deleted on main" % (p, applied, kept))


if __name__ == "__main__":
    main()
