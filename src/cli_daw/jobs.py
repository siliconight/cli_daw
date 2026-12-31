"""Makes each request all or nothing: it ends in a finished version, or the project is as it was before.

That also holds when the program is killed in the middle. A note on disk says what was being done, and Windows frees its lock when the
program dies, so the next start knows which notes were left behind and tidies up after them.
"""

from __future__ import annotations

import contextlib
import json
import msvcrt
import os
import shutil
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from . import by_hand, library
from .errors import DawError
from .files import app_home
from .fx.project import FxProject
from .paths import is_link
from .project import Project

OPEN: dict[str, type[Project]] = {"effects": FxProject, "music": Project}


def _notes() -> Path:
    return by_hand.home() / "unfinished"


def _lock(fd: int) -> bool:
    os.lseek(fd, 1 << 20, os.SEEK_SET)  # far behind the text, so that the note can still be read
    try:
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
    except OSError:
        return False
    return True


def _go_back(note: dict[str, Any]) -> bool:
    folder = library.folder(note["kind"], note["project"])
    if not folder.is_dir() or len(library.versions(folder)) > note["versions"]:
        return False  # it had finished after all
    if not note["revision"]:
        library.discard(folder)
        return True
    project = OPEN[note["kind"]].open(folder / library.WORKING)
    extra = project.head["revision"] - note["revision"]
    for _ in range(extra):
        project.undo()
    return extra > 0


@contextlib.contextmanager
def whole(kind: str, folder: Path) -> Iterator[None]:
    """Everything inside happens completely, or not at all."""
    working, revision = folder / library.WORKING, 0
    if working.is_dir():
        project = OPEN[kind].open(working)
        revision = project.head["revision"]
        if not library.heard(folder):  # made before versions were noted
            library.note_version(folder, project.record(project.head["snapshot"])["restores"] or project.head["snapshot"])
    note = {"kind": kind, "project": folder.name, "versions": len(library.versions(folder)) if folder.is_dir() else 0, "revision": revision}
    _notes().mkdir(parents=True, exist_ok=True)
    path = _notes() / f"{uuid.uuid4().hex}.json"
    fd = os.open(path, os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_BINARY)
    try:
        _lock(fd)
        os.lseek(fd, 0, os.SEEK_SET)
        os.write(fd, json.dumps(note).encode())
        try:
            yield
        except BaseException:  # also when someone stops it
            with contextlib.suppress(DawError, OSError):
                _go_back(note)
            raise
    finally:
        os.close(fd)
        path.unlink(missing_ok=True)


def _clear_work(older: float = 24 * 3600) -> None:
    """Working files of programs that were killed. What another copy still uses is new, or held open, and stays."""
    work = app_home() / "work"
    for folder in work.iterdir() if work.is_dir() else []:
        with contextlib.suppress(OSError):
            if folder.is_dir() and not is_link(folder) and time.time() - max(p.lstat().st_mtime for p in (folder, *folder.rglob("*"))) > older:
                gone = folder.rename(folder.with_name(f"old-{uuid.uuid4().hex[:12]}"))  # fails while something inside is open
                shutil.rmtree(gone, ignore_errors=True)


def tidy() -> list[str]:
    """Undo what a killed program left half done. Returns the names of the projects."""
    _clear_work()
    done = []
    for path in sorted(_notes().glob("*.json")) if _notes().is_dir() else []:
        try:
            fd = os.open(path, os.O_RDWR | os.O_BINARY)
        except OSError:
            continue
        try:
            if not _lock(fd):
                continue  # another copy of the program is working on it right now
            os.lseek(fd, 0, os.SEEK_SET)
            note = json.loads(os.read(fd, 10_000) or b"null")
            if isinstance(note, dict) and note.get("kind") in library.KINDS and _go_back(note):
                done.append(note["project"])
        except (DawError, OSError, ValueError, KeyError, TypeError):
            pass  # a damaged project is a matter for 'daw fix'
        finally:
            os.close(fd)
        path.unlink(missing_ok=True)
    return done
