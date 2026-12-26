"""Driving, trapped electronic music, for neon cities and machines that hunt: the rhythm moves while the harmony stays where it is.

One kick, one low note that repeats, one chord that never leaves, and a short figure of two or three pitches whose echoes complete the
rhythm. No cymbals and no snare. The song grows because one thing changes at a time: how open the filter is, whether the kick is there,
how far the echo reaches, how high the figure sits. It never grows by adding notes to the harmony.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Any

from . import edit, production
from .theory import parse_key
from .timeline import Timeline

if TYPE_CHECKING:
    import random

    from .compose import Note, Score, Section
    from .project import Project
    from .song import Song

ACCENTS = (0, 6, 12)  # 3 + 3 + 2 eighths, over a kick that stays even
# Where the kick falls in a bar of sixteenths, with how firmly, and the tempos that each way of driving suits.
KICKS: dict[str, tuple[tuple[tuple[int, float], ...], tuple[int, int]]] = {
    "relentless": (((0, 1.0), (4, 0.8), (8, 0.9), (12, 0.8)), (104, 240)),
    "stalking": (((0, 1.0), (6, 0.8), (8, 0.92)), (0, 118)),
    "broken": (((0, 1.0), (3, 0.5), (6, 0.72), (12, 0.88)), (90, 126)),
}
SLIDE = 0.5  # steps that a note is held into the next one, so that the pitch bends there. A longer overlap is for two notes that rub
SWELL = "Open Swell Bass"  # it breathes in, so its notes need nearly all of their time. For slower, connected songs
SQUELCH = "Squelch Pulse Bass"  # a wink at an old silver bass machine. For songs that drive
DRIVING = 112  # beats per minute, from where the bass pushes
SUB = "Pure Sub"  # under a driving bass: a wide sub would lose its weight on one speaker
OCTAVE_DOWN = 36  # MIDI. From this root on, the sub has room for one more octave below; under it, speakers would only shake
FRICTION = "Friction Saws"  # polyphonic: its notes last into each other and rub
THREAT = "Threat Pluck"  # it holds two pitches, so it may only stand on the key note
FILTER = 797433693  # the second control of an Airwindows effect: here the frequency of BiquadTriple
# Hz, where each part is closed: in the quietest section, and in the fullest.
OPENS = {"lead": (1800, 9000), "keys": (900, 4000), "pad": (1400, 6000)}
THROW = 5.0  # dB, how much further the echo reaches before a change
DUCKS = {"bass": (4.5, 0.55), "pad": (2.0, 0.8), "texture": (2.0, 0.8)}  # dB and beats: the ground stays, and only leans


def settings(spec: dict[str, Any]) -> dict[str, Any]:
    """What the key changes in the lineup."""
    from .players import BANDS
    names = BANDS["cyberpunk"]["cast"]["lead"]
    basses = [SQUELCH, SQUELCH, "Engine Pulse Bass"] if spec.get("bpm", DRIVING) >= DRIVING else [SWELL]
    phrygian = "key" not in spec or parse_key(spec["key"]).mode == "phrygian"
    return {"cast": {**BANDS["cyberpunk"]["cast"], "bass": basses, "lead": [n for n in names if n != THREAT or phrygian]}}


def _random(score: Score, layer: str, *where: object) -> random.Random:
    from .compose import chance
    return chance(score.spec, layer, "machine", *where)


def _pitch(score: Score, root: int, degree: str) -> int:
    """A degree over this root. `tension` is the next note of the scale: in phrygian only a semitone away."""
    scale, tonal = score.key.scale, {"root": (0,), "octave": (12,), "tension": (1, 2), "third": (3, 4), "fifth": (7, 6)}[degree]
    return root + next((n for n in tonal if (root + n) % 12 in scale), tonal[0])


def kick_of(score: Score) -> str:
    """One way of driving for the whole song. Repetition is what builds the pressure."""
    fits = [name for name, (_, (low, high)) in KICKS.items() if low <= score.spec["bpm"] <= high]
    return _random(score, "groove").choices(fits, [3 if name == "relentless" else 1.5 for name in fits])[0]


def figure(score: Score) -> list[tuple[float, float, str, float]]:
    """Two bars that the song keeps: a few attacks on the accents, then a rest that belongs to the echoes."""
    from . import players
    rng, bar = _random(score, "melody", "figure"), score.meter.steps
    ways = ((0, 6, 12), (0, 6, 14), (0, 3, 6), (0, 6, 12, 16), (0, 6, 16, 22), (0, 12, 16), (0, 6, 12, 22))
    steps = [round(s * bar / 16) for s in rng.choice(ways)]
    alone = players.cast(score.base, score.spec, "lead") == THREAT
    color = "octave" if alone else rng.choice(("tension", "tension", "third", "fifth"))
    # The figure stands on the root and leaves it once. Where it leaves on its last note, it stays unresolved.
    away = {rng.choice((len(steps) - 1, len(steps) - 1, len(steps) - 2))}
    # Each note rings like a soft key, up to a quarter. The one before the step away is still held when that begins, so the pitch slides.
    ends = [*steps[1:], 2 * bar]
    lengths = [end - s + SLIDE if i + 1 in away and end - s <= 6 else min(4, end - s - 0.25) for i, (s, end) in enumerate(zip(steps, ends))]
    if players.cast(score.base, score.spec, "lead") == FRICTION:
        lengths = [min(12, end - s + 2) for s, end in zip(steps, ends)]
    return [(s, lengths[i], color if i in away else "root", 0.92 if s in (0, bar) else 0.7 + 0.08 * (i in away)) for i, s in enumerate(steps)]


def _riff(score: Score, section: Section, home: int) -> list[Note]:
    """The figure as this section tells it. Every section changes one thing about it, and it can always be recognized."""
    from .compose import Note
    bar, whole, notes = score.meter.steps, figure(score), []
    lift = 12 if section.kind == "peak" else 0
    sparse = score.spec.get("restraint", 0) >= 0.8 and section.kind != "peak"
    for start in range(0, section.bars, 2):
        turn, told = start % 8 == 6, whole
        if section.theme == "echo" or section.theme == "sparse" and sparse:
            if start % 4:
                continue
            told = whole[:1] if section.theme == "echo" else whole
        elif section.theme == "fragment":
            told = whole[:2]
        elif section.theme == "sparse" and start % 8 == 4:
            continue  # the echoes have the word
        for (step, length, degree, weight), after in zip(told, [*(s for s, *_ in told[1:]), math.inf]):
            at = start * bar + step
            if at >= section.bars * bar:
                continue
            root = home + (section.chord(at // bar)[0].low - score.key.tonic) % 12 + lift
            if turn and degree == "root" and step == told[-1][0]:
                degree = "octave" if section.kind == "peak" else "fifth"
            notes.append(Note(at, length, _pitch(score, root, degree), weight * (0.7 if section.theme == "echo" else 1),
                              slide=step + length <= after + SLIDE if step + length > after else None))
        if notes:
            how = {"echo": "echo", "fragment": "fragment"}.get(section.theme, "same" if any(h["change"] == "statement" for h in score.history) else "statement")
            score.history.append({"section": section.id, "bar": section.start + start + 1, "change": how})
    return notes


def pushes(score: Score) -> bool:
    """Whether this song has the driving bass: a sub in the center, a lift in the lows, and a body that moves above it."""
    from .players import cast
    return score.base["bass"] == "engine" and cast(score.base, score.spec, "bass") not in ("", SWELL)


def sub_shift(score: Score) -> int:
    """How far the sub goes below what is written. The harmony stays on one note, so one answer fits the whole song."""
    low = min(n.pitch for notes in score.parts["bass"].values() for n in notes)
    return -12 if pushes(score) and low >= OCTAVE_DOWN else 0


def _bass(score: Score, section: Section, gaps: set[int]) -> list[Note]:
    from .compose import Note
    from .players import cast
    bar, notes, name = score.meter.steps, [], cast(score.base, score.spec, "bass")
    swell = name == SWELL
    for b in range(section.bars):
        low = 28 + (section.chord(b)[0].low - 28) % 12
        for step in range(0, bar, 2):
            if step + bar * (b % 2) in gaps or section.energy < 0.4 and step % 4:
                continue
            strong = step in ACCENTS
            up = 12 if b % 8 == 7 and step == bar - 2 and section.energy >= 0.6 else 0
            notes.append(Note(b * bar + step, 1.9 if swell else 1.5 if strong else 1.15, low + up, 0.94 if not step else 0.82 if strong else 0.55))
    if name == SQUELCH:  # it slides home from an octave above before every fourth bar, and once in between where the note stays
        for a, b in zip(notes, notes[1:]):
            at, near = divmod(round(a.step), bar), b.step - a.step <= 2
            if near and (at[0] % 4 == 3 and at[1] == bar - 2 or at[0] % 2 == 1 and at[1] == ACCENTS[1]):
                a.length, a.slide = b.step - a.step + SLIDE, True
                if at[1] == bar - 2:
                    a.pitch = low + 12 if a.pitch < low + 12 else a.pitch
    return notes


def _current(score: Score, section: Section) -> list[Note]:
    """The chord that never leaves: the root and the fifth, and more height where the song is full."""
    from .compose import Note
    notes, bar, held = [], score.meter.steps, []
    for at, length, chord in section.chords:  # one breath for as long as the chord stays
        if held and held[-1][2].low == chord.low:
            held[-1] = held[-1][0], held[-1][1] + length, chord
        else:
            held.append((at, length, chord))
    for at, length, chord in held:
        root = 40 + (chord.low - 40) % 12
        tones = [root, _pitch(score, root, "fifth"), *([root + 12] if section.energy >= 0.6 else [])]
        notes += [Note(at * bar, length * bar, p, 0.7 if i == 0 else 0.55) for i, p in enumerate(tones)]
    return notes


def _threat(score: Score, section: Section) -> list[Note]:
    """One high note that does not belong to the chord. It comes for two bars, and goes again."""
    from .compose import Note
    bar = score.meter.steps
    return [Note(b * bar, 2.5 * bar if b + 3 <= section.bars else 2 * bar, _pitch(score, 64 + (section.chord(b)[0].low - 64) % 12, "tension"), 0.5)
            for b in range(4, section.bars - 1, 8)] or [Note(bar * (section.bars // 2), bar * 2, _pitch(score, 64 + (score.key.tonic - 64) % 12, "tension"), 0.5)]


def _pulses(score: Score, section: Section, busy: set[float]) -> list[Note]:
    """A quiet motor in the middle, on one pitch. It makes room for the figure, or it would be a hi-hat in disguise."""
    from .compose import Note
    bar, notes = score.meter.steps, []
    grid = 1 if score.spec["density"] >= 0.8 and score.spec["bpm"] < 126 else 2
    for b in range(section.bars):
        root = 52 + (section.chord(b)[0].low - 52) % 12
        for step in range(0, bar, grid):
            at = b * bar + step
            if at in busy or b % 4 == 3 and step >= bar - 4:
                continue
            notes.append(Note(at, 0.9, root, 0.75 if step in ACCENTS else 0.45 if step % 2 == 0 else 0.28))
    return notes


def write(score: Score, planned: dict[str, tuple[dict[str, int], str]]) -> None:
    """Replaces everything that was written so far. Only the chords stay, and the form as it was `planned`: who enters, and what the figure does."""
    from .compose import DRUMS, Note
    for section in score.sections:
        section.enters, section.theme = dict(planned[section.id][0]), planned[section.id][1]
        if score.spec.get("shape") == "sting":
            section.enters = {p: 0 for p in section.enters if p not in ("texture", "keys")}
    bar, wanted = score.meter.steps, {p for s in score.sections for p in s.enters} - set(score.spec["without"])
    score.history, score.left_out, score.strokes, score.turn = [], [], [], None
    beats, driving = KICKS[kick_of(score)][0] if score.spec["meter"] == "4/4" else [(g, 0.8 if g else 1.0) for g in score.meter.groups], score.spec["drums"]
    gaps = set(_random(score, "bass").sample([s for s in range(2, 2 * bar, 2) if s % bar not in ACCENTS], 3))
    home = 57 + (score.key.tonic - 57) % 12
    opening = score.sections[0]
    if "bass" in wanted and opening.bars >= 8:  # the motor starts before the listener has to wait for it
        opening.enters.setdefault("bass", opening.bars // 2)
    parts: dict[str, dict[str, list[Note]]] = {p: {} for p in ("pad", "texture", "bass", "keys", "lead", "kick") if p in wanted}
    for section, following in zip(score.sections, [*score.sections[1:], None]):
        here = {p for p in section.enters if p in parts}
        # Before something bigger, the floor is gone for half a bar.
        hole = section.bars * bar - (bar // 2 if following and following.energy >= section.energy + 0.1 and section.bars >= 4 else 0)
        made: dict[str, list[Note]] = {}
        if "lead" in here:
            made["lead"] = _riff(score, section, home)
        if "pad" in here:
            made["pad"] = _current(score, section)
        if "texture" in here:
            made["texture"] = _threat(score, section)
        if "bass" in here:
            made["bass"] = [n for n in _bass(score, section, gaps) if n.step < hole]
        if "keys" in here:
            made["keys"] = _pulses(score, section, {n.step for n in made.get("lead", [])})
        if "kick" in here and driving:
            made["kick"] = [Note(b * bar + s, 1, 36, w) for b in range(section.bars) for s, w in beats if b * bar + s < hole]
        if not following and not score.seamless:  # the motor stops, and the current is left alone with the echoes
            for part in ("bass", "keys", "kick"):
                made[part] = [n for n in made.get(part, []) if n.step < (section.bars - 1) * bar]
        for part, notes in made.items():
            first = section.enters[part] * bar if part in section.enters else 0
            if notes := [n for n in notes if n.step >= first]:
                parts[part][section.id] = notes
        for part in [p for p in section.enters if p not in made]:
            del section.enters[part]
    score.parts = {p: v for p, v in parts.items() if v}
    assert not set(score.parts) & (set(DRUMS) - {"kick"})


def _hertz(part: str, energy: float) -> float:
    low, high = OPENS[part]
    return low * (high / low) ** max(0.0, min(1.0, (energy - 0.3) / 0.7))


def move(project: Project, song: Song, score: Score) -> None:
    """What develops the song: filters that open and close, an echo that reaches further before a change, and a floor that leans with the kick."""
    clock, rate, ppq = Timeline(song), song["sample_rate"], song["timebase"]["ppq"]
    buses = {b["id"]: b for b in song["buses"]}
    for part in OPENS:
        bus = buses.get(f"{part}-bus")
        if not bus or not bus.get("inserts"):  # empty when Airwindows is not installed
            continue
        points: list[dict[str, Any]] = []
        for s, following in zip(score.sections, [*score.sections[1:], None]):
            here, aim = _hertz(part, s.energy), _hertz(part, following.energy if following else 0.3)
            begin, end = clock.tick(s.start + 1), clock.tick(s.start + 1 + s.bars)
            reach = here * (aim / here) ** 0.5 if aim > here else here * (1.25 if following else 0.6)  # it goes on turning inside a section
            points += [{"tick": begin, "value": here}, {"tick": max(begin + 1, end - ppq // 8), "value": reach}]
        effect, state = production.cut_above(points[0]["value"], rate)
        bus["inserts"] = [*bus["inserts"], {"id": f"{part}-filter", **edit.airwindows_spec(project, effect, state), "automation": [
            {"id": FILTER, "points": [{"tick": p["tick"], "value": production.cut_above(p["value"], rate)[1]["frequency"]} for p in points]}]}]
    if echo := buses.get("echo"):
        thrown = [s for s, n in zip(score.sections, score.sections[1:]) if abs(n.energy - s.energy) >= 0.1 and s.bars >= 4 and s.id in score.parts.get("lead", {})]
        points = [{"tick": 0, "value": 0.0}]
        for s in thrown:
            end = clock.tick(s.start + 1 + s.bars)
            points += [{"tick": clock.tick(s.start + s.bars - 1), "value": 0.0}, {"tick": end - ppq, "value": THROW}, {"tick": end + 2 * ppq, "value": 0.0}]
        if thrown:
            echo["gain_automation"] = points
    kicks = {round((s.start * score.meter.steps + n.step) * ppq / 4) for s in score.sections for n in score.parts.get("kick", {}).get(s.id, [])}
    silent = [s for s in score.sections if s.id not in score.parts.get("kick", {})]  # the floor goes on breathing where the kick is gone
    hits = sorted(kicks | {t for s in silent for t in range(clock.tick(s.start + 1), clock.tick(s.start + 1 + s.bars), ppq)})
    for part, (depth, recover) in DUCKS.items():
        if bus := buses.get(f"{part}-bus"):
            bus.pop("gain_automation", None)
            production.pump(song, bus["id"], style="duck", depth_db=depth, recover_beats=recover, hits=hits)
