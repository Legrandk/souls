import unittest
from unittest.mock import AsyncMock
from types import SimpleNamespace
from soulseek_tui.desktop_rpc import DesktopRPC
from soulseek_tui.models import SearchHit

class DesktopRPCTests(unittest.IsolatedAsyncioTestCase):
    async def test_not_connected(self):
        with self.assertRaisesRegex(ValueError, "Connect"):
            await DesktopRPC().dispatch("search", {"query": "test"})

    async def test_search_and_duplicate_queue(self):
        rpc = DesktopRPC()
        hit = SearchHit("peer", "album/track.flac", 10)
        rpc.backend = AsyncMock()
        rpc.backend.read_search.return_value = [hit]
        rpc.backend.downloads.return_value = []
        await rpc.dispatch("search", {"query": "album"})
        results = await rpc.dispatch("results", {})
        self.assertEqual(results[0]["filename"], hit.filename)
        keys = [[hit.username, hit.filename]] * 2
        self.assertEqual(await rpc.dispatch("download", {"keys": keys}), {"accepted": [(hit.username, hit.filename)], "duplicates": [], "failed": []})
        rpc.backend.download.assert_awaited_once_with(hit)

    async def test_download_reports_partial_failure(self):
        rpc = DesktopRPC()
        first = SearchHit("peer", "first.flac", 10)
        second = SearchHit("peer", "second.flac", 10)
        rpc.hits = {(h.username, h.filename): h for h in (first, second)}
        rpc.backend = AsyncMock()
        rpc.backend.downloads.return_value = []
        rpc.backend.download.side_effect = [RuntimeError("queue unavailable"), None]
        result = await rpc.dispatch("download", {"keys": [["peer", "first.flac"], ["peer", "second.flac"]]})
        self.assertEqual(result["accepted"], [("peer", "second.flac")])
        self.assertEqual(result["failed"], [{"key": ("peer", "first.flac"), "error": "queue unavailable"}])

    async def test_cancel_requires_confirmation(self):
        rpc = DesktopRPC()
        rpc.backend = AsyncMock()
        with self.assertRaisesRegex(ValueError, "Confirmation"):
            await rpc.dispatch("cancel", {"keys": []})
        rpc.backend.manage_transfer.assert_not_awaited()

    async def test_cancel_removes_transfer(self):
        rpc = DesktopRPC()
        rpc.backend = AsyncMock()
        transfer = SimpleNamespace(username="peer", remote_path="track.flac", filesize=10,
            progress_snapshot=SimpleNamespace(state="QUEUED", bytes_transfered=0, speed=0))
        manager = SimpleNamespace(get_downloads=lambda: [transfer], remove=AsyncMock())
        rpc.backend.client = SimpleNamespace(transfers=manager)
        result = await rpc.dispatch("cancel", {"keys": [["peer", "track.flac"]], "confirmed": True})
        self.assertEqual(result, ([("peer", "track.flac")], []))
        rpc.backend.manage_transfer.assert_awaited_once_with(("peer", "track.flac"), "cancel", confirmed=True)
        manager.remove.assert_awaited_once_with(transfer)

    async def test_failed_cancel_keeps_transfer(self):
        rpc = DesktopRPC()
        rpc.backend = AsyncMock()
        transfer = SimpleNamespace(username="peer", remote_path="track.flac", filesize=10,
            progress_snapshot=SimpleNamespace(state="QUEUED", bytes_transfered=0, speed=0))
        manager = SimpleNamespace(get_downloads=lambda: [transfer], remove=AsyncMock())
        rpc.backend.client = SimpleNamespace(transfers=manager)
        rpc.backend.manage_transfer.side_effect = RuntimeError("cancel failed")
        removed, errors = await rpc.dispatch("cancel", {"keys": [["peer", "track.flac"]], "confirmed": True})
        self.assertEqual(removed, [])
        self.assertEqual(len(errors), 1)
        manager.remove.assert_not_awaited()

    async def test_shutdown(self):
        rpc = DesktopRPC()
        backend = AsyncMock()
        rpc.backend = backend
        await rpc.dispatch("shutdown", {})
        backend.close.assert_awaited_once()
        self.assertIsNone(rpc.backend)
