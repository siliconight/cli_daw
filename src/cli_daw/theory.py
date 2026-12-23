"""Scales, chords and voice leading. Pitches are MIDI numbers, and 60 is C4."""

from __future__ import annotations

import itertools
import re
from dataclasses import dataclass

from .errors import DawError

LETTERS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
SHARPS = ("C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B")
FLATS = ("C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B")
SCALES = {"major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10), "dorian": (0, 2, 3, 5, 7, 9, 10),
          "phrygian": (0, 1, 3, 5, 7, 8, 10), "lydian": (0, 2, 4, 6, 7, 9, 11), "mixolydian": (0, 2, 4, 5, 7, 9, 10)}
# Intervals above the root, most characteristic first after the root.
QUALITIES = {"": (0, 4, 7), "m": (0, 3, 7), "5": (0, 7), "dim": (0, 3, 6), "sus2": (0, 2, 7), "sus4": (0, 5, 7),
             "6": (0, 4, 9, 7), "m6": (0, 3, 9, 7), "69": (0, 4, 9, 14, 7), "add9": (0, 4, 14, 7), "madd9": (0, 3, 14, 7),
             "7": (0, 4, 10, 7), "maj7": (0, 4, 11, 7), "m7": (0, 3, 10, 7), "m7b5": (0, 3, 10, 6),
             "7sus4": (0, 5, 10, 7), "9sus4": (0, 5, 10, 14, 7), "9": (0, 4, 10, 14, 7), "maj9": (0, 4, 11, 14, 7),
             "m9": (0, 3, 10, 14, 7), "m11": (0, 3, 10, 17, 14), "7b9": (0, 4, 10, 13, 7), "maj7#11": (0, 4, 11, 18, 7)}


def pitch_class(name: str) -> int:
    found = re.fullmatch(r"([A-G])([#b]?)", name)
    if not found:
        raise DawError("invalid_music", f"'{name}' is not a note name.", "Write it like C, F# or Bb.")
    return (LETTERS[found[1]] + {"#": 1, "b": -1, "": 0}[found[2]]) % 12


@dataclass(frozen=True)
class Key:
    tonic: int
    mode: str
    name: str

    @property
    def scale(self) -> tuple[int, ...]:
        return tuple((self.tonic + s) % 12 for s in SCALES[self.mode])

    @property
    def dark(self) -> bool:
        return SCALES[self.mode][2] == 3


def parse_key(text: str) -> Key:
    tonic, _, mode = text.strip().partition(" ")
    tonic, mode = tonic[:1].upper() + tonic[1:], mode.strip().lower() or "major"
    if mode not in SCALES:
        raise DawError("invalid_music", f"'{text}' is not a key.", f"Use a note and one of: {', '.join(SCALES)}.")
    return Key(pitch_class(tonic), mode, f"{tonic} {mode}")


@dataclass(frozen=True)
class Chord:
    root: int
    quality: str
    name: str
    bass: int | None = None  # when the bass plays another note than the root

    @property
    def low(self) -> int:
        return self.root if self.bass is None else self.bass

    @property
    def tones(self) -> tuple[int, ...]:
        return tuple(dict.fromkeys((self.root + i) % 12 for i in QUALITIES[self.quality]))


def parse_chord(text: str) -> Chord:
    found = re.fullmatch(r"([A-G][#b]?)([^/]*)(?:/([A-G][#b]?))?", text.strip())
    if not found or found[2] not in QUALITIES:
        raise DawError("invalid_music", f"'{text}' is not a chord this version knows.",
                       "Write a note and one of: " + ", ".join(q for q in QUALITIES if q) + ".")
    return Chord(pitch_class(found[1]), found[2], text.strip(), pitch_class(found[3]) if found[3] else None)


def chord_at(key: Key, steps: int, quality: str, bass: int | None = None) -> Chord:
    """A chord some steps above the key note, over the note `bass` steps above it."""
    root = (key.tonic + steps) % 12
    if bass is not None and bass != steps:
        low = chord_at(key, bass, "")
        return Chord(root, quality, f"{chord_at(key, steps, quality).name}/{low.name}", low.root)
    flat = "b" in key.name.split()[0] or key.name.split()[0] in ("F", "C", "D", "G") and key.dark
    return Chord(root, quality, (FLATS if flat or steps in (1, 3, 8, 10) else SHARPS)[root] + quality)


def chord_scale(chord: Chord, key: Key) -> tuple[int, ...]:
    """The key's scale, with notes bent to agree with a borrowed chord."""
    scale = list(key.scale)
    for tone in chord.tones:
        if tone not in scale:
            near = min(scale, key=lambda s: (min((s - tone) % 12, (tone - s) % 12), s in chord.tones))
            if near not in chord.tones:
                scale[scale.index(near)] = tone
            else:
                scale.append(tone)
    return tuple(sorted(set(scale)))


def voicing(chord: Chord, before: list[int] | None, low: int, high: int, voices: int, root_in_bass: bool = True) -> list[int]:
    """Notes for a chord that move as little as possible from the chord before.

    With a bass playing the root, the root is the first note to leave out. Close intervals stay
    out of the low register, where they sound muddy.
    """
    tones = list(chord.tones)
    if root_in_bass and len(tones) > voices:
        tones = tones[1:]
    tones = tones[:voices]
    best: tuple[float, list[int]] | None = None
    places = [[p for p in range(low, high + 1) if p % 12 == t] for t in tones]
    for combo in itertools.product(*places):
        notes = sorted(combo)
        gaps = [b - a for a, b in zip(notes, notes[1:])]
        if any(g < 3 and a < 57 or g < 2 for a, g in zip(notes, gaps)) or max(gaps, default=0) > 12:
            continue
        cost = 0.12 * abs(sum(notes) / len(notes) - (low + high) / 2) + 0.05 * (notes[-1] - notes[0])
        cost += 1.5 * sum(g == 1 for g in gaps)
        if before:
            # Total movement both ways, so that voices neither jump nor pile up.
            cost += sum(min(abs(n - o) for o in before) for n in notes)
            cost += 2 * sum(max(0, min(abs(n - o) for o in before) - 5) for n in notes)  # no voice leaps
            cost += 0.6 * sum(min(abs(n - o) for n in notes) for o in before)
            cost += 0.7 * max(0, abs(notes[-1] - before[-1]) - 2)
        if best is None or cost < best[0]:
            best = cost, notes
    if best is None:
        raise DawError("invalid_music", f"{chord.name} does not fit between the notes {low} and {high}.")
    return best[1]


def nearest(pitch: float, classes: tuple[int, ...], low: int = 0, high: int = 127) -> int:
    """The closest pitch belonging to these pitch classes."""
    return min((p for p in range(low, high + 1) if p % 12 in classes), key=lambda p: (abs(p - pitch), p))


def step_from(pitch: int, steps: int, classes: tuple[int, ...]) -> int:
    """Move up or down a scale by a number of steps."""
    direction = 1 if steps > 0 else -1
    for _ in range(abs(steps)):
        pitch += direction
        while pitch % 12 not in classes:
            pitch += direction
    return pitch
