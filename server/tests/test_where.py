"""Where to watch (mp_where) against canned Wikidata rows, Filmweb answers and service pages: no network, temporary
files only.

Run: python3 -m unittest discover -s server/tests   (from the repository root)
"""
import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import mp_where  # noqa: E402

WD = "http://www.wikidata.org/prop/direct/"
FW = mp_where.FILMWEB


def row(imdb, prop, value):
    return {"imdb": {"value": imdb}, "p": {"value": WD + prop}, "v": {"value": value}}


def name_row(imdb, title, year):
    return {"imdb": {"value": imdb}, "t": {"value": title}, "d": {"value": f"{year}-05-01T00:00:00Z"}}


class Ident:
    online = True


class Pages:
    """Canned pages by URL ((status, final url, body)); records what was asked."""
    def __init__(self, pages):
        self.pages, self.asked = pages, []

    def __call__(self, url):
        self.asked.append(url)
        return self.pages.get(url, (0, url, ""))


class Sparql:
    def __init__(self, rows, names=()):
        self.rows, self.names, self.calls = rows, list(names), 0

    def __call__(self, query):
        self.calls += 1
        rows = self.names if "P1476" in query else self.rows
        return [r for r in rows if f'"{r["imdb"]["value"]}"' in query]


def js(x):
    return (200, "", json.dumps(x))


NF = "https://www.netflix.com/title/"
AC_PAGE = """<html><title>Filme</title>
<img src="https://x/svod_providers/square-clarotv.svg" alt="">
<div class="provider-tile-text"> <div class="provider-tile-primary">Claro TV+</div></div>
<span class="ACrX#data-affiliation-type=svod&amp;data-provider=netflix&amp;data-entity-id=1"></span>
<span class="ACrX#data-affiliation-type=svod&amp;data-provider=hbo-max-pvc&amp;data-entity-id=1"></span>
<span class="ACrX#data-affiliation-type=svod&amp;data-provider=amazon&amp;data-entity-id=1"></span>
<span class="ACrX#data-affiliation-type=vod&amp;data-provider=amazon&amp;data-entity-id=1"></span>
<span class="ACrX#data-affiliation-type=svod&amp;data-provider=clarotv&amp;data-entity-id=1"></span>
<span class="ACrX#data-affiliation-type=svod&amp;data-provider=netflix&amp;data-entity-id=1"></span>
</html>"""
NO_PAGE = """<html><title>Metropolis - strømme online - Streamingguide - Filmweb</title>
<div class="UiXLAq_StreamingProviderList">
<a class="QfVYZa_ProviderLink UiXLAq_StreamingProvider" href="https://www.netflix.com/no-nb/title/1" target="_blank"><img class="i" src="/providerlogos/netflix.svg" alt="Netflix"/></a>
<a class="QfVYZa_ProviderLink UiXLAq_StreamingProvider" href="https://itunes.apple.com/movie/m/id1?uo=5?at=10" target="_blank"><img class="i" src="/providerlogos/NO_Apple_TV_Store_Hvit.svg" alt="Apple TV"/></a>
<a class="QfVYZa_ProviderLink UiXLAq_StreamingProvider" href="https://www.rakuten.tv/no/movies/m?from=filmweb" target="_blank"><img class="i" src="/providerlogos/r.svg" alt="RakutenTv"/></a>
<a class="QfVYZa_ProviderLink UiXLAq_StreamingProvider" href="https://example.no/film/1?utm_source=filmweb.no&amp;utm_medium=site" target="_blank"><img class="i" src="/providerlogos/x.svg" alt="Nytt Kino"/></a>
</div></html>"""
JP_PAGE = """<html><h2 id="vod-list">Metropolis</h2><ul class="vod-service-list">
<li id="vod-detail-amazon" class="vod-service-row"><p class="vod-service-row__status"><span class="stream-badge stream-badge--subscription">見放題</span><span class="vod-service-row__price"> 月額600円（税込）～ </span></p><h3 class="vod-service-row__name">Amazon Prime Video</h3>
<a class="vod-service-row__cta stream-btn--secondary" href="https://primevideojapan.sjv.io/c/1/2/3?u=https%3A%2F%2Fwww.amazon.co.jp%2Fdp%2FB0&amp;subId1=eiga">x</a></li>
<li id="vod-detail-unext" class="vod-service-row"><span class="stream-badge stream-badge--subscription">見放題</span><h3 class="vod-service-row__name">U-NEXT</h3>
<a class="vod-service-row__cta" href="https://www.video.unext.jp/title/SID1/c_txt=b?rid=SID1&amp;utm_medium=a_n">x</a></li>
<li id="vod-detail-apple" class="vod-service-row"><span class="stream-badge stream-badge--sell">購入</span><span class="vod-service-row__price"> 2,100円 </span><h3 class="vod-service-row__name">Apple TV</h3>
<a class="vod-service-row__cta" href="https://tv.apple.com/jp/movie/m/umc.1?ct=eiga">x</a></li>
<li id="vod-detail-fod" class="vod-service-row"><span class="stream-badge stream-badge--rental">レンタル</span><span class="vod-service-row__price"> 385円 </span><h3 class="vod-service-row__name">FODプレミアム</h3>
<a class="vod-service-row__cta" href="https://fod.fujitv.co.jp/title/1/">x</a></li>
</ul><h2 id="vod-introduce">x</h2></html>"""
MP_PAGE = ('<html><script id="__NEXT_DATA__" type="application/json">' + json.dumps({"props": {"initialProps": {
    "pageProps": {"listOfLists": {"item": {"serializedAttributes": {"offers": [
        {"name": "Netflix", "url": "https://www.netflix.com/title/1", "offersFlat": True},
        {"name": "Amazon Video", "url": "http://www.amazon.de/gp/product/B0X/ref=moviepilot?tag=moviepilot21&keep=1",
         "rentable": True, "buyable": True, "priceRent": 3.99, "priceBuy": 8.99},
        {"name": "Apple TV", "data": {"1": {"url": "https://itunes.apple.com/de/tv-season/id1?at=1001lbg8",
                                            "priceBuy": 2.99}, "2": {"url": "https://itunes.apple.com/de/tv-season/id2",
                                                                     "seasonPriceBuy": 2.49, "priceBuy": 0.01}}},
        {"name": "Videobuster", "url": "https://www.videobuster.de/x", "rentable": True},
        {"name": "No link"}]}}}}}}}) + "</script></html>")
