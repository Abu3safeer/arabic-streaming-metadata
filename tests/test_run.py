"""run.py with a fake platform in a temporary folder: failures must never replace good data."""
import json
import logging
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import run  # noqa: E402
from core import HttpError, TransientError, finalize, new_title  # noqa: E402


def title(tid, eps=10, **kw):
    t = new_title("NF", tid, "https://example.invalid/" + tid, type="series", year=2020, genres=["دراما"],
                  cast=[{"name": "أ"}], poster="p")
    t["title"] = {"ar": "عنوان", "en": "Title"}
    t["seasons"] = [{"number": 1, "id": "s", "title": None, "episodes": [{"number": i} for i in range(eps)]}]
    t.update(kw)
    return finalize(t)


class Fake:
    SCHEMA = 1

    def __init__(self, ids, fetch, fail_after=None):
        self.ids, self.fetch, self.fail_after = ids, fetch, fail_after

    def list_titles(self):
        for i, x in enumerate(self.ids):
            if i == self.fail_after:
                raise TransientError("HTTP 503")
            yield x if isinstance(x, tuple) else (x, None, None)

    def fetch_title(self, tid, url):
        r = self.fetch(tid)
        if isinstance(r, Exception):
            raise r
        return r


class RunCase(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)

    def go(self, src, *argv):
        with mock.patch.object(run, "ROOT", self.root), mock.patch.object(run, "get_source", lambda c: src), \
                mock.patch("sys.argv", ["run.py", "--platform", "NF", *argv]):
            run.main()
        return self.j("status/NF.json")

    def j(self, rel):
        with open(os.path.join(self.root, rel), encoding="utf-8") as f:
            return json.load(f)

    def state(self, **kw):
        s = self.j("state/NF.json")
        s.update(kw)
        run.save(os.path.join(self.root, "state/NF.json"), s)

    def age(self, days=20):
        s = self.j("state/NF.json")
        for v in s["titles"].values():
            v["ts"] -= days * 86400
        self.state(titles=s["titles"])


class Listing(RunCase):
    def test_failed_listing_keeps_the_catalog_and_adds_new_titles(self):
        self.go(Fake(["1", "2", "3", "4"], title))
        self.state(listed_at="2020-01-01T00:00:00+00:00")
        st = self.go(Fake(["9", "1", "2", "3", "4"], title, fail_after=1))
        s = self.j("state/NF.json")
        self.assertEqual([c[0] for c in s["catalog"]], ["1", "2", "3", "4", "9"])
        self.assertEqual(s["listed_at"], "2020-01-01T00:00:00+00:00")  # listed again next run
        self.assertFalse(st["ok"])
        self.assertIn("listing failed", st["error"])
        self.assertEqual(st["fetched"], 1)  # the new title was still fetched

    def test_complete_listing_may_shrink(self):
        self.go(Fake([str(i) for i in range(20)], title))
        self.state(listed_at="2020-01-01T00:00:00+00:00")
        st = self.go(Fake(["1", "2"], title))
        self.assertEqual((st["ok"], st["catalog"]), (True, 2))

    def test_empty_listing_is_a_failure(self):
        self.go(Fake(["1"], title))
        self.state(listed_at="2020-01-01T00:00:00+00:00")
        st = self.go(Fake([], title))
        self.assertEqual((st["ok"], st["catalog"]), (False, 1))

    def test_first_listing_failing_at_once(self):
        st = self.go(Fake(["1"], title, fail_after=0))
        self.assertFalse(st["ok"])


class Held(RunCase):
    def rounds(self, worse, n):
        out = []
        for _ in range(n):
            self.age()
            st = self.go(Fake(["1"], lambda t: worse))
            out.append((st["held"], self.j("data/NF/1.json")["episodes_count"]))
        return out

    def test_big_loss_is_held_twice_then_accepted(self):
        self.go(Fake(["1"], title))
        self.assertEqual(self.rounds(title("1", eps=2), 3), [(1, 10), (1, 10), (0, 2)])
        self.assertNotIn("held", self.j("state/NF.json")["titles"]["1"])

    def test_good_answer_resets_the_count(self):
        self.go(Fake(["1"], title))
        self.rounds(title("1", eps=2), 2)
        self.rounds(title("1", eps=11), 1)
        self.assertEqual(self.rounds(title("1", eps=2), 1), [(1, 11)])

    def test_small_drop_and_changes_are_normal(self):
        self.go(Fake(["1"], title))
        self.assertEqual(self.rounds(title("1", eps=9, year=2021), 1), [(0, 9)])

    def test_lost_field(self):
        self.go(Fake(["1"], title))
        st_before = self.j("data/NF/1.json")
        self.rounds(title("1", cast=[]), 1)
        self.assertEqual(self.j("data/NF/1.json"), st_before)

    def test_held_title_is_not_retried_in_the_same_cycle(self):
        self.go(Fake([("1", None, "a")], title))
        self.state(listed_at="2020-01-01T00:00:00+00:00")
        st = self.go(Fake([("1", None, "b")], lambda t: title("1", eps=1)))
        self.assertEqual((st["held"], st["remaining"], st["ok"]), (1, 0, True))

    def test_new_parser_version_may_drop_fields(self):
        self.go(Fake(["1"], title))
        src = Fake(["1"], lambda t: title("1", cast=[]))
        src.SCHEMA = 2
        st = self.go(src)
        self.assertEqual((st["held"], st["changed"]), (0, 1))


class Limit(RunCase):
    def test_max_caps_fetched_titles(self):
        st = self.go(Fake([str(i) for i in range(20)], title), "--max", "3")
        self.assertEqual((st["fetched"], st["changed"]), (3, 3))


class Errors(RunCase):
    def test_error_keeps_the_file_and_waits_a_day(self):
        self.go(Fake([("1", None, "a"), ("2", None, "a")], title))
        before = self.j("data/NF/1.json")
        self.state(listed_at="2020-01-01T00:00:00+00:00")
        st = self.go(Fake([("1", None, "b"), ("2", None, "b")],
                          lambda t: TransientError("HTTP 503") if t == "1" else title(t)))
        self.assertEqual(self.j("data/NF/1.json"), before)
        self.assertEqual((st["failed"], st["remaining"]), (1, 0))
        self.assertEqual(self.go(Fake([], title))["fetched"], 0)
        self.age(2)
        self.assertEqual(self.go(Fake([], title))["fetched"], 1)

    def test_partial_block_stops_early_but_keeps_what_was_fetched(self):
        ids = [str(i) for i in range(400)]
        st = self.go(Fake(ids, lambda t: title(t) if int(t) < 5 else HttpError("HTTP 403", 403)))
        self.assertEqual((st["ok"], st["fetched"], st["stopped"]), (False, 5, True))
        self.assertLess(st["failed"], 60)

    def test_scattered_403_does_not_stop(self):
        ids = [str(i) for i in range(100)]
        st = self.go(Fake(ids, lambda t: HttpError("HTTP 403", 403) if int(t) % 2 else title(t)))
        self.assertEqual((st["ok"], st["fetched"]), (True, 50))


if __name__ == "__main__":
    unittest.main()
