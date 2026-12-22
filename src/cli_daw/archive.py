"""Unpacks ZIP files from outside without letting them write anywhere else."""

from __future__ import annotations

import re
import stat
import zipfile
from fnmatch import fnmatch
from pathlib import Path

from .errors import BLOCKED, DawError

MAX_ENTRIES = 50_000
MAX_PATH = 250
_RESERVED = re.compile(r"(?i)^(con|prn|aux|nul|conin\$|conout\$|com[0-9¹²³]|lpt[0-9¹²³])(\..*)?$")
_FORBIDDEN = re.compile(r'[\x00-\x1f<>:"|?*\\]')


def _unsafe(name: str) -> DawError:
    return DawError("archive_unsafe", "The download contains an unsafe file and was not installed.",
                    f"The problem is the entry {name[:80]!r}.", BLOCKED)


def split_safe(name: str) -> list[str] | None:
    """The parts of a relative path, or None if any could be misread by Windows."""
    parts = name.split("/")
    for part in parts:
        if part in ("", ".", "..") or part[-1] in ". " or _FORBIDDEN.search(part) or _RESERVED.match(part):
            return None
    return parts


def safe_parts(name: str) -> list[str]:
    parts = split_safe(name.rstrip("/"))
    if parts is None:
        raise _unsafe(name)
    return parts


def extract(archive: Path, target: Path, *, max_bytes: int, skip: list[str] | None = None) -> None:
    """Extract into an existing empty folder. Every entry is checked before any is written."""
    try:
        with zipfile.ZipFile(archive) as z:
            entries = z.infolist()
            if len(entries) > MAX_ENTRIES or sum(e.file_size for e in entries) > max_bytes:
                raise DawError("archive_too_large", "The download unpacks to more than expected.",
                               "Nothing was installed.", BLOCKED)
            plan: list[tuple[zipfile.ZipInfo, Path]] = []
            seen: set[str] = set()
            files: set[str] = set()
            for entry in entries:
                # ZipInfo hides some oddities in the stored name, so check the original.
                parts = safe_parts(entry.orig_filename)
                kind = stat.S_IFMT(entry.external_attr >> 16)
                if kind not in (0, stat.S_IFREG, stat.S_IFDIR) or entry.flag_bits & 1:
                    raise _unsafe(entry.orig_filename)
                key = "/".join(parts).casefold()
                if key in seen:
                    raise _unsafe(entry.orig_filename)
                seen.add(key)
                if not entry.is_dir():
                    files.add(key)
                path = target.joinpath(*parts)
                if len(str(path)) > MAX_PATH:
                    raise DawError("path_too_long", "The install folder's path is too long.",
                                   "Choose a shorter one with --dest.", BLOCKED)
                if not any(fnmatch(parts[-1].lower(), pattern) for pattern in skip or []):
                    plan.append((entry, path))
            for key in seen:
                if any(parent in files for parent in _parents(key)):
                    raise _unsafe(key)

            written = 0
            for entry, path in plan:
                if entry.is_dir():
                    path.mkdir(parents=True, exist_ok=True)
                    continue
                path.parent.mkdir(parents=True, exist_ok=True)
                with z.open(entry) as source, path.open("xb") as out:
                    while chunk := source.read(1 << 20):
                        written += len(chunk)
                        if written > max_bytes:
                            raise DawError("archive_too_large",
                                           "The download unpacks to more than expected.",
                                           "Nothing was installed.", BLOCKED)
                        out.write(chunk)
    except (zipfile.BadZipFile, NotImplementedError, EOFError, UnicodeError) as e:
        raise DawError("archive_damaged", "The download is damaged and was not installed.",
                       "Try again.", BLOCKED) from e


def _parents(key: str) -> list[str]:
    parts = key.split("/")
    return ["/".join(parts[:i]) for i in range(1, len(parts))]
