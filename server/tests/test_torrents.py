"""mp_torrents helpers that need no torrent client."""
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_iafill  # noqa: E402
import mp_torrents  # noqa: E402


class Pct(unittest.TestCase):
    def test_hundred_only_when_complete(self):
        # a 2 GB archive.org torrent missing its last 1 MB piece is 99.95 %: it used to round to 100.0, so the
        # archive.org fill skipped it as finished and automatic subtitles ran on an incomplete file
        self.assertEqual(mp_torrents.pct(99.951), 99.9)
        self.assertEqual(mp_torrents.pct(99.99999), 99.9)
        self.assertEqual(mp_torrents.pct(100.0), 100.0)
        self.assertEqual(mp_torrents.pct(42.06), 42.1)
        self.assertEqual(mp_torrents.pct(0), 0)


class EdgeRanges(unittest.TestCase):
    def test_only_last_piece_missing(self):
        plen = 1 << 20
        have = [True] * 2032 + [False]  # the torrent's last piece, shared with the item's small files
        f = {"size": 625373112, "_pieces": (1506344960, plen, have)}
        self.assertEqual(mp_iafill._edge_ranges(f), [(624361472, 625373112)])

    def test_middle_piece_missing_means_still_downloading(self):
        plen = 1 << 20
        have = [True] * 2033
        have[1800] = False
        self.assertIsNone(mp_iafill._edge_ranges({"size": 625373112, "_pieces": (1506344960, plen, have)}))


if __name__ == "__main__":
    unittest.main()
