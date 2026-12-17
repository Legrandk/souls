"""Adapter between the UI and the aioslsk Soulseek client."""

from pathlib import Path
from dataclasses import replace
from time import monotonic
from hashlib import sha256
import logging

from .config import config_path, load_config
from .search_filter import normalize_extension, prepare_search, filter_hits

from .models import search_hits, transfer_view, file_key, CANCEL_STATES, RETRY_STATES


class SoulseekBackend:
    def __init__(self, username: str, password: str, download_dir: Path):
        self.username = username
        self.password = password
        self.download_dir = download_dir
        self.client = None
        self._queued_since = {}
        preferences = load_config()
        self.organize_downloads = preferences.get('organize_downloads', True) is not False
        self.default_extension = normalize_extension(preferences.get('default_extension', 'flac'))
        self._search_extension = ''

    async def start(self) -> None:
        from aioslsk.client import SoulSeekClient
        from aioslsk.transfer.cache import TransferShelveCache
        from aioslsk.settings import CredentialsSettings, Settings, SharesSettings

        settings = Settings(
            credentials=CredentialsSettings(username=self.username, password=self.password),
            shares=SharesSettings(scan_on_start=False, download=str(self.download_dir)),
        )
        # Separate accounts so reconnecting cannot restore another user's queue.
        account = sha256(self.username.encode("utf-8")).hexdigest()
        cache_dir = config_path().parent / "transfers" / account
        cache_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.client = SoulSeekClient(
            settings, transfer_cache=TransferShelveCache(str(cache_dir))
        )
        self._apply_naming_strategy()
        await self.client.start()
        await self.client.login()

    def _apply_naming_strategy(self):
        from aioslsk.naming import DefaultNamingStrategy, NumberDuplicateStrategy
        from .naming import AlbumDirectoryStrategy

        strategies = [DefaultNamingStrategy()]
        if self.organize_downloads:
            strategies.append(AlbumDirectoryStrategy())
        strategies.append(NumberDuplicateStrategy())
        self.client.shares.naming_strategies = strategies

    async def set_organize_downloads(self, enabled: bool):
        self.organize_downloads = enabled
        if self.client is not None:
            self._apply_naming_strategy()

    async def close(self) -> None:
        if self.client is not None:
            try:
                await self.clear_completed()
            finally:
                await self.client.stop()
                self.client = None
        self._queued_since.clear()

    async def clear_completed(self):
        manager = self.client.transfers
        for transfer in list(manager.get_downloads()):
            if transfer_view(transfer).state in ("COMPLETE", "COMPLETED"):
                try:
                    # CompleteState cannot abort; remove only forgets its record.
                    await manager.remove(transfer)
                except Exception:
                    logging.getLogger(__name__).exception("Could not clear completed transfer")

    async def cancel_many(self, identities):
        """Cancel each item independently; report failures without stopping the batch."""
        succeeded, errors = [], []
        for identity in identities:
            try:
                await self.manage_transfer(identity, "cancel", confirmed=True)
                succeeded.append(identity)
            except Exception as exc:
                errors.append(f"{identity[0]}: {exc}")
        return succeeded, errors

    async def search(self, query: str):
        query, extension = prepare_search(query, self.default_extension)
        request = await self.client.searches.search(query)
        self._search_extension = extension
        return request

    async def read_search(self, request):
        return filter_hits(search_hits(request.results), self._search_extension)

    async def download(self, hit) -> None:
        await self.client.transfers.download(hit.username, hit.filename)

    async def downloads(self):
        views = [transfer_view(item) for item in self.client.transfers.get_downloads()]
        now = monotonic()
        queued = {file_key(t) for t in views if t.state == "QUEUED"}
        self._queued_since = {key: self._queued_since.get(key, now) for key in queued}
        return [replace(t, waiting_seconds=now - self._queued_since[file_key(t)])
                if file_key(t) in queued else t for t in views]

    async def manage_transfer(self, identity, action, confirmed=False):
        if action not in ("cancel", "retry"):
            raise ValueError("Unknown transfer action")
        manager = self.client.transfers
        transfer = next((t for t in manager.get_downloads()
                         if (t.username, t.remote_path) == identity), None)
        if transfer is None:
            raise ValueError("Transfer no longer exists")
        view = transfer_view(transfer)
        allowed = CANCEL_STATES if action == "cancel" else RETRY_STATES
        if view.state not in allowed:
            raise ValueError(f"{action} not available for {view.state}")
        if action == "cancel":
            if not confirmed:
                raise ValueError("Cancellation requires confirmation")
            await manager.abort(transfer)
        else:
            if view.state == "QUEUED":
                # queue() cannot transition an already queued transfer.
                await manager.pause(transfer)
            await manager.queue(transfer)
        self._queued_since.pop(identity, None)

    async def set_download_dir(self, directory: Path) -> None:
        if not str(directory).strip():
            raise ValueError("Download directory cannot be empty")
        self.download_dir = Path(directory).expanduser()
        self.download_dir.mkdir(parents=True, exist_ok=True)
        if self.client is not None:
            self.client.settings.shares.download = str(self.download_dir)

    async def set_credentials(self, username: str, password: str) -> None:
        was_started = self.client is not None
        if was_started:
            await self.close()
        self.username = username
        self.password = password
        if was_started:
            await self.start()
