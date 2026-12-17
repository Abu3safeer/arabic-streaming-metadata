"""Source modules with a fake HTTP layer: a failing part must raise, never return a title without that part."""
import json
import logging
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import core  # noqa: E402
from core import Http, HttpError, TransientError  # noqa: E402
from sources import amzn, aptv, generic, nf, orbit, osn, shahid, viu  # noqa: E402


class Resp:
    def __init__(self, status=200, body=""):
        self.status_code, self.encoding = status, "utf-8"
        self.text = body if isinstance(body, str) else json.dumps(body)
        self.content = self.text.encode()

    def json(self):
        return json.loads(self.text)


def http(rules, default=None):
    """Http whose session answers by the first matching url part; an Exception value is raised."""
    h = Http(min_interval=0)

    def get(url, **kw):
        full = url + json.dumps(kw.get("params") or {})
        for part, r in rules:
            if part in full:
                r = r(full) if callable(r) else r
                if isinstance(r, Exception):
                    raise r
                return r
        return default or Resp(404)
    h.s = mock.Mock(get=mock.Mock(side_effect=get))
    return h


class Quiet(unittest.TestCase):
    def setUp(self):
        p = mock.patch("time.sleep")
        p.start()
        self.addCleanup(p.stop)
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)


class Core(Quiet):
    def test_error_types(self):
        with self.assertRaises(TransientError):
            http([("", Resp(503))]).json("u")
        with self.assertRaises(HttpError) as e:
            http([("", Resp(403))]).text("u")
        self.assertEqual(e.exception.status, 403)

    def sitemap(self, bad):
        idx = "<sitemapindex><loc>https://x/a</loc><loc>https://x/b</loc><loc>https://x/c</loc></sitemapindex>"
        h = http([("/idx", Resp(200, idx)), ("/a", Resp(200, "<loc>https://x/1</loc>")), ("/b", bad),
                  ("/c", Resp(200, "<loc>https://x/2</loc>"))])
        got = []
        try:
            for u in core.sitemap_urls(h, "https://x/idx"):
                got.append(u)
        except TransientError:
            got.append("incomplete")
        return got

    def test_sitemap_child_failure_is_reported_after_the_others(self):
        self.assertEqual(self.sitemap(Resp(503)), ["https://x/1", "https://x/2", "incomplete"])
        self.assertEqual(self.sitemap(Resp(403)), ["https://x/1", "https://x/2", "incomplete"])

    def test_removed_child_is_fine(self):
        self.assertEqual(self.sitemap(Resp(404)), ["https://x/1", "https://x/2"])


class Shahid(Quiet):
    def src(self, playlist, en=None, season=None):
        s = shahid.Source()

        def get(path, key, obj, lang=None):
            if path == "product/playlist":
                return playlist(obj["pageNumber"])
            if obj["productType"] == "SEASON":
                if season:
                    raise season
                return {"productModel": {"playlists": [{"type": "EPISODE", "id": "p", "count": 60}]}}
            if lang == "en" and en:
                raise en
            return {"productModel": {"title": "t", "seasons": [{"id": 1, "seasonNumber": 1}]}}
        s._get = get
        return s

    @staticmethod
    def page(n):
        return {"productList": {"products": [{"id": n, "number": n}], "hasMore": n < 1}}

    def test_complete(self):
        t = self.src(self.page).fetch_title("show-1", "u")
        self.assertEqual(t["episodes_count"], 2)

    def test_transient_failures_raise(self):
        def second_page_fails(n, e=TransientError("503")):
            if n:
                raise e
            return self.page(n)
        for s in (self.src(second_page_fails),
                  self.src(lambda n: second_page_fails(n, HttpError("HTTP 400", 400))),
                  self.src(self.page, en=TransientError("503")), self.src(self.page, season=TransientError("503"))):
            with self.assertRaises(TransientError):
                s.fetch_title("show-1", "u")

    def test_playlist_not_offered_here_is_not_an_error(self):
        def nope(n):
            raise HttpError("HTTP 400", 400)
        self.assertEqual(self.src(nope).fetch_title("show-1", "u")["seasons"][0]["episodes"], [])

    def test_listing_failure_raises(self):
        s = shahid.Source()
        s._get = mock.Mock(side_effect=[{"productList": {"products": [{"id": 1}], "hasMore": True}}, TransientError("503")])
        with self.assertRaises(TransientError):
            list(s.list_titles())


