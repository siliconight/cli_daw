"""Reads OB-Xf patch files.

A .fxp file holds one program. The plugin's own state is the same program inside one more
element, so a patch can be loaded directly, without opening the plugin's window.
"""

from __future__ import annotations

import struct
from pathlib import Path
from xml.etree import ElementTree

from .errors import DawError

PLUGIN_NAME = "OB-Xf"
HEADER, MAX_BYTES, VOICES = 60, 1024 * 1024, 32


def is_patch(head: bytes) -> bool:
    return head[:4] == b"CcnK" and head[8:12] == b"FPCh" and head[16:20] == b"OBXf"


def program(path: Path) -> ElementTree.Element:
    try:
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as e:
        raise DawError("patch_missing", f"{path} cannot be read.", "Check the file name.") from e
    text = data[HEADER + 8:].rstrip(b"\0")
    try:
        if len(data) > MAX_BYTES or not is_patch(data) or data[HEADER:HEADER + 4] != b"VC2!" or b"<!" in text:
            raise ValueError
        found = ElementTree.fromstring(text)
        if found.tag != PLUGIN_NAME or not found.get("ob-xf_version"):
            raise ValueError
    except (ValueError, ElementTree.ParseError):
        raise DawError("patch_invalid", f"{path.name} is not a valid OB-Xf patch.", "Choose a .fxp file made by OB-Xf.") from None
    return found


def patch_state(path: Path) -> bytes:
    patch = program(path)
    state = ElementTree.Element(PLUGIN_NAME, {"ob-xf_version": patch.attrib["ob-xf_version"]})
    patch.tag = "program"
    state.append(patch)
    text = ElementTree.tostring(state, encoding="utf-8", xml_declaration=True)
    return b"VC2!" + struct.pack("<I", len(text)) + text + b"\0"


def notes_at_once(patch: ElementTree.Element) -> int:
    """How many notes sound together: a patch that stacks voices on each note has fewer left."""
    def voices(name: str) -> int:
        return 1 + round(float(patch.get(name, 0)) * (VOICES - 1))
    stacked = voices("UnisonVoices") if float(patch.get("Unison", 0)) >= 0.5 else 1
    return max(1, voices("Polyphony") // stacked)


def license(patch: ElementTree.Element) -> str | None:
    """Only patches their makers gave to the public domain are used."""
    return f"CC0, by {patch.get('author') or 'an unnamed maker'}" if (patch.get("license") or "").startswith("CC0") else None
