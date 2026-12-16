"""Archive encoding by time, quality and space (agent 1.39+): the model, its calibration, the offered picture
heights, per-preset speeds and the encode of a chosen point."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_media  # noqa: E402
import mp_tasks_jobs  # noqa: E402
import mp_tasks_shrink  # noqa: E402
import mp_tasks_tradeoff  # noqa: E402
import mp_tradeoff  # noqa: E402
from mp_tasks_common import TaskError  # noqa: E402

FILM = "/mp-test-lib/Sintel (2010)/Sintel (2010).mkv"
ALL = ["libsvtav1", "libx265", "libx264", "hevc_nvenc", "h264_nvenc", "av1_nvenc"]
PXS = 1920 * 1080 * 3600 * 100  # 100 hours of 1080p


class Points(unittest.TestCase):
    def test_available(self):
        pts = mp_tradeoff.available(ALL)
        self.assertIn("svt:6", pts)
        self.assertIn("nvenc_hevc:p7", pts)
        self.assertNotIn("nvenc_av1:p7", pts)  # ffmpeg lists it for every NVIDIA card: only when detection found it
        self.assertIn("nvenc_av1:p7", mp_tradeoff.available(ALL, av1_gpu=True))
        self.assertEqual([p for p in mp_tradeoff.available(["libx265"])], ["x265:slow", "x265:medium", "x265:fast"])

    def test_args(self):
        a = mp_tradeoff.args("svt:6", 34, threads=4)
        self.assertEqual(a[a.index("-preset") + 1], "6")
        self.assertEqual(a[a.index("-crf") + 1], "34")
        self.assertIn("lp=3", a)
        a = mp_tradeoff.args("nvenc_hevc:p7", 27)
        self.assertEqual(a[a.index("-cq") + 1], "27")
        self.assertEqual(a[a.index("-preset") + 1], "p7")
        self.assertIn("pools=4", " ".join(mp_tradeoff.args("x265:slow", 22, threads=4)))


class Model(unittest.TestCase):
    def model(self, cal=None, clock=None):
        return mp_tradeoff.Model(mp_tradeoff.available(ALL), cal, threads=4, clock=clock)

    def test_slower_is_smaller_and_longer(self):
        m = self.model()
        self.assertLess(m.bytes_pxs("svt:4", 93), m.bytes_pxs("svt:6", 93))
        self.assertLess(m.bytes_pxs("svt:6", 93), m.bytes_pxs("svt:8", 93))
        self.assertGreater(m.work_pxs("svt:4"), m.work_pxs("svt:6"))
        self.assertLess(m.work_pxs("nvenc_hevc:p7"), m.work_pxs("svt:8"))

    def test_quality_costs_space(self):
        m = self.model()
        self.assertGreater(m.bytes_pxs("svt:6", 96), m.bytes_pxs("svt:6", 90))
        self.assertLess(m.q_for("svt:6", 96), m.q_for("svt:6", 90))  # a lower CRF for better quality
        self.assertAlmostEqual(m.vmaf_for("svt:6", m.q_for("svt:6", 93)), 93, delta=1)

    def test_tradeoff_shape(self):
        pts = self.model().tradeoff(PXS, 600 << 30)
        p6 = next(p for p in pts if p["id"] == "svt:6")
        self.assertEqual(p6["codec"], "av1")
        self.assertEqual(p6["status"], "research")
        self.assertEqual(len(p6["curve"]), mp_tradeoff.VMAF_RANGE[1] - mp_tradeoff.VMAF_RANGE[0] + 1)
        self.assertTrue(all(c["bytes"] <= 600 << 30 for p in pts for c in p["curve"]))  # never more than now
        # 100 h of 1080p at p6 on 4 threads: days of work, a few hundred GB at most
        self.assertTrue(24 * 3600 < p6["work_s"] < 30 * 24 * 3600, p6["work_s"])

    def test_order_of_magnitude(self):
        # an hour of 1080p at p8, VMAF 93: about a gigabyte (the constant was once a thousand times too small)
        gb = 1920 * 1080 * 3600 * self.model().bytes_pxs("svt:8", 93) / 1e9
        self.assertTrue(0.5 < gb < 3, gb)

    def test_file_by_file(self):
        m = self.model()
        px = 1920 * 1080 * 3600
        one = m.bytes_pxs("svt:6", 93) * px
        files = [(px, 10 * one, 0.5 * one, 0.85),   # encoded: picture + the sound that stays
                 (px, 1.1 * one, 0, 0.85)]          # would gain under 15 %: stays as it is
        p = next(x for x in m.tradeoff_files(files) if x["id"] == "svt:6")
        b93 = next(c for c in p["curve"] if c["vmaf"] == 93)["bytes"]
        self.assertAlmostEqual(b93, 1.5 * one + 1.1 * one, delta=2)
        self.assertEqual(p["files"], 1)
        self.assertAlmostEqual(p["work_s"], px * m.work_pxs("svt:6"), delta=1)

    def test_clock_cap_slows_the_processor_only(self):
        fast, slow = self.model(), self.model(clock=(3400, 2000))
        self.assertAlmostEqual(slow.work_pxs("svt:6") / fast.work_pxs("svt:6"), 1.7, places=2)
        self.assertEqual(slow.work_pxs("nvenc_hevc:p7"), fast.work_pxs("nvenc_hevc:p7"))


class Calibration(unittest.TestCase):
    def rec(self, point, q, vmaf, bytes_, cpu=None, wall=10.0, pxs=1920 * 1080 * 10):
        return {"point": point, "q": q, "vmaf": vmaf, "bytes": bytes_, "pxs": pxs, "cpu_s": cpu, "wall_s": wall}

    def test_line_size_and_speed(self):
        prior = mp_tradeoff.Model(["svt:8", "svt:6", "x265:medium"])
        pxs = 1920 * 1080 * 10
        twice = prior.bytes_pxs("svt:8", 93) * pxs * 2
        cal = mp_tradeoff.calibrate([
            self.rec("svt:8", 30, 95, twice * 1.3, cpu=2 * mp_tradeoff.prior_time("svt:8") * pxs),
            self.rec("svt:8", 40, 91, twice * 0.6, cpu=2 * mp_tradeoff.prior_time("svt:8") * pxs),
        ])["svt"]
        self.assertAlmostEqual(cal["vslope"], 0.4, places=3)
        self.assertAlmostEqual(cal["q93"], 35, places=3)
        self.assertGreater(cal["size"], 1.3)  # this content is harder than the prior's film
        self.assertAlmostEqual(cal["speed"], 2.0, places=3)  # this processor is half as fast
        m = mp_tradeoff.Model(["svt:8", "svt:6", "x265:medium"], {"svt": cal})
        self.assertEqual(m.status("svt:8"), "measured")
        self.assertEqual(m.status("svt:6"), "calibrated")
        self.assertEqual(m.status("x265:medium"), "borrowed")
        # an unmeasured processor family borrows the content and the processor
        self.assertAlmostEqual(m.work_pxs("x265:medium") / prior.work_pxs("x265:medium"), 2.0, places=3)

    def test_measured_size_line_and_point_scale(self):
        # 4 VMAF between the two CRFs and 4x the size: size doubles every 2 VMAF; the model meets both measurements
        b = 100000
        cal = mp_tradeoff.calibrate([self.rec("nvenc_hevc:p7", 30, 95, 4 * b), self.rec("nvenc_hevc:p7", 38, 91, b)])
        c = cal["nvenc_hevc"]
        self.assertAlmostEqual(c["vdouble"], 2.0, places=3)
        m = mp_tradeoff.Model(["nvenc_hevc:p7", "nvenc_hevc:p4"], cal)
        pxs = 1920 * 1080 * 10
        self.assertAlmostEqual(m.bytes_pxs("nvenc_hevc:p7", 93) * pxs, 2 * b, delta=1)
        # one more measured point of the family keeps its own scale, the rest share the family's
        cal = mp_tradeoff.calibrate([self.rec("svt:8", 30, 95, 4 * b), self.rec("svt:8", 40, 91, b), self.rec("svt:6", 35, 93, b)])
        m = mp_tradeoff.Model(["svt:8", "svt:6", "svt:4"], cal)
        self.assertAlmostEqual(m.bytes_pxs("svt:6", 93) * pxs, b, delta=1)

    def test_psnr_only_keeps_the_prior_line(self):
        cal = mp_tradeoff.calibrate([self.rec("svt:8", 32, None, 50000, cpu=5)])["svt"]
        self.assertNotIn("vslope", cal)
        self.assertNotIn("q93", cal)
        self.assertIn("size", cal)


class Heights(unittest.TestCase):
    def test_offered(self):
        self.assertEqual(mp_tasks_jobs.offered_heights(1080), [0, 720, 480, 360, 240])
        self.assertEqual(mp_tasks_jobs.offered_heights(2160), [0, 1080, 720, 480, 360])
        self.assertEqual(mp_tasks_jobs.offered_heights(4320), [0, 2160, 1080, 720, 480])
        self.assertEqual(mp_tasks_jobs.offered_heights(360), [0, 240, 144])
        self.assertEqual(mp_tasks_jobs.offered_heights(0), [0])

    def test_px_seconds(self):
        info = {"duration": 10, "video": {"width": 1920, "height": 800}}
        self.assertEqual(mp_tasks_tradeoff.px_seconds(info, 0), 1920 * 800 * 10)
        self.assertEqual(mp_tasks_tradeoff.px_seconds(info, 400), 960 * 400 * 10)


def fact(codec="h264", height=1080, size=7 << 30):
    return {"size": size, "real": FILM,
            "info": {"duration": 5150, "audio": [{"index": 1, "codec": "ac3", "channels": 6}],
                     "video": {"codec": codec, "height": height, "width": height * 16 // 9, "pix_fmt": "yuv420p"}}}


class Profiler:
    def points(self):
        return mp_tradeoff.available(ALL)

    def model(self):
        return mp_tradeoff.Model(self.points())


class Planner(mp_tasks_jobs.JobsMixin, mp_tasks_tradeoff.TradeoffMixin):
    profiler = Profiler()

    def _cost(self, info, pr, to_h, enc, k=1.0):
        return 1 << 30, 3600.0


class Setting(unittest.TestCase):
    def test_validation(self):
        p = Planner()
        self.assertEqual(p.encode_setting({"point": "svt:6", "q": 34}), ("svt:6", 34, "av1", "cpu"))
        self.assertEqual(p.encode_setting({"point": "nvenc_hevc:p7", "crf": "27"})[2:], ("hevc", "gpu"))
        for bad in ({"point": "svt:1", "q": 30}, {"point": "nvenc_av1:p7", "q": 30}, {"point": "svt:6", "q": 99},
                    {"point": "svt:6"}, "svt:6"):
            with self.assertRaises(TaskError):
                p.encode_setting(bad)

    def test_pick_with_a_point(self):
        c = Planner()._pick("encode", fact(), FILM, {"codec": "av1", "_point": ["svt:6", 34], "height": 720},
                            {"torrents": {}, "enc": "cpu"})
        i = c["item"]
        self.assertEqual((i["point"], i["q"], i["to_height"], i["to_codec"]), ("svt:6", {"crf": 34, "cq": 34}, 720, "av1"))
        est, work = c["cost"]("cpu")
        self.assertTrue(0 < est < fact()["size"])
        self.assertTrue(1200 < work < 4 * 3600, work)  # 86 minutes of 720p at preset 6 on 4 threads

    def test_sound_options(self):
        o = {"codec": "hevc", "loudness": True, "audio_fix": False}
        i = Planner()._pick("encode", fact(), FILM, o, {"torrents": {}, "enc": "cpu"})["item"]
        self.assertTrue(i["loudness"])
        self.assertTrue(i["no_audio_fix"])
        self.assertNotIn("loudness", Planner()._pick("encode", fact(), FILM, {"codec": "hevc"}, {"torrents": {}, "enc": "cpu"})["item"])

    def test_small_heights(self):
        i = Planner()._pick("encode", fact("hevc", 360, 2 << 30), FILM, {"codec": "hevc", "height": 144},
                            {"torrents": {}, "enc": "cpu"})["item"]
        self.assertEqual((i["to_height"], i["profile"]), (144, "mini"))


class Runner(mp_tasks_shrink.ShrinkMixin):
    def __init__(self, cfg=None):
        self.cfg = cfg or {}


INFO = {"duration": 60, "audio": [{"index": 1, "codec": "ac3", "channels": 6}], "video": {"codec": "h264", "height": 1080}}
NV = {"gpu": {"encoder": "hevc_nvenc", "label": "NVENC", "hw": True, "pre": ["-hwaccel", "cuda"], "vf": "format=yuv420p",
              "args": [], "bframes": True}}


class PlanApi(unittest.TestCase):
    def test_encode_options_reach_the_planner(self):
        # the endpoint passes only known options on: 1.39.0 dropped setting/audio_fix/loudness (the plan ignored them)
        import mp_api_tasks
        got = {}

        class Tasks:
            def _matcher(self, scope):
                return None

            def plan_job(self, kind, opts, scope):
                got.update(opts)
                return {}

        class Req:
            def body(self):
                return {"kind": "encode", "height": 720, "setting": {"point": "svt:6", "q": 38}, "audio_fix": False,
                        "loudness": True}

            def send_json(self, d):
                return d

        class App:
            tasks = Tasks()

        mp_api_tasks.plan(Req(), App())
        self.assertEqual(got, {"height": 720, "setting": {"point": "svt:6", "q": 38}, "audio_fix": False, "loudness": True})


class Command(unittest.TestCase):
    def cmd(self, item, enc="cpu"):
        pr = mp_tasks_shrink._item_profile(dict({"profile": "same"}, **item))
        with mock.patch.object(mp_media, "detect_hevc", return_value=NV):
            return Runner()._shrink_cmd("in.mkv", "out.mkv", INFO, pr, enc, to_h=1080, loudness=bool(item.get("loudness")))

    def test_svt_point(self):
        c = self.cmd({"q": {"crf": 34, "cq": 34}, "to_codec": "av1", "point": "svt:5"})
        self.assertEqual(c[c.index("-preset") + 1], "5")
        self.assertEqual(c[c.index("-crf") + 1], "34")
        self.assertNotIn("hvc1", c)

    def test_card_point(self):
        c = self.cmd({"q": {"crf": 27, "cq": 27}, "to_codec": "hevc", "point": "nvenc_hevc:p7"}, "gpu")
        self.assertIn("hevc_nvenc", c)
        self.assertIn("cuda", c)  # the card's input options go before -i
        self.assertLess(c.index("cuda"), c.index("-i"))
        self.assertIn("hvc1", c)

    def test_loudness(self):
        c = self.cmd({"q": {"crf": 34, "cq": 34}, "to_codec": "av1", "point": "svt:6", "loudness": True})
        self.assertTrue(any("loudnorm" in x for x in c))
        self.assertEqual(c[c.index("-c:a:0") + 1], "aac")


class Speed(unittest.TestCase):
    def test_preset_without_its_own_number(self):
        r = Runner({"shrink_speed": {"cpu_av1": 2_000_000}, "av1_preset": 6})
        with mock.patch.object(mp_tasks_shrink, "detected", return_value={"cpu": {"encoder": "libsvtav1"}}):
            self.assertEqual(r._av1_speed("cpu", "av1"), "6")
            self.assertAlmostEqual(r._speed("cpu", "av1", "6"), 2_000_000 / 2.22, places=0)
            self.assertEqual(r._speed("cpu", "av1", "8"), 2_000_000)
            r.cfg["shrink_speed"]["cpu_av1_p6"] = 1_000_000
            self.assertEqual(r._speed("cpu", "av1", "6"), 1_000_000)
            self.assertIsNone(r._av1_speed("gpu", "av1"))
            self.assertIsNone(r._av1_speed("cpu", "hevc"))


if __name__ == "__main__":
    unittest.main()
