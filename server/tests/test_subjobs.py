"""Subtitle jobs a phone can find again, and the sound analysis shared by two requests (agent 1.46)."""
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_subs  # noqa: E402
import mp_subsync  # noqa: E402

try:
    import numpy as np
except ImportError:
    np = None


def of(full, sub="1"):
    return {"full": full, "kind": "download", "lang": "en", "provider": "bsplayer", "sub": sub}


class Jobs(unittest.TestCase):
    def setUp(self):
        self.s = mp_subs.Subtitles({}, lambda: None)
        self.go = threading.Event()
        self.runs = 0

    def work(self, job):
        self.runs += 1
        job["phase"] = "fit"
        self.go.wait(5)
        return {"name": "Film.en.srt"}

    def wait_done(self, jid):
        for _ in range(200):
            if self.s.jobs[jid]["done"]:
                return
            time.sleep(0.01)
        self.fail("the job didn't end")

    def test_the_same_request_joins_the_running_job(self):
        a = self.s.start_job(self.work, "download", of("/x/Film.mkv"))
        self.assertEqual(self.s.start_job(self.work, "download", of("/x/Film.mkv")), a)
        other = self.s.start_job(self.work, "download", of("/x/Film.mkv", "2"))
        self.assertNotEqual(other, a)
        self.go.set()
        self.wait_done(a)
        self.wait_done(other)
        self.assertEqual(self.runs, 2)
        again = self.s.start_job(self.work, "download", of("/x/Film.mkv"))  # finished: asked for anew
        self.assertNotEqual(again, a)
        self.wait_done(again)

    def test_listed_for_its_film_while_running_and_after(self):
        a = self.s.start_job(self.work, "download", of("/x/Film.mkv"))
        self.assertEqual(self.s.jobs_of("/x/Other.mkv"), [])
        for _ in range(200):
            if self.s.jobs[a]["phase"] == "fit":
                break
            time.sleep(0.01)
        with mock.patch.dict(mp_subsync._analysing, {"/x/Film.mkv": {"at": time.time() - 30, "from": 0, "seconds": 600, "total": 2400}}):
            j = self.s.jobs_of("/x/Film.mkv")[0]
        for early in ({"at": None, "from": 0, "seconds": 0, "total": 2400}, {"at": time.time() - 9, "from": 20, "seconds": 24, "total": 2400}):
            with mock.patch.dict(mp_subsync._analysing, {"/x/Film.mkv": early}):  # too early to say how long
                self.assertIsNone(mp_subsync.analysis("/x/Film.mkv")["eta"])
        self.assertEqual((j["id"], j["done"], j["lang"], j["provider"], j["sub"]), (a, False, "en", "bsplayer", "1"))
        self.assertEqual(j["pct"], 25)
        self.assertAlmostEqual(j["eta"], 90, delta=2)
        self.assertNotIn("of", j)
        self.assertNotIn("full", j)
        self.go.set()
        self.wait_done(a)
        j = self.s.jobs_of("/x/Film.mkv")[0]
        self.assertTrue(j["done"])
        self.assertEqual(j["result"]["name"], "Film.en.srt")
        self.s.jobs[a]["ended"] -= 1801
        self.assertEqual(self.s.jobs_of("/x/Film.mkv"), [])

    def test_a_long_running_job_is_not_forgotten(self):
        a = self.s.start_job(self.work, "download", of("/x/Film.mkv"))
        self.s.jobs[a]["started"] -= 4000
        b = self.s.start_job(self.work, "download", of("/x/Other.mkv"))
        self.assertIn(a, self.s.jobs)
        self.go.set()
        self.wait_done(a)
        self.wait_done(b)

    def test_a_failure_is_listed_too(self):
        def bad(job):
            raise mp_subs.SubsError("limit")
        a = self.s.start_job(bad, "download", of("/x/Film.mkv"))
        self.wait_done(a)
        self.assertEqual(self.s.jobs_of("/x/Film.mkv")[0]["error"], "limit")


class Cache(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.film = os.path.join(self.tmp.name, "Film.mkv")
        with open(self.film, "wb") as f:
            f.write(b"x" * 100)
        p = mock.patch.object(mp_subsync, "cache_dir", lambda: os.path.join(self.tmp.name, "cache"))
        p.start()
        self.addCleanup(p.stop)

    @unittest.skipUnless(np, "numpy missing")
    def test_two_at_once_analyse_once_and_a_moved_film_not_again(self):
        calls = []

        def analyse(*a):
            calls.append(1)
            self.assertIsNotNone(mp_subsync.analysis(self.film))
            time.sleep(0.2)
            return np.ones(100 * mp_subsync.SAMPLE, dtype=np.uint8)
        with mock.patch.object(mp_subsync, "_analyse", analyse), mock.patch.object(mp_subsync, "_silero", lambda: None), \
                mock.patch.object(mp_subsync, "_libs", lambda: (np, object())), \
                mock.patch.object(mp_subsync, "audio_track", lambda v: 0), \
                mock.patch.object(mp_subsync, "_duration", lambda v: 100.0):
            got = []
            ts = [threading.Thread(target=lambda: got.append(len(mp_subsync.speech(self.film)))) for _ in range(2)]
            [t.start() for t in ts]
            [t.join(10) for t in ts]
            self.assertEqual((got, len(calls)), ([10000, 10000], 1))
            self.assertIsNone(mp_subsync.analysis(self.film))
            os.mkdir(os.path.join(self.tmp.name, "Films"))
            moved = os.path.join(self.tmp.name, "Films", "Film.mkv")
            shutil.move(self.film, moved)
            self.assertEqual(len(mp_subsync.speech(moved)), 10000)
            self.assertEqual(len(calls), 1)

    def test_no_subtitle_track_no_full_read(self):
        asked = []

        def run(cmd, **kw):
            asked.append(cmd)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        with mock.patch.object(mp_subsync.subprocess, "run", run):
            self.assertEqual(mp_subsync.embedded(self.film), [])
        self.assertEqual(len(asked), 1)
        self.assertNotIn("packet", " ".join(asked[0]))


if __name__ == "__main__":
    unittest.main()
