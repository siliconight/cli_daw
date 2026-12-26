"""FFmpeg, which small OGG files need. The user can add it with one choice, from its maker, at the version that we checked."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import bootstrap
from .files import app_home

PACK = "small-files"
HINT = "The user can add it once: 'Add more sounds' in the Start menu, or daw small-files in a terminal (109 MB)."


def plan() -> dict[str, Any]:
    """The one download: what it is, who makes it, its license and its size."""
    return bootstrap.make_plan(PACK, app_home() / "tools")["items"][0]


def program(name: str) -> Path | None:
    """The copy that this program brought, if the user chose it."""
    item = plan()
    path = Path(item["folder"]) / bootstrap.load_pack(PACK)["entries"][0]["programs"][name]["path"]
    return path if item["installed"] and path.is_file() else None


def install(progress: Callable[[int, int], None] = lambda done, total: None) -> str:
    """Call it only after the user agreed to the license and the download."""
    whole = bootstrap.make_plan(PACK, app_home() / "tools")
    return bootstrap.apply(whole, [i["id"] for i in whole["items"]], progress)[0]["folder"]


def remove() -> None:
    folder = Path(plan()["folder"])
    if (folder / bootstrap.RECEIPT).is_file():
        shutil.rmtree(folder, ignore_errors=True)
