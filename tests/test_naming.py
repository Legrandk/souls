import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from soulseek_tui import config
from soulseek_tui.naming import AlbumDirectoryStrategy


class NamingTests(unittest.TestCase):
    def test_album_directory(self):
        with tempfile.TemporaryDirectory() as root:
            directory, filename = AlbumDirectoryStrategy().apply(
                r"@@peer\Music\Album\track.flac", root, "track.flac")
            self.assertEqual(Path(directory), Path(root) / "Album")
            self.assertEqual(filename, "track.flac")

    def test_missing_folder(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(AlbumDirectoryStrategy().apply(
                "track.flac", root, "track.flac"), (root, "track.flac"))

    def test_unsafe_symlink(self):
        with tempfile.TemporaryDirectory() as root, tempfile.TemporaryDirectory() as outside:
            (Path(root) / "Album").symlink_to(outside, target_is_directory=True)
            with self.assertRaises(ValueError):
                AlbumDirectoryStrategy().apply(
                    r"Music\Album\track.flac", root, "track.flac")

    def test_preference_survives_other_config_changes(self):
        with tempfile.TemporaryDirectory() as root:
            with patch("soulseek_tui.config.config_path", return_value=Path(root) / "config.json"):
                config.save_config("alice", Path(root), organize_downloads=False)
                config.save_config("alice", Path(root) / "Music")
                self.assertIs(config.load_config()["organize_downloads"], False)
