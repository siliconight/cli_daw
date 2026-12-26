"""A rock bassist: a rhythm that the song would miss, a few notes that each have a reason, and hands that let go on purpose.

The rhythm comes first. A song has one figure of two bars. It lands with the kick where a phrase begins, holds through some of the others,
and leaves a hole before an attack that should hit. Everything else follows from the section: how much of the figure is played, how
long its notes last, and whether the bass carries the guitar, moves under it, stays put while the chords change, or answers the tune.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .theory import chord_scale, nearest

if TYPE_CHECKING:
    import random

    from .compose import Note, Score, Section

LOWEST, HIGHEST = 28, 52  # the open E string, and as high as an answer goes
FRETS = 6  # a growling bass stays on the lowest six frets, where its strings are thickest: E to A sharp on the lowest string
DEEP = "Electric bass, roundwound"
DEEP_KEYS = ("A", "E", "G", "F#", "F", "B", "D")  # tried in this order: the one that keeps most of the line on those frets wins
GHOST = 0.14  # how firmly a damped string is touched. Our maps play a muted note for it
# Two bars each, as (step, length, note, weight). home: the root. move: the one other note this song has chosen. lead: on the way to the
# next chord. ghost: a damped string. What is not written is a rest, and it is meant.
FIGURES: dict[str, tuple[tuple[tuple[float, float, str, float], ...], ...]] = {
    "eighths, one held": (
        ((0, 1.6, "home", .95), (2, 1.4, "home", .58), (4, 1.4, "home", .7), (6, 3.7, "home", .86), (10, 1.4, "home", .58), (12, 1.5, "home", .74)),
        ((0, 1.6, "home", .92), (2, 1.4, "home", .56), (4, 1.4, "home", .7), (6, 3.7, "move", .88), (10, 1.4, "home", .58), (12, 1.4, "home", .7), (14, 1.6, "lead", .66))),
    "long and two short": (
        ((0, 5.6, "home", .95), (6, 1.3, "home", .6), (8, 3.6, "home", .82)),
        ((0, 5.6, "home", .92), (6, 1.3, "home", .6), (8, 1.4, "move", .84), (10, 2.6, "home", .7), (14, 1.6, "lead", .62))),
    "pushed": (
        ((0, 2.7, "home", .95), (3, .6, "ghost", GHOST), (6, 1.5, "home", .82), (10, 3.6, "move", .82)),
        ((0, 2.7, "home", .92), (3, .6, "ghost", GHOST), (6, 1.5, "home", .8), (10, 1.4, "move", .8), (12, 1.5, "home", .66), (14, 1.6, "lead", .62))),
    "hole before the one": (
        ((0, 3.4, "home", .95), (4, 1.3, "home", .62), (6, 1.3, "home", .74), (8, 3.6, "move", .86)),
        ((0, 3.4, "home", .92), (4, 1.3, "home", .62), (6, 1.3, "home", .74), (8, 1.4, "move", .84), (10, 1.6, "home", .68))),
    "leaning on the two": (
        ((0, 1.5, "home", .95), (2, 1.4, "home", .56), (4, 5.6, "home", .8), (12, 1.4, "home", .72)),
        ((0, 1.5, "home", .92), (2, 1.4, "home", .56), (4, 3.6, "move", .82), (8, 1.4, "home", .7), (10, 1.4, "home", .56), (14, 1.6, "lead", .64))),
}
MOVES = {"fifth": 3, "octave": 3, "seventh": 1}  # the one note that this song keeps leaving the root for


def _random(score: Score, *where: object) -> random.Random:
    from .compose import chance
    return chance(score.spec, "bass", "bassist", *where)


def deep(base: dict[str, Any], spec: dict[str, Any]) -> bool:
    """Whether this song's bass is the one that lives at the bottom of the neck."""
    from .players import cast
    return base.get("bass") == "rock" and cast(base, spec, "bass") == DEEP


def on_low_frets(score: Score) -> float:
    """The share of the line that is played on the lowest six frets of the lowest string."""
    line = [n.pitch for notes in score.parts.get("bass", {}).values() for n in notes]
    return sum(p <= LOWEST + FRETS for p in line) / max(1, len(line))


def key_for(spec: dict[str, Any]) -> str:
    """The key in which these very chords lie lowest under the hand, as a bassist would ask for it before the song is learned."""
    from .compose import write as compose
    from .errors import DawError
    mode, best = spec["key"].split(" ", 1)[1], (-1.0, spec["key"])
    for tonic in DEEP_KEYS:
        key = f"{tonic} {mode}"
        try:
            share = on_low_frets(compose({**spec, "key": key}))
        except DawError:
            continue
        if share > best[0] + 0.02:
            best = (share, key)
    return best[1]


def kicks_of(score: Score) -> tuple[tuple[int, ...], ...]:
    from . import drummer, kit
    from .compose import GROOVES
    if kit.floor(score.spec):
        return (kit.kicks(score),) * 2
    if drummer.rocks(score):
        return (drummer.foundation(score),) * 2
    return GROOVES.get(score.spec["groove"], GROOVES["backbeat"]).kick


