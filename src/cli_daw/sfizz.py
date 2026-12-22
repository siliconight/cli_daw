"""Builds sfizz settings that load an SFZ instrument without opening the plugin's window.

The layout follows version 5 of SfizzVstState in sfizz-ui 1.2.3.
"""

from __future__ import annotations

import struct
from pathlib import Path

from .errors import DawError

PLUGIN_NAME = "sfizz"


def _text(value: str) -> bytes:
    data = value.encode() + b"\0"
    return struct.pack("<i", len(data)) + data


def sfz_state(path: Path) -> bytes:
    if path.suffix.lower() != ".sfz" or not path.is_file():
        raise DawError("sfz_invalid", f"{path} is not an SFZ file that can be read.", "Check the file name.")
    volume, voices, oversampling, preload = 0.0, 64, 0, 8192
    root_key, tuning, stretch = 60, 440.0, 0.0
    qualities = (2, 1, 10, 3)  # samples and oscillators: live, then offline
    return b"".join([
        struct.pack("<Q", 5), _text(path.resolve().as_posix()),
        struct.pack("<fiii", volume, voices, oversampling, preload),
        _text(""), struct.pack("<iff", root_key, tuning, stretch),
        struct.pack("<iiii", *qualities),
        struct.pack("<h", 0),        # sustain does not cancel release
        struct.pack("<iI", -1, 0),   # no key switch, no controller values
    ])


def sound_folder(folder: Path) -> Path:
    """Refuse folders so broad that sharing them would expose unrelated files."""
    folder = folder.resolve()
    if not folder.is_dir():
        raise DawError("sfz_invalid", f"{folder} is not a folder.", "Check the folder name.")
    home = Path.home().resolve()
    personal = [home / name for name in ("Documents", "Desktop", "Downloads", "Music", "OneDrive")]
    if folder == Path(folder.anchor) or home.is_relative_to(folder) or folder in personal:
        raise DawError("folder_too_broad", f"{folder} is too broad to share with a plugin.",
                       "Move the instrument and its samples into a folder of their own.")
    return folder
