"""Remembers what went wrong, and writes a report that a user can read before sharing it. Nothing is ever sent anywhere.

Kept: the kind of error and the places in our own code. Left out: what was asked for, names of projects and files, and the
error's own words, because those can hold any of the above.
"""

from __future__ import annotations

import json
import os
import platform
import re
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any

from . import __version__, doctor, library
from .errors import DawError
from .files import app_folder, app_home, save_own_json

KEPT = 20
REPORT = "Problem report.txt"


def _path() -> Path:
    return app_home() / "problems.json"


def recent() -> list[dict[str, Any]]:
    try:
        found = json.loads(_path().read_text(encoding="utf-8"))
        return [p for p in found if isinstance(p, dict)][-KEPT:]
    except (OSError, ValueError, TypeError):
        return []


def note(error: BaseException, doing: str) -> None:
    """Never fails: a full disk must not hide the first problem behind a second one."""
    frames = [f"{Path(f.filename).name}:{f.lineno} {f.name}" for f in traceback.extract_tb(error.__traceback__)][-12:]
    item = {"time": datetime.now().isoformat(timespec="seconds"), "version": __version__, "doing": doing,
            "error": error.code if isinstance(error, DawError) else type(error).__name__, "where": frames}
    if isinstance(error, OSError):
        item["number"] = getattr(error, "winerror", None) or error.errno
    try:
        save_own_json(_path(), [*recent(), item][-KEPT:])
    except OSError:
        pass


def scrub(text: str) -> str:
    """Take out the names of the person and their computer."""
    for place, shown in ((str(library.root()), "<your sounds>"), (str(Path.home()), "<you>"), (os.environ.get("USERPROFILE"), "<you>")):
        if place:
            text = re.sub(re.escape(place), lambda _, s=shown: s, text, flags=re.I)
    for name in {os.environ.get("USERNAME"), os.environ.get("COMPUTERNAME"), Path.home().name}:
        if name and len(name) > 1:
            text = re.sub(rf"(?<!\w){re.escape(name)}(?!\w)", "<name>", text, flags=re.I)
    return text


def report() -> Path:
    lines = ["CLI DAW PROBLEM REPORT", f"Written {datetime.now():%Y-%m-%d %H:%M}. It was saved on this computer and sent to nobody.",
             "It holds no names, no project names and nothing that you asked for. Read it, then share it if you like.", "",
             f"Version: {__version__}, {'installed' if app_folder() else 'from source'}", f"Windows: {platform.version()}, {os.cpu_count()} processors, Python {platform.python_version()}", "", "Checks"]
    lines += [f"  [{c['state']}] {c['check']}: {c['detail']}" for c in doctor.run()]
    try:
        lines += [f"  Projects: {sum(len(library.listing(k)) for k in library.KINDS)}"]
    except OSError as e:
        lines += [f"  Projects cannot be listed (error {e.errno})"]
    lines += ["", "Last problems, newest first"]
    for p in reversed(recent()):
        lines += [f"  {p.get('time')}  version {p.get('version')}, {p.get('doing')}: {p.get('error')} {p.get('number', '')}".rstrip(), *(f"      {f}" for f in p.get("where", []))]
    if not recent():
        lines.append("  None were noted.")
    target = library.prepare() / REPORT
    target.write_text(scrub("\n".join(lines)) + "\n", encoding="utf-8")
    return target


def explain(error: BaseException, doing: str) -> DawError:
    """Put an unexpected failure into words that help."""
    from .errors import IO
    note(error, doing)
    number = getattr(error, "winerror", None) or getattr(error, "errno", None)
    if isinstance(error, OSError) and number in (28, 39, 112):
        return DawError("disk_full", "The disk is full.", "Nothing was changed. Free some space and try again.", IO)
    if isinstance(error, MemoryError):
        return DawError("out_of_memory", "This computer ran out of memory.", "Nothing was changed. Close some programs, or ask for fewer or shorter sounds.", IO)
    if isinstance(error, PermissionError):
        return DawError("file_in_use", "Windows did not allow a file to be written.",
                        "Nothing was changed. Close programs that use the project, and try again. If it keeps happening, your antivirus may be blocking CLI DAW.", IO)
    return DawError("unexpected", "Something went wrong inside CLI DAW, and nothing was changed.",
                    "Try again, or try other words. If it keeps happening, use 'Repair CLI DAW' in the Start menu, or 'Report a problem' to write a report.", 1)


