#!/usr/bin/env python3
"""DeepSeek agent that keeps the data up to date from GitHub Actions when the maintainer's machines are off.

  python agent/agent.py --event schedule            twice a day (cron): fallback scrape when the home PC is not running
  python agent/agent.py --event power --payload f   new POWER releases: make sure each platform title is in data/
  python agent/agent.py --event manual              run by hand (workflow_dispatch)
  --dry-run                                         no scraping, no commit, no push (tests)

The home PC (windows/cycle.py) stays the main scraper. This agent only scrapes when the PC has not finished a cycle
in the last PC_FRESH_HOURS, or for a POWER release whose title is missing. Platforms that GitHub's servers cannot reach
(geo-blocked) are never retried here: they are written to state/pc_pending.json, and the PC clears them on its next run,
so nothing is fetched twice.

The model only chooses among a few tools; it never runs shell commands, and every commit goes through the same checks
as the PC cycle (post-processing, index must match the files). The API key comes from the DEEPINFRA_API_KEY secret and
is never written to the log or the repository.
"""
import argparse
import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "windows"))
os.environ.setdefault("CYCLE_RUNNER", "github-actions")
import cycle  # noqa: E402  (the PC cycle: same git helpers, post-processing and publish checks)

PENDING = os.path.join(ROOT, "state", "pc_pending.json")
POWERQ = os.path.join(ROOT, "state", "power_queue.json")
REPORT = os.path.join(ROOT, "status", "agent.json")
PC_MARKER = os.path.join(ROOT, "windows", "last-run.json")

PC_FRESH_HOURS = 26          # the PC runs daily at 04:00; a cycle newer than this means the PC is alive
GITHUB_BLOCKED = {"AMZN", "NF", "OSN"}   # measured: wrong territory / geo-blocked from GitHub's US servers
MODEL = os.environ.get("AGENT_MODEL", "deepseek-ai/DeepSeek-V4.1-Flash-1214")
BASE = os.environ.get("DEEPINFRA_BASE_URL", "https://api.deepinfra.com/v1/openai").rstrip("/")
MAX_STEPS = 30
MAX_TOKENS_RUN = 400_000     # prompt + completion tokens per run (cost cap)
DEADLINE_MIN = 270           # GitHub job limit is 300 min
MAX_BUDGET_MIN = 40

# platform names as POWER's NFO writes them -> repository codes
NFO_PLATFORM = {"NETFLIX": "NF", "SHAHID": "SHAHID", "OSN": "OSN", "OSN+": "OSN", "ORBIT NOW": "ORBIT", "ORBIT": "ORBIT",
                "WIDEKHALIJI": "WK", "WIDE KHALIJI": "WK", "YANGO PLAY": "YANGO", "YANGO": "YANGO", "VIU": "VIU",
                "DISNEY+": "DSNP", "DISNEY PLUS": "DSNP", "DISNEYPLUS": "DSNP", "AMAZON": "AMZN", "PRIME VIDEO": "AMZN",
                "AMAZON PRIME": "AMZN", "AMAZON PRIME VIDEO": "AMZN", "STARZPLAY": "STARZ", "STARZ": "STARZ",
                "DUBAI PLUS": "DP", "DUBAIPLUS": "DP", "WATCH IT": "WCHT", "WATCHIT": "WCHT", "APPLE TV+": "APTV",
                "APPLE TV": "APTV", "APPLETV": "APTV", "TOD": "TOD", "STC TV": "STC", "STC": "STC", "STCTV": "STC",
                "OULA": "OULA", "ALOULA": "OULA", "ALARBYPLUS": "ARBY", "ALARABYPLUS": "ARBY", "HILALPLAY": "HP",
                "MARAYA": "MRYA", "NOORPLAY": "NP", "SHASHA": "SHA"}

STEPS_LOG = []


def utcnow():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0)


