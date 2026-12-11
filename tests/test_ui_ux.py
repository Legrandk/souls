import curses
import unittest

from soulseek_tui.models import SearchHit, TransferView, file_key, short_path
from soulseek_tui.ui import _move, _viewport, _summary, _transfer_line


class UXTests(unittest.TestCase):
    def test_short_path(self):
        path = r"@@peer\Music\Album\track.flac"
        self.assertEqual(short_path(path, 80), r"..\Album\track.flac")
        self.assertEqual(short_path(path, 10), "track.flac")
        self.assertTrue(short_path(path, 8).endswith(".flac"))
        self.assertEqual(short_path("track.flac", 80), "track.flac")
        self.assertEqual(short_path("a/b/track.flac", 80), r"..\b\track.flac")

    def test_identity(self):
        self.assertNotEqual(file_key(SearchHit("a", "file", 1)),
                            file_key(SearchHit("b", "file", 1)))

    def test_navigation(self):
        self.assertEqual(_move(curses.KEY_NPAGE, 0, 5, 20), 5)
        self.assertEqual(_move(curses.KEY_END, 0, 5, 20), 19)
        self.assertEqual(_viewport(19, 0, 20, 5), (19, 15))
        self.assertEqual(_viewport(0, 15, 20, 5), (0, 0))
        self.assertEqual(_viewport(19, 15, 2, 5), (1, 0))

    def test_transfer_summary(self):
        t = TransferView("a", r"long\album\track.flac", "DOWNLOADING", 5, 10, 1)
        self.assertIn("1 active", _summary([t]))
        self.assertTrue(_transfer_line(t, 80).endswith("track.flac"))
        self.assertLessEqual(len(_transfer_line(t, 30)), 30)
