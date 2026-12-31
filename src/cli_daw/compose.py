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

from . import bass, bassist, breaks, character, drummer, guitar, intent, kit, machine, orchestra, players, restraint, tune, voices
from .errors import DawError
from .song import check_shape
from .theory import Chord, Key, chord_at, chord_scale, nearest, parse_chord, parse_key, step_from

VERSION = 11  # songs from another version cannot be rewritten one layer at a time
STEP = 240  # ticks in a sixteenth note
TEMPLATES = Path(__file__).parent / "templates"
LAYERS = ("form", "harmony", "melody", "bass", "groove", "drums", "keys", "texture", "sounds")
DRUMS = ("kick", "snare", "hat", "perc")
# Which seed each part listens to. Changing one leaves the others exactly as they were. The inner voices of the
# harmony listen to the tune, so that they never lean against it.
PARTS_OF = {"harmony": ("pad", "texture", "keys", "bass", "lead", "counter", "horns", "winds"), "melody": ("lead", "counter", "pad", "horns", "winds"),
            "bass": ("bass",), "drums": (*DRUMS, "timpani"), "keys": ("keys",), "texture": ("texture",)}

Spec = dict[str, Any]


@dataclass(frozen=True)
class Groove:
    """A named drum feel in 4/4. Steps are sixteenths. The kick has two bars, so it answers itself."""
    kick: tuple[tuple[int, ...], tuple[int, ...]]
    snare: tuple[int, ...] = (4, 12)
    hats: int = 2  # steps between hats
    offbeats: bool = False  # hats only between the beats
    ghosts: float = 0.0  # chance of each quiet extra snare


# Starting points drawn from living traditions: boom-bap from hip-hop, one-drop from
# Jamaican reggae, funk from African American funk and soul, two-step from UK garage.
GROOVES = {
    "backbeat": Groove(((0, 8), (0, 8, 10))),
    "boom-bap": Groove(((0, 6, 8), (0, 6, 8, 15)), ghosts=0.25),
    "half-time": Groove(((0, 6), (0, 3, 10)), snare=(8,), ghosts=0.35),
    "one-drop": Groove(((8,), (8,)), snare=(8,), offbeats=True, ghosts=0.15),
    "funk": Groove(((0, 6, 11), (0, 2, 10)), hats=1, ghosts=0.55),
    "two-step": Groove(((0, 10), (0, 6, 10))),
}


GROOVES |= {name: Groove(b.kick, ghosts=0.3) for name, b in breaks.BREAKS.items()}  # their drums are written in breaks.py, and the bass follows these kicks


def template(name: str) -> dict[str, Any]:
    known = sorted(p.stem for p in TEMPLATES.glob("*.json"))
    if name not in known:
        raise DawError("template_unknown", f"There is no '{name}' template.", f"Choose from: {', '.join(known)}.")
    return json.loads((TEMPLATES / f"{name}.json").read_text(encoding="utf-8"))


def base_of(spec: Spec) -> dict[str, Any]:
    """The template, with what the chosen band changes in it."""
    base = template(spec.get("template", "ambient"))
    if spec.get("band", players.LAYERED) != players.LAYERED:
        base.update(players.BANDS[spec["band"]])
        if spec["band"] == "folk":
            base.update(guitar.STYLES[spec.get("guitar", "pick")])
        if spec["band"] == "cyberpunk":
            base.update(machine.settings(spec))
        base["bpm"] = [round(b * base.get("bpm_scale", 1)) for b in base["bpm"]]
    players.invite(base, spec)
    if kit.floor(spec):
        base.update(kit.settings(base))
    if breaks.plays(spec):
        base.update(breaks.settings(base, spec["groove"]))
    return base


