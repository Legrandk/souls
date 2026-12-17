"""A compact curses interface for searching and tracking downloads."""

import asyncio
import curses
import time
from concurrent.futures import Future
from pathlib import Path, PureWindowsPath

from .config import get_password, save_config, set_password
from .search_filter import normalize_extension, prepare_search
from .models import SearchHit, TransferView, format_size, format_transfer, short_path, file_key, transfer_group, sorted_transfers, waiting_label, is_stale, CANCEL_STATES, RETRY_STATES


def _write(window, y: int, x: int, text: str, width: int, attr: int = 0) -> None:
    height, screen_width = window.getmaxyx()
    if 0 <= y < height and 0 <= x < screen_width - 1 and width > 0:
        try:
            window.addnstr(y, x, text, min(width, screen_width - x - 1), attr)
        except curses.error:
            pass


def _capacity(height: int) -> int:
    return max(1, height - 12) if height >= 14 else max(1, height - 5)


def _viewport(selected: int, scroll: int, count: int, capacity: int) -> tuple[int, int]:
    selected = min(max(0, selected), max(0, count - 1))
    scroll = min(max(0, scroll), max(0, count - capacity))
    return selected, max(0, min(selected, max(scroll, selected - capacity + 1)))


def _move(key: int, selected: int, capacity: int, count: int) -> int:
    if key in (curses.KEY_UP, ord("k")):
        selected -= 1
    elif key in (curses.KEY_DOWN, ord("j")):
        selected += 1
    elif key == curses.KEY_PPAGE:
        selected -= capacity
    elif key == curses.KEY_NPAGE:
        selected += capacity
    elif key == curses.KEY_HOME:
        selected = 0
    elif key == curses.KEY_END:
        selected = count - 1
    return min(max(0, selected), max(0, count - 1))


_NAV_KEYS = (curses.KEY_UP, curses.KEY_DOWN, ord("j"), ord("k"),
             curses.KEY_PPAGE, curses.KEY_NPAGE, curses.KEY_HOME, curses.KEY_END)


def _init_colors() -> None:
    try:
        if curses.has_colors():
            curses.start_color()
            background = curses.COLOR_BLACK
            try:
                curses.use_default_colors()
                background = -1
            except curses.error:
                pass
            for index, color in enumerate((curses.COLOR_GREEN, curses.COLOR_CYAN,
                                           curses.COLOR_RED, curses.COLOR_YELLOW), 1):
                curses.init_pair(index, color, background)
    except curses.error:
        pass


def _state_attr(state: str) -> int:
    group = transfer_group(state)
    index = {"completed": 1, "active": 2, "failed": 3, "queued": 4}.get(group, 0)
    try:
        return curses.color_pair(index) if index and curses.has_colors() else 0
    except curses.error:
        return 0


def _summary(transfers: list[TransferView]) -> str:
    groups = [transfer_group(t.state) for t in transfers]
    return " · ".join(f"{groups.count(g)} {g}" for g in
                      ("active", "queued", "completed", "failed", "stopped", "other") if g not in ("other", "stopped") or g in groups)


