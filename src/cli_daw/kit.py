"""A rock drum kit: what the hands do besides the backbeat.

With cymbals, a drummer keeps time on closed hats, and opens up when the band does: loose hats, the ride or a crash carry the big sections,
a crash marks where something new begins, and a fill walks down the toms. Without them the floor tom keeps time. Then accents and rests
have to tell the beat, so the figures are short, they stay, and a chorus gets bigger by force and a snare, never by more notes.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .compose import Note, Score, Section

FLOOR = "floor-tom"  # the groove
METERS = ("4/4", "6/8")
CYMBALS_AND_TOMS = "Rock toms and cymbals 2"  # its own key is the floor tom, and the rest of the map is played from there
# Written keys. 60 is the floor tom.
LOW, TOM, MID, HIGH, CRASH, RIDE, CHINA, BELL = 58, 60, 62, 65, 66, 68, 69, 70
CYMBALS = (CRASH, RIDE, CHINA, BELL)
LOOSE = 62  # a hi-hat that is a little open and washes. 60 is closed

HARD, USUAL, LIGHT = 0.93, 0.68, 0.4
# Floor tom, bass drum and snare in eighths. X: a main stroke. o: a lighter one that connects. Two in one column fall together.
FIGURES: dict[str, tuple[str, str, str]] = {
    "walk": ("X.o.X.o.", "X...X...", "........"),
    "answer": ("..X...X.", "X...X...", "........"),
    "engine": ("XoXoXoXo", "X...X...", "........"),
    "backbeat": ("Xo.oXo.o", "X...X...", "..X...X."),
    "wide": ("X.o...o.", "X.....X.", "....X..."),
    "turned": ("..X...X.", "..X...X.", "X...X..."),  # the riff has to say where the bar begins
    "sway": ("Xoo.oo", "X.....", "...X.."),
    "sway, no snare": ("XooXoo", "X.....", "......"),
}
# What holds back, what the verses do, and what the big sections do. A song keeps its three.
SETS = (("walk", "engine", "backbeat"), ("answer", "answer", "backbeat"), ("walk", "walk", "wide"), ("answer", "engine", "backbeat"))
HEAVY = (("walk", "wide", "wide"), ("walk", "turned", "backbeat"), ("answer", "engine", "wide"))
SWAY = (("sway, no snare", "sway", "sway"),)
# How a phrase may end, in place of its last beat: (step from there, drum, force). An empty one is a rest that everybody hears.
TURNS: tuple[tuple[tuple[int, str, float], ...], ...] = (
    ((0, "snare", .7), (2, "tom", .8), (3, "tom", .6)), ((0, "mid", .7), (2, "tom", .86)), (), ((0, "snare", .62), (1, "snare", .5), (2, "tom", .78), (3, "tom", .86)))


def floor(spec: dict[str, Any]) -> bool:
    return spec.get("groove") == FLOOR


def settings(base: dict[str, Any]) -> dict[str, Any]:
    """What a band changes to play on the floor tom: this kit, all of its drums from early on, and nothing made of metal."""
    return {"drummer": True, "cast": {**base.get("cast", {}), "kick": ["Rock kick"], "snare": ["Rock snare 1"], "perc": [CYMBALS_AND_TOMS]},
            "drums": {"kick": 0.2, "perc": 0.2, "snare": 0.45, "hat": 2}, "use_drums": True,
            "recorded": {**base.get("recorded", {}), "kick": [1], "snare": [1], "perc": [1]},
            "layers": {**base.get("layers", {}), "kick": 1, "snare": 1, "perc": 1},
            "levels": {**base["levels"], "kick": -19.5, "snare": -20.5, "perc": -20}}


def plays(score: Score) -> bool:
    """Whether a kit with toms and cymbals sits in this band."""
    return floor(score.spec) or CYMBALS_AND_TOMS in score.base.get("cast", {}).get("perc", ())


def _figures(score: Score) -> tuple[str, str, str]:
    from .compose import chance
    options = SWAY if score.spec["meter"] == "6/8" else HEAVY if score.spec.get("guitar") == "metal" else SETS
    return chance(score.spec, "groove", "floor tom").choice(options)


def figure(score: Score, section: Section) -> str:
    calm, usual, big = _figures(score)
    return calm if section.energy < 0.45 or section.kind in ("intro", "break", "outro") else big if section.energy >= 0.8 or section.kind in ("chorus", "peak") else usual


def kicks(score: Score) -> tuple[int, ...]:
    """The bass drum of the verses, in steps, for a bass that wants to land with it."""
    return tuple(i * 2 for i, mark in enumerate(FIGURES[_figures(score)[1]][1]) if mark != ".")


def _wanted(score: Score, part: str) -> bool:
    return score.spec["drums"] and part not in score.spec["without"]


def _low(score: Score) -> None:
    """The whole kit, on its drums alone."""
    from .compose import Note, chance
    steps = score.meter.steps
    song = chance(score.spec, "drums", "turns")
    turns = song.sample(TURNS, 2)
    made: dict[str, dict[str, list[Note]]] = {"kick": {}, "snare": {}, "perc": {}}
    for section in score.sections:
        name, last = figure(score, section), section is score.sections[-1] and not score.seamless
        rows: dict[str, list[Note]] = {p: [] for p in made}
        big = section.energy >= 0.8 or section.kind in ("chorus", "peak")
        for bar in range(section.bars):
            at = bar * steps
            if last and bar == section.bars - 1:  # one low stroke, and the skin rings out
                rows["kick"].append(Note(at, 1, 36, HARD))
                rows["perc"].append(Note(at, 4, TOM, HARD))
                continue
            ends = bar == section.bars - 1 or bar % 8 == 7
            stop = steps - 4 if ends and not last else steps
            for part, key, marks in zip(("perc", "kick", "snare"), (TOM, 36, 60), FIGURES[name]):
                for i, mark in enumerate(marks):
                    if mark == "." or i * 2 >= stop:
                        continue
                    first = i * 2 in (0, steps // 2)
                    accent = LIGHT if mark == "o" else HARD if first or part == "snare" else USUAL + 0.15
                    rows[part].append(Note(at + i * 2, 1, key, accent if big or mark == "o" else accent - 0.08))
            if stop < steps:
                for step, drum, force in turns[section.bars > 4 and bar != section.bars - 1]:
                    rows["snare" if drum == "snare" else "perc"].append(Note(at + stop + step, 1, {"snare": 60, "mid": MID}.get(drum, TOM), force if big else force - 0.08))
        for part in ("kick", "perc"):  # whoever keeps the time is there from the first bar
            if part in section.enters:
                section.enters[part] = 0
        for part, notes in rows.items():
            if part in section.enters and _wanted(score, part) and notes:
                made[part][section.id] = sorted(notes, key=lambda n: n.step)
    for part in ("kick", "snare", "perc", "hat"):
        score.parts.pop(part, None)
    score.parts.update({p: v for p, v in made.items() if v})


def _opened(score: Score, section: Section) -> bool:
    return section.energy >= 0.8 or section.kind in ("chorus", "peak")


def _cymbals(score: Score) -> None:
    """Crashes where something begins, a wider time in the big sections, and toms at the end of a fill."""
    from .compose import Note, chance
    steps, song = score.meter.steps, chance(score.spec, "drums", "cymbals")
    metal, struck = score.spec.get("guitar") == "metal", "hat" not in score.spec["without"]  # who wants no hats wants no cymbals
    wide = song.choices(("loose", "ride", "crash"), (2, 1, 3) if metal else (4, 3, 1))[0]
    again, before = song.random() < 0.6, None
    made: dict[str, list[Note]] = {}
    for section in score.sections:
        rows, hats = [], score.parts.get("hat", {}).get(section.id)
        opened = _opened(score, section)
        if hats and opened:
            if wide == "loose":
                for n in hats:
                    n.pitch, n.accent = LOOSE, 0.72 if n.step % 4 == 0 else 0.46
                hats[:] = [n for n in hats if n.step % 2 == 0]
            else:
                every = 4 if wide == "crash" else 2
                bell = wide == "ride" and metal
                rows += [Note(n.step, 1, CRASH if wide == "crash" else BELL if bell and n.step % 4 == 0 else RIDE, 0.6 if n.step % 4 == 0 else 0.4) for n in hats if n.step % every == 0]
                hats.clear()
        starts = []
        if before is not None and section.energy >= 0.45 and (opened or section.energy >= before.energy + 0.1 or _opened(score, before)):
            starts.append(0)
        if opened and again and section.bars >= 8:
            starts += range(4 * steps, section.bars * steps, 4 * steps) if section.bars == 8 else range(8 * steps, section.bars * steps, 8 * steps)
        for step in starts if struck else ():
            key = CHINA if metal and step else CRASH
            rows = [n for n in rows if n.step != step] + [Note(step, 4, key, 0.86 if opened else 0.74)]
            if hats:  # one hand is on the crash
                hats[:] = [n for n in hats if n.step != step]
        rows += _down_the_toms(score, section)
        if rows and "kick" in section.enters:
            made[section.id] = sorted(rows, key=lambda n: n.step)
            section.enters.setdefault("perc", section.enters["kick"])
        before = section
    if made and _wanted(score, "perc"):
        score.parts["perc"] = made


def _down_the_toms(score: Score, section: Section) -> list[Note]:
    """The end of a fill leaves the snare and walks down to the floor tom, so that the next bar is the lowest and loudest thing yet."""
    from .compose import Note
    snare, steps = score.parts.get("snare", {}).get(section.id), score.meter.steps
    if not snare or section is score.sections[-1]:
        return []
    first = (section.bars - 1) * steps + steps - 4
    run = [n for n in snare if n.step > first and n.step < first + 4]
    if len(run) < 3 or any(n.pitch != 60 for n in run):
        return []
    snare[:] = [n for n in snare if n not in run]
    walked = [n for n in run if n.step == int(n.step)]  # sticks can roll on a snare, and hardly on a loose tom
    return [Note(n.step, 1, {0: HIGH, 1: MID, 2: TOM}[min(2, i)], min(0.95, max(n.accent, 0.5) + 0.1 * i)) for i, n in enumerate(walked)]


def write(score: Score) -> None:
    if floor(score.spec):
        _low(score)
    elif plays(score) and score.spec["meter"] == "4/4":
        _cymbals(score)
