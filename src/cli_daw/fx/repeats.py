"""Echoes with a character: a slap, a tape, an oil can, and one that runs backwards.

Every repeat is made from the one before it, so each is darker, softer and a little more worn. Only the echoes are filtered, bent and driven.
The sound itself stays as it is, in the middle. The settings start from the owner's guides of 2026-12-24.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np

from . import shape

RATE = shape.RATE
# seconds between repeats; how many; dB from each to the next; the band that is left; drive; drift in cents and its speed in Hz; level under the sound in dB; how far to the sides
ECHOES: dict[str, dict[str, Any]] = {
    "slap": {"seconds": 0.11, "count": 2, "step": -13, "band": (220, 5500), "drive": 0.1, "cents": 0, "hz": 0.4, "level": -9, "side": 0},
    "tape": {"seconds": 0.32, "count": 5, "step": -5.5, "band": (220, 4800), "drive": 0.25, "cents": 4, "hz": 0.45, "level": -8, "side": 0.3},
    "oil": {"seconds": 0.17, "count": 6, "step": -5, "band": (280, 3400), "drive": 0.35, "cents": 11, "hz": 1.1, "level": -7, "side": 0.3, "second": (1.43, -4)},
    "reverse": {"seconds": 0.5, "count": 2, "step": -7, "band": (300, 5500), "drive": 0.1, "cents": 0, "hz": 0.4, "level": -5, "side": 0.12}}
_NAME = r"(?:echo(?:es|ing)?|delays?|repeats?)"
_WORDS = (("oil", rf"(?:oil[ -]?can|watery|submerged|underwater)[ -]+{_NAME}"), ("reverse", rf"(?:reversed?|backwards?)[ -]+{_NAME}"),
          ("tape", rf"tape[ -]+{_NAME}"), ("slap", rf"slap(?:[ -]?back)?(?:[ -]+{_NAME})|slapback"))


SAYS = {"slap": "a slapback", "tape": "a tape echo", "oil": "an oil can echo", "reverse": "a reverse echo"}


def find(text: str) -> tuple[str | None, str]:
    """The echo that a sentence names, and the sentence without it."""
    for name, words in _WORDS:
        changed, n = re.subn(rf"\b(?:(?:with|through|and) )?(?:(?:a|an|some|the) )?{words}\b", " ", text)
        if n:
            return name, changed
    return None, text


def lasts(name: str) -> float:
    """Seconds from the end of a sound until its last echo is over."""
    e = ECHOES[name]
    return e["seconds"] * e["count"] * (e["second"][0] if "second" in e else 1) + 0.15


def _bend(audio: np.ndarray, cents: float, hz: float, turn: float) -> np.ndarray:
    """Pitch that sways by so many cents: a delay that grows and shrinks."""
    if not cents:
        return audio
    deep = (2 ** (cents / 1200) - 1) * RATE / (2 * np.pi * hz)
    at = np.arange(len(audio)) - deep * (1 + np.sin(2 * np.pi * hz * np.arange(len(audio)) / RATE + turn))
    return np.stack([np.interp(at, np.arange(len(audio)), audio[:, c], left=0) for c in range(2)], 1)


def _backwards(audio: np.ndarray, piece: int) -> np.ndarray:
    """Stretches that overlap by half, each played from its end. An answer can only come after its stretch is over."""
    window, half = np.sin(np.pi * (np.arange(piece) + 0.5) / piece)[:, None] ** 2, piece // 2
    padded = np.vstack([np.zeros((half, 2)), audio, np.zeros((2 * piece, 2))])
    result = np.zeros((len(padded) + piece, 2))
    for at in range(0, len(padded) - piece + 1, half):
        result[at + half:at + half + piece] += padded[at:at + piece][::-1] * window
    return result


def echoed(audio: np.ndarray, name: str, level: float | None = None) -> np.ndarray:
    """A sound and its echoes."""
    e = ECHOES[name]
    gap, length = round(e["seconds"] * RATE), len(audio) + round(lasts(name) * RATE)
    if name == "reverse":
        length += gap
    wet, last = np.zeros((length, 2)), _backwards(audio, gap) if name == "reverse" else audio
    for i in range(e["count"]):
        last = shape.filtered(shape.filtered(last, "high", e["band"][0]), "low", e["band"][1])
        driven = shape.drive(last, e["drive"])
        driven *= np.sqrt((last**2).sum() / max(1e-12, (driven**2).sum()))  # thicker, but not louder
        last = _bend(driven, e["cents"], e["hz"], 1.7 * i)
        at, step = gap * (i + (name != "reverse")), 10 ** (e["step"] * i / 20)
        side = e["side"] * (-1) ** i
        for far, own, turn in ((1.0, 0.0, side), *([(*e["second"], -side)] if "second" in e else [])):
            place = round(at * far)
            part = shape.pan(last[:max(0, length - place)], turn) * step * 10 ** (own / 20)
            wet[place:place + len(part)] += part
    peak = [float(np.sqrt((x**2).sum())) for x in (audio, wet)]
    wet *= peak[0] / max(1e-9, peak[1]) * 10 ** ((e["level"] if level is None else level) / 20)
    wet[:len(audio)] += audio
    return wet
