"""Writes original music from a CompositionSpec. The same spec always gives the same notes.

The whole form is planned first. One harmony, one motif and one groove are then developed across
the sections. Nothing is copied: every note comes from the rules here and the spec's seeds.
"""

from __future__ import annotations

import hashlib
import json
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .errors import DawError
from .song import check_shape
from .theory import Chord, Key, chord_at, chord_scale, nearest, parse_chord, parse_key, step_from, voicing

VERSION = 3  # songs from another version cannot be rewritten one layer at a time
STEP = 240  # ticks in a sixteenth note
TEMPLATES = Path(__file__).parent / "templates"
LAYERS = ("form", "harmony", "melody", "bass", "groove", "drums", "keys", "texture", "sounds")
DRUMS = ("kick", "snare", "hat", "perc")
# Which seed each part listens to. Changing one leaves the others exactly as they were.
PARTS_OF = {"harmony": ("pad", "texture", "keys", "bass", "lead", "counter"), "melody": ("lead", "counter"),
            "bass": ("bass",), "drums": DRUMS, "keys": ("keys",), "texture": ("texture",)}

Spec = dict[str, Any]


@dataclass(frozen=True)
class Groove:
    """A named drum feel in 4/4. Steps are sixteenths. The kick has two bars, so it answers itself."""
    kick: tuple[tuple[int, ...], tuple[int, ...]]
    snare: tuple[int, ...] = (4, 12)
    hats: int = 2  # steps between hats
    offbeats: bool = False  # hats only between the beats
    ghosts: float = 0.0  # chance of each quiet extra snare


# Starting points drawn from living traditions: boom-bap from New York hip-hop, one-drop from
# Jamaican reggae, funk from African American funk and soul, two-step from UK garage.
GROOVES = {
    "backbeat": Groove(((0, 8), (0, 8, 10))),
    "boom-bap": Groove(((0, 6, 8), (0, 6, 8, 15)), ghosts=0.25),
    "half-time": Groove(((0, 6), (0, 3, 10)), snare=(8,), ghosts=0.35),
    "one-drop": Groove(((8,), (8,)), snare=(8,), offbeats=True, ghosts=0.15),
    "funk": Groove(((0, 6, 11), (0, 2, 10)), hats=1, ghosts=0.55),
    "two-step": Groove(((0, 10), (0, 6, 10))),
}


def template(name: str) -> dict[str, Any]:
    known = sorted(p.stem for p in TEMPLATES.glob("*.json"))
    if name not in known:
        raise DawError("template_unknown", f"There is no '{name}' template.", f"Choose from: {', '.join(known)}.")
    return json.loads((TEMPLATES / f"{name}.json").read_text(encoding="utf-8"))


