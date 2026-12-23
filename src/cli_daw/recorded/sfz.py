"""Reads what an SFZ instrument contains: the keys it answers to, and how deeply it was recorded."""

from __future__ import annotations

import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any

NOTES = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
LEVELS = ("global", "master", "group", "region")
Region = dict[str, str]


def key(text: str) -> int:
    if re.fullmatch(r"-?\d+", text):
        return int(text)
    found = re.fullmatch(r"([a-gA-G])([#b]?)(-?\d)", text)
    return NOTES[found[1].lower()] + {"#": 1, "b": -1, "": 0}[found[2]] + 12 * (int(found[3]) + 1) if found else -1


def _flat(path: Path, base: Path, names: dict[str, str], depth: int = 0) -> str:
    """The text with its included files and named values filled in. Paths are relative to the main file."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    out = []
    for line in re.sub(r"//.*", "", re.sub(r"(?s)/\*.*?\*/", "", text)).split("\n"):
        if found := re.match(r"\s*#define\s+(\$\w+)\s+(\S+)", line):
            names[found[1]] = found[2]
            continue
        for name in sorted(names, key=len, reverse=True) if "$" in line else ():
            line = line.replace(name, names[name])
        if (found := re.search(r'#include\s+"([^"]+)"', line)) and depth < 10:
            out += [line[:found.start()], _flat(base / found[1].replace("\\", "/"), base, names, depth + 1), line[found.end():]]
        else:
            out.append(line)
    return "\n".join(out)


def regions(path: Path) -> list[Region]:
    """Every region with the settings it inherits."""
    set_at: dict[str, Region] = {}
    found: list[Region] = []
    for header, body in re.findall(r"<(\w+)>([^<]*)", _flat(path, path.parent, {})):
        settings = {k: v.strip() for k, v in re.findall(r"(?:^|\s)(\w+)=(.*?)(?=\s+\w+=|\s*\n|\s*$)", body)}
        if both := settings.pop("key", None):
            settings = {"lokey": both, "hikey": both, "pitch_keycenter": both, **settings}
        if header not in LEVELS:
            continue
        set_at = {k: v for k, v in set_at.items() if LEVELS.index(k) < LEVELS.index(header)}
        set_at[header] = settings
        if header == "region":
            merged = {k: v for level in LEVELS for k, v in set_at.get(level, {}).items()}
            if "sample" in merged:
                found.append(merged)
    return found


def _range(r: Region, low: str, high: str) -> tuple[int, int]:
    return max(0, key(r.get(low, "0"))), min(127, key(r.get(high, "127")))


def played(path: Path) -> list[Region]:
    """Regions that a struck key starts: no releases, pedal noises or generated waves."""
    return [r for r in regions(path) if r.get("trigger", "attack") in ("attack", "first") and not r["sample"].startswith("*")]


def keys(path: Path) -> list[int]:
    """Every MIDI key the instrument answers to."""
    return sorted({k for r in played(path) for low, high in [_range(r, "lokey", "hikey")] for k in range(low, high + 1)})


@lru_cache(maxsize=512)
def _depth(path: Path, changed: int) -> dict[str, Any]:
    at: dict[int, list[Region]] = defaultdict(list)
    for r in played(path):
        low, high = _range(r, "lokey", "hikey")
        for k in range(low, high + 1):
            at[k].append(r)
    if not at:
        return {"layers": 0, "takes": 0, "apart": 0.0}
    layers, takes = [], []
    for found in at.values():
        loud = {_range(r, "lovel", "hivel") for r in found}
        layers.append(len(loud))
        takes.append(len({r["sample"] for r in found}) / len(loud))
    roots = {r.get("pitch_keycenter", "60") for rs in at.values() for r in rs}
    middle = lambda xs: sorted(xs)[len(xs) // 2]  # noqa: E731
    return {"layers": middle(layers), "takes": round(middle(takes), 1), "apart": round(len(at) / max(1, len(roots)), 1)}


def depth(path: Path) -> dict[str, Any]:
    """`layers` of loudness on a key, `takes` of each, and how many keys `apart` the recorded notes are."""
    return _depth(path, path.stat().st_mtime_ns)
