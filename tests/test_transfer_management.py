import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock
from dataclasses import replace
from pathlib import Path

from soulseek_tui.backend import SoulseekBackend
from soulseek_tui.models import TransferView, sorted_transfers, is_stale


class TransferTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.backend = SoulseekBackend("me", "password", Path("."))
        self.transfer = SimpleNamespace(username="peer", remote_path="file",
            filesize=10, progress_snapshot=SimpleNamespace(
                state=SimpleNamespace(name="QUEUED"), bytes_transfered=0, speed=0))
        self.manager = SimpleNamespace(get_downloads=lambda: [self.transfer],
            abort=AsyncMock(), pause=AsyncMock(), queue=AsyncMock())
        self.backend.client = SimpleNamespace(transfers=self.manager)

    async def test_cancel_requires_confirmation(self):
        with self.assertRaises(ValueError):
            await self.backend.manage_transfer(("peer", "file"), "cancel")
        self.manager.abort.assert_not_awaited()
        await self.backend.manage_transfer(("peer", "file"), "cancel", confirmed=True)
        self.manager.abort.assert_awaited_once_with(self.transfer)

    async def test_retry_queued(self):
        await self.backend.manage_transfer(("peer", "file"), "retry")
        self.manager.pause.assert_awaited_once_with(self.transfer)
        self.manager.queue.assert_awaited_once_with(self.transfer)

    async def test_complete_is_protected(self):
        self.transfer.progress_snapshot.state.name = "COMPLETE"
        for action in ("cancel", "retry"):
            with self.assertRaises(ValueError):
                await self.backend.manage_transfer(("peer", "file"), action, confirmed=True)
        self.manager.abort.assert_not_awaited()
        self.manager.queue.assert_not_awaited()

    def test_sort_and_stale(self):
        t = TransferView("peer", "file", "QUEUED", 0, 10, 0)
        self.assertFalse(is_stale(t))
        self.assertTrue(is_stale(replace(t, waiting_seconds=43200)))
        states = ["COMPLETE", "ABORTED", "FAILED", "QUEUED", "DOWNLOADING"]
        self.assertEqual([x.state for x in sorted_transfers([replace(t, state=s) for s in states])], list(reversed(states)))
