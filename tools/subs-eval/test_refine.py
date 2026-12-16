"""Small, offline checks for the experimental word-based second pass."""
import unittest

from refine import ordered, phrases, refine
from probe_score import recorded_anchors
from recover import windows


def recording(*items):
    words = [(start + .2 * k, word) for start, line in items for k, word in enumerate(line.split())]
    return [(0., 200., words)]


class RefineTests(unittest.TestCase):
    def test_recover_only_unheard_dialogue(self):
        source = [(1., 3., "one two three four"), (45., 48., "five six seven eight"),
                  (98., 101., "♪ lyrics from the credits")]
        parts = [(0., 20., []), (60., 80., [])]
        self.assertEqual(list(windows(source, parts, 120.)), [(31., 60.)])

    def test_recover_two_short_probes_in_long_gap(self):
        cues = [(t, t + 2, "one two three four") for t in (15., 35., 125., 145., 175.)]
        probes = sorted(windows(cues, [], 180.))
        self.assertEqual(len(probes), 2)
        self.assertLessEqual(probes[0][1], probes[1][0])
        self.assertTrue(all(0 <= a < b <= 180 and b - a <= 29.001 for a, b in probes))

    def test_scoring_rejects_repeated_phrases_and_stretched_first_word(self):
        source = [(1., 3., "one two three four"), (7., 9., "five six seven eight")]
        parts = recording((1., source[0][2]), (7., source[1][2]))
        self.assertEqual(recorded_anchors(source, parts), {0: 1., 1: 7.})
        parts[0][2][0] = (0., "one")
        parts.extend(recording((12., source[1][2])))
        self.assertFalse(recorded_anchors(source, parts))

    def test_confirmed_jump_preserves_unheard_line_between_phrases(self):
        cues = [(10., 12., "One two three four five"),
                (15., 17., "Hello"),
                (20., 22., "Six seven eight nine ten")]
        parts = recording((28., cues[0][2]), (38., cues[2][2]))
        result, hits = refine(cues, cues, parts)
        self.assertEqual(set(hits), {0, 2})
        for i, (start, end, text) in enumerate(result):
            self.assertAlmostEqual(start, cues[i][0] + 18. - .32)
            self.assertEqual(text, cues[i][2])
            self.assertGreater(end, start)

        trial, _ = refine(cues, cues, parts, exclude={2})
        self.assertLess(trial[1][0], 16.)

    def test_repeated_line_does_not_jump_to_longer_copy(self):
        cues = [(10., 11., "come over here right now"),
                (16., 18., "please come over here right now")]
        hits = phrases(cues, cues, recording((16., cues[1][2])))
        self.assertNotIn(0, hits)
        self.assertIn(1, hits)

    def test_never_join_words_from_distinct_probes(self):
        cues = [(10., 11., "one two three four")]
        parts = recording((10., "one two")) + recording((10.4, "three four"))
        self.assertFalse(phrases(cues, cues, parts))

    def test_conflicting_times_respect_spacing_and_weight(self):
        self.assertEqual(ordered([5., 1., 12.], [4, 1, 1], [1., 1.]), [4., 5., 12.])
        cues = [(10., 12., "first"), (13., 15., "second")]
        saved = [(10., 12., "first"), (9., 11., "second")]
        result, _ = refine(cues, saved, [])
        self.assertLess(result[0][1], result[1][0])
        self.assertGreater(result[0][1], result[0][0])

    def test_original_simultaneous_speakers_and_changed_text_are_rejected(self):
        cues = [(10., 12., "hi"), (10., 13., "hello")]
        with self.assertRaises(ValueError):
            refine(cues, cues, [])
        with self.assertRaises(ValueError):
            refine(cues[:1], cues[1:], [])


if __name__ == "__main__":
    unittest.main()
