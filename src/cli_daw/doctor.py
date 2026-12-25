"""Checks whether this computer is ready, and says what to do if it is not."""

from __future__ import annotations

import ctypes
import platform
import shutil
import sys
import sysconfig
from typing import Any

from . import computer, engine
from .catalog import Catalog, standard_folders
from .errors import DawError
from .files import app_home

LOW_DISK = 5 * 10**9


def run() -> list[dict[str, Any]]:
    checks: list[dict[str, Any]] = []

    def add(name: str, state: str, detail: str, fix: str = "") -> None:
        checks.append({"check": name, "state": state, "detail": detail, "fix": fix})

    x64 = sysconfig.get_platform() == "win-amd64"  # built into Python; platform.machine() asks the environment, which apps may leave out
    add("System", "ok" if x64 else "problem", f"{platform.system()} {platform.version()}",
        "" if x64 else "Only 64-bit Windows is supported so far.")
    add("Python", "ok", platform.python_version())
    if x64 and ctypes.windll.shell32.IsUserAnAdmin():
        add("Permissions", "warning", "Running as administrator",
            "Use a normal terminal. Plugins should not run with administrator rights.")
    else:
        add("Permissions", "ok", "Running as a normal user")
    try:
        hello = engine.call("hello", {}, timeout=15)
        add("Audio engine", "ok", f"{hello['engine_version']}, {hello['vst3_sdk']}")
    except DawError as e:
        add("Audio engine", "problem", e.message, e.hint)

    home = app_home()
    existing = next(p for p in [home, *home.parents] if p.exists())
    free = shutil.disk_usage(existing).free
    add("Disk space", "ok" if free > LOW_DISK else "warning", f"{free / 1e9:.1f} GB free on {existing.anchor}",
        "" if free > LOW_DISK else "Free some space, or keep sounds and projects on another drive.")
    try:
        plugins = Catalog().plugins.values()
        ready = sum(p["status"] == "ready" for p in plugins)
        waiting = sum(p["status"] in ("needs_approval", "changed") for p in plugins)
        add("Plugins", "ok" if ready else "warning", f"{ready} ready, {waiting} waiting for approval",
            "" if ready else "Sound effects work without any. For songs, use 'Add more sounds' in the Start menu, or 'daw music'.")
    except DawError as e:
        add("Plugins", "problem", e.message, e.hint)
    folders = [str(f) for f in standard_folders() if f.is_dir()]
    add("Plugin folders", "ok", ", ".join(folders) or "No standard VST3 folder exists yet")
    for line in computer.look():
        if line["name"] in ("Godot", "AI apps", "Small sound files", "Instruments for songs"):
            add(line["name"], "ok" if line["state"] == "ok" else "optional", line["text"], line["url"])
    return checks
