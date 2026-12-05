"""mp_subs helpers that need no provider or network."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_subs  # noqa: E402


class Sub:
    def __init__(self, text):
        self.text = text


def srt(cues, nl="\n"):
    return "".join(f"{i}{nl}{a} --> {b}{nl}{t}{nl}{nl}" for i, (a, b, t) in enumerate(cues, 1))


class Broken(unittest.TestCase):
    # mp_subs once defined a second module-level _CUE that replaced the one _broken used: every download of an SRT
    # with 10+ cues failed with "ms() missing 4 required positional arguments"

    def test_normal_srt_is_fine(self):
        cues = [(f"00:00:{i:02d},000", f"00:00:{i + 1:02d},500", "Hello") for i in range(1, 20)]
        self.assertFalse(mp_subs._broken(Sub(srt(cues))))
        self.assertFalse(mp_subs._broken(Sub(srt(cues, "\r\n"))))

    def test_zero_length_blank_cues_are_broken(self):
        cues = [("00:00:00,000", "00:00:00,000", " ") for _ in range(30)]
        self.assertTrue(mp_subs._broken(Sub(srt(cues))))

    def test_few_cues_not_judged(self):
        self.assertFalse(mp_subs._broken(Sub(srt([("00:00:00,000", "00:00:00,000", " ")] * 5))))


class StripAds(unittest.TestCase):
    def test_ad_at_the_start_goes_dialogue_stays(self):
        cues = [("00:00:01,000", "00:00:03,000", "Subtitles downloaded from www.opensubtitles.org")]
        cues += [(f"00:{m:02d}:00,000", f"00:{m:02d}:02,000", f"Line {m}") for m in range(1, 40)]
        out = mp_subs.strip_ads(srt(cues))
        self.assertNotIn("opensubtitles", out)
        self.assertIn("Line 1\n", out)
        self.assertIn("Line 39", out)
        self.assertTrue(out.startswith("1\n00:01:00,000 --> 00:01:02,000\n"))

    def test_without_ads_unchanged(self):
        text = srt([(f"00:{m:02d}:00,000", f"00:{m:02d}:02,000", f"Line {m}") for m in range(1, 20)])
        self.assertEqual(mp_subs.strip_ads(text), text)

    def test_descriptions_still_stripped(self):
        out = mp_subs.strip_descriptions(srt([("00:00:01,000", "00:00:02,000", "[door slams]"),
                                              ("00:00:03,000", "00:00:04,000", "Hello (laughs)")]))
        self.assertNotIn("door", out)
        self.assertIn("Hello", out)


if __name__ == "__main__":
    unittest.main()
