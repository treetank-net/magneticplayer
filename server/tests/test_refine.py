"""mp_refine (agent 1.43+): the second pass of the Whisper re-timing. Synthetic lines and words only: no audio."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_refine  # noqa: E402

WORDS = ("alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike november oscar papa quebec "
         "romeo sierra tango uniform victor whiskey xray yankee zulu").split()


def film(n=40, gap=4.0, drift=None):
    """n lines of 5 distinct words, every `gap` s; the speech is heard at start + drift(i)."""
    cues, parts_words = [], []
    for i in range(n):
        text = " ".join(f"{WORDS[(i + k) % 26]}{i}" for k in range(5))
        a = 10 + i * gap
        cues.append([a, a + min(2.5, gap - 0.1), text])
        at = a + (drift(i) if drift else 0.0)
        parts_words += [[at + 0.3 * k, w] for k, w in enumerate(text.split())]
    return cues, [(0.0, 10 + n * gap + 5, parts_words)]


class Refine(unittest.TestCase):
    def test_lines_take_their_heard_phrase(self):
        # the first pass put everything 1 s late; the speech is where the original says
        cues, parts = film(drift=lambda i: 0.0)
        out = [[a + 1.0, b + 1.0, t] for a, b, t in cues]
        new, hits = mp_refine.refine(cues, out, parts)
        self.assertEqual(len(hits), len(cues))
        for (a, _, _), (na, _, _) in zip(cues, new):
            self.assertTrue(-1.0 <= a - na <= 0.5, (a, na))  # shows a little before the speech, never late
        self.assertEqual(mp_refine.window_score(new, hits, [c[0] for c in out]), 1.0)

    def test_overlapping_speakers_move_together_and_still_overlap(self):
        cues, parts = film()
        cues[5][1] = cues[6][0] + 1.0  # line 5 overlaps line 6 in the original (two speakers)
        out = [[a + 1.0, b + 1.0, t] for a, b, t in cues]
        new, _ = mp_refine.refine(cues, out, parts)
        self.assertGreater(new[5][1], new[6][0])
        self.assertAlmostEqual(new[6][0] - new[5][0], cues[6][0] - cues[5][0], places=6)

    def test_no_new_collisions_and_order_kept(self):
        cues, parts = film(gap=1.2, drift=lambda i: (-0.8 if i % 2 else 0.6))
        out = [list(c) for c in cues]
        new, _ = mp_refine.refine(cues, out, parts)
        for a, b in zip(new, new[1:]):
            self.assertLessEqual(a[0], b[0])
            self.assertLessEqual(a[1], b[0])
            self.assertGreater(a[1], a[0])

    def test_large_jump_needs_two_agreeing_lines(self):
        # one line heard 8 s away on 3 words only: not trusted, the line stays near the first pass
        cues, _ = film()
        words = []
        for i, (a, _, t) in enumerate(cues):
            ws = t.split()[:3] if i == 20 else t.split()
            at = a + (8.0 if i == 20 else 0.0)
            words += [[at + 0.3 * k, w] for k, w in enumerate(ws)]
        out = [list(c) for c in cues]
        new, _ = mp_refine.refine(cues, out, [(0.0, 300.0, words)])
        self.assertLess(abs(new[20][0] - cues[20][0]), 1.0)

    def test_probes_go_where_subtitles_talk_and_stop_at_the_cap(self):
        cues, _ = film(n=60)
        heard = [(0.0, 60.0), (200.0, 260.0)]
        cands = mp_refine.gaps(cues, heard, 300.0)
        self.assertTrue(cands and all(60.0 <= a and b <= 200.0 or a >= 260.0 for a, b in cands))
        first = mp_refine.next_probes(cues, cues, [(a, b, []) for a, b in heard], cands, 0)
        self.assertLessEqual(len(first), mp_refine.FIRST)
        self.assertEqual(mp_refine.next_probes(cues, cues, [], cands, mp_refine.MAX_PROBES), [])


if __name__ == "__main__":
    unittest.main()
