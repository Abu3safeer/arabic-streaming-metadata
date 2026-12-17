#!/usr/bin/env python3
"""Incremental scraper runner for one platform.

  python run.py --platform NF [--max 150] [--budget-min 40] [--refresh-days 14] [--relist-days 3]

state/<CODE>.json keeps the cached catalog and per-title fetch info; only new titles, titles whose
sitemap lastmod changed, and titles older than --refresh-days are fetched, at most --max per run.

Saved data is never replaced by the result of a half-failed run:
- a failed listing only adds titles to the cached catalog, and the platform is listed again next run;
- a failed fetch keeps the saved file (error); so does a result that lost a field or many episodes compared with the saved
  file ("held"), until HOLD_LIMIT fetches on different days in a row agree that something is gone;
- 25 blocked answers (HTTP 403/451) in a row stop the platform for this run.
"""
import argparse
import datetime as dt
import hashlib
import json
import logging
import os
import re
import sys
import time
import traceback
from concurrent.futures import ThreadPoolExecutor, as_completed

ROOT = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT)
from sources import PLATFORMS, get_source  # noqa: E402

log = logging.getLogger("meta")
HOLD_LIMIT = 3  # a poorer result is accepted on this attempt in a row
BLOCKED = re.compile(r"HTTP (403|451)\b")


def now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def load(p, default):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(p, obj, indent=None):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=indent, sort_keys=False)
        f.write("\n")
    os.replace(tmp, p)


def safe(tid):
    return re.sub(r"[^0-9A-Za-z._-]+", "_", tid)[:120]


def losses(old, new):
    """What `new` lost compared with the saved title: names of emptied fields, and 'episodes' when over 20% are gone.
    Small drops (a few expired episodes) are normal and not reported."""
    out = []
    for k in ("title", "description"):
        for lang in ("ar", "en"):
            if (old.get(k) or {}).get(lang) and not (new.get(k) or {}).get(lang):
                out.append("%s.%s" % (k, lang))
    out += [k for k in ("poster", "year", "genres", "cast", "crew") if old.get(k) and not new.get(k)]
    a, b = (sum(len(s.get("episodes") or []) for s in t.get("seasons") or []) for t in (old, new))
    if a - b > max(1, a * 0.2) or (a and not b):
        out.append("episodes %d->%d" % (a, b))
    return out


