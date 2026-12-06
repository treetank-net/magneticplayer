"""Downloads in the catalog (mp_dlstate, agent 1.34+) against stub parts of the agent: no torrent client, no IMDb
index, temporary files only.

Run: python3 -m unittest discover -s server/tests   (from the repository root)
"""
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import mp_api_catalog  # noqa: E402
import mp_api_torrents  # noqa: E402
import mp_catalog  # noqa: E402
import mp_dlstate  # noqa: E402
import mp_library  # noqa: E402

MB = 1 << 20
NOTLD = "tt0063350"   # Night of the Living Dead (1968), public domain
NOSF = "tt0013442"    # Nosferatu (1922)
SERIES = "tt0000001"  # a stand-in series id (the tests have no IMDb index)


class Backend:
    def __init__(self):
        self.torrents, self.files_of = {}, {}

    def list(self):
        return [dict(t) for t in self.torrents.values()]

    def files(self, tid):
        return self.torrents[tid]["save_path"], self.files_of.get(tid, [])


class Jobs:
    def __init__(self):
        self.items = []

    def add(self, tid, **kw):
        self.items.insert(0, dict({"id": tid, "added": time.time() + len(self.items)}, **kw))

    def all(self):
        return [dict(j) for j in self.items]

    def get(self, tid):
        return next((dict(j) for j in self.items if j["id"] == tid), None)

    def set_meta(self, tid, **kw):
        for j in self.items:
            if j["id"] == tid:
                j.update(kw)


class Ident:
    def __init__(self, guess=None):
        self.g, self.calls = guess or {}, 0
        self.index = Index()

    def guess(self, name, files=None, nfo=None):
        self.calls += 1
        return dict(self.g)


class Index:
    db = True

    def get(self, imdb):
        return {"imdb": imdb, "kind": "series" if imdb == SERIES else "movie"}

    def many(self, ids):
        return {}


class Library:
    def __init__(self, roots):
        self._roots, self.walks = roots, 0

    def roots(self):
        return [dict(r, index=i, exists=True, exclude=[], visible=r.get("visible", "all")) for i, r in enumerate(self._roots)]

    def invalidate(self):
        self.walks += 1


class Catalog:
    def __init__(self):
        self.redone, self.ids = [], set()

    def redo(self, paths):
        self.redone += paths

    def has_imdb(self, imdb):
        return imdb in self.ids


class App:
    def __init__(self, tmp, guess=None):
        self.cfg = {"id": "srv1"}
        self.down = os.path.join(tmp, "downloads")
        self.private = os.path.join(tmp, "private")
        os.makedirs(self.down)
        os.makedirs(self.private)
        self.backend, self.jobs, self.ident = Backend(), Jobs(), Ident(guess)
        self.library = Library([{"id": "aaa", "name": "Downloads", "path": self.down, "tags": []},
                                {"id": "bbb", "name": "Private", "path": self.private, "tags": [], "visible": ["phone2"]}])
        self.catalog = Catalog()


def log(*a):
    pass


