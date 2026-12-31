"""Where finished work goes on a user's computer: one tidy folder, with every project in a folder of its own.

    CLI DAW/
      START HERE.txt
      Effects/Goblin Cave/Version 2/    finished files and their rights sheet
      Effects/Goblin Cave/Project files/    what the program needs to change them later
      Music/...
      My Samples/    sounds of the user's own, see own_sounds.py
      Made by Hand/...    effects with sounds that no AI may use, see by_hand.py
      Games/Medieval Game/Version 1/    music and sounds of a whole game, sorted for a game engine

Only names cross into this module, never paths, so a request can neither read nor write anywhere else.
"""

from __future__ import annotations

import ctypes
import json
import os
import re
import shutil
import sys
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from . import by_hand
from .errors import IO, DawError
from .files import promote, save_own_json
from .paths import check_root, is_link

KINDS = {"effects": "Effects", "music": "Music"}
SHELVES = {**KINDS, "games": "Games"}  # a game is a list of projects, so it is no project itself
WORKING, VERSION = "Project files", re.compile(r"Version (\d{1,5})")
LONGEST = 40
HEARD = "versions.json"
_DEVICES = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)", re.I)
WELCOME = """This folder holds everything that CLI DAW makes for you.

  Effects    sound effects, one folder for each project
  Music      songs, one folder for each project
  Games      everything for a whole game, sorted for a game engine
  My Samples    your own sounds. Put files there, and new sounds and songs can use them. Its READ ME FIRST.txt says how
  Basic Sounds    200 simple game sounds to fall back on, once they are there
  My Taste.json    what you like. Every new song and sound follows it, and updates never change it

Inside a project, "Version 1", "Version 2" and so on hold the finished files. The highest number is the newest. Each has
a RIGHTS.txt that says where every sound came from and what you may do with it.
"Project files" is what the program needs to change your sounds later. You can leave it alone.

You may copy, rename or delete anything here. To use sounds in a game, copy a whole Version folder into it.
"""


def _documents() -> Path:
    """The real Documents folder, which people and backup programs often move."""
    if sys.platform == "win32":
        guid = (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID("FDD39AD0-238F-46AF-ADB4-6C85480369C7").bytes_le)
        found = ctypes.c_wchar_p()
        if not ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(found)):
            text = found.value
            ctypes.windll.ole32.CoTaskMemFree(found)
            if text:
                return Path(text)
    return Path.home() / "Documents"


def root() -> Path:
    override = os.environ.get("CLI_DAW_LIBRARY")
    return Path(override) if override else _documents() / "CLI DAW"


def prepare() -> Path:
    """Create the folder and its short guide."""
    where = root()
    if is_link(where):
        raise DawError("path_unsafe", f"{where} is a link to another location.", "Use the real folder.", IO)
    for name in KINDS.values():
        (where / name).mkdir(parents=True, exist_ok=True)
    from . import own_sounds
    own_sounds.prepare()
    try:
        with (where / "START HERE.txt").open("x", encoding="utf-8") as f:
            f.write(WELCOME)
    except FileExistsError:
        pass
    return where


def shelf(kind: str) -> str:
    """The folder for a kind of project. What a person makes at the window has one of its own, see by_hand.py."""
    return by_hand.MADE if kind == "effects" and by_hand.on() else SHELVES[kind]


def title(text: str) -> str:
    """A folder name that Windows accepts and a person can read."""
    kept = "".join(c if c.isalnum() or c in " -_" else " " for c in unicodedata.normalize("NFKC", str(text)))
    words, name = kept.split(), ""
    for word in words:
        if name and len(name) + 1 + len(word) > LONGEST:
            break
        name = f"{name} {word}".strip()[:LONGEST]
    name = name.strip(" -_")
    name = name if any(c.isupper() for c in name) else name.title()
    return f"{name} Sounds" if _DEVICES.fullmatch(name) else name


def folder(kind: str, name: str) -> Path:
    clean = title(name)
    if not clean:
        raise DawError("invalid_input", "A project needs a name with letters or numbers.")
    found = root() / shelf(kind) / clean
    if is_link(found) or is_link(found.parent) or is_link(found / WORKING):
        raise DawError("path_unsafe", f"{found} is a link to another location.", "Use the real folder.", IO)
    return found


def new(kind: str, name: str) -> Path:
    """A free folder for a new project. A number is added when the name is taken."""
    prepare()
    clean = title(name) or "Untitled"
    names = (clean if i == 1 else f"{clean[:LONGEST - 5].strip()} {i}" for i in range(1, 10000))
    free = next(folder(kind, n) for n in names if not any(folder(k, n).exists() for k in SHELVES))  # one name, one project
    check_root(free)
    return free


def find(kind: str, name: str) -> Path:
    found = folder(kind, name)
    if not (found / WORKING).is_dir():
        known = ", ".join(p["name"] for p in listing(kind)[:20])
        raise DawError("not_found", f"There is no {kind.removesuffix('s') if kind == 'games' else kind + ' project'} called '{title(name)}'.", f"Known projects: {known}." if known else "Nothing has been made yet.")
    return found


def kind_of(name: str) -> str:
    """Whether a project holds effects or music."""
    return "music" if not by_hand.on() and (folder("music", name) / WORKING).is_dir() else "effects"


def note_version(project: Path, snapshot: str) -> None:
    """Remember which saved states the user has heard, so that undo goes back to one of those."""
    save_own_json(project / WORKING / HEARD, [*heard(project), snapshot][-1000:])


def heard(project: Path) -> list[str]:
    try:
        found = json.loads((project / WORKING / HEARD).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [s for s in found if isinstance(s, str)] if isinstance(found, list) else []


def versions(folder: Path) -> list[tuple[int, Path]]:
    return sorted((int(m[1]), p) for p in folder.iterdir() if (m := VERSION.fullmatch(p.name)) and p.is_dir() and not is_link(p))


def deliver(finished: Path, folder: Path) -> Path:
    """Move an export out of the working files, to where the user looks for it. Older versions stay as they are."""
    target = folder / f"Version {max((n for n, _ in versions(folder)), default=0) + 1}"
    promote(finished, target)
    return target


def listing(kind: str) -> list[dict[str, Any]]:
    where = root() / shelf(kind)
    if not where.is_dir() or is_link(where):
        return []
    found = [p for p in where.iterdir() if (p / WORKING).is_dir() and not is_link(p)]
    result = []
    for p in sorted(found, key=lambda p: p.stat().st_mtime, reverse=True):
        done = versions(p)
        result.append({"name": p.name, "kind": kind, "versions": len(done), "folder": str(done[-1][1] if done else p)})
    return result


def discard(folder: Path) -> None:
    """Remove a project that failed before it had anything to show."""
    if folder.parent in [root() / shelf(k) for k in KINDS] and folder.is_dir() and not is_link(folder) and not versions(folder):
        shutil.rmtree(folder, ignore_errors=True)
