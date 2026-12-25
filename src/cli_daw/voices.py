"""Harmony as four melodies that happen at once.

A chord says which notes sound together. This says how each voice walks from chord to chord: it keeps what is
shared, steps where it can, lets a leading note rise and a seventh fall, and does not run in parallel with
the others. The whole song is searched at once, because an easy move now can trap the next chord.

Then some of the steps are delayed or filled in. A held note rubs against the new chord and gives way by
step, or a passing note joins two others. Each has a place it comes from and a place it goes to.
"""

from __future__ import annotations

import itertools
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from .errors import DawError
from .theory import QUALITIES, Chord, chord_scale

if TYPE_CHECKING:
    from .compose import Note, Score, Section

COUNT = 4
CLOSE = ((48, 62), (51, 66), (55, 70), (59, 75))  # one hand, or one pad
OPEN = ((45, 58), (51, 65), (56, 71), (62, 80))  # cellos, violas and two groups of violins
KEPT, BEAM = 48, 14  # voicings tried for each chord, and paths kept alive
DOMINANT = ("7", "7b9", "9", "7sus4", "9sus4")


def _dominant(chord: Chord, following: Chord | None) -> bool:
    """A major chord that falls a fifth is felt as a pull, whatever it is called."""
    major = 4 in QUALITIES[chord.quality]
    return major and (chord.quality in DOMINANT or following is not None and (following.root - chord.root) % 12 == 5)


@lru_cache(maxsize=4096)
def _options(chord: Chord, ranges: tuple[tuple[int, int], ...], pulls: bool) -> tuple[tuple[float, tuple[int, ...]], ...]:
    """The best ways to spread a chord over the voices, each with its own cost."""
    steps = QUALITIES[chord.quality]
    tones = [(chord.root + s) % 12 for s in steps]
    fifth = (chord.root + 7) % 12 if 7 in steps else None
    third = (chord.root + (4 if 4 in steps else 3)) % 12 if {3, 4} & set(steps) else None
    needed = [t for t in tones if t != fifth]
    if len(needed) > len(ranges) or len(tones) > len(ranges) and chord.low == chord.root:
        needed = [t for t in needed if t != chord.root]  # the bass has it
    needed = needed[:len(ranges)]
    sharp = {(chord.root + s) % 12 for s in steps if s not in (0, 3, 4, 7)}  # sevenths and colors are never doubled
    found = []
    for notes in itertools.product(*([p for p in range(low, high + 1) if p % 12 in tones] for low, high in ranges)):
        gaps = [b - a for a, b in zip(notes, notes[1:])]
        if min(gaps) < 1 or max(gaps) > 12 or any(g < 3 and a < 57 for a, g in zip(notes, gaps)):
            continue
        classes = [n % 12 for n in notes]
        if any(t not in classes for t in needed):
            continue
        cost = 1.5 * sum(g == 1 for g in gaps) + 0.03 * (max(gaps) - min(gaps))
        for tone in set(classes):
            twice = classes.count(tone) - 1
            cost += twice * (6 if tone in sharp or pulls and tone == third else 1.2 if tone == third else 0.5 if tone == fifth else 0.3)
        cost += 0.8 * (fifth is not None and fifth not in classes and len(tones) < 5)
        cost += sum(0.06 * abs(n - (low + high) / 2) for n, (low, high) in zip(notes, ranges))
        found.append((cost, notes))
    return tuple(sorted(found)[:KEPT * 3])


def _parallel(a: tuple[int, ...], b: tuple[int, ...]) -> int:
    """Pairs of voices that move together in fifths or octaves, and so melt into one."""
    return sum(1 for i in range(len(a)) for j in range(i + 1, len(a))
               if a[i] != b[i] and (a[j] - a[i]) % 12 in (0, 7) and b[j] - b[i] == a[j] - a[i])


