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


class WantedFileComplete(unittest.TestCase):
    """The wanted video is complete, but the client's total stays at 99.8 % (the skipped neighbours' bytes in the
    shared edge pieces): the torrent counts as downloaded and is paused, with no HTTP fill."""

    def test_marked_complete_and_paused(self):
        import tempfile

        class Raw:
            actions = []

            def list(self):
                return [{"id": "t1", "progress": 99.8}]

            def files(self, tid):
                return "/x", [{"index": 0, "path": "a/x.ogv", "size": 300, "progress": 99.9},
                              {"index": 1, "path": "Film (1936)/Film (1936).mp4", "size": 425, "progress": 100.0}]

            def call(self, method, tid, keys):
                return {"file_priorities": [0, 4]}

            def action(self, tid, what):
                self.actions.append((tid, what))

        class Jobs:
            def all(self):
                return [{"id": "t1", "torrent_url": "https://archive.org/download/x/x_archive.torrent"}]

        class App:
            jobs = Jobs()

        with tempfile.TemporaryDirectory() as d:
            fill = mp_iafill.IAFill(App(), d, lambda *a: None)
            raw = Raw()
            fill.tick(raw)
            self.assertTrue(fill.complete("t1"))
            self.assertEqual(raw.actions, [("t1", "pause")])
            self.assertFalse(fill.busy)
            self.assertEqual(mp_iafill.Wrap(raw, fill).list()[0]["progress"], 100.0)


if __name__ == "__main__":
    unittest.main()