def say(msg):
    line = "%s %s" % (utcnow().strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    STEPS_LOG.append(line)


load, save = cycle.load, cycle.save


# ---------------------------------------------------------------- facts
def pc_state():
    m = load(PC_MARKER, {}) or {}
    last = m.get("last_cycle")
    age = None
    if last:
        try:
            age = (utcnow() - dt.datetime.fromisoformat(last)).total_seconds() / 3600
        except ValueError:
            pass
    return {"last_cycle": last, "hours_ago": round(age, 1) if age is not None else None,
            "alive": age is not None and age < PC_FRESH_HOURS}


def platform_status():
    out = {}
    for p in cycle.PLATFORMS:
        s = load(os.path.join(ROOT, "status", p + ".json"), {}) or {}
        out[p] = {k: s.get(k) for k in ("ok", "blocked", "finished_at", "last_attempt", "error", "remaining",
                                        "titles_total") if s.get(k) not in (None, "")}
    return out


def norm_platform(name):
    n = (name or "").strip().upper()
    if n in cycle.PLATFORMS:
        return n
    return NFO_PLATFORM.get(n)


def find_title(platform, source_id):
    """Is POWER's SOURCE ID one of the published titles? Ids are compared as written, as a path segment, and against
    the title's url (POWER often writes 'series/<slug>/<id>' where the repository keeps '<id>')."""
    sid = (source_id or "").strip().strip("/")
    if not sid:
        return None
    by_id, by_num, urls = _index_maps(platform)
    cands = {sid, sid.replace("/", "-")} | set(re.split(r"[/?&=]", sid))
    for part in re.split(r"[/?&=]", sid):  # stc tv writes base64 urls: ".../ProgramAvailability/<number>"
        if len(part) > 20 and re.fullmatch(r"[A-Za-z0-9+_-]+", part):
            try:
                cands |= set(re.findall(r"\d{6,}", base64.b64decode(part.rstrip("D") + "==", altchars=b"-_").decode("latin-1")))
            except ValueError:
                pass
    nums = {n for c in cands for n in re.findall(r"\d{5,}", c)}
    for c in cands:
        if c in by_id:
            return by_id[c]
    for n in nums:
        if n in by_num:
            return by_num[n]
    low = urllib.parse.unquote(sid).lower()
    for url, rec in urls:  # e.g. disney+ 'entity-<uuid>', apple 'slug/umc.cmc...', alaraby 'shows/<slug>'
        if low in url:
            return rec
    return None


_MAPS = {}


def _index_maps(platform):
    """id -> title and digits-of-id -> title for data/<P>/index.json (cached per run)."""
    if platform not in _MAPS:
        idx = load(os.path.join(ROOT, "data", platform, "index.json"), {}) or {}
        by_id, by_num, urls = {}, {}, []
        for t in idx.get("titles") or []:
            tid = str(t.get("id") or "")
            if not tid:
                continue
            rec = {"id": tid, "file": "data/%s/%s" % (platform, t.get("file")), "title_ar": t.get("title_ar"),
                   "title_en": t.get("title_en")}
            by_id[tid] = rec
            for n in re.findall(r"\d{5,}", tid):
                by_num.setdefault(n, rec)
            urls.append((urllib.parse.unquote(t.get("url") or "").lower(), rec))
        _MAPS[platform] = (by_id, by_num, urls)
    return _MAPS[platform]


# ---------------------------------------------------------------- ledgers
def pending_add(platform, source_id, reason, title=None):
    d = load(PENDING, {}) or {}
    items = d.setdefault("items", [])
    key = (platform, source_id or "")
    for it in items:
        if (it["platform"], it.get("source_id") or "") == key:
            it["reason"], it["last_seen"] = reason, utcnow().isoformat()
            it["attempts_github"] = it.get("attempts_github", 0) + 1
            break
    else:
        items.append({"platform": platform, "source_id": source_id or "", "title": title, "reason": reason,
                      "since": utcnow().isoformat(), "last_seen": utcnow().isoformat(), "attempts_github": 1})
    d["note"] = ("Work GitHub's servers could not do. The home PC does it on its next cycle and removes the entry; "
                 "the agent does not retry these from GitHub.")
    save(PENDING, d)


def power_set(platform, source_id, **kw):
    q = load(POWERQ, {}) or {}
    items = q.setdefault("items", {})
    k = "%s|%s" % (platform, source_id)
    it = items.setdefault(k, {"platform": platform, "source_id": source_id, "first_seen": utcnow().isoformat()})
    it.update(kw, updated=utcnow().isoformat())
    save(POWERQ, q)
    return it


def power_open():
    q = load(POWERQ, {}) or {}
    return [v for v in (q.get("items") or {}).values() if v.get("state") not in ("found", "pc_pending", "unsupported")]


def ingest_payload(path):
    """repository_dispatch client_payload: {"items": [{"platform": "NETFLIX", "source_id": "81681626", "title": "..."}]}"""
    if not path or not os.path.exists(path):
        return 0
    ev = load(path, {}) or {}
    items = (ev.get("client_payload") or ev).get("items") or []
    n = 0
    for it in items[:500]:
        p = norm_platform(it.get("platform"))
        sid = str(it.get("source_id") or "").strip()
        if not sid:
            continue
        if not p:
            power_set(str(it.get("platform") or "?").upper(), sid, state="unsupported", title=it.get("title"),
                      note="platform not covered by this repository")
            continue
        hit = find_title(p, sid)
        power_set(p, sid, title=it.get("title"), state="found" if hit else "missing", file=hit and hit["file"])
        n += 1
    return n


# ---------------------------------------------------------------- tools for the model
class Run:
    def __init__(self, a):
        self.a = a
        self.t0 = time.time()
        self.scraped = {}
        self.changed = False
        self.report = None

    def minutes_left(self):
        return DEADLINE_MIN - (time.time() - self.t0) / 60

    # each tool returns a JSON-able dict
    def overview(self):
        pend = load(PENDING, {}) or {}
        return {"now_utc": utcnow().isoformat(), "event": self.a.event, "home_pc": pc_state(),
                "github_blocked_platforms": sorted(GITHUB_BLOCKED), "platforms": platform_status(),
                "pc_pending": (pend.get("items") or [])[:60], "power_open": power_open()[:60],
                "minutes_left": int(self.minutes_left()), "already_scraped_this_run": self.scraped}

    def scrape_platform(self, platform, budget_min=30, reason=""):
        p = (platform or "").upper()
        if p not in cycle.PLATFORMS:
            return {"error": "unknown platform"}
        if p in self.scraped:
            return {"error": "already scraped in this run", "result": self.scraped[p]}
        if p in GITHUB_BLOCKED:
            pending_add(p, "", "platform cannot be reached from GitHub (%s)" % (reason or "scheduled refresh"))
            return {"skipped": True, "note": "geo-blocked from GitHub: written to pc_pending for the home PC"}
        b = max(5, min(float(budget_min or 30), MAX_BUDGET_MIN, self.minutes_left() - 25))
        if b < 5:
            return {"error": "not enough time left in this run"}
        if self.a.dry_run:
            self.scraped[p] = {"dry_run": True}
            return self.scraped[p]
        say("scrape %s (budget %d min) - %s" % (p, b, reason))
        cmd = [sys.executable, os.path.join(ROOT, "windows", "cycle.py"), "--platforms", p, "--rounds", "1",
               "--budget-min", str(int(b)), "--no-pull", "--no-push", "--no-reexec", "--parallel", "1"]
        rc = subprocess.call(cmd, cwd=ROOT, timeout=int(b * 60 + 40 * 60))
        _MAPS.pop(p, None)  # the index changed
        last = load(cycle.LAST, {}) or {}
        res = dict((last.get("platforms") or {}).get(p) or {}, cycle_rc=rc, cycle_error=last.get("error"))
        if res.get("blocked"):
            pending_add(p, "", "blocked from GitHub: %s" % (res.get("error") or "no data"))
            res["note"] = "blocked: old data kept, written to pc_pending for the home PC"
        self.scraped[p] = {k: res.get(k) for k in ("ok", "blocked", "fetched", "changed", "failed", "remaining",
                                                    "titles_total", "cycle_rc", "cycle_error", "note")}
        self.changed = True
        return self.scraped[p]

    def check_power(self):
        """Re-check every open POWER release against data/ after scraping."""
        out = []
        for it in power_open():
            hit = find_title(it["platform"], it["source_id"])
            if hit:
                power_set(it["platform"], it["source_id"], state="found", file=hit["file"])
                out.append({"platform": it["platform"], "source_id": it["source_id"], "found": hit["file"]})
            else:
                out.append({"platform": it["platform"], "source_id": it["source_id"], "found": None,
                            "scraped_this_run": it["platform"] in self.scraped,
                            "github_blocked": it["platform"] in GITHUB_BLOCKED})
        return {"releases": out[:80], "open": len(out)}

    def send_to_pc(self, platform, source_id="", reason=""):
        p = (platform or "").upper()
        pending_add(p, source_id, reason or "needs the home PC")
        if source_id:
            power_set(p, source_id, state="pc_pending", note=reason)
        return {"ok": True}

    def finish(self, report_ar):
        self.report = (report_ar or "").strip()[:4000]
        return {"ok": True}


TOOLS = [
    {"type": "function", "function": {"name": "overview", "description": "Current state: home PC freshness, platform "
     "statuses, the PC-pending ledger, open POWER releases, time left.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "scrape_platform", "description": "Scrape one platform from GitHub with the "
     "normal pipeline (new and changed titles first). Geo-blocked platforms are not scraped here: they go to the PC-pending "
     "ledger automatically.", "parameters": {"type": "object", "properties": {
         "platform": {"type": "string"}, "budget_min": {"type": "number", "description": "5-40 minutes"},
         "reason": {"type": "string"}}, "required": ["platform"]}}},
    {"type": "function", "function": {"name": "check_power", "description": "Re-check the open POWER releases against "
     "the published data.", "parameters": {"type": "object", "properties": {}}}},
    {"type": "function", "function": {"name": "send_to_pc", "description": "Record work only the home PC can do (a "
     "platform, or one POWER title) so it is not retried from GitHub.", "parameters": {"type": "object", "properties": {
         "platform": {"type": "string"}, "source_id": {"type": "string"}, "reason": {"type": "string"}},
         "required": ["platform", "reason"]}}},
    {"type": "function", "function": {"name": "finish", "description": "End the run with a short report in Arabic for "
     "the owner (what was updated, what waits for the PC).", "parameters": {"type": "object", "properties": {
         "report_ar": {"type": "string"}}, "required": ["report_ar"]}}},
]

SYSTEM = """You maintain a public dataset of Arabic streaming-platform metadata, running inside GitHub Actions.
Rules:
- The owner's home PC is the main scraper. If home_pc.alive is true and the event is "schedule", do not scrape anything:
  call finish with a one-line report.
- If the home PC is not alive, refresh the platforms that are not geo-blocked from GitHub, most stale first
  (oldest finished_at / last_attempt, or ok=false). Spend the time you have; leave 30 minutes spare.
- For event "power": open POWER releases name a platform and its own title id. If the platform is not geo-blocked,
  scrape that platform once (short budget), then call check_power. Anything still missing on a geo-blocked platform, or
  still missing after a scrape, goes to send_to_pc with a clear reason. Never scrape the same platform twice in one run.
- Never retry from GitHub what is already in pc_pending for the same platform, unless the reason says it was temporary.
- Finish with a short Arabic report (Gulf dialect is fine): what was refreshed, how many titles changed, what waits for
  the PC and why. No keys, URLs of private systems or personal data in the report."""


def chat(messages, usage):
    key = os.environ.get("DEEPINFRA_API_KEY", "")
    body = {"model": MODEL, "messages": messages, "tools": TOOLS, "tool_choice": "auto", "max_tokens": 1500,
            "temperature": 0.2}
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    for i in range(4):
        req = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                j = json.loads(r.read())
            u = j.get("usage") or {}
            usage["prompt"] += u.get("prompt_tokens", 0)
            usage["completion"] += u.get("completion_tokens", 0)
            return j["choices"][0]["message"]
        except urllib.error.HTTPError as e:
            say("model HTTP %s (try %d)" % (e.code, i + 1))
            if e.code in (400, 401, 403):
                raise RuntimeError("model refused the request (HTTP %s)" % e.code)
        except (urllib.error.URLError, TimeoutError, ValueError, KeyError) as e:
            say("model error %s (try %d)" % (type(e).__name__, i + 1))
        time.sleep(10 * (i + 1))
    raise RuntimeError("model unavailable")


def agent_loop(run):
    usage = {"prompt": 0, "completion": 0}
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": "Event: %s. Start with overview." % run.a.event}]
    for step in range(MAX_STEPS):
        if usage["prompt"] + usage["completion"] > MAX_TOKENS_RUN:
            say("token cap reached")
            break
        msg = chat(messages, usage)
        calls = msg.get("tool_calls") or []
        messages.append({"role": "assistant", "content": msg.get("content") or "", "tool_calls": calls} if calls
                        else {"role": "assistant", "content": msg.get("content") or ""})
        if not calls:
            if not run.report:
                run.report = (msg.get("content") or "").strip()[:4000]
            break
        for c in calls:
            name = c["function"]["name"]
            try:
                args = json.loads(c["function"].get("arguments") or "{}")
            except ValueError:
                args = {}
            fn = getattr(run, name, None) if name in {t["function"]["name"] for t in TOOLS} else None
            try:
                result = fn(**args) if fn else {"error": "unknown tool"}
            except TypeError as e:
                result = {"error": "bad arguments: %s" % e}
            except Exception as e:  # noqa: BLE001
                result = {"error": "%s: %s" % (type(e).__name__, str(e)[:300])}
            say("tool %s(%s) -> %s" % (name, json.dumps(args, ensure_ascii=False)[:200],
                                       json.dumps(result, ensure_ascii=False)[:300]))
            messages.append({"role": "tool", "tool_call_id": c.get("id"), "content": json.dumps(result, ensure_ascii=False)[:12000]})
        if run.report:
            break
    return usage


# ---------------------------------------------------------------- publish
def push_with_retry():
    for i in range(1, 6):
        if cycle.git("rev-list", "--count", "origin/main..HEAD").stdout.strip() == "0":
            return True
        r = cycle.git("push", "origin", "HEAD:refs/heads/main", timeout=1800)
        if r.returncode == 0:
            say("pushed %s" % cycle.head()[:8])
            return True
        say("push failed (try %d): %s" % (i, (r.stderr or r.stdout).strip()[-200:]))
        if cycle.merge_remote():
            failed = cycle.post_process(os.path.join(cycle.LOGS, "agent-post"))
            reason = cycle.unsafe_to_publish(failed)
            if reason:
                say("push held back: %s" % reason)
                return False
            cycle.commit_data("data: agent update (merged)")
        time.sleep(20 * i)
    return False


def dispatch_pages():
    tok, repo = os.environ.get("GITHUB_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not (tok and repo):
        return
    req = urllib.request.Request("https://api.github.com/repos/%s/actions/workflows/pages.yml/dispatches" % repo,
                                 data=json.dumps({"ref": "main"}).encode(), method="POST",
                                 headers={"Authorization": "Bearer " + tok, "Accept": "application/vnd.github+json"})
    try:
        urllib.request.urlopen(req, timeout=30)
        say("site deploy started")
    except urllib.error.HTTPError as e:
        say("site deploy not started (HTTP %s)" % e.code)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--event", default="manual", choices=["schedule", "power", "manual"])
    ap.add_argument("--payload", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8", errors="replace")
        except Exception:  # noqa: BLE001
            pass
    os.makedirs(cycle.LOGS, exist_ok=True)
    started = utcnow().isoformat()
    n = ingest_payload(a.payload)
    if n:
        say("POWER releases received: %d" % n)
    run = Run(a)
    usage, error = {"prompt": 0, "completion": 0}, None
    try:
        if a.event == "power" and not power_open():
            run.report = "ÙƒÙ„ Ø¥ØµØ¯Ø§Ø±Ø§Øª POWER Ø§Ù„Ø¬Ø¯ÙŠØ¯Ø© Ù…ÙˆØ¬ÙˆØ¯Ø© ÙÙŠ Ø§Ù„Ø¨ÙŠØ§Ù†Ø§ØªØŒ Ù…Ø§ Ø§Ø­ØªØ§Ø¬ Ø³Ø­Ø¨."
        else:
            usage = agent_loop(run)
    except Exception as e:  # noqa: BLE001
        error = "%s: %s" % (type(e).__name__, e)
        say("agent failed: " + error)
    rep = {"started": started, "finished": utcnow().isoformat(), "event": a.event, "model": MODEL,
           "home_pc": pc_state(), "scraped": run.scraped, "power_open": len(power_open()),
           "pc_pending": len((load(PENDING, {}) or {}).get("items") or []), "tokens": usage, "error": error,
           "report_ar": run.report, "steps": STEPS_LOG[-80:]}
    if a.dry_run:
        print(json.dumps(rep, ensure_ascii=False, indent=1))
        return 0 if not error else 1
    save(REPORT, rep)
    post_logs = os.path.join(cycle.LOGS, "agent-post")
    os.makedirs(post_logs, exist_ok=True)  # cycle.run_py opens post.log there; a fresh runner has no logs/ folder
    failed = cycle.post_process(post_logs) if run.changed else []
    reason = cycle.unsafe_to_publish(failed)
    if reason:
        say("not published: %s" % reason)
        return 1
    msg = "data: agent update %s UTC (%s)" % (utcnow().strftime("%Y-%m-%d %H:%M"), a.event)
    if cycle.commit_data(msg):
        say("committed: " + msg)
    if push_with_retry() and run.changed:
        dispatch_pages()
    return 0 if not error else 1


if __name__ == "__main__":
    sys.exit(main())
