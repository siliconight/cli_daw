"""Small file helpers that never overwrite user files or leave half-written ones."""

from __future__ import annotations

import hashlib
import http.client
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .errors import IO, DawError


def app_home() -> Path:
    """Where the application keeps its own catalog and settings."""
    override = os.environ.get("CLI_DAW_HOME")
    if override:
        return Path(override)
    return Path(os.environ["LOCALAPPDATA"]) / "cli-daw"


def app_folder() -> Path | None:
    """The folder of the installed program, or None when it runs from its source code."""
    found = Path(sys.base_prefix).parent
    return found if (found / "cli-daw-app.json").is_file() else None


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


OFFLINE = (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError)
PAUSES = (2, 5, 15, 30)  # seconds; long enough for a router to come back


def patiently(fetch: Callable[[], Any]) -> Any:
    """Try a download again when the connection drops, but not when the server says no."""
    for pause in (*PAUSES, None):
        try:
            return fetch()
        except OFFLINE as e:
            if pause is None or isinstance(e, urllib.error.HTTPError) and e.code < 500 and e.code not in (408, 429):
                raise DawError("download_failed", "The download failed.", "Check the internet connection and try again. It continues where it stopped.", IO) from e
            time.sleep(pause)


def staging_name(target: Path) -> Path:
    return target.with_name(f".{target.name}.{uuid.uuid4().hex[:12]}.partial")


def check_new_output(target: Path) -> None:
    if os.path.lexists(target):
        raise DawError("output_exists", f"{target} already exists.",
                       "Choose a new name. Existing files are never replaced.", IO)
    if not target.parent.is_dir():
        raise DawError("output_unwritable", f"The folder {target.parent} does not exist.",
                       "Create the folder first, or choose another one.", IO)


def promote(staged: Path, target: Path) -> None:
    """Move a finished file into place. Windows refuses if the target exists."""
    for wait in (0.1, 0.2, 0.5, 1, 2, 4, 0):  # antivirus and cloud backup programs hold new files open for a moment
        try:
            os.rename(staged, target)
            return
        except FileExistsError:
            break
        except PermissionError:
            if os.path.lexists(target):
                break
            if not wait:
                raise DawError("file_in_use", f"Another program is using {staged.parent}.",
                               "Wait a moment and try again. An antivirus or cloud backup program may be reading it.", IO) from None
            time.sleep(wait)
    raise DawError("output_exists", f"{target} already exists.",
                   "Choose a new name. Existing files are never replaced.", IO)


def save_own_json(path: Path, data: Any) -> None:
    """Atomically replace a file that belongs to the application."""
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = staging_name(path)
    try:
        with staged.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
            f.flush()
            os.fsync(f.fileno())
        for wait in (0.05, 0.1, 0.2, 0.4, 0):  # Windows refuses while another program is reading the old file
            try:
                os.replace(staged, path)
                break
            except PermissionError:
                if not wait:
                    raise
                time.sleep(wait)
    finally:
        staged.unlink(missing_ok=True)
