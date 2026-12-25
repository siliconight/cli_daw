"""Looks at what this computer already has, before anything is installed.

It only reads: names of files, the version that a program carries inside it, and a few of Windows' own lists. It starts no program, goes
to no website, and keeps what it saw on this computer.
"""

from __future__ import annotations

import ctypes
import itertools
import os
import re
import shutil
import sys
import sysconfig
from collections.abc import Iterable
from ctypes import wintypes
from pathlib import Path
from typing import Any

from . import __version__, connect, delivery, music_setup
from .errors import DawError
from .files import app_home

GODOT = (4, 3)  # the first version that can play the music files we make for it
GODOT_PAGE = "https://godotengine.org/download/windows/"
PROGRAM_BYTES = 900_000_000  # the program with its sound effects, both copies during an update
WINDOWS = 17763  # 10, version 1809: the first where a plugin can be confined as we do it


def version_of(program: Path) -> tuple[int, ...]:
    """The version that a Windows program carries inside it, read without starting it."""
    try:
        api = ctypes.WinDLL("version")
        size = api.GetFileVersionInfoSizeW(str(program), None)
        data = ctypes.create_string_buffer(size)
        found, length = ctypes.c_void_p(), wintypes.UINT()
        if not size or not api.GetFileVersionInfoW(str(program), 0, size, data) or \
                not api.VerQueryValueW(data, ctypes.c_wchar_p("\\"), ctypes.byref(found), ctypes.byref(length)):
            return ()
        words = ctypes.cast(found, ctypes.POINTER(wintypes.DWORD))
        version = words[2] >> 16, words[2] & 0xFFFF, words[3] >> 16
        return version if any(version) else ()
    except (OSError, AttributeError, ValueError):
        return ()


