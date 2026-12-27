"""A folk guitarist, or a lyre player from longer ago: what a person with six strings and four fingers would play for these chords.

Every chord is a shape that a hand can hold, with open strings where they fit, and a capo where that makes more of them ring. A strum is a
stroke over the strings, down or up, and not a block of notes. A string sounds until it is plucked again, or until the finger on it moves.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from . import kit, riffs
from .theory import chord_at, chord_scale, nearest

if TYPE_CHECKING:
    import random

    from .compose import Note, Score, Section

TUNING = (40, 45, 50, 55, 59, 64)  # E A D G B E
REACH = 3  # frets between the first finger and the last
MUTED = (18, 19, 20, 21)  # keys of our archtop map: a stroke over strings that the hand is lying on
SLOW = 2  # a stroke that lets every string be heard

Beat = tuple[float, str, float]  # step, what is played, how firmly
Bar = tuple[Beat, ...]

# How a guitarist can carry a song. Each changes the settings of the style.
STYLES: dict[str, dict[str, Any]] = {
    "strum": {  # a room full of people: thumb and strum, a two-beat bass, hand drums
        "bpm": [104, 126], "modes": ["major", "mixolydian", "dorian"], "density": 0.55,
        "shapes": {"verse-chorus": 3, "aaba": 3, "journey": 1},
        "cast": {"pad": ["Cellos", "Violas"], "keys": ["Archtop guitar"], "lead": ["Guitar banjo", "Hungarian zither"], "bass": ["Double bass, plucked"],
                 "kick": ["Frame Drum 2", "Cajon 1"], "perc": ["Tambourine 1"], "snare": ["Claps 1", "Claps 2"]}},
    "pick": {  # one player by a fire: the thumb keeps time while the fingers answer
        "bpm": [66, 84], "modes": ["major", "major", "dorian", "minor"], "density": 0.35,
        "cast": {"pad": ["Cellos", "Violas"], "keys": ["Nylon guitar"], "lead": ["Knight upright piano"], "bass": ["Double bass, plucked"], "kick": ["Frame Drum 2"], "perc": ["Shaker, Small"], "snare": ["Claps 1"]},
        "parts": {"keys": 0, "lead": 0.4, "pad": 0.5, "bass": 0.6, "texture": 2}, "drums": {"kick": 2, "perc": 2, "snare": 2, "hat": 2}},
    "wide": {  # open country: long chords, much air, and a gallop when it moves
        "bpm": [72, 92], "modes": ["minor", "dorian", "mixolydian"], "density": 0.3,
        "cast": {"pad": ["Cellos", "Violas"], "keys": ["Archtop guitar"], "lead": ["Nylon guitar"], "bass": ["Double bass, plucked"], "kick": ["Frame Drum 2"], "perc": ["Shaker, Small"], "snare": ["Claps 1"]},
        "parts": {"keys": 0, "pad": 0.25, "lead": 0.45, "bass": 0.45, "texture": 2}, "drums": {"kick": 0.6, "perc": 0.7, "snare": 2, "hat": 2}},
    "lyre": {  # before there were guitars: ten open strings over a drone that never moves, and drums that walk in a circle
        "bpm": [84, 108], "modes": ["dorian", "minor", "phrygian"], "density": 0.4, "chord_styles": {"vamp": 3, "pedal": 2, "drone": 1},
        "cast": {"keys": ["Medieval lyre"], "lead": ["Bagpipe", "Flute"], "bass": ["Double bass, plucked"], "pad": ["Bagpipe drone"],
                 "kick": ["Frame Drum 2"], "perc": ["Shaker, Large"], "snare": ["Claps 1"]},
        "parts": {"keys": 0, "pad": 0, "bass": 0.3, "lead": 0.5, "texture": 2}, "drums": {"kick": 0.4, "perc": 0.6, "snare": 0.9, "hat": 2}},
    "roll": {  # lively fingers or mallets that never play more than two notes at once, so that anything plucked, struck or with keys can do it
        "levels": {"keys": -21.5, "lead": -17.5, "bass": -21, "pad": -26, "texture": -30, "kick": -23.5, "snare": -28, "hat": -34, "perc": -31},  # busy hands stay under the tune
        "bpm": [92, 116], "modes": ["major", "dorian", "mixolydian", "minor"], "density": 0.45,
        "cast": {"pad": ["Cellos", "Violas"], "keys": ["Folk harp"], "lead": ["Nylon guitar"], "bass": ["Double bass, plucked"],
                 "kick": ["Frame Drum 2", "Cajon 1"], "perc": ["Shaker, Small"], "snare": ["Claps 1"]},
        "drums": {"kick": 0.4, "perc": 0.45, "snare": 2, "hat": 2}},
    "oompah": {  # the left hand gives the bass note and the right hand answers with the chord: waltzes, polkas and circus rings
        "levels": {"keys": -21.5, "lead": -17.5, "bass": -21, "pad": -26, "texture": -30, "kick": -23.5, "snare": -28, "hat": -34, "perc": -31},  # busy hands stay under the tune
        "bpm": [108, 132], "modes": ["major", "minor"], "density": 0.5, "shapes": {"aaba": 3, "verse-chorus": 2}, "chord_styles": {"loop": 3, "long": 2, "descent": 1},
        "cast": {"pad": ["Cellos", "Violas"], "keys": ["Button accordion"], "lead": ["Guitar banjo"], "bass": ["Double bass, plucked"],
                 "kick": ["Bass Drum 3"], "perc": ["Tambourine 1"], "snare": ["Claps 1"]},
        "parts": {"keys": 0, "lead": 0.4, "bass": 0.3, "pad": 0.7, "texture": 2}, "drums": {"kick": 0.45, "perc": 0.55, "snare": 0.95, "hat": 2}},
    "rock": {  # a small loud room: a drum kit, an electric bass that carries the song (bassist.py), and a guitar that leaves it space
        "bpm": [112, 140], "modes": ["minor", "dorian", "mixolydian", "major"], "density": 0.5, "bass": "rock", "drummer": True, "chord_styles": {"loop": 4, "long": 2, "vamp": 1, "descent": 1},
        "shapes": {"verse-chorus": 5, "build": 1}, "grooves": {"backbeat": 5, "four": 1, "half-time": 1},
        "cast": {"keys": ["Electric guitar, hollow body", "Electric guitar, solid body"], "lead": ["Rhodes", "Knight upright piano"], "bass": ["Electric bass, roundwound", "Electric bass, flatwound"],
                 "kick": ["Rock kick"], "snare": ["Rock snare 1"], "hat": ["Rock hi-hat 1"], "perc": [kit.CYMBALS_AND_TOMS]},
        "parts": {"bass": 0.2, "keys": 0.25, "lead": 0.5, "pad": 2, "texture": 2}, "drums": {"kick": 0.4, "snare": 0.45, "hat": 0.42, "perc": 2},
        "recorded": {p: [1] for p in ("keys", "lead", "bass", "kick", "snare", "hat", "perc")},
        "spare": {"keys": ["Archtop guitar"]}, "double": "keys",
        "levels": {"keys": -20, "lead": -20, "bass": -18.5, "pad": -26, "texture": -30, "kick": -19.5, "snare": -20.5, "hat": -30, "perc": -27}},
    "metal": {  # one low string, a few blunt chords, with the bass along and no tune on top. riffs.py plays it
        "bpm": [74, 104], "modes": ["minor", "phrygian"], "density": 0.35,
        # close and dry, so that a stop is a stop. The drums keep most of what little room there is
        "reverb": {"level": -33, "decay": 0.3}, "sends": {"keys": -24, "snare": -12, "perc": -14, "hat": -20}, "echoes": {}, "bass": "rock", "riff": True, "drummer": True, "chord_styles": {"drone": 1},
        "shapes": {"verse-chorus": 4, "build": 1}, "grooves": {"half-time": 3, "backbeat": 1},
        "cast": {"keys": ["Electric guitar, solid body"], "bass": ["Electric bass, roundwound", "Electric bass, flatwound"],
                 "kick": ["Rock kick"], "snare": ["Rock snare 1"], "hat": ["Rock hi-hat 1"], "perc": [kit.CYMBALS_AND_TOMS]},
        "spare": {"keys": ["Archtop guitar"]}, "double": "keys",
        "parts": {"keys": 0, "bass": 0.4, "lead": 2, "pad": 2, "texture": 2}, "drums": {"kick": 0.45, "snare": 0.45, "hat": 0.5, "perc": 2},
        "recorded": {p: [1] for p in ("keys", "bass", "kick", "snare", "hat", "perc")},
        "levels": {"keys": -17.5, "bass": -18.5, "pad": -26, "texture": -30, "kick": -18.5, "snare": -19.5, "hat": -30, "perc": -27}},
}

# b1 and b2: the thumb on its two bass strings. 1, 2 and 3: a finger on the highest strings, counted from the top. 1+ is thumb and
# finger together. D and U: strokes down and up. d: a light one that leaves the low strings alone. S: a slow one. x: muted strings.
# For each style and bar length: calm, usual and full bars, and the bars that end a phrase. The hand keeps one pattern, and changes it there.
HANDS: dict[str, dict[str, dict[str, tuple[Bar, ...]]]] = {
    "strum": {
        "4/4": {"calm": (((0, "b1", .7), (4, "d", .42), (8, "b2", .56), (12, "d", .46)),),
                "usual": (((0, "b1", .76), (4, "D", .58), (6, "U", .34), (8, "b2", .62), (12, "D", .62), (14, "U", .38)),
                          ((0, "D", .72), (4, "D", .5), (6, "U", .38), (10, "U", .44), (12, "D", .62), (14, "U", .38))),
                "full": (((0, "D", .9), (4, "D", .68), (6, "U", .44), (8, "x", .5), (10, "U", .5), (12, "D", .78), (14, "U", .46)),
                         ((0, "D", .86), (3, "U", .4), (4, "x", .56), (6, "U", .46), (8, "D", .74), (11, "U", .42), (12, "x", .6), (14, "U", .5))),
                "turn": (((0, "D", .8), (4, "D", .6), (6, "U", .4), (8, "D", .7), (10, "U", .5), (12, "D", .76), (14, "U", .6)),
                         ((0, "D", .86), (4, "x", .6), (8, "b2", .6), (12, "b1", .66)))},
        "6/8": {"calm": (((0, "b1", .7), (4, "d", .4), (6, "b2", .56), (10, "d", .44)),),
                "usual": (((0, "b1", .78), (2, "d", .4), (4, "U", .36), (6, "b2", .64), (8, "d", .42), (10, "U", .4)),
                          ((0, "D", .76), (4, "U", .4), (6, "D", .6), (10, "U", .44))),
                "full": (((0, "D", .9), (2, "d", .4), (4, "U", .5), (6, "D", .76), (8, "d", .4), (10, "U", .54)),
                         ((0, "D", .88), (4, "U", .48), (6, "x", .6), (8, "D", .56), (10, "U", .5))),
                "turn": (((0, "D", .84), (4, "U", .46), (6, "D", .72), (8, "D", .6), (10, "D", .7)), ((0, "D", .88), (6, "x", .6)))},
        "3/4": {"calm": (((0, "b1", .7), (4, "d", .42), (8, "d", .46)),), "usual": (((0, "b1", .76), (4, "D", .5), (8, "D", .54), (10, "U", .36)),),
                "full": (((0, "D", .88), (4, "D", .6), (6, "U", .42), (8, "D", .68), (10, "U", .46)),), "turn": (((0, "D", .8), (4, "b2", .56), (8, "b1", .6)),)}},
    "pick": {
        "4/4": {"calm": (((0, "b1", .6), (4, "3", .36), (6, "2", .4), (8, "1", .46), (12, "2", .34)),
                         ((0, "b1+", .58), (6, "3", .36), (8, "b2", .44), (12, "2", .4))),
                "usual": (((0, "b1", .64), (2, "2", .36), (4, "b2", .48), (6, "1", .46), (8, "b1", .56), (10, "3", .34), (12, "b2", .46), (14, "2", .36)),
                          ((0, "b1", .64), (2, "3", .36), (4, "2", .4), (6, "1", .5), (8, "b2", .54), (10, "2", .38), (12, "3", .34), (14, "2", .36))),
                "full": (((0, "b1+", .74), (3, "2", .4), (4, "b2", .54), (6, "1", .54), (8, "b1", .62), (10, "2", .42), (11, "1", .46), (12, "b2", .54), (14, "3", .4)),),
                "turn": (((0, "b1", .62), (4, "3", .38), (6, "2", .42), (8, "1", .5)), ((0, "b1", .62), (4, "2", .4), (8, "b2", .5), (10, "b1", .44), (12, "b2", .5)))},
        "6/8": {"calm": (((0, "b1", .6), (4, "2", .38), (6, "1", .44), (10, "2", .34)),),
                "usual": (((0, "b1", .64), (2, "3", .36), (4, "2", .4), (6, "1", .5), (8, "2", .38), (10, "3", .34)),),
                "full": (((0, "b1+", .74), (2, "3", .4), (4, "2", .44), (6, "b2+", .58), (8, "2", .42), (10, "3", .4)),), "turn": (((0, "b1", .62), (4, "2", .4), (6, "1", .48)),)},
        "3/4": {"calm": (((0, "b1", .6), (4, "2", .38), (8, "1", .42)),), "usual": (((0, "b1", .64), (2, "3", .36), (4, "2", .4), (6, "1", .46), (8, "2", .38), (10, "3", .34)),),
                "full": (((0, "b1+", .74), (2, "3", .4), (4, "2", .46), (6, "1", .52), (8, "b2", .5), (10, "2", .4)),), "turn": (((0, "b1", .62), (4, "2", .42)),)}},
    "wide": {
        "4/4": {"calm": (((0, "S", .56),), ((0, "b1", .54), (8, "2", .38), (12, "1", .44))),
                "usual": (((0, "S", .64), (10, "2", .38), (12, "1", .46)), ((0, "b1", .64), (6, "3", .38), (8, "2", .42), (14, "1", .4))),
                "full": (((0, "D", .84), (4, "x", .5), (6, "x", .3), (7, "x", .36), (8, "b2", .66), (12, "x", .54), (14, "x", .3), (15, "x", .38)),),
                "turn": (((0, "S", .66),), ((0, "b1", .62), (8, "b2", .5)))},
        "6/8": {"calm": (((0, "S", .56),),), "usual": (((0, "S", .64), (6, "2", .4), (10, "1", .42)),), "full": (((0, "D", .84), (4, "x", .4), (6, "b2", .64), (10, "x", .44)),), "turn": (((0, "S", .66),),)},
        "3/4": {"calm": (((0, "S", .56),),), "usual": (((0, "S", .62), (6, "2", .4), (8, "1", .44)),), "full": (((0, "D", .82), (4, "x", .46), (8, "x", .5), (10, "x", .34)),), "turn": (((0, "S", .66),),)}},
    "lyre": {
        "4/4": {"calm": (((0, "S", .56), (6, "2", .38), (12, "1", .42)), ((0, "b1", .6), (6, "b2", .46), (12, "2", .4))),
                "usual": (((0, "D", .7), (3, "2", .36), (6, "D", .54), (10, "U", .38), (12, "D", .5), (14, "1", .4)),
                          ((0, "D", .7), (4, "b1", .44), (6, "U", .42), (8, "D", .56), (12, "b2", .46), (14, "U", .4))),
                "full": (((0, "D", .88), (3, "U", .46), (6, "D", .7), (8, "D", .5), (11, "U", .46), (12, "D", .68), (14, "U", .5)),),
                "turn": (((0, "D", .76), (6, "D", .6), (12, "S", .6)), ((0, "D", .74), (4, "3", .4), (6, "2", .44), (8, "1", .5)))},
        "6/8": {"calm": (((0, "S", .56), (6, "2", .4)),), "usual": (((0, "D", .7), (4, "U", .4), (6, "D", .54), (8, "2", .36), (10, "U", .4)),),
                "full": (((0, "D", .88), (2, "U", .4), (4, "U", .5), (6, "D", .72), (10, "U", .52)),), "turn": (((0, "D", .76), (6, "S", .6)),)},
        "3/4": {"calm": (((0, "S", .56), (8, "2", .4)),), "usual": (((0, "D", .7), (4, "2", .4), (6, "U", .4), (8, "D", .5)),),
                "full": (((0, "D", .86), (4, "D", .58), (6, "U", .44), (8, "D", .66), (10, "U", .46)),), "turn": (((0, "D", .76), (8, "b1", .5)),)}},
}


HANDS["roll"] = HANDS["pick"]
HANDS["oompah"] = {
    "4/4": {"calm": (((0, "b1", .7), (4, "d", .42), (8, "b2", .56), (12, "d", .44)),),
            "usual": (((0, "b1", .78), (4, "d", .5), (8, "b2", .66), (12, "d", .52)), ((0, "b1", .78), (4, "d", .5), (8, "b2", .66), (12, "d", .5), (14, "d", .36))),
            "full": (((0, "b1", .9), (4, "d", .62), (6, "d", .42), (8, "b2", .76), (12, "d", .64), (14, "d", .44)),),
            "turn": (((0, "b1", .8), (4, "d", .5), (8, "b2", .6), (10, "b1", .5), (12, "b2", .62)),)},
    "3/4": {"calm": (((0, "b1", .7), (4, "d", .4), (8, "d", .42)),), "usual": (((0, "b1", .8), (4, "d", .48), (8, "d", .5)),),
            "full": (((0, "b1", .92), (4, "d", .6), (8, "d", .62), (10, "d", .4)),), "turn": (((0, "b1", .82), (4, "d", .5), (8, "b2", .56)),)},
    "6/8": {"calm": (((0, "b1", .7), (4, "d", .42), (6, "b2", .56), (10, "d", .44)),), "usual": (((0, "b1", .8), (4, "d", .48), (6, "b2", .64), (10, "d", .5)),),
            "full": (((0, "b1", .9), (2, "d", .42), (4, "d", .56), (6, "b2", .74), (10, "d", .6)),), "turn": (((0, "b1", .82), (6, "b2", .6), (8, "d", .5)),)}}


def pick_style(spec: dict[str, Any], rng: random.Random) -> str:
    """Which of the ways fits what was asked for."""
    mood = set(spec.get("mood", []))
    if spec.get("purpose") == "dance" or mood & {"energetic", "aggressive"}:
        return "strum"
    if spec.get("purpose") == "background" or mood & {"serene", "dreamy"}:
        return "pick"
    if mood & {"tense", "dark", "cold", "gritty", "unsettling"}:
        return "wide"
    return rng.choice(("strum", "pick", "pick", "wide")) if mood & {"melancholic", "nostalgic", "warm"} else rng.choice(("strum", "pick", "wide", "lyre"))


def color(key: Any, steps: int, rng: random.Random) -> str:
    """Folk songs stand on plain chords. A seventh or an open ninth is a rare guest."""
    fits = {q: w for q, w in (("", 6.0), ("m", 6.0), ("add9", 1.0), ("m7", 1.5), ("dim", 0.1)) if set(chord_at(key, steps, q).tones) <= set(key.scale)}
    return rng.choices(list(fits), list(fits.values()))[0] if fits else "5"


# ---------------------------------------------------------------- the left hand

@dataclass(frozen=True)
class Shape:
    """Where each string is held, counted from the capo. None: it stays silent."""
    frets: tuple[int | None, ...]
    capo: int = 0

    @property
    def pitches(self) -> dict[int, int]:
        return {i: TUNING[i] + self.capo + f for i, f in enumerate(self.frets) if f is not None}

    @property
    def place(self) -> int:
        held = [f for f in self.frets if f]
        return min(held) if held else 0


def fingers(frets: tuple[int | None, ...]) -> int:
    """How many fingers a shape needs. One of them can lie flat over all strings, if none of those is open."""
    held = [i for i, f in enumerate(frets) if f]
    if not held:
        return 0
    lowest = min(frets[i] for i in held)  # type: ignore[type-var]
    first = [i for i in held if frets[i] == lowest]
    flat = len(first) > 1 and all(frets[i] != 0 for i in range(first[0], len(frets)))
    return len(held) - (len(first) - 1 if flat else 0)


def playable(frets: tuple[int | None, ...]) -> bool:
    held = [f for f in frets if f]
    sounding = [i for i, f in enumerate(frets) if f is not None]
    return bool(sounding) and sounding == list(range(sounding[0], len(frets))) and (not held or max(held) - min(held) <= REACH) and fingers(frets) <= 4


def _cost(shape: Shape, tones: tuple[int, ...], low: int) -> float:
    frets, pitches = shape.frets, list(shape.pitches.values())
    held, missing = [f for f in frets if f], [t for t in tones if t not in {p % 12 for p in pitches}]
    return (0.8 * sum(f is None for f in frets) + 0.45 * shape.place + 0.35 * len(held) + 0.9 * (fingers(frets) < len(held)) - 0.6 * frets.count(0)
            + sum(4 if t in tones[:3] else 1.5 for t in missing) + 4 * (pitches[0] % 12 != low) + 0.9 * (len(pitches) - len(set(pitches)))
            + 1.5 * (len(pitches) > 1 and pitches[1] - pitches[0] < 3))  # two low notes side by side are mud


@lru_cache(maxsize=4096)
def shapes(tones: tuple[int, ...], low: int, capo: int) -> tuple[tuple[float, Shape], ...]:
    """The most natural ways to hold a chord, best first."""
    found: dict[Shape, float] = {}
    for place in range(1, 8):
        ways = []
        for i, string in enumerate(TUNING):
            fits: list[int | None] = [f for f in (0, *range(place, place + REACH + 1)) if (string + capo + f) % 12 in tones]
            ways.append([*fits, None] if i < 3 else fits)
        for frets in itertools.product(*ways):
            shape = Shape(frets, capo)
            if shape not in found and playable(frets):
                found[shape] = _cost(shape, tones, low)
    return tuple(sorted(((c, s) for s, c in found.items()), key=lambda x: (x[0], str(x[1].frets)))[:12])


def _asked(chord: Any) -> tuple[tuple[int, ...], int]:
    return tuple(dict.fromkeys(t % 12 for t in chord.tones)), chord.low % 12


def capo_for(chords: list[Any], price: float = 0.15) -> int:
    """The fret for the capo that gives these chords the most open strings. Each fret costs some depth, which is the `price`."""
    def cost(capo: int) -> float:
        return sum((shapes(*_asked(c), capo) or ((99.0, None),))[0][0] for c in chords) / max(1, len(chords)) + price * capo
    return min(range(6), key=cost)


@dataclass(frozen=True)
class Open:
    """A lyre has no neck. The free hand lies on the strings that do not belong to the chord, and the others ring."""
    strings: tuple[int, ...]
    tones: tuple[int, ...]

    @property
    def pitches(self) -> dict[int, int]:
        ring = {i: p for i, p in enumerate(self.strings) if p % 12 in self.tones}
        return ring if len(ring) > 2 else {i: p for i, p in enumerate(self.strings) if p % 12 in self.tones or not i % 3}


def tuned(key: Any) -> tuple[int, ...]:
    """Ten strings, tuned to the notes of the song before it begins."""
    low = 60 + (key.tonic - 60) % 12
    low -= 12 * (low > 66)
    return tuple(p for p in range(max(60, low), 90) if p % 12 in key.scale)[:10]


def neck(score: Score) -> dict[tuple[str, int], Shape | Open]:
    """The shape for each chord of each section. The hand moves no further than it has to."""
    chords = [c for s in score.sections for _, _, c in s.chords]
    if score.spec["guitar"] == "lyre":
        strings = tuned(score.key)
        return {(s.id, bar): Open(strings, _asked(chord)[0]) for s in score.sections for bar, _, chord in s.chords}
    capo, before, result = capo_for(chords, 0.6 if score.spec["guitar"] == "wide" else 0.15), 1, {}
    for section in score.sections:
        for bar, _, chord in section.chords:
            options = shapes(*_asked(chord), capo)
            if not options:  # no hand can hold it: the outer notes are left to the others
                options = shapes(_asked(chord)[0][:3], chord.root % 12, capo)
            shape = min(options, key=lambda o: o[0] + 0.3 * abs(o[1].place - before))[1]
            before = shape.place or before
            result[section.id, bar] = shape
    return result


# ---------------------------------------------------------------- the right hand

@dataclass
class _Pluck:
    step: float
    string: int
    pitch: int
    accent: float
    stroke: int


def _beat(what: str, step: float, weight: float, shape: Shape | Open, rng: random.Random) -> list[_Pluck]:
    strings = shape.pitches
    order = sorted(strings)
    bass = [order[0], next((i for i in order[1:3] if (strings[i] - strings[order[0]]) % 12), order[1])]
    if what in ("D", "S", "d", "U"):
        used = {"D": order, "S": order, "d": order[-4:], "U": order[-(3 if weight < 0.45 else 4):]}[what]
        if what == "D" and len(used) > 4 and rng.random() < 0.3:
            used = used[1:] if step and rng.random() < 0.5 else used[:-1]  # no two strokes catch the same strings
        way, seen, result = {"U": -1, "S": SLOW}.get(what, 1), set(), []
        for k, i in enumerate(used if way > 0 else used[::-1]):
            if strings[i] not in seen:
                seen.add(strings[i])
                result.append(_Pluck(step, i, strings[i], weight * (1 - 0.06 * k), way))
        return result
    result = [_Pluck(step, bass[int(what[1]) - 1], strings[bass[int(what[1]) - 1]], weight, 0)] if what[0] == "b" else []
    if what[0] != "b" or what.endswith("+"):
        top = [i for i in order[::-1] if i not in bass] or order[::-1]
        i = top[min(len(top), 1 if what.endswith("+") else int(what)) - 1]
        result.append(_Pluck(step, i, strings[i], weight * (0.8 if what.endswith("+") else 1), 0))
    return result


def _bar(score: Score, section: Section, bar: int, patterns: dict[str, Bar], sung: bool) -> Bar:
    """What the right hand does in this bar."""
    last, following = bar == section.bars - 1, next((s for s in score.sections if s.start == section.start + section.bars), None)
    if last and following is None and not score.seamless:
        return ((0, "S", 0.55),)  # the song ends on a chord that may ring
    kind = "calm" if section.energy < 0.45 else "full" if section.energy >= 0.8 else "usual"
    if bar % 4 == 3 and section.bars >= 4:
        kind = "calm" if section.energy < 0.45 and bar % 8 == 3 else "turn"
    pattern = patterns[kind]
    if sung and kind != "turn" and score.spec["guitar"] == "pick" and len(pattern) > 6:
        pattern = tuple(b for b in pattern if b[1][0] == "b" or b[0] % 4 == 2)  # two guitars leave each other room
    return pattern


def write(score: Score) -> None:
    from .compose import Note
    if score.spec["guitar"] in riffs.STYLES:
        riffs.write(score)
        return
    steps, style, shape_at = score.meter.steps, score.spec["guitar"], neck(score)
    rng = _random(score, "keys", "pattern")
    known = HANDS[style].get(score.spec["meter"]) or _made(score)
    patterns = {kind: rng.choice(ways) for kind, ways in known.items()}
    other = {kind: ways[(ways.index(patterns[kind]) + 1) % len(ways)] for kind, ways in known.items()}
    muted = score.base["cast"]["keys"] == ["Archtop guitar"]  # the only one with recordings of it
    result: dict[str, list[Note]] = {}
    for section in score.sections:
        if "keys" not in section.enters:
            continue
        rng, plucks, chokes = _random(score, "keys", section.id), [], []
        starts = [bar for bar, _, _ in section.chords]
        sung = {int(n.step) // steps for n in score.parts.get("lead", {}).get(section.id, []) if n.accent > 0.3}
        for bar in range(section.bars):
            mine = other if bar % 8 in (6, 7) or section.kind in ("development", "bridge") else patterns  # the second phrase answers the first
            for step, what, weight in _bar(score, section, bar, mine, bar in sung):
                at = bar * steps + step
                shape = shape_at[section.id, max(b for b in starts if b <= bar + step / steps)]
                if step and weight < 0.42 and rng.random() < 0.1:
                    continue
                weight *= rng.uniform(0.92, 1.06)
                if what == "x":
                    chokes.append(at)
                    if muted:
                        plucks.append(_Pluck(at, -1, rng.choice(MUTED), weight, 0))
                else:
                    plucks += _beat(what, at, weight, shape, rng)
        moves = [(b * steps, shape_at[section.id, b]) for b in starts]
        result[section.id] = [Note(p.step, _rings(p, plucks, moves, chokes, section.bars * steps), p.pitch, p.accent, stroke=p.stroke) for p in plucks]
    score.parts["keys"] = {k: sorted(v, key=lambda n: (n.step, n.pitch)) for k, v in result.items()}
    if score.spec.get("shape") == "sting":
        score.parts.pop("pad", None)  # a jingle is played by the people in the room
    if style == "lyre":
        _drone(score)
        _pulse(score)
        _hands(score)
        return
    _bass(score)
    _hands(score)


def _rings(pluck: _Pluck, plucks: list[_Pluck], moves: list[tuple[int, Shape | Open]], chokes: list[float], end: float) -> float:
    """Until the string is plucked again, the hand lies down on it, or the finger that holds it moves. An open string rings on into the
    next chord if it belongs there."""
    if pluck.string < 0:
        return 1
    ends = [end, pluck.step + 32, *(p.step for p in plucks if p.string == pluck.string and p.step > pluck.step), *(c for c in chokes if c > pluck.step)]
    ends += [at - 0.2 for at, shape in moves if at > pluck.step and shape.pitches.get(pluck.string) != pluck.pitch][:1]
    return max(0.5, min(ends) - pluck.step)


def _made(score: Score) -> dict[str, tuple[Bar, ...]]:
    """For a meter without patterns of its own: the thumb on every pulse, and the fingers after it."""
    after = [(g, e) for g, e in zip(score.meter.groups, [*score.meter.groups[1:], score.meter.steps])]
    calm = tuple((g, "b1" if not i else "d", 0.65 if not i else 0.44) for i, (g, _) in enumerate(after))
    usual = tuple(sorted((*calm, *((e - 2, "U", 0.38) for _, e in after))))
    full = tuple((s, "D" if w[0] == "b" else w.upper(), min(0.9, v * 1.3)) for s, w, v in usual)
    return {"calm": (calm,), "usual": (usual,), "full": (full,), "turn": (calm,)}


def land(score: Score) -> None:
    """The last chord of a short piece is one slow stroke over the strings."""
    from .compose import Note
    if score.spec.get("shape") != "sting" or not score.parts.get("keys"):
        return
    landing = score.sections[-1]
    shape = neck(score)[landing.id, landing.chords[0][0]]
    score.parts["keys"][landing.id] = [Note(0, landing.bars * score.meter.steps, p, 0.7, stroke=SLOW) for p in sorted(set(shape.pitches.values()))]


# ---------------------------------------------------------------- who plays along

def _random(score: Score, layer: str, *where: object) -> random.Random:
    from .compose import chance
    return chance(score.spec, layer, "guitar", *where)


PIPE = (65, 79)  # the notes of a bagpipe's melody pipe, less what a raised last chorus needs


def within_reach(score: Score) -> None:
    """A pipe has nine or ten notes, wherever the arrangement would like to lift the tune. Each section of the tune is moved to the octave that fits best, and what is still outside is turned back in."""
    low, high = PIPE
    for notes in score.parts.get("lead", {}).values():
        move = max((0, -12, 12), key=lambda m: sum(low <= n.pitch + m <= high for n in notes))
        for note in notes:
            note.pitch += move
            while note.pitch < low:
                note.pitch += 12
            while note.pitch > high:
                note.pitch -= 12


def _drone(score: Score) -> None:
    """The bag of the pipes is under one arm from the first bar to the last. It knows one note, and the song leans on it."""
    from .compose import Note
    if "pad" not in score.parts:
        return
    tonic = 36 + (score.key.tonic - 36) % 12
    score.parts["pad"] = {s.id: [Note(0, s.bars * score.meter.steps, p, 0.6) for p in ((tonic, tonic + 12) if s.energy >= 0.45 else (tonic + 12,))]
                          for s in score.sections if "pad" in s.enters}


def _pulse(score: Score) -> None:
    """The bass repeats the root like a heartbeat, and turns to the fifth and the octave at the end of a phrase."""
    from .compose import Note
    if "bass" not in score.parts:
        return
    steps, result = score.meter.steps, {}
    beats = {16: (0, 6, 12), 12: (0, 6, 10) if score.spec["meter"] == "6/8" else (0, 4, 8)}.get(steps, score.meter.groups)
    for section in score.sections:
        if "bass" not in section.enters:
            continue
        rng, notes = _random(score, "bass", section.id), []
        for bar in range(section.bars):
            chord, _ = section.chord(bar)
            root = 31 + (chord.low - 31) % 12
            fifth = nearest(root + 7, chord.tones[1:], root + 3, root + 10)
            mine = beats[:1] if section.energy < 0.45 or section is score.sections[-1] and bar == section.bars - 1 else beats
            for i, (at, end) in enumerate(zip(mine, [*mine[1:], steps])):
                pitch = root if not i or bar % 4 != 3 else (fifth, root + 12)[(i - 1) % 2] if root < 38 else fifth
                notes.append(Note(bar * steps + at, end - at - 0.5, pitch, (0.88 if not i else 0.6) * rng.uniform(0.94, 1.04)))
        result[section.id] = notes
    score.parts["bass"] = result


def _bass(score: Score) -> None:
    """Root and fifth on the strong beats, and a step toward the next chord at the end of a phrase."""
    from .compose import Note
    if "bass" not in score.parts:
        return
    steps, result, before, wide = score.meter.steps, {}, 36, score.spec["guitar"] == "wide"
    half = score.meter.groups[len(score.meter.groups) // 2] or steps // 2
    for section in score.sections:
        if "bass" not in section.enters:
            continue
        rng, notes = _random(score, "bass", section.id), []
        for bar in range(section.bars):
            chord, _ = section.chord(bar)
            before = root = nearest(before if abs(before - 35) < 7 else 35, (chord.low,), 29, 42)
            following = section.chord(bar + 1)[0] if bar + 1 < section.bars else chord
            at, moves = bar * steps, following.low != chord.low
            if wide and section.energy < 0.8 or section.bars - bar == 1 and section is score.sections[-1]:
                notes.append(Note(at, steps - 1, root, 0.8))
                continue
            notes.append(Note(at, half - 1.5, root, 0.86))
            fifth = nearest(root - 5 if root > 34 else root + 7, chord.tones[1:], root - 6, root + 10)
            if moves and bar % 4 == 3 and steps - half >= 6 or moves and rng.random() < 0.25 and steps - half >= 6:
                goal = nearest(root, (following.low,), 29, 42)
                notes.append(Note(at + half, 3, fifth, 0.6))
                step = nearest(goal + (2 if goal < root else -2), chord_scale(chord, score.key), goal - 3, goal + 3)
                notes.append(Note(at + steps - 4, 3, step if step != goal else goal - 1, 0.6))
            else:
                notes.append(Note(at + half, steps - half - 1.5, fifth, 0.66))
        result[section.id] = notes
    score.parts["bass"] = result


def _hands(score: Score) -> None:
    """A frame drum on the pulse, a tambourine or shaker between, and claps when everybody joins in."""
    from .compose import Note
    if not score.spec["drums"]:
        return
    meter, steps, wide = score.meter, score.meter.steps, score.spec["guitar"] in ("wide", "lyre")
    circle = score.spec["guitar"] == "lyre"
    made: dict[str, dict[str, list[Note]]] = {d: {} for d in ("kick", "perc", "snare")}
    beats = meter.backbeats if meter.steps % 6 or score.spec["meter"] == "3/4" else [g + 4 for g in meter.groups]
    for section in score.sections:
        rng = _random(score, "drums", section.id)
        rows: dict[str, list[Note]] = {d: [] for d in made}
        for bar in range(section.bars):
            at, turn = bar * steps, bar % 4 == 3
            strong = [g for g in meter.groups if g not in meter.backbeats] or [0]
            if circle and section.energy >= 0.45:  # long, long, short: a step that a ring of people can walk to
                rows["kick"] += [Note(at + s, 1, 36, w) for s, w in ((6, 0.62), (12, 0.7)) if s < steps and steps != 12 or s == 6]
            for g in strong[:1] if wide else strong:
                rows["kick"].append(Note(at + g, 1, 36, 0.86 if g == 0 else 0.66))
            if wide and bar % 2 or not wide and rng.random() < 0.35:
                rows["kick"].append(Note(at + steps - 2, 1, 36, 0.42))
            if turn and not wide:
                rows["kick"].append(Note(at + steps - 4, 1, 36, 0.56))
            for s in range(0, steps, 2):
                if s in beats:
                    rows["perc"].append(Note(at + s, 1, 60, 0.74))
                elif section.energy >= 0.7 and rng.random() < 0.85:
                    rows["perc"].append(Note(at + s, 1, 60, 0.26 + 0.1 * (s in meter.groups)))
            rows["snare"] += [Note(at + b, 1, 60, rng.uniform(0.6, 0.72)) for b in meter.backbeats]
        for drum, notes in rows.items():
            if drum in section.enters and drum not in score.spec["without"]:
                made[drum][section.id] = sorted(notes, key=lambda n: n.step)
    for drum in ("kick", "perc", "snare", "hat"):
        score.parts.pop(drum, None)
    score.parts.update({d: v for d, v in made.items() if v})