def _step(a: tuple[int, ...], b: tuple[int, ...], old: Chord, new: Chord, pulls: bool) -> float:
    cost, steps = 0.0, QUALITIES[old.quality]
    bass = (new.low - old.low + 6) % 12 - 6
    for i, (x, y) in enumerate(zip(a, b)):
        move, role = y - x, (x - old.root) % 12
        far = abs(move)
        cost += 0.5 * far + 2.0 * max(0, far - (5 if i == len(a) - 1 else 4))
        if pulls and role == 4 and move != 1 and new.root != old.root:
            cost += 1.0 if not far or move == -1 else 3.0  # a leading note wants up, or slides down in a chain
        if role in (10, 11) and role in steps and move > 0 or role == 9 and old.quality == "dim7" and move > 0:
            cost += 2.0  # a seventh wants down
        if bass and move and bass * move > 0 and (x - old.low) % 12 in (0, 7) and (y - new.low) % 12 == (x - old.low) % 12:
            cost += 4.0 if i == len(a) - 1 else 2.0
        # The voices have crossed into each other's places: the ear can no longer follow either.
        cost += 1.5 * (i > 0 and y < a[i - 1]) + 1.5 * (i + 1 < len(a) and y > a[i + 1])
    cost += 6.0 * _parallel(a, b)
    moves = [y - x for x, y in zip(a, b)]
    return cost + 2.0 * (all(m > 0 for m in moves) or all(m < 0 for m in moves))


def lead(chords: list[Chord], heights: list[float] | None = None, ranges: tuple[tuple[int, int], ...] = CLOSE) -> list[list[int]]:
    """Notes for each chord, lowest voice first. `heights` (0 to 1) say how high the top voice wants to be."""
    paths: list[tuple[float, tuple[tuple[int, ...], ...]]] = [(0.0, ())]
    low, high = ranges[-1]
    for i, chord in enumerate(chords):
        following = next((c for c in chords[i + 1:] if c != chord), None)
        pulls = _dominant(chord, following)
        options = _options(chord, ranges, pulls)
        if not options:
            raise DawError("invalid_music", f"{chord.name} does not fit the voices.")
        goal = low + (high - low) * (heights[i] if heights else 0.45)
        options = sorted((c + 0.22 * abs(notes[-1] - goal), notes) for c, notes in options)[:KEPT]
        if not i:
            paths = [(c, (notes,)) for c, notes in options[:BEAM]]
            continue
        old = chords[i - 1]
        before = _dominant(old, chord if chord != old else following)
        reached: dict[tuple[int, ...], tuple[float, tuple[tuple[int, ...], ...]]] = {}
        for spent, path in paths:
            for c, notes in options:
                total = spent + c + (_step(path[-1], notes, old, chord, before) if notes != path[-1] else 0)
                if notes not in reached or total < reached[notes][0]:
                    reached[notes] = (total, (*path, notes))
        paths = sorted(reached.values())[:BEAM]
    return [list(notes) for notes in paths[0][1]]


# ---------------------------------------------------------------- the walk between the chords

def _clashes(pitch: int, begin: float, end: float, tune: list[Note]) -> bool:
    return any(n.step < end and n.step + n.length > begin and (n.pitch - pitch) % 12 in (1, 11) for n in tune)


