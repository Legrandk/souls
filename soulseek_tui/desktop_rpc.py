"""Local JSON-lines bridge for the Electron desktop client."""
import asyncio
import json
import sys
from dataclasses import asdict
from pathlib import Path
from .backend import SoulseekBackend
from .config import load_config, save_config, get_password, set_password, configure_logging
from .models import file_key, sorted_transfers, transfer_view, CANCEL_STATES
from .search_filter import normalize_extension

class DesktopRPC:
    def __init__(self):
        self.backend = None
        self.request = None
        self.hits = {}

    async def dispatch(self, method, p):
        if method == "settings":
            c = load_config()
            return dict(username=c.get("username", ""), download_dir=c.get("download_dir", str(Path.home() / "Downloads" / "souls")), default_extension=c.get("default_extension", "flac"), organize_downloads=c.get("organize_downloads", True), connected=self.backend is not None)
        if method == "connect":
            username = p["username"].strip()
            if not username:
                raise ValueError("Username required")
            password = p.get("password")
            if not password:
                try:
                    password = get_password(username)
                except Exception:
                    pass
            if not password:
                raise ValueError("Password required")
            directory = Path(p["download_dir"]).expanduser()
            if not p["download_dir"].strip():
                raise ValueError("Download directory required")
            extension = normalize_extension(p.get("default_extension", "flac"))
            directory.mkdir(parents=True, exist_ok=True)
            await self.close()
            candidate = SoulseekBackend(username, password, directory)
            candidate.default_extension = extension
            candidate.organize_downloads = bool(p.get("organize_downloads", True))
            try:
                await candidate.start()
                await candidate.clear_completed()
                save_config(username, directory, candidate.organize_downloads, extension)
            except Exception:
                await candidate.close()
                raise
            self.backend = candidate
            saved = True
            try:
                set_password(username, password)
            except Exception:
                saved = False
            return {"connected": True, "password_saved": saved}
        if method == "shutdown":
            await self.close()
            return True
        b = self.backend
        if b is None:
            raise ValueError("Connect in Settings first")
        if method == "search":
            query = p["query"].strip()
            if not query:
                raise ValueError("Search required")
            await self.stop_search()
            self.request = await b.search(query)
            self.hits.clear()
            return True
        if method == "stop_search":
            await self.stop_search()
            return [asdict(h) for h in self.hits.values()]
        if method == "results":
            if self.request is not None:
                hits = await b.read_search(self.request)
                self.hits = {file_key(h): h for h in hits}
            return [asdict(h) for h in self.hits.values()]
        if method == "transfers":
            return [asdict(t) for t in sorted_transfers(await b.downloads())]
        if method == "download":
            existing = {file_key(t) for t in await b.downloads()}
            accepted, duplicates, failed = [], [], []
            for key in dict.fromkeys(map(tuple, p["keys"])):
                if key in existing:
                    duplicates.append(key)
                    continue
                if key not in self.hits:
                    failed.append({"key": key, "error": "Search result no longer available"})
                    continue
                try:
                    await b.download(self.hits[key])
                except Exception as exc:
                    failed.append({"key": key, "error": str(exc)})
                    continue
                existing.add(key)
                accepted.append(key)
            return {"accepted": accepted, "duplicates": duplicates, "failed": failed}
        if method == "cancel":
            if p.get("confirmed") is not True:
                raise ValueError("Confirmation required")
            manager = b.client.transfers
            removed, errors = [], []
            for key in dict.fromkeys(map(tuple, p["keys"])):
                try:
                    transfer = next((t for t in manager.get_downloads()
                                     if (t.username, t.remote_path) == key), None)
                    if transfer is None:
                        raise ValueError("Transfer no longer exists")
                    state = transfer_view(transfer).state
                    if state in CANCEL_STATES:
                        await b.manage_transfer(key, "cancel", confirmed=True)
                    elif state not in ("COMPLETE", "COMPLETED", "ABORTED", "FAILED", "CANCELLED", "CANCELED"):
                        raise ValueError(f"Cannot remove {state}")
                    # Completed records cannot be aborted; their files stay on disk.
                    await manager.remove(transfer)
                    removed.append(key)
                except Exception as exc:
                    errors.append(f"{key[0]}: {exc}")
            return removed, errors
        if method == "retry":
            await b.manage_transfer(tuple(p["key"]), "retry")
            return True
        raise ValueError("Unknown method")

    async def stop_search(self):
        if self.request is None:
            return
        request = self.request
        manager = self.backend.client.searches
        if request.ticket in manager.requests:
            # Stop the expiry timer too: its callback expects the ticket to exist.
            if request.timer is not None:
                request.timer.cancel()
            manager.remove_request(request)
        hits = await self.backend.read_search(request)
        self.hits = {file_key(h): h for h in hits}
        self.request = None

    async def close(self):
        if self.backend is not None:
            await self.backend.close()
            self.backend = None
        self.request = None
        self.hits.clear()

async def main():
    configure_logging()
    rpc = DesktopRPC()
    try:
        while line := await asyncio.to_thread(sys.stdin.readline):
            request = {}
            try:
                request = json.loads(line)
                result = await rpc.dispatch(request["method"], request.get("params", {}))
                response = {"id": request["id"], "result": result}
            except Exception as exc:
                response = {"id": request.get("id"), "error": str(exc)}
            print(json.dumps(response, default=str), flush=True)
            if request.get("method") == "shutdown":
                break
    finally:
        await rpc.close()

if __name__ == "__main__":
    asyncio.run(main())
