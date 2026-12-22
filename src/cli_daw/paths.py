"""Keeps project files inside their project."""

from __future__ import annotations

import os
from pathlib import Path

from .archive import split_safe
from .errors import IO, DawError

MAX_PATH = 250


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def check_root(path: Path) -> Path:
    """A folder that may hold a project: never a drive, a system folder or a whole profile."""
    if is_link(path):
        raise DawError("path_unsafe", f"{path} is a link to another location.", "Use the real folder.", IO)
    path = path.resolve()
    home = Path.home().resolve()
    system = [Path(os.environ[k]).resolve() for k in ("SYSTEMROOT", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMDATA")
              if os.environ.get(k)]
    personal = [home / name for name in ("Documents", "Desktop", "Downloads", "Music", "AppData")]
    if (path == Path(path.anchor) or home.is_relative_to(path) or path in personal
            or any(path.is_relative_to(s) for s in system)):
        raise DawError("path_unsafe", f"{path} cannot hold a project.",
                       "Choose a new folder of its own, for example inside Music.", IO)
    return path


def managed(root: Path, relative: str) -> Path:
    """Resolve a path stored in a project. It can never point outside the project."""
    parts = split_safe(relative)
    unsafe = DawError("path_unsafe", f"The project refers to an unsafe path: {relative[:80]!r}.",
                      "Do not use this project unless you trust its source.", IO)
    if parts is None:
        raise unsafe
    path = root
    for part in parts:
        path = path / part
        if is_link(path):
            raise unsafe
    if len(str(path)) > MAX_PATH:
        raise DawError("path_too_long", "The project's folder path is too long.",
                       "Move the project somewhere with a shorter path.", IO)
    return path
