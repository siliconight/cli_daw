"""The tune: one small idea that a listener can recognize, and phrases that go somewhere with it.

An idea is a gesture with a feeling: a sigh that falls, a call that reaches up, a note that circles. It has a
simple rhythm and lands on a held note. Every phrase says it, says it again a little higher or lower, builds to
one high point, and comes to rest. Nothing is decoration, and every rest is meant.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from .theory import Chord, Key, chord_scale, nearest, step_from

if TYPE_CHECKING:
    from .compose import Meter, Note, Score, Section, Spec

Shape = list[tuple[int, int, int]]  # start, length and scale steps from the first note

# Rhythms for one bar that can be sung, as (start, length) in sixteenths.
CALM = (((0, 6), (6, 2), (8, 8)), ((0, 4), (4, 4), (8, 8)), ((4, 4), (8, 8)), ((0, 12), (12, 4)), ((0, 3), (3, 3), (6, 10)),
        ((4, 2), (6, 2), (8, 8)), ((0, 8), (8, 4), (12, 4)), ((2, 2), (4, 4), (8, 8)), ((0, 6), (6, 6), (12, 4)))
MOVING = (((0, 3), (3, 3), (6, 6), (12, 4)), ((2, 2), (4, 4), (8, 4), (12, 4)), ((0, 4), (4, 2), (6, 2), (8, 6)),
          ((0, 2), (2, 2), (4, 4), (8, 6)), ((4, 2), (6, 2), (8, 4), (12, 4)), ((0, 6), (6, 2), (8, 4), (12, 4)),
          ((0, 3), (3, 3), (6, 2), (8, 6)), ((0, 4), (4, 4), (8, 4), (12, 4)))
THREES = (((0, 4), (4, 4), (8, 4)), ((0, 6), (6, 2), (8, 4)), ((0, 8), (8, 4)), ((0, 6), (6, 6)), ((4, 4), (8, 4)),
          ((0, 2), (2, 2), (4, 8)), ((0, 4), (4, 2), (6, 6)), ((0, 6), (6, 4), (10, 2)))
# Lines by feeling, in scale steps. The last number is the held note the idea lands on. A reach is followed by
# steps back, because that is what makes it sound like longing and not like a jump.
GESTURES: dict[str, dict[int, tuple[tuple[int, ...], ...]]] = {
    "falling": {3: ((0, -1, -2), (0, 4, 3), (0, 2, 1), (0, 1, -1)),
                4: ((0, 1, 0, -1), (0, 0, -1, -2), (0, 4, 3, 2), (0, 5, 4, 2), (0, -1, 0, -2), (0, 2, 1, -1)),
                5: ((0, 0, 1, 0, -1), (0, 4, 3, 2, 1), (0, 2, 1, 0, -1), (0, -1, -2, -1, -2), (0, 5, 4, 3, 2), (0, 1, 0, -1, -2))},
    "rising": {3: ((0, 1, 2), (0, 2, 4), (0, 4, 5), (0, -1, 2)),
               4: ((0, 1, 2, 4), (0, 0, 1, 2), (0, 2, 3, 4), (0, -1, 0, 2), (0, 4, 3, 4), (0, 1, 0, 2)),
               5: ((0, 0, 1, 2, 4), (0, 2, 1, 2, 4), (0, 1, 2, 3, 4), (0, -1, 0, 2, 3), (0, 4, 3, 2, 4), (0, 1, 2, 1, 2))},
    "open": {3: ((0, 2, 1), (0, 4, 2), (0, 1, 0), (0, 4, 3)),
             4: ((0, 2, 4, 3), (0, 1, 0, 2), (0, -1, 1, 0), (0, 4, 3, 1), (0, 2, 1, 2), (0, 1, 2, 1)),
             5: ((0, 1, 2, 4, 3), (0, 2, 4, 3, 1), (0, 1, 0, -1, 0), (0, 2, 1, 3, 2), (0, 4, 3, 1, 2), (0, 0, 2, 1, 0))},
    "circling": {3: ((0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 1, -1)),
                 4: ((0, 0, 0, 1), (0, 1, 0, -1), (0, 1, 0, 2), (0, -1, 0, 1), (0, 0, 1, 0), (0, 1, -1, 0)),
                 5: ((0, 0, 1, 0, -1), (0, 1, 0, 1, 2), (0, -1, 0, -1, 1), (0, 0, 0, 1, 0), (0, 1, 0, -1, 0), (0, 1, 2, 1, 0))}}
FEELINGS = {"sad": "falling", "melancholic": "falling", "cold": "falling", "nostalgic": "falling", "hopeful": "rising", "bright": "rising",
            "energetic": "rising", "aggressive": "circling", "tense": "circling", "unsettling": "circling", "dark": "circling", "gritty": "circling"}

# What each two bars of a phrase do, for phrases of one to four such units.
PHRASES: dict[str, dict[int, tuple[str | None, ...]]] = {
    "full": {1: ("statement",), 2: ("statement", "cadence"), 3: ("statement", "sequence", "cadence"),
             4: ("statement", "sequence", "build", "cadence")},
    "sparse": {1: ("statement",), 2: ("statement", "cadence"), 3: ("statement", None, "cadence"), 4: ("statement", None, "question", "cadence")},
    "fragment": {1: ("fragment",), 2: ("fragment", "cadence"), 3: ("fragment", None, "cadence"), 4: ("fragment", None, "build", "cadence")}}

PERIOD = ("statement", "question", "statement", "cadence")  # asks, then answers: for sections that tell


def feeling(spec: Spec, rng: Any) -> str:
    felt = [FEELINGS[m] for m in spec["mood"] if m in FEELINGS]
    return felt[0] if felt and rng.random() < 0.75 else "open"


AGAINST = {"falling": "rising", "rising": "falling", "open": "circling", "circling": "rising"}


def write_motif(spec: Spec, meter: Meter, density: float, letter: str = "", against: bool = False) -> Shape:
    """The song's idea: a rhythm of one bar, a gesture that fits the mood, and a held note to land on."""
    if "motif" in spec:
        return [(round(m[0] * 4), max(1, round(m[1] * 4)), -m[2] if against else m[2]) for m in spec["motif"]]
    from .compose import chance
    rng, steps = chance(spec, "melody", "idea", *letter), meter.steps
    rhythm = rng.choice(THREES if steps == 12 else CALM if spec.get("purpose") != "dance" and (density < 0.45 or rng.random() < 0.35) else MOVING)
    rhythm = [(a, min(n, steps - a)) for a, n in rhythm if a < steps - 1]
    mood = feeling(spec, rng)
    line = rng.choice(GESTURES[AGAINST[mood] if against else mood][len(rhythm) + 1]) if len(rhythm) > 1 else (0, -1)
    landing = (steps, rng.choice([n for n in (6, 8, 10) if n <= steps - 4] or [steps // 2]))
    return [(a, n, d) for (a, n), d in zip([*rhythm, landing], line)]


def _head(motif: Shape, steps: int) -> Shape:
    """The part of the idea in its first bar, without the note it lands on."""
    return [m for m in motif if m[0] < steps] or motif[:1]


def _way(a: int, b: int) -> int:
    return (b > a) - (b < a)


def rubs(pitch: int, chord: Chord, key: Key) -> bool:
    """Outside the scale, or right on top of a chord note: the only notes that sound wrong when held."""
    return pitch % 12 not in chord.tones and (pitch % 12 not in chord_scale(chord, key) or (pitch - 1) % 12 in chord.tones)


def _sing(shape: Shape, begin: int, base: int, offset: int, section: Section, score: Score, again: int | None = None) -> list[Note]:
    """Put a shape on the chords. Felt notes belong to the chord, and among the fits that allow, the one
    that keeps the line wins: what rose still rises, what stayed still stays. When the same notes will
    be heard `again` over other chords, they have to be at home in both."""
    from .compose import Note
    meter = score.meter
    room = section.bars * meter.steps
    shape = [(a, min(n, room - begin - a), d) for a, n, d in shape if begin + a < room - 1]
    best: tuple[float, list[int]] = (float("inf"), [])
    for shift in (0, 1, -1):
        paths: list[tuple[float, list[int]]] = [(0.5 * abs(shift), [])]
        for i, (a, n, d) in enumerate(shape):
            chord, _ = section.chord((begin + a) / meter.steps)
            ideal = step_from(base, offset + shift + d, chord_scale(chord, score.key))
            felt = n >= 4 or meter.weight(a) >= 0.8
            options = [p for p in range(ideal - 5, ideal + 6) if p % 12 in chord.tones] if felt else [step_from(ideal, by, chord_scale(chord, score.key)) for by in (0, 1, -1)]
            if again is not None and felt:
                later, _ = section.chord((again + a) / meter.steps)
                options = [p for p in options if not rubs(p, later, score.key)] or options
            grown = []
            for cost, line in paths:
                for pitch in options:
                    more = 0.4 * abs(pitch - ideal)
                    if line:
                        before = shape[i - 1][2]
                        more += 6 * (_way(line[-1], pitch) != _way(before, d))
                        more += 0.3 * max(0, abs(pitch - line[-1]) - 2 * abs(d - before))  # a step stays small
                    grown.append((cost + more, [*line, pitch]))
            paths = sorted(grown)[:24]
        best = min(best, paths[0])
    return [Note(begin + a, n, pitch, 0.4 + 0.6 * (i == 0 or i == len(shape) - 1 or n >= 6)) for i, ((a, n, _), pitch) in enumerate(zip(shape, best[1]))]


def _lean(notes: list[Note], section: Section, score: Score) -> list[Note]:
    """Tension and release in one breath: the last note is first held one step too high, then gives way."""
    from .compose import Note
    last = notes[-1]
    chord, _ = section.chord(last.step / score.meter.steps)
    above = step_from(last.pitch, 1, chord_scale(chord, score.key))
    if last.length < 8 or above % 12 in chord.tones or above - last.pitch > 2:
        return notes
    return [*notes[:-1], Note(last.step, 3, above, 1.0), Note(last.step + 3, last.length - 3, last.pitch, 0.4)]


def write_melody(score: Score) -> None:
    from .compose import Note, _hold_over_chords, chance
    spec, meter, lead = score.spec, score.meter, {}
    steps = meter.steps
    sung = [s for s in score.sections if "lead" in s.enters]
    tune = [s for s in sung if s.theme != "echo"]
    first = score.sections[0]
    if tune and len(tune) < 2 and first not in tune and "sections" not in spec and first.bars >= 4:
        first.theme, first.enters["lead"] = "hint", 0  # the idea is heard at the start, alone, so that its return means something
        sung.insert(0, first)
    rng = chance(spec, "melody", "direction")
    mood = feeling(spec, chance(spec, "melody", "idea"))
    asks, stays = rng.random() < 0.5, rng.random() < 0.65
    lift = -1 if mood == "falling" and rng.random() < 0.7 else 1  # the second time, the idea sinks or climbs
    if spec.get("shape") != "through":  # an idea that argues with the first one, so that its return means more
        told = tune[:1]
        score.challenged = {s.id for s in tune if s.kind in ("bridge", "development") and s not in told}
        if score.challenged:
            score.motifs["contrast"] = write_motif(spec, meter, spec["density"], "contrast", against=True)
    for section in sung:
        motif = score.idea(section)
        head, middle = _head(motif, steps), (max(m[2] for m in motif) + min(m[2] for m in motif)) / 2
        opening = next(s for s in score.sections if s.harmony == section.harmony).chords[0][2]
        # One place to start from, the same for every section with these chords. It leaves the line room on both sides.
        base = nearest(72 - 1.7 * middle, opening.tones[1:3] or opening.tones, 60, 79)
        units, notes = (section.bars + 1) // 2, []
        for block in range(0, units, 4):
            size = min(4, units - block)
            if section.theme == "echo":
                plan: tuple[str | None, ...] = ("augmentation",) if not block else ()
            elif section.theme == "hint":
                plan = (("statement",) if section.bars < 8 else (None, "statement")) if not block else ()
            else:
                plan = PHRASES["full" if section.id in score.challenged else section.theme][size]
                if size == 4 and section.theme == "full" and asks and section.kind not in ("peak", "chorus") and not section.tune:
                    plan = PERIOD
            last, higher = block + size >= units, 1 if block or section.kind == "peak" and not section.tune else 0
            if stays and plan[:2] == ("statement", "sequence"):  # the tune holds its ground while the chords move under it
                plan = ("statement", "same", *plan[2:])
            for i, how in enumerate(plan):
                if how is None:
                    continue
                begin = (block + i) * 2 * steps
                if not score.history and how == "fragment":
                    how = "statement"  # the idea is heard whole before it is taken apart
                if how == "statement" and plan[i + 1:i + 2] == ("same",):
                    made = _sing(motif, begin, base, 0, section, score, again=begin + 2 * steps)
                elif how == "same":
                    before = [n for n in notes if n.step >= begin - 2 * steps]
                    made = [Note(n.step + 2 * steps, n.length, n.pitch, n.accent) for n in before]
                    if any(n.length >= 4 and rubs(n.pitch, section.chord(n.step / steps)[0], score.key) for n in made):
                        how, made = "sequence", _sing(motif, begin, base, lift, section, score)  # these chords do not allow it
                elif how in ("statement", "sequence"):
                    made = _sing(motif, begin, base, lift if how == "sequence" else 0, section, score)
                elif how == "fragment":
                    made = _sing(head, begin, base, 0, section, score)
                elif how == "build":  # the head twice, climbing: the second one holds the highest note of the phrase
                    up = 1 + higher
                    made = _sing(head, begin, base, up, section, score) + _sing(head, begin + steps, base, up + 2, section, score)
                elif how == "question":  # the same beginning, left hanging above where it started
                    made = _sing([*head, (steps, steps // 2, max(3, head[-1][2] + 1))], begin, base, 0, section, score)
                elif how == "augmentation":
                    slow = [(2 * a, 2 * n, d) for a, n, d in head]
                    made = _sing(slow, begin, base, 0, section, score)
                else:  # come down by step and rest: open the first time, home at the end
                    a, n, _ = head[0]
                    fall = [(a, n, 2), *((b, m, 1) for b, m, _ in head[1:2]), (steps, max(4, steps - 4), 0)]
                    made = _sing(fall, begin, base, 0, section, score)
                    if last and made and made[-1].step >= begin + steps:
                        chord, _ = section.chord(made[-1].step / steps)
                        made[-1].pitch = nearest(made[-1].pitch, chord.tones[:2], made[-1].pitch - 5, made[-1].pitch + 4)
                    if section.energy >= 0.5 and spec.get("purpose") != "background":
                        made = _lean(made, section, score)
                notes += made
                score.history.append({"section": section.id, "bar": section.start + begin // steps + 1, "change": how})
        lead[section.id] = _hold_over_chords(notes, section, meter)
    score.parts["lead"] = lead


def problems(score: Score) -> list[str]:
    """What the bare tune still lacks. Checked before anything is built around it."""
    spec, lead = score.spec, score.parts.get("lead", {})
    if "lead" in spec["without"] or "sections" in spec or not any(lead.values()):
        return []
    found, peak = [], next((i for i, s in enumerate(score.sections) if s.kind == "peak"), None)
    told = [h["section"] for h in score.history if h["change"] in ("statement", "sequence", "same") and h["section"] not in score.challenged]
    if len(told) < 2:
        found.append("The idea is told only once.")
    if peak:
        if not any(s.id in told for s in score.sections[:peak]):
            found.append("The idea is first heard at the peak.")
        def top(section: Section) -> int:
            until = score.turn.hold * score.meter.steps if score.turn and score.turn.section == section.id else section.bars * score.meter.steps
            return max((n.pitch - (section.shift if score.raised else 0) for n in lead.get(section.id, []) if n.step < until), default=0)
        if spec.get("purpose") != "background" and top(score.sections[peak]) < max(top(s) for s in score.sections[:peak]):
            found.append("The highest note comes before the peak.")
    return found
