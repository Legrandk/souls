import unittest
from unittest.mock import AsyncMock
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
        self.assertEqual(await rpc.dispatch("download", {"keys": keys}), 1)
        rpc.backend.download.assert_awaited_once_with(hit)

    async def test_cancel_requires_confirmation(self):
        rpc = DesktopRPC()
        rpc.backend = AsyncMock()
        with self.assertRaisesRegex(ValueError, "Confirmation"):
            await rpc.dispatch("cancel", {"keys": []})
        rpc.backend.cancel_many.assert_not_awaited()

    async def test_shutdown(self):
        rpc = DesktopRPC()
        backend = AsyncMock()
        rpc.backend = backend
        await rpc.dispatch("shutdown", {})
        backend.close.assert_awaited_once()
        self.assertIsNone(rpc.backend)
