"""Small file helpers that never overwrite user files or leave half-written ones."""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
import uuid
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


def staging_name(target: Path) -> Path:
    return target.with_name(f".{target.name}.{uuid.uuid4().hex}.partial")


def check_new_output(target: Path) -> None:
    if os.path.lexists(target):
        raise DawError("output_exists", f"{target} already exists.",
                       "Choose a new name. Existing files are never replaced.", IO)
    if not target.parent.is_dir():
        raise DawError("output_unwritable", f"The folder {target.parent} does not exist.",
                       "Create the folder first, or choose another one.", IO)


def promote(staged: Path, target: Path) -> None:
    """Move a finished file into place. Windows refuses if the target exists."""
    try:
        os.rename(staged, target)
    except FileExistsError:
        raise DawError("output_exists", f"{target} already exists.",
                       "Choose a new name. Existing files are never replaced.", IO) from None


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
