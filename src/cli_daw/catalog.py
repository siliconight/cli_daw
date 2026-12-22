"""Finds VST3 plugins and remembers which exact files the user has approved.

Finding a plugin never runs its code. A plugin is loaded only after approval, in a
separate process, and only while its files still match the approved fingerprint.
"""

from __future__ import annotations

import hashlib
import json
import os
import struct
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import engine
from .errors import BLOCKED, DawError
from .files import app_home, save_own_json, sha256

SCHEMA = 1
SCAN_TIMEOUT = 60
MAX_FILES = 20_000
CRASHES = ("plugin_crashed", "plugin_timeout")


def standard_folders() -> list[Path]:
    folders = []
    if common := os.environ.get("COMMONPROGRAMFILES"):
        folders.append(Path(common) / "VST3")
    if local := os.environ.get("LOCALAPPDATA"):
        folders.append(Path(local) / "Programs" / "Common" / "VST3")
    return folders


def _is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def find(folder: Path) -> list[Path]:
    """Every .vst3 under a folder. Links are skipped, so nothing outside it is found."""
    found: list[Path] = []
    for current, folders, files in os.walk(folder):
        here = Path(current)
        for name in list(folders):
            if _is_link(here / name):
                folders.remove(name)
            elif name.lower().endswith(".vst3"):
                found.append(here / name)
                folders.remove(name)
        found += [here / n for n in files if n.lower().endswith(".vst3") and not _is_link(here / n)]
    return sorted(found)


def binary_of(plugin: Path) -> Path:
    return plugin / "Contents" / "x86_64-win" / plugin.name if plugin.is_dir() else plugin


def data_folder(plugin: Path) -> Path:
    """What a plugin may read: its whole folder if we installed it, else only itself."""
    for parent in plugin.parents:
        if (parent / "cli-daw-receipt.json").is_file():
            return parent
    return plugin


def is_x64(binary: Path) -> bool:
    """Read the Windows executable header without loading the file."""
    try:
        with binary.open("rb") as f:
            head = f.read(64)
            if head[:2] != b"MZ":
                return False
            f.seek(struct.unpack_from("<I", head, 60)[0])
            signature = f.read(6)
        return signature[:4] == b"PE\0\0" and signature[4:] == b"\x64\x86"
    except (OSError, struct.error, OverflowError):
        return False


def fingerprint(plugin: Path) -> str:
    """One hash covering every file in the plugin."""
    if not plugin.is_dir():
        return sha256(plugin)
    digest = hashlib.sha256()
    entries = sorted(plugin.rglob("*"), key=lambda p: p.relative_to(plugin).as_posix())
    if len(entries) > MAX_FILES:
        raise DawError("plugin_invalid", f"{plugin.name} contains too many files.", "", BLOCKED)
    for entry in entries:
        if _is_link(entry):
            raise DawError("plugin_invalid", f"{plugin.name} contains a link to another location.",
                           "Reinstall it from its publisher.", BLOCKED)
        if entry.is_file():
            digest.update(f"{entry.relative_to(plugin).as_posix()}\0{sha256(entry)}\n".encode())
    return digest.hexdigest()


