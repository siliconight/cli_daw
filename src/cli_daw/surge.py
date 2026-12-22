"""Reads Surge XT patch files.

Surge's plugin state is the same data its .fxp files wrap in a 60-byte header, so a
patch can be loaded directly, without opening the plugin's window.
"""

from __future__ import annotations

from pathlib import Path

from .errors import DawError

HEADER = 60
MAX_BYTES = 32 * 1024 * 1024
PLUGIN_NAME = "Surge XT"


def patch_state(path: Path) -> bytes:
    try:
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as e:
        raise DawError("patch_missing", f"{path} cannot be read.", "Check the file name.") from e
    size = int.from_bytes(data[56:60], "big")
    if (len(data) > MAX_BYTES or data[:4] != b"CcnK" or data[8:12] != b"FPCh"
            or data[16:20] != b"cjs3" or data[60:64] != b"sub3" or size != len(data) - HEADER):
        raise DawError("patch_invalid", f"{path.name} is not a valid Surge XT patch.",
                       "Choose a .fxp file made by Surge XT.")
    return data[HEADER:]