class Blocked(Quiet):
    """403 = blocked: an error. 404 = not offered: unavailable (None)."""

    def test_netflix_and_apple(self):
        for mod, tid in ((nf, "1"), (aptv, "show-umc.cmc.1")):
            s = mod.Source()
            s.http = http([("", Resp(404))])
            self.assertIsNone(s.fetch_title(tid, "https://x/"))
            s.http = http([("", Resp(403))])
            with self.assertRaises(HttpError):
                s.fetch_title(tid, "https://x/")

    def test_osn_movie_with_open_sitemap_but_blocked_page(self):
        s = osn.Source()
        s.cache = {"5": ("https://osnplus.com/ar-sa/movie/x-5", "<video:title>فيلم</video:title>")}
        s.web = http([("", Resp(403))])
        with self.assertRaises(HttpError):
            s.fetch_title("5", None)
        s.web = http([("", Resp(404))])
        self.assertEqual(s.fetch_title("5", None)["title"]["ar"], "فيلم")

    def test_osn_episode_page(self):
        s = osn.Source()
        s.epweb = http([("", Resp(403))])
        with self.assertRaises(HttpError):
            s._episode_page({"url": "https://x/"})


class Osn(Quiet):
    @staticmethod
    def page(full):
        return "<script>self.__next_f.push([1,%s])</script>" % json.dumps(full, ensure_ascii=False)

    @staticmethod
    def compact(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))

    def test_season_links_deduplicated_into_flight_rows_are_kept(self):
        ld = {"@context": "https://schema.org", "@type": "TVSeries", "name": "Show", "description": "D",
              "genre": ["دراما", "أكشن"], "actor": {"name": "A"}, "director": "D", "creator": [{"name": "C"}],
              "image": ["https://img/b.jpg"], "numberOfSeasons": "2", "startDate": "2020-05-01",
              "contentRating": "PG"}
        seasons = [{"contentId": "s1", "title": {"ar": "موسم 1"}}, {"contentId": "s2", "title": {"ar": "موسم 2"}}]
        card = {"title": "Third", "className": "all-unset", "href": "/ar-sa/episode/third-3", "children": [
            ["$", "p", None, {"className": "x_episode_title", "children": "حلقة 3 • Third"}],
            ["$", "p", None, {"className": "small-3 y_episode_description", "children": "Desc three"}],
            ["$", "span", None, {"className": "super-small-3 z_episode_duration_and_date",
                                 "children": ["12د", " • ", "2024"]}],
            ["$", "img", None, {"source": "episode-thumbnail", "src": "https://img/e3.jpg"}]]}
        rows = [
            '0:{"seasons":%s,"ld":%s}' % (self.compact(seasons), self.compact(ld)),
            '1:"$Sreact.fragment"',
            'b7:["$","a","e2",{"className":"small-3","href":"/ar-sa/episode/second-2","children":"حلقة 2 • Second"}]',
            'b8:["$","a","e4",{"className":"small-3","href":"/ar-sa/episode/fourth-4","children":"حلقة 4 • Fourth"}]',
            '5:["$","$1","s1",{"children":[["$","a","e1",{"className":"small-3","href":"/ar-sa/episode/first-1",'
            '"children":"حلقة 1 • First"}],"$Lb7","$Lb8"]}]',
            '6:["$","$1","s2",{"children":[["$","$L20","e3",%s]]}]' % self.compact(card),
        ]
        s = osn.Source()
        s.web = http([("", Resp(200, self.page("\n".join(rows) + "\n")))])
        s.epweb = http([("", Resp(404))])
        t = s.fetch_title("series-1", "https://osnplus.com/ar-sa/series/show-1")
        self.assertEqual(t["title"]["ar"], "Show")
        self.assertEqual(t["genres"], ["دراما", "أكشن"])
        self.assertEqual(t["cast"], [{"name": "A"}])
        self.assertEqual(t["crew"], [{"name": "D", "job": "Director"}, {"name": "C", "job": "Creator"}])
        self.assertEqual((t["year"], t["seasons_count"], t["content_rating"]), (2020, 2, "PG"))
        self.assertEqual(t["poster"], "https://img/b.jpg")
        self.assertEqual([(x["number"], x["title"]) for x in t["seasons"][0]["episodes"]],
                         [(1, "First"), (2, "Second"), (4, "Fourth")])
        e3 = t["seasons"][1]["episodes"][0]
        self.assertEqual((e3["number"], e3["title"], e3["description"], e3["duration_sec"], e3["thumbnail"]),
                         (3, "Third", "Desc three", 720, "https://img/e3.jpg"))
        self.assertEqual(t["episodes_count"], 4)

    def test_movie_page_is_fetched_once_and_jsonld_shapes_are_safe(self):
        ld = {"@context": "https://schema.org", "@type": "Movie", "name": "M", "dateCreated": "2020-01-02",
              "genre": ["Drama", "Action"], "actor": {"name": "A"}, "director": [{"name": "D"}, "Plain"],
              "creator": "C", "image": ["https://img/m.jpg"], "contentRating": {"name": "PG"}}
        s = osn.Source()
        s.cache = {"5": ("https://osnplus.com/ar-sa/movie/x-5",
                         "<video:title>فيلم</video:title><video:thumbnail_loc>https://img/m.jpg</video:thumbnail_loc>")}
        s.web = http([("", Resp(200, self.page(self.compact(ld) + "\n")))])
        t = s.fetch_title("5", None)
        self.assertEqual(len(s.web.s.get.mock_calls), 1)
        self.assertEqual((t["title"]["ar"], t["year"], t["genres"]), ("فيلم", 2020, ["Drama", "Action"]))
        self.assertEqual(t["cast"], [{"name": "A"}])
        self.assertEqual(t["crew"], [{"name": "D", "job": "Director"}, {"name": "Plain", "job": "Director"},
                                     {"name": "C", "job": "Creator"}])
        self.assertNotIn("content_rating", t)


