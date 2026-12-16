"""windows/cycle.py against throwaway git repositories (no network, no real data).

  python -m unittest discover -s tests
"""
import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
SPEC = importlib.util.spec_from_file_location("cycle", os.path.join(os.path.dirname(HERE), "windows", "cycle.py"))


def sh(cwd, *a):
    return subprocess.run(["git", *a], cwd=cwd, capture_output=True, text=True, check=True).stdout.strip()


def put(root, rel, text):
    p = os.path.join(root, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def get(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as f:
        return f.read()


def index(*files):
    return json.dumps({"titles": [{"file": f} for f in files]})


class CycleCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.remote, self.root = os.path.join(self.tmp, "remote.git"), os.path.join(self.tmp, "pc")
        sh(self.tmp, "init", "-q", "--bare", "-b", "main", self.remote)
        sh(self.tmp, "init", "-q", "-b", "main", self.root)
        for k, v in (("user.name", "t"), ("user.email", "t@example.invalid"), ("core.autocrlf", "false")):
            sh(self.root, "config", k, v)
        put(self.root, ".gitignore", "logs/\n")
        put(self.root, "run.py", "code = 1\n")
        put(self.root, "site/app.js", "app\n")
        put(self.root, "data/NF/1.json", "{}\n")
        put(self.root, "data/NF/index.json", index("1.json"))
        put(self.root, "state/NF.json", "{}\n")
        put(self.root, "state/PROGRESS.md", "notes\n")
        put(self.root, "status/NF.json", '{"ok": true}\n')
        sh(self.root, "add", "-A")
        sh(self.root, "commit", "-q", "-m", "base")
        sh(self.root, "remote", "add", "origin", self.remote)
        sh(self.root, "push", "-q", "-u", "origin", "main")
        self.c = importlib.util.module_from_spec(SPEC)
        SPEC.loader.exec_module(self.c)
        self.c.ROOT, self.c.LOGS = self.root, os.path.join(self.root, "logs")
        self.c.LOCK = os.path.join(self.c.LOGS, "cycle.lock")
        self.c.LAST = os.path.join(self.c.LOGS, "last_run.json")
        self.c.REQ_HASH = os.path.join(self.c.LOGS, "requirements.sha1")
        self.c.MARKER = os.path.join(self.root, "windows", "last-run.json")
        self.c.log = lambda m: None
        self.c.configure_git = lambda: None
        os.makedirs(self.c.LOGS, exist_ok=True)
        self.args = argparse.Namespace(no_pull=False, no_push=False)

    def files_of(self, ref):
        return set(sh(self.root, "diff", "--name-only", ref + "~1", ref).splitlines())

    def main(self, *argv, scrape=None, failed_steps=()):
        res = {"ok": True, "fetched": 0, "remaining": 0, "blocked": False}

        def fake_scrape(p, a, rnd, logdir):
            (scrape or (lambda: None))()
            return p, dict(res)
        with mock.patch.object(self.c, "scrape_one", fake_scrape), \
                mock.patch.object(self.c, "post_process", lambda d: list(failed_steps)), \
                mock.patch.object(self.c, "wait_network", lambda: True), \
                mock.patch("sys.argv", ["cycle.py", "--platforms", "NF", *argv]), mock.patch("builtins.print"):
            rc = self.c.main()
        return rc, json.loads(get(self.c.LOGS, "last_run.json"))


class OnlyData(CycleCase):
    def test_code_edits_are_not_committed_but_data_is(self):
        put(self.root, "run.py", "half finished\n")
        put(self.root, "site/app.js", "half finished\n")
        put(self.root, "state/PROGRESS.md", "draft\n")
        put(self.root, "new_script.py", "x\n")
        sh(self.root, "add", "run.py")  # even when staged by hand
        put(self.root, "data/NF/1.json", '{"a": 1}\n')
        self.assertTrue(self.c.commit_data("data"))
        self.assertEqual(self.files_of("HEAD"), {"data/NF/1.json"})
        self.assertEqual(get(self.root, "run.py"), "half finished\n")
        self.assertIn("run.py", sh(self.root, "diff", "--cached", "--name-only"))  # still staged for the user

    def test_added_and_deleted_data_files(self):
        os.remove(os.path.join(self.root, "data/NF/1.json"))
        put(self.root, "data/NF/2.json", "{}\n")
        self.assertTrue(self.c.commit_data("data"))
        self.assertEqual(sh(self.root, "ls-files", "data/NF"), "data/NF/2.json\ndata/NF/index.json")
        self.assertFalse(self.c.commit_data("again"))

    def test_full_cycle_pushes_data_only_and_warns(self):
        put(self.root, "run.py", "half finished\n")
        rc, last = self.main(scrape=lambda: put(self.root, "data/NF/1.json", '{"a": 2}\n'))
        self.assertEqual((rc, last["result"], last["pushed"]), (0, "partial", True))
        self.assertIn("run.py", last["warnings"][0])
        self.assertEqual(sh(self.remote, "show", "main:run.py"), "code = 1")
        self.assertEqual(sh(self.remote, "show", "main:data/NF/1.json"), '{"a": 2}')

    def test_leftovers_of_a_dead_run_are_committed(self):
        put(self.root, "data/NF/1.json", '{"left": 1}\n')
        rc, last = self.main()
        self.assertEqual((rc, last["result"]), (0, "ok"))
        self.assertEqual(sh(self.remote, "show", "main:data/NF/1.json"), '{"left": 1}')


class OnlyMain(CycleCase):
    def check_refused(self):
        before, remote = sh(self.root, "rev-parse", "HEAD"), sh(self.remote, "rev-parse", "main")
        put(self.root, "data/NF/1.json", '{"a": 3}\n')
        rc, last = self.main()
        self.assertEqual((rc, last["result"]), (1, "failed"))
        self.assertIn("not on main", last["error"])
        self.assertEqual(sh(self.root, "rev-parse", "HEAD"), before)
        self.assertEqual(sh(self.remote, "rev-parse", "main"), remote)

    def test_other_branch(self):
        sh(self.root, "switch", "-q", "-c", "experiment")
        put(self.root, "run.py", "experiment\n")
        sh(self.root, "commit", "-q", "-am", "experiment")
        self.check_refused()

    def test_detached(self):
        sh(self.root, "switch", "-q", "--detach")
        self.check_refused()

    def test_branch_switched_while_scraping(self):
        remote = sh(self.remote, "rev-parse", "main")

        def scrape():
            sh(self.root, "switch", "-q", "-c", "experiment")
            put(self.root, "data/NF/1.json", '{"a": 4}\n')
        rc, last = self.main(scrape=scrape)
        self.assertEqual((rc, last["result"]), (1, "failed"))
        self.assertEqual(sh(self.remote, "rev-parse", "main"), remote)


class PostProcessing(CycleCase):
    def change(self):
        put(self.root, "data/NF/1.json", '{"a": 5}\n')

    def test_cosmetic_failure_still_publishes_but_is_failed(self):
        rc, last = self.main(scrape=self.change, failed_steps=["postfix.py"])
        self.assertEqual((rc, last["result"], last["pushed"]), (1, "failed", True))
        self.assertIn("postfix.py", last["error"])

    def test_dedupe_failure_is_held_then_repaired(self):
        remote = sh(self.remote, "rev-parse", "main")
        rc, last = self.main(scrape=self.change, failed_steps=["dedupe_amzn.py"])
        self.assertEqual((rc, last["result"], last["pushed"]), (1, "failed", False))
        self.assertEqual(sh(self.remote, "rev-parse", "main"), remote)
        rc, last = self.main()
        self.assertEqual((rc, last["result"], last["pushed"]), (0, "ok", True))
        self.assertEqual(sh(self.remote, "show", "main:data/NF/1.json"), '{"a": 5}')

    def test_broken_index_is_held(self):
        remote = sh(self.remote, "rev-parse", "main")
        _, last = self.main(scrape=lambda: put(self.root, "data/NF/2.json", "{}\n"))
        self.assertIn("index does not match", last["error"])
        self.assertEqual(sh(self.remote, "rev-parse", "main"), remote)


class Blocked(CycleCase):
    def scrape(self, status):
        """scrape_one with a run.py that writes `status` and damages the data."""
        def run_py(script, *args, **kw):
            put(self.root, "data/NF/1.json", "{}\n\n")
            if status is not None:
                put(self.root, "status/NF.json", json.dumps(dict(status, started_at="2999-01-01T00:00:00+00:00")))
            return 0
        a = argparse.Namespace(workers=1, budget_min=1, max=0)
        with mock.patch.object(self.c, "run_py", run_py):
            return self.c.scrape_one("NF", a, 1, self.c.LOGS)[1]

    def test_block_is_recorded_and_data_kept(self):
        for status, text in (({"fetched": 0, "failed": 25, "error": "first: HTTP 403", "errors_sample": ["1: HTTP 403"]}, "403"),
                             (None, "without a result")):
            res = self.scrape(status)
            st = json.loads(get(self.root, "status/NF.json"))
            self.assertEqual((res["blocked"], res["ok"], st["ok"], st["blocked"]), (True, False, False, True))
            self.assertIn(text, st["error"])
            self.assertEqual(get(self.root, "data/NF/1.json"), "{}\n")

    def test_blocked_since_survives_the_next_blocked_day(self):
        put(self.root, "status/NF.json", '{"ok": false, "blocked": true, "blocked_since": "2026-01-01"}\n')
        self.c.commit_data("day 1")
        self.scrape(None)
        self.assertEqual(json.loads(get(self.root, "status/NF.json"))["blocked_since"], "2026-01-01")


class Merge(CycleCase):
    def test_remote_moved(self):
        other = os.path.join(self.tmp, "other")
        sh(self.tmp, "clone", "-q", self.remote, other)
        sh(other, "config", "user.name", "o")
        sh(other, "config", "user.email", "o@example.invalid")
        put(other, "run.py", "code = 2\n")
        sh(other, "commit", "-q", "-am", "code fix")
        sh(other, "push", "-q", "origin", "main")
        rc, last = self.main(scrape=lambda: put(self.root, "data/NF/1.json", '{"a": 6}\n'))
        self.assertEqual((rc, last["result"], last["pushed"]), (0, "ok", True))
        self.assertEqual(sh(self.remote, "show", "main:run.py"), "code = 2")

    def test_local_edit_blocking_the_pull_is_reported(self):
        other = os.path.join(self.tmp, "other")
        sh(self.tmp, "clone", "-q", self.remote, other)
        sh(other, "config", "user.name", "o")
        sh(other, "config", "user.email", "o@example.invalid")
        put(other, "run.py", "code = 2\n")
        sh(other, "commit", "-q", "-am", "code fix")
        sh(other, "push", "-q", "origin", "main")
        put(self.root, "run.py", "half finished\n")
        with mock.patch.object(self.c.time, "sleep"):
            rc, last = self.main()
        self.assertEqual((rc, last["result"]), (1, "failed"))
        self.assertTrue(any("could not update" in w for w in last["warnings"]))
        self.assertEqual(get(self.root, "run.py"), "half finished\n")


if __name__ == "__main__":
    unittest.main()