def build_index(code):
    d = os.path.join(ROOT, "data", code)
    items = []
    for fn in sorted(os.listdir(d)) if os.path.isdir(d) else []:
        if not fn.endswith(".json") or fn == "index.json":
            continue
        t = load(os.path.join(d, fn), None)
        if not t:
            continue
        items.append({"id": t["id"], "file": fn, "type": t.get("type"), "title_ar": t["title"].get("ar"),
                      "title_en": t["title"].get("en"), "url": t.get("url"), "poster": t.get("poster"),
                      "seasons": t.get("seasons_count"), "episodes": t.get("episodes_count"),
                      "updated": t.get("fetched_at")})
    save(os.path.join(d, "index.json"), {"platform": code, "name": PLATFORMS.get(code), "count": len(items),
                                          "generated": now(), "titles": items}, indent=1)
    return len(items)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", required=True)
    ap.add_argument("--max", type=int, default=1000000)
    ap.add_argument("--budget-min", type=float, default=48)
    ap.add_argument("--refresh-days", type=float, default=14)
    ap.add_argument("--relist-days", type=float, default=3)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    code, t0 = a.platform.upper(), time.time()
    sp, stp = os.path.join(ROOT, "state", code + ".json"), os.path.join(ROOT, "status", code + ".json")
    state = load(sp, {"catalog": [], "listed_at": None, "titles": {}})
    orig_titles = json.loads(json.dumps(state["titles"]))
    status = {"platform": code, "name": PLATFORMS.get(code), "started_at": now(),
              "runner": "github-actions" if os.environ.get("GITHUB_ACTIONS") else "local",
              "ok": False, "error": None, "catalog": len(state["catalog"]), "fetched": 0, "changed": 0,
              "unavailable": 0, "failed": 0, "held": 0, "errors_sample": [], "held_sample": []}
    problems = []  # reasons why this run is not ok although titles may have been fetched
    try:
        src = get_source(code)
        listed_at = state.get("listed_at")
        stale = not listed_at or (dt.datetime.now(dt.timezone.utc) - dt.datetime.fromisoformat(listed_at)).days >= a.relist_days
        lv = getattr(src, "LIST_VERSION", None)  # a source bumps this when its discovery logic changed -> relist now
        if lv and state.get("list_version") != lv:
            stale = True
        if stale or not state["catalog"]:
            cat, truncated, list_error = [], False, None
            try:
                for item in src.list_titles():
                    cat.append(list(item))
                    if time.time() - t0 > a.budget_min * 60 * 0.4:
                        log.warning("listing stopped by time budget at %d titles", len(cat))
                        truncated = True
                        break
            except Exception as e:  # noqa: BLE001
                if not cat and not state["catalog"]:
                    raise
                list_error = "%s: %s" % (type(e).__name__, str(e)[:200])
            if not cat and not list_error and state["catalog"]:
                list_error = "0 titles returned"
            if list_error:
                # incomplete list: take what is new in it, drop nothing, and leave listed_at so the next run lists again
                log.warning("%s listing failed after %d titles, cached catalog kept: %s", code, len(cat), list_error)
                problems.append("listing failed: " + list_error)
                merged = {c[0]: c for c in state["catalog"]}
                merged.update((c[0], c) for c in cat)
                state["catalog"] = list(merged.values())
            elif cat:
                if not truncated and len(cat) < len(state["catalog"]) * 0.5:
                    log.warning("%s catalog shrank from %d to %d titles", code, len(state["catalog"]), len(cat))
                if truncated:  # keep previously listed titles the partial listing did not reach
                    have = {c[0] for c in cat}
                    cat += [c for c in state["catalog"] if c[0] not in have]
                state["catalog"], state["listed_at"] = cat, now()
                if lv and not truncated:
                    state["list_version"] = lv
            elif not state["catalog"]:
                raise RuntimeError("catalog listing returned 0 titles")
        status["catalog"] = len(state["catalog"])
        log.info("%s catalog: %d titles", code, len(state["catalog"]))
        titles = state["titles"]
        cutoff = time.time() - a.refresh_days * 86400

        schema = getattr(src, "SCHEMA", 1)

        def prio(item):
            tid, url, lastmod = item
            s = titles.get(tid)
            if not s:
                return (0, 0)
            if lastmod and s.get("lastmod") != lastmod:
                return (1, 0)
            if s.get("v", 1) != schema and s.get("status") == "ok":
                return (2, s.get("ts", 0))  # fetched by older parser version: refresh after new titles
            if s.get("ts", 0) < cutoff:
                return (3, s.get("ts", 0))
            return None

        todo = sorted([(p, it) for it in state["catalog"] for p in [prio(it)] if p is not None], key=lambda x: x[0])
        todo = [it for _, it in todo]
        log.info("%s: %d candidate titles, fetching up to %d available ones", code, len(todo), a.max)

        def work(item):
            tid, url, lastmod = item
            if time.time() - t0 > a.budget_min * 60:
                return tid, lastmod, "skipped", None
            try:
                return tid, lastmod, "ok", src.fetch_title(tid, url)
            except Exception as e:  # noqa: BLE001
                return tid, lastmod, "error", "%s: %s" % (type(e).__name__, str(e)[:200])

        consecutive_err = blocked_run = 0

        def results():
            nonlocal todo
            with ThreadPoolExecutor(a.workers) as ex:
                i = 0
                while True:
                    if status["fetched"] >= a.max or time.time() - t0 > a.budget_min * 60 or i >= a.max * 6:
                        return
                    if hasattr(src, "pop_new"):  # BFS-style discovery (titles found on fetched pages)
                        known = {c[0] for c in state["catalog"]}
                        for it in src.pop_new():
                            if it[0] not in known:
                                state["catalog"].append(list(it))
                                todo.append(tuple(it))
                                known.add(it[0])
                    # لا نتجاوز سقف --max: حجم الدفعة لا يتعدى المتبقي من العناوين المطلوبة
                    chunk = todo[i:i + max(1, min(a.workers * 4, a.max - status["fetched"]))]
                    if not chunk:
                        return
                    i += len(chunk)
                    yield from ex.map(work, chunk)

        if True:
            for tid, lastmod, st, res in results():
                if st == "skipped":
                    continue
                if st == "error":
                    status["failed"] += 1
                    consecutive_err += 1
                    if len(status["errors_sample"]) < 5:
                        status["errors_sample"].append("%s: %s" % (tid, res))
                    log.warning("%s %s failed: %s", code, tid, res)
                    # retried after a day (lastmod is stored too, or a changed title would be retried in every round)
                    titles[tid] = {**titles.get(tid, {}), "ts": time.time() - a.refresh_days * 86400 + 86400,
                                   "lastmod": lastmod, "status": "error"}
                    if consecutive_err >= 25 and status["fetched"] == 0:
                        raise RuntimeError("25 consecutive failures, first: %s" % status["errors_sample"][0])
                    blocked_run = blocked_run + 1 if BLOCKED.search(res) else 0
                    if blocked_run >= 25:
                        status["stopped"] = True
                        problems.append("stopped after %d blocked answers in a row, last: %s" % (blocked_run, res))
                        log.warning("%s %s", code, problems[-1])
                        break
                    continue
                consecutive_err = blocked_run = 0
                if res is None:
                    status["unavailable"] += 1
                    titles[tid] = {"ts": time.time(), "lastmod": lastmod, "status": "unavailable"}
                    continue
                fp = os.path.join(ROOT, "data", code, safe(tid) + ".json")
                prev = titles.get(tid, {})
                old = load(fp, None) if prev.get("v", 1) == schema else None  # a new parser may drop things on purpose
                lost = losses(old, res) if old else []
                if lost and prev.get("held", 0) + 1 < HOLD_LIMIT:
                    status["held"] += 1
                    if len(status["held_sample"]) < 5:
                        status["held_sample"].append("%s: lost %s" % (tid, ", ".join(lost)))
                    log.warning("%s %s held, saved file kept: lost %s", code, tid, ", ".join(lost))
                    titles[tid] = {**prev, "ts": time.time() - a.refresh_days * 86400 + 86400, "lastmod": lastmod,
                                   "status": "ok", "v": schema, "held": prev.get("held", 0) + 1}
                    continue
                status["fetched"] += 1
                body = json.dumps({k: v for k, v in res.items() if k != "fetched_at"}, ensure_ascii=False, sort_keys=True)
                h = hashlib.sha1(body.encode()).hexdigest()[:16]
                if prev.get("hash") != h or not os.path.exists(fp):
                    res["fetched_at"] = now()
                    save(fp, res, indent=1)
                    status["changed"] += 1
                titles[tid] = {"ts": time.time(), "lastmod": lastmod, "hash": h, "status": "ok", "v": schema}
        status["remaining"] = sum(1 for it in state["catalog"] if (prio(it) or (9,))[0] <= 2)
        status["ok"] = status["fetched"] > 0 or status["failed"] == 0
        if status["fetched"] == 0 and status["failed"]:
            status["error"] = "all fetches failed"
        if problems:
            status["ok"], status["error"] = False, "; ".join(problems)
    except Exception as e:  # noqa: BLE001
        status["error"] = "%s: %s" % (type(e).__name__, str(e)[:300])
        log.error("%s failed: %s\n%s", code, e, traceback.format_exc())
    finally:
        if status["fetched"] == 0 and status["unavailable"] >= 20:
            # everything "unavailable" and nothing fetched = blocked/geo-filtered runner, not real removals
            log.warning("%s: %d unavailable, 0 fetched - not persisting unavailable marks", code, status["unavailable"])
            state["titles"] = orig_titles
            status["error"] = status["error"] or "every title unavailable from this runner (geo-blocked?)"
            status["ok"] = False
        save(sp, state)
        status["titles_total"] = build_index(code)
        status["finished_at"] = now()
        status["duration_s"] = int(time.time() - t0)
        save(stp, status, indent=1)
        log.info("status: %s", json.dumps(status, ensure_ascii=False))


if __name__ == "__main__":
    main()
