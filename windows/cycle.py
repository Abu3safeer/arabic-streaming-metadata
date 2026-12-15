#!/usr/bin/env python3
"""One full scrape cycle for the maintainer's Windows PC (home PC, Kuwaiti IP; SA works too). Replaces the GitHub Actions scrape + commit jobs.

  python windows/cycle.py                 full cycle: pull -> scrape all platforms -> post-process -> commit -> push
  --platforms NF,AMZN                     only these platforms (default: all)
  --budget-min 40                         time budget per platform per round (run.py --budget-min)
  --max N                                 cap titles per platform per round (run.py --max), for tests
  --rounds 4 --max-hours 5                keep re-running platforms that still have a queue, until time is up
  --parallel 6                            platforms scraped at the same time
  --no-pull / --no-push                   skip git pull / git push (dry runs)
  --skip-if-recent-hours 6                exit quietly if a cycle finished OK in the last N hours (used by the scheduled task)

Pipeline = the old workflow: scrape (per platform) -> drop output that only looks geo-blocked -> dedupe_amzn.py ->
apply_boxshots.py -> postfix.py -> build_readme.py -> build_site.py -> commit "data: update ..." -> push (retry, merge on
top of a newer main). Scraping runs inside the same working tree, so merge_run.py (artifact merge) is not needed.
All paths are relative to the repository root; works on Windows and Linux. Only one cycle runs at a time (lock file).
"""
import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
LOGS = os.path.join(ROOT, "logs")
LOCK = os.path.join(LOGS, "cycle.lock")
LAST = os.path.join(LOGS, "last_run.json")
REQ_HASH = os.path.join(LOGS, "requirements.sha1")
MARKER = os.path.join(ROOT, "windows", "last-run.json")  # tiny tracked file: proves pushes work, shows which PC ran last
STALE_LOCK_S = 20 * 60  # heartbeat is touched every 30 s; a lock older than this belongs to a dead run
KEEP_LOG_DIRS = 20
BRANCH = "main"

# slow / big catalogs first so they start immediately
PLATFORMS = ["AMZN", "NF", "APTV", "OSN", "TOD", "VIU", "STARZ", "WCHT", "NP", "YANGO", "SHAHID", "DSNP", "STC",
             "ORBIT", "SHA", "MRYA", "OULA", "DP", "ARBY", "HP"]
POST_STEPS = ["dedupe_amzn.py", "apply_boxshots.py", "postfix.py", "build_readme.py", "build_site.py"]
BLOCKED_HTTP = re.compile(r"HTTP (403|451)\b|Forbidden|geo|not available in your (region|country)", re.I)

GIT_LOCK = threading.Lock()
NOWIN = getattr(subprocess, "CREATE_NO_WINDOW", 0)  # no console windows popping up when run by the scheduled task
LOGF = None


def now_local():
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def log(msg):
    line = "%s %s" % (dt.datetime.now().strftime("%H:%M:%S"), msg)
    try:
        print(line, flush=True)
    except Exception:  # noqa: BLE001  (console without UTF-8)
        pass
    if LOGF:
        LOGF.write(line + "\n")
        LOGF.flush()


def load(p, default=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def save(p, obj):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    os.replace(tmp, p)


def find_git():
    g = shutil.which("git")
    if g:
        return g
    for p in (r"C:\Program Files\Git\cmd\git.exe", r"C:\Program Files (x86)\Git\cmd\git.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Programs\Git\cmd\git.exe")):
        if os.path.exists(p):
            return p
    return "git"


GIT = find_git()


def git(*args, timeout=900, check=False):
    with GIT_LOCK:
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        r = subprocess.run([GIT, *args], cwd=ROOT, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, env=env, creationflags=NOWIN)
    if check and r.returncode:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), (r.stderr or r.stdout).strip()[:500]))
    return r


# ---------------------------------------------------------------- lock
class Lock:
    def __init__(self):
        self.held = False
        self.stop = threading.Event()

    def acquire(self):
        os.makedirs(LOGS, exist_ok=True)
        for _ in range(2):
            try:
                fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, ("%d %s" % (os.getpid(), now_local())).encode())
                os.close(fd)
                self.held = True
                threading.Thread(target=self._beat, daemon=True).start()
                return True
            except FileExistsError:
                try:
                    age = time.time() - os.path.getmtime(LOCK)
                except OSError:
                    continue
                if age < STALE_LOCK_S:
                    return False
                try:
                    os.remove(LOCK)  # dead run
                except OSError:
                    return False
        return False

    def _beat(self):
        while not self.stop.wait(30):
            try:
                os.utime(LOCK, None)
            except OSError:
                pass

    def release(self):
        self.stop.set()
        if self.held:
            try:
                os.remove(LOCK)
            except OSError:
                pass
            self.held = False