def chance(spec: Spec, layer: str, *where: object) -> random.Random:
    """Random choices for one layer in one place, independent of every other."""
    seed = spec.get("seeds", {}).get(layer, spec["seed"])
    text = "/".join(map(str, (1, spec["template"], seed, layer, *where)))
    return random.Random(int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big"))


def complete(wishes: Spec) -> Spec:
    """Fill in everything the wishes leave open, so the finished spec says exactly what was made."""
    base = template(wishes.get("template", "ambient"))
    spec: Spec = {"schema_version": 1, "template": base["id"], "seed": 1, "mood": [], "avoid": [], "without": [],
                  "variation": 0.5, **wishes}
    pick = chance(spec, "form", "defaults")
    low, high = base["bpm"]
    spec.setdefault("bpm", pick.randint(low, high))
    spec.setdefault("meter", base["meter"])
    tonic, mode = pick.choice(("C", "D", "E", "F", "G", "A", "B")), pick.choice(base["modes"])
    if any(m in ("melancholic", "dark", "unsettling", "tense") for m in spec["mood"]) and mode in ("major", "lydian"):
        mode = "minor"
    if any(m in ("hopeful", "bright") for m in spec["mood"]) and "major" in base["modes"]:
        mode = "major"
    spec.setdefault("key", f"{tonic} {mode}")
    options = base["grooves"] if spec["meter"] == "4/4" else {base["groove"]: 1}
    spec.setdefault("groove", chance(spec, "groove", "style").choices(list(options), list(options.values()))[0])
    if spec["groove"] in GROOVES and spec["meter"] != "4/4":
        raise DawError("invalid_music", f"The {spec['groove']} groove needs 4/4.", "Leave out the groove or the meter.")
    if spec["meter"] in ("5/8", "7/8"):  # where the long pulse falls
        shapes = ([2, 3], [3, 2]) if spec["meter"] == "5/8" else ([2, 2, 3], [3, 2, 2], [2, 3, 2])
        spec.setdefault("grouping", chance(spec, "form", "grouping").choice(shapes))
    if "progression" in spec and "key" not in wishes:
        first = parse_chord(spec["progression"][0])
        spec["key"] = f"{spec['progression'][0][:1 + (spec['progression'][0][1:2] in ('#', 'b'))]} " \
                      f"{'minor' if 3 in {(t - first.root) % 12 for t in first.tones} else 'major'}"
    if "sections" not in spec and "bars" not in spec:
        spec.setdefault("minutes", 3)
    if not base["use_drums"] and "drums" not in spec:
        spec["drums"] = False
    spec.setdefault("drums", True)
    spec.setdefault("density", base["density"])
    spec["performance"] = {"schema_version": 1, "style": "expressive", "swing": base["swing"], "feel": base["feel"],
                           "humanize": 0.5, **spec.get("performance", {})}
    check_shape(spec, "composition_spec")
    parse_key(spec["key"])
    return spec


@dataclass
class Meter:
    numerator: int
    denominator: int
    grouping: list[int] | None = None  # eighths in each pulse
    steps: int = field(init=False)
    groups: list[int] = field(init=False)  # where each pulse starts, in sixteenths
    backbeats: list[int] = field(init=False)

    def __post_init__(self) -> None:
        n, d = self.numerator, self.denominator
        if d not in (4, 8) or not 2 <= n <= 15:
            raise DawError("invalid_meter", f"The composer cannot write in {n}/{d} yet.", "Try 4/4, 3/4, 5/4, 6/8 or 7/8.")
        if self.grouping:
            sizes = [2 * g for g in self.grouping]
            if sum(sizes) * d != 16 * n:
                raise DawError("invalid_meter", f"The grouping does not fill a bar of {n}/{d}.", "For 7/8, try [2, 2, 3].")
        elif d == 4:
            sizes = [4] * n
        elif n % 3 == 0:
            sizes = [6] * (n // 3)
        else:  # twos, with a three at the end: 7/8 is 2+2+3
            sizes = [4] * ((n - 3) // 2) + [6] if n % 2 else [4] * (n // 2)
        self.steps = sum(sizes)
        self.groups = [sum(sizes[:i]) for i in range(len(sizes))]
        last = len(sizes) - 1
        self.backbeats = [self.groups[i] for i in (range(1, last + 1, 2) if last % 2 else range(2, last + 1, 2))]

    def weight(self, step: int) -> float:
        step %= self.steps
        if step == 0:
            return 1.0
        return 0.8 if step in self.groups else 0.55 if step % 2 == 0 else 0.35


@dataclass
class Note:
    """A written note, before it is performed. Steps are sixteenths from the start of the section."""
    step: float
    length: float
    pitch: int
    accent: float = 0.5


@dataclass
class Section:
    id: str
    name: str
    kind: str
    bars: int
    energy: float
    harmony: str
    theme: str
    start: int = 0
    chords: list[tuple[int, int, Chord]] = field(default_factory=list)  # bar, length in bars, chord
    voicings: list[list[int]] = field(default_factory=list)
    enters: dict[str, int] = field(default_factory=dict)  # part: first bar, counted from 0

    def chord(self, bar: float) -> tuple[Chord, list[int]]:
        i = max(i for i, c in enumerate(self.chords) if c[0] <= bar)
        return self.chords[i][2], self.voicings[i]


@dataclass
class Score:
    spec: Spec
    base: dict[str, Any]
    key: Key
    meter: Meter
    sections: list[Section]
    motif: list[tuple[int, int, int]]
    history: list[dict[str, Any]] = field(default_factory=list)
    parts: dict[str, dict[str, list[Note]]] = field(default_factory=dict)  # part, section, notes

    @property
    def bars(self) -> int:
        return sum(s.bars for s in self.sections)


# ---------------------------------------------------------------- form

def plan_form(spec: Spec, base: dict[str, Any], meter: Meter) -> list[Section]:
    if "sections" in spec:
        made = [Section(s["id"], s.get("name", s["id"].capitalize()), s.get("kind", "verse"), s["bars"], s["energy"],
                        s.get("harmony", "A"), s.get("theme", "full" if s["energy"] > 0.6 else "none"))
                for s in spec["sections"]]
    else:
        bars = spec.get("bars") or max(20, round(spec["minutes"] * spec["bpm"] * 4 / meter.steps / 4) * 4)
        shapes = list(base["sections"])
        while len(shapes) > 3 and len(shapes) * 6 > bars or len(shapes) * 4 > bars:  # a short piece has fewer sections, and keeps its start, peak and end
            shapes.remove(min((s for s in shapes if s["kind"] not in ("intro", "peak", "outro")),
                              key=lambda s: s["share"], default=shapes[0]))
        units, whole = max(len(shapes), bars // 4), sum(s["share"] for s in shapes)
        ideal = [s["share"] / whole * units for s in shapes]
        sizes = [max(1, int(i)) for i in ideal]
        while sum(sizes) != units:  # hand out what rounding left over, fairly
            grow = sum(sizes) < units
            i = max(range(len(sizes)), key=lambda i: ((ideal[i] - sizes[i]) * (1 if grow else -1), -i)
                    if grow or sizes[i] > 1 else (-99, 0))
            sizes[i] += 1 if grow else -1
        lengths = [4 * n for n in sizes]
        lengths[-1] += bars - sum(lengths)
        made = [Section(s["kind"], s["name"], s["kind"], n, s["energy"], s["harmony"], s["theme"])
                for s, n in zip(shapes, lengths)]
    at = 0
    for section in made:
        section.start, at = at, at + section.bars
    if len({s.id for s in made}) != len(made):
        raise DawError("invalid_music", "Two sections have the same ID.")
    seen: set[str] = set()
    thresholds = {**base["parts"], **(base["drums"] if spec["drums"] else {})}
    if spec["drums"] and not base["use_drums"]:
        thresholds["snare"] = 0.75
    for section in made:
        rng = chance(spec, "form", section.id)
        fresh = [p for p, level in thresholds.items() if p not in spec["without"] and section.energy >= level]
        for part in fresh:
            wait = 0
            if part not in seen and section.bars >= 8 and part not in ("pad", "lead") and section.start:
                # New parts arrive one after another, so the section keeps growing.
                wait = {"hat": 0, "kick": 0 if section.bars < 12 else 4, "bass": 0, "snare": 4, "perc": 4,
                        "keys": 0, "texture": 4, "counter": 4}.get(part, 0)
            if part == "keys" and not section.start:
                wait = min(section.bars // 2, 2 + 2 * rng.randint(0, 1))
            if part == "texture" and section.energy > 0.7 and rng.random() < 0.3 and part in seen:
                continue
            section.enters[part] = wait
        if section.theme == "none":
            section.enters.pop("lead", None)
            section.enters.pop("counter", None)
        elif section.theme in ("sparse", "fragment") and "lead" in section.enters and "counter" not in spec["without"] \
                and "counter" in base["parts"]:
            section.enters["counter"] = 0  # a second instrument answers where the lead leaves room
        elif section.theme == "echo" and "lead" not in spec["without"] and "lead" in seen:
            section.enters["lead"] = 0
        seen |= set(section.enters)
    return made


# ---------------------------------------------------------------- harmony

# A song is built on two loops of four chords. Each number is steps above the key note. The home
# loop (A) starts on the key chord. The away loop (B) starts somewhere else. In the four modes
# that have a color of their own, every home loop holds the chord that shows it.
LOOPS: dict[str, dict[str, tuple[tuple[int, ...], ...]]] = {
    "minor": {"A": ((0, 8, 3, 10), (0, 10, 8, 10), (0, 5, 8, 10), (0, 3, 10, 8), (0, 8, 5, 7), (0, 10, 5, 8), (0, 3, 8, 10), (0, 5, 3, 10),
                    (0, 3, 5, 8), (0, 5, 10, 3), (0, 8, 0, 10), (0, 7, 8, 5), (0, 8, 10, 7), (0, 10, 3, 5)),
              "B": ((8, 3, 10, 0), (5, 8, 0, 10), (8, 10, 0, 3), (5, 0, 8, 10), (5, 10, 3, 8), (3, 10, 0, 8), (8, 10, 7, 0), (8, 5, 0, 10),
                    (3, 8, 5, 10), (5, 3, 8, 7))},
    "dorian": {"A": ((0, 5, 3, 10), (0, 5, 0, 10), (0, 3, 5, 10), (0, 5, 10, 3), (0, 2, 3, 5), (0, 7, 5, 10), (0, 10, 3, 5), (0, 5, 7, 10), (0, 10, 5, 3)),
               "B": ((3, 10, 0, 5), (5, 0, 3, 10), (3, 5, 0, 10), (10, 3, 5, 0), (7, 5, 0, 10), (10, 5, 0, 3))},
    "phrygian": {"A": ((0, 1, 0, 10), (0, 1, 10, 8), (0, 8, 1, 10), (0, 5, 1, 10), (0, 10, 8, 1), (0, 3, 1, 10), (0, 8, 10, 1), (0, 5, 8, 1)),
                 "B": ((8, 1, 0, 10), (5, 8, 1, 0), (8, 10, 0, 1), (5, 0, 1, 10), (8, 3, 1, 0), (10, 8, 1, 0))},
    "major": {"A": ((0, 7, 9, 5), (0, 9, 5, 7), (0, 5, 9, 7), (0, 4, 5, 7), (0, 2, 5, 7), (0, 9, 2, 7), (0, 5, 2, 7), (0, 4, 9, 5), (0, 5, 0, 7),
                    (0, 2, 9, 5), (0, 7, 2, 5)),
              "B": ((9, 5, 0, 7), (5, 7, 0, 9), (5, 0, 2, 7), (2, 7, 0, 9), (5, 4, 2, 7), (2, 5, 0, 7), (9, 7, 5, 0), (5, 0, 7, 9), (9, 2, 5, 7))},
    "lydian": {"A": ((0, 2, 9, 7), (0, 2, 0, 7), (0, 4, 2, 7), (0, 7, 2, 9), (0, 9, 2, 4), (0, 4, 9, 2), (0, 2, 4, 7)),
               "B": ((9, 2, 0, 7), (4, 2, 0, 7), (7, 2, 9, 0), (4, 9, 2, 0), (7, 0, 2, 4))},
    "mixolydian": {"A": ((0, 10, 5, 7), (0, 10, 0, 5), (0, 5, 10, 5), (0, 7, 10, 5), (0, 9, 10, 5), (0, 2, 10, 5), (0, 10, 2, 7), (0, 5, 7, 10)),
                   "B": ((5, 10, 0, 7), (10, 5, 0, 7), (7, 5, 0, 10), (2, 10, 5, 0), (10, 9, 5, 0))}}
# Chord types with their weight and the moods that favor them. Only those that fit the key are used.
COLORS: tuple[tuple[str, float, tuple[str, ...]], ...] = (
    ("m9", 4, ("melancholic", "warm")), ("m7", 2.5, ("melancholic",)), ("madd9", 1.5, ("dark",)), ("m11", 0.7, ("dreamy",)),
    ("maj9", 3, ("dreamy", "nostalgic")), ("maj7", 3, ()), ("add9", 2.5, ("bright", "hopeful")), ("69", 1, ("nostalgic", "warm")),
    ("9", 0.8, ("warm",)), ("9sus4", 0.6, ("energetic",)), ("7sus4", 0.6, ("dreamy",)))
SUSPENDED = ("9sus4", "7sus4")
LEANS = {"hopeful": (3, 5), "nostalgic": (3, 9), "melancholic": (5, 9), "dark": (7, 1), "tense": (7, 1), "unsettling": (1,)}
MAX_CHORDS = 5  # different chords in one song
MAX_BORROWED = 1  # of those, chords with notes from outside the key


def _color(key: Key, steps: int, moods: set[str], leads_home: bool, rng: random.Random) -> Chord:
    """The one form that this chord has in the whole song."""
    options, weights = [], []
    for quality, weight, favored in COLORS:
        chord = chord_at(key, steps, quality)
        if set(chord.tones) <= set(key.scale) and (steps in (7, 10) or quality not in SUSPENDED):
            options.append(chord)
            weights.append(weight * (1 + 1.5 * len(set(favored) & moods)))
    if key.mode == "minor" and steps == 7 and leads_home and moods & {"tense", "dark"}:
        options.append(chord_at(key, 7, "7b9"))  # the classic pull back to a minor key chord
        weights.append(2.0)
    return rng.choices(options, weights)[0]


def write_harmony(spec: Spec, key: Key) -> dict[str, list[Chord]]:
    """Eight chords for A and B: a loop of four, then the same loop, sometimes with another last chord."""
    if given := spec.get("progression"):
        chords = [parse_chord(c) for c in given]
        turn = max(1, len(chords) // 2)  # B is the same chords from another starting point
        return {letter: [some[i % len(some)] for i in range(max(8, len(some)))]
                for letter, some in (("A", chords), ("B", chords[turn:] + chords[:turn]))}
    moods, loops = set(spec["mood"]), LOOPS[key.mode]
    leaning = {steps for mood in moods for steps in LEANS.get(mood, ())}

    def pick(options: list[tuple[int, ...]], rng: random.Random) -> tuple[int, ...]:
        return rng.choices(options, [1 + 0.5 * len(leaning & set(o)) for o in options])[0]

    home = pick(list(loops["A"]), chance(spec, "harmony", "A"))
    # The away loop brings at most one new chord, so every section belongs to the same song.
    near = [b for b in loops["B"] if len(set(b) - set(home)) <= 1] or [home[2:] + home[:2]]
    away = pick(near, chance(spec, "harmony", "B"))
    result: dict[str, list[int]] = {}
    pool = sorted({*home, *away})
    for letter, loop in (("A", home), ("B", away)):
        rng, last = chance(spec, "harmony", letter, "turn"), loop[3]
        others = [s for s in pool if s not in (0, loop[2], loop[3])]
        if others and rng.random() < 0.2 + 0.6 * spec["variation"]:
            last = rng.choice(others)
        result[letter] = [*loop, *loop[:3], last]
    colors = {}
    for steps in pool:
        after = {line[(i + 1) % 8] for line in result.values() for i, s in enumerate(line) if s == steps}
        colors[steps] = _color(key, steps, moods, after == {0}, chance(spec, "harmony", "color", steps))
    return {letter: [colors[s] for s in line] for letter, line in result.items()}


def place_harmony(score: Score, harmony: dict[str, list[Chord]]) -> None:
    """Give each section its chords, all at one pace, and connect the voices."""
    pace = score.base["bars_per_chord"]
    before: list[int] | None = None
    for section in score.sections:
        chords, at, i = harmony[section.harmony], 0, 0
        while at < section.bars:
            length = min(pace, section.bars - at)
            chord = chords[i % len(chords)]
            if section is score.sections[-1] and at + length >= section.bars:
                chord = harmony["A"][0]  # end at home
            if section.chords and section.chords[-1][2] == chord:
                section.chords[-1] = (section.chords[-1][0], section.chords[-1][1] + length, chord)
            else:
                section.chords.append((at, length, chord))
            at, i = at + length, i + 1
        lift = 3 if section.kind == "peak" else 0
        for _, _, chord in section.chords:
            before = voicing(chord, before, 50 + lift, 72 + lift, 4)
            section.voicings.append(before)


def harmony_problems(score: Score) -> list[str]:
    """What would make the chords wander. Every composed song must pass with an empty list."""
    pace, found = score.base["bars_per_chord"], []
    forms: dict[int, set[str]] = {}
    for section in score.sections:
        for bar, length, chord in section.chords:
            forms.setdefault(chord.root, set()).add(chord.name)
            if bar % pace or length % pace and bar + length != section.bars:
                found.append(f"{section.name} changes chords at another pace than the song.")
    found += [f"One chord has several forms: {', '.join(sorted(names))}." for names in forms.values() if len(names) > 1]
    if len(forms) > MAX_CHORDS:
        found.append(f"The song has {len(forms)} different chords, more than {MAX_CHORDS}.")
    borrowed = {c.name for s in score.sections for _, _, c in s.chords if not set(c.tones) <= set(score.key.scale)}
    if len(borrowed) > MAX_BORROWED:
        found.append(f"Too many chords come from outside the key: {', '.join(sorted(borrowed))}.")
    own = {s.harmony: {c.root for x in score.sections if x.harmony == s.harmony for _, _, c in x.chords} for s in score.sections}
    if "A" in own:
        found += [f"Part {k} shares too few chords with the main loop." for k, roots in own.items() if len(roots - own["A"]) > 1]
    first, last = score.sections[0].chords[0][2], score.sections[-1].chords[-1][2]
    if last.root != score.key.tonic or score.sections[0].harmony == "A" and first.root != score.key.tonic:
        found.append("The song does not start and end at home.")
    return found


# ---------------------------------------------------------------- melody

def write_motif(spec: Spec, meter: Meter, density: float) -> list[tuple[int, int, int]]:
    """A short figure to remember, as (start, length, scale steps from its first note).

    Many are tried. The best has a clear rhythm, one leap that is then filled in, and room to breathe.
    """
    if "motif" in spec:
        return [(round(m[0] * 4), max(1, round(m[1] * 4)), m[2]) for m in spec["motif"]]
    rng = chance(spec, "melody", "motif")
    lengths = [2, 3, 4, 6, 8] if density < 0.45 else [1, 2, 2, 3, 4, 6]
    best: tuple[float, list[tuple[int, int, int]]] = (-99, [])
    for _ in range(300):
        at, degree, notes = rng.choice((0, 0, 0, 2, 4 if meter.steps > 8 else 2)), 0, []
        room = round(meter.steps * rng.choice((1, 1.25, 1.5)))
        while at < room and len(notes) < 8:
            length = rng.choice(lengths)
            notes.append((at, length, degree))
            degree += rng.choice((-4, -3, -2, -1, -1, 0, 1, 1, 2, 3, 4))
            at += length
        if not 4 <= len(notes) <= 7:
            continue
        steps = [n[2] for n in notes]
        moves = [b - a for a, b in zip(steps, steps[1:])]
        kinds = {n[1] for n in notes}
        leaps = [i for i, m in enumerate(moves) if abs(m) >= 3]
        score = 2.0 if len(leaps) == 1 else -1.5 * abs(len(leaps) - 1)
        score += sum(1.2 for i in leaps if i + 1 < len(moves) and moves[i + 1] * moves[i] < 0 and abs(moves[i + 1]) <= 2)
        score += {1: -1.5, 2: 1.5, 3: 1.0}.get(len(kinds), -1)
        score -= 0.8 * moves.count(0) + 0.5 * max(0, max(steps) - min(steps) - 6)
        score += 1.2 * (notes[-1][1] >= 4)  # a figure should land somewhere
        score += 0.6 * any(meter.weight(n[0]) < 0.6 and n[1] >= 3 for n in notes)  # one syncopation
        directions = [m > 0 for m in moves if m]
        score += 0.7 * (1 <= sum(a != b for a, b in zip(directions, directions[1:])) <= 3)
        score -= 1.5 * (len(set(moves)) <= 1)
        score += rng.random() * 1.2
        if score > best[0]:
            best = score, notes
    return best[1]


CHANGES = ("statement", "sequence", "fragment", "cadence", "inversion", "augmentation", "ornament")


def change_motif(motif: list[tuple[int, int, int]], how: str, rng: random.Random) -> list[tuple[int, int, int]]:
    if how == "inversion":
        return [(a, n, -d) for a, n, d in motif]
    if how == "augmentation":
        return [(a * 2, n * 2, d) for a, n, d in motif]
    if how == "fragment":
        head = motif[:max(2, (len(motif) + 1) // 2)]
        size = head[-1][0] + head[-1][1]
        size += -size % 4
        lift = rng.choice((1, 2))
        return head + [(a + size, n, d + lift) for a, n, d in head]
    if how == "cadence":
        head = motif[:max(2, len(motif) // 2)]
        a, n, d = head[-1]
        return head + [(a + n, 8, d + rng.choice((-1, 1)))]
    if how == "ornament":
        result = []
        for i, (a, n, d) in enumerate(motif):
            following = motif[i + 1][2] if i + 1 < len(motif) else d
            if n >= 4 and abs(following - d) >= 2:
                result += [(a, n - 2, d), (a + n - 2, 2, d + (1 if following > d else -1))]
            else:
                result.append((a, n, d))
        return result
    return motif


def write_melody(score: Score) -> None:
    spec, meter = score.spec, score.meter
    lead: dict[str, list[Note]] = {}
    for section in score.sections:
        if "lead" not in section.enters:
            continue
        rng = chance(spec, "melody", section.id)
        home = 71 + (5 if section.kind == "peak" else 0) - (3 if section.theme in ("sparse", "echo") else 0)
        notes: list[Note] = []
        plans = {"full": ("statement", "sequence", "fragment", "cadence"), "sparse": ("statement", None, "sequence", "cadence"),
                 "fragment": ("fragment", None, "inversion", "cadence"), "echo": ("augmentation", None, None, None)}
        plan = plans.get(section.theme, plans["full"])
        previous = home
        for slot in range(0, section.bars, 2):
            how, block = plan[slot // 2 % 4], slot // 8
            if section.theme == "echo" and slot:
                break
            if block % 2 and how == "statement" and rng.random() < 0.35 + 0.5 * spec["variation"]:
                how = "ornament"
            elif block % 2 and how == "fragment" and rng.random() < 0.7 * spec["variation"]:
                how = "inversion"
            if how is None:
                continue
            if not score.history and how != "augmentation":
                how = "statement"  # the motif is heard whole before it is taken apart
            shape, room = change_motif(score.motif, how, rng), (min(4 if how == "augmentation" else 2, section.bars - slot)) * meter.steps
            shape = [(a, min(n, room - a), d) for a, n, d in shape if a < room - 1]
            anchor_chord, _ = section.chord(slot)
            target = home + {"statement": 0, "ornament": 0, "sequence": rng.choice((2, 4, 5)), "fragment": rng.choice((3, 5)),
                             "inversion": 4, "cadence": 0, "augmentation": 0}[how] + (2 if block % 2 else 0)
            anchor = nearest(0.7 * target + 0.3 * previous, anchor_chord.tones, home - 7, home + 12)
            for i, (a, n, d) in enumerate(shape):
                step = slot * meter.steps + a
                chord, _ = section.chord(step / meter.steps)
                pitch = step_from(anchor, d, chord_scale(chord, score.key))
                if n >= 4 or meter.weight(a) >= 0.8:
                    pitch = nearest(pitch, chord.tones)  # notes that are felt belong to the chord
                if how == "cadence" and i == len(shape) - 1:
                    pitch = nearest(pitch, chord.tones[:1] + chord.tones[-1:] if slot + 2 >= section.bars else chord.tones[1:])
                while pitch > home + 14:
                    pitch -= 12
                while pitch < home - 11:
                    pitch += 12
                if notes and abs(pitch - notes[-1].pitch) > 12:
                    pitch += 12 if pitch < notes[-1].pitch else -12
                notes.append(Note(step, n, pitch, 0.4 + 0.6 * (i == 0 or n >= 6)))
                previous = pitch
            score.history.append({"section": section.id, "bar": section.start + slot + 1, "change": how})
        lead[section.id] = _hold_over_chords(notes, section, meter)
    score.parts["lead"] = lead


def _hold_over_chords(notes: list[Note], section: Section, meter: Meter) -> list[Note]:
    """End a long note when the next chord disagrees with it, and never overlap the next note."""
    for i, note in enumerate(notes):
        for bar, _, chord in section.chords:
            change = bar * meter.steps
            if note.step < change < note.step + note.length and note.pitch % 12 not in chord.tones:
                note.length = max(1, change - note.step)
        if i + 1 < len(notes):
            note.length = max(1, min(note.length, notes[i + 1].step - note.step))
        note.length = min(note.length, section.bars * meter.steps - note.step)
    return notes


def _answers(score: Score, section: Section, lead: list[Note]) -> list[Note]:
    """The end of the motif, handed to another instrument in the two-bar gaps the lead leaves."""
    steps, notes = score.meter.steps, []
    tail = score.motif[len(score.motif) // 2:]
    for slot in range(0, section.bars - 1, 2):
        begin = slot * steps
        if any(begin <= n.step < begin + 2 * steps for n in lead):
            continue
        chord, _ = section.chord(slot)
        anchor = nearest(64, chord.tones, 57, 69)
        for a, n, d in tail:
            at = a - tail[0][0] + (score.meter.groups[1] if len(score.meter.groups) > 1 else 0)
            here, _ = section.chord(slot + at / steps)
            pitch = step_from(anchor, d - tail[0][2], chord_scale(here, score.key))
            if n >= 4:
                pitch = nearest(pitch, here.tones)
            while pitch > 71:
                pitch -= 12
            while pitch < 53:
                pitch += 12
            notes.append(Note(begin + at, n, pitch, 0.55))
        score.history.append({"section": section.id, "bar": section.start + slot + 1, "change": "answer"})
    return notes


def write_counter(score: Score) -> None:
    """A slower second voice below the lead that moves when the lead rests."""
    result: dict[str, list[Note]] = {}
    for section in score.sections:
        if "counter" not in section.enters:
            continue
        lead, notes, before = score.parts.get("lead", {}).get(section.id, []), [], 62
        if section.theme in ("sparse", "fragment") and lead:
            result[section.id] = _hold_over_chords(_answers(score, section, lead), section, score.meter)
            continue
        for bar, length, chord in section.chords:
            for part in range(length):
                at = (bar + part) * score.meter.steps
                busy = {int(n.step) for n in lead if at <= n.step < at + score.meter.steps}
                start = next((g for g in score.meter.groups[1:] if at + g not in busy), score.meter.groups[-1])
                before = nearest(before + (1 if part % 2 else -1), chord.tones[1:], 55, 69)
                notes.append(Note(at + start, score.meter.steps - start + (2 if part + 1 < length else 0), before, 0.5))
        result[section.id] = _hold_over_chords(notes, section, score.meter)
    score.parts["counter"] = result


# ---------------------------------------------------------------- accompaniment

def write_pad(score: Score) -> None:
    steps, result = score.meter.steps, {}
    for section in score.sections:
        if "pad" not in section.enters:
            continue
        held: dict[int, Note] = {}
        notes: list[Note] = []
        for (bar, length, _), pitches in zip(section.chords, section.voicings):
            for pitch in list(held):
                # Shared notes keep sounding, for up to four bars.
                if pitch not in pitches or (bar + length) * steps - held[pitch].step > 4 * steps:
                    del held[pitch]
            for pitch in pitches:
                if pitch in held:
                    held[pitch].length = (bar + length) * steps - held[pitch].step
                else:
                    held[pitch] = Note(bar * steps, length * steps, pitch, 0.7 if pitch == pitches[-1] else 0.45)
                    notes.append(held[pitch])
        result[section.id] = sorted(notes, key=lambda n: (n.step, n.pitch))
    score.parts["pad"] = result


def write_texture(score: Score) -> None:
    steps, result = score.meter.steps, {}
    for section in score.sections:
        if "texture" not in section.enters:
            continue
        rng, notes, before = chance(score.spec, "texture", section.id), [], 76
        for bar, length, chord in section.chords:
            if section.energy > 0.35 and rng.random() < 0.25:
                continue  # leave space
            before = nearest(before + rng.choice((-2, 2)), chord.tones[1:], 69, 84)
            notes.append(Note(bar * steps, length * steps, before, 0.4))
            if length > 1 or rng.random() < 0.4:
                notes.append(Note(bar * steps + steps // 2, length * steps - steps // 2, nearest(before - 6, chord.tones, 62, 77), 0.3))
        result[section.id] = notes
    score.parts["texture"] = result


def write_keys(score: Score) -> None:
    """One figure per song that follows the chords and changes a little every fourth bar."""
    spec, meter, style = score.spec, score.meter, score.base["keys"]
    rng = chance(spec, "keys", "figure")
    if style == "drops":  # single notes, far apart
        count = rng.choice((2, 3, 3, 4))
        slots = sorted(rng.sample(range(2, meter.steps, 2), min(count, meter.steps // 2 - 1)))
    elif style == "arp":
        slots = list(range(0, meter.steps, 2 if spec["density"] < 0.6 else 1))
    else:
        grid = list(range(0, meter.steps, 2))
        keep = max(3, round(len(grid) * (0.45 + 0.5 * spec["density"])))
        slots = sorted({0, *rng.sample(grid[1:], min(keep - 1, len(grid) - 1))})
    order = [0]
    for _ in slots[1:]:
        order.append(rng.choice([o for o in range(5) if o != order[-1]]))
    if style == "arp":
        cycle = rng.choice(([0, 1, 2, 3], [0, 2, 1, 3], [0, 1, 2, 3, 2, 1], [0, 3, 1, 2], [0, 2, 3]))
        order = [cycle[i % len(cycle)] for i in range(len(slots))]
    result = {}
    for section in score.sections:
        if "keys" not in section.enters:
            continue
        rng, notes = chance(spec, "keys", section.id), []
        for bar in range(section.bars):
            chord, voices = section.chord(bar)
            ladder = [p + 12 for p in voices] + [voices[0] + 24]
            line, turn = list(zip(slots, order)), bar % 4 == 3
            if turn and style != "arp":
                line = [(s, (o + 2) % 5) for s, o in line]
            if style == "drops" and bar % 2 and rng.random() < 0.6:
                line = line[:1]
            if section.energy < 0.4 and style == "figure":
                line = [x for i, x in enumerate(line) if i % 2 == 0]
            for i, (step, which) in enumerate(line):
                chord_now, voices_now = section.chord(bar + step / meter.steps)
                ladder = [p + 12 for p in voices_now] + [voices_now[0] + 24]
                gap = (line[i + 1][0] if i + 1 < len(line) else meter.steps) - step
                pitch = ladder[which % len(ladder)]
                notes.append(Note(bar * meter.steps + step, min(gap, 8 if style == "drops" else 3), pitch,
                                  0.8 if step == 0 else 0.35 + 0.3 * (step in meter.groups)))
        result[section.id] = [n for n in notes if n.pitch <= 96]
    score.parts["keys"] = result


# ---------------------------------------------------------------- rhythm section

def write_groove(score: Score) -> list[list[int]]:
    """Two bars of kick drum. Bass and drums both follow them, so they lock together."""
    meter, style, rng = score.meter, score.spec["groove"], chance(score.spec, "groove", "kick")
    if style in GROOVES:
        return [list(bar) for bar in GROOVES[style].kick]
    if style == "four":
        return [list(meter.groups)] * 2
    if style == "sparse":
        late = [s for s in range(meter.steps // 2, meter.steps, 2)]
        return [[0], [0, rng.choice(late)]]
    strong = [g for g in meter.groups if g not in meter.backbeats]
    off = [s for s in range(3, meter.steps) if s not in meter.groups and s not in meter.backbeats and s - 1 not in meter.backbeats]
    extra = rng.sample(off, 2 if len(off) > 5 else 1)
    first = sorted({0, *(g for g in strong[1:] if rng.random() < 0.45), extra[0]})
    second = sorted({0, *(g for g in strong[1:] if rng.random() < 0.7), *extra})
    return [first, second]


def write_bass(score: Score, groove: list[list[int]]) -> None:
    spec, meter, style, result, before = score.spec, score.meter, score.base["bass"], {}, 38
    figure = chance(spec, "bass", "figure")
    jumps = {s: figure.choice((0, 0, 12, 7)) for s in range(meter.steps)}
    pickups = figure.sample(range(meter.steps - 4, meter.steps), 2)
    for section in score.sections:
        if "bass" not in section.enters:
            continue
        rng, notes = chance(spec, "bass", section.id), []
        starts = {bar: chord for bar, _, chord in section.chords}
        for bar in range(section.bars):
            chord, _ = section.chord(bar)
            if bar in starts:
                before = nearest(before if abs(before - 37) < 8 else 37, (chord.root,), 31, 45)
            root, at = before, bar * meter.steps
            following = starts.get(bar + 1)
            fifth = root + 7 if (chord.root + 7) % 12 in chord.tones else root + 12
            if style == "sustain":
                if bar in starts:
                    length = next(n for b, n, _ in section.chords if b == bar) * meter.steps
                    notes.append(Note(at, length - 2, root, 0.7))
                    if length > meter.steps and rng.random() < 0.6:
                        notes[-1].length = length - meter.steps // 2
                        notes.append(Note(at + length - meter.steps // 2, meter.steps // 2 - 2, fifth, 0.4))
                continue
            if style == "pulse":
                onsets = [(s, 12 if s % 4 == 2 else 0) for s in range(0, meter.steps, 2)]
            else:
                onsets = [(s, 0 if s in meter.groups else jumps[s]) for s in groove[bar % 2]]
                onsets += [(s, jumps[s]) for s in pickups[:1 + (bar % 2)] if s not in groove[bar % 2]]
                if section.energy < 0.5:
                    onsets = onsets[:2]
            onsets = sorted(set(onsets))
            for i, (step, jump) in enumerate(onsets):
                end = onsets[i + 1][0] if i + 1 < len(onsets) else meter.steps
                pitch = fifth if jump == 7 else root + jump
                last = i == len(onsets) - 1 and step >= meter.steps - 4
                if last and following and following.root != chord.root:
                    goal = nearest(root, (following.root,), 31, 45)  # lean into the next chord
                    pitch = goal + rng.choice((-1, -2, 2) if goal > root else (1, 2, -2))
                    if pitch % 12 not in chord_scale(chord, score.key) and abs(pitch - goal) != 1:
                        pitch = nearest(pitch, chord_scale(chord, score.key))
                length = min(end - step, 1.6 if style == "pulse" else 6)
                notes.append(Note(at + step, length, pitch, 0.9 if step == 0 else 0.4 + 0.3 * (step in meter.groups)))
        result[section.id] = notes
    score.parts["bass"] = result


def write_drums(score: Score, groove: list[list[int]]) -> None:
    spec, meter, style = score.spec, score.meter, score.spec["groove"]
    named = GROOVES.get(style)
    backbeats = list(named.snare) if named else meter.backbeats
    ghosting = named.ghosts if named else 0.35 if style == "lazy" else 0
    rng = chance(spec, "drums", "pattern")
    offs = [s for s in range(1, meter.steps, 2)]
    ghosts = rng.sample([s for s in offs if s - 1 not in backbeats], 4 if ghosting > 0.5 else 2)
    extra_hats = set(rng.sample(offs, max(1, round(len(offs) * spec["density"] * 0.4))))
    colors = sorted(rng.sample([s for s in range(2, meter.steps) if s not in backbeats], 3 if style != "sparse" else 2))
    parts: dict[str, dict[str, list[Note]]] = {d: {} for d in DRUMS if d not in spec["without"]}
    for section in score.sections:
        rng = chance(spec, "drums", section.id)
        rows: dict[str, list[Note]] = {d: [] for d in DRUMS}
        following = next((s for s in score.sections if s.start == section.start + section.bars), None)
        for bar in range(section.bars):
            at, phrase_end, last = bar * meter.steps, bar % 4 == 3, bar == section.bars - 1
            # Before a bigger section the kick holds its breath, so the next downbeat lands harder.
            breath = last and following is not None and following.energy >= section.energy + 0.1
            half = meter.groups[len(meter.groups) // 2]
            for s in groove[bar % 2]:
                if not (breath and s >= half):
                    rows["kick"].append(Note(at + s, 1, 36, 1.0 if s == 0 else 0.75 if s in meter.groups else 0.5))
            if phrase_end and not last and style == "lazy" and rng.random() < 0.6:
                rows["kick"].append(Note(at + meter.steps - 2, 1, 36, 0.4))
            for s in backbeats:
                rows["snare"].append(Note(at + s, 1, 60, 0.9))
            if ghosting and section.energy > 0.5:
                rows["snare"] += [Note(at + s, 1, 60, 0.12) for s in ghosts if rng.random() < ghosting + 0.4 * spec["variation"]]
            if last or (bar % 8 == 7 and rng.random() < 0.8):  # a fill, different each time
                size = meter.steps // 4 if not breath else meter.steps // 2
                fill = [s for s in range(meter.steps - size, meter.steps) if rng.random() < 0.55 + 0.25 * section.energy]
                used = {n.step for n in rows["snare"]}
                rows["snare"] += [Note(at + s, 1, 60, 0.35 + 0.5 * (s - meter.steps + size) / size) for s in fill if at + s not in used]
            for s in range(meter.steps):
                between = style == "four" or bool(named and named.offbeats)
                even = s % 4 == 2 if between else s % (named.hats if named else 2) == 0
                if style == "sparse" and s not in meter.groups:
                    continue
                if even or (s in extra_hats and section.energy > 0.55) or (style == "four" and section.energy > 0.7):
                    rows["hat"].append(Note(at + s, 1, 60, (0.75 if s % 4 == (2 if between else 0) else 0.45 if s % 2 == 0 else 0.25) if even else 0.2))
            for i, s in enumerate(colors):
                if rng.random() < 0.75:
                    rows["perc"].append(Note(at + s, 1, 60 + (0, 3, -2)[i % 3], 0.35 + 0.2 * (i == 0)))
        for drum, notes in rows.items():
            if drum in parts and drum in section.enters and spec["drums"]:
                parts[drum][section.id] = sorted(notes, key=lambda n: n.step)
    score.parts.update({d: v for d, v in parts.items() if v})


def _rest_before_peak(score: Score) -> None:
    """Everything with a pulse stops for the last beat before the peak, so the peak lands in a gap."""
    for section, following in zip(score.sections, score.sections[1:]):
        if following.kind != "peak":
            continue
        stop = section.bars * score.meter.steps - (score.meter.steps - score.meter.groups[-1])
        for part in (*DRUMS, "bass", "keys"):
            if notes := score.parts.get(part, {}).get(section.id):
                kept = [n for n in notes if n.step < stop]
                for n in kept:
                    n.length = min(n.length, stop - n.step)
                score.parts[part][section.id] = kept


def write(spec: Spec) -> Score:
    """Compose a complete score from a finished spec."""
    base, key = template(spec["template"]), parse_key(spec["key"])
    numerator, denominator = map(int, spec["meter"].split("/"))
    meter = Meter(numerator, denominator, spec.get("grouping"))
    score = Score(spec, base, key, meter, plan_form(spec, base, meter), write_motif(spec, meter, spec["density"]))
    if sum(s.bars for s in score.sections) > 1000:
        raise DawError("too_large", "The piece is too long.", "The composer writes up to 1,000 bars.")
    place_harmony(score, write_harmony(spec, key))
    if "progression" not in spec and (problems := harmony_problems(score)):  # chords given by hand are left alone
        raise DawError("harmony_wanders", "The composer wrote chords that do not hold together. " + " ".join(problems),
                       "Nothing was saved. Try another seed, and please report this.")
    groove = write_groove(score)
    write_pad(score)
    write_texture(score)
    write_keys(score)
    write_bass(score, groove)
    write_melody(score)
    write_counter(score)
    write_drums(score, groove)
    for part, sections in score.parts.items():  # nothing plays before its part has entered
        for section in score.sections:
            if section.id in sections:
                first = section.enters.get(part, 0) * meter.steps
                sections[section.id] = [n for n in sections[section.id] if n.step >= first]
    _rest_before_peak(score)
    score.parts = {p: {k: v for k, v in s.items() if v} for p, s in score.parts.items()}
    score.parts = {p: s for p, s in score.parts.items() if s}
    return score