class Catalog:
    def __init__(self, path: Path | None = None):
        self.path = path or app_home() / "catalog.json"
        self.plugins: dict[str, dict[str, Any]] = {}
        if self.path.exists():
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                if data["schema_version"] != SCHEMA:
                    raise ValueError("unknown version")
                self.plugins = dict(data["plugins"])
            except (OSError, ValueError, KeyError, TypeError) as e:
                raise DawError("catalog_damaged", f"The plugin list at {self.path} cannot be read.",
                               "Rename that file and scan again. Your plugins are not affected.",
                               BLOCKED) from e

    def save(self) -> None:
        save_own_json(self.path, {"schema_version": SCHEMA, "plugins": self.plugins})

    def scan(self, folders: list[Path]) -> None:
        """Update the list. Runs only approved, unchanged plugins not yet inspected."""
        for folder in folders:
            if not folder.is_dir():
                continue
            for path in find(folder.resolve()):
                key = str(path)
                entry = self.plugins.setdefault(key, {"name": path.stem, "status": "needs_approval"})
                if not is_x64(binary_of(path)):
                    entry.update(status="incompatible", reason="It is not a 64-bit Windows VST3 plugin.")
                elif entry["status"] == "incompatible":
                    entry.update(status="needs_approval", reason="")
        for key, entry in self.plugins.items():
            if not Path(key).exists():
                entry.update(status="missing", reason="The plugin is no longer at this location.")
            elif entry.get("fingerprint") and entry["status"] != "quarantined":
                if fingerprint(Path(key)) != entry["fingerprint"]:
                    entry.update(status="changed", reason="Its files changed after you approved it.")
                elif entry["status"] != "ready":
                    self._inspect(key)
        self.save()

    def approve(self, path: Path, trusted: bool = False) -> dict[str, Any]:
        """Trust these exact files, then inspect them in a separate process.

        Plugins run confined unless the user marks them as trusted.
        """
        path = path.resolve()
        if not path.exists() or path.suffix.lower() != ".vst3":
            raise DawError("plugin_not_found", f"There is no VST3 plugin at {path}.",
                           "Run 'daw plugins scan' to list what is installed.", BLOCKED)
        if not is_x64(binary_of(path)):
            raise DawError("incompatible", f"{path.name} is not a 64-bit Windows VST3 plugin.",
                           "Install the 64-bit VST3 version.", BLOCKED)
        self.plugins[str(path)] = {
            "name": path.stem, "status": "approved", "fingerprint": fingerprint(path),
            "confined": not trusted, "folder": str(data_folder(path)),
            "approved_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        self._inspect(str(path))
        self.save()
        return self.plugins[str(path)]

    def _inspect(self, key: str) -> None:
        entry = self.plugins[key]
        try:
            details = engine.call("describe", {"path": key},
                                  float(os.environ.get("CLI_DAW_SCAN_TIMEOUT", SCAN_TIMEOUT)),
                                  readable=[Path(entry["folder"])], confined=entry["confined"])
        except DawError as e:
            if e.code in ("engine_missing", "protocol_mismatch", "confinement_unavailable"):
                raise
            entry.update(status="quarantined" if e.code in CRASHES else "failed", reason=e.message)
            return
        entry.update(details, reason="")
        entry["status"] = "ready" if any(c["status"] == "ok" for c in details["classes"]) else "failed"
        if entry["status"] == "failed":
            entry["reason"] = next((c["reason"] for c in details["classes"]),
                                   "It contains no audio plugins.")

    def release(self, name: str) -> dict[str, Any]:
        """Forget a quarantine. The plugin must be approved again before it runs."""
        for entry in self.plugins.values():
            if entry["status"] == "quarantined" and entry["name"].lower() == name.lower():
                entry.pop("fingerprint", None)
                entry.update(status="needs_approval", reason="")
                self.save()
                return entry
        raise DawError("plugin_not_found", f"No quarantined plugin is called {name}.",
                       "Run 'daw plugins quarantine' to list them.", BLOCKED)

    def lookup(self, wanted: str) -> tuple[str, dict[str, Any], dict[str, Any]]:
        """Find a plugin by class ID or exact name. Returns path, entry and class."""
        matches = [
            (key, entry, item)
            for key, entry in self.plugins.items() for item in entry.get("classes", [])
            if item["status"] == "ok" and wanted.lower() in (item["class_id"].lower(), item["name"].lower())
        ]
        usable = [m for m in matches if m[1]["status"] == "ready"]
        if len(usable) > 1:
            raise DawError("plugin_ambiguous", f"More than one installed plugin matches {wanted}.",
                           "Remove one copy, or use the class ID.", BLOCKED)
        if usable:
            return usable[0]
        listed = [e for e in self.plugins.values() if e["name"].lower() == wanted.lower()]
        state = (matches[0][1] if matches else listed[0] if listed else {}).get("status")
        if state == "changed":
            raise DawError("plugin_changed", f"{wanted} changed after you approved it.",
                           "If you updated it yourself, approve it again.", BLOCKED)
        if state == "quarantined":
            raise DawError("plugin_quarantined", f"{wanted} is quarantined because it crashed or hung.",
                           "See 'daw plugins quarantine'.", BLOCKED)
        if state in ("needs_approval", "approved"):
            raise DawError("plugin_unapproved", f"{wanted} is installed but not approved.",
                           "Run 'daw plugins approve PATH' if you trust it.", BLOCKED)
        raise DawError("plugin_missing", f"{wanted} is not installed or not in the plugin list.",
                       "Install it, then run 'daw plugins scan'.", BLOCKED)

    def resolve(self, wanted: str) -> dict[str, Any]:
        """Like lookup, but also confirms the files still match just before use."""
        key, entry, item = self.lookup(wanted)
        if not Path(key).exists():
            raise DawError("plugin_missing", f"{wanted} is no longer installed.",
                           "Reinstall it, then run 'daw plugins scan'.", BLOCKED)
        if fingerprint(Path(key)) != entry["fingerprint"]:
            entry.update(status="changed", reason="Its files changed after you approved it.")
            self.save()
            raise DawError("plugin_changed", f"{wanted} changed after you approved it.",
                           "If you updated it yourself, approve it again.", BLOCKED)
        return {"path": key, "class_id": item["class_id"], "name": item["name"],
                "vendor": item["vendor"], "version": item["version"],
                "fingerprint": entry["fingerprint"],
                "confined": entry["confined"], "folder": entry["folder"]}
