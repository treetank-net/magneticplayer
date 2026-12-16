"""Casting with on-the-fly transcoding (agent 1.38+, mp_live): the session's lifecycle, the VOD playlist, waiting for a
segment vs restarting ffmpeg past the transcoded part, pausing ffmpeg far ahead, cleanup, adoption after an agent
restart, and serving the playlist and segments with a ticket in the path. ffmpeg is a stub that writes segment files
when told to."""
import io
import json
import os
import shutil
import signal
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_api_live  # noqa: E402
import mp_live  # noqa: E402
from mp_core import ApiError  # noqa: E402
from mp_devices import Devices  # noqa: E402

ENC = {"encoder": "h264_nvenc", "label": "NVIDIA NVENC", "hw": True}
INFO = {"duration": 100.0, "video": {"codec": "av1", "bits": 10, "height": 1080},
        "audio": [{"index": 0, "codec": "opus", "lang": "eng", "title": None, "default": True, "channels": 6}]}


class FakeRun:
    """Stands in for mp_detached.Detached: records signals; `produce(k)` writes the next k segments."""

    def __init__(self, d, cmd, start):
        self.dir, self.cmd, self.start = d, cmd, start
        self.next = start
        self.rc = None
        self.signals = []
        self.id = f"ffmpeg-{start:04d}"
        self.err = []

    def produce(self, k=1):
        for _ in range(k):
            with open(os.path.join(self.dir, mp_live.seg_name(self.next)), "wb") as f:
                f.write(b"TS%d" % self.next)
            self.next += 1

    def poll(self):
        return self.rc

    def terminate(self):
        self.signals.append("TERM")
        if self.rc is None:
            self.rc = -15

    def send_signal(self, sig):
        self.signals.append(sig)

    def err_tail(self, n=5):
        return self.err[-n:]

    def progress(self):
        return {"speed": "3.5x"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="mp-live-")
        self.base = os.path.join(self.tmp, "live")
        self.film = os.path.join(self.tmp, "film.mkv")
        open(self.film, "wb").close()
        self.now = 1000.0
        self.runs = []
        self.logs = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def spawn(self, d, cmd, meta):
        r = FakeRun(d, cmd, meta["start"])
        self.runs.append(r)
        return r

    def live(self):
        return mp_live.Live(lambda *a: self.logs.append(a), base=self.base, spawn=self.spawn, clock=lambda: self.now,
                            encoder=lambda: ENC, monitor=False)


