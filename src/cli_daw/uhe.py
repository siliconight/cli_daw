"""Loads u-he presets (.h2p) without opening the synth's window.

A u-he synth saves its state as the text of a preset. The older ones put the length of
the text in front of it. The layout was checked against state each synth saved itself.
"""

from __future__ import annotations

import struct
from pathlib import Path

from . import obxf, surge, vcse
from .errors import DawError

MAX_BYTES = 8 * 1024 * 1024
# Synth: whether its state starts with a length.
SYNTHS = {"Podolski": True, "TripleCheese": True, "BazilleCM": True, "ZebraCM": True,
          "TyrellN6": False, "Zebralette3": False}


def patch_state(path: Path, plugin: str) -> bytes:
    """Read a sound file for whichever synth this is."""
    if plugin == surge.PLUGIN_NAME:
        return surge.patch_state(path)
    if plugin == obxf.PLUGIN_NAME:
        return obxf.patch_state(path)
    if plugin == vcse.PLUGIN_NAME:
        return vcse.patch_state(path)
    if plugin in SYNTHS:
        return preset_state(path, plugin)
    raise DawError("patch_invalid", f"{plugin} cannot load patch files.",
                   "Use --patch with Surge XT or OB-Xf (.fxp) or a u-he synth (.h2p) or VCSE (.vcse), or --state with other plugins.")


def preset_state(path: Path, synth: str) -> bytes:
    try:
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as e:
        raise DawError("patch_missing", f"{path} cannot be read.", "Check the file name.") from e
    start = data.find(b"*/") + 2 if data.startswith(b"/*") else 0  # skip the description
    text = data[start:].replace(b"\r\n", b"\n").strip(b"\0 \t\n")
    made_for = next((line[4:].strip() for line in text.split(b"\n", 20) if line.startswith(b"#AM=")), None)
    if path.suffix.lower() != ".h2p" or len(data) > MAX_BYTES or start == 1 or b"\0" in text or made_for is None:
        raise DawError("patch_invalid", f"{path.name} is not a valid u-he preset.", "Choose a .h2p file.")
    if made_for != synth.encode():
        name = made_for.decode("ascii", "replace")[:40]
        raise DawError("patch_invalid", f"{path.name} was made for {name}, not {synth}.",
                       f"Choose a preset that came with {synth}.")
    text += b"\n\0\0"
    return (struct.pack("<I", len(text)) if SYNTHS[synth] else b"") + text
