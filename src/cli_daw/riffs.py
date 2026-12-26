"""An electric guitarist in a rock band, or in a heavier one: a few strings, struck and stopped on purpose.

A piano's chords under an amplifier are mud, so this player knows power chords, single low strings and picked shapes. What makes it a riff
is the picking hand: palm-muted strokes against open ones, and silence that somebody means. The groove repeats, and only its ending changes.

`rock` follows the song's chords, and does another job in each section. `metal` tunes the lowest string down so that one finger holds a power
chord, stays on that string, and the bass comes along, while the bass drum backs the heaviest strokes: a low hit, a short push, a big answer, and then a hole.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import random

    from .compose import Note, Score, Section
    from .sounds import Sound

STYLES = ("rock", "metal")
ELECTRIC = ("Electric guitar, solid body", "Electric guitar, hollow body")
PALM = 60  # our maps keep a palm-muted note five octaves above the open one (scripts/instrument_maps.py)
DEAD = 18  # and strokes over damped strings here
HOME = (36, 47)  # where the lowest string of a heavy guitar may be tuned to: C to B
FIRM = 0.8  # from this weight on, a stroke is one that the bass drum may back
BACKED = 2  # how many of them it backs in a bar, after the first beat

Stroke = tuple[float, float, str, float]  # step, length, what, weight
Bars = tuple[tuple[Stroke, ...], tuple[Stroke, ...]]

# What is struck. m: the lowest string under the palm. A number: a power chord with one finger across that fret, 0 for the open strings.
# x: damped strings. 3 and 5 move, and are dark or strong. 1 and 6 grind against home, so they are rare. A gap is a rest, and it is meant.
HEAVY: dict[str, Bars] = {
    "low, push, answer": (((0, 2.4, "m", .95), (7, .9, "m", .55), (8, 1.8, "m", .9), (12, 3.2, "3", .97)),
                          ((0, 2.4, "m", .95), (7, .9, "m", .55), (8, 1.8, "m", .9), (12, 3.2, "5", .97))),
    "open, then three": (((0, 2.6, "0", .97), (4, .9, "m", .6), (6, .9, "m", .62), (7, .9, "m", .52), (8, 1.6, "m", .86), (12, 2.4, "3", .94)),
                         ((0, 2.6, "0", .97), (4, .9, "m", .6), (6, .9, "m", .62), (7, .9, "m", .52), (8, 1.6, "m", .86), (11, .9, "m", .55), (12, 2.4, "5", .94))),
    "stumble": (((0, 1.4, "m", .95), (2, .9, "m", .58), (3, .9, "m", .54), (6, 3, "0", .95), (11, .9, "m", .55), (12, 1.6, "m", .86)),
                ((0, 1.4, "m", .95), (2, .9, "m", .58), (3, .9, "m", .54), (6, 3, "3", .95), (12, 2.2, "0", .9))),
    "long, and a kick behind it": (((0, 5, "0", .97), (6, .9, "m", .58), (7, .9, "m", .54), (8, 1.6, "m", .88), (14, .9, "m", .56), (15, .9, "m", .6)),
                                   ((0, 1.6, "m", .95), (3, .9, "m", .56), (6, 1.4, "m", .82), (8, 5, "3", .96))),
    "two and a wall": (((0, 1.5, "m", .95), (3, 1.4, "m", .8), (8, 3.4, "5", .97), (14, .9, "m", .56)),
                       ((0, 1.5, "m", .95), (3, 1.4, "m", .8), (8, 1.7, "5", .95), (10, 3.4, "3", .95))),
    # Fewer strokes, uneven groups, and holes that are as long as they are. The guitar is a tuned drum here.
    "two, and a hole": (((0, 1.3, "m", .95), (2, 1.2, "m", .84), (9, .9, "m", .56), (10, 1.4, "m", .9)),
                        ((0, 1.3, "m", .95), (2, 1.2, "m", .84), (10, 2.8, "3", .95))),
    "one hard, two light": (((0, 1.6, "m", .97), (4, .9, "m", .56), (5, .9, "m", .62), (11, 1.4, "m", .88)),
                            ((0, 1.6, "m", .97), (4, .9, "m", .56), (5, .9, "m", .62), (11, .8, "x", .5), (12, 2.4, "5", .94))),
    "late answer": (((0, 1.4, "m", .95), (3, 1.3, "m", .84), (9, .8, "x", .46), (11, 1.6, "m", .9)),
                    ((0, 1.4, "m", .95), (3, 1.3, "m", .84), (7, 3.2, "0", .96), (14, .9, "m", .56))),
}
MUTED_FOR = {"firm": 190, "light": 115}  # ms. A light stroke is stopped sooner, and then there is nothing until the next one
# How a phrase of four bars may end. Each takes the place of everything from its first step on.
ENDINGS: tuple[tuple[Stroke, ...], ...] = (
    ((8, 1.8, "1", .95), (10, 5, "0", .97)),  # a tense chord that falls home
    ((8, 7, "0", .97),),  # it rings
    ((8, 1.2, "m", .92),),  # a sudden stop
    ((8, 1.8, "3", .94), (10, 1.8, "6", .95), (12, 3, "5", .97)),  # through the ugly one
    ((8, .9, "m", .6), (9, .9, "m", .55), (10, 1.2, "m", .84), (12, 1.6, "1", .96)),  # left hanging
)
WALLS = (("0", "3", "5", "3"), ("0", "5", "3", "0"), ("0", "0", "3", "5"))  # one chord for each bar of a chorus, wide open

# Two bars of rock on the song's own chords. c: the chord, open. m: its root under the palm. u: a light stroke up. x: damped strings.
MUTED: tuple[Bars, ...] = (
    (((0, 1.6, "c", .9), (2, .9, "m", .56), (4, .9, "m", .66), (6, 1.7, "c", .8), (8, .9, "m", .6), (10, .9, "m", .56), (12, 1.6, "c", .82)),
     ((0, 1.6, "c", .88), (2, .9, "m", .56), (4, .9, "m", .66), (6, 1.7, "c", .8), (8, .9, "m", .6), (10, 3.4, "c", .84))),
    (((0, .9, "m", .8), (2, .9, "m", .56), (4, 1.6, "c", .86), (6, .9, "m", .56), (8, .9, "m", .7), (10, .9, "m", .56), (12, 2.4, "c", .84)),
     ((0, .9, "m", .8), (2, .9, "m", .56), (4, 1.6, "c", .86), (6, .9, "m", .56), (8, .9, "m", .7), (10, 1.5, "c", .8), (14, .9, "m", .6))),
)
STABS: tuple[Bars, ...] = (
    (((0, 2.4, "c", .9), (6, 1.5, "c", .78)), ((0, 2.4, "c", .88), (6, 1.5, "c", .78), (10, .8, "x", .5), (12, 2.4, "c", .8))),
    (((2, .8, "x", .5), (4, 1.6, "c", .86), (10, 2.6, "c", .8)), ((4, 1.6, "c", .86), (7, .8, "x", .44), (10, 1.5, "c", .8), (12, .8, "x", .5))),
)
OPEN: tuple[Bars, ...] = (
    (((0, 5.8, "c", .95), (6, 5.8, "c", .84), (12, 3.8, "c", .88)), ((0, 5.8, "c", .93), (6, 3.8, "c", .84), (10, 1.8, "u", .6), (12, 3.8, "c", .88))),
    (((0, 7.8, "c", .95), (8, 3.8, "c", .84), (12, 3.8, "c", .86)), ((0, 5.8, "c", .93), (6, 1.8, "u", .6), (8, 7.8, "c", .88))),
)
VERSES = {"muted": MUTED, "stabs": STABS}


def _random(score: Score, *where: object) -> random.Random:
    from .compose import chance
    return chance(score.spec, "keys", "riffs", *where)


def equip(score: Score, layers: list[Sound]) -> None:
    """Remember whether the guitar that was found has palm mutes. An acoustic one that sits in plays short notes instead."""
    score.base["palms"] = bool(layers) and layers[0]["name"] in ELECTRIC


def key_of(score: Score, note: Note) -> int:
    return note.pitch + PALM if note.palm and score.base.get("palms") else note.pitch


def home(score: Score) -> int:
    """What the lowest string is tuned to."""
    return HOME[0] + (score.key.tonic - HOME[0]) % 12


def power(low: int, fifth: int = 7) -> list[int]:
    """Three neighboring strings: root, fifth and octave. The fifth is only bent when the chord wants it."""
    return [low, low + fifth, low + 12]


def _low(chord: Any) -> int:
    return 40 + (chord.low - 40) % 12


def _chord(chord: Any) -> list[int]:
    low, tones = _low(chord), {(t - chord.low) % 12 for t in chord.tones}
    if 7 not in tones and 6 in tones:
        return power(low, 6)
    if 7 not in tones:  # the bass has turned the chord over: its root is played, a fourth or a sixth above
        return sorted({low, *(p for p in range(low + 3, low + 13) if (p - chord.root) % 12 in (0, 7))})[:3]
    return power(low)


def riff(score: Score) -> str:
    return _random(score, "riff").choice(list(HEAVY))


def ending(score: Score, section: Section, phrase: int) -> tuple[Stroke, ...]:
    """The same section ends its phrases the same way when it returns, and two phrases in a row end differently."""
    first = _random(score, "endings", section.kind).randrange(len(ENDINGS))
    return ENDINGS[(first + phrase * 2) % len(ENDINGS)]


def _heavy(score: Score, section: Section, bar: int) -> list[Stroke]:
    last = section is score.sections[-1] and bar == section.bars - 1 and not score.seamless
    if last:
        return [(0, 15, "0", .97)]
    if section.kind in ("chorus", "peak"):  # everything rings. The wall is as wide as the riff was narrow
        fret = _random(score, "wall").choice(WALLS)[bar % 4]
        return [(0, 7.8, fret, .97), (8, 3.8, fret, .88), (12, 3.8, fret, .92)] if bar % 4 != 3 else [(0, 7.8, fret, .97), (8, 1.8, "1", .92), (10, 5.6, "0", .97)]
    line = list(HEAVY[riff(score)][bar % 2])
    if section.energy < 0.45:  # only what the ear needs to know it by
        firm = [s for s in line if s[3] >= FIRM]
        return firm[:1] + firm[-1:] if bar % 2 else firm[:1]
    if bar % 4 == 3:
        end = ending(score, section, bar // 4)
        line = [s for s in line if s[0] < end[0][0]] + list(end)
    return [(s, min(n, after - s - (.1 if w != "m" else 0)), w, v) for (s, n, w, v), after in zip(line, [*(x[0] for x in line[1:]), 16])]


def _notes(stroke: Stroke, at: int, strings: list[int], up: bool = False) -> list[Note]:
    from .compose import Note
    step, length, _, weight = stroke
    return [Note(at + step, length, p, weight * (1 - .04 * i), stroke=-1 if up else 1) for i, p in enumerate(strings)]


def _metal(score: Score) -> None:
    """Guitar, bass and bass drum are one big instrument here."""
    from .compose import Note
    low, keys, bass = home(score), {}, {}
    for section in score.sections:
        mine, below = [], []
        for bar in range(section.bars):
            at = bar * score.meter.steps
            for stroke in _heavy(score, section, bar):
                step, length, what, weight = stroke
                if step >= score.meter.steps:
                    continue
                length = min(length, score.meter.steps - step)
                if what == "x":  # damped strings, and the bass stays out of it
                    mine.append(Note(at + step, .8, DEAD + bar % 4, weight))
                    continue
                if what == "m":
                    mine.append(Note(at + step, length, low, weight, palm=True))
                else:
                    mine += _notes((step, length, what, weight), at, power(low + int(what)))
                below.append(Note(at + step, length, low - 12 + (int(what) if what != "m" else 0), weight))
        keys[section.id] = mine
        section.enters["keys"] = 0
        if section.energy >= 0.45 or section is score.sections[-1]:  # it begins with the guitar alone
            bass[section.id] = below
            section.enters["bass"] = 0
        else:
            section.enters.pop("bass", None)
    score.parts["keys"], score.parts["bass"] = keys, bass


def kick(score: Score) -> None:
    """The bass drum backs the few strokes that make the riff heavy, and leaves the rest alone. Doubling them all would leave nothing to lean on."""
    from .compose import Note
    if score.spec["guitar"] != "metal" or not score.parts.get("kick"):
        return
    for section in score.sections:
        if section.id not in score.parts["kick"] or section.kind in ("chorus", "peak"):
            continue  # under a wall of chords it keeps the beat
        steps, snare = score.meter.steps, {n.step for n in score.parts.get("snare", {}).get(section.id, []) if n.accent > .6}
        firm: dict[float, float] = {n.step: n.accent for n in score.parts["keys"].get(section.id, []) if n.accent >= FIRM and n.step not in snare}
        hits = []
        for bar in range(section.bars):
            first = bar * steps
            most = sorted((s for s in firm if first < s < first + steps), key=lambda s: (-firm[s], s))[:BACKED]
            hits += [Note(s, 1, 36, .95 if s == first else .82) for s in sorted({first, *most})]
        score.parts["kick"][section.id] = hits


def job(score: Score, section: Section) -> str:
    """What the guitar does here. A verse that holds back is what makes a chorus big."""
    if section.energy < 0.45 or section.kind in ("intro", "break", "outro"):
        return "picked"
    if section.energy >= 0.8 or section.kind in ("chorus", "peak"):
        return "open"
    if section.kind in ("bridge", "development"):
        return "picked" if verse(score) != "picked" else "stabs"
    return verse(score)


def verse(score: Score) -> str:
    return _random(score, "verse").choice(("muted", "muted", "stabs", "picked"))


# A shape is held, and one string after the other rings into the next. Strings are counted from the lowest.
PICKED = ((0, 2, 3, 4, 3, 2, 4, 3), (0, 2, 4, 3, 0, 3, 4, 2), (0, 3, 2, 4, 0, 2, 3, 4))


def _rock(score: Score) -> None:
    from .compose import Note
    from .guitar import _asked, shapes
    steps, result = score.meter.steps, {}
    for section in score.sections:
        if "keys" not in section.enters:
            continue
        how, notes = job(score, section), []
        rng = _random(score, "pattern", how)  # the same job sounds the same when it returns
        bars = rng.choice(OPEN if how == "open" else VERSES.get(how, STABS))
        order, thin = rng.choice(PICKED), section.energy < 0.45
        for bar in range(section.bars):
            at, (chord, _) = bar * steps, section.chord(bar)
            if section is score.sections[-1] and bar == section.bars - 1 and not score.seamless:
                notes += _notes((0, steps - 1, "c", .85), at, _chord(chord))
                continue
            if how == "picked":
                held = shapes(*_asked(chord), 0)
                strings = [p for _, p in sorted(held[0][1].pitches.items())] if held else _chord(chord)
                for i, string in enumerate(order):
                    if i * 2 >= steps or thin and i % 2:
                        continue
                    notes.append(Note(at + i * 2, steps - i * 2 - .2, strings[min(string, len(strings) - 1)], .6 if not i else .46 if i % 4 else .54))
                continue
            for stroke in bars[bar % 2]:
                step, length, what, weight = stroke
                if step >= steps or bar % 4 == 3 and how != "open" and step >= 12:  # a hole at the end of each phrase
                    continue
                stroke = (step, min(length, steps - step), what, weight)
                if what == "m":
                    notes.append(Note(at + step, stroke[1], _low(chord), weight, palm=True))
                elif what == "x":
                    notes.append(Note(at + step, .8, DEAD + bar % 4, weight))
                else:
                    notes += _notes(stroke, at, _chord(chord) if what == "c" else _chord(chord)[1:], up=what == "u")
        result[section.id] = _stopped(notes)
    score.parts["keys"] = result


def _stopped(notes: list[Note]) -> list[Note]:
    """A string sounds one note at a time: the same pitch ends where it begins again."""
    notes = sorted(notes, key=lambda n: (n.step, n.pitch))
    last: dict[int, Note] = {}
    for n in notes:
        if (before := last.get(n.pitch)) and before.step + before.length > n.step - .1:
            before.length = max(.3, n.step - .1 - before.step)
        last[n.pitch] = n
    return notes


def write(score: Score) -> None:
    from . import bassist
    if score.spec["guitar"] == "metal":
        _metal(score)
    else:
        _rock(score)
        bassist.write(score)