HERE_PAGE = (200, NF + "1", 'x "isAvailable":true, "isPlayableOnAdsPlan":true y')
GONE_PAGE = (200, NF + "2", 'x "isAvailable":false y')
PROVIDERS = [{"id": 2, "displayName": "Netflix", "link": "https://www.netflix.com"},
             {"id": 6, "displayName": "Player", "link": "https://player.pl"},
             {"id": 11, "displayName": "Chili", "link": "https://pl.chili.com"},
             {"id": 75, "displayName": "GONET.TV", "link": "https://www.gonet.tv"}]
FW_OFFERS = [
    {"vodProvider": 2, "link": "https://www.netflix.com/pl/title/1", "start": "2020-01-01T00:00:00", "status": 0,
     "end": "2027-01-15T00:00:00"},
    {"vodProvider": 11, "link": "https://pl.chili.com/content/x", "start": "2020-01-01T00:00:00", "status": 0,
     "payments": [{"price": 990, "rent": True}, {"price": 3990, "buy": True}]},
    {"vodProvider": 6, "link": "https://deeplink.player.pl/deeplink/item/detail?itemId=1", "status": 0,
     "start": "2020-01-01T00:00:00", "end": "2099-01-01T00:00:00", "payments": [{"price": 1000, "rent": True}]},
    {"vodProvider": 75, "link": "https://www.gonet.tv/x", "start": "2099-01-01T00:00:00", "status": 0},   # not yet
    {"vodProvider": 75, "link": "https://www.gonet.tv/y", "start": "2001-01-01T00:00:00",
     "end": "2002-01-01T00:00:00", "status": 0},                                                          # over
]


class WhereTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, "where.json")
        mp_where.GAP = 0
        self.egress = mp_where.egress_country
        mp_where.egress_country = lambda fetch: None      # no network in tests; a test sets its own

    def tearDown(self):
        mp_where.egress_country = self.egress
        self.dir.cleanup()

    def make(self, rows, pages, cfg=None, names=()):
        self.sparql, self.pages = Sparql(rows, names), Pages(pages)
        return mp_where.Where(self.path, cfg if cfg is not None else {"where_country": "US"}, Ident(), lambda *a: None,
                              fetch=self.pages, sparql=self.sparql)

    # ---- rules
    def test_netflix_states(self):
        f = Pages({NF + "1": HERE_PAGE, NF + "2": GONE_PAGE, NF + "3": (404, NF + "3", ""),
                   NF + "4": (200, NF + "4", "<html>no data</html>"), NF + "5": (503, NF + "5", "")})
        self.assertEqual(mp_where.check_page("netflix", NF + "1", f), ("here", {"ads": True}))
        for n, want in (("2", "not_here"), ("3", "not_here"), ("4", "unknown"), ("5", "unknown")):
            self.assertEqual(mp_where.check_page("netflix", NF + n, f)[0], want, n)

    def test_hbomax_and_apple_rules(self):
        hb = "https://play.hbomax.com/"
        f = Pages({hb + "show/a": (200, "https://www.hbomax.com/show/52dae4c7-2ab1-4bb9-ab1c-8100fd54e2f9",
                                   "<title>Watch Sintel | HBO Max</title>"),
                   hb + "series/b": (200, "https://www.hbomax.com/", "<title>HBO Max | Stream</title>"),
                   "https://tv.apple.com/pl/show/s": (200, "https://tv.apple.com/pl/show/sintel/s",
                                                      "<title>&lrm;Watch Sintel - Apple TV</title>"),
                   "https://tv.apple.com/pl/movie/i": (200, "https://tv.apple.com/pl/movie/inception/i",
                                                       "<title>‎Inception - Apple TV</title>"),
                   "https://tv.apple.com/pl/movie/g": (404, "https://tv.apple.com/pl/movie/g", "")})
        self.assertEqual(mp_where.check_page("hbomax", hb + "show/a", f)[0], "here")
        self.assertEqual(mp_where.check_page("hbomax", hb + "series/b", f)[0], "not_here")
        self.assertEqual(mp_where.check_page("apple", "https://tv.apple.com/pl/show/s", f)[0], "here")
        self.assertEqual(mp_where.check_page("apple", "https://tv.apple.com/pl/movie/i", f)[0], "unknown")
        self.assertEqual(mp_where.check_page("apple", "https://tv.apple.com/pl/movie/g", f)[0], "not_here")

    def test_phone_rules(self):
        d = mp_where.SERVICES["disney"]["rules"] + mp_where.CHALLENGE_RULES
        m = mp_where.match_rules
        self.assertEqual(m(d, {"url": "https://www.disneyplus.com/pl-pl", "title": "Disney+ Polska"})[0], "not_here")
        self.assertEqual(m(d, {"url": "https://www.disneyplus.com/pl-pl/browse/entity-1",
                               "title": "Oglądaj Sintel | Disney+"})[0], "here")
        self.assertEqual(m(d, {"url": "https://www.disneyplus.com/browse/entity-0",
                               "title": "The page you were looking for cannot be found."})[0], "not_here")
        c = mp_where.SERVICES["crunchyroll"]["rules"] + mp_where.CHALLENGE_RULES
        self.assertEqual(m(c, {"url": "https://www.crunchyroll.com/series/G", "title": "Cierpliwości..."})[0], "challenge")
        p = mp_where.SERVICES["prime"]["rules"]
        self.assertEqual(m(p, {"title": "Prime Video: Sintel", "text": "Wypożycz UHD 9,99 zł Kup UHD 39,99 zł"})[0],
                         "here")
        self.assertEqual(m(p, {"title": "To nie powinno się zdarzyć."})[0], "not_here")

    # ---- Wikidata
    def test_candidates_prefer_newer_property_and_filmweb_id(self):
        got = mp_where.parse_candidates([row("tt0000001", "P7596", "old"), row("tt0000001", "P13902", "entity-x"),
                                         row("tt0000001", "P1874", "1"), row("tt0000009", "P1874", "9"),
                                         row("tt0000001", "P5032", "259945"), row("tt0000001", "P5925", "sintel"),
                                         row("tt0000001", "P8298", "series/urn:hbo:series:G1")], ["tt0000001"])
        self.assertEqual(got, {"tt0000001": {"cand": {"disney": "https://www.disneyplus.com/browse/entity-x",
                                                      "netflix": NF + "1",
                                                      "hbomax": "https://play.hbomax.com/series/urn:hbo:series:G1"},
                                             "fw": 259945, "sid": {"moviepilot": ["series", "sintel"]}}})

    def test_apple_link_uses_the_country_store(self):
        w = self.make([row("tt0000001", "P9751", "umc.cmc.s")],
                      {"https://tv.apple.com/de/show/umc.cmc.s": (404, "https://tv.apple.com/de/show/umc.cmc.s", "")},
                      cfg={"where_country": "DE"})
        o = w.title("tt0000001")["offers"][0]
        self.assertEqual((o["state"], o["link"]), ("not_here", "https://tv.apple.com/de/show/umc.cmc.s"))

    # ---- the services' pages
    def test_title_checks_agent_services_and_leaves_others_to_the_phone(self):
        w = self.make([row("tt0000001", "P1874", "1"), row("tt0000001", "P11330", "GABC")], {NF + "1": HERE_PAGE})
        out = w.title("tt0000001")
        self.assertEqual([(o["service"], o["state"]) for o in out["offers"]], [("netflix", "here"), ("crunchyroll", "phone")])
        self.assertTrue(out["offers"][0]["ads"])
        self.assertTrue(any(r["state"] == "challenge" for r in out["offers"][1]["rules"]))   # the phone gets the rules
        self.assertNotIn("rules", out["offers"][0])
        self.assertEqual(self.pages.asked, [NF + "1"])  # Crunchyroll's page is never fetched by the agent
        # cached: no second Wikidata query or page request, also after a restart
        w2 = mp_where.Where(self.path, {"where_country": "US"}, Ident(), lambda *a: None, fetch=self.pages,
                            sparql=self.sparql)
        self.assertEqual(w2.title("tt0000001")["offers"][0]["state"], "here")
        # two Wikidata queries: the ids, and the title and year for Reelgood's search (US)
        self.assertEqual((self.sparql.calls, len(self.pages.asked)), (2, 1))

    def test_unknown_is_retried_after_an_hour(self):
        w = self.make([row("tt0000001", "P1874", "1")], {})
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "unknown")
        w.db["tt0000001"]["res"]["netflix"]["t"] -= mp_where.UNKNOWN_TTL + 1
        self.pages.pages[NF + "1"] = GONE_PAGE
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "not_here")
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "not_here")
        self.assertEqual(len(self.pages.asked), 2)

    def test_check_switched_off(self):
        w = self.make([row("tt0000001", "P1874", "1")], {NF + "1": HERE_PAGE},
                      cfg={"where_country": "US", "where_check": {"netflix": False}})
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
        self.wait(w)
        again = w.many(["tt0000001", "tt0000002"])
        self.assertEqual(again["pending"], [])
        self.assertEqual(again["items"]["tt0000001"][0]["state"], "here")
        self.assertEqual(again["items"]["tt0000002"][0]["state"], "not_here")

    @staticmethod
    def wait(w):
        for _ in range(100):
            if not w.filling:
                break
            time.sleep(0.02)

    # ---- Filmweb
    def fw_pages(self, fid=259945, offers=FW_OFFERS):
        return {FW + "/vod/providers/list?countryCode=PL": js(PROVIDERS),
                FW + f"/vod/film/{fid}/providers/list?countryCode=PL": js(offers)}

    def test_filmweb_offers(self):
        got = mp_where.parse_filmweb_offers(FW_OFFERS, {p["id"]: p for p in PROVIDERS}, "2026-12-02T10:00:00")
        by = {o["service"]: o for o in got}
        self.assertEqual(set(by), {"netflix", "chili", "player"})
        self.assertEqual((by["netflix"]["kind"], by["netflix"]["until"]), ("sub", "2027-01-15"))
        self.assertEqual((by["chili"]["kind"], by["chili"]["rent_from"], by["chili"]["buy_from"]), ("rent", 9.9, 39.9))
        self.assertEqual((by["player"]["rent_from"], by["player"].get("until")), (10.0, None))

    def test_filmweb_is_the_main_source_in_poland(self):
        pages = self.fw_pages()
        pages[NF + "1"] = GONE_PAGE    # the page check would say not here: Filmweb lists it, so it isn't asked
        w = self.make([row("tt0000001", "P5032", "259945"), row("tt0000001", "P1874", "1"),
                       row("tt0000001", "P8298", "show/x")], pages, cfg={"where_country": "PL"})
        out = w.title("tt0000001")
        got = [(o["service"], o["state"], o["kind"]) for o in out["offers"]]
        self.assertEqual(got[0], ("netflix", "here", "sub"))
        self.assertIn(("chili", "here", "rent"), got)
        self.assertNotIn("hbomax", [g[0] for g in got])      # Filmweb knows the title: a service it doesn't list
        self.assertEqual([u for u in self.pages.asked if not u.startswith(FW)], [])   # isn't asked or shown
        # links handed out by the agent may be opened on the computer, others from those hosts not
        self.assertTrue(w.can_open("https://www.gonet.tv/x") is False)
        self.assertTrue(w.can_open("https://deeplink.player.pl/deeplink/item/detail?itemId=1"))
        # one Filmweb answer a day
        n = len(self.pages.asked)
        w.title("tt0000001")
        self.assertEqual(len(self.pages.asked), n)

    def test_filmweb_untracked_service_is_still_checked(self):
        # Filmweb has Crunchyroll only as a channel inside Prime Video: that offer goes to Prime Video and stays,
        # and Crunchyroll's own page is still checked (by the phone) although Filmweb knows the title
        providers = PROVIDERS + [{"id": 72, "displayName": "Crunchyroll (Prime Video)", "link": "https://www.primevideo.com"}]
        offers = FW_OFFERS[:1] + [{"vodProvider": 72, "link": "https://www.primevideo.com/detail/0X", "status": 0,
                                   "start": "2020-01-01T00:00:00"}]
        pages = {FW + "/vod/providers/list?countryCode=PL": js(providers),
                 FW + "/vod/film/259945/providers/list?countryCode=PL": js(offers)}
        w = self.make([row("tt0000001", "P5032", "259945"), row("tt0000001", "P11330", "GR0"),
                       row("tt0000001", "P8298", "show/x")], pages, cfg={"where_country": "PL"})
        got = [(o["service"], o["name"], o["state"]) for o in w.title("tt0000001")["offers"]]
        self.assertIn(("fw72", "Crunchyroll (Prime Video)", "here"), got)
        self.assertIn(("crunchyroll", "Crunchyroll", "phone"), got)
        self.assertNotIn("hbomax", [g[0] for g in got])       # followed by Filmweb and not listed: not shown
        self.assertEqual([u for u in self.pages.asked if not u.startswith(FW)], [])

    def test_filmweb_search_without_wikidata_id(self):
        pages = self.fw_pages(fid=7)
        pages[FW + "/live/search?query=Metropolis"] = js({"searchHits": [
            {"id": 5, "type": "film"}, {"id": 7, "type": "film"}, {"id": 9, "type": "person"}]})
        pages[FW + "/title/5/info"] = js({"id": 5, "title": "Metropolis", "originalTitle": "Metropolis", "year": 2001})
        pages[FW + "/title/7/info"] = js({"id": 7, "title": "Metropolia", "originalTitle": "Metropolis", "year": 1927})
        w = self.make([row("tt0000001", "P1874", "1")], pages, cfg={"where_country": "PL"},
                      names=[name_row("tt0000001", "Metropolis", 1927)])
        out = w.title("tt0000001")
        self.assertEqual(w.db["tt0000001"]["fw"], 7)
        self.assertIn("chili", [o["service"] for o in out["offers"]])

    def test_filmweb_search_by_the_matched_title(self):
        pages = self.fw_pages(fid=8)
        pages[FW + "/live/search?query=Sintel"] = js({"searchHits": [{"id": 8, "type": "serial", "matchedTitle": "Sintel"}]})
        pages[FW + "/title/8/info"] = js({"id": 8, "title": "Sintel PL", "originalTitle": "Shinteru", "year": 2010})
        w = self.make([row("tt0000001", "P1874", "1")], pages, cfg={"where_country": "PL"},
                      names=[name_row("tt0000001", "Sintel", 2010)])
        w.title("tt0000001")
        self.assertEqual(w.db["tt0000001"]["fw"], 8)

    # ---- moviepilot (Germany)
    def test_moviepilot_offers(self):
        got = mp_where.parse_moviepilot_offers(MP_PAGE)
        by = {o["service"]: o for o in got}
        self.assertEqual(set(by), {"netflix", "prime_store", "itunes", "mp-videobuster"})
        self.assertEqual((by["netflix"]["kind"], by["netflix"]["source"]), ("sub", "moviepilot"))
        # affiliate tags and the http link are cleaned; a series' price is the lowest season's
        self.assertEqual(by["prime_store"]["link"], "https://www.amazon.de/gp/product/B0X?keep=1")
        self.assertEqual((by["prime_store"]["rent_from"], by["prime_store"]["buy_from"], by["prime_store"]["currency"]),
                         (3.99, 8.99, "EUR"))
        self.assertEqual(by["itunes"]["buy_from"], 2.49)
        self.assertIsNone(mp_where.parse_moviepilot_offers("<html>no data</html>"))

    def test_moviepilot_is_joined_with_the_pages_in_germany(self):
        pages = {mp_where.MOVIEPILOT + "serie/sintel": (200, "", MP_PAGE), NF + "1": GONE_PAGE,
                 "https://play.hbomax.com/x": (200, "https://www.hbomax.com/de/de/series/" + "0" * 36, "")}
        w = self.make([row("tt0000001", "P5925", "sintel"), row("tt0000001", "P1874", "1"),
                       row("tt0000001", "P8298", "x")], pages, cfg={"where_country": "DE"})
        out = w.title("tt0000001")
        got = {o["service"]: (o["state"], o["source"]) for o in out["offers"]}
        self.assertEqual(got["netflix"], ("here", "moviepilot"))        # listed: the page check doesn't override it
        self.assertEqual(got["hbomax"], ("here", "agent"))              # not listed: the page check still runs
        self.assertIn("mp-videobuster", got)
        self.assertTrue(w.can_open("https://www.videobuster.de/x"))
        self.assertTrue(any(r["service"] == "moviepilot" and r["host"] == "moviepilot.de"
                            for r in w.settings()["services"]))
        # off by switch, and outside Germany
        w.set_settings({"checks": {"moviepilot": False}}, lambda c: None)
        self.assertNotIn("mp-videobuster", [o["service"] for o in w.title("tt0000001")["offers"]])
        w2 = self.make([row("tt0000002", "P5925", "sintel")], pages, cfg={"where_country": "PL"})
        w2.title("tt0000002")
        self.assertNotIn(mp_where.MOVIEPILOT + "serie/sintel", self.pages.asked)

    # ---- the AlloCiné family (France, Spain, Brazil)
    def test_allocine_offers(self):
        cand = {"netflix": NF + "1"}
        got = mp_where.parse_allocine_offers(AC_PAGE, "https://www.adorocinema.com/filmes/filme-1/", cand)
        by = {o["service"]: o for o in got}
        self.assertEqual(set(by), {"netflix", "prime", "prime_store", "hbomax", "clarotv"})
        self.assertEqual((by["netflix"]["kind"], by["netflix"]["link"]), ("sub", NF + "1"))    # Wikidata's link
        self.assertEqual(by["hbomax"]["link"], "https://www.adorocinema.com/filmes/filme-1/")    # else the page
        self.assertEqual((by["prime"]["kind"], by["prime_store"]["kind"]), ("sub", "rent"))
        self.assertEqual(by["clarotv"]["name"], "Claro TV+")
        self.assertEqual(mp_where.parse_allocine_offers("<html><title>x</title></html>", "u", {}), [])
        self.assertIsNone(mp_where.parse_allocine_offers("", "u", {}))

    def test_allocine_family_by_country(self):
        pages = {"https://www.sensacine.com/peliculas/pelicula-1/": (200, "", AC_PAGE), NF + "1": GONE_PAGE}
        rows = [row("tt0000001", "P1265", "1"), row("tt0000001", "P1267", "9"), row("tt0000001", "P1874", "1")]
        w = self.make(rows, pages, cfg={"where_country": "ES"})
        out = w.title("tt0000001")
        got = {o["service"]: (o["state"], o["source"]) for o in out["offers"]}
        self.assertEqual(got["netflix"], ("here", "sensacine"))      # the film id wins over the series one
        self.assertEqual(out["sources"], [{"source": "sensacine", "name": "SensaCine", "host": "sensacine.com",
                                           "complete": False}])
        self.assertTrue(w.can_open("https://www.sensacine.com/peliculas/pelicula-1/"))
        w2 = self.make([row("tt0000002", "P1265", "1")], pages, cfg={"where_country": "PL"})
        w2.title("tt0000002")
        self.assertEqual([u for u in self.pages.asked if "sensacine" in u], [])

    # ---- Filmweb.no (Norway) and eiga.com (Japan)
    def test_filmwebno_offers(self):
        by = {o["service"]: o for o in mp_where.parse_filmwebno_offers(NO_PAGE)}
        self.assertEqual({k: o["kind"] for k, o in by.items()},
                         {"netflix": "sub", "itunes": "rent", "rakuten": "rent", "no-nytt-kino": "rent"})
        self.assertEqual(by["itunes"]["link"], "https://itunes.apple.com/movie/m/id1")      # "?uo=5?at=…" removed
        self.assertEqual(by["rakuten"]["link"], "https://www.rakuten.tv/no/movies/m")
        self.assertEqual(by["no-nytt-kino"]["link"], "https://example.no/film/1")
        self.assertEqual(by["rakuten"]["name"], "Rakuten TV")
        self.assertEqual(mp_where.parse_filmwebno_offers("<title>X - Streamingguide - Filmweb</title>"), [])
        self.assertIsNone(mp_where.parse_filmwebno_offers("<html>error</html>"))

    def test_eiga_offers(self):
        by = {o["service"]: o for o in mp_where.parse_eiga_offers(JP_PAGE, "https://eiga.com/movie/1/vods/")}
        self.assertEqual({k: o["kind"] for k, o in by.items()},
                         {"prime": "sub", "unext": "sub", "itunes": "rent", "fod": "rent"})
        self.assertEqual(by["prime"]["link"], "https://www.amazon.co.jp/dp/B0")      # the redirect's target
        self.assertNotIn("rent_from", by["prime"])                                  # a plan's price, not the title's
        self.assertEqual(by["unext"]["link"], "https://www.video.unext.jp/title/SID1")
        self.assertEqual((by["itunes"].get("buy_from"), by["itunes"]["currency"]), (2100, "JPY"))
        self.assertEqual(by["fod"]["rent_from"], 385)
        self.assertEqual(mp_where.parse_eiga_offers('<h2 id="vod-list">x</h2><p>none</p>', "u"), [])
        self.assertIsNone(mp_where.parse_eiga_offers("<html></html>", "u"))

    def test_eiga_in_japan(self):
        pages = {"https://eiga.com/movie/7/vods/": (200, "", JP_PAGE)}
        w = self.make([row("tt0000001", "P7222", "7")], pages, cfg={"where_country": "JP"})
        out = w.title("tt0000001")
        self.assertEqual({o["service"]: o["source"] for o in out["offers"]}["fod"], "eiga")
        self.assertEqual(out["sources"][0]["host"], "eiga.com")

    # ---- the country the traffic leaves from (a VPN)
    def test_egress_country_from_the_trace(self):
        f = Pages({mp_where.EGRESS_URL: (200, "", "fl=1\nip=192.0.2.1\nloc=CZ\nwarp=off\n")})
        self.assertEqual(self.egress(f), "CZ")
        self.assertIsNone(self.egress(Pages({mp_where.EGRESS_URL: (200, "", "loc=XX\n")})))
        self.assertIsNone(self.egress(Pages({})))

    def test_server_behind_a_vpn_skips_the_services_pages(self):
        w = self.make([row("tt0000001", "P1874", "1")], {NF + "1": HERE_PAGE}, cfg={"where_country": "PL"})
        w.egress_fn = lambda: "CZ"
        out = w.title("tt0000001")
        self.assertEqual(out["away"], "CZ")
        self.assertEqual([(o["service"], o["state"]) for o in out["offers"]], [("netflix", "unknown")])
        self.assertNotIn(NF + "1", self.pages.asked)         # Netflix would answer for Czechia
        self.assertEqual(w.settings()["egress"], "CZ")
        w.egress_fn, w.egress_at = (lambda: "PL"), 0         # back home: checked, no "away"
        out = w.title("tt0000001")
        self.assertNotIn("away", out)
        self.assertEqual(out["offers"][0]["state"], "here")

    def test_phone_check_from_another_country_is_not_kept(self):
        w = self.make([row("tt0000001", "P11330", "GABC")], {}, cfg={"where_country": "PL"})
        w.title("tt0000001")
        out = w.report({"imdb": "tt0000001", "service": "crunchyroll", "state": "here", "from": "cz"})
        self.assertEqual(out["offers"][0]["state"], "phone")
        out = w.report({"imdb": "tt0000001", "service": "crunchyroll", "state": "here", "from": "PL"})
        self.assertEqual(out["offers"][0]["state"], "here")

    # ---- Reelgood (US, CA, GB, AU, NZ)
    def test_reelgood_film_offers(self):
        page = json.dumps({"slug": "metropolis-1927", "availability": [
            {"source_name": "kanopy", "access_type": 2, "source_data": {"web_link": "https://www.kanopy.com/product/1"}},
            {"source_name": "plutotv", "access_type": 0,
             "source_data": {"web_link": "https://pluto.tv/m/1?utm_medium=deeplink&utm_source=reelgood"}},
            {"source_name": "apple_tv", "access_type": 3, "rental_cost_sd": 3.99, "purchase_cost_hd": 11.99,
             "purchase_cost_sd": 11.99, "source_data": {"web_link": "https://tv.apple.com/us/movie/u?itsct=x&at=1"}},
            {"source_name": "tv_everywhere", "access_type": 1, "source_data": {"web_link": "https://x.example/1"}},
            {"source_name": "brand_new", "access_type": 2, "source_data": {"web_link": "https://new.example/1"}}]})
        by = {o["service"]: o for o in mp_where.parse_reelgood_offers(page, "u", None, "USD")}
        self.assertEqual({k: o["kind"] for k, o in by.items()},
                         {"kanopy": "sub", "plutotv": "free", "itunes": "rent", "rg-brand-new": "sub"})
        self.assertEqual(by["plutotv"]["link"], "https://pluto.tv/m/1")
        self.assertEqual(by["itunes"]["link"], "https://tv.apple.com/us/movie/u")
        self.assertEqual((by["itunes"]["rent_from"], by["itunes"]["buy_from"], by["itunes"]["currency"]),
                         (3.99, 11.99, "USD"))
        self.assertIsNone(mp_where.parse_reelgood_offers("<html>", "u"))

    def test_reelgood_show_offers_from_episodes(self):
        ep = lambda n, rows: {"sequence_number": n, "availability": rows}
        page = json.dumps({"slug": "s-1959", "episodes": {
            "b": ep(2, [{"source_name": "paramount_plus", "access_type": 2, "source_data": {"web_link": "https://p/2"}}]),
            "a": ep(1, [{"source_name": "paramount_plus", "access_type": 2, "source_data": {"web_link": "https://p/1"}},
                        {"source_name": "amazon_buy", "access_type": 3, "purchase_cost_sd": 1.99,
                         "source_data": {"web_link": "https://www.amazon.com/d/1?tag=x"}}])}})
        by = {o["service"]: o for o in mp_where.parse_reelgood_offers(page, "u", None, "USD")}
        self.assertEqual(by["paramount"]["link"], "https://p/1")             # the first episode
        self.assertEqual(by["prime_store"]["link"], "https://www.amazon.com/d/1")
        self.assertNotIn("buy_from", by["prime_store"])                     # a price per episode isn't shown

    def test_reelgood_search_in_the_us(self):
        rg = mp_where.REELGOOD
        pages = {rg + "content/search/content?terms=Metropolis&region=us": js({"items": [
                     {"slug": "metropolis-2001", "title": "Metropolis", "released_on": "2001-05-26", "content_type": "m"},
                     {"slug": "metropolis-1927", "title": "Metropolis", "released_on": "1927-02-06", "content_type": "m"}]}),
                 rg + "content/movie/metropolis-1927?availability=onAnySource&region=us": js({
                     "slug": "metropolis-1927", "availability": [
                         {"source_name": "kanopy", "access_type": 2,
                          "source_data": {"web_link": "https://www.kanopy.com/product/1"}}]})}
        names = [{"imdb": {"value": "tt0000001"}, "t": {"value": "Metropolis"}, "l": {"value": "Metropolis"},
                  "d": {"value": "1927-01-10T00:00:00Z"}}]
        w = self.make([row("tt0000001", "P1874", "1")], dict(pages, **{NF + "1": GONE_PAGE}), names=names)
        out = w.title("tt0000001")
        got = {o["service"]: (o["state"], o["source"]) for o in out["offers"]}
        self.assertEqual(got["kanopy"], ("here", "reelgood"))
        self.assertEqual(w.db["tt0000001"]["found"]["reelgood"], ["film", "metropolis-1927"])
        asked = len(self.pages.asked)
        w.title("tt0000001")
        self.assertEqual(len(self.pages.asked), asked)              # cached: no new search

    def test_reelgood_no_match_is_not_searched_again_soon(self):
        rg = mp_where.REELGOOD
        pages = {rg + "content/search/content?terms=Sintel&region=gb": js({"items": [
            {"slug": "sintel-2015", "title": "Sintel", "released_on": "2015-01-01", "content_type": "m"}]})}
        names = [{"imdb": {"value": "tt0000001"}, "l": {"value": "Sintel"}, "d": {"value": "2010-09-27"}}]
        w = self.make([row("tt0000001", "P1874", "1")], dict(pages, **{NF + "1": GONE_PAGE}),
                      cfg={"where_country": "GB"}, names=names)
        w.title("tt0000001")
        self.assertNotIn("found", w.db["tt0000001"])
        n = len(self.pages.asked)
        w.title("tt0000001")
        self.assertEqual(len(self.pages.asked), n)

    def test_filmweb_search_needs_a_year(self):
        # a series without a date in Wikidata: a namesake film must not be taken for it
        pages = self.fw_pages(fid=5)
        pages[FW + "/live/search?query=Metropolis"] = js({"searchHits": [{"id": 5, "type": "film"}]})
        pages[FW + "/title/5/info"] = js({"id": 5, "title": "Metropolis", "originalTitle": "Metropolis", "year": 2001})
        w = self.make([row("tt0000001", "P1874", "1")], pages, cfg={"where_country": "PL"},
                      names=[{"imdb": {"value": "tt0000001"}, "t": {"value": "Metropolis"}}])
        w.title("tt0000001")
        self.assertNotIn("fw", w.db["tt0000001"])
        self.assertEqual([u for u in self.pages.asked if u.startswith(FW)], [])

    def test_filmweb_empty_list_falls_back_to_the_pages(self):
        pages = self.fw_pages(offers=[])
        pages[NF + "1"] = HERE_PAGE
        w = self.make([row("tt0000001", "P5032", "259945"), row("tt0000001", "P1874", "1")], pages,
                      cfg={"where_country": "PL"})
        out = w.title("tt0000001")
        self.assertEqual([(o["service"], o["state"]) for o in out["offers"]], [("netflix", "here")])

    def test_filmweb_failure_falls_back_to_the_pages(self):
        w = self.make([row("tt0000001", "P5032", "1"), row("tt0000001", "P1874", "1")], {NF + "1": HERE_PAGE},
                      cfg={"where_country": "PL"})
        out = w.title("tt0000001")
        self.assertEqual([(o["service"], o["state"]) for o in out["offers"]], [("netflix", "here")])

    def test_filmweb_off_outside_poland_and_by_switch(self):
        w = self.make([row("tt0000001", "P5032", "259945")], self.fw_pages(), cfg={"where_country": "PL",
                                                                                   "where_check": {"filmweb": False}})
        self.assertEqual(w.title("tt0000001")["offers"], [])
        self.assertEqual(self.pages.asked, [])
        self.assertNotIn("filmweb", [s["service"] for s in self.make([], {}).settings()["services"]])

    # ---- phone and settings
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
        self.assertEqual({x["service"]: x["check"] for x in out["services"]}["paramount"], None)
        self.assertEqual(w.title("tt0000001")["offers"][0]["state"], "unknown")
        out = w.set_settings({"checks": {"netflix": True, "filmweb": False}, "country": "pl", "enabled": False},
                             saved.append)
        self.assertEqual(w.cfg, {"where": False, "where_check": {"filmweb": False}, "where_country": "PL"})
        self.assertEqual((out["country"], out["services"][0]["service"], out["services"][0]["on"]), ("PL", "filmweb", False))
        self.assertTrue(w.title("tt0000001")["offline"])
        self.assertEqual(len(saved), 2)
        for bad in ({"checks": {"nope": True}}, {"country": "Poland"}):
            with self.assertRaises(ValueError):
                w.set_settings(bad, saved.append)

    def test_guess_country(self):
        keys = ("LC_ALL", "LC_MESSAGES", "LANG", "LC_MONETARY", "LC_ADDRESS", "TZ")
        old = {k: os.environ.get(k) for k in keys}
        tab = os.path.join(tempfile.mkdtemp(), "zone.tab")
        with open(tab, "w") as f:
            f.write("# comment\nPL\t+5215+02100\tEurope/Warsaw\nAT\t+4813+01620\tEurope/Vienna\n")
        try:
            for k in keys:
                os.environ.pop(k, None)
            os.environ["LANG"] = "en_US.UTF-8"
            # the time zone wins over an English system
            self.assertEqual(mp_where.guess_country("Europe/Warsaw", tab), "PL")
            # unknown zone: the money locale, then the language's
            os.environ["LC_MONETARY"] = "de_AT.UTF-8"
            self.assertEqual(mp_where.guess_country("Nowhere/Else", tab), "AT")
            os.environ.pop("LC_MONETARY")
            self.assertEqual(mp_where.guess_country("Nowhere/Else", tab), "US")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_open_only_service_pages(self):
        self.assertTrue(mp_where.can_open(NF + "1"))
        self.assertTrue(mp_where.can_open("https://www.disneyplus.com/browse/entity-x"))
        for bad in ("http://www.netflix.com/title/1", "https://netflix.com.evil.example/", "file:///etc/passwd",
                    "https://example.com/?u=https://www.netflix.com/", None, "https://www.netflix.com" + "/a" * 300):
            self.assertFalse(mp_where.can_open(bad), bad)


if __name__ == "__main__":
    unittest.main()