class DownloadsTest(unittest.TestCase):
    def setUp(self):
        self.tmpd = tempfile.TemporaryDirectory()
        self.app = App(self.tmpd.name)
        self.dl = mp_dlstate.Downloads(self.app, log)
        mp_library.set_viewer(None)

    def tearDown(self):
        mp_library.set_viewer(None)
        self.tmpd.cleanup()

    def torrent(self, tid, name, progress, state="Downloading", eta=720, where=None):
        self.app.backend.torrents[tid] = {"id": tid, "name": name, "progress": progress, "state": state, "eta": eta,
                                          "down_rate": 2 * MB, "size": 700 * MB, "save_path": where or self.app.down}

    def tick(self):
        self.dl.tick(self.app.backend.list())
        self.dl._list = (0.0, [])  # the next public() reads the client again

    def test_completed_while_restarting_is_caught_up(self):
        # the agent's first look after a restart: a recent app download without done_at is caught up, an old one
        # only stamped, a torrent that isn't the app's (no job) stays the library as it was
        self.app.jobs.add("old", name="Nosferatu (1922)", imdb=NOSF)
        self.app.jobs.set_meta("old", added=time.time() - 3 * 86400)
        self.app.jobs.add("new", name="Night of the Living Dead (1968)", imdb=NOTLD, dl_seen=True)
        self.app.jobs.add("unseen", name="x", imdb=NOSF)  # recent, but completed before this code saw it
        self.torrent("unseen", "x", 100.0, state="Seeding")
        self.torrent("old", "Nosferatu (1922)", 100.0, state="Seeding")
        self.torrent("new", "Night of the Living Dead (1968)", 100.0, state="Seeding")
        self.torrent("other", "x", 100.0, state="Seeding")
        self.tick()
        self.assertEqual(self.app.library.walks, 1)
        self.assertTrue(self.app.jobs.get("new")["done_at"])
        self.assertIn("new", self.dl.done)
        self.assertNotIn("old", self.dl.done)
        self.assertNotIn("unseen", self.dl.done)
        self.assertTrue(self.app.jobs.get("old")["done_at"])
        self.assertTrue(self.app.jobs.get("unseen")["done_at"])
        self.tick()  # nothing again on the next look
        self.assertEqual(self.app.library.walks, 1)

    def test_done_between_ticks_is_not_gone(self):
        # the client says 100 % before the next tick records it: the entry is "done" at once, never missing
        self.app.jobs.add("t1", name="Night", imdb=NOTLD)
        self.torrent("t1", "Night", 60.0)
        self.tick()
        self.app.backend.torrents["t1"].update(progress=100.0, state="Seeding")
        self.dl._list = (0.0, [])
        [x] = self.dl.public()
        self.assertEqual((x["state"], x["progress"]), ("done", 100.0))
        self.tick()
        self.assertEqual(self.dl.public()[0]["state"], "done")

    def test_title_of_a_job(self):
        self.assertEqual(mp_dlstate.job_imdb({"imdb": NOTLD}), (NOTLD, "app"))
        sure = {"imdb": NOSF, "confidence": "high", "why": ["IMDb: Nosferatu (1922)"]}
        self.assertEqual(mp_dlstate.job_imdb({"imdb": "bad", "guess": sure}), (NOSF, "guess"))
        self.assertEqual(mp_dlstate.job_imdb({"guess": dict(sure, confidence="medium")}), (None, None))
        # a folder remembered from an earlier choice makes the folder sure, not the title
        self.assertEqual(mp_dlstate.job_imdb({"guess": dict(sure, why=["your earlier choice"])}), (None, None))
        self.assertEqual(mp_dlstate.job_imdb({"auto_guess": sure}), (NOSF, "guess"))

    def test_downloading_entry(self):
        self.app.jobs.add("t1", name="Night of the Living Dead (1968)", imdb=NOTLD, kind="movie", magnet="magnet:?xt=…")
        self.torrent("t1", "Night of the Living Dead (1968)", 34.2)
        [x] = self.dl.public()
        self.assertEqual((x["imdb"], x["id"], x["kind"], x["state"], x["progress"], x["eta"]),
                         (NOTLD, "t1", "movie", "downloading", 34.2, 720))
        self.assertEqual((x["source"], x["imdb_from"], x["server"]), ("magnet", "app", "srv1"))
        self.assertNotIn("in_catalog", x)
        self.assertEqual(self.dl.public(NOSF), [])  # ?imdb= filter

    def test_eta_unknown_and_states(self):
        self.app.jobs.add("t1", imdb=NOTLD, torrent_url="https://archive.org/download/x/x_archive.torrent")
        self.torrent("t1", "x", 3.0, state="Queued", eta=0)
        [x] = self.dl.public()
        self.assertEqual((x["state"], x["eta"], x["source"]), ("queued", None, "archive"))
        self.assertEqual(mp_dlstate.norm_eta(-1), None)
        self.assertEqual(mp_dlstate.state_of({"progress": 50, "state": "Allocating"}), "checking")

    def test_without_a_title_not_listed(self):
        self.app.jobs.add("t1", name="home video")
        self.torrent("t1", "home video", 10)
        self.assertEqual(self.dl.public(), [])

    def test_recognised_once_when_the_app_sent_no_id(self):
        self.app.ident.g = {"imdb": NOSF, "kind": "movie", "confidence": "high", "why": ["IMDb: Nosferatu (1922)"]}
        self.app.jobs.add("t1", name="Nosferatu.1922.1080p")
        self.torrent("t1", "Nosferatu.1922.1080p", 5)
        self.tick()
        self.tick()
        self.assertEqual(self.app.ident.calls, 1)
        [x] = self.dl.public()
        self.assertEqual((x["imdb"], x["imdb_from"]), (NOSF, "guess"))

    def test_unnamed_magnet_waits_for_its_name(self):
        self.app.jobs.add("abcd", name=None)
        self.torrent("abcd", "abcd", 0)
        self.tick()
        self.assertEqual(self.app.ident.calls, 0)

    def test_completion_wakes_the_catalog_once(self):
        self.app.jobs.add("t1", name="Night", imdb=NOTLD)
        self.app.jobs.set_meta("t1", added=time.time() - mp_dlstate.CATCH_UP - 60)
        self.torrent("t1", "Night", 100, state="Seeding")
        self.tick()  # first look: complete already (and not recent) = the old library
        self.assertEqual((self.app.library.walks, self.dl.public()), (0, []))
        self.app.jobs.add("t2", name="Nosferatu", imdb=NOSF)
        self.torrent("t2", "Nosferatu", 99.9)
        self.tick()
        self.assertEqual(self.app.library.walks, 0)
        self.app.backend.torrents["t2"].update(progress=100, state="Seeding")
        self.tick()
        self.tick()
        self.assertEqual(self.app.library.walks, 1)
        self.assertEqual(self.app.catalog.redone, [os.path.join(self.app.down, "Nosferatu")])
        [x] = self.dl.public()
        self.assertEqual((x["imdb"], x["state"], x["progress"], x["eta"], x["in_catalog"]), (NOSF, "done", 100, None, False))
        self.app.catalog.ids.add(NOSF)
        self.assertTrue(self.dl.public()[0]["in_catalog"])
        # removed from the client by "End seeding": still "done" for a while, then gone
        del self.app.backend.torrents["t2"]
        self.dl._list = (0.0, [])
        self.assertEqual(self.dl.public()[0]["state"], "done")
        self.dl.done["t2"] -= mp_dlstate.DONE_KEEP + 1
        self.assertEqual(self.dl.public(), [])

    def test_cancelled_download_disappears(self):
        self.app.jobs.add("t1", imdb=NOTLD)
        self.torrent("t1", "Night", 12)
        self.assertEqual(len(self.dl.public()), 1)
        del self.app.backend.torrents["t1"]
        self.dl._list = (0.0, [])
        self.assertEqual(self.dl.public(), [])

    def test_series_episodes(self):
        self.app.jobs.add("t1", imdb=SERIES, kind="series", season=1)
        self.torrent("t1", "Show.S01", 40)
        self.app.backend.files_of["t1"] = [
            {"path": "Show.S01/Show.S01E02.mkv", "size": 300 * MB, "progress": 10.0},
            {"path": "Show.S01/Show.S01E01.mkv", "size": 300 * MB, "progress": 100.0},
            {"path": "Show.S01/Sample/sample.mkv", "size": 5 * MB, "progress": 100.0},
            {"path": "Show.S01/Show.S01E01.srt", "size": 1, "progress": 100.0}]
        [x] = self.dl.public()
        self.assertEqual(x["season"], 1)
        self.assertEqual(x["episodes"], [{"season": 1, "episode": 1, "progress": 100.0},
                                         {"season": 1, "episode": 2, "progress": 10.0}])

    def test_folder_the_device_does_not_see(self):
        self.app.jobs.add("t1", imdb=NOTLD)
        self.torrent("t1", "Night", 12, where=self.app.private)
        self.app.jobs.add("t2", imdb=NOSF)
        self.torrent("t2", "Nosferatu", 12)
        mp_library.set_viewer("phone1", "member")
        self.assertEqual([x["imdb"] for x in self.dl.public()], [NOSF])
        mp_library.set_viewer("phone2", "member")
        self.assertEqual(sorted(x["imdb"] for x in self.dl.public()), sorted([NOTLD, NOSF]))


