"""Offline checks for adaptive extra-probe selection."""
import unittest

from recover import next_probes


class NextProbeTests(unittest.TestCase):
    def test_sparse_window_reconsidered_after_large_shift(self):
        cues = [(10., 12., "one two three four five"),
                (36., 38., "another line in the middle"),
                (70., 72., "please listen to this sentence")]
        def part(i, delta):
            start = cues[i][0] + delta
            return (start - 1, start + 2, [(start + .2 * k, w) for k, w in enumerate(cues[i][2].split())])

        gap = [(25., 54.)]
        base = [part(0, 0.)]
        self.assertEqual(next_probes(cues, cues, base, gap, [part(2, 0.)]), [])
        self.assertEqual(next_probes(cues, cues, base, gap, [part(2, 5.)]), gap)

    def test_initial_three_rank_by_saved_film_time_and_long_dialogue(self):
        source = [(0., 2., "source time is deliberately unrelated")]
        saved = [(100., 102., "one two three four five six"),
                 (200., 202., "short line"),
                 (300., 302., "a b c d e f g"),
                 (400., 402., "another short line")]
        candidates = [(90., 119.), (190., 219.), (290., 319.), (390., 419.)]
        self.assertEqual(next_probes(source, saved, [], candidates, []),
                         [(90., 119.), (290., 319.), (190., 219.)])

    def test_later_call_returns_one_risky_dialogue_window(self):
        source = [(10., 12., "cue one two three four five"),
                  (40., 42., "cue six seven eight nine ten"),
                  (48., 50., "cue six seven eight nine ten"),
                  (100., 102., "cue eleven twelve thirteen fourteen fifteen")]
        saved = list(source)
        candidates = [(30., 59.), (90., 119.)]
        completed = [(0., 20., [])]
        extra = [(60., 80., [])]
        result = next_probes(source, saved, completed, candidates, extra)
        self.assertEqual(len(result), 1)
        self.assertIn(result[0], candidates)

    def test_stops_at_twelve_extra_recordings(self):
        cues = [(float(i * 30), float(i * 30 + 2), "one two three four five") for i in range(20)]
        candidates = [(float(i * 30), float(i * 30 + 29)) for i in range(20)]
        extra = [(float(i), float(i + 1), []) for i in range(12)]
        self.assertEqual(next_probes(cues, cues, [], candidates, extra), [])

    def test_no_dialogue_risk_stops(self):
        source = [(0., 2., "unrelated")]
        saved = [(100., 102., "♪ music ♪")]
        self.assertEqual(next_probes(source, saved, [], [(90., 119.)], []), [])

    def test_short_gap_stops_when_neighbouring_offsets_agree(self):
        source = [(10., 12., "one two three four"),
                  (35., 37., "five six seven eight"),
                  (60., 62., "nine ten eleven twelve")]
        saved = list(source)
        left_words = [(10. + .2 * i, word) for i, word in enumerate(source[0][2].split())]
        right_words = [(60. + .2 * i, word) for i, word in enumerate(source[2][2].split())]
        parts = [(0., 20., left_words), (55., 80., right_words)]
        extra = [(22., 23., [])]
        self.assertEqual(next_probes(source, saved, parts, [(25., 54.)], extra), [])


if __name__ == "__main__":
    unittest.main()
