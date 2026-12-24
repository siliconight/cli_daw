"""How much of the computer CLI DAW may take. By default it stays in the background: games, calls and videos come first.

Windows hands both limits on to every program that is started from here, so plugins are held to them as well.
"""

from __future__ import annotations

import ctypes
import json
import os
from ctypes import wintypes as w

from .errors import DawError
from .files import app_home, save_own_json

MODES = {"light": "At most half of the processor, and only what other programs leave over", "full": "The whole processor, for the fastest results"}
_BELOW_NORMAL, _NORMAL = 0x4000, 0x20

_k = ctypes.WinDLL("kernel32", use_last_error=True)
_k.GetCurrentProcess.restype = w.HANDLE
_k.GetProcessAffinityMask.argtypes = [w.HANDLE, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
_k.SetProcessAffinityMask.argtypes = [w.HANDLE, ctypes.c_size_t]
_k.SetPriorityClass.argtypes = [w.HANDLE, w.DWORD]
_k.GetPriorityClass.argtypes = [w.HANDLE]


def _masks() -> tuple[int, int]:
    mine, all_ = ctypes.c_size_t(), ctypes.c_size_t()
    _k.GetProcessAffinityMask(_k.GetCurrentProcess(), ctypes.byref(mine), ctypes.byref(all_))
    return mine.value, all_.value


_ALLOWED = _masks()[0]  # someone may have limited us before we started


def cores() -> int:
    """How many processors may be used now."""
    return _masks()[0].bit_count() or os.cpu_count() or 1


def _half(mask: int) -> int:
    """The upper half of these processors. Neighbors share a core, so the lower half stays free for others."""
    bits = [i for i in range(64) if mask >> i & 1]
    return sum(1 << i for i in bits[len(bits) // 2:]) if len(bits) > 2 else mask


def mode() -> str:
    asked = os.environ.get("CLI_DAW_POWER")
    if not asked:
        try:
            asked = json.loads((app_home() / "power.json").read_text(encoding="utf-8"))["mode"]
        except (OSError, ValueError, KeyError, TypeError):
            asked = "light"
    return asked if asked in MODES else "light"


def choose(name: str) -> None:
    if name not in MODES:
        raise DawError("invalid_input", f"'{name}' is not a choice.", "Choose light or full.")
    app_home().mkdir(parents=True, exist_ok=True)
    save_own_json(app_home() / "power.json", {"mode": name})


def apply(listening: bool = False) -> str:
    """Hold this process, and all that it starts from now on, to the user's choice. Sound that is heard live must never wait, so it keeps its priority."""
    chosen, me = mode(), _k.GetCurrentProcess()
    # Both can fail inside another program's limits. Then those hold, and the work goes on.
    _k.SetPriorityClass(me, _NORMAL if chosen == "full" or listening else _BELOW_NORMAL)
    if _ALLOWED:
        _k.SetProcessAffinityMask(me, _ALLOWED if chosen == "full" else _half(_ALLOWED))
    return chosen