class Afterdl:
    def __init__(self, enabled=True):
        self.on, self.seen, self.runs = enabled, set(), set()

    def decided(self, tid):
        return not self.on or tid in self.seen

    def has_runs(self, tid):
        return tid in self.runs


class DownloadedNotifyTest(unittest.TestCase):
    """"Downloaded: <name>" for the phone that added a download, unless an after download run says "ready"."""

    def setUp(self):
        self.tmpd = tempfile.TemporaryDirectory()
        self.app = App(self.tmpd.name)
        self.app.afterdl = Afterdl()
        self.dl = mp_dlstate.Downloads(self.app, log)
        mp_library.set_viewer(None)

    def tearDown(self):
        self.tmpd.cleanup()

    def complete(self, tid, name, by="phone1", **kw):
        self.app.jobs.add(tid, name=name, by=by, **kw)
        self.app.backend.torrents[tid] = {"id": tid, "name": name, "progress": 50, "state": "Downloading", "eta": 9,
                                          "down_rate": 1, "size": 1, "save_path": self.app.down}
        self.dl.tick(self.app.backend.list())
        self.app.backend.torrents[tid].update(progress=100, state="Seeding")
        self.dl.tick(self.app.backend.list())

    def test_waits_for_after_download_then_notifies(self):
        self.dl.tick([])  # first look
        self.complete("t1", "Nosferatu.1922", imdb=NOSF, kind="movie")
        self.dl.settle()  # after download has not looked at it yet
        self.assertEqual(self.dl.mine("phone1"), [])
        self.app.afterdl.seen.add("t1")  # looked, no run (a small file, a source switched off)
        self.dl.settle()
        [x] = self.dl.mine("phone1")
        self.assertEqual((x["id"], x["name"], x["imdb"], x["kind"], x["afterdl"], x["source"]),
                         ("t1", "Nosferatu.1922", NOSF, "movie", False, "magnet"))
        self.assertEqual(self.dl.mine("phone2"), [])  # another phone's download
        self.assertEqual(self.dl.mine("phone1", since=x["at"]), [])  # already told
        self.assertEqual(self.dl.mine("phone1", until=x["at"] - 1), [])  # after the answer's "now"

    def test_a_run_will_say_ready(self):
        self.dl.tick([])
        self.complete("t1", "Night", torrent_url="https://archive.org/x.torrent")
        self.app.afterdl.seen.add("t1")
        self.app.afterdl.runs.add("t1")
        self.dl.settle()
        [x] = self.dl.mine("phone1")
        self.assertEqual((x["afterdl"], x["imdb"], x["source"]), (True, None, "archive"))

    def test_after_download_off_and_undecided_too_long(self):
        self.app.afterdl.on = False
        self.dl.tick([])
        self.complete("t1", "A")
        self.dl.settle()
        self.assertEqual(len(self.dl.mine("phone1")), 1)
        self.app.afterdl.on = True
        self.complete("t2", "B")
        self.dl._settle["t2"] -= mp_dlstate.SETTLE_MAX + 1
        self.dl.settle()
        self.assertEqual([x["id"] for x in self.dl.mine("phone1")], ["t1", "t2"])

    def test_a_download_without_a_device_notifies_nobody(self):
        self.dl.tick([])
        self.complete("t1", "A", by=None)
        self.app.afterdl.on = False
        self.dl.settle()
        self.assertEqual(self.dl.mine(None), [])
        self.assertEqual(self.dl.mine("phone1"), [])

    def test_in_the_mine_answer(self):
        import mp_api_config

        class Adl(Afterdl):
            def mine(self, device, since=0.0):
                return {"now": time.time(), "running": 0, "questions": [], "done": []}
        self.app.afterdl = Adl(enabled=False)
        self.app.downloads = self.dl
        self.dl.tick([])
        self.complete("t1", "Nosferatu.1922", imdb=NOSF)
        self.dl.settle()
        r = Req({})
        r.device = "phone1"
        mp_api_config.afterdl_mine(r, self.app, {"since": "0"})
        self.assertEqual([x["id"] for x in r.out["downloaded"]], ["t1"])

    def test_titles_from_the_index(self):
        self.app.ident.index.many = lambda ids: {NOSF: {"title": "Nosferatu", "year": 1922, "genres": ["Horror"]}}
        self.app.jobs.add("t1", name="x", imdb=NOSF)
        self.app.jobs.add("t2", name="y", imdb=NOTLD)
        for tid in ("t1", "t2"):
            self.app.backend.torrents[tid] = {"id": tid, "name": tid, "progress": 5, "state": "Downloading", "eta": 9,
                                              "down_rate": 1, "size": 1, "save_path": self.app.down}
        got = {x["imdb"]: (x["title"], x["year"], x["genres"]) for x in self.dl.public()}
        self.assertEqual(got, {NOSF: ("Nosferatu", 1922, ["Horror"]), NOTLD: (None, None, [])})


