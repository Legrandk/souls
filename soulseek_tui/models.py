"""Small display models and formatting helpers for the terminal UI."""

from dataclasses import dataclass
from pathlib import PureWindowsPath
from typing import Iterable


@dataclass(frozen=True)
class SearchHit:
    username: str
    filename: str
    filesize: int
    attributes: tuple[tuple[str, str], ...] = ()
    upload_speed: int | None = None
    free_slots: bool | None = None
    queue_size: int | None = None


@dataclass(frozen=True)
class TransferView:
    username: str
    filename: str
    state: str
    transferred: int
    filesize: int | None
    speed: float


def format_size(size: int | None) -> str:
    if size is None:
        return "?"
    amount = float(size)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if amount < 1024 or unit == "TB":
            return f"{amount:.0f} {unit}" if unit == "B" else f"{amount:.1f} {unit}"
        amount /= 1024
    return "?"


def search_hits(results: Iterable[object]) -> list[SearchHit]:
    hits = []
    for result in results:
        username = result.username
        for item in result.shared_items:
            attributes = tuple(
                (str(getattr(attr.key, "name", attr.key)), str(attr.value))
                for attr in (getattr(item, "attributes", None) or ())
                if hasattr(attr, "key") and hasattr(attr, "value")
            )
            hits.append(SearchHit(
                username, item.filename, item.filesize, attributes,
                getattr(result, "avg_speed", None),
                getattr(result, "has_free_slots", None),
                getattr(result, "queue_size", None),
            ))
    return hits


def transfer_view(transfer: object) -> TransferView:
    snapshot = transfer.progress_snapshot
    state = snapshot.state
    state_name = getattr(state, "name", str(state)).replace("TransferState.", "")
    return TransferView(
        username=transfer.username,
        filename=transfer.remote_path,
        state=state_name,
        transferred=snapshot.bytes_transfered,
        filesize=transfer.filesize,
        speed=snapshot.speed,
    )


def format_transfer(transfer: TransferView) -> str:
    size = format_size(transfer.filesize)
    progress = format_size(transfer.transferred)
    percent = ""
    if transfer.filesize:
        percent = f" {min(100, int(100 * transfer.transferred / transfer.filesize))}%"
    speed = f" {format_size(int(transfer.speed))}/s" if transfer.speed > 0 else ""
    return f"{transfer.state:<12} {progress}/{size}{percent}{speed}  {transfer.username}: {transfer.filename}"


def short_path(path: str, width: int) -> str:
    """Shorten only the display path, prioritizing the filename and extension."""
    if width <= 0:
        return ""
    p = PureWindowsPath(path)
    name = p.name
    folder = p.parent.name
    prefix = ("..\\" if len(p.parts) > 2 else "") + (folder + "\\" if folder else "")
    if len(prefix + name) <= width:
        return prefix + name
    if len(name) <= width:
        room = width - len(name)
        return ("..\\" if room >= 3 else "") + name
    suffix = p.suffix
    if width > len(suffix) + 1:
        return name[:width - len(suffix) - 1] + "…" + suffix
    return name[-width:]


def file_key(item: SearchHit | TransferView) -> tuple[str, str]:
    return item.username, item.filename


def transfer_group(state: str) -> str:
    if state in ("COMPLETE", "COMPLETED"):
        return "completed"
    if state in ("FAILED", "ABORTED", "CANCELLED", "CANCELED", "INCOMPLETE"):
        return "failed"
    if state in ("DOWNLOADING", "UPLOADING", "INITIALIZING"):
        return "active"
    if state in ("QUEUED", "VIRGIN", "NEW", "PENDING"):
        return "queued"
    return "other"