def walk(score: Score, section: Section, rng: Any) -> list[Note]:
    """The four voices of a section as notes, each marked with its voice.

    `score.history` is not touched: these are strokes inside the harmony, and the plan counts them.
    """
    from .compose import Note
    steps, half = score.meter.steps, score.meter.groups[len(score.meter.groups) // 2] or score.meter.steps // 2
    last_beat = steps - score.meter.groups[-1]
    tune = score.parts.get("lead", {}).get(section.id, []) + score.parts.get("counter", {}).get(section.id, [])
    still = section.start + section.bars
    if score.turn and score.turn.section == section.id:
        still = score.turn.hold  # the held bars stay a hum
    calm = 0.5 if score.spec.get("purpose") == "background" else 1.0
    plain = "keys" in section.enters and score.base["keys"] in ("hands", "guitar")  # two hands already play the new chord
    spans = [(bar * steps, (bar + length) * steps, chord, notes) for (bar, length, chord), notes in zip(section.chords, section.voicings)]
    late: dict[tuple[int, int], int] = {}  # chord and voice: steps it arrives late
    early: dict[tuple[int, int], list[tuple[int, int]]] = {}  # chord and voice: a last note on the way to the next
    marks, rested = [], True
    for i in range(1, len(spans)):
        begin, end, chord, notes = spans[i]
        before_begin, _, old, before = spans[i - 1]
        if begin // steps >= still:
            break
        home = begin // steps % 4 in (0, 3)  # where a phrase arrives
        held = [v for v in range(COUNT) if before[v] - notes[v] in (1, 2) and before[v] % 12 not in chord.tones
                and before[v] % 12 in chord_scale(chord, score.key)
                and not any(n % 12 == notes[v] % 12 for w, n in enumerate(notes) if w != v and n % 12 != chord.root)
                and all(w == v or before[v] != n for w, n in enumerate(notes))
                and not _clashes(before[v], begin, begin + half, tune)]
        if held and rested and not plain and end - begin >= steps and rng.random() < calm * (0.75 if home else 0.35):
            voice = max(held, key=lambda v: (before[v] - chord.low) % 12 in (5, 2, 9, 8))  # the fourth, the ninth and the sixth lean best
            late[i, voice] = half
            marks.append({"section": section.id, "bar": section.start + begin // steps + 1, "voice": voice, "change": "held over"})
            rested = False
            continue
        rested = True
        apart = [v for v in range(COUNT) if abs(notes[v] - before[v]) in (3, 4) and before_begin + late.get((i - 1, v), 0) + last_beat < begin]
        if apart and rng.random() < calm * 0.6:
            voice = rng.choice(apart)
            way = 1 if notes[voice] > before[voice] else -1
            scale = chord_scale(old, score.key)
            between = [p for p in range(before[voice] + way, notes[voice], way) if p % 12 in scale]
            others = [n for w, n in enumerate(before) if w != voice]
            if between and between[0] not in others and not _clashes(between[0], begin - last_beat, begin, tune):
                early[i - 1, voice] = [(begin - last_beat, between[0])]
                marks.append({"section": section.id, "bar": section.start + (begin - 1) // steps + 1, "voice": voice, "change": "passing"})
    if section.energy >= 0.5:  # a chord that stays long gets one voice that leaves by step and comes back
        for i, (begin, end, chord, notes) in enumerate(spans):
            if end - begin < 2 * steps or begin // steps >= still or rng.random() > calm * 0.5:
                continue
            for voice in rng.sample((1, 2), 2):
                scale, at = chord_scale(chord, score.key), begin + (end - begin) // 2
                up = next(p for p in range(notes[voice] + 1, notes[voice] + 13) if p % 12 in scale)
                if up - notes[voice] <= 2 and up not in notes and not _clashes(up, at, at + half, tune) and (i, voice) not in early and at + half < end:
                    early[i, voice] = [(at, up), (at + half, notes[voice])]
                    marks.append({"section": section.id, "bar": section.start + at // steps + 1, "voice": voice, "change": "neighbor"})
                    break
    made: list[Note] = []
    for voice in range(COUNT):
        now: Note | None = None
        for i, (begin, end, _, notes) in enumerate(spans):
            accent = 0.7 if voice == COUNT - 1 else 0.45
            shift = late.get((i, voice), 0)
            if shift and now:
                now.length += shift  # the old note leans into the new chord
                now.accent = max(now.accent, 0.6)
                begin += shift
            # Shared notes keep sounding, for up to four bars.
            if now and not shift and now.pitch == notes[voice] and now.step + now.length == begin and end - now.step <= 4 * steps:
                now.length = end - now.step
            else:
                now = Note(begin, end - begin, notes[voice], accent, voice)
                made.append(now)
            for at, pitch in early.get((i, voice), ()):
                now.length = at - now.step
                now = Note(at, end - at, pitch, accent, voice)
                made.append(now)
    score.strokes += marks
    return sorted(made, key=lambda n: (n.step, n.pitch))


def faults(chords: list[Chord], voicings: list[list[int]]) -> list[str]:
    """What a strict teacher would mark: voices that cross, leap or run in parallel."""
    found = []
    for old, new, a, b in zip(chords, chords[1:], voicings, voicings[1:]):
        if _parallel(tuple(a), tuple(b)):
            found.append(f"parallel from {old.name} to {new.name}")
        if any(abs(x - y) > 7 for x, y in zip(a, b)):
            found.append(f"a leap from {old.name} to {new.name}")
        if any(y <= x for x, y in zip(b, b[1:])):
            found.append(f"crossed voices in {new.name}")
    return found