# ---------------------------------------------------------------- helpers
def wait_network(max_s=600):
    t0 = time.time()
    while True:
        try:
            socket.create_connection(("github.com", 443), 8).close()
            return True
        except OSError:
            if time.time() - t0 > max_s:
                return False
            time.sleep(15)


def rotate_logs():
    dirs = sorted(d for d in glob.glob(os.path.join(LOGS, "20*")) if os.path.isdir(d))
    for d in dirs[:-KEEP_LOG_DIRS]:
        shutil.rmtree(d, ignore_errors=True)


def run_py(script, *args, logfile=None, timeout=3600):
    cmd = [sys.executable, os.path.join(ROOT, script), *args]
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    out = open(logfile, "a", encoding="utf-8", errors="replace") if logfile else subprocess.DEVNULL
    try:
        p = subprocess.Popen(cmd, cwd=ROOT, stdout=out, stderr=subprocess.STDOUT, env=env, creationflags=NOWIN)
        try:
            return p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            p.kill()
            return -9
    finally:
        if logfile:
            out.close()


def configure_git():
    for k, v in (("core.autocrlf", "input"), ("core.longpaths", "true"), ("core.preloadindex", "true"),
                 ("core.untrackedCache", "true"), ("http.postBuffer", "524288000"), ("gc.auto", "0"),
                 ("user.name", "metadata-bot"), ("user.email", "41898282+github-actions[bot]@users.noreply.github.com"),
                 ("pull.rebase", "false")):
        git("config", k, v)


def commit_all(msg):
    git("add", "-A")
    if git("diff", "--cached", "--quiet").returncode == 0:
        return False
    r = git("commit", "-q", "-m", msg)
    return r.returncode == 0


def head():
    return git("rev-parse", "HEAD").stdout.strip()


def merge_remote():
    """Bring in origin/main. Only this PC writes data, so on any data conflict our side wins (-X ours)."""
    f = git("fetch", "-q", "origin", BRANCH, timeout=1800)
    if f.returncode:
        log("git fetch failed: %s" % (f.stderr or f.stdout).strip()[:300])
        return False
    if git("merge-base", "--is-ancestor", "origin/" + BRANCH, "HEAD").returncode == 0:
        return True  # nothing new on the remote
    m = git("merge", "-q", "-X", "ours", "--no-edit", "origin/" + BRANCH)
    if m.returncode:
        log("git merge failed, aborting it: %s" % (m.stderr or m.stdout).strip()[:300])
        git("merge", "--abort")
        return False
    return True