class TitleMetaTest(unittest.TestCase):
    def test_validation_and_kind(self):
        a = App.__new__(App)
        a.ident = Ident()
        self.assertEqual(mp_api_torrents.title_meta(a, {}), {})
        self.assertEqual(mp_api_torrents.title_meta(a, {"imdb": "nm0000001"}), {})
        self.assertEqual(mp_api_torrents.title_meta(a, {"imdb": NOTLD}), {"imdb": NOTLD, "kind": "movie"})
        self.assertEqual(mp_api_torrents.title_meta(a, {"imdb": SERIES, "season": "2", "episode": 4}),
                         {"imdb": SERIES, "kind": "series", "season": 2, "episode": 4})
        self.assertEqual(mp_api_torrents.title_meta(a, {"imdb": NOSF, "kind": "series", "season": "x"}),
                         {"imdb": NOSF, "kind": "series"})


class Req:
    def __init__(self, body=None):
        self.out, self._body = None, body or {}

    def body(self):
        return self._body

    def send_json(self, x):
        self.out = x
        return x


class TitleChangeTest(unittest.TestCase):
    """The magnet dialog's "For: <title>": set, changed or cleared after the download was added."""

    def test_set_change_clear(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp, {"imdb": NOSF, "kind": "movie", "confidence": "high", "why": []})
            dl = mp_dlstate.Downloads(app, log)
            app.jobs.add("t1", name="Nosferatu.1922", guess={"imdb": NOSF, "confidence": "high", "why": []})
            app.backend.torrents["t1"] = {"id": "t1", "name": "Nosferatu.1922", "progress": 5.0, "state": "Downloading",
                                          "eta": 900, "down_rate": 1, "size": 1, "save_path": app.down}
            self.assertEqual(dl.public()[0]["imdb_from"], "guess")
            r = Req({"imdb": SERIES, "season": 1, "episode": 3})
            mp_api_torrents.torrent_title(r, app, "T1")
            self.assertEqual(r.out, {"ok": True, "imdb": SERIES, "kind": "series", "season": 1, "episode": 3})
            dl._list = (0.0, [])
            x = dl.public()[0]
            self.assertEqual((x["imdb"], x["imdb_from"], x["kind"], x["episode"]), (SERIES, "app", "series", 3))
            # "Not a title": cleared, and the sure recognition doesn't come back
            mp_api_torrents.torrent_title(Req({"imdb": None}), app, "t1")
            dl._list = (0.0, [])
            self.assertEqual(dl.public(), [])
            dl.tick(app.backend.list())
            self.assertEqual(app.ident.calls, 0)
            # set again: on the list again, the old season and episode gone
            mp_api_torrents.torrent_title(Req({"imdb": NOTLD}), app, "t1")
            dl._list = (0.0, [])
            x = dl.public()[0]
            self.assertEqual((x["imdb"], x["kind"]), (NOTLD, "movie"))
            self.assertNotIn("episode", x)
            with self.assertRaises(mp_api_torrents.ApiError):
                mp_api_torrents.torrent_title(Req({"imdb": "x"}), app, "t1")
            with self.assertRaises(mp_api_torrents.ApiError):
                mp_api_torrents.torrent_title(Req({"imdb": NOTLD}), app, "ffff")


