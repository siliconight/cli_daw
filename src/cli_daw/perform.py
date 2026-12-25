"""Turns written notes into a performance: accents, phrasing, touch and timing.

The written notes stay reproducible from the spec, so a performance can be redone at any time.
Every change is small, bounded and seeded. Downbeats of the kick are never moved.
"""

from __future__ import annotations

import math
from typing import Any

from . import players
from .compose import DRUMS, STEP, Note, Score, Section, chance

# part: usual velocity, how much accents matter, random range, delay in ms, timing range in ms
FAMILIES: dict[str, tuple[int, int, int, float, float]] = {
    "pad": (70, 14, 3, 0, 0), "texture": (62, 12, 4, 0, 6), "keys": (72, 34, 5, 0, 7), "lead": (82, 26, 4, 6, 6),
    "counter": (68, 16, 4, 8, 6), "bass": (88, 26, 4, 2, 5), "kick": (96, 28, 3, 0, 1.5), "snare": (88, 40, 4, 2, 2),
    "hat": (66, 44, 5, 0, 2.5), "perc": (66, 34, 6, 3, 5)}
FEELS = {"straight": {}, "free": {"lead": 14, "keys": 6, "counter": 10},
         "behind": {"snare": 11, "lead": 10, "keys": 5, "hat": 3, "bass": 5, "perc": 6}}


def play(score: Score, part: str, section: Section, ahead: float = 0) -> list[dict[str, Any]]:
    """Notes as ticks and velocities, ready for a pattern of the section's length."""
    written = score.parts[part][section.id]
    how, bpm = score.spec["performance"], score.spec["bpm"]
    size = section.bars * score.meter.steps * STEP
    if how["style"] == "rigid":
        return _finish([(round(n.step * STEP), round(n.length * STEP), n.pitch, 90) for n in written
                        if part != "snare" or n.step == int(n.step)], size)  # grace notes are part of the feel that this leaves out
    if score.spec.get("band", players.LAYERED) != players.LAYERED:
        return players.perform(score, part, section, size, ahead)
    base, accents, spread, delay, drift = FAMILIES[part]
    delay = FEELS[how["feel"]].get(part, delay)
    ms = 960 * bpm / 60_000  # ticks in a millisecond
    rng = chance(score.spec, "drums" if part in DRUMS else PARTS_SEED.get(part, "harmony"), "touch", part, section.id)
    human = how["humanize"] * 2
    result = []
    chords: dict[float, list[int]] = {}
    for n in written:
        chords.setdefault(n.step, []).append(n.pitch)
    waves = players.tide(score, section) if part in players.FOLLOW else []
    tied = players.slurs(written, section.character, score.meter.steps * 1.25) if part in ("lead", "counter") else set()
    for i, n in enumerate(written):
        weight = score.meter.weight(int(n.step))
        velocity = base + accents * (n.accent - 0.5) + 10 * (weight - 0.6) + 12 * (section.energy - 0.6)
        if part in ("lead", "counter", "keys", "bass"):
            # Each four-bar phrase swells toward its middle, like a breath.
            phase = n.step / score.meter.steps % 4 / 4
            velocity += (3 if waves else 7) * math.sin(math.pi * min(1, phase * 1.15))
        if waves:  # who accompanies the melody grows and falls with it
            velocity += 40 * players.FOLLOW[part] * waves[max(0, min(len(waves) - 1, int(n.step / score.meter.steps)))]
        if part in ("lead", "keys") and i and written[i - 1].pitch < n.pitch:
            velocity += 3
        if part == "hat" and i and written[i - 1].step == n.step - 1:
            velocity -= 6
        if part in ("keys", "pad"):
            velocity += 50 * players.voicing(n.pitch, chords[n.step])
        velocity += rng.uniform(-spread, spread) * human
        at, length = n.step * STEP, n.length * STEP
        step = int(n.step) % score.meter.steps
        if step % 2 and part not in ("pad", "texture"):
            at += how["swing"] * STEP  # the second sixteenth of each pair arrives late
        shift = rng.uniform(-drift, drift) * human + delay
        if step == 0 and part in ("kick", "bass", "hat"):
            shift = min(shift, 2) if part != "kick" else 0
        at += shift * ms
        length *= _touch(part, score, n, written, i) * (1 + 0.14 * human * rng.uniform(-1, 0.3) if part in ("bass", "keys") else 1)
        result.append((round(at), round(length), n.pitch, round(velocity), n.step in tied))
    if part == "pad":
        result = _spread_chords(result, 9 * ms * human, rng)
    if part == "keys":
        result = _spread_chords(result, 6 * ms * human, rng)
    return _finish(result, size)