def together(name: str, kicks: tuple[tuple[int, ...], ...]) -> tuple[int, int]:
    """How many kicks the figure lands with, and how many it holds through."""
    hit = held = 0
    for bar, steps in zip(FIGURES[name], kicks):
        for k in steps:
            hit += any(s == k for s, *_ in bar)
            held += any(s < k < s + length for s, length, *_ in bar)
    return hit, held


def figure(score: Score) -> str:
    """The song's rhythm. It has to know the kick, without copying it."""
    kicks = kicks_of(score)
    whole = sum(map(len, kicks))
    fits = [n for n in FIGURES if (t := together(n, kicks))[0] * 2 >= whole and (t[1] or t[0] < whole)]
    return _random(score, "figure").choice(fits or list(FIGURES))


def movement(score: Score) -> str:
    return _random(score, "move").choices(list(MOVES), list(MOVES.values()))[0]


def job(score: Score, section: Section) -> str:
    """What the bass does for the guitar here. The jobs change between sections, so that a chorus has something to be bigger than."""
    if section.energy < 0.45 or section.kind in ("intro", "break", "outro"):
        return "hold"
    if section.energy >= 0.8 or section.kind in ("chorus", "peak"):
        return "drive"
    if section.kind in ("development", "bridge") and stays(score, section) is not None:
        return "stay"
    return "figure"


def stays(score: Score, section: Section) -> int | None:
    """A note that can be repeated under all the chords of this section, or None. It belongs to each of them, so nothing rubs."""
    chords = [c for _, _, c in section.chords]
    if len({c.low for c in chords}) < 2:
        return None
    common = set.intersection(*({t % 12 for t in c.tones} for c in chords))
    return next((n % 12 for n in (score.key.tonic, score.key.tonic + 7, *sorted(common)) if n % 12 in common), None)


def _root(pitch: int) -> int:
    return LOWEST + (pitch - LOWEST) % 12


def _near(score: Score, chord: Any, root: int) -> int:
    """Another note under the same hand: the fifth below, the third, or the seventh below. With none of them there, the root stays."""
    scale = {t % 12 for t in chord_scale(chord, score.key)}
    tones = {t % 12 for t in chord.tones}
    ways = [p for p in (root - 5, root - 4, root + 3, root + 4) if p % 12 in tones] + [p for p in (root - 2,) if p % 12 in scale]
    return next((p for p in ways if LOWEST <= p <= LOWEST + FRETS), root)


def _other(score: Score, chord: Any, root: int, degree: str) -> int:
    if degree != "reach" and deep(score.base, score.spec):
        return _near(score, chord, root)
    if degree == "octave":
        return root + 12
    if degree == "third":  # the guitar can leave it open whether a chord is dark or bright. The bass says it
        return nearest(root + 4, [t for t in chord.tones if (t - root) % 12 in (3, 4)] or chord.tones[1:], root + 3, root + 10)
    if degree == "seventh":
        found = [t % 12 for t in chord_scale(chord, score.key) if (t - root) % 12 in (10, 11)]
        if any((t - root) % 12 == 10 for t in found):  # a semitone under the root would sound like a mistake
            return root + 10
    fifth = next((t for t in chord.tones if (t - root) % 12 in (6, 7, 8)), None)
    if fifth is None:
        return root + 12
    up = root + (fifth - root) % 12
    return up - 12 if up - 12 >= LOWEST else up


def _way(score: Score, chord: Any, root: int, goal: int, rng: random.Random) -> int:
    """The last note before a new chord: one fret beside it, or the next note of the scale. It is heard as a direction."""
    side = 1 if root > goal or goal <= LOWEST + 1 else -1
    scale = {t % 12 for t in chord_scale(chord, score.key)}
    if rng.random() < 0.6:
        return next((goal + side * n for n in (2, 1) if (goal + side * n) % 12 in scale and goal + side * n != root), goal + side)
    return goal + side


def _written(score: Score, section: Section) -> list[Note]:
    from .compose import Note
    steps, rng, how = score.meter.steps, _random(score, section.id), job(score, section)
    name, move, notes = figure(score), movement(score), []
    still = stays(score, section) if how == "stay" else None
    last = section is score.sections[-1]
    for bar in range(section.bars):
        chord, _ = section.chord(bar)
        root = _root(chord.low if still is None else still)
        following = section.chord(bar + 1)[0] if bar + 1 < section.bars else next((s.chord(0)[0] for s in score.sections if s.start == section.start + section.bars), chord)
        goal, at, turn = _root(following.low), bar * steps, bar % 4 == 3
        moves = still is None and goal != root
        if last and bar == section.bars - 1 and not score.seamless:
            notes.append(Note(at, steps - 1, root, 0.86))  # the last word is one long note
            continue
        for step, length, what, weight in _bar(score, section, how, name, bar):
            pitch = root
            if what == "ghost":
                if how == "hold":
                    continue
            elif what == "move":
                pitch = _other(score, chord if still is None else section.chord(0)[0], root, "octave" if still is not None else "third" if bar % 8 == 5 and move != "octave" else move)
            elif what == "lead":
                pitch = _way(score, chord, root, goal, rng) if moves and (turn or rng.random() < 0.5) else root
            elif what == "up":  # low down, a reach for the octave is worth more when it is rare
                pitch = _near(score, chord, root) if deep(score.base, score.spec) and bar % 8 != 7 else root + 12
            notes.append(Note(at + step, length, pitch, weight))
        if turn and moves and how != "hold" and not any(n.step == at + steps - 2 for n in notes):
            notes.append(Note(at + steps - 2, 1.6, _way(score, chord, root, goal, rng), 0.68))
    return _apart(notes)


