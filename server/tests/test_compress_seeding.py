"""Compression of a file that is still seeding (agent 1.34.2): counted instead of dropped silently, and with
end_seeding an item that ends seeding right before the encode."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_tasks_jobs  # noqa: E402
import mp_tasks_shrink  # noqa: E402
from mp_tasks_common import TaskError, _torrent_of  # noqa: E402

FILM = "/mp-test-lib/Sintel (2010)/Sintel (2010).mkv"
FACT = {"size": 7 << 30, "real": FILM,
        "info": {"duration": 5150, "video": {"codec": "h264", "height": 1080, "pix_fmt": "yuv420p"}, "audio": []}}
TORRENTS = {"/mp-test-lib/Sintel (2010)": "abc123"}


class Planner(mp_tasks_jobs.JobsMixin):
    def _cost(self, info, pr, to_h, enc, k=1.0):
        return 2 << 30, 3600.0


class Pick(unittest.TestCase):
    def pick(self, **o):
        return Planner()._pick("compress", FACT, FILM, o, {"torrents": TORRENTS, "enc": "gpu"})

    def test_seeding_is_counted_not_dropped(self):
        self.assertEqual(self.pick(), {"seeding": True})

    def test_seeding_without_the_switch_is_skipped(self):
        self.assertIn("skip", self.pick(skip_seeding=False))

    def test_end_seeding_gives_an_item_with_the_torrent(self):
        c = self.pick(end_seeding=True)
        self.assertEqual(c["item"]["end_seeding"], "abc123")

    def test_not_seeding_has_no_mark(self):
        c = Planner()._pick("compress", FACT, FILM, {"end_seeding": True}, {"torrents": {}, "enc": "gpu"})
        self.assertNotIn("end_seeding", c["item"])

    def test_torrent_of(self):
        self.assertEqual(_torrent_of(FILM, TORRENTS), "abc123")
        self.assertEqual(_torrent_of("/mp-test-lib/Sintel (2010)", TORRENTS), "abc123")
        self.assertIsNone(_torrent_of("/mp-test-lib/Sintel (2010) extra/x.mkv", TORRENTS))


class Backend:
    def __init__(self, tid):
        self.ts = [{"id": tid, "ratio": 2.05, "save_path": "/mp-test-lib", "name": "Sintel (2010)"}]
        self.actions = []

    def list(self):
        return list(self.ts)

    def action(self, tid, what):
        self.actions.append((tid, what))
        self.ts = [t for t in self.ts if t["id"] != tid]


class Runner(mp_tasks_shrink.ShrinkMixin):
    def __init__(self, tid):
        self.be = Backend(tid)
        self.logs = []

    def backend(self):
        return self.be

    def _torrents(self):
        return {os.path.join(t["save_path"], t["name"]): t["id"] for t in self.be.list()}

    def log(self, *a):
        self.logs.append(a)


class EndSeeding(unittest.TestCase):
    def test_removes_the_torrent_and_keeps_files(self):
        r = Runner("abc123")
        i = {"end_seeding": "abc123"}
        r._end_seeding(i, FILM)
        self.assertEqual(r.be.actions, [("abc123", "remove")])  # "remove", not "remove_data"
        self.assertTrue(i["seeding_ended"])

    def test_already_ended_does_nothing(self):
        r = Runner("other")
        r.be.ts = []
        r._end_seeding({"end_seeding": "abc123"}, FILM)
        self.assertEqual(r.be.actions, [])

    def test_another_torrent_is_left_alone(self):
        r = Runner("zzz999")
        with self.assertRaises(TaskError):
            r._end_seeding({"end_seeding": "abc123"}, FILM)
        self.assertEqual(r.be.actions, [])


if __name__ == "__main__":
    unittest.main()
