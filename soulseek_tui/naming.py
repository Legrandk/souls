"""Download naming helpers for remote album directories."""
import re
from pathlib import Path, PureWindowsPath

from aioslsk.naming import NamingStrategy


class AlbumDirectoryStrategy(NamingStrategy):
    def apply(self, remote_path, local_dir, local_filename):
        root = Path(local_dir)
        folder = PureWindowsPath(remote_path).parent.name
        # Treat remote names as untrusted single path components.
        folder = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", folder).strip().rstrip(". ")
        if not folder or folder in (".", "..") or folder.startswith("@@"):
            return str(root), local_filename
        # Avoid following an existing symlink outside the configured root.
        target = root / folder
        if target.is_symlink() or (target.exists() and not target.is_dir()):
            raise ValueError(f"Unsafe album directory: {folder}")
        if target.resolve().parent != root.resolve():
            raise ValueError("Album directory escapes download root")
        return str(target), local_filename
