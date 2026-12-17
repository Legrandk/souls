import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from soulseek_tui.backend import SoulseekBackend


def transfer(name, state):
    return SimpleNamespace(username="peer", remote_path=name, filesize=10,
        progress_snapshot=SimpleNamespace(state=state, bytes_transfered=0, speed=0))


class BatchTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancel_many_continues_after_failure(self):
        backend = SoulseekBackend("me", "password", Path("."))
        backend.manage_transfer = AsyncMock(side_effect=[None, ValueError("failed"), None])
        keys = [("peer", "a"), ("peer", "b"), ("peer", "c")]
        succeeded, errors = await backend.cancel_many(keys)
        self.assertEqual(succeeded, [keys[0], keys[2]])
        self.assertEqual(len(errors), 1)

    async def test_close_only_removes_completed(self):
        backend = SoulseekBackend("me", "password", Path("."))
        complete = transfer("done", "COMPLETE")
        queued = transfer("pending", "QUEUED")
        aborted = transfer("stopped", "ABORTED")
        manager = SimpleNamespace(get_downloads=lambda: [complete, queued, aborted],
            remove=AsyncMock(), abort=AsyncMock())
        client = SimpleNamespace(transfers=manager, stop=AsyncMock())
        backend.client = client
        await backend.close()
        manager.remove.assert_awaited_once_with(complete)
        manager.abort.assert_not_awaited()
        client.stop.assert_awaited_once()