def _steam() -> Iterable[Path]:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            steam = Path(winreg.QueryValueEx(key, "SteamPath")[0])
        yield steam
        listed = (steam / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8", errors="replace")
        yield from (Path(p.replace("\\\\", "\\")) for p in re.findall(r'"path"\s+"([^"]+)"', listed))
    except (ImportError, OSError):
        return


def _shortcuts(folders: Iterable[Path]) -> Iterable[Path]:
    """Where shortcuts named Godot lead to. The address stands in the shortcut as plain text."""
    for folder in folders:
        for link in [*folder.glob("*odot*.lnk"), *folder.glob("*odot*/*odot*.lnk")] if folder.is_dir() else ():
            try:
                data = link.read_bytes()
            except OSError:
                continue
            for text in (data.decode("latin-1"), data.decode("utf-16-le", "ignore"), data[1:].decode("utf-16-le", "ignore")):
                yield from (Path(m) for m in re.findall(r"[A-Za-z]:\\[^\x00-\x1f\"<>|?*]+?\.exe", text))


def godot_places() -> list[Path]:
    """Folders where Godot usually is. It needs no installer, so many people just unpack it somewhere."""
    home, env = Path.home(), os.environ
    local, data = Path(env.get("LOCALAPPDATA", home / "AppData/Local")), Path(env.get("PROGRAMDATA", "C:/ProgramData"))
    roots = [home / "Downloads", home / "Desktop", home / "Documents", home / "OneDrive/Desktop", home / "Godot", home / "scoop/apps/godot/current",
             home / "scoop/apps/godot-mono/current", data / "chocolatey/lib/godot/tools", local / "Programs/Godot", local / "Godot",
             *(Path(env[k]) / "Godot" for k in ("PROGRAMFILES", "PROGRAMFILES(X86)") if k in env), *(s / "steamapps/common/Godot Engine" for s in _steam()),
             *(Path(f"{d}:/Godot") for d in "CDEFG")]
    winget = local / "Microsoft/WinGet/Packages"
    return list(dict.fromkeys([*roots, *(winget.glob("GodotEngine*") if winget.is_dir() else ())]))


def _named(folder: Path, most: int = 20_000) -> list[Path]:
    """What is called Godot in one folder. Some folders hold a million files, so this stops looking after a fair number."""
    try:
        with os.scandir(folder) as entries:
            return [Path(e.path) for e in itertools.islice(entries, most) if e.name.lower().startswith("godot")]
    except OSError:
        return []


def godots(places: list[Path] | None = None, shortcuts: list[Path] | None = None) -> list[dict[str, Any]]:
    """Every copy of Godot that can be found, newest first and previews last. Copies in unusual places may be missed."""
    env = os.environ
    if shortcuts is None:
        shortcuts = [Path(env[k]) / "Microsoft/Windows/Start Menu/Programs" for k in ("APPDATA", "PROGRAMDATA") if k in env] + [Path.home() / "Desktop"]
    seen: list[Path] = [Path(p) for name in ("godot", "godot4") if (p := shutil.which(name))] if places is None else []
    seen += _shortcuts(shortcuts)
    for place in godot_places() if places is None else places:
        for path in _named(place):  # as it is unpacked, and one folder deep
            seen += [path] if path.suffix.lower() == ".exe" and not path.is_dir() else [p for p in _named(path) if p.suffix.lower() == ".exe"]
    found = {}
    for path in seen:
        try:
            path = path.resolve()
            if not path.is_file() or not path.name.lower().startswith("godot") or "console" in path.name.lower():
                continue
        except OSError:
            continue
        named = re.search(r"v(\d+)\.(\d+)(?:\.(\d+))?", path.name)
        version = version_of(path) or tuple(int(n or 0) for n in named.groups()) if named else version_of(path)
        if version:
            found[path] = {"version": version, "path": str(path), "preview": bool(re.search(r"-(dev|alpha|beta|rc)\d*", path.name))}
    return sorted(found.values(), key=lambda g: (not g["preview"], g["version"]), reverse=True)


def _said(version: Iterable[int]) -> str:
    parts = [*version]
    return ".".join(map(str, parts[:2] if len(parts) > 2 and not parts[2] else parts))


def _free(folder: Path) -> tuple[int, str]:
    there = next(p for p in [folder.absolute(), *folder.absolute().parents] if p.exists())
    return shutil.disk_usage(there).free, there.anchor


def look(dest: Path | None = None) -> list[dict[str, str]]:
    """One line for each thing that matters: `ok` is there, `add` is what we bring, `optional` is up to the user, `problem` stops us."""
    from . import install
    lines: list[dict[str, str]] = []

    def say(state: str, name: str, text: str, url: str = "") -> None:
        lines.append({"state": state, "name": name, "text": text, "url": url})

    # Without these it cannot work.
    build = sys.getwindowsversion().build if hasattr(sys, "getwindowsversion") else 0
    if sysconfig.get_platform() != "win-amd64":
        say("problem", "Windows", "CLI DAW needs 64-bit Windows on an Intel or AMD processor.")
    elif build < WINDOWS:
        say("problem", "Windows", f"This is build {build}. CLI DAW needs Windows 10, version 1809, or newer.")
    else:
        say("ok", "Windows", f"{'11' if build >= 22000 else '10'}, 64-bit")
    dest = dest or install.target()
    free, drive = _free(dest)
    say("ok" if free > PROGRAM_BYTES else "problem", "Disk space",
        f"{free / 1e9:.0f} GB free on {drive}" + ("" if free > PROGRAM_BYTES else f" It needs {PROGRAM_BYTES / 1e9:.1f} GB. Free some space first."))

    # What we bring, and what is here already.
    if install.is_app(dest):
        before = _app_version(dest)
        say("add", "CLI DAW", f"{f'version {before}' if before else 'an older copy'} is here and becomes {__version__}. Your sounds stay" if before != __version__ else f"{before} is here and is put in place again. Your sounds stay")
    else:
        say("add", "CLI DAW", f"version {__version__}, with its own Python and audio engine. Nothing else has to be installed for it")
    try:
        if music_setup.complete():
            say("ok", "Instruments for songs", "all here")
        else:
            plan = music_setup.plan()
            left, whole = plan["download_bytes"], music_setup.whole_size(plan)
            room, where = _free(app_home())
            if whole - left < 50_000_000:
                part = f"not here yet ({left / 1e9:.1f} GB)"
            elif left < 100_000_000:
                part = f"almost all here. {max(1, round(left / 1e6))} MB are missing"
            else:
                part = f"{(whole - left) / 1e9:.1f} of {whole / 1e9:.1f} GB are here already. {left / 1e9:.1f} GB are missing"
            say("optional", "Instruments for songs", f"{part}. You choose on a later page" if room > left + 1_500_000_000 else f"{part}, and {where} has too little space for them now")
    except (DawError, OSError, KeyError):
        say("optional", "Instruments for songs", "not here yet. You choose on a later page")

    # What works together with us.
    apps = connect.apps()
    say("ok" if apps else "optional", "AI apps", f"{', '.join(a['name'] for a in apps.values())}. You choose which to connect" if apps else
        "none found. CLI DAW also works without one")
    engines = godots()
    good = [g for g in engines if g["version"][:2] >= GODOT]
    if good:
        say("ok", "Godot", f"{_said(good[0]['version'])}{' (a preview)' if good[0]['preview'] else ''} is here, and plays everything that CLI DAW makes"
            + (f". Also found: {', '.join(others)}" if (others := [_said(g["version"]) + (" (a preview)" if g["preview"] else "") for g in engines if g is not good[0]][:4]) else ""))
    elif engines:
        say("optional", "Godot", f"{_said(engines[0]['version'])} is here. The music of a whole game needs {_said(GODOT)} or newer. Single sounds work in any version", GODOT_PAGE)
    else:
        say("optional", "Godot", "not found in the usual places. You only need it for a Godot game", GODOT_PAGE)
    small = delivery.available()
    say("ok" if small else "optional", "Small sound files", "Pressor and FFmpeg are here, so games can get small OGG files" if small else
        "games get WAV files. For small OGG files, Pressor and FFmpeg are needed")
    return lines


def _app_version(dest: Path) -> str:
    try:
        text = (dest / "python/Lib/site-packages/cli_daw/__init__.py").read_text(encoding="utf-8")
    except OSError:
        text = ""
    found = re.search(r'__version__\s*=\s*"([\w.]+)"', text)
    return found[1] if found else ""


def blocked(lines: list[dict[str, str]]) -> list[str]:
    return [f"{line['name']}: {line['text']}" for line in lines if line["state"] == "problem"]


MARKS = {"ok": "✓", "add": "+", "optional": "○", "problem": "✗"}
PLAIN = {"ok": "is here ", "add": "comes   ", "optional": "optional", "problem": "PROBLEM "}  # an older text window cannot show the marks


def as_text(lines: list[dict[str, str]]) -> list[str]:
    return [f"  {PLAIN[line['state']]}  {line['name']}: {line['text']}." for line in lines]
