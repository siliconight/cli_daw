"""How a drummer uses the snare, and where the beat lies when a bar has seven eighths.

A backbeat is struck hard and always in the same place. Everything else on the snare is far softer: single light
strokes that repeat as a figure, two quick ones that lean into a backbeat, and rolls that grow toward a new phrase.
In calm sections the stick lies across the drum and knocks on the rim, and the open sound is kept for later.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .compose import Meter, Note, Score, Section

HIT, CROSS = 60, 61  # written keys. A snare with no recording of the stick across the rim plays a soft hit instead

Bars = tuple[tuple[int, ...], tuple[int, ...]]


@dataclass(frozen=True)
class Seven:
    """Two bars of 7/8. Steps are sixteenths, so a bar has 14."""
    kick: Bars
    snare: Bars
    slow: bool = False  # one backbeat in a bar, which falls apart when the bar is long
    across: bool = False  # an even pulse of quarters that needs both bars to come out


# Seven quarters over two bars. The long line is even, so the ear does not trip at each bar line.
_ACROSS = Seven(((0, 8), (0, 2, 10)), ((4, 12), (6,)), across=True)
# The first stroke of each group of eighths carries the beat, and kick and snare share those between them.
SEVENS: dict[tuple[int, ...], list[Seven]] = {
    (0, 4, 8): [Seven(((0, 8), (0, 6, 8)), ((4, 12), (4, 12))),  # a bar of four that lost its last eighth
                Seven(((0, 6), (0, 3, 6)), ((8,), (8,)), slow=True), _ACROSS],
    (0, 6, 10): [Seven(((0, 10), (0, 4, 10)), ((6, 12), (6, 12))),
                 Seven(((0, 4), (0, 3, 6)), ((10,), (10,)), slow=True), _ACROSS],
    (0, 4, 10): [Seven(((0, 7), (0, 7, 8)), ((4, 10), (4, 10))),
                 Seven(((0, 10), (0, 8, 10)), ((4, 12), (4, 12))), _ACROSS],
}


def seven(score: Score) -> Seven | None:
    """The beat for a song in 7/8, or None when its meter or style has a beat of its own."""
    from .compose import chance
    if score.spec["meter"] != "7/8" or score.spec["groove"] in ("four", "sparse"):
        return None
    long = 14 * 15 / score.spec["bpm"] > 2.4  # seconds in a bar
    options = [s for s in SEVENS[tuple(score.meter.groups)] if not (s.slow and long)]
    return chance(score.spec, "groove", "seven").choice(options)


# The bass drum of a rock song, in sixteenths. The snare is the backbone, and this gives the riff its weight. Short figures that settle are the point.
FOUNDATIONS: dict[str, dict[str, tuple[int, ...]]] = {
    "backbeat": {"plain": (0, 8), "shove": (0, 8, 10), "pull": (0, 6, 8)},
    "four": {"stomp": (0, 4, 8, 12)},
    "half-time": {"wide": (0, 12)},  # the snare comes once in a bar, on 3
}
LIFT = 14  # a last stroke that leads into something new


def rocks(score: Score) -> bool:
    return score.base["bass"] == "rock" and score.spec["groove"] in FOUNDATIONS


def foundation(score: Score, section: Section | None = None) -> tuple[int, ...]:
    """The song has one figure. A section that holds back plays the plain one, and a big one gets louder, not busier."""
    from .compose import chance
    options = FOUNDATIONS[score.spec["groove"]]
    if section is not None and section.energy < 0.45:
        return next(iter(options.values()))
    return options[chance(score.spec, "groove", "foundation").choice(list(options))]


def bass_drum(score: Score, section: Section) -> list[Note]:
    from .compose import Note
    steps, result = score.meter.steps, []
    for bar in range(section.bars):
        ends = bar == section.bars - 1 or bar % 8 == 7
        hits = [*foundation(score, section), *([LIFT] if ends and section is not score.sections[-1] and section.energy >= 0.45 else [])]
        result += [Note(bar * steps + s, 1, 36, 0.92 if s == 0 else 0.78 if s % 4 == 0 else 0.58) for s in hits]
    return result


def backbeats(score: Score, bar: int) -> list[int]:
    from .compose import GROOVES
    if beat := seven(score):
        return list(beat.snare[bar % 2])
    named = GROOVES.get(score.spec["groove"])
    return list(named.snare) if named else list(score.meter.backbeats)


# How hard each stroke on the hats is, over one bar in eighths, or in sixteenths. Some lead and others follow, and that is what moves.
HATS = {"rock": (.9, .48, .8, .42, .95, .52, .76, .4), "lazy": (.68, .3, .55, .4, .76, .26, .62, .36),
        "funk": (.92, .26, .5, .72, .85, .22, .58, .7, .97, .28, .48, .77, .84, .24, .62, .5)}


def hats(score: Score, section: Section, notes: list[Note]) -> list[Note]:
    """Give the time on the hats its shape. Behind a heavy riff there are fewer of them, because the space belongs to the guitar."""
    style = "rock" if score.base["bass"] == "rock" else score.spec["groove"]
    if score.spec["meter"] != "4/4" or style not in HATS:
        return notes
    shape = HATS[style]
    wide, result = 16 // len(shape), []
    for n in notes:
        bar, step = divmod(int(n.step), 16)
        if step % wide:
            result.append(n)  # a light one between
            continue
        if score.spec.get("guitar") == "metal" and section.energy < 0.8 and step % 4 and not (bar % 2 and step == 14):
            continue
        n.accent = shape[step // wide]
        result.append(n)
    return result


def pulse(score: Score, bar: int, step: int) -> bool:
    """Whether the hi-hat leans on this step."""
    if beat := seven(score):
        return (bar % 2 * 14 + step) % 4 == 0 if beat.across else step in score.meter.groups
    return step % 4 == 0 if score.spec["meter"] == "4/4" else step in score.meter.groups


def _figure(meter: Meter, beats: list[int], kick: list[int], rng: random.Random) -> list[int]:
    """Places for light strokes: between the eighths, away from the kick, and never right on top of a backbeat."""
    free = [s for s in range(1, meter.steps, 2) if s not in kick and s + 1 not in beats]
    return sorted(rng.sample(free, min(len(free), 2)))


def _fill(meter: Meter, begin: int, end: int, how: str, quick: bool, rng: random.Random) -> list[tuple[float, float]]:
    """Steps and accents. The groups of the meter shape it, so it leads home in seven as well as in four."""
    if how == "roll":
        gap = 1.0 if quick else 0.5
        count = round((end - begin) / gap)
        return [(begin + i * gap, 0.12 + 0.6 * (i / count) ** 1.6 + (0.04 if i % 2 == 0 else -0.03)) for i in range(count)]
    if how == "groups":
        return [(s, 0.72 if s in meter.groups else rng.uniform(0.15, 0.3)) for s in range(begin, end)
                if s in meter.groups or rng.random() < 0.7]
    return [(end - 2, 0.6)] if how == "push" else []


def snare(score: Score, section: Section, groove: list[list[int]], ghosting: float) -> tuple[list[Note], list[tuple[int, int]]]:
    """Everything the snare plays in a section, and the stretches where both hands are on it."""
    from .compose import Note, chance
    spec, meter = score.spec, score.meter
    steps, live = meter.steps, bool(score.base.get("drummer"))
    song, rng = chance(spec, "drums", "snare"), chance(spec, "drums", "snare", section.id)
    second = 60 / spec["bpm"] / 4  # length of a step
    figures = [_figure(meter, backbeats(score, bar), groove[bar % len(groove)], song) for bar in (0, 1)]
    crossing = song.random() < 0.75 and live and section.energy < 0.66
    following = next((s for s in score.sections if s.start == section.start + section.bars), None)
    notes: dict[float, Note] = {}
    busy: list[tuple[int, int]] = []

    def strike(step: float, accent: float, key: int = HIT) -> None:
        if step >= 0 and (step not in notes or notes[step].accent < accent):
            notes[step] = Note(step, 1 if step == int(step) else 0.5, key, round(accent, 3))  # type: ignore[arg-type]

    for bar in range(section.bars):
        at, last, beats = bar * steps, bar == section.bars - 1, backbeats(score, bar)
        end = meter.groups[-1] if last and following is not None and following.kind == "peak" else steps  # the peak lands in a gap
        filled = steps
        if last or bar % 4 == 3 and not crossing and not (rocks(score) and bar % 8 != 7):  # a fill in every phrase explains nothing
            grows = last and following is not None and following.energy >= section.energy + 0.1
            how = rng.choices(("roll", "groups", "push", ""), (4, 2, 1, 0) if grows else (2, 2, 2, 1) if section.energy > 0.55 else (1, 0, 2, 2))[0]
            wide = 6 if grows or how == "groups" else 4
            begin = max((g for g in meter.groups if end - g >= wide), default=0)
            strokes = _fill(meter, begin, end, how, 0.5 * second < 0.045, rng)
            for step, accent in strokes:
                strike(at + step, accent * (0.7 if section.energy < 0.6 else 1))
            if how in ("roll", "groups"):
                filled = begin
                if live:
                    busy.append((at + begin, at + end))
        for s in beats:
            strike(at + s, 0.92 if s == beats[-1] else 0.88, CROSS if crossing else HIT)
        if crossing:  # the hand rests on the drum
            continue
        if ghosting and section.energy > 0.45:
            for s in figures[bar % 2]:
                if s < filled and rng.random() < ghosting:
                    strike(at + s, rng.uniform(0.12, 0.24))
        if live and beats[-1] <= filled and rng.random() < 0.4:  # light strokes that lean into the backbeat
            if rng.random() < 0.3 and 0.5 * second >= 0.06:
                lead = [(2.0, 0.1), (1.5, 0.13), (1.0, 0.17), (0.5, 0.22)]
            else:
                lead = [(0.095 / second, 0.16), (0.045 / second, 0.2)]
            for before, accent in lead:
                strike(at + beats[-1] - before, accent)
    return sorted(notes.values(), key=lambda n: n.step), busy
