"""Resolve the extension filter once for each submitted search."""
import re
from pathlib import PureWindowsPath

KNOWN_EXTENSIONS = frozenset(
    "flac mp3 wav aiff aif alac m4a aac ogg opus wma ape dsf dff "
    "jpg jpeg png gif webp tiff pdf txt cue log zip rar 7z mp4 mkv avi".split()
)


def normalize_extension(value: str) -> str:
    value = value.strip().lower().removeprefix(".")
    if value and not re.fullmatch(r"[a-z0-9]{1,16}", value):
        raise ValueError("Use a single extension, e.g. flac, or leave empty")
    return value


def prepare_search(query: str, default: str) -> tuple[str, str]:
    query = query.strip()
    default = normalize_extension(default)
    tokens = query.split()
    if not tokens:
        return query, ""
    # Recognize bare common extensions at the end, or explicit .ext tokens.
    last = tokens[-1].lower()
    if last in KNOWN_EXTENSIONS or (default and last == default):
        return query, last
    if re.fullmatch(r"\.[a-z0-9]{1,16}", last):
        return " ".join(tokens[:-1] + [last[1:]]), last[1:]
    return (f"{query} {default}", default) if default else (query, "")


def filter_hits(hits, extension):
    if not extension:
        return hits
    return [hit for hit in hits
            if PureWindowsPath(hit.filename).suffix.lower() == "." + extension]