def _bar(score: Score, section: Section, how: str, name: str, bar: int) -> list[tuple[float, float, str, float]]:
    steps, turn = score.meter.steps, bar % 4 == 3
    if steps != 16:  # any other meter: its groups carry the figure, and the last eighth leads on
        groups = list(zip(score.meter.groups, [*score.meter.groups[1:], steps]))
        line = [(float(g), e - g - (2.4 if e == steps and how != "hold" else .5), "home" if i % 2 == 0 else "move", .92 if not g else .7) for i, (g, e) in enumerate(groups)]
        return line[:1] if how == "hold" else [*line, (steps - 2.0, 1.6, "lead", .6)]
    mine = FIGURES[name][bar % 2]
    if how == "hold":  # the figure's outline: its first note, long, and one more where it leans
        second = next((s for s, _, what, w in mine if s >= 6 and what in ("home", "move") and w >= .7), None)
        if section.energy < 0.35 or second is None or bar % 2 == 0:
            return [(0, 14 if bar % 2 == 0 else 11, "home", .8)]
        return [(0, second - .6, "home", .8), (second, steps - second - 2.4, "home", .66)]
    if how == "drive":  # eighths that never stop, with the accents of the figure. The guitar can ring, because this moves
        accents = {s: (what, w) for s, _, what, w in mine if w >= .7}
        line = []
        for step in range(0, 16, 2):
            what, weight = accents.get(step, ("home", .6))
            if turn and step == 12:
                what, weight = "up", .86  # it reaches up once in a phrase
            line.append((float(step), 1.75 if weight >= .7 else 1.45, "lead" if step == 14 else what, max(weight, .62)))
        return line
    line = list(mine)
    if turn:  # the end of a phrase says something else, and then the figure returns
        line = [n for n in line if n[0] < 10] + ([(12, 3.4, "move", .8)] if bar % 8 == 3 else [(10, 1.4, "home", .66), (12, 1.4, "up", .78), (14, 1.6, "lead", .7)])
    return line


def _apart(notes: list[Note]) -> list[Note]:
    """One string at a time: a note ends where the next begins."""
    notes = sorted(notes, key=lambda n: n.step)
    for a, b in zip(notes, notes[1:]):
        a.length = min(a.length, max(0.5, b.step - a.step - 0.1))
    return notes


def _answer(score: Score, section: Section, notes: list[Note]) -> list[Note]:
    """Where the tune has stopped for a bar at the end of a phrase, the bass says one thing of its own, higher up, and comes home."""
    from .compose import Note
    steps, tune = score.meter.steps, score.parts.get("lead", {}).get(section.id, [])
    if deep(score.base, score.spec) and section is not next((s for s in score.sections if s.energy >= 0.45 and s.kind in ("bridge", "development", "verse") and s.start), None):
        return notes  # it speaks up once in a song
    if not tune or job(score, section) != "figure" or steps != 16:
        return notes
    sung = {int(b) for n in tune for b in ((n.step // steps), (n.step + max(0, n.length - 1)) // steps)}
    for bar in range(3, section.bars - 1, 8):
        if bar in sung or bar - 1 not in sung and bar - 2 not in sung:
            continue
        chord, _ = section.chord(bar)
        root, scale = _root(chord.low), sorted({t % 12 for t in chord_scale(chord, score.key)})
        high = [p for p in range(root + 7, min(HIGHEST, root + 20) + 1) if p % 12 in scale]
        goals = [p for p in high if p >= root + 10 and p % 12 in {t % 12 for t in chord.tones} - {root % 12}]
        top = min(goals, key=lambda p: abs(p - root - 15), default=0)
        below = [p for p in high if p < top][-2:]
        if len(below) < 2:
            continue
        goal = _root(section.chord(bar + 1)[0].low)
        line = [(0, 3.4, root, .9), (4, 1.6, below[1], .7), (6, 3.6, top, .86), (10, 1.6, below[1], .66), (12, 1.5, below[0], .6)]
        notes = [n for n in notes if not bar * steps <= n.step < (bar + 1) * steps]
        notes += [Note(bar * steps + s, length, p, w) for s, length, p, w in line] + [Note(bar * steps + 14, 1.6, _way(score, chord, root, goal, _random(score, "answer", bar)), .66)]
    return _apart(notes)


def write(score: Score) -> None:
    if "bass" not in score.parts and not any("bass" in s.enters for s in score.sections):
        return
    for section in score.sections:  # it does not start over in the middle of a section
        if "bass" in section.enters:
            section.enters["bass"] = 0
    score.parts["bass"] = {s.id: _answer(score, s, _written(score, s)) for s in score.sections if "bass" in s.enters}
