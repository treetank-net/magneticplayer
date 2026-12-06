"""What the household opens (agent 1.36+): counts per genre/person, decaying with age."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import mp_catalog  # noqa: E402


class Interest(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.d.name, "interest.json")

    def tearDown(self):
        self.d.cleanup()

    def test_counts_and_decay(self):
        i = mp_catalog.Interest(self.path)
        i.add(["g:Animation", "p:Someone"], now=1000)
        i.add(["g:Animation"], now=1000)
        s = i.scores(now=1000)
        self.assertEqual(s["g:Animation"], 2.0)
        self.assertEqual(s["p:Someone"], 1.0)
        later = i.scores(now=1000 + mp_catalog.Interest.HALF_LIFE)
        self.assertAlmostEqual(later["g:Animation"], 1.0, places=2)

    def test_kept_on_disk_and_bad_keys_ignored(self):
        i = mp_catalog.Interest(self.path)
        i.add(["g:Drama", "x:bad", "", "p:" + "a" * 500, 5], now=1000)
        j = mp_catalog.Interest(self.path)
        self.assertEqual(set(j.scores(now=1000)), {"g:Drama"})

    def test_duplicates_count_once(self):
        i = mp_catalog.Interest(self.path)
        i.add(["g:Drama", "g:Drama"], now=1000)
        self.assertEqual(i.scores(now=1000)["g:Drama"], 1.0)


if __name__ == "__main__":
    unittest.main()