def sync(a):
    """git pull (+ pip install when requirements changed). Returns True if scripts in windows/ changed."""
    configure_git()
    if commit_all("data: resume (unfinished earlier cycle)"):
        log("committed leftovers of an earlier unfinished cycle")
    before = head()
    if a.no_pull:
        log("pull skipped (--no-pull)")
    elif merge_remote():
        log("pulled: %s -> %s" % (before[:8], head()[:8]))
    after = head()
    changed = git("diff", "--name-only", before, after).stdout.split() if before != after else []
    req = os.path.join(ROOT, "requirements.txt")
    import hashlib
    h = hashlib.sha1(open(req, "rb").read()).hexdigest() if os.path.exists(req) else ""
    if h != (open(REQ_HASH).read().strip() if os.path.exists(REQ_HASH) else ""):
        log("installing requirements")
        rc = subprocess.call([sys.executable, "-m", "pip", "install", "-q", "-r", req], cwd=ROOT, creationflags=NOWIN,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if rc == 0:
            open(REQ_HASH, "w").write(h)
        else:
            log("WARNING: pip install failed (%s)" % rc)
    return any(c.startswith("windows/") and not c.endswith(".json") for c in changed)


def looks_blocked(s):
    if not s:
        return True  # crashed before writing a status
    err, samples = s.get("error") or "", s.get("errors_sample") or []
    if s.get("fetched"):
        return False
    return ("geo-blocked" in err
            or bool(samples and all(BLOCKED_HTTP.search(x) for x in samples))
            or bool(err and err != "all fetches failed" and not s.get("failed") and not s.get("unavailable")))


def revert_platform(p):
    """Same as the workflow's 'drop output only when blocked': put the platform's files back to the last commit."""
    git("checkout", "HEAD", "--", "data/" + p)
    git("clean", "-fdq", "--", "data/" + p)
    paths = ["state/%s.json" % p, "status/%s.json" % p] + [os.path.relpath(f, ROOT).replace(os.sep, "/")
                                                          for f in glob.glob(os.path.join(ROOT, "state", p + ".*.json"))]
    for f in paths:
        if git("cat-file", "-e", "HEAD:" + f).returncode == 0:
            git("checkout", "HEAD", "--", f)
        elif os.path.exists(os.path.join(ROOT, f)):
            os.remove(os.path.join(ROOT, f))


def scrape_one(p, a, rnd, logdir):
    t0, started = time.time(), dt.datetime.now(dt.timezone.utc)
    lf = os.path.join(logdir, "%s.log" % p)
    args = ["--platform", p, "--workers", str(a.workers), "--budget-min", str(a.budget_min)]
    if a.max:
        args += ["--max", str(a.max)]
    log("[%s] start (round %d)" % (p, rnd))
    rc = run_py("run.py", *args, logfile=lf, timeout=int(a.budget_min * 60 + 25 * 60))
    s = load(os.path.join(ROOT, "status", p + ".json"), {}) or {}
    if (s.get("started_at") or "") < started.replace(microsecond=0).isoformat():
        s = {}  # leftover status of an older run
    res = {"rc": rc, "blocked": False}
    if looks_blocked(s):
        res["blocked"] = True
        log("[%s] output looks blocked/crashed (rc=%s, error=%s): previous data kept" % (p, rc, s.get("error")))
        revert_platform(p)
        s = load(os.path.join(ROOT, "status", p + ".json"), {}) or {}
        res["kept_old"] = True
    for k in ("ok", "error", "catalog", "fetched", "changed", "unavailable", "failed", "remaining", "titles_total"):
        res[k] = s.get(k)
    res["seconds"] = int(time.time() - t0)
    log("[%s] done: fetched=%s changed=%s failed=%s remaining=%s total=%s %s" % (
        p, res["fetched"], res["changed"], res["failed"], res["remaining"], res["titles_total"],
        "(BLOCKED, old data kept)" if res["blocked"] else ""))
    return p, res


def post_process(logdir):
    failed = []
    for sc in POST_STEPS:
        rc = run_py(sc, logfile=os.path.join(logdir, "post.log"), timeout=1800)
        log("post: %s -> %s" % (sc, "ok" if rc == 0 else "FAILED rc=%s" % rc))
        if rc:
            failed.append(sc)
    return failed


def commit_and_push(a, logdir, summary):
    save(MARKER, {"host": socket.gethostname(), "last_cycle": now_local(), "runner": "windows-home-pc"})
    msg = "data: update %s UTC" % dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M")
    git("add", "-A", "--", "data", "state", "status", "README.md", "site", "windows/last-run.json")
    if git("diff", "--cached", "--quiet").returncode != 0:
        git("commit", "-q", "-m", msg, check=True)
        log("committed: %s" % msg)
    else:
        log("nothing new to commit")
    summary["commit"] = head()[:8]
    if a.no_push:
        log("push skipped (--no-push)")
        return True
    for i in range(1, 7):
        if git("rev-list", "--count", "origin/%s..HEAD" % BRANCH).stdout.strip() == "0":
            log("nothing to push")
            return True
        r = git("push", "origin", "HEAD:" + BRANCH, timeout=1800)
        if r.returncode == 0:
            log("pushed %s" % head()[:8])
            summary["pushed"] = True
            return True
        log("push failed (try %d): %s" % (i, (r.stderr or r.stdout).strip()[-300:]))
        if merge_remote():  # main moved: merge it, rebuild generated files on top, try again
            post_process(logdir)
            git("add", "-A", "--", "data", "state", "status", "README.md", "site")
            if git("diff", "--cached", "--quiet").returncode != 0:
                git("commit", "-q", "-m", msg)
        time.sleep(min(i * 20, 90))
    return False


# ---------------------------------------------------------------- main
def main():
    global LOGF
    ap = argparse.ArgumentParser()
    ap.add_argument("--platforms", default="")
    ap.add_argument("--budget-min", type=float, default=40)
    ap.add_argument("--max", type=int, default=0)
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--max-hours", type=float, default=5)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--no-pull", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    ap.add_argument("--skip-if-recent-hours", type=float, default=0)
    ap.add_argument("--no-reexec", action="store_true")
    a = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    os.makedirs(LOGS, exist_ok=True)
    last = load(LAST, {}) or {}
    if a.skip_if_recent_hours and last.get("result") in ("ok", "partial") and last.get("finished"):
        try:
            age = (dt.datetime.now().astimezone() - dt.datetime.fromisoformat(last["finished"])).total_seconds() / 3600
            if age < a.skip_if_recent_hours:
                msg = "skipped: last cycle finished %.1f h ago (< %s h)" % (age, a.skip_if_recent_hours)
                print(msg)
                with open(os.path.join(LOGS, "skips.log"), "a", encoding="utf-8") as sf:
                    sf.write("%s %s\n" % (now_local(), msg))
                return 0
        except ValueError:
            pass
    lock = Lock()
    if not lock.acquire():
        print("another cycle is already running (lock %s) - exiting" % LOCK)
        return 0
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    logdir = os.path.join(LOGS, stamp)
    os.makedirs(logdir, exist_ok=True)
    LOGF = open(os.path.join(logdir, "cycle.log"), "a", encoding="utf-8")
    summary = {"started": now_local(), "finished": None, "result": "running", "host": socket.gethostname(),
               "log_dir": logdir, "platforms": {}, "pushed": False, "commit": None, "rounds": 0, "error": None}
    save(LAST, summary)
    deadline = time.time() + a.max_hours * 3600
    try:
        rotate_logs()
        log("cycle start, python %s, git %s, repo %s" % (sys.version.split()[0], GIT, ROOT))
        if not a.no_pull and not a.no_push and not wait_network():
            raise RuntimeError("no internet connection (github.com unreachable for 10 minutes)")
        if sync(a) and not a.no_reexec:
            log("scripts in windows/ were updated by the pull: restarting the cycle with the new code")
            lock.release()
            LOGF.close()
            LOGF = None
            return subprocess.call([sys.executable, os.path.join(HERE, "cycle.py"), *sys.argv[1:], "--no-reexec"],
                                   creationflags=NOWIN)
        wanted = [p.strip().upper() for p in a.platforms.split(",") if p.strip()] or PLATFORMS
        todo, rnd = list(wanted), 0
        while todo and rnd < a.rounds:
            if rnd and time.time() + a.budget_min * 60 > deadline:
                log("time limit reached, no new round")
                break
            rnd += 1
            summary["rounds"] = rnd
            log("=== round %d: %s" % (rnd, ", ".join(todo)))
            os.environ["INTERVAL_SCALE"] = "0.5" if rnd > 1 else "1"
            if rnd > 1:
                commit_all("data: resume")
            with ThreadPoolExecutor(max(1, a.parallel)) as ex:
                results = list(ex.map(lambda p: scrape_one(p, a, rnd, logdir), todo))
            for p, res in results:
                summary["platforms"][p] = res
            failed_steps = post_process(logdir)
            if failed_steps:
                summary["error"] = "post-process failed: " + ", ".join(failed_steps)
            ok_push = commit_and_push(a, logdir, summary)
            save(LAST, summary)
            if not ok_push:
                summary["error"] = "push failed"
                break
            todo = [p for p, r in results if (r.get("remaining") or 0) > 0 and (r.get("fetched") or 0) > 0
                    and not r.get("blocked")]
        bad = [p for p, r in summary["platforms"].items() if r.get("blocked") or not r.get("ok")]
        summary["result"] = "failed" if summary["error"] == "push failed" else ("partial" if bad or summary["error"] else "ok")
        if a.no_push and summary["result"] == "ok":
            summary["result"] = "ok"
    except Exception as e:  # noqa: BLE001
        summary["result"], summary["error"] = "failed", "%s: %s" % (type(e).__name__, e)
        log("CYCLE FAILED: %s" % summary["error"])
    finally:
        summary["finished"] = now_local()
        save(LAST, summary)
        log("cycle end: %s (rounds=%s, pushed=%s)" % (summary["result"], summary["rounds"], summary["pushed"]))
        if LOGF:
            LOGF.close()
        lock.release()
    return 0 if summary["result"] in ("ok", "partial") else 1


if __name__ == "__main__":
    sys.exit(main())