PARTS_SEED = {"lead": "melody", "counter": "melody", "bass": "bass", "keys": "keys", "texture": "texture"}


def _touch(part: str, score: Score, note: Note, written: list[Note], i: int) -> float:
    """How long a note is held, compared with how it is written."""
    if part == "bass":
        if score.base["bass"] == "pulse":
            return 0.9 if note.accent > 0.6 else 0.72
        return 0.94 if note.length >= 4 else 0.8
    if part in ("lead", "counter"):
        return 0.93  # slurs are played by song.track_events, as each instrument can
    if part == "keys":
        return 1.0 if note.accent > 0.6 else 0.85
    return 0.99 if part == "pad" else 1.0


def _spread_chords(notes: list[tuple[int, int, int, int]], amount: float, rng: Any) -> list[tuple[int, int, int, int]]:
    """Notes of a chord start a few milliseconds apart, lowest first."""
    result, at, count = [], None, 0
    for tick, length, pitch, velocity, *_ in notes:
        count = count + 1 if tick == at else 0
        at = tick
        late = round(count * amount * rng.uniform(0.7, 1.3))
        result.append((tick + late, max(1, length - late), pitch, velocity))
    return result


def _finish(notes: list[tuple[Any, ...]], size: int) -> list[dict[str, Any]]:
    """Keep every note inside its section, in order, and never let a pitch start twice at once. A fifth value says that a note is slurred."""
    result: list[dict[str, Any]] = []
    sounding: dict[int, dict[str, Any]] = {}
    for tick, length, pitch, velocity, *slurred in sorted(notes):
        tick = max(0, min(size - 1, tick))
        before = sounding.get(pitch)
        if before and tick <= before["tick"]:
            continue
        if before:  # end the same key before pressing it again
            before["duration"] = max(1, min(before["duration"], tick - before["tick"] - 1))
        note = {"tick": tick, "duration": max(1, min(length, size - tick)), "pitch": pitch,
                "velocity": max(1, min(127, velocity)), **({"slur": True} if slurred and slurred[0] else {})}
        result.append(note)
        sounding[pitch] = note
    return result


def vibrato(notes: list[dict[str, Any]], size: int, depth: float = 0.45, bearing: dict[int, float] | None = None) -> list[dict[str, Any]]:
    """Mod wheel that fades in on long notes, for sounds whose wheel was proven to add vibrato or to open the tone.

    The notes in `bearing` carry the message. They begin plain and then quiver, wider and wider but never evenly, up to their end.
    Beside them, other long notes keep to a little more than half.
    """
    points = [{"tick": 0, "number": 1, "value": 0.0}]
    for n in notes:
        if n["duration"] < 5 * STEP:
            continue
        end = min(size - 1, n["tick"] + n["duration"])
        begin = n["tick"] + n["duration"] // 3
        weight = (bearing or {}).get(n["tick"])
        most, steps = depth * (0.6 if bearing and weight is None else 1), 9 if weight is None else 18
        for i in range(steps):
            uneven = 1 if weight is None else (0.55 + 0.45 * weight) * (1 - 0.22 * (0.5 + 0.5 * math.sin(2.1 * i)) * (1 - i / steps))
            points.append({"tick": begin + (end - begin) * i // steps, "number": 1, "value": round(most * uneven * i / (steps - 1), 3)})
        points.append({"tick": end, "number": 1, "value": 0.0})
    points.sort(key=lambda p: p["tick"])
    return points
