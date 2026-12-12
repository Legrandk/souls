import unittest
from soulseek_tui.search_filter import prepare_search, normalize_extension, filter_hits
from soulseek_tui.models import SearchHit


class SearchFilterTests(unittest.TestCase):
    def test_default(self):
        self.assertEqual(prepare_search("Miles Davis", "flac"), ("Miles Davis flac", "flac"))

    def test_override(self):
        for ext in ("flac", "mp3", "jpg"):
            self.assertEqual(prepare_search("Miles Davis " + ext, "flac"), ("Miles Davis " + ext, ext))
        self.assertEqual(prepare_search("Miles Davis .xyz", "flac"), ("Miles Davis xyz", "xyz"))

    def test_disabled(self):
        self.assertEqual(prepare_search("Miles Davis", ""), ("Miles Davis", ""))

    def test_exact_suffix(self):
        hits = [SearchHit("peer", name, 1) for name in
                (r"album\song.FLAC", "song.flac.mp3", "flac.txt")]
        self.assertEqual(filter_hits(hits, "flac"), hits[:1])
        self.assertEqual(filter_hits(hits, ""), hits)

    def test_normalization(self):
        self.assertEqual(normalize_extension(" .FLAC "), "flac")
        self.assertEqual(normalize_extension(""), "")
        with self.assertRaises(ValueError):
            normalize_extension("flac mp3")