class CatalogAnswerTest(unittest.TestCase):
    """A progress change goes out with a "same" answer: it never makes the phone fetch the catalog again."""

    def test_same_answer_carries_downloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp)
            app.catalog = mp_catalog.Catalog(os.path.join(tmp, "catalog.json"), {}, app.library, app.ident, log)
            app.downloads = mp_dlstate.Downloads(app, log)
            app.jobs.add("t1", imdb=NOTLD)
            app.backend.torrents["t1"] = {"id": "t1", "name": "Night", "progress": 10.0, "state": "Downloading",
                                          "eta": 900, "down_rate": 1, "size": 1, "save_path": app.down}
            first = Req()
            mp_api_catalog.catalog(first, app, {})
            cursor = first.out["cursor"]
            self.assertEqual(first.out["downloads"][0]["progress"], 10.0)
            app.backend.torrents["t1"]["progress"] = 34.0
            app.downloads._list = (0.0, [])
            again = Req()
            mp_api_catalog.catalog(again, app, {"since": cursor})
            self.assertTrue(again.out["same"])
            self.assertEqual(again.out["cursor"], cursor)
            self.assertEqual(again.out["downloads"][0]["progress"], 34.0)
            alone = Req()
            mp_api_catalog.downloads(alone, app, {"imdb": NOTLD})
            self.assertEqual((alone.out["server"], len(alone.out["items"])), ("srv1", 1))


