"""Runs the native engine in a separate process, one request at a time."""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .errors import BLOCKED, PLUGIN, DawError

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


def worker_env() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() in _ENV_KEEP}
    system = Path(env.get("SYSTEMROOT", r"C:\Windows"))
    env["PATH"] = f"{system / 'System32'};{system}"
    return env


def call(command: str, params: dict[str, Any], timeout: float = 30) -> dict[str, Any]:
    request = json.dumps({"protocol": PROTOCOL, "command": command, "params": params})
    path = engine_path()
    with tempfile.TemporaryFile() as log:
        try:
            done = subprocess.run(
                [str(path)], input=request.encode(), stdout=subprocess.PIPE, stderr=log,
                timeout=timeout, env=worker_env(), cwd=path.parent,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except subprocess.TimeoutExpired:
            raise DawError("plugin_timeout", f"The plugin did not respond within {timeout:g} seconds.",
                           "It was stopped. Nothing was saved.", PLUGIN) from None
    try:
        response = json.loads(done.stdout)
    except ValueError:
        raise DawError("plugin_crashed",
                       f"The plugin crashed (code 0x{done.returncode & 0xFFFFFFFF:08X}).",
                       "Your files are unchanged. Try another plugin or version.", PLUGIN) from None
    if response.get("protocol") != PROTOCOL:
        raise DawError("protocol_mismatch", "The engine and the command line are different versions.",
                       "Rebuild or reinstall both together.", BLOCKED)
    if not response["ok"]:
        error = response["error"]
        raise DawError(error["code"], error["message"], _HINTS.get(error["code"], ""), PLUGIN)
    return response["result"]
