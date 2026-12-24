"""'Repair CLI DAW': finds what is broken in one installation, and mends what can be mended without the internet.

It never deletes a finished sound. A damaged project goes back to its newest readable state, and the damaged file is kept beside it.
"""

from __future__ import annotations

import os
import shutil
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from . import jobs, library, music_setup
from .catalog import Catalog
from .errors import DawError
from .files import app_folder, app_home

OLD = 24 * 3600  # seconds; younger leftovers may belong to a program that is running


def _aside(name: str) -> bool:
    """Move a damaged list of our own out of the way, so that a new one can be made."""
    path = app_home() / name
    if not path.exists():
        return False
    os.replace(path, path.with_name(f"{path.stem}.damaged-{datetime.now():%Y%m%d-%H%M%S}{path.suffix}"))
    return True


def _program() -> list[str]:
    from . import install
    app = app_folder()
    if not app:
        return []
    try:
        install.check(app)
    except (DawError, OSError, ValueError, KeyError):
        return ["Program files are missing or damaged. Unpack the ZIP file again and run 'Install CLI DAW'. Your sounds stay."]
    return []


def _leftovers() -> int:
    work, gone = app_home() / "work", 0
    for path in work.iterdir() if work.is_dir() else []:
        if time.time() - path.stat().st_mtime > OLD:
            shutil.rmtree(path, ignore_errors=True) if path.is_dir() and not path.is_junction() else path.unlink(missing_ok=True)
            gone += 1
    return gone


def _projects() -> tuple[list[str], list[str]]:
    mended, lost = [], []
    for kind in library.KINDS:
        for item in library.listing(kind):
            folder = library.folder(kind, item["name"])
            try:
                project = jobs.OPEN[kind].open(folder / library.WORKING)
            except DawError as e:
                if e.code == "project_too_new":
                    lost.append(f"{item['name']}: made by a newer version of CLI DAW. Update to open it.")
                    continue
                project = jobs.OPEN[kind](folder / library.WORKING)
                good = next((h for h in project.history() if h["usable"]), None)
                if not good:
                    lost.append(f"{item['name']}: cannot be changed any more, but its finished files are fine.")
                    continue
                project.restore(good["revision"])
                mended.append(f"{item['name']}: went back to its newest readable state")
            missing = []
            for name, digest in project.files().items():
                try:
                    project.checked(name, digest)
                except DawError:
                    missing.append(name)
            if missing:
                lost.append(f"{item['name']}: {len(missing)} of its working files are missing or damaged, so it may not change any more. Its finished files are fine.")
    return mended, lost


def run(say: Callable[[str], None] = lambda _: None) -> dict[str, Any]:
    """Returns what was mended, and what needs the user."""
    say("Checking the program...")
    needs, mended = _program(), []
    library.prepare()
    if names := jobs.tidy():
        mended.append(f"Took away unfinished work: {', '.join(names)}")
    if count := _leftovers():
        mended.append(f"Removed {count} old temporary folders")
    say("Checking your projects...")
    fixed, lost = _projects()
    mended, needs = mended + fixed, needs + lost
    try:
        Catalog()
    except DawError:
        _aside("catalog.json")
        mended.append("Made a new list of plugins")
    say("Checking the instruments. This can take a few minutes...")
    state = music_setup.mend()
    mended += state["mended"]
    needs += state["needs"]
    return {"mended": mended, "needs_you": needs, "ok": not needs}