class Lifecycle(Base):
    def test_start_buffer_then_startable(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        self.assertEqual(st["state"], "running")
        self.assertFalse(st["startable"])
        self.assertTrue(os.path.isdir(os.path.join(self.base, st["id"])))
        self.runs[-1].produce(2)
        self.assertFalse(lv.status()["startable"])
        self.runs[-1].produce(1)
        st = lv.status()
        self.assertTrue(st["startable"])
        self.assertEqual(st["ready_to"], 12)
        self.assertEqual(st["speed"], 3.5)

    def test_start_at_a_position(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0, start=41.5)
        self.assertEqual(st["start"], 40)
        self.assertEqual(self.runs[-1].start, 10)
        cmd = self.runs[-1].cmd
        self.assertIn("-ss", cmd)
        self.assertEqual(cmd[cmd.index("-ss") + 1], "40")
        self.assertEqual(cmd[cmd.index("-start_number") + 1], "10")
        self.assertEqual(cmd[cmd.index("-output_ts_offset") + 1], "40")

    def test_same_film_reuses_the_session(self):
        lv = self.live()
        a = lv.start(self.film, "Film", INFO, 0)
        self.runs[-1].produce(5)
        b = lv.start(self.film, "Film", INFO, 0)
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(len(self.runs), 1)

    def test_another_film_replaces_it(self):
        lv = self.live()
        a = lv.start(self.film, "Film", INFO, 0)
        other = os.path.join(self.tmp, "other.mkv")
        open(other, "wb").close()
        b = lv.start(other, "Other", INFO, 0)
        self.assertNotEqual(a["id"], b["id"])
        self.assertIn("TERM", self.runs[0].signals)
        self.assertFalse(os.path.exists(os.path.join(self.base, a["id"])))
        self.assertIsNone(lv.get(a["id"]))

    def test_another_audio_track_replaces_it(self):
        lv = self.live()
        a = lv.start(self.film, "Film", INFO, 0)
        b = lv.start(self.film, "Film", INFO, 1)
        self.assertNotEqual(a["id"], b["id"])

    def test_stop_cleans_up(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        self.runs[-1].produce(3)
        self.assertTrue(lv.stop(st["id"]))
        self.assertIn("TERM", self.runs[-1].signals)
        self.assertEqual(os.listdir(self.base), [])
        self.assertIsNone(lv.status())
        self.assertFalse(lv.stop(st["id"]))

    def test_idle_session_ends(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        self.now += mp_live.IDLE - 1
        self.assertTrue(lv.tick())
        self.now += 2
        self.assertFalse(lv.tick())
        self.assertIsNone(lv.get(st["id"]))
        self.assertFalse(os.path.exists(os.path.join(self.base, st["id"])))

    def test_no_encoder_or_length(self):
        lv = mp_live.Live(print, base=self.base, spawn=self.spawn, encoder=lambda: None, monitor=False)
        with self.assertRaises(mp_live.LiveError):
            lv.start(self.film, "Film", INFO, 0)
        lv = self.live()
        with self.assertRaises(mp_live.LiveError):
            lv.start(self.film, "Film", {**INFO, "duration": None}, 0)

    def test_failed_ffmpeg_is_an_error_and_doesnt_loop(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        r = self.runs[-1]
        r.err, r.rc = ["Invalid data found"], 1
        st = lv.status()
        self.assertEqual(st["state"], "error")
        self.assertIn("Invalid data", st["error"])
        self.assertIsNone(lv.segment(st["id"], 0, wait=0.3, step=0.05))  # one retry
        self.runs[-1].err, self.runs[-1].rc = ["Invalid data found"], 1
        lv.status()
        with self.assertRaises(mp_live.LiveError):
            lv.segment(st["id"], 0, wait=0.3, step=0.05)


class Playlist(Base):
    def test_vod_playlist_of_the_whole_film(self):
        lv = self.live()
        st = lv.start(self.film, "Film", {**INFO, "duration": 10.5}, 0)
        text = lv.playlist(st["id"])
        self.assertIn("#EXT-X-PLAYLIST-TYPE:VOD", text)
        self.assertTrue(text.rstrip().endswith("#EXT-X-ENDLIST"))
        self.assertEqual(text.count("#EXTINF"), 3)
        self.assertIn("#EXTINF:2.500,\ns00002.ts", text)
        self.assertIn(f"#EXT-X-TARGETDURATION:{mp_live.SEG}", text)
        self.assertIsNone(lv.playlist("0" * 16))

    def test_a_few_ms_past_the_last_segment_is_no_segment(self):
        # a 420.008 s film whose last frame is before 420: ffmpeg made s00104 last, never s00105
        lv = self.live()
        st = lv.start(self.film, "Film", {**INFO, "duration": 420.008}, 0)
        text = lv.playlist(st["id"])
        self.assertEqual(text.count("#EXTINF"), 105)
        self.assertIn("#EXTINF:4.008,\ns00104.ts\n#EXT-X-ENDLIST", text)
        self.assertIn("#EXT-X-TARGETDURATION:4\n", text)
        lv.stop()
        st = lv.start(self.film, "Film2", {**INFO, "duration": 8.45}, 0)  # 0.45 s tail: inside the last segment
        self.assertIn("#EXT-X-TARGETDURATION:4\n", lv.playlist(st["id"]))
        self.assertEqual(lv.playlist(st["id"]).count("#EXTINF"), 2)

    def test_frames_ending_before_the_last_segment_end_the_film_there(self):
        lv = self.live()
        st = lv.start(self.film, "Film", {**INFO, "duration": 20.0}, 0)  # 5 segments listed
        r = self.runs[-1]
        r.produce(4)
        r.rc = 0  # ffmpeg ran out of frames before segment 4
        self.assertEqual(lv.status(st["id"])["state"], "done")
        self.assertIsNone(lv.segment(st["id"], 4, wait=0.2, step=0.05))
        self.assertEqual(len(self.runs), 1)  # no restart at the missing tail
        self.assertTrue(lv.segment(st["id"], 3, wait=0.2).endswith("s00003.ts"))

    def test_an_early_clean_exit_counts_as_a_failure(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        r = self.runs[-1]
        r.produce(3)
        r.rc = 0  # stopped in the middle of the film without an error code
        lv.status(st["id"])
        self.assertIsNone(lv.get(st["id"]).eof)
        self.assertEqual(len(lv.get(st["id"]).fails), 1)


class Seeking(Base):
    def test_request_inside_the_run_waits(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        r = self.runs[-1]
        r.produce(2)
        threading.Timer(0.2, lambda: r.produce(2)).start()
        p = lv.segment(st["id"], 3, wait=3, step=0.05)
        self.assertTrue(p.endswith("s00003.ts"))
        self.assertEqual(len(self.runs), 1)

    def test_seek_past_the_transcoded_part_restarts_there(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        self.runs[-1].produce(3)
        n = 3 + mp_live.AHEAD_WAIT + 5
        threading.Timer(0.2, lambda: self.runs[-1].produce(1)).start()
        p = lv.segment(st["id"], n, wait=3, step=0.05)
        self.assertEqual(len(self.runs), 2)
        self.assertIn("TERM", self.runs[0].signals)
        self.assertEqual(self.runs[1].start, n)
        self.assertTrue(p.endswith(mp_live.seg_name(n)))
        s = lv.status()
        self.assertEqual(s["position"], n * mp_live.SEG)
        self.assertEqual(s["ready_to"], (n + 1) * mp_live.SEG)
        # back inside what is already there: served at once, no new run
        self.assertTrue(lv.segment(st["id"], 1, wait=0.1).endswith("s00001.ts"))
        self.assertEqual(len(self.runs), 2)

    def test_old_request_doesnt_pull_ffmpeg_back(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        self.runs[-1].produce(1)
        res = {}
        t = threading.Thread(target=lambda: res.update(p=lv.segment(st["id"], 2, wait=5, step=0.05)))
        t.start()
        time.sleep(0.1)
        lv.segment(st["id"], 20, wait=0.1, step=0.05)  # the seek
        t.join(3)
        self.assertFalse(t.is_alive())
        self.assertIsNone(res["p"])
        self.assertEqual([r.start for r in self.runs], [0, 20])

    def test_out_of_range(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        self.assertIsNone(lv.segment(st["id"], 25, wait=0.1))  # 100 s = segments 0..24
        self.assertIsNone(lv.segment("f" * 16, 0, wait=0.1))


class Throttle(Base):
    def test_ffmpeg_pauses_far_ahead_and_goes_on(self):
        lv = self.live()
        st = lv.start(self.film, "Film", {**INFO, "duration": 3600.0}, 0)
        r = self.runs[-1]
        r.produce(mp_live.MAX_AHEAD // mp_live.SEG + 2)
        lv.segment(st["id"], 0, wait=0.1)
        lv.tick()
        self.assertEqual(r.signals, [signal.SIGSTOP])
        self.assertEqual(lv.status()["state"], "paused")
        lv.segment(st["id"], (mp_live.MAX_AHEAD - mp_live.RESUME_AHEAD) // mp_live.SEG + 5, wait=0.1)
        lv.tick()
        self.assertEqual(r.signals, [signal.SIGSTOP, signal.SIGCONT])

    def test_old_segments_are_deleted(self):
        lv = self.live()
        st = lv.start(self.film, "Film", {**INFO, "duration": 3600.0}, 0)
        r = self.runs[-1]
        behind = mp_live.KEEP_BEHIND // mp_live.SEG
        r.produce(behind + 20)
        lv.segment(st["id"], behind + 10, wait=0.1)
        lv.tick()
        d = os.path.join(self.base, st["id"])
        self.assertFalse(os.path.exists(os.path.join(d, "s00009.ts")))
        self.assertTrue(os.path.exists(os.path.join(d, "s00010.ts")))

    def test_a_gap_ahead_after_a_seek_back_is_filled(self):
        lv = self.live()
        st = lv.start(self.film, "Film", {**INFO, "duration": 3600.0}, 0)
        self.runs[-1].produce(10)  # 0-9
        lv.segment(st["id"], 500, wait=0.1)  # a seek far ahead: a run from 500
        self.assertEqual(self.runs[-1].start, 500)
        far = self.runs[-1]
        far.produce(5)
        lv.segment(st["id"], 2, wait=0.1)  # back into the first run's part, still on disk: no restart for it
        self.assertIs(self.runs[-1], far)
        lv.tick()
        self.assertIs(self.runs[-1], far)  # right after the seek it may be a late request: the new run stays
        self.now += 20
        lv.tick()
        self.assertEqual(self.runs[-1].start, 10)  # the gap after segment 9 is being made
        self.assertIn("TERM", far.signals)
        n = len(self.runs)
        lv.tick()
        self.assertEqual(len(self.runs), n)  # once
        self.runs[-1].produce(3)
        lv.tick()
        self.assertEqual(len(self.runs), n)
        fill = self.runs[-1]
        fill.produce(500 - 13)  # up to the far run's first segment
        lv.tick()
        self.assertIn("TERM", fill.signals)  # it doesn't make 500… again
        self.assertEqual(len(self.runs), n)

    def test_no_gap_fill_far_ahead_or_at_the_end(self):
        lv = self.live()
        st = lv.start(self.film, "Film", {**INFO, "duration": 20.0}, 0)
        r = self.runs[-1]
        r.produce(5)
        r.rc = 0
        lv.segment(st["id"], 1, wait=0.1)
        lv.tick()
        self.assertEqual(len(self.runs), 1)  # the film is whole

    def test_no_gap_fill_where_ffmpeg_failed(self):
        lv = self.live()
        st = lv.start(self.film, "Film", {**INFO, "duration": 3600.0}, 0)
        r = self.runs[-1]
        r.produce(4)
        r.rc = 1  # broke at segment 4 (counted as a failure of the run from 0)
        lv.segment(st["id"], 3, wait=0.1)
        lv.tick()
        self.assertEqual(self.runs[-1].start, 4)  # one try at the gap
        self.runs[-1].rc = 1
        lv.tick()
        lv.tick()
        self.assertEqual(len(self.runs), 2)  # not again and again


class Adopt(Base):
    def _session(self, sid, last):
        d = os.path.join(self.base, sid)
        os.makedirs(d)
        with open(os.path.join(d, "session.json"), "w") as f:
            json.dump({"full": self.film, "duration": 100.0, "audio": 0, "encoder": "h264_nvenc", "last": last,
                       "run_start": 0}, f)
        open(os.path.join(d, "s00000.ts"), "wb").close()
        return d

    def test_restart_adopts_a_fresh_session_and_clears_the_rest(self):
        fresh = self._session("a" * 16, self.now - 30)
        old = self._session("b" * 16, self.now - mp_live.ADOPT_MAX - 5)
        junk = os.path.join(self.base, "c" * 16)
        os.makedirs(junk)
        lv = self.live()
        self.assertTrue(os.path.isdir(fresh))
        self.assertFalse(os.path.exists(old))
        self.assertFalse(os.path.exists(junk))
        st = lv.status("a" * 16)
        self.assertEqual(st["state"], "idle")
        self.assertEqual(st["ready_to"], 4)
        # the receiver asks on: ffmpeg starts where it is missing
        lv.segment("a" * 16, 1, wait=0.1)
        self.assertEqual(self.runs[-1].start, 1)

    def test_a_failed_session_is_not_adopted(self):
        # 1.38.0 on a GTX 970: the AV1 run failed after a broken s00000.ts; after a restart the session came back
        # "idle", the same film reused it, segment 0 counted as ready and ffmpeg never started again
        d = self._session("a" * 16, self.now - 30)
        with open(os.path.join(d, "session.json")) as f:
            data = json.load(f)
        data["error"] = "Task finished with error code"
        with open(os.path.join(d, "session.json"), "w") as f:
            json.dump(data, f)
        lv = self.live()
        self.assertIsNone(lv.session)
        self.assertFalse(os.path.exists(d))

    def test_a_failure_is_saved(self):
        lv = self.live()
        st = lv.start(self.film, "Film", INFO, 0)
        self.runs[-1].err, self.runs[-1].rc = ["Invalid data found"], 1
        lv.status()
        with open(os.path.join(self.base, st["id"], "session.json")) as f:
            self.assertIn("Invalid data", json.load(f)["error"])

    def test_stale_only_is_removed(self):
        self._session("b" * 16, self.now - mp_live.ADOPT_MAX - 5)
        lv = self.live()
        self.assertIsNone(lv.session)
        self.assertEqual(os.listdir(self.base), [])


class Command(unittest.TestCase):
    def test_nvenc_command(self):
        cmd = mp_live.ffmpeg_cmd("/f.mkv", "h264_nvenc", 1, 0, "/out")
        self.assertNotIn("-ss", cmd)
        self.assertIn("0:a:1", cmd)
        self.assertEqual(cmd[cmd.index("-force_key_frames") + 1], f"expr:gte(t,n_forced*{mp_live.SEG})")
        self.assertEqual(cmd[cmd.index("-maxrate") + 1], "10M")
        self.assertEqual(cmd[cmd.index("-preset") + 1], "p4")
        self.assertIn("-forced-idr", cmd)
        self.assertEqual(cmd[cmd.index("-c:a") + 1], "aac")
        self.assertEqual(cmd[cmd.index("-hls_segment_filename") + 1], "/out/s%05d.ts")
        self.assertIn("temp_file+independent_segments", cmd)

    def test_no_audio(self):
        cmd = mp_live.ffmpeg_cmd("/f.mkv", "libx264", None, 3, "/out")
        self.assertNotIn("-c:a", cmd)
        self.assertEqual(cmd[cmd.index("-maxrate") + 1], "10M")


class FakeReq:
    def __init__(self):
        self.status, self.headers, self.extra_headers = None, {}, []
        self.wfile = io.BytesIO()

    def send_response(self, code):
        self.status = code

    def send_header(self, k, v):
        self.headers[k] = v

    def end_headers(self):
        pass


class FakeApp:
    def __init__(self, live, devices):
        self.live, self.devices = live, devices
        self.stream_lock = threading.Lock()
        self.watch = {}


class Serving(Base):
    def setUp(self):
        super().setUp()
        self.devices = Devices(os.path.join(self.tmp, "devices.json"), "legacy-token-for-tests")
        self.lv = self.live()
        self.app = FakeApp(self.lv, self.devices)
        self.sid = self.lv.start(self.film, "Film", INFO, 0)["id"]

    def get(self, name, tk=None, method="GET"):
        tk = tk or self.devices.ticket(mp_api_live.scope(self.sid))[0]
        req = FakeReq()
        mp_api_live.hls(req, self.app, method, self.sid, tk, name)
        return req

    def test_playlist_with_a_ticket(self):
        url, _ = mp_api_live.playlist_url(self.app, "http://h:8765", self.sid)
        self.assertRegex(url, rf"^http://h:8765/hls/{self.sid}/\d+\.[0-9a-f]+/index\.m3u8$")
        tk = url.split("/")[-2]
        req = self.get("index.m3u8", tk)
        self.assertEqual(req.status, 200)
        self.assertEqual(req.headers["Content-Type"], "application/vnd.apple.mpegurl")
        self.assertIn(b"s00000.ts", req.wfile.getvalue())

    def test_bad_ticket_or_another_sessions_ticket(self):
        with self.assertRaises(ApiError) as e:
            self.get("index.m3u8", "123.abc")
        self.assertEqual(e.exception.status, 401)
        other = self.devices.ticket(mp_api_live.scope("0" * 16))[0]
        with self.assertRaises(ApiError):
            self.get("index.m3u8", other)

    def test_segment_served_and_film_marked_in_use(self):
        self.runs[-1].produce(1)
        req = self.get("s00000.ts")
        self.assertEqual(req.status, 200)
        self.assertEqual(req.headers["Content-Type"], "video/mp2t")
        self.assertEqual(req.wfile.getvalue(), b"TS0")
        self.assertIn(os.path.realpath(self.film), self.app.watch)

    def test_head_doesnt_wait_and_ended_session_is_404(self):
        with self.assertRaises(ApiError) as e:
            self.get("s00001.ts", method="HEAD")
        self.assertEqual(e.exception.status, 503)
        self.lv.stop()
        with self.assertRaises(ApiError) as e:
            self.get("index.m3u8")
        self.assertEqual(e.exception.status, 404)

    def test_stopping_the_cast_ends_its_live_session(self):
        import mp_api_player

        class Casts:
            def __init__(s, sid):
                s.sid, s.calls = sid, []

            def hls_session(s, dev=None):
                return s.sid

            def control(s, cmd, value=None, dev=None):
                s.calls.append(cmd)
                return {"ok": True}

        class Req:
            def __init__(s, body):
                s.b, s.sent = body, None

            def body(s):
                return s.b

            def send_json(s, o):
                s.sent = o

        self.app.casts = Casts(self.sid)
        mp_api_player.cast_cmd(Req({"cmd": "pause"}), self.app)
        self.assertIsNotNone(self.lv.get(self.sid))
        mp_api_player.cast_cmd(Req({"cmd": "stop"}), self.app)
        self.assertEqual(self.app.casts.calls, ["pause", "stop"])
        self.assertIsNone(self.lv.get(self.sid))


if __name__ == "__main__":
    unittest.main()


class InputPreTest(unittest.TestCase):
    """ffmpeg's own AV1 decoder works only through a hardware decoder: with -hwaccel on a card without AV1 decoding
    (GTX 970) the first frame failed. AV1 files get dav1d; other files and software encoders are unchanged."""

    def setUp(self):
        import mp_media
        self.m, self.saved = mp_media, mp_media.probe
        self.codec = "av1"
        mp_media.probe = lambda path, low=False: {"video": {"codec": self.codec}}

    def tearDown(self):
        self.m.probe = self.saved

    def test_av1_with_hwaccel_gets_dav1d(self):
        self.assertEqual(self.m.input_pre(["-hwaccel", "cuda"], "x.mkv"), ["-hwaccel", "cuda", "-c:v", "libdav1d"])

    def test_other_codecs_and_no_hwaccel_unchanged(self):
        self.assertEqual(self.m.input_pre([], "x.mkv"), [])
        self.assertEqual(self.m.input_pre(["-vaapi_device", "/dev/dri/renderD128"], "x.mkv"),
                         ["-vaapi_device", "/dev/dri/renderD128"])
        self.codec = "h264"
        self.assertEqual(self.m.input_pre(["-hwaccel", "cuda"], "x.mkv"), ["-hwaccel", "cuda"])

    def test_live_command_uses_it(self):
        cmd = mp_live.ffmpeg_cmd("x.mkv", "h264_nvenc", 0, 0, "/tmp/out")
        i = cmd.index("-i")
        self.assertEqual(cmd[i - 2:i], ["-c:v", "libdav1d"])