def chance(spec: Spec, layer: str, *where: object) -> random.Random:
    """Random choices for one layer in one place, independent of every other."""
    seed = spec.get("seeds", {}).get(layer, spec["seed"])
    text = "/".join(map(str, (1, spec["template"], seed, layer, *where)))
    return random.Random(int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big"))


def complete(wishes: Spec) -> Spec:
    """Fill in everything the wishes leave open, so the finished spec says exactly what was made."""
    if "band" not in wishes:
        wishes = {"seed": 1, **wishes}
        wishes["template"] = wishes.get("template", "ambient")
        wishes["band"] = players.lineup(template(wishes["template"]), wishes, chance(wishes, "sounds", "band"))
    elif wishes["band"] not in (*players.BANDS, players.LAYERED):
        raise DawError("invalid_music", f"There is no '{wishes['band']}' lineup.",
                       f"Choose from: {', '.join((*players.BANDS, players.LAYERED))}.")
    if wishes["band"] == "folk" and "guitar" not in wishes:
        wishes = {"seed": 1, "template": "folk", **wishes}
        wishes = {**wishes, "guitar": guitar.pick_style(wishes, chance(wishes, "sounds", "guitar"))}
    base = base_of(wishes)
    spec: Spec = {"schema_version": 1, "template": base["id"], "seed": 1, "mood": [], "avoid": [], "without": [],
                  "variation": 0.5, **wishes}
    pick = chance(spec, "form", "defaults")
    low, high = base["bpm"]
    spec.setdefault("bpm", pick.randint(low, high))
    if "meter" not in spec and spec.get("guitar") == "strum" and "groove" not in spec and pick.random() < 0.35:  # a jig
        spec["meter"] = "6/8"
        if "bpm" not in wishes:
            spec["bpm"] = round(spec["bpm"] * 1.45)
    spec.setdefault("meter", base["meter"])
    tonic, mode = pick.choice(("C", "D", "E", "F", "G", "A", "B")), pick.choice(base["modes"])
    if any(m in ("melancholic", "dark", "unsettling", "tense") for m in spec["mood"]) and mode in ("major", "lydian"):
        mode = "minor"
    if any(m in ("hopeful", "bright") for m in spec["mood"]) and "major" in base["modes"]:
        mode = "major"
    spec.setdefault("key", f"{tonic} {mode}")
    if purposed := spec.get("purpose") or ("dance" if "energetic" in spec["mood"] else ""):
        spec["purpose"] = purposed
    options = base["grooves"] if spec["meter"] == "4/4" else {base["groove"]: 1}
    if spec.get("purpose") == "dance":  # a pulse that feet can find
        options = {g: w for g, w in options.items() if g in ("four", "backbeat", "two-step", "funk", "boom-bap", *breaks.BREAKS)} or options
    spec.setdefault("groove", chance(spec, "groove", "style").choices(list(options), list(options.values()))[0])
    if spec["groove"] in GROOVES and spec["meter"] != "4/4":
        raise DawError("invalid_music", f"The {spec['groove']} groove needs 4/4.", "Leave out the groove or the meter.")
    if kit.floor(spec) and base["keys"] == "machine":
        raise DawError("invalid_music", "This style keeps the beat of its machines.", "Leave out the groove or the style.")
    if kit.floor(spec) and spec["meter"] not in kit.METERS:
        raise DawError("invalid_music", f"The floor tom grooves need {' or '.join(kit.METERS)}.", "Leave out the groove or the meter.")
    if spec["meter"] in ("5/8", "7/8"):  # where the long pulse falls
        shapes = ([2, 3], [3, 2]) if spec["meter"] == "5/8" else ([2, 2, 3], [3, 2, 2], [2, 3, 2])
        spec.setdefault("grouping", chance(spec, "form", "grouping").choice(shapes))
    if spec.get("chords") == "blues" and parse_key(spec["key"]).mode not in BLUES:
        if "key" in wishes:
            raise DawError("invalid_music", f"The blues does not fit {spec['key']}.", f"Use one of: {', '.join(BLUES)}.")
        spec["key"] = f"{tonic} minor"
    if spec.get("chords") == "romantic" and parse_key(spec["key"]).mode not in ROMANTIC:
        spec["key"] = f"{parse_key(spec['key']).name.split()[0]} {'minor' if parse_key(spec['key']).dark else 'major'}"
    if "progression" in spec and "key" not in wishes:
        first = parse_chord(spec["progression"][0])
        spec["key"] = f"{spec['progression'][0][:1 + (spec['progression'][0][1:2] in ('#', 'b'))]} " \
                      f"{'minor' if 3 in {(t - first.root) % 12 for t in first.tones} else 'major'}"
    if "sections" not in spec and "bars" not in spec:
        spec.setdefault("minutes", 3)
    if not base["use_drums"] and "drums" not in spec:
        spec["drums"] = False
    if not {"sections", "bars", "shape"} & set(spec) and spec["minutes"] * spec["bpm"] * 4 / Meter(*map(int, spec["meter"].split("/"))).steps < SHORT:
        spec["shape"] = "sting"
    if spec.get("shape") == "sting" and "progression" not in spec:
        spec.setdefault("chords", "loop")  # four chords, and then home
    if "sections" not in spec:
        spec.setdefault("shape", _lean(base["shapes"], SHAPE_MOODS, spec["mood"], chance(spec, "form", "shape")))
        if spec["shape"] == "seamless" and not {"minutes", "bars"} & set(wishes):
            spec["minutes"] = 1.5  # long enough not to tire, short enough to load
    spec.setdefault("purpose", intent.purpose_of(spec))
    if "progression" not in spec:
        styles = {k: w for k, w in base["chord_styles"].items() if (k != "blues" or parse_key(spec["key"]).mode in BLUES)
                  and (k != "romantic" or parse_key(spec["key"]).mode in ROMANTIC)
                  and (k != "drone" or spec.get("shape") in ("build", "journey") or base["keys"] == "machine" or base.get("riff"))}
        spec.setdefault("chords", _lean(styles, CHORD_MOODS, spec["mood"], chance(spec, "harmony", "style")))
    if spec.get("shape") in ("verse-chorus", "aaba", "journey"):
        lifted = 0.3 if {"hopeful", "energetic", "bright"} & set(spec["mood"]) else 0.04
        spec.setdefault("key_change", chance(spec, "form", "key change").random() < lifted and not base.get("riff"))
    spec.setdefault("drums", True)
    spec.setdefault("density", base["density"])
    spec.setdefault("restraint", restraint.usual(spec))
    spec["performance"] = {"schema_version": 1, "style": "expressive", "swing": base["swing"], "feel": base["feel"],
                           "humanize": 0.5, **spec.get("performance", {})}
    check_shape(spec, "composition_spec")
    parse_key(spec["key"])
    if base.get("riff"):  # a riff lives on one low string. It is tuned for the song, and stays there
        if "motif" not in spec or spec["guitar"] == "metal":  # a melody idea that a game shares does not bring the lead back into metal
            spec["without"] = sorted({*spec["without"], "lead"})  # the riff is the tune
        if "key" not in wishes and "progression" not in spec:
            spec["key"] = f"D {spec['key'].split(' ', 1)[1]}"
    elif bassist.deep(base, spec) and "key" not in wishes and "progression" not in spec:
        spec["key"] = bassist.key_for(spec)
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
    voice: int = -1  # which line of the harmony it belongs to, counted from the lowest
    stroke: int = 0  # part of a strum over the strings: 1 down, -1 up, 2 slowly down
    palm: bool = False  # the picking hand lies on the string
    slide: bool | None = None  # True: it bends into the next note, however far that is. False: both are meant to sound together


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
    tune: str = ""  # sections with the same tune sing the same melody
    shift: int = 0  # semitones above the song's key
    character: str = ""  # how the tune is told here: hesitant, determined or fulfilled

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
    pace: int = 1  # bars for each chord
    challenged: set[str] = field(default_factory=set)  # sections that tell the contrasting idea
    turn: intent.Turn | None = None  # where the music gets stuck, and what frees it
    written: dict[str, list[Chord]] = field(default_factory=dict)  # each part's own chords, before anything is held
    raised: bool = False  # the notes and chords after a key change have been moved up
    motifs: dict[str, list[tuple[int, int, int]]] = field(default_factory=dict)  # new ideas, by harmony letter
    history: list[dict[str, Any]] = field(default_factory=list)
    left_out: list[dict[str, Any]] = field(default_factory=list)  # bars from which the tune was taken away again
    strokes: list[dict[str, Any]] = field(default_factory=list)  # where an inner voice leans or passes
    parts: dict[str, dict[str, list[Note]]] = field(default_factory=dict)  # part, section, notes

    @property
    def bars(self) -> int:
        return sum(s.bars for s in self.sections)

    def idea(self, section: Section) -> list[tuple[int, int, int]]:
        return self.motifs["contrast"] if section.id in self.challenged else self.motifs.get(section.harmony, self.motif)

    @property
    def seamless(self) -> bool:
        return self.spec.get("shape") == "seamless"


# ---------------------------------------------------------------- form

def _part(id: str, name: str, kind: str, share: float, energy: float, harmony: str, theme: str, tune: str = "") -> dict[str, Any]:
    return {"id": id, "name": name, "kind": kind, "share": share, "energy": energy, "harmony": harmony, "theme": theme, "tune": tune}


# Ways to lay out a song. "journey" is each template's own. Sections with the same tune repeat their
# melody, so a chorus is recognized. Energy decides which parts and layers play.
SHAPES: dict[str, list[dict[str, Any]]] = {
    "journey": [],
    "verse-chorus": [
        _part("intro", "Intro", "intro", 0.08, 0.28, "A", "none"), _part("verse", "Verse 1", "verse", 0.18, 0.5, "A", "sparse"),
        _part("chorus", "Chorus 1", "chorus", 0.17, 0.8, "B", "full", "chorus"),
        _part("verse-2", "Verse 2", "verse", 0.15, 0.56, "A", "sparse"),
        _part("chorus-2", "Chorus 2", "chorus", 0.16, 0.86, "B", "full", "chorus"),
        _part("bridge", "Bridge", "bridge", 0.1, 0.45, "A", "fragment"),
        _part("peak", "Final chorus", "peak", 0.17, 1.0, "B", "full", "chorus"), _part("outro", "Outro", "outro", 0.08, 0.3, "A", "echo")],
    "aaba": [
        _part("intro", "Intro", "intro", 0.08, 0.28, "A", "none"), _part("first", "A, first time", "theme", 0.19, 0.5, "A", "full", "a"),
        _part("second", "A, second time", "theme", 0.19, 0.66, "A", "full", "a"),
        _part("bridge", "B, the bridge", "bridge", 0.18, 0.76, "B", "fragment"),
        _part("peak", "A, the return", "peak", 0.24, 1.0, "A", "full", "a"), _part("outro", "Outro", "outro", 0.1, 0.3, "A", "echo")],
    "build": [
        _part("intro", "Seed", "intro", 0.14, 0.2, "A", "none"), _part("rise", "First rise", "build", 0.17, 0.42, "A", "none"),
        _part("rise-2", "Second rise", "build", 0.17, 0.58, "A", "sparse"), _part("rise-3", "Third rise", "build", 0.18, 0.78, "A", "fragment"),
        _part("peak", "Peak", "peak", 0.24, 1.0, "A", "full"), _part("outro", "Release", "outro", 0.1, 0.25, "A", "echo")],
    "through": [
        _part("intro", "Opening", "intro", 0.1, 0.28, "A", "none"), _part("scene-1", "First scene", "verse", 0.2, 0.5, "A", "sparse"),
        _part("scene-2", "Second scene", "development", 0.2, 0.66, "B", "full"), _part("scene-3", "Third scene", "development", 0.18, 0.45, "C", "sparse"),
        _part("peak", "Last scene", "peak", 0.22, 1.0, "D", "full"), _part("outro", "Closing", "outro", 0.1, 0.3, "A", "echo")],
    # Starts with the full band and never settles, because the end leads straight back to the start.
    "seamless": [
        _part("part-1", "Part 1", "theme", 0.27, 0.7, "A", "sparse"), _part("part-2", "Part 2", "theme", 0.25, 0.84, "B", "full"),
        _part("part-3", "Part 3", "development", 0.22, 0.6, "A", "fragment"), _part("part-4", "Part 4", "peak", 0.26, 0.92, "A", "full")]}
SHAPES["sting"] = [  # one phrase and its landing, for a win, a loss or a title: over before anyone has to wait for it
    _part("peak", "The phrase", "peak", 0.75, 1.0, "A", "full"), _part("outro", "The landing", "outro", 0.25, 0.8, "A", "none")]
SHORT = 14  # bars: whatever has to be shorter than this is a sting, because a song needs room for its sections
SHAPE_MOODS = {"build": ("tense", "energetic", "dark", "aggressive"), "verse-chorus": ("hopeful", "energetic", "bright", "nostalgic"),
               "aaba": ("nostalgic", "warm"), "through": ("dreamy", "unsettling", "cold"), "journey": ()}


def _lean(options: dict[str, float], favored: dict[str, tuple[str, ...]], moods: list[str], rng: random.Random) -> str:
    return rng.choices(list(options), [w * (1 + 0.8 * len(set(favored.get(k, ())) & set(moods))) for k, w in options.items()])[0]


def plan_form(spec: Spec, base: dict[str, Any], meter: Meter) -> list[Section]:
    if "sections" in spec:
        made = [Section(s["id"], s.get("name", s["id"].capitalize()), s.get("kind", "verse"), s["bars"], s["energy"],
                        s.get("harmony", "A"), s.get("theme", "full" if s["energy"] > 0.6 else "none"),
                        tune="chorus" if s.get("kind") == "chorus" else "") for s in spec["sections"]]
    elif spec["shape"] == "sting":  # whole phrases of four bars, and a last chord that rings for about four seconds
        a_minute = spec["bpm"] * 4 / meter.steps  # bars
        ring = 2 if a_minute >= 22 else 1
        phrases = max(1, min(3, round(((spec.get("bars") or spec["minutes"] * a_minute) - ring) / 4)))
        made = [Section(s["id"], s["name"], s["kind"], n, s["energy"], s["harmony"], s["theme"]) for s, n in zip(SHAPES["sting"], (4 * phrases, ring))]
    else:
        blues = spec.get("chords") == "blues"
        whole_bars = (12 if blues else 8) if spec["shape"] == "seamless" else 4  # a loop ends where its chords do
        bars = spec.get("bars") or max(24 if whole_bars > 4 else 20, round(spec["minutes"] * spec["bpm"] * 4 / meter.steps / whole_bars) * whole_bars)
        shapes = list(SHAPES[spec["shape"]] or base["sections"])

        def unit(shape: dict[str, Any]) -> int:
            """Sections grow in steps of four bars, or of a whole 12-bar blues."""
            return 3 if blues and shape["kind"] not in ("intro", "outro") else whole_bars // 4

        roomy = 4 if spec["shape"] == "build" else 6  # a build is made of steps, so it keeps short ones
        while len(shapes) > 3 and len(shapes) * roomy > bars or sum(map(unit, shapes)) * 4 > bars and len(shapes) > 1:
            # A short piece has fewer sections, and keeps its start, peak and end.
            shapes.remove(min((s for s in shapes if s["kind"] not in ("intro", "peak", "outro")),
                              key=lambda s: s["share"], default=shapes[0]))
        units, whole = max(1, bars // 4), sum(s["share"] for s in shapes)
        ideal, steps = [s["share"] / whole * units for s in shapes], [unit(s) for s in shapes]
        sizes = [max(n, round(i / n) * n) for i, n in zip(ideal, steps)]
        while sum(sizes) > units and any(z > n for z, n in zip(sizes, steps)):  # settle what rounding changed, fairly
            i = max((i for i in range(len(sizes)) if sizes[i] > steps[i]), key=lambda i: (sizes[i] - ideal[i]) / steps[i])
            sizes[i] -= steps[i]
        while grow := [i for i in range(len(sizes)) if steps[i] <= units - sum(sizes)]:
            i = max(grow, key=lambda i: ((ideal[i] - sizes[i]) / steps[i], -i))
            sizes[i] += steps[i]
        lengths = [4 * n for n in sizes]
        lengths[-1] += bars - sum(lengths)
        made = [Section(s.get("id", s["kind"]), s["name"], s["kind"], n, s["energy"], s["harmony"], s["theme"], tune=s.get("tune", ""))
                for s, n in zip(shapes, lengths)]
    at = 0
    for section in made:
        section.start, at = at, at + section.bars
    if len({s.id for s in made}) != len(made):
        raise DawError("invalid_music", "Two sections have the same ID.")
    thresholds = {**base["parts"], **(base["drums"] if spec["drums"] else {})}
    seamless = spec.get("shape") == "seamless"
    if spec.get("purpose") == "background":  # room for whatever it stands behind
        for section in made:
            section.theme = "sparse" if section.theme == "full" else section.theme
            section.energy = min(section.energy, 0.8) if section.kind == "peak" else section.energy
    seen: set[str] = set(thresholds) if seamless else set()  # a loop is already playing when it starts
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
            if part == "keys" and not section.start and not seamless and "pad" in base["parts"]:
                wait = min(section.bars // 2, 2 + 2 * rng.randint(0, 1))
            if part == "texture" and section.energy > 0.7 and rng.random() < 0.3 and part in seen:
                continue
            section.enters[part] = wait
        if section.theme in ("full", "sparse", "fragment") and "lead" in base["parts"] and "lead" not in spec["without"]:
            section.enters["lead"] = 0  # a section that is meant to tell the tune always does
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

# Loops of four chords. Each number is steps above the key note. The home loop (A) starts on the key chord. The away loop (B) starts somewhere else. In the four modes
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

# How the chords of a song behave. Every number is steps above the key note, and in the modes with
# a color of their own, the first choices show it.
CHORD_STYLES = ("loop", "vamp", "pedal", "drone", "long", "blues", "descent", "romantic")
CHORD_MOODS = {"vamp": ("gritty", "energetic", "dark"), "pedal": ("tense", "serene", "unsettling"), "drone": ("cold", "unsettling", "serene"),
               "long": ("hopeful", "nostalgic", "dreamy"), "blues": ("gritty", "melancholic"), "descent": ("melancholic", "dark", "nostalgic"), "romantic": ("melancholic", "dark", "tense", "hopeful")}
VAMPS = {"minor": (8, 10, 5, 3, 7), "dorian": (5,), "phrygian": (1,), "major": (5, 9, 2, 7, 4), "lydian": (2,), "mixolydian": (10,)}
NEIGHBORS = {"minor": (3, 5, 8, 10), "dorian": (3, 5, 7, 10), "phrygian": (3, 5, 8, 10), "major": (2, 4, 5, 7, 9), "lydian": (4, 7, 9, 2),
             "mixolydian": (2, 5, 7, 9, 10)}
# Twelve bars: at home, away and back, then the turn. The second form starts away from home.
BLUES = {"minor": ((0, 0, 0, 0, 5, 5, 0, 0, 8, 7, 0, 7), (0, 5, 0, 0, 5, 5, 0, 0, 8, 7, 0, 7), (5, 5, 0, 0, 5, 5, 0, 0, 8, 8, 7, 7)),
         "dorian": ((0, 0, 0, 0, 5, 5, 0, 0, 7, 5, 0, 7), (0, 5, 0, 0, 5, 5, 0, 0, 7, 5, 0, 7), (5, 5, 0, 0, 5, 5, 0, 0, 7, 7, 5, 7)),
         "major": ((0, 0, 0, 0, 5, 5, 0, 0, 7, 5, 0, 7), (0, 5, 0, 0, 5, 5, 0, 0, 7, 5, 0, 7), (5, 5, 0, 0, 5, 5, 0, 0, 7, 7, 5, 7))}
BLUES["mixolydian"] = BLUES["major"]
# Chords as (root, bass). The bass walks down while the chords above it change.
DESCENTS: dict[str, dict[str, tuple[tuple[tuple[int, int], ...], ...]]] = {
    "minor": {"A": (((0, 0), (7, 10), (8, 8), (7, 7)), ((0, 0), (10, 10), (8, 8), (7, 7)), ((0, 0), (0, 10), (8, 8), (3, 7)),
                    ((0, 0), (3, 10), (5, 8), (7, 7))),
              "B": (((8, 8), (3, 7), (5, 5), (0, 3)), ((5, 5), (0, 3), (10, 2), (0, 0)), ((3, 3), (10, 2), (0, 0), (0, 10)))},
    "dorian": {"A": (((0, 0), (10, 10), (5, 9), (7, 7)), ((0, 0), (7, 10), (5, 9), (3, 7))),
               "B": (((5, 5), (0, 3), (10, 2), (0, 0)), ((10, 10), (5, 9), (0, 7), (5, 5)))},
    "phrygian": {"A": (((0, 0), (10, 10), (8, 8), (1, 5)), ((0, 0), (3, 10), (1, 8), (0, 7))),
                 "B": (((5, 5), (0, 3), (1, 1), (0, 0)), ((8, 8), (0, 7), (1, 5), (0, 3)))},
    "major": {"A": (((0, 0), (7, 11), (9, 9), (0, 7)), ((0, 0), (4, 11), (5, 9), (0, 7)), ((0, 0), (7, 11), (9, 9), (7, 7))),
              "B": (((5, 5), (0, 4), (2, 2), (0, 0)), ((9, 9), (0, 7), (5, 5), (0, 4)), ((5, 5), (0, 4), (2, 2), (7, 11)))},
    "lydian": {"A": (((0, 0), (7, 11), (2, 9), (0, 7)), ((0, 0), (4, 11), (9, 9), (2, 6))),
               "B": (((9, 9), (0, 7), (2, 6), (4, 4)), ((4, 4), (2, 2), (0, 0), (7, 11)))},
    "mixolydian": {"A": (((0, 0), (10, 10), (5, 9), (0, 7)), ((0, 0), (10, 10), (9, 9), (0, 7))),
                   "B": (((5, 5), (0, 4), (10, 2), (0, 0)), ((10, 10), (5, 9), (0, 7), (5, 5)))}}
# Phrases that set out, are led astray and come home, as (root, type, bass). The fourth and the seventh chord pull
# back to the key note, so a section of any length ends on a question or an answer. The colors are the usual ones of
# the 19th century: borrowed minor chords, the major chord a half step above home, a dominant with its own dominant.
ROMANTIC: dict[str, dict[str, tuple[tuple[tuple[int, str, int], ...], ...]]] = {
    "minor": {"A": (((0, "m", 0), (8, "", 8), (5, "m", 8), (7, "7", 7), (0, "m", 3), (1, "", 5), (7, "7", 7), (0, "m", 0)),
                    ((0, "m", 0), (7, "7", 11), (0, "m", 3), (5, "m", 5), (8, "", 8), (2, "m7b5", 5), (7, "7", 7), (0, "m", 0)),
                    ((0, "m", 0), (2, "m7b5", 0), (7, "7", 11), (0, "m", 0), (8, "", 0), (8, "7", 8), (0, "m", 7), (7, "7", 7)),
                    ((0, "m", 0), (3, "", 10), (5, "m", 8), (7, "7", 7), (8, "", 8), (5, "m", 5), (7, "7", 7), (0, "m", 0))),
              "B": (((3, "", 3), (10, "", 2), (0, "m", 0), (7, "7", 11), (8, "", 8), (2, "m7b5", 5), (0, "m", 7), (7, "7", 7)),
                    ((8, "", 8), (3, "", 7), (5, "m", 5), (7, "7", 7), (0, "m", 3), (1, "", 5), (0, "m", 7), (7, "7", 7)),
                    ((8, "", 8), (10, "", 10), (3, "", 3), (0, "m", 0), (5, "m", 8), (8, "7", 8), (0, "m", 7), (7, "7", 7)))},
    "major": {"A": (((0, "", 0), (9, "m", 9), (2, "m7", 5), (7, "7", 7), (9, "m", 9), (5, "", 5), (5, "m", 5), (0, "", 0)),
                    ((0, "", 0), (7, "7", 11), (9, "m", 9), (0, "", 7), (5, "", 5), (0, "", 4), (7, "7", 7), (0, "", 0)),
                    ((0, "", 0), (5, "", 0), (2, "m7", 5), (7, "7", 7), (0, "", 4), (5, "m", 8), (7, "7", 7), (0, "", 0))),
              "B": (((9, "m", 9), (4, "m", 7), (5, "", 5), (0, "", 4), (2, "m7", 5), (5, "m", 5), (0, "", 7), (7, "7", 7)),
                    ((8, "", 8), (5, "m", 5), (0, "", 7), (7, "7", 7), (9, "m", 9), (2, "7", 6), (7, "7", 7), (7, "7", 7)),
                    ((5, "", 5), (0, "", 4), (2, "m7", 2), (7, "7", 7), (9, "m", 9), (5, "m", 8), (0, "", 7), (7, "7", 7)))}}
PLAIN = {"add9", "madd9", "m7", "maj7"}  # clear chords, for when the bass plays another note


@dataclass(frozen=True)
class Limits:
    chords: int  # different chords in one song
    fresh: int  # new ones a part may bring that the main part lacks
    borrowed: int = 1  # chords with notes from outside the key


LIMITS = {"loop": Limits(5, 1), "vamp": Limits(3, 1), "pedal": Limits(5, 1), "drone": Limits(2, 1), "long": Limits(6, 1),
          "blues": Limits(4, 2, 3), "descent": Limits(5, 2), "romantic": Limits(8, 5, 5)}
Line = tuple[tuple[int, int], ...]  # chords as (root, bass)


def limits_of(spec: Spec) -> Limits:
    limits = LIMITS[spec.get("chords", "loop")]
    return Limits(7, 3, limits.borrowed) if spec.get("shape") == "through" and spec.get("chords") not in ("drone", "blues", "romantic") else limits


def _color(key: Key, steps: int, moods: set[str], leads_home: bool, rng: random.Random, only: set[str] | None = None) -> str:
    """The type that this chord has in the whole song."""
    options, weights = [], []
    for quality, weight, favored in COLORS:
        if only and quality not in only:
            continue
        chord = chord_at(key, steps, quality)
        if set(chord.tones) <= set(key.scale) and (steps in (7, 10) or quality not in SUSPENDED):
            options.append(quality)
            cozy = quality in ("69", "9") and bool(moods & {"dark", "tense", "aggressive", "unsettling", "cold"})
            weights.append(weight * (0.05 if cozy else 1 + 1.5 * len(set(favored) & moods)))
    if key.mode == "minor" and steps == 7 and leads_home and moods & {"tense", "dark"}:
        options.append("7b9")  # the classic pull back to a minor key chord
        weights.append(2.0)
    return rng.choices(options, weights)[0]


def _lines(style: str, mode: str) -> tuple[list[Line], list[Line]]:
    """Every main line and every other line that this style allows in this mode."""
    def plain(roots: tuple[int, ...]) -> Line:
        return tuple((r, r) for r in roots)

    def held(roots: tuple[int, ...]) -> Line:
        return tuple((r, 0) for r in roots)

    home, away = LOOPS[mode]["A"], LOOPS[mode]["B"]
    if style == "vamp":
        near = NEIGHBORS[mode]
        return [plain((0, x)) for x in VAMPS[mode]], [plain((y, x)) for y in near for x in (0, *near) if x != y]
    if style == "pedal":
        return [held(x) for x in home], [held(x) for x in away]
    if style == "drone":
        still = [held((0, 0, 0, 0))] if mode in ("minor", "major") else [held((0, 0, 0, x)) for x in VAMPS[mode]]
        return still, [held((0, 0, x, x)) for x in VAMPS[mode]]
    if style == "long":
        return ([plain(a + b) for a in home for b in away if b[0] != a[3] and b[3] != 0 and len({*a, *b}) > 4],
                [plain(b + c) for b in away for c in (*away, *home) if c[0] != b[3] and set(b) != set(c) or b[1:] + b[:1] == c])
    if style == "blues":
        *first, other = BLUES[mode]
        return [plain(x) for x in first], [plain(other)]
    if style == "descent":
        return list(DESCENTS[mode]["A"]), list(DESCENTS[mode]["B"])
    return [plain(x) for x in home], [plain(x) for x in away]


def write_harmony(spec: Spec, key: Key, letters: str = "AB") -> dict[str, list[Chord]]:
    """The chords of each part. The main part comes first, and the others stay close to it."""
    if given := spec.get("progression"):
        chords = [parse_chord(c) for c in given]
        turn = max(1, len(chords) // 2)  # the other parts play the same chords from another starting point
        return {letter: [some[i % len(some)] for i in range(max(8, len(some)))]
                for letter, some in zip("ABCD", (chords, chords[turn:] + chords[:turn]) * 2) if letter in {"A", *letters}}
    style, moods, limits = spec.get("chords", "loop"), set(spec["mood"]), limits_of(spec)
    if style == "romantic":
        table, lines = ROMANTIC[key.mode], {}
        for letter in ["A", *sorted({*letters} - {"A"})]:
            options = [x for x in table["A" if letter == "A" else "B"] if x not in lines.values()] or list(table["A"])
            lines[letter] = chance(spec, "harmony", letter).choice(options)
        return {letter: [chord_at(key, *chord) for chord in line] for letter, line in lines.items()}
    leaning = {steps for mood in moods for steps in LEANS.get(mood, ())}
    mains, others = _lines(style, key.mode)

    def pick(options: list[Line], rng: random.Random) -> Line:
        return rng.choices(options, [1 + 0.5 * len(leaning & {r for r, _ in o}) for o in options])[0]

    def roots(line: Line) -> set[int]:
        return {r for r, _ in line}

    lines = {"A": pick([x for x in mains if len(roots(x)) <= limits.chords] or mains, chance(spec, "harmony", "A"))}
    for letter in sorted({*letters} - {"A"}):
        home, pool = lines["A"], set().union(*map(roots, lines.values()))
        near = [x for x in others if x not in lines.values() and len(roots(x) - roots(home)) <= limits.fresh
                and len(pool | roots(x)) <= limits.chords]
        half = len(home) // 2
        turned = lines.get("B", home) if style == "descent" else home[half:] + home[:half]
        lines[letter] = pick(near or [turned], chance(spec, "harmony", letter))
    pool = sorted(set().union(*map(roots, lines.values())))
    if style in ("loop", "pedal"):  # the second time round, the last chord may be another one
        for letter, loop in lines.items():
            rng, last = chance(spec, "harmony", letter, "turn"), loop[3]
            spare = [s for s in pool if s not in (0, loop[2][0], loop[3][0])]
            if spare and rng.random() < 0.2 + 0.6 * spec["variation"]:
                last = (s := rng.choice(spare), 0 if style == "pedal" else s)
            lines[letter] = (*loop, *loop[:3], last)
    colors = {}
    moving = any(r != b for line in lines.values() for r, b in line)
    for steps in pool:
        after = {line[(i + 1) % len(line)][0] for line in lines.values() for i, (r, _) in enumerate(line) if r == steps}
        colors[steps] = _color(key, steps, moods, after == {0}, chance(spec, "harmony", "color", steps), PLAIN if moving else None)
    if style == "blues" and not key.dark:
        colors = {steps: "7" if steps == 0 else "9" for steps in pool}  # the blues bends the major scale
    elif spec.get("band") == "folk":
        colors = {steps: guitar.color(key, steps, chance(spec, "harmony", "color", steps)) for steps in pool}
    return {letter: [chord_at(key, r, colors[r], b) for r, b in line] for letter, line in lines.items()}


def pace_of(spec: Spec, base: dict[str, Any], sections: list[Section]) -> int:
    """Bars for each chord, the same in the whole song."""
    pace, style = base["bars_per_chord"], spec.get("chords")
    if spec.get("shape") == "sting":
        return 1  # a phrase of four bars has to go somewhere
    if style == "blues" or style == "long" and max(s.bars for s in sections) < 8 * pace:
        return 1  # otherwise the full line would never be heard
    if style == "romantic":  # a phrase has to be heard in one breath
        return 1 if spec["bpm"] <= 96 else 2
    return chance(spec, "harmony", "pace").choice((1, 2)) if style == "vamp" else pace


def place_harmony(score: Score, harmony: dict[str, list[Chord]]) -> None:
    """Give each section its chords, all at one pace, and connect the voices."""
    pace, score.written = score.pace, harmony
    romantic, astray = score.spec.get("chords") == "romantic" and "progression" not in score.spec, False
    raised = next((s for s in score.sections if s.shift), None)
    for number, section in enumerate(score.sections):
        chords, at, i = harmony[section.harmony], 0, 0
        while at < section.bars:
            length = min(pace, section.bars - at)
            chord = chords[i % len(chords)]
            if score.turn and section.id == score.turn.section and at >= score.turn.hold:
                following = score.sections[number + 1]
                chord = intent.held_chord(chords, not number and not score.turn.hold, score.turn.hold, pace, harmony[following.harmony][0])
            last = at + length >= section.bars
            if romantic and score.turn and section.id == score.turn.section and at >= score.turn.hold and score.turn.hold:
                chord = chord_at(score.key, 7, "7")  # the strongest pull there is, held for as long as it can be
            elif romantic:
                pull, home = chord_at(score.key, 7, "7"), chord_at(score.key, 0, "m" if score.key.dark else "")
                evade = section.bars >= 4 * pace and section.kind in ("development", "bridge", "verse", "theme") and not astray and number and not score.seamless
                payoff = section.kind == "peak" and not score.seamless
                if at + length < section.bars <= at + 2 * pace and (evade or payoff or section is score.sections[-1] and not score.seamless):
                    chord = pull
                if last and evade:  # where the ending was promised, the bass steps up and the story goes on
                    chord, astray = chord_at(score.key, 8, "") if score.key.dark else chord_at(score.key, 9, "m"), True
                elif last and payoff:
                    chord = home  # what every phrase before this one held back
                elif last and chord == home and (score.seamless or section is not score.sections[-1]):
                    chord = pull  # an early ending would take the peak's work away
            if score.spec.get("shape") == "sting" and romantic and last and section is score.sections[0]:
                chord = chord_at(score.key, 7, "7")  # home belongs to the landing
            if (last or score.spec.get("shape") == "sting") and section is score.sections[-1] and not score.seamless:
                chord = harmony["A"][0]  # end at home
            if last and at and raised and number + 1 < len(score.sections) and score.sections[number + 1] is raised:
                chord = chord_at(score.key, (raised.shift + 7) % 12, "7sus4")  # opens the door to the new key
            if section.chords and section.chords[-1][2] == chord and section.chords[-1][1] + length <= 4:
                section.chords[-1] = (section.chords[-1][0], section.chords[-1][1] + length, chord)
            else:
                section.chords.append((at, length, chord))
            at, i = at + length, i + 1
    # The top voice climbs as the song opens, so the harmony swells in height and not only in loudness.
    line = [(s, c) for s in score.sections for _, _, c in s.chords]
    walked = voices.lead([c for _, c in line], [min(1.0, 0.15 + 0.6 * s.energy + 0.15 * (s.kind == "peak")) for s, _ in line],
                         voices.OPEN if score.base.get("spread") == "open" else voices.CLOSE)
    for (section, _), notes in zip(line, walked):
        section.voicings.append(notes)


def harmony_problems(score: Score) -> list[str]:
    """What would make the chords wander. Every composed song must pass with an empty list.

    Each chord style has limits of its own, and some have a rule that makes them what they are.
    The chord that opens a key change belongs to both keys, so it is left out.
    """
    pace, found, style, limits = score.pace, [], score.spec.get("chords", "loop"), limits_of(score.spec)
    placed = {s.id: [(b, n, _shifted(score.key, c, -s.shift, 0) if score.raised else c) for b, n, c in s.chords] for s in score.sections}
    first, last = placed[score.sections[0].id][0][2], placed[score.sections[-1].id][-1][2]
    for section, following in zip(score.sections, score.sections[1:]):
        if following.shift != section.shift and len(section.chords) > 1:
            placed[section.id].pop()
    every = [c for chords in placed.values() for _, _, c in chords]
    forms: dict[int, set[str]] = {}
    for chord in every:
        forms.setdefault(chord.root, set()).add(chord.name.partition("/")[0])
    for section in score.sections:
        if any(bar % pace or length % pace and bar + length != section.bars for bar, length, _ in section.chords):
            found.append(f"{section.name} changes chords at another pace than the song.")
    found += [f"One chord has several forms: {', '.join(sorted(names))}." for names in forms.values() if len(names) > (2 if style == "romantic" else 1)]
    if len(forms) > limits.chords:
        found.append(f"The song has {len(forms)} different chords, more than {limits.chords}.")
    borrowed = {c.name for c in every if not set(c.tones) <= set(score.key.scale)}
    if len(borrowed) > limits.borrowed:
        found.append(f"Too many chords come from outside the key: {', '.join(sorted(borrowed))}.")
    own: dict[str, set[int]] = {}
    for s in score.sections:
        own.setdefault(s.harmony, set()).update(c.root for _, _, c in placed[s.id])
    if score.turn:  # the held bars hide some of the part's chords, which are still its own
        for k in own:
            own[k].update(c.root for c in score.written[k])
    if "A" in own and style not in ("drone", "vamp") and score.spec.get("shape") != "through":
        found += [f"Part {k} shares too few chords with the main part." for k, roots in own.items() if len(roots - own["A"]) > limits.fresh]
    if score.sections[0].harmony == "A" and first.low != score.key.tonic or not score.seamless and last.low != score.key.tonic:
        found.append("The song does not start and end at home.")
    if score.seamless and style != "drone" and last == first:
        found.append("The loop stops at home instead of leading back to its start.")
    if style in ("pedal", "drone") and {c.low for c in every} != {score.key.tonic}:
        found.append("The held bass note moves.")
    if style == "descent":
        for s in score.sections:
            lows = [c.low for _, _, c in placed[s.id]]
            lows = lows[:-1] if s is score.sections[-1] else lows
            if any(i % 4 and not 1 <= (a - b) % 12 <= 4 for i, (a, b) in enumerate(zip(lows, lows[1:]), 1)):
                found.append(f"The bass does not step down in {s.name}.")
    if style == "blues" and not {"sections", "bars"} & set(score.spec) and score.spec.get("shape") != "sting":
        found += [f"{s.name} breaks the 12-bar form." for s in score.sections if s.kind not in ("intro", "outro") and s.bars % 12]
    return found


# ---------------------------------------------------------------- melody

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
    motif = score.idea(section)
    tail = motif[len(motif) // 2:]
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
        if section.theme in ("sparse", "fragment") and lead and section.id not in score.challenged:
            result[section.id] = _hold_over_chords(_answers(score, section, lead), section, score.meter)
            continue
        if section.character == "fulfilled" and len(together := character.beside(section, lead, score)) >= 4:
            result[section.id] = _hold_over_chords(together, section, score.meter)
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
    """The four voices of the harmony. Written after the tune, so that no voice leans against it by accident."""
    score.parts["pad"] = {s.id: voices.walk(score, s, chance(score.spec, "harmony", "walk", s.id)) for s in score.sections if "pad" in s.enters}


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
    if beat := drummer.seven(score):
        return [list(bar) for bar in beat.kick]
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
                before = nearest(before if abs(before - 37) < 8 else 37, (chord.low,), 31, 45)
            root, at = before, bar * meter.steps
            following = starts.get(bar + 1)
            fifth = root + 7 if (chord.low + 7) % 12 in chord.tones else root + 12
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
                if last and following and following.low != chord.low:
                    goal = nearest(root, (following.low,), 31, 45)  # lean into the next chord
                    pitch = goal + rng.choice((-1, -2, 2) if goal > root else (1, 2, -2))
                    if pitch % 12 not in chord_scale(chord, score.key) and abs(pitch - goal) != 1:
                        pitch = nearest(pitch, chord_scale(chord, score.key))
                length = min(end - step, 1.6 if style == "pulse" else 6)
                notes.append(Note(at + step, length, pitch, 0.9 if step == 0 else 0.4 + 0.3 * (step in meter.groups)))
        result[section.id] = notes
    score.parts["bass"] = result


def write_drums(score: Score, groove: list[list[int]]) -> None:
    spec, meter, style, base = score.spec, score.meter, score.spec["groove"], score.base
    named = GROOVES.get(style)
    backbeats = sorted({s for bar in (0, 1) for s in drummer.backbeats(score, bar)})
    ghosting = named.ghosts if named else 0.35 if style == "lazy" else 0
    ghosting = min(1, max(ghosting, 0.5 if base.get("drummer") else 0) + (0.4 * spec["variation"] if ghosting else 0))
    rng = chance(spec, "drums", "pattern")
    offs = [s for s in range(1, meter.steps, 2)]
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
            for s in range(meter.steps):
                between = style == "four" or bool(named and named.offbeats)
                even = s % 4 == 2 if between else s % (named.hats if named else 2) == 0
                if style == "sparse" and s not in meter.groups:
                    continue
                if even or (s in extra_hats and section.energy > 0.55) or (style == "four" and section.energy > 0.7):
                    rows["hat"].append(Note(at + s, 1, 60, (0.75 if (s % 4 == 2 if between else drummer.pulse(score, bar, s)) else 0.45 if s % 2 == 0 else 0.25) if even else 0.2))
            for i, s in enumerate(colors):
                if rng.random() < 0.75:
                    rows["perc"].append(Note(at + s, 1, 60 + (0, 3, -2)[i % 3], 0.35 + 0.2 * (i == 0)))
        rows["snare"], busy = drummer.snare(score, section, groove, ghosting)
        rows["hat"] = drummer.hats(score, section, [n for n in rows["hat"] if not any(a <= n.step < b for a, b in busy)])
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


def _land(score: Score) -> None:
    """Everybody arrives on the home chord together and lets it ring. The tune ends on the key note: above it after good news, below it after bad."""
    if score.spec.get("shape") != "sting":
        return
    phrase, landing = score.sections
    chord, voicing = landing.chord(0)
    long, home = landing.bars * score.meter.steps, (score.key.tonic,)
    for part, sections in score.parts.items():
        said = sections.get(phrase.id, [])
        if not said:
            continue
        end = max(said, key=lambda n: (n.step, n.pitch))
        if part in DRUMS:
            sections[landing.id] = [Note(0, 1, end.pitch, 1.0)] if part == "kick" else []
        elif part == "lead":
            low = end.pitch - 11 if score.key.dark else end.pitch
            sections[landing.id] = [Note(0, long, nearest(end.pitch, home, low, low + 11), 0.85)]
        elif part in ("bass", "timpani"):
            sections[landing.id] = [Note(0, long, nearest(end.pitch, home, end.pitch - 7, end.pitch + 6), 0.8)]
        elif part == "keys":
            sections[landing.id] = [Note(0, long, p + 12, 0.7) for p in voicing]
        elif part in ("counter", "texture"):
            sections[landing.id] = [Note(0, long, nearest(end.pitch, chord.tones[1:]), 0.5)]
        elif part == "pad":
            sections[landing.id] = [Note(0, long, p, 0.6, i) for i, p in enumerate(voicing)]
        elif held := [n for n in sections.get(landing.id, []) if not n.step]:
            sections[landing.id] = [Note(0, long, n.pitch, n.accent, n.voice) for n in held]
        else:
            sections[landing.id] = [Note(0, long, nearest(n.pitch, chord.tones), n.accent, n.voice) for n in said if n.step == end.step]
        landing.enters[part] = 0


def _shifted(key: Key, chord: Chord, by: int, spelled: int) -> Chord:
    """The same chord moved by some semitones, spelled as in the key that lies `spelled` above this one."""
    if not by:
        return chord
    there = parse_key(f"{chord_at(key, spelled, '').name} {key.mode}")
    root, low = ((n + by - there.tonic) % 12 for n in (chord.root, chord.low))
    return chord_at(there, root, chord.quality, low)


def _raise_the_end(score: Score) -> None:
    """The last big section and everything after it move up, by a whole step or a half step."""
    big = [i for i, s in enumerate(score.sections) if s.kind in ("peak", "chorus") and i]
    if big and not score.seamless:
        shift = chance(score.spec, "harmony", "key change").choice((1, 2, 2))
        for section in score.sections[big[-1]:]:
            section.shift = shift


def write(spec: Spec) -> Score:
    """Compose a complete score from a finished spec."""
    base, key = base_of(spec), parse_key(spec["key"])
    numerator, denominator = map(int, spec["meter"].split("/"))
    meter = Meter(numerator, denominator, spec.get("grouping"))
    score = Score(spec, base, key, meter, plan_form(spec, base, meter), tune.write_motif(spec, meter, spec["density"]))
    planned = {s.id: (dict(s.enters), s.theme) for s in score.sections}
    if sum(s.bars for s in score.sections) > 1000:
        raise DawError("too_large", "The piece is too long.", "The composer writes up to 1,000 bars.")
    score.pace = pace_of(spec, base, score.sections)
    score.turn = intent.plan_turn(spec, score.sections, score.pace)
    if spec.get("shape") == "through" and "motif" not in spec:  # every scene has an idea of its own
        score.motifs = {k: tune.write_motif(spec, meter, spec["density"], k) for k in "BCD"}
    if spec.get("key_change"):
        _raise_the_end(score)
    place_harmony(score, write_harmony(spec, key, "".join(s.harmony for s in score.sections)))
    if "progression" not in spec and (problems := harmony_problems(score)):  # chords given by hand are left alone
        raise DawError("harmony_wanders", "The composer wrote chords that do not hold together. " + " ".join(problems),
                       "Nothing was saved. Try another seed, and please report this.")
    groove = write_groove(score)
    write_texture(score)
    write_keys(score)
    write_bass(score, groove)
    tune.write_melody(score)
    write_counter(score)
    write_pad(score)
    write_drums(score, groove)
    if spec.get("band", players.LAYERED) != players.LAYERED:
        players.write(score)
    breaks.write(score)  # before it is decided who rests
    if spec.get("band", players.LAYERED) != players.LAYERED:
        players.arrange(score)
    kit.write(score)
    bass.refine(score)
    _land(score)
    if score.base["keys"] == "guitar":
        guitar.land(score)
    intent.start_from_the_core(score)
    opening = score.sections[0]
    waits = [opening.enters.get(p, 0) for p, v in score.parts.items() if v.get(opening.id)]
    for part in opening.enters:  # when the one who should begin sits out, somebody else does
        opening.enters[part] = max(0, opening.enters[part] - min(waits, default=0))
    for part, sections in score.parts.items():  # nothing plays before its part has entered
        for section in score.sections:
            if section.id in sections:
                first = section.enters.get(part, 0) * meter.steps
                sections[section.id] = [n for n in sections[section.id] if n.step >= first]
    intent.take_the_turn(score)
    restraint.take_away(score)
    _rest_before_peak(score)
    players.open_hats(score)
    if base.get("seated"):
        orchestra.roll(score)
    if spec.get("guitar") == "lyre":
        guitar.within_reach(score)
    if base["keys"] == "machine":
        machine.write(score, planned)
    for section in (s for s in score.sections if s.shift):
        section.chords = [(b, n, _shifted(key, c, section.shift, section.shift)) for b, n, c in section.chords]
        for part in set(score.parts) - set(DRUMS):
            for note in score.parts[part].get(section.id, []):
                note.pitch += section.shift if part != "keys" or note.pitch not in guitar.MUTED else 0
    score.raised = any(s.shift for s in score.sections)
    players.within_reach(score)
    if base.get("seated"):
        orchestra.fit(score)
    score.parts = {p: {k: v for k, v in s.items() if v} for p, s in score.parts.items()}
    score.parts = {p: s for p, s in score.parts.items() if s}
    return score
