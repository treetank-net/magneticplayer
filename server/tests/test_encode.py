"""The Encode task (agent 1.35+): one plan kind for codec (HEVC, AV1, H.264), quality, a smaller picture and hours."""
import os
import sys
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_media  # noqa: E402
import mp_tasks_jobs  # noqa: E402
import mp_tasks_shrink  # noqa: E402
from mp_tasks_common import TaskError, in_hours, parse_hours  # noqa: E402

FILM = "/mp-test-lib/Sintel (2010)/Sintel (2010).mkv"


def fact(codec="h264", height=1080, size=7 << 30, width=None):
    return {"size": size, "real": FILM,
            "info": {"duration": 5150, "audio": [],
                     "video": {"codec": codec, "height": height, "width": width or height * 16 // 9, "pix_fmt": "yuv420p"}}}


class Planner(mp_tasks_jobs.JobsMixin):
    def _cost(self, info, pr, to_h, enc, k=1.0):
        return 1 << 30, 3600.0


def pick(f=None, **o):
    return Planner()._pick("encode", f or fact(), FILM, o, {"torrents": {}, "enc": "cpu"})


class Pick(unittest.TestCase):
    def test_h264_to_hevc(self):
        c = pick(codec="hevc")
        self.assertEqual(c["item"]["to_codec"], "hevc")
        self.assertEqual(c["item"]["profile"], "same")
        self.assertEqual(c["item"]["q"], {"crf": 24, "cq": 27})

    def test_same_or_newer_codec_is_left_alone(self):
        self.assertIsNone(pick(fact("hevc"), codec="hevc"))
        self.assertIsNone(pick(fact("av1"), codec="hevc"))
        self.assertIn("item", pick(fact("hevc"), codec="hevc", skip_efficient=False))

    def test_hevc_to_av1(self):
        c = pick(fact("hevc"), codec="av1", quality="saving")
        self.assertEqual(c["item"]["q"], {"crf": 38, "cq": 38})
        self.assertNotIn("compat", c["item"])

    def test_smaller_picture_in_the_same_codec(self):
        c = pick(fact("hevc"), codec="hevc", height=720)
        self.assertEqual(c["item"]["profile"], "compact")
        self.assertEqual(c["item"]["to_height"], 720)

    def test_never_enlarged(self):
        self.assertIsNone(pick(fact("hevc", 720), codec="hevc", height=1080))
        self.assertEqual(pick(fact("h264", 720), codec="hevc", height=1080)["item"]["to_height"], 720)

    def test_to_an_older_codec_may_grow(self):
        c = pick(fact("hevc"), codec="h264", skip_efficient=False)
        self.assertTrue(c["item"]["compat"])

    def test_old_picture(self):
        c = pick(fact("msmpeg4v3", 480, size=1 << 30), codec="hevc")
        self.assertTrue(c["item"]["old_format"])

    def test_only_high_bitrate(self):
        self.assertIsNone(pick(fact(size=1 << 30), codec="hevc", only_high_bitrate=True))
        self.assertIsNone(pick(fact("msmpeg4v3", 480, size=1 << 30), codec="hevc", only_high_bitrate=True))
        self.assertIn("item", pick(fact(size=3 << 30), codec="hevc", only_high_bitrate=True, height=720))


class Hours(unittest.TestCase):
    def at(self, hour):
        return time.mktime((2026, 12, 6, hour, 30, 0, 0, 0, -1))

    def test_parse(self):
        self.assertEqual(parse_hours({"from": "22", "to": 7}), {"from": 22, "to": 7})
        self.assertIsNone(parse_hours(None))
        self.assertIsNone(parse_hours({"from": 5, "to": 5}))
        with self.assertRaises(TaskError):
            parse_hours({"from": 24, "to": 1})
        with self.assertRaises(TaskError):
            parse_hours({"from": 1})

    def test_over_midnight(self):
        h = {"from": 22, "to": 7}
        self.assertTrue(in_hours(h, self.at(23)))
        self.assertTrue(in_hours(h, self.at(6)))
        self.assertFalse(in_hours(h, self.at(7)))
        self.assertFalse(in_hours(h, self.at(12)))

    def test_daytime(self):
        h = {"from": 9, "to": 17}
        self.assertTrue(in_hours(h, self.at(9)))
        self.assertFalse(in_hours(h, self.at(17)))
        self.assertTrue(in_hours(None))

    def test_a_number_is_no_window(self):
        # agent 1.35 copied a plan's video hours (a float) into the task's window: it must not stop the task
        self.assertTrue(in_hours(3.4, self.at(12)))


class Runner(mp_tasks_shrink.ShrinkMixin):
    cfg = {}


INFO = {"duration": 60, "audio": [], "video": {"codec": "h264", "height": 1080}}
SVT = {"cpu": {"encoder": "libsvtav1", "label": "SVT-AV1", "hw": False, "pre": [], "vf": "format=yuv420p", "args": []}}


class Command(unittest.TestCase):
    def cmd(self, codec, enc="cpu", to_h=1080):
        pr = mp_tasks_shrink._item_profile({"profile": "same", "q": mp_tasks_jobs.ENCODE_Q[codec]["balanced"],
                                            "to_codec": codec})
        with mock.patch.object(mp_media, "detect_av1", return_value=SVT):
            return Runner()._shrink_cmd("in.mkv", "out.mkv", INFO, pr, enc, to_h=to_h)

    def test_av1(self):
        c = self.cmd("av1")
        self.assertIn("libsvtav1", c)
        self.assertEqual(c[c.index("-crf") + 1], "32")
        self.assertNotIn("hvc1", c)  # the hvc1 tag is HEVC's only

    def test_hevc(self):
        c = self.cmd("hevc")
        self.assertIn("libx265", c)
        self.assertIn("hvc1", c)

    def test_h264(self):
        c = self.cmd("h264")
        self.assertIn("libx264", c)
        self.assertEqual(c[c.index("-crf") + 1], "21")
        self.assertNotIn("hvc1", c)

    def test_smaller_picture(self):
        self.assertIn("scale=-2:720,format=yuv420p", self.cmd("hevc", to_h=720))

    def test_no_av1_encoder(self):
        pr = mp_tasks_shrink._item_profile({"profile": "same", "q": {"crf": 32, "cq": 33}, "to_codec": "av1"})
        with mock.patch.object(mp_media, "detect_av1", return_value={}):
            with self.assertRaises(TaskError):
                Runner()._shrink_cmd("in.mkv", "out.mkv", INFO, pr, "cpu")

    def test_av1_arguments(self):
        a = mp_media._av1_args("libaom-av1", 30)
        self.assertEqual(a[a.index("-crf") + 1], "30")
        self.assertIn("-row-mt", a)
        self.assertIn("-b:v", a)
        self.assertIn("-cq", mp_media._av1_args("av1_nvenc", 33))


if __name__ == "__main__":
    unittest.main()


class Av1PresetTest(unittest.TestCase):
    """`av1_preset` in config.json sets SVT-AV1's speed for the Encode task (1.38.2+); unset keeps -preset 8."""

    def test_preset(self):
        import mp_media
        enc = {"encoder": "libsvtav1", "pre": [], "vf": "format=yuv420p", "hw": False}
        args = mp_media.av1_cmd(enc, 38)[2]
        self.assertEqual(args[args.index("-preset") + 1], "8")
        args = mp_media.av1_cmd(enc, 38, 6)[2]
        self.assertEqual(args[args.index("-preset") + 1], "6")
        self.assertEqual(mp_media.AV1_CPU[0][2], ["-preset", "8"])  # the table itself is not changed
        aom = mp_media.av1_cmd({**enc, "encoder": "libaom-av1"}, 38, 6)[2]
        self.assertNotIn("-preset", aom)