class CatalogRedoTest(unittest.TestCase):
    def test_items_under_a_completed_torrent_are_redone(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp)
            cat = mp_catalog.Catalog(os.path.join(tmp, "catalog.json"), {}, app.library, app.ident, log)
            v = mp_catalog.ITEM_V
            cat.items = {"aaa/Nosferatu (1922)": {"root_id": "aaa", "rel": "Nosferatu (1922)", "v": v, "imdb": NOSF},
                         "aaa/Show": {"root_id": "aaa", "rel": "Show", "v": v},
                         "aaa/Other.mkv": {"root_id": "aaa", "rel": "Other.mkv", "v": v},
                         "bbb/Nosferatu (1922)": {"root_id": "bbb", "rel": "Nosferatu (1922)", "v": v}}
            n = cat.redo([os.path.join(app.down, "Nosferatu (1922)"), os.path.join(app.down, "Show", "Season 1"),
                          "/elsewhere/Nosferatu (1922)"])
            self.assertEqual(n, 2)
            self.assertEqual({k for k, it in cat.items.items() if it["v"] != v}, {"aaa/Nosferatu (1922)", "aaa/Show"})
            self.assertTrue(cat.has_imdb(NOSF))
            self.assertFalse(cat.has_imdb(NOTLD))


class TitleAboutTest(unittest.TestCase):
    def test_description_for_a_title_on_the_disks_too(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = App(tmp)
            app.ident.online = True
            cat = mp_catalog.Catalog(os.path.join(tmp, "catalog.json"), {}, app.library, app.ident, log)
            cat.wd = {NOSF: {"qid": "Q1", "cast": [], "dir": []}}
            cat._about = lambda qid, lang: ("A 1922 silent film.", "Wikipedia")
            cat.items = {"aaa/Nosferatu (1922)": {"root_id": "aaa", "rel": "Nosferatu (1922)", "file": "Nosferatu (1922)/n.mkv",
                                                  "dir": True, "title": "Nosferatu", "kind": "movie", "imdb": NOSF,
                                                  "size": 1, "added": 1.0, "v": mp_catalog.ITEM_V}}
            t = cat.title(NOSF)
            self.assertTrue(t["have"])
            self.assertEqual((t["about"], t["about_source"]), ("A 1922 silent film.", "Wikipedia"))


if __name__ == "__main__":
    unittest.main()
