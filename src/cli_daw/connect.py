"""Tells an AI app on this computer about CLI DAW, by adding one entry to the app's own settings file.

Everything else in that file stays as it is, a copy of the old file is kept, and `remove` takes the entry out again.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from .errors import IO, DawError
from .files import save_own_json
from .paths import is_link

ENTRY = "cli-daw"


def entry() -> dict[str, Any]:
    return {"command": str(Path(sys.executable)), "args": ["-m", "cli_daw", "mcp"]}


def apps() -> dict[str, dict[str, Any]]:
    """The apps that are on this computer and keep such a list, each with its settings file."""
    home = Path.home()
    roaming, local = Path(os.environ.get("APPDATA", home / "AppData/Roaming")), Path(os.environ.get("LOCALAPPDATA", home / "AppData/Local"))
    packaged = sorted((local / "Packages").glob("Claude_*/LocalCache/Roaming/Claude")) if (local / "Packages").is_dir() else []
    claude = next((p for p in packaged if p.is_dir()), roaming / "Claude")
    places = {"claude": ("Claude Desktop", claude / "claude_desktop_config.json"), "cursor": ("Cursor", home / ".cursor/mcp.json"),
              "lmstudio": ("LM Studio", home / ".lmstudio/mcp.json"), "gemini": ("Gemini CLI", home / ".gemini/settings.json"),
              "windsurf": ("Windsurf", home / ".codeium/windsurf/mcp_config.json")}
    return {key: {"name": name, "file": file} for key, (name, file) in places.items() if file.parent.is_dir()}


def _read(file: Path) -> dict[str, Any]:
    if is_link(file):
        raise DawError("path_unsafe", f"{file} is a link to another file.", "Add the entry by hand; see 'daw connect'.", IO)
    try:
        found = json.loads(file.read_text(encoding="utf-8-sig")) if file.exists() and file.stat().st_size else {}
    except (OSError, ValueError) as e:
        raise DawError("settings_unreadable", f"{file} cannot be read, so it was left alone.", "Add the entry by hand; see 'daw connect'.", IO) from e
    if not isinstance(found, dict) or not isinstance(found.get("mcpServers", {}), dict):
        raise DawError("settings_unreadable", f"{file} has an unexpected form, so it was left alone.", "Add the entry by hand; see 'daw connect'.", IO)
    return found


def _app(key: str) -> dict[str, Any]:
    known = apps()
    if key not in known:
        raise DawError("not_found", f"'{key}' was not found on this computer.", f"Found: {', '.join(known) or 'none'}. Any other app that speaks MCP can use the entry that 'daw connect' shows.")
    return known[key]


def add(key: str) -> dict[str, Any]:
    app = _app(key)
    data = _read(app["file"])
    if data.get("mcpServers", {}).get(ENTRY) == entry():
        return {"app": app["name"], "file": str(app["file"]), "changed": False}
    _save(app["file"], {**data, "mcpServers": {**data.get("mcpServers", {}), ENTRY: entry()}})
    return {"app": app["name"], "file": str(app["file"]), "changed": True}


def remove(key: str) -> dict[str, Any]:
    app = _app(key)
    data = _read(app["file"])
    found = data.get("mcpServers", {})
    if ENTRY in found:
        _save(app["file"], {**data, "mcpServers": {k: v for k, v in found.items() if k != ENTRY}})
    return {"app": app["name"], "file": str(app["file"]), "changed": ENTRY in found}


def _save(file: Path, data: dict[str, Any]) -> None:
    try:
        if file.exists() and not file.with_name(file.name + ".before-cli-daw").exists():  # the first copy is the original
            shutil.copyfile(file, file.with_name(file.name + ".before-cli-daw"))
        save_own_json(file, data)
    except OSError as e:
        raise DawError("write_failed", f"{file} could not be changed.", "Close the app and try again.", IO) from e
