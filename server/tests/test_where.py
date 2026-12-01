"""Where to watch (mp_where) against canned Wikidata rows and service pages: no network, temporary files only.

Run: python3 -m unittest discover -s server/tests   (from the repository root)
"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import mp_where  # noqa: E402

WD = "http://www.wikidata.org/prop/direct/"


def row(imdb, prop, value):
    return {"imdb": {"value": imdb}, "p": {"value": WD + prop}, "v": {"value": value}}


class Ident:
    online = True


class Pages:
    """Canned service pages by URL; records what was asked."""
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url):
        self.asked.append(url)
        return self.pages.get(url, (0, url, ""))


class Sparql:
    def __init__(self, rows):
        self.rows, self.calls = rows, 0

    def __call__(self, query):
        self.calls += 1
        return [r for r in self.rows if f'"{r["imdb"]["value"]}"' in query]


NF = "https://www.netflix.com/title/"
HERE_PAGE = (200, NF + "1", 'x "isAvailable":true, "isPlayableOnAdsPlan":true y')
GONE_PAGE = (200, NF + "2", 'x "isAvailable":false y')


class WhereTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "where.json")
        mp_where.GAP = 0

    def tearDown(self):
        self.dir.cleanup()

    def make(self, rows, pages, cfg=None):
        self.sparql, self.pages = Sparql(rows), Pages(pages)
        return mp_where.Where(self.path, cfg or {}, Ident(), lambda *a: None, fetch=self.pages, sparql=self.sparql)

    def test_netflix_states(self):
        f = Pages({NF + "1": HERE_PAGE, NF + "2": GONE_PAGE, NF + "3": (404, NF + "3", ""),
                   NF + "4": (200, NF + "4", "<html>no data</html>"), NF + "5": (503, NF + "5", "")})
        self.assertEqual(mp_where.check_netflix("1", f), ("here", {"ads": True}))
        self.assertEqual(mp_where.check_netflix("2", f)[0], "not_here")
        self.assertEqual(mp_where.check_netflix("3", f)[0], "not_here")
        self.assertEqual(mp_where.check_netflix("4", f)[0], "unknown")
        self.assertEqual(mp_where.check_netflix("5", f)[0], "unknown")

    def test_candidates_prefer_newer_property(self):
        got = mp_where.parse_candidates([row("tt0000001", "P7596", "old"), row("tt0000001", "P13902", "entity-x"),
                                         row("tt0000001", "P1874", "1"), row("tt0000009", "P1874", "9")],
                                        ["tt0000001"])
        self.assertEqual(got, {"tt0000001": {"disney": "https://www.disneyplus.com/browse/entity-x",
                                             "netflix": NF + "1"}})

    def test_title_checks_agent_services_and_leaves_others_to_the_phone(self):
        w = self.make([row("tt0000001", "P1874", "1"), row("tt0000001", "P11330", "GABC")], {NF + "1": HERE_PAGE})
        out = w.title("tt0000001")
        self.assertEqual([(o["service"], o["state"]) for o in out["offers"]], [("netflix", "here"), ("crunchyroll", "phone")])
        self.assertTrue(out["offers"][0]["ads"])
        self.assertEqual(self.pages.asked, [NF + "1"])  # Crunchyroll's page is never fetched by the agent
        # cached: no second Wikidata query or page request, also after a restart
        w2 = mp_where.Where(self.path, {}, Ident(), lambda *a: None, fetch=self.pages, sparql=self.sparql)
        self.assertEqual(w2.title("tt0000001")["offers"][0]["state"], "here")
        self.assertEqual((self.sparql.calls, len(self.pages.asked)), (1, 1))

    def test_unknown_is_retried_after_an_hour(self):
        w = self.make([row("tt0000001", "P1874", "1")], {})
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "unknown")
        w.db["tt0000001"]["res"]["netflix"]["t"] -= mp_where.UNKNOWN_TTL + 1
        self.pages.pages[NF + "1"] = GONE_PAGE
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "not_here")
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "not_here")
        self.assertEqual(len(self.pages.asked), 2)

    def test_check_switched_off(self):
        w = self.make([row("tt0000001", "P1874", "1")], {NF + "1": HERE_PAGE}, cfg={"where_check": {"netflix": False}})
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "unknown")
        self.assertEqual(self.pages.asked, [])

    def test_offline(self):
        w = self.make([row("tt0000001", "P1874", "1")], {})
        w.ident.online = False
        self.assertEqual(w.title("tt0000001")["offers"], [])
        self.assertEqual(self.sparql.calls, 0)

    def test_bad_id(self):
        w = self.make([], {})
        with self.assertRaises(ValueError):
            w.title("Sintel")

    def test_many_fills_in_the_background(self):
        w = self.make([row("tt0000001", "P1874", "1"), row("tt0000002", "P1874", "2")],
                      {NF + "1": HERE_PAGE, NF + "2": GONE_PAGE})
        first = w.many(["tt0000001", "tt0000002", "bad"])
        self.assertEqual(sorted(first["pending"]) + sorted(first["items"]), ["tt0000001", "tt0000002"])
        for _ in range(100):
            if not w.filling:
                break
            time.sleep(0.02)
        again = w.many(["tt0000001", "tt0000002"])
        self.assertEqual(again["pending"], [])
        self.assertEqual(again["items"]["tt0000001"][0]["state"], "here")
        self.assertEqual(again["items"]["tt0000002"][0]["state"], "not_here")

    def test_phone_report(self):
        w = self.make([row("tt0000001", "P11330", "GABC")], {})
        w.title("tt0000001")
        out = w.report({"imdb": "tt0000001", "service": "crunchyroll", "state": "here"})
        self.assertEqual(out["offers"][0]["state"], "here")
        out = w.report({"imdb": "tt0000002", "service": "disney", "state": "here",
                        "link": "https://www.disneyplus.com/browse/entity-y"})
        self.assertEqual(out["offers"][0]["link"], "https://www.disneyplus.com/browse/entity-y")
        for bad in ({"imdb": "tt0000001", "service": "crunchyroll", "state": "maybe"},
                    {"imdb": "tt0000001", "service": "nope", "state": "here"},
                    {"imdb": "tt0000001", "service": "disney", "state": "here", "link": "https://example.com/x"},
                    {"imdb": "tt0000001", "service": "netflix", "state": "here"}):
            with self.assertRaises(ValueError):
                w.report(bad)

    def test_settings(self):
        saved = []
        w = self.make([row("tt0000001", "P1874", "1")], {NF + "1": HERE_PAGE})
        out = w.set_settings({"checks": {"netflix": False}}, saved.append)
        self.assertEqual([x["on"] for x in out["services"] if x["service"] == "netflix"], [False])
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "unknown")
        w.set_settings({"checks": {"netflix": True}, "enabled": False}, saved.append)
        self.assertEqual(w.cfg, {"where": False, "where_check": {}})
        self.assertTrue(w.title("tt0000001")["offline"])
        self.assertEqual(len(saved), 2)
        with self.assertRaises(ValueError):
            w.set_settings({"checks": {"nope": True}}, saved.append)

    def test_open_only_service_pages(self):
        self.assertTrue(mp_where.can_open(NF + "1"))
        self.assertTrue(mp_where.can_open("https://www.disneyplus.com/browse/entity-x"))
        for bad in ("http://www.netflix.com/title/1", "https://netflix.com.evil.example/", "file:///etc/passwd",
                    "https://example.com/?u=https://www.netflix.com/", None, "https://www.netflix.com" + "/a" * 300):
            self.assertFalse(mp_where.can_open(bad), bad)


if __name__ == "__main__":
    unittest.main()
