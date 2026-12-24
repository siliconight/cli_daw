"""Runs the native engine in a separate process, one request at a time."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from . import sandbox
from .errors import BLOCKED, PLUGIN, DawError
from .files import app_home

PROTOCOL = 1

# Plugins get a normal Windows environment without the user's other variables,
# which may hold tokens and keys.
_ENV_KEEP = (
    "SYSTEMROOT", "WINDIR", "SYSTEMDRIVE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA",
    "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "PUBLIC", "ALLUSERSPROFILE", "PROGRAMDATA",
    "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432", "COMMONPROGRAMFILES",
    "COMMONPROGRAMFILES(X86)", "COMMONPROGRAMW6432", "NUMBER_OF_PROCESSORS",
    "PROCESSOR_ARCHITECTURE", "OS",
)

_HINTS = {
    "output_exists": "Choose a new name. Existing files are never replaced.",
    "unsupported_buses": "Only plugins with a stereo main input and output are supported so far.",
    "no_audio_device": "Check that speakers or headphones are connected and chosen in Windows.",
    "audio_device_lost": "Check the connection and play again.",
    "invalid_parameter": "Run 'daw plugins inspect' to see the available parameters.",
}


def engine_path() -> Path:
    folder = os.environ.get("CLI_DAW_BIN")
    path = (Path(folder) if folder else Path(__file__).parent / "bin") / "daw-engine.exe"
    if not path.is_file():
        raise DawError("engine_missing", "The audio engine is not installed.",
                       "Build it with 'python scripts/dev.py all', then set CLI_DAW_BIN "
                       "to the build's bin folder.", BLOCKED)
    return path


def worker_env(work: Path, confined: bool) -> dict[str, str]:
    env = {k.upper(): v for k, v in os.environ.items() if k.upper() in _ENV_KEEP}
    system = Path(env.get("SYSTEMROOT", r"C:\Windows"))
    env["PATH"] = f"{system / 'System32'};{system}"
    env["TEMP"] = env["TMP"] = str(work)
    if confined:
        env["APPDATA"] = env["LOCALAPPDATA"] = env["USERPROFILE"] = str(work)
        # Windows builds its standard folders from these. Some plugins, like OB-Xf, stop if one is missing
        # or closed to them, so each job gets empty ones of its own.
        env["SYSTEMDRIVE"] = str(work)
        for name in ("Documents", "ProgramData", r"AppData\Roaming", rf"AppData\Local\Packages\{sandbox.PROFILE}\AC"):
            (work / name).mkdir(parents=True, exist_ok=True)
    return env


@contextmanager
def work_folder() -> Iterator[Path]:
    """A private folder for one job: the only place a confined plugin can write."""
    root = app_home() / "work"
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, ignore_cleanup_errors=True) as folder:
        yield Path(folder)


def call(command: str, params: dict[str, Any], timeout: float = 30, *, work: Path | None = None,
         readable: list[Path] | None = None, confined: bool = True, stop: Path | None = None) -> dict[str, Any]:
    """Run one request. Confined plugins can read only these folders and write only to work."""
    if work is None:
        with work_folder() as folder:
            return _call(command, params, timeout, folder, readable or [], confined, stop)
    return _call(command, params, timeout, work, readable or [], confined, stop)


def _call(command: str, params: dict[str, Any], timeout: float, work: Path, readable: list[Path],
          confined: bool, stop: Path | None) -> dict[str, Any]:
    sandbox.check_stop()
    request = json.dumps({"protocol": PROTOCOL, "command": command, "params": params})
    path = engine_path()
    if confined:
        sandbox.grant(path)
        sandbox.grant(work, "M")
        for folder in readable:
            if not sandbox.readable_by_default(folder):
                sandbox.grant(folder)
    code, output = sandbox.run(path, request.encode(), work, worker_env(work, confined), timeout, confined, stop)
    if code is None:
        raise DawError("plugin_timeout", f"The plugin did not respond within {timeout:g} seconds.",
                       "It was stopped. Nothing was saved.", PLUGIN)
    try:
        response = json.loads(output)
    except ValueError:
        raise DawError("plugin_crashed", f"The plugin crashed (code 0x{code:08X}).",
                       "Your files are unchanged. Try another plugin or version.", PLUGIN) from None
    if response.get("protocol") != PROTOCOL:
        raise DawError("protocol_mismatch", "The engine and the command line are different versions.",
                       "Rebuild or reinstall both together.", BLOCKED)
    if not response["ok"]:
        error = response["error"]
        raise DawError(error["code"], error["message"], _HINTS.get(error["code"], ""), PLUGIN)
    return response["result"]