class Parts(Quiet):
    def test_viu_gateway(self):
        s = viu.Source()
        s._token = lambda renew=False: "tok"
        for r, exc in ((Resp(503), TransientError), (Resp(403), HttpError), (Resp(406), HttpError)):
            s.http = http([("", r)])
            with self.assertRaises(exc):
                s._products("1")
        s.http = http([("", Resp(200, {"data": {"product_list": [1]}}))])
        self.assertEqual(s._products("1"), [1])
        s._token = lambda renew=False: ""
        with self.assertRaises(HttpError):
            s._products("1")

    def test_yango_episodes(self):
        for r, exc in ((Resp(503), TransientError), (Resp(403), HttpError), (OSError("reset"), TransientError)):
            src = mock.Mock()
            src.http.s.post = mock.Mock(side_effect=[r] * 4 if isinstance(r, Exception) else None, return_value=r)
            with self.assertRaises(exc):
                generic._yango_episodes({"id": "1"}, src)
        src = mock.Mock()
        src.http.s.post = mock.Mock(return_value=Resp(200, {"data": None}))
        generic._yango_episodes({"id": "1"}, src)  # no list published: fine

    def test_starz_season(self):
        t = {"id": "1", "title": {"ar": "x"}}
        one = ("/seasons?", Resp(200, {"titles": [{"tvSeasonNumber": 1}]}))
        for rules in ([("/episodes", Resp(403)), one], [("/seasons?", Resp(503))]):
            src = mock.Mock(http=http(rules))
            with self.assertRaises(RuntimeError):
                generic._starz_episodes(dict(t), src)
        generic._starz_episodes(dict(t), mock.Mock(http=http([("/seasons?", Resp(404))])))

    def test_noorplay_kids_page_does_not_share_the_title_session(self):
        s = generic.GenericSource("NP")
        s.http, other = http([("sitemap", Resp(200, "<loc>https://noorplay.com/en/show/7/x</loc>"))]), http([])
        with mock.patch.object(s, "_new_http", lambda: other):
            self.assertEqual([t[0] for t in s.list_titles()], ["7"])
        asked = [c.args[0] for c in s.http.s.get.mock_calls]
        self.assertFalse([u for u in asked if "/kids" in u])

    def test_orbit_without_english_catalog(self):
        def post(self, path, body):
            if self.lang == "en":
                raise TransientError("503")
            return {"list": [{"id": "1"}], "total": 1}
        with mock.patch.object(orbit.Source, "_post", post), self.assertRaises(TransientError):
            list(orbit.Source().list_titles())

    def test_orbit_artwork_on_a_busy_server(self):
        for code, keep in ((200, True), (503, True), (404, False)):
            self.assertEqual(orbit._image_ok(mock.Mock(head=lambda u, **k: Resp(code)), "u"), keep)

    def test_amazon_unknown_territory_is_not_remote_mode(self):
        s = amzn.Source()
        s.http = http([("", Resp(200, "<html>robot check</html>"))])
        with self.assertRaises(TransientError):
            s.LIST_VERSION

    def test_amazon_storefront_failure(self):
        s = amzn.Source()
        s._terr = "KW"
        page = '"currentTerritory":"KW" /detail/0ABCDEFGHIJKLMNOPQRSTUVWXY'
        s.http = http([("/storefront/kids", Resp(503)), ("", Resp(200, page))])
        with mock.patch.object(amzn, "SEEN", "does-not-exist"), self.assertRaises(TransientError):
            list(s.list_titles())
        self.assertEqual(len(s.known), 1)


if __name__ == "__main__":
    unittest.main()
