"""mp_subflow: subtitles whose one-shift fit says "bad" (agent 1.39.2): Whisper decides when they were found for this
film, a re-timing by hand becomes the baseline. Stubs only: no audio, no Whisper."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_retime  # noqa: E402
import mp_rhythm  # noqa: E402
import mp_subflow  # noqa: E402
import mp_subs  # noqa: E402


class App:
    def __init__(self, cfg=None):
        self.cfg = cfg or {}
        self.replaced = []
        self.subsync = mock.Mock()
        self.subsync.replace.side_effect = lambda path, new, res: self.replaced.append((path, res))


class BadFit(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.video = os.path.join(self.dir, "Sintel.mkv")
        self.sub = os.path.join(self.dir, "Sintel.en.srt")
        for p in (self.video, self.sub):
            with open(p, "w") as f:
                f.write("x")
        self.whisper = {"verdict": "good", "by": "whisper", "matched": 178, "lines": 1352, "cuts": [[13.0, 3.1]]}
        self.patches = [mock.patch.object(mp_subs, "readable_srt", return_value="1\n00:00:01,000 --> 00:00:02,000\nHi\n"),
                        mock.patch.object(mp_rhythm, "retime", side_effect=mp_rhythm.RhythmError(
                            "these subtitles don't fit this film", {"verdict": "bad", "offset": -13.0})),
                        mock.patch.object(mp_retime, "available", return_value=True)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def flow(self, cfg=None):
        return mp_subflow.SubFlow(App(cfg), self.dir, lambda *a: None)

    def test_identified_goes_to_whisper_with_the_fit_offset(self):
        f = self.flow()
        with mock.patch.object(mp_retime, "retime", return_value=("new", dict(self.whisper))) as rt:
            out = f._prepare_baseline(self.video, self.sub, "en", in_place=True, identified=True)
        self.assertEqual(rt.call_args[0][4], {"offset": -13.0})
        self.assertEqual(out["by"], "whisper")
        self.assertEqual(f.app.replaced[0][1]["after"], "bad")
        self.assertEqual(f.baseline(self.video)["by"], "whisper")

    def test_unidentified_stays_left_alone(self):
        with mock.patch.object(mp_retime, "retime") as rt, self.assertRaises(mp_rhythm.RhythmError):
            self.flow()._prepare_baseline(self.video, self.sub, "en", in_place=True, identified=False)
        rt.assert_not_called()

    def test_never_keeps_the_old_rule(self):
        f = self.flow({"subflow": {"whisper_bad": "never"}})
        with mock.patch.object(mp_retime, "retime") as rt, self.assertRaises(mp_rhythm.RhythmError):
            f._prepare_baseline(self.video, self.sub, "en", in_place=True, identified=True)
        rt.assert_not_called()

    def test_whisper_rejecting_them_is_still_bad(self):
        with mock.patch.object(mp_retime, "retime", side_effect=mp_retime.RetimeError("only 4 lines recognised")), \
                self.assertRaises(mp_rhythm.RhythmError) as e:
            self.flow()._prepare_baseline(self.video, self.sub, "en", in_place=True, identified=True)
        self.assertIn("only 4 lines", str(e.exception))

    def test_by_hand_in_the_films_language_becomes_the_baseline(self):
        f = self.flow()
        with mock.patch.object(f, "film_language", return_value="en"):
            f.adopt(self.video, "Sintel.en.srt", dict(self.whisper), "1\n00:00:01,000 --> 00:00:02,000\nHi\n")
            self.assertIsNone(f.adopt(self.video, "Sintel.pl.srt", dict(self.whisper), "x"))
        self.assertEqual(f.baseline(self.video)["name"], "Sintel.en.srt")


if __name__ == "__main__":
    unittest.main()