def _transfer_line(t: TransferView, width: int) -> str:
    prefix = format_transfer(t).removesuffix(t.filename)
    if len(prefix) >= width - 8:
        prefix = f"{t.state} {t.username}: "
        prefix = prefix[:max(0, width // 2)]
    return prefix + short_path(t.filename, width - len(prefix))


def _draw(window, status, query, input_mode, hits, selected, transfers, scroll, pending=None, default_extension='flac', active_extension=''):
    window.erase()
    height, width = window.getmaxyx()
    _write(window, 0, 0, f"Souls  |  {status}", width, curses.A_BOLD)
    prompt = f"Search: {query}_" if input_mode else "/ search  ↑/↓ select  Enter download  t transfers  c config  q quit"
    _write(window, 1, 0, prompt, width)
    extension = prepare_search(query, default_extension)[1] if input_mode and query.strip() else default_extension if input_mode or not query else active_extension
    _write(window, 2, 0, f"FILTER: {extension.upper() or 'ALL'}", width, curses.A_BOLD)
    capacity = _capacity(height)
    _write(window, 3, 0, f"SEARCH RESULTS ({len(hits)})  {selected + 1 if hits else 0}/{len(hits)}", width, curses.A_BOLD)
    by_key = {file_key(t): t for t in transfers}
    for index, hit in enumerate(hits[scroll:scroll + capacity]):
        current = scroll + index == selected
        transfer = by_key.get(file_key(hit))
        state = transfer.state if transfer else "QUEUED" if pending and file_key(hit) in pending else ""
        marker = {"completed": "+", "active": "v", "failed": "!", "queued": "*"}.get(transfer_group(state), "~" if state else " ")
        prefix = f"{'>' if current else ' '}{marker} {hit.username[:18]:<18} {format_size(hit.filesize):>9}  "
        if len(prefix) >= width - 8:
            prefix = f"{'>' if current else ' '}{marker} "
        line = prefix + short_path(hit.filename, width - len(prefix) - 1)
        _write(window, 4 + index, 0, line, width, _state_attr(state) | (curses.A_REVERSE if current else 0))
    if height >= 14:
        row = 4 + capacity
        _write(window, row, 0, "FILE DETAILS", width, curses.A_BOLD)
        if hits:
            hit = hits[selected]
            p = PureWindowsPath(hit.filename)
            t = by_key.get(file_key(hit))
            state = t.state if t else "QUEUED" if pending and file_key(hit) in pending else "AVAILABLE"
            details = [
                f"File: {p.name}",
                f"Path: {hit.filename}",
                f"User: {hit.username}  |  Size: {format_size(hit.filesize)}  |  Format: {p.suffix.lstrip('.').upper() or '?'}",
                f"Upload: {format_size(hit.upload_speed) + '/s' if hit.upload_speed is not None else '?'}  |  Free slot: {hit.free_slots if hit.free_slots is not None else '?'}  |  Queue size: {hit.queue_size if hit.queue_size is not None else '?'}",
                "Metadata: " + ("  |  ".join(f"{k}: {v}" for k, v in hit.attributes) or "Not supplied"),
                _transfer_line(t, width - 1) if t else f"Status: {state}",
            ]
            for offset, line in enumerate(details, 1):
                _write(window, row + offset, 0, line, width, _state_attr(state) if offset == 6 else 0)
        else:
            _write(window, row + 1, 0, "Select a search result to inspect it", width)
    _write(window, height - 1, 0, f"[t] TRANSFERS ({len(transfers)})  {_summary(transfers)}", width, curses.A_BOLD)
    window.refresh()


def _draw_transfers(window, transfers, selected, scroll, message="", confirmation=None, marked=None):
    window.erase()
    height, width = window.getmaxyx()
    _write(window, 0, 0, f"Souls / TRANSFERS ({len(transfers)})", width, curses.A_BOLD)
    _write(window, 1, 0, "↑/↓ select  PgUp/PgDn  Home/End  Space mark  x cancel  r retry  / search  Esc/t back  q quit", width)
    _write(window, 2, 0, _summary(transfers) + f"  |  {len(marked or ())} marked", width)
    capacity = _capacity(height)
    for index, t in enumerate(transfers[scroll:scroll + capacity]):
        current = scroll + index == selected
        prefix = (">" if current else " ") + ("* " if file_key(t) in (marked or ()) else "  ") + ("STALE " if is_stale(t) else "")
        _write(window, 4 + index, 0, prefix + _transfer_line(t, width - len(prefix) - 1),
               width, _state_attr(t.state) | (curses.A_REVERSE if current else 0))
    if not transfers:
        _write(window, 4, 0, "No downloads yet", width)
    if height >= 14 and transfers:
        t = transfers[selected]
        p = PureWindowsPath(t.filename)
        row = 4 + capacity
        _write(window, row, 0, "TRANSFER DETAILS", width, curses.A_BOLD)
        progress = f"{format_size(t.transferred)}/{format_size(t.filesize)}"
        if t.filesize:
            progress += f" ({min(100, int(100 * t.transferred / t.filesize))}%)"
        lines = [
            f"File: {p.name}  |  User: {t.username}",
            f"Remote path: {t.filename}",
            f"Local path: {t.local_path or 'Unknown'}",
            f"Status: {t.state}{' / STALE' if is_stale(t) else ''}  |  Progress: {progress}  |  Speed: {format_size(int(t.speed)) + '/s' if t.state == 'DOWNLOADING' else '—'}",
            f"Waiting: {waiting_label(t.waiting_seconds)}  |  Queue position: {t.queue_position if t.queue_position is not None else 'Unknown'}  |  Attempts: {t.attempts if t.attempts is not None else 'Unknown'}  |  Remote queued: {t.remotely_queued if t.remotely_queued is not None else 'Unknown'}",
            f"Reason: {t.reason or '—'}  |  Actions: {'x cancel ' if t.state in CANCEL_STATES else ''}{'r retry' if t.state in RETRY_STATES else ''}",
        ]
        for offset, line in enumerate(lines, 1):
            _write(window, row + offset, 0, line, width, _state_attr(t.state) if offset == 4 else 0)
    footer = f"{selected + 1 if transfers else 0}/{len(transfers)}  {message}"
    if confirmation:
        footer = f"Cancel {len(confirmation)} transfer(s)? Partial data may be deleted. y confirm / Esc no"
    _write(window, height - 1, 0, footer, width, curses.A_BOLD)
    window.refresh()


def _draw_settings(
    window,
    status: str,
    username: str,
    password: str,
    download_dir: str,
    selected: int,
    editing: bool,
    value: str,
    organize_downloads: bool = True,
    default_extension: str = 'flac',
) -> None:
    window.erase()
    _, width = window.getmaxyx()
    _write(window, 0, 0, f"Souls / Configuration  |  {status}", width, curses.A_BOLD)
    values = [username, "*" * len(value) if editing and selected == 1 else "stored in Keychain (hidden)", download_dir, "ON" if organize_downloads else "OFF", default_extension or "OFF (all files)"]
    if editing and selected != 1:
        values[selected] = value
    labels = ["Soulseek username", "Soulseek password", "Download directory", "Organize downloads by folder", "Default file extension"]
    for index, (label, field_value) in enumerate(zip(labels, values)):
        row = 2 + index * 2
        prefix = "> " if index == selected else "  "
        _write(window, row, 0, f"{prefix}{label}", width, curses.A_BOLD if index == selected else 0)
        _write(window, row + 1, 2, field_value, width - 2)
    if editing:
        _write(window, 13, 0, "Type a value, Enter to apply, Esc to cancel", width)
    else:
        _write(window, 13, 0, "↑/↓ select   Enter/e edit or toggle   s save account and reconnect   Esc return", width)
        _write(window, 15, 0, "Password changes are stored in the system Keychain.", width)
    window.refresh()


async def _save_download_dir(backend, value: str) -> Path:
    if not value.strip():
        raise ValueError("Download directory cannot be empty")
    path = Path(value).expanduser()
    await backend.set_download_dir(path)
    save_config(backend.username, path)
    return path


async def _save_organize_downloads(backend, enabled: bool) -> None:
    await backend.set_organize_downloads(enabled)
    save_config(backend.username, backend.download_dir, organize_downloads=enabled)


async def _save_credentials(backend, username: str, password: str) -> tuple[str, bool]:
    username = username.strip()
    if not username:
        raise ValueError("Soulseek username cannot be empty")
    if not password:
        try:
            password = get_password(username) or ""
        except Exception:
            password = ""
    if not password:
        raise ValueError("Enter a password for this username")

    save_config(username, backend.download_dir)
    password_saved = True
    try:
        set_password(username, password)
    except Exception:
        password_saved = False
    await backend.set_credentials(username, password)
    return username, password_saved


def run_curses(window, backend, loop: asyncio.AbstractEventLoop) -> None:
    curses.curs_set(0)
    window.nodelay(True)
    window.keypad(True)
    _init_colors()
    status = "Connecting"
    query = ""
    active_extension = ''
    input_mode = False
    hits: list[SearchHit] = []
    transfers: list[TransferView] = []
    selected = 0
    scroll = 0
    transfer_selected = transfer_scroll = 0
    pending = set()
    download_key = None
    action_future = None
    action_message = ""
    confirmation = None
    marked = set()
    cancel_anchor = None
    cancelled_keys = set()
    request = None
    search_future: Future | None = None
    read_future: Future | None = None
    transfer_future: Future | None = None
    download_future: Future | None = None
    transfer_refresh_at = 0.0
    read_refresh_at = 0.0
    stopping = False
    connected = False
    screen = "main"
    settings_editing = False
    settings_value = str(backend.download_dir)
    settings_future: Future | None = None
    organize_future: Future | None = None
    account_future: Future | None = None
    settings_username = backend.username
    settings_password = ""
    settings_selected = 0

    start_future = asyncio.run_coroutine_threadsafe(backend.start(), loop)
    while not stopping:
        now = time.monotonic()
        if start_future is not None and start_future.done():
            try:
                start_future.result()
                status = "Connected"
                connected = True
            except Exception as exc:
                status = f"Connection failed: {exc}"
            start_future = None
        if search_future is not None and search_future.done():
            try:
                request = search_future.result()
                hits = []
                status = f"Searching: {query}"
                read_refresh_at = 0
            except Exception as exc:
                status = f"Search failed: {exc}"
            search_future = None
        if request is not None and read_future is None and now >= read_refresh_at:
            read_future = asyncio.run_coroutine_threadsafe(backend.read_search(request), loop)
            read_refresh_at = now + 0.5
        if read_future is not None and read_future.done():
            try:
                hits = read_future.result()
                if hits:
                    status = f"{len(hits)} results"
                elif status.startswith("Searching:"):
                    status = f"Searching: {query} (no results yet)"
                selected = min(selected, max(0, len(hits) - 1))
                scroll = min(scroll, selected)
            except Exception as exc:
                status = f"Could not read results: {exc}"
            read_future = None
        if connected and transfer_future is None and now >= transfer_refresh_at:
            transfer_future = asyncio.run_coroutine_threadsafe(backend.downloads(), loop)
            transfer_refresh_at = now + 0.5
        if transfer_future is not None and transfer_future.done():
            try:
                old_key = file_key(transfers[transfer_selected]) if transfers and transfer_selected < len(transfers) else None
                transfers = sorted_transfers(transfer_future.result())
                marked.intersection_update(file_key(t) for t in transfers if t.state in CANCEL_STATES)
                if cancel_anchor is not None:
                    # Keep the row, not the identity, until the cancelled items leave their old group.
                    transfer_selected = cancel_anchor
                    if action_future is None and not any(
                        file_key(t) in cancelled_keys and t.state in CANCEL_STATES for t in transfers
                    ):
                        cancel_anchor = None
                        cancelled_keys.clear()
                elif old_key is not None:
                    transfer_selected = next((i for i, t in enumerate(transfers) if file_key(t) == old_key), transfer_selected)
                pending.difference_update(file_key(t) for t in transfers)
            except Exception as exc:
                status = f"Transfer update failed: {exc}"
                action_message = status
            transfer_future = None
        if action_future is not None and action_future.done():
            try:
                result = action_future.result()
                if result is not None:
                    succeeded, errors = result
                    marked.difference_update(succeeded)
                    cancelled_keys = set(succeeded)
                    action_message = f"Cancelled {len(succeeded)} transfer(s)"
                    if errors:
                        action_message += f"; {len(errors)} failed: {errors[0]}"
                else:
                    action_message = "Transfer updated"
                transfer_refresh_at = 0
            except Exception as exc:
                action_message = f"Transfer action failed: {exc}"
                cancel_anchor = None
                cancelled_keys.clear()
            action_future = None
        if download_future is not None and download_future.done():
            try:
                download_future.result()
            except Exception as exc:
                status = f"Download failed: {exc}"
                pending.discard(download_key)
            download_future = None
            download_key = None
        if organize_future is not None and organize_future.done():
            try:
                organize_future.result()
                status = "Folder organization saved"
            except Exception as exc:
                status = f"Could not save setting: {exc}"
            organize_future = None
        if settings_future is not None and settings_future.done():
            try:
                backend.download_dir = settings_future.result()
                settings_value = str(backend.download_dir)
                status = "Download directory saved"
            except Exception as exc:
                status = f"Could not save setting: {exc}"
            settings_future = None
        if account_future is not None and account_future.done():
            try:
                settings_username, password_saved = account_future.result()
                settings_password = ""
                connected = True
                status = "Credentials saved; connected" if password_saved else "Connected; password not saved to Keychain"
            except Exception as exc:
                connected = False
                status = f"Login failed: {exc}"
            account_future = None

        height = window.getmaxyx()[0]
        selected, scroll = _viewport(selected, scroll, len(hits), _capacity(height))
        transfer_selected, transfer_scroll = _viewport(transfer_selected, transfer_scroll, len(transfers), _capacity(height))
        if screen == "transfers":
            _draw_transfers(window, transfers, transfer_selected, transfer_scroll, action_message, confirmation, marked)
        elif screen == "settings":
            _draw_settings(
                window,
                status,
                settings_username,
                settings_password,
                str(backend.download_dir),
                settings_selected,
                settings_editing,
                settings_value,
                backend.organize_downloads,
                backend.default_extension,
            )
        else:
            _draw(window, status, query, input_mode, hits, selected, transfers, scroll, pending, backend.default_extension, active_extension)
        try:
            raw_key = window.get_wch()
            key = ord(raw_key) if isinstance(raw_key, str) else raw_key
        except curses.error:
            key = -1
        if key == -1:
            time.sleep(0.05)
            continue
        if screen == "settings" and settings_editing:
            if key in (10, 13):
                if settings_selected == 0:
                    settings_username = settings_value.strip()
                    status = "Username updated; save account to reconnect"
                    settings_editing = False
                elif settings_selected == 1:
                    settings_password = settings_value
                    status = "Password updated; save account to reconnect"
                    settings_editing = False
                elif settings_selected == 4:
                    try:
                        extension = normalize_extension(settings_value)
                        save_config(backend.username, backend.download_dir, default_extension=extension)
                        backend.default_extension = extension
                        status = "Default extension saved"
                        settings_editing = False
                    except (ValueError, OSError) as exc:
                        status = str(exc)
                elif settings_value.strip():
                    settings_future = asyncio.run_coroutine_threadsafe(
                        _save_download_dir(backend, settings_value.strip()), loop
                    )
                    status = "Saving download directory..."
                    settings_editing = False
                else:
                    status = "Download directory cannot be empty"
            elif key == 27:
                settings_editing = False
                settings_value = ""
            elif key in (curses.KEY_BACKSPACE, 8, 127):
                settings_value = settings_value[:-1]
            elif 32 <= key <= 0x10FFFF and chr(key).isprintable() and len(settings_value) < 500:
                settings_value += chr(key)
            continue

        if input_mode:
            if key in (10, 13):
                term = query.strip()
                input_mode = False
                if term:
                    query = term
                    active_extension = prepare_search(term, backend.default_extension)[1]
                    hits = []
                    selected = scroll = 0
                    request = None
                    read_future = None
                    status = f"Searching: {query}"
                    search_future = asyncio.run_coroutine_threadsafe(backend.search(query), loop)
            elif key == 27:
                input_mode = False
                query = ""
            elif key in (curses.KEY_BACKSPACE, 8, 127):
                query = query[:-1]
            elif 32 <= key <= 0x10FFFF and chr(key).isprintable() and len(query) < 200:
                query += chr(key)
            continue

        if screen == "transfers" and confirmation is not None:
            if key in (ord("y"), ord("Y")):
                cancel_anchor = transfer_selected
                cancelled_keys = set(confirmation)
                action_future = asyncio.run_coroutine_threadsafe(
                    backend.cancel_many(confirmation), loop)
                action_message = "Cancelling..."
                confirmation = None
            elif key in (27, ord("n"), ord("N")):
                confirmation = None
                action_message = "Cancellation dismissed"
            continue

        if key in (ord("q"), ord("Q")):
            stopping = True
        elif screen == "transfers":
            if key == ord("/"):
                screen = "main"
                if connected and search_future is None:
                    input_mode = True
                    query = ""
            elif key in (27, ord("t"), ord("T")):
                screen = "main"
            elif key == ord(" ") and transfers:
                t = transfers[transfer_selected]
                identity = file_key(t)
                if identity in marked:
                    marked.remove(identity)
                elif t.state in CANCEL_STATES:
                    marked.add(identity)
                else:
                    action_message = f"Cannot mark {t.state} for cancellation"
            elif key in _NAV_KEYS:
                if action_future is not None and cancel_anchor is not None:
                    continue
                transfer_selected = _move(key, transfer_selected, _capacity(window.getmaxyx()[0]), len(transfers))
            elif key in (ord("x"), ord("X"), ord("r"), ord("R")) and transfers and connected:
                t = transfers[transfer_selected]
                cancel = key in (ord("x"), ord("X"))
                if action_future is not None:
                    action_message = "Previous action still pending"
                elif cancel:
                    targets = tuple(file_key(item) for item in transfers
                                    if file_key(item) in marked and item.state in CANCEL_STATES)
                    if targets:
                        confirmation = targets
                    elif t.state in CANCEL_STATES:
                        confirmation = (file_key(t),)
                    else:
                        action_message = f"Action unavailable for {t.state}"
                elif t.state not in RETRY_STATES:
                    action_message = f"Action unavailable for {t.state}"
                else:
                    action_future = asyncio.run_coroutine_threadsafe(
                        backend.manage_transfer(file_key(t), "retry"), loop)
                    action_message = "Retrying..."
        elif screen == "main" and key in (ord("t"), ord("T")):
            screen = "transfers"
        elif screen == "settings" and key == 27:
            screen = "main"
            status = "Connected" if connected else status
        elif screen == "settings" and key in (curses.KEY_UP, ord("k")):
            settings_selected = max(0, settings_selected - 1)
        elif screen == "settings" and key in (curses.KEY_DOWN, ord("j")):
            settings_selected = min(4, settings_selected + 1)
        elif screen == "settings" and key in (10, 13, ord("e"), ord("E")) and settings_future is None and organize_future is None and account_future is None:
            if settings_selected == 3:
                organize_future = asyncio.run_coroutine_threadsafe(
                    _save_organize_downloads(backend, not backend.organize_downloads), loop)
                continue
            settings_editing = True
            settings_value = (
                settings_username
                if settings_selected == 0
                else str(backend.download_dir) if settings_selected == 2 else backend.default_extension if settings_selected == 4 else ""
            )
        elif screen == "settings" and key in (ord("s"), ord("S")) and account_future is None:
            if start_future is not None:
                status = "Wait for the current connection attempt to finish"
            else:
                connected = False
                request = None
                hits = []
                transfers = []
                pending.clear()
                marked.clear()
                cancel_anchor = None
                cancelled_keys.clear()
                status = "Saving credentials and reconnecting..."
                account_future = asyncio.run_coroutine_threadsafe(
                    _save_credentials(backend, settings_username, settings_password), loop
                )
        elif key == ord("/"):
            if screen == "main" and connected and search_future is None:
                input_mode = True
                query = ""
        elif screen == "main" and key in (ord("c"), ord("C")):
            screen = "settings"
        elif screen == "main" and key in _NAV_KEYS:
            selected = _move(key, selected, _capacity(window.getmaxyx()[0]), len(hits))
        elif screen == "main" and key in (10, 13, ord("d"), ord("D")) and hits and connected and search_future is None:
            hit = hits[selected]
            identity = file_key(hit)
            if identity in pending or any(file_key(t) == identity for t in transfers):
                status = "File already in transfers"
            elif download_future is not None:
                status = "Previous queue request still pending"
            else:
                pending.add(identity)
                download_key = identity
                download_future = asyncio.run_coroutine_threadsafe(backend.download(hit), loop)
                status = f"Queuing: {PureWindowsPath(hit.filename).name}"

    try:
        curses.curs_set(1)
    except curses.error:
        pass
    shutdown = asyncio.run_coroutine_threadsafe(backend.close(), loop)
    try:
        shutdown.result(timeout=5)
    except Exception:
        pass


async def run_ui(backend) -> None:
    loop = asyncio.get_running_loop()
    await asyncio.to_thread(curses.wrapper, run_curses, backend, loop)
