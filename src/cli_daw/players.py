"""Who plays a song, and how they play it.

Each song has a lineup: a few instruments with a clear job each, and softer layers around them. In a blind
test, lineups without those layers lost to stacked ones 4 times out of 4, so depth is not optional.
Parts are written for the way their instrument is played. Timing belongs to the group and not to
single notes: everyone drifts together, each player keeps a place in the beat, and nobody jumps
around from one note to the next. A drum machine stays exact, because that is how it sounds right.
"""

from __future__ import annotations

import math
import random
from typing import TYPE_CHECKING, Any

from . import bassist, character, drummer, guitar, kit, orchestra, riffs
from .theory import chord_scale, nearest

if TYPE_CHECKING:
    from .compose import Note, Score, Section

KIT = {"kick": ["Bass Drum 1"], "snare": ["Snare Drum, Modern 1 2", "Snare Drum, Modern 2 2"],
       "hat": ["Hi-Hat Cymbal 1"]}  # the closed one
PLUCKED = ["Concert harp", "Folk harp", "Kalimba, Kenya", "Kalimba, Tanzania", "Vibraphone", "Marimba"]
LIVE_SENDS = {"keys": -9, "lead": -8, "bass": -18, "kick": -13, "snare": -8, "hat": -11, "perc": -10, "pad": -8, "texture": -6, "counter": -6}
# What a lineup changes in the style's own settings. `cast` names the instruments that suit a part; one is
# picked for each song. Recorded solo strings, winds and brass are never cast for the melody: they have
# few layers and cannot swell, so on their own they give a song away as programmed.
BANDS: dict[str, dict[str, Any]] = {
    "trio": {  # piano, upright bass and drums in one room, with pads and strings behind them
        "swing": 0.3, "bpm_scale": 0.92, "pump": False, "warm_chords": 0, "pianos": {"earthy-piano": 1},
        "keys": "hands", "bass": "riff", "drummer": True, "pedal": ["keys", "lead"], "room": True, "tape": 0.3,
        "parts": {"keys": 0, "pad": 0.3, "bass": 0.4, "lead": 0.5, "texture": 0.6}, "drums": {"hat": 0.42, "kick": 0.45, "snare": 0.5},
        "layers": {"bass": 2, "lead": 3, "pad": 3}, "recorded": {**{p: [1] for p in ("keys", "lead", "kick", "snare", "hat")}, "bass": [0, 1], "pad": [0, 0.5, 0.6]},
        "cast": {"keys": ["earthy-piano"], "lead": ["earthy-piano"], "bass": ["Double bass, plucked"], **KIT},
        "levels": {"keys": -20.5, "lead": -18.5, "bass": -19.5, "pad": -23.5, "texture": -28, "kick": -21, "snare": -22, "hat": -31},
        "echo_less": 4, "sends": LIVE_SENDS, "reverb": {"level": -25, "decay": 0.3},
        "master": {"loudness": -13, "highs": -16, "air": -23}},
    "electric": {  # Rhodes, a synth bass and a drummer, with synths and strings behind them
        "swing": 0.26, "pump": False, "warm_chords": 0, "pianos": {"electric-piano": 1},
        "keys": "hands", "bass": "riff", "drummer": True, "pedal": ["keys"], "room": True, "tape": 0.35,
        "parts": {"keys": 0, "pad": 0.3, "bass": 0.4, "lead": 0.55, "texture": 0.6}, "drums": {"hat": 0.42, "kick": 0.45, "snare": 0.5, "perc": 0.8},
        "layers": {"bass": 2, "lead": 3, "pad": 3}, "recorded": {"keys": [1], "pad": [0, 0.5, 0.6], "kick": [1], "snare": [1], "hat": [1], "perc": [1]},
        "cast": {"keys": ["Rhodes"], "lead": ["Vibraphone", "", ""], **KIT,
                 "kick": ["Low Punch", "Warm Rounded Thump", "Bass Drum 1"], "perc": ["Shaker, Small", "Tambourine", "Conga", "Dry Seed Shaker", "Pebble Tick"]},
        "levels": {"keys": -20.5, "lead": -19, "bass": -18.5, "pad": -23.5, "texture": -28, "kick": -20, "snare": -21.5, "hat": -30, "perc": -31},
        "echo_less": 4, "sends": LIVE_SENDS, "reverb": {"level": -25.5, "decay": 0.3},
        "master": {"loudness": -12, "highs": -15, "air": -21}},
    "machines": {  # synths and a drum machine, with two or three layers on each main part
        "synthetic": True, "warm_chords": 0, "pianos": {}, "recorded": {}, "cast": {}, "exact": True,
        "parts": {"pad": 0, "keys": 0.38, "bass": 0.36, "lead": 0.55},
        "drums": {"kick": 0.4, "hat": 0.48, "snare": 0.55, "perc": 0.85},
        "layers": {"pad": 3, "keys": 2, "bass": 3, "lead": 3, "kick": 1, "snare": 2}},
    "chamber": {  # a piano alone, then string sections and synths around it
        "warm_chords": 0, "pianos": {"earthy-piano": 1}, "keys": "hands", "pedal": ["keys", "lead"], "tape": 0.2,
        "parts": {"keys": 0, "lead": 0.3, "bass": 0.45, "pad": 0.4, "texture": 0.7}, "drums": {},
        "layers": {"pad": 3, "lead": 2, "texture": 2}, "recorded": {"keys": [1], "lead": [1], "pad": [1, 1, 0]},
        "cast": {"keys": ["earthy-piano"], "lead": ["earthy-piano"], "pad": ["Cellos", "Violas"]},
        "levels": {"keys": -20.5, "lead": -18.5, "bass": -23, "pad": -22.5, "texture": -27, "kick": -27, "snare": -29, "hat": -34, "perc": -31},
        "master": {"loudness": -16, "highs": -18, "air": -25}},
    "drift": {  # synth pads that move slowly around one plucked instrument
        "warm_chords": 0, "pianos": {}, "tape": 0.25,
        "parts": {"pad": 0, "texture": 0.35, "keys": 0.3, "bass": 0.35, "lead": 0.5}, "drums": {"kick": 0.5, "hat": 0.6, "perc": 0.4, "snare": 2},
        "layers": {"pad": 3, "texture": 2, "lead": 2, "keys": 2, "bass": 2},
        "recorded": {"keys": [1], "pad": [0, 0.6, 0.5], "lead": [0, 0.4]}, "cast": {"keys": PLUCKED}},
}
BANDS["orchestra"] = orchestra.BAND
BANDS["folk"] = {  # a guitarist, a second plucked instrument with the tune, an upright bass and hand drums. guitar.STYLES says more
    "swing": 0.0, "pump": False, "warm_chords": 0, "pianos": {}, "keys": "guitar", "bass": "two-beat", "drummer": True, "room": True, "tape": 0.25,
    "parts": {"keys": 0, "lead": 0.45, "bass": 0.4, "pad": 0.55, "texture": 2}, "drums": {"kick": 0.5, "perc": 0.55, "snare": 0.85, "hat": 2},
    "layers": {"keys": 1, "lead": 1, "bass": 1, "pad": 1, "texture": 1, "kick": 1, "perc": 1, "snare": 1},
    "recorded": {p: [1] for p in ("keys", "lead", "bass", "pad", "kick", "perc", "snare")},
    "levels": {"keys": -19.5, "lead": -19, "bass": -21, "pad": -26, "texture": -30, "kick": -23.5, "snare": -28, "hat": -34, "perc": -31},
    "echo_less": 6, "sends": LIVE_SENDS, "reverb": {"level": -25, "decay": 0.35}, "master": {"loudness": -14, "highs": -15, "air": -22}}
SPAN = 16  # semitones one hand can reach
DRUMS = ("kick", "snare", "hat", "perc")
LAYERED = "layered"  # the earlier way of building: recordings and synths stacked on every part


BANDS["cyberpunk"] = {  # a motor, a current and a figure of a few notes. machine.py says how they move
    "synthetic": True, "exact": True, "pump": True, "warm_chords": 0, "pianos": {}, "recorded": {}, "bass": "engine", "keys": "machine",
    "parts": {"pad": 0, "bass": 0.3, "lead": 0.55, "texture": 0.64, "keys": 0.64}, "drums": {"kick": 0.4},
    "layers": {"pad": 2, "texture": 1, "keys": 1, "lead": 1, "bass": 2, "kick": 1},
    "cast": {"pad": ["Trapped Current"], "bass": ["Squelch Pulse Bass", "Engine Pulse Bass", "Open Swell Bass"], "keys": ["Hollow Machine Pluck"], "texture": ["Evolving Texture"], "kick": ["Low Punch", "Warm Rounded Thump"],
             "lead": ["Twin Saw Pluck", "Octave Shadow Pluck", "Threat Pluck", "Friction Saws"]},
    "echoes": {"lead": -6}, "lead_margin": -3.0, "chord_styles": {"drone": 1}, "shapes": {"journey": 3, "build": 2}, "grooves": {"four": 1}}


def lineup(base: dict[str, Any], spec: dict[str, Any], rng: random.Random) -> str:
    """The lineup for a song: one that can play what was asked for, picked by the seed."""
    wanted, options = spec.get("sounds", {}), dict(base.get("bands", {}))
    if wanted.get("recorded") == "none":
        options = {b: w for b, w in options.items() if BANDS[b].get("synthetic")}
    elif wanted.get("recorded") == "all":
        options = {b: w for b, w in options.items() if b in ("trio", "chamber", "folk")}
    elif "keys" in wanted:
        options = {b: w for b, w in options.items() if BANDS[b].get("keys") == "hands"}
    return rng.choices(list(options), list(options.values()))[0] if options else LAYERED


def cast(base: dict[str, Any], spec: dict[str, Any], part: str) -> str:
    """The instrument chosen for a part, or nothing if any fitting sound will do."""
    from .compose import chance
    wanted, names = spec.get("sounds", {}), base.get("cast", {}).get(part, [])
    if not names or wanted.get("recorded") == "none" or part == "bass" and wanted.get("bass") == "sub":
        return ""
    if "keys" in wanted and (part == "keys" or part == "lead" and names == ["earthy-piano"]):
        return wanted["keys"]
    return chance(spec, "sounds", "cast", part).choice(names)


# The keys of the instruments that a word can bring in. A part written for one of them stays on these.
REACH = {"Balafon": (60, 91), "Bassoon": (34, 75), "Button accordion": (36, 96), "Clarinet": (50, 90), "Concert harp": (28, 102),
         "Dan tranh": (47, 84), "Double bass, plucked": (24, 60), "Flute": (60, 96), "FM clavinet": (28, 90), "Folk harp": (36, 93), "French horn": (33, 77), "Glockenspiel": (67, 96),
         "Guitar banjo": (38, 86), "Hand chimes": (60, 97), "Harpsichord": (29, 84), "Hungarian zither": (62, 95), "Kalimba, Kenya": (59, 84),
         "Kalimba, Tanzania": (43, 98), "Marimba": (41, 96), "Mbira": (46, 82), "Nylon guitar": (32, 86), "Ocarina": (69, 86), "Organ, quiet": (36, 96),
         "Pipe organ, loud": (36, 96), "Player piano, old": (24, 104), "Renaissance organ": (36, 89), "Soprano sax": (58, 89), "Strumstick": (48, 84), "Synth choir": (36, 96),
         "Tenor sax": (44, 89), "Transistor organ": (24, 84), "Trombone": (34, 65), "Trumpet, muted": (58, 84), "Tuba": (29, 62),
         "Tubular bells, church-like": (60, 77), "Vibraphone": (53, 89), "Violin": (55, 96), "Violins, plucked": (55, 86), "Voice, ah": (48, 70), "Xylophone": (55, 96)}


def invite(base: dict[str, Any], spec: dict[str, Any]) -> None:
    """Give the seats of a band to the instruments that were asked for. They are recordings, and they play first."""
    asked = spec.get("sounds", {}).get("cast", {})
    if not asked:
        return
    base["cast"] = {**base.get("cast", {}), **asked}
    counts = {p: base["layers"].get(p, 1) for p in asked}
    base["layers"] = {**base["layers"], **{p: 1 for p in asked if p != "pad"}}  # nobody doubles them, or they would not be recognized
    base["recorded"] = {**base["recorded"], **{p: [1] * (min(counts[p], len(names)) if p == "pad" else 1) + base["recorded"].get(p, [])[1:] for p, names in asked.items()}}
    base["pedal"] = [p for p in base.get("pedal", ()) if p not in asked]  # nobody holds the pedal of a harpsichord
    if base.get("seated") and "perc" in asked:  # a drummer from elsewhere joins the orchestra
        base["drums"], base["levels"], base["sends"] = {**base["drums"], "perc": 0.6}, {**base["levels"], "perc": -27}, {**base["sends"], "perc": -9}
    if base.get("seated") and orchestra.GROWLER in asked.get("texture", ()):  # the low drums come sooner, and stand further in front
        base["parts"], base["drums"] = {**base["parts"], "timpani": orchestra.RISES["timpani"], "horns": 0.5}, {**base["drums"], "kick": orchestra.RISES["kick"], "perc": 0.3}
        base["levels"] = {**base["levels"], "timpani": -20, "kick": -20, "perc": -25.5}


def within_reach(score: Score) -> None:
    """Move the parts of the invited players to where their instruments have notes: the whole part by octaves, and what is still outside one by one."""
    for part in score.spec.get("sounds", {}).get("cast", {}):
        name = cast(score.base, score.spec, part)
        if part not in score.parts or name not in REACH or score.base.get("seated") and (part != "keys" or orchestra.fights(score)):
            continue
        low, high = REACH[name]
        pitches = [n.pitch for notes in score.parts[part].values() for n in notes]
        move = max((0, 12, -12, 24, -24), key=lambda m: sum(low <= p + m <= high for p in pitches))
        for section, notes in score.parts[part].items():
            kept: dict[tuple[float, int], Note] = {}
            for n in notes:
                n.pitch += move
                while n.pitch < low:
                    n.pitch += 12
                while n.pitch > high:
                    n.pitch -= 12
                if (n.step, n.pitch) not in kept or n.length > kept[n.step, n.pitch].length:
                    kept[n.step, n.pitch] = n
            score.parts[part][section] = list(kept.values())


def guest(base: dict[str, Any], spec: dict[str, Any]) -> bool:
    """Whether the tune is played on top of a piano that already fills the song with both hands. When the pianist plays it, it is no guest."""
    return base.get("keys") == "hands" and not cast(base, spec, "lead") == cast(base, spec, "keys") != ""


# Two bars of chords for the right hand, as (step, length, weight). Taken over by the melody when it plays.
COMPS = (
    (((0, 6, 0.6), (6, 5, 0.35), (11, 5, 0.45)), ((0, 10, 0.55), (14, 2, 0.4))),
    (((0, 3, 0.5), (6, 10, 0.6)), ((3, 5, 0.4), (10, 6, 0.55))),
    (((0, 11, 0.6), (11, 5, 0.4)), ((4, 4, 0.35), (8, 3, 0.5), (14, 2, 0.4))),
)
# Two bars for the bass, as (step, length, degree, weight). "to" leads into the next chord.
RIFFS = (
    (((0, 6, "root", 0.9), (6, 3, "root", 0.45), (10, 4, "fifth", 0.6)), ((0, 9, "root", 0.85), (11, 3, "octave", 0.5), (14, 2, "to", 0.55))),
    (((0, 9, "root", 0.9), (10, 6, "fifth", 0.55)), ((0, 6, "root", 0.85), (8, 4, "seventh", 0.55), (12, 4, "to", 0.6))),
    (((0, 11, "root", 0.9), (14, 2, "root", 0.4)), ((3, 6, "root", 0.7), (10, 4, "fifth", 0.6), (14, 2, "to", 0.5))),
)


def write(score: Score) -> None:
    """Replace the written accompaniment with what the band plays. The harmony, form and melody stay."""
    base = score.base
    if "lead" in base.get("pedal", ()):
        _melody(score)
    if base["keys"] == "guitar":
        guitar.write(score)
        if base["bass"] == "rock" and score.spec["meter"] == "4/4":
            _drums(score)
            riffs.kick(score)
        return
    if base["keys"] == "hands":
        _piano(score)
    if base["bass"] == "riff":
        _bass(score)
    if base.get("seated"):
        orchestra.write(score)
    if base.get("drummer") and score.spec["meter"] == "4/4":
        _drums(score)


def arrange(score: Score) -> None:
    """Decide who rests, once it is known what everybody would play."""
    if score.base.get("seated") or score.base["keys"] == "machine":
        return  # these have their own plan for who plays when
    _breathe(score)
    _contrast(score)


def _within(pattern: tuple[Any, ...], steps: int) -> list[Any]:
    """The part of a 4/4 pattern that fits into a bar of this length."""
    return [(s, min(n, steps - s), *rest) for s, n, *rest in pattern if s < steps]

def _crowd(score: Score) -> list[str]:
    """The parts, drums aside, that hardly ever rest."""
    playing = {p: sum(s.bars for s in score.sections if v.get(s.id)) for p, v in score.parts.items() if p not in DRUMS}
    return [p for p, bars in playing.items() if bars >= 0.95 * score.bars]


def _breathe(score: Score) -> None:
    """When too many parts play all the time, each takes a turn at resting in one of the quieter sections."""
    quiet = sorted(score.sections, key=lambda s: (s.energy, s.start))[:max(1, len(score.sections) - 1)]
    for turn, part in enumerate(p for p in ("texture", "pad", "keys", "lead", "counter") if p in _crowd(score) and p != score.base.get("double")):
        if len(_crowd(score)) <= 3 or len(score.sections) < 2:
            break
        section = quiet[turn % len(quiet)]
        score.parts[part].pop(section.id, None)
        section.enters.pop(part, None)


def _contrast(score: Score) -> None:
    """Two sections in a row never have the same players: in the calmer one, somebody sits out."""
    def here(section: Section) -> set[str]:
        return {p for p, v in score.parts.items() if v.get(section.id)}
    rested: list[str] = []
    order = score.sections
    for i in [*range(len(order) - 1)] * 3:  # a change can make a section like its other neighbor
        a, b = order[i], order[i + 1]
        if orchestra.wild(score):
            break
        if len(here(a)) < 3 or here(a) != here(b):
            continue
        for at in sorted((i, i + 1), key=lambda k: order[k].energy):
            calm = order[at]
            big = calm.kind in ("chorus", "peak")  # keeps its backbeat and its tune
            beside = [here(order[k]) for k in (at - 1, at + 1) if 0 <= k < len(order)]
            tunes = sum(bool(v) for v in score.parts.get("lead", {}).values())
            options = [p for p in (("perc", "pad", "texture", "hat", "keys") if big else ("perc", "snare", "pad", "texture", "hat", *(["lead"] if tunes > 3 else [])))
                       if p in here(calm) and here(calm) - {p} not in beside and p != score.base.get("double") and not (p == "perc" and kit.floor(score.spec))]  # no rock band without its guitars, and no beat without who keeps it
            if options:
                part = min(options, key=lambda p: (rested.count(p), options.index(p)))
                rested.append(part)
                score.parts[part].pop(calm.id)
                calm.enters.pop(part, None)
                break


def _hand(voices: list[int], low: int, most: int = 4) -> list[int]:
    """The top notes of a chord that one hand can reach."""
    top = max(voices)
    return [p for p in voices if p > low + 2 and top - p <= SPAN - 2][-most:]


def _random(score: Score, layer: str, *where: object) -> random.Random:
    from .compose import chance
    return chance(score.spec, layer, "band", *where)


def _melody(score: Score) -> None:
    """The right hand sings: notes ring until the next one, a few held ones are approached from just below, and the
    biggest sections add octaves."""
    from .compose import Note
    result = {}
    for section in score.sections:
        written = score.parts.get("lead", {}).get(section.id)
        if not written:
            continue
        rng, notes = _random(score, "melody", section.id), []
        end = section.bars * score.meter.steps
        for i, n in enumerate(written):
            gap = (written[i + 1].step if i + 1 < len(written) else end) - n.step
            chord, _ = section.chord(n.step / score.meter.steps)
            length = max(n.length, min(gap, 8)) if n.pitch % 12 in chord.tones else min(n.length, gap)
            if n.length >= 6 and n.accent > 0.9 and n.step >= 1 and rng.random() < 0.2:  # a crushed note, slipping in from below
                notes.append(Note(n.step - 0.28, 0.45, n.pitch - (1 if n.pitch % 12 in chord.tones else 2), n.accent * 0.45))
            notes.append(Note(n.step, length, n.pitch, n.accent))
            if section.energy > 0.85 and n.accent > 0.9 and n.pitch - 12 > 59:
                notes.append(Note(n.step, length, n.pitch - 12, n.accent * 0.55))
        result[section.id] = sorted(notes, key=lambda n: n.step)
    score.parts["lead"] = result


def _piano(score: Score) -> None:
    from .compose import Note
    steps, result = score.meter.steps, {}
    comp = _random(score, "keys", "comp").choice(COMPS)
    for section in score.sections:
        if "keys" not in section.enters:
            continue
        rng, notes = _random(score, "keys", section.id), []
        sung = {int(n.step) // steps for n in score.parts.get("lead", {}).get(section.id, []) if n.accent > 0.3}
        has_bass, solo = section.id in score.parts.get("bass", {}), section.energy < 0.45
        starts = {bar for bar, _, _ in section.chords}
        for bar in range(section.bars):
            at = bar * steps
            chord, voices = section.chord(bar)
            # The left hand is the bass until a bass player arrives. Then it moves up and thins out.
            low = nearest(52 if has_bass else 40, (chord.low,), 46 if has_bass else 33, 57 if has_bass else 45)
            if bar in starts or not has_bass:
                notes.append(Note(at, steps, low, 0.45 if has_bass else 0.6))
                if not has_bass:
                    notes.append(Note(at + (steps // 2 if solo else 6), steps // 2, low + (7 if (chord.low + 7) % 12 in chord.tones else 12), 0.35))
            hand = _hand(voices, low)
            if solo:  # alone, the chord is opened slowly instead of struck
                spots = [s for s in ((2, 4, 6, 10) if bar % 2 == 0 else (4, 8, 11, 14)) if s < steps]
                for spot, pitch in zip(spots, hand if bar % 2 == 0 else hand[::-1]):
                    if rng.random() < 0.85:
                        notes.append(Note(at + spot, steps - spot, pitch, 0.5 if pitch == max(hand) else 0.32))
                continue
            pattern = _within(comp[bar % 2], steps)
            if bar in sung:
                pattern = pattern[:1]
            elif rng.random() < 0.2 and len(pattern) > 1:
                pattern = pattern[:-1]
            for step, length, weight in pattern:
                now, voices_now = section.chord(bar + step / steps)
                following = section.chord(min(section.bars - 0.01, bar + 1))[1]
                chosen = following if step >= steps - 2 else voices_now  # late chords belong to the next bar
                hand = _hand(chosen, low, 3 if bar in sung else 4)
                for pitch in hand:
                    notes.append(Note(at + step, length, pitch, weight * (1 if pitch == max(hand) and bar not in sung else 0.72)))
        result[section.id] = sorted(notes, key=lambda n: (n.step, n.pitch))
    score.parts["keys"] = result


def _bass(score: Score) -> None:
    from .compose import Note
    steps, result, before = score.meter.steps, {}, 36
    riff = _random(score, "bass", "riff").choice(RIFFS)
    for section in score.sections:
        if "bass" not in section.enters:
            continue
        rng, notes = _random(score, "bass", section.id), []
        for bar in range(section.bars):
            chord, _ = section.chord(bar)
            before = root = nearest(before if abs(before - 35) < 7 else 35, (chord.low,), 29, 42)
            following = section.chord(bar + 1)[0] if bar + 1 < section.bars else chord
            for step, length, degree, weight in _within(riff[bar % 2], steps):
                if step and section.energy < 0.5 and degree != "to":
                    continue
                if weight < 0.6 and rng.random() < 0.15:
                    continue
                pitch = {"root": root, "octave": root + 12, "fifth": nearest(root + 6, chord.tones[1:], root + 3, root + 10),
                         "seventh": nearest(root + 10, chord_scale(chord, score.key), root + 8, root + 11)}.get(degree)
                if pitch is None:
                    goal = nearest(root, (following.low,), 29, 42)
                    pitch = goal + (rng.choice((-1, 2)) if goal >= root else 1)
                    if following.low == chord.low:
                        pitch = nearest(root + 7, chord.tones, root + 3, root + 10)
                notes.append(Note(bar * steps + step, length, pitch, weight))
        result[section.id] = notes
    score.parts["bass"] = result


def _drums(score: Score) -> None:
    from .compose import GROOVES, Note
    steps = score.meter.steps
    groove = GROOVES.get(score.spec["groove"], GROOVES["boom-bap"])
    made: dict[str, dict[str, list[Note]]] = {d: {} for d in ("kick", "snare", "hat")}
    for section in score.sections:
        rng = _random(score, "drums", section.id)
        rows: dict[str, list[Note]] = {d: [] for d in made}
        for bar in range(section.bars):
            at = bar * steps
            for s in groove.kick[bar % 2]:
                if not (s not in (0, 8) and rng.random() < 0.15):
                    rows["kick"].append(Note(at + s, 1, 36, 0.9 if s == 0 else 0.7 if s == 8 else 0.45))
            for s in range(0, steps, 2):
                if rng.random() < 0.04:
                    continue
                rows["hat"].append(Note(at + s, 1, 60, 0.7 if s % 8 == 0 else 0.5 if s % 4 == 0 else 0.25))
            if rng.random() < 0.3:
                rows["hat"].append(Note(at + rng.choice((7, 15)), 1, 60, 0.12))
        if drummer.rocks(score):
            rows["kick"] = drummer.bass_drum(score, section)
        rows["snare"], busy = drummer.snare(score, section, [list(b) for b in groove.kick], max(0.55, groove.ghosts))
        rows["hat"] = drummer.hats(score, section, [n for n in rows["hat"] if not any(a <= n.step < b for a, b in busy)])  # both hands are on the snare
        for drum, notes in rows.items():
            if drum in section.enters and score.spec["drums"] and drum not in score.spec["without"]:
                made[drum][section.id] = sorted(notes, key=lambda n: n.step)
    for drum in made:
        score.parts.pop(drum, None)
    score.parts.update({d: v for d, v in made.items() if v})


OPEN_HAT = 63  # the written key of a hi-hat that is struck open and then shut with the foot. 60 is closed


def open_hats(score: Score) -> None:
    """A drummer keeps time on closed hats. Now and then one opens just before a new phrase, and the foot shuts it again.
    Which bars get one is a choice, so it is drawn, and it never happens twice in a row."""
    steps = score.meter.steps
    for section in score.sections:
        notes = score.parts.get("hat", {}).get(section.id)
        if not notes or section.energy < 0.5:
            continue
        rng, last = _random(score, "drums", "open hats", section.id), -steps
        for bar in range(3, section.bars, 4):
            at = bar * steps + steps - 2  # the last eighth of the phrase
            here = next((n for n in notes if n.step == at), None)
            if here and at - last > 4 * steps and rng.random() < 0.6:
                here.pitch, here.accent, last = OPEN_HAT, max(here.accent, 0.6), at
                notes[:] = [n for n in notes if n is here or not at <= n.step < at + 2]  # it rings alone


# ---------------------------------------------------------------- how they play it

# player: softest and loudest key press, place in the beat in ms, how far it wanders in ms
PLAYERS = {"keys": (36, 84, 4, 6), "guitar": (26, 116, 2, 5), "lead": (50, 104, 12, 8), "bass": (62, 104, 7, 4), "electric bass": (18, 120, 3, 3), "kick": (58, 104, 0, 3),
           "snare": (22, 104, 14, 4), "hat": (34, 84, 3, 4), "rock hat": (26, 104, 2, 5), "perc": (34, 88, 5, 5), "pad": (48, 84, 0, 8),
           "texture": (46, 78, 0, 10), "counter": (42, 94, 12, 8),
           "horns": (40, 104, 6, 7), "winds": (44, 88, 4, 8), "timpani": (30, 112, 0, 4)}
# Slow sounds are played early, so that they speak on time. Everything starts this much later to make room, in ms.
HEADROOM = 40


def early(attack_ms: float, most: float = HEADROOM) -> float:
    """How far ahead a sound is played. A note is felt before it has reached its full level."""
    return min(most, 0.7 * attack_ms)


def _wander(score: Score, bar: float) -> float:
    """Milliseconds the whole group is early or late. It moves slowly, so it is felt and not heard."""
    rng = _random(score, "form", "time")
    a, b, c = (rng.uniform(0, 2 * math.pi) for _ in range(3))
    return 5 * math.sin(2 * math.pi * bar / 7.3 + a) + 4 * math.sin(2 * math.pi * bar / 3.1 + b) + 2 * math.sin(2 * math.pi * bar / 1.7 + c)


def ease(score: Score, section: Section, bar: float) -> float:
    """Milliseconds by which everybody leans back into the end of a phrase. The next bar is on time again."""
    if score.spec.get("purpose") == "dance" or score.base.get("exact"):
        return 0.0
    left = min(4 - bar % 4 if bar % 8 >= 4 else 9.0, section.bars - bar)
    far = (90 if score.base.get("seated") else 45) * min(1.0, 75 / score.spec["bpm"]) * (0.3 if score.base.get("drummer") else 1.0)
    return far * (1 - left) ** 2 * (1.0 if section.bars - bar <= 1 else 0.6) if 0 < left < 1 else 0.0


def _phrases(onsets: list[tuple[float, float, int]], steps: int) -> dict[float, float]:
    """How hard to lean on each melody note: every phrase grows toward its goal and then lets go.

    The goal is the longest note, or the highest of the long ones. A rest ends a phrase.
    """
    result: dict[float, float] = {}
    phrase: list[tuple[float, float, int]] = []
    for i, note in enumerate(onsets):
        phrase.append(note)
        if i + 1 < len(onsets) and onsets[i + 1][0] - note[0] <= max(6, note[1] + 2) and onsets[i + 1][0] - phrase[0][0] < 2 * steps:
            continue
        goal = max(range(len(phrase)), key=lambda k: (min(phrase[k][1], 8) + phrase[k][2] / 12, k))
        for k, (step, length, _) in enumerate(phrase):
            if len(phrase) == 1:  # notes that stand alone make their phrase together, over four bars
                result[step] = 0.1 + 0.7 * math.sin(math.pi * (0.12 + 0.76 * (step / steps % 4) / 4))
                continue
            near = (k + 1) / (goal + 1) if k <= goal else 1 - 0.75 * (k - goal) / (len(phrase) - goal)
            result[step] = 0.34 + 0.4 * near - 0.08 * (length < 2 and k != goal)
        phrase = []
    return result


FOLLOW = {"bass": 0.24, "keys": 0.2, "pad": 0.2, "horns": 0.14, "winds": 0.14}  # how far a part grows and falls with the melody


def tide(score: Score, section: Section) -> list[float]:
    """How high the melody's wave stands in each bar, from -1 to 1. Everybody who accompanies it listens to this.

    A bar in which the melody rests lies between its neighbors. Without a melody there is nothing to follow.
    """
    steps, onsets = score.meter.steps, {}
    for n in score.parts.get("lead", {}).get(section.id, []):
        onsets.setdefault(n.step, []).append(n)
    if len(onsets) < 3 or section.bars < 2:
        return [0.0] * section.bars
    sung = [(s, max(n.length for n in c), max(n.pitch for n in c)) for s, c in sorted(onsets.items())]
    lean, middle = _phrases(sung, steps), sum(p for _, _, p in sung) / len(sung)
    bars: list[list[float]] = [[] for _ in range(section.bars)]
    for step, _, pitch in sung:
        bars[max(0, min(section.bars - 1, int(step // steps)))].append(lean[step] + (pitch - middle) / 40)
    known = {i: sum(b) / len(b) for i, b in enumerate(bars) if b}
    if len(known) < 2:
        return [0.0] * section.bars
    heights = []
    for i in range(section.bars):
        before, after = max((k for k in known if k <= i), default=min(known)), min((k for k in known if k >= i), default=max(known))
        heights.append(known[before] + (known[after] - known[before]) * ((i - before) / (after - before) if after > before else 0))
    low, high = min(heights), max(heights)
    return [0.0] * section.bars if high - low < 0.02 else [2 * (h - low) / (high - low) - 1 for h in heights]


def _long_goals(score: Score, section: Section) -> dict[float, tuple[int, float]]:
    """The long notes that a phrase of the melody was heading for: step, then pitch and length."""
    onsets: dict[float, list[Note]] = {}
    for n in score.parts.get("lead", {}).get(section.id, []):
        onsets.setdefault(n.step, []).append(n)
    sung = [(s, max(n.length for n in c), max(n.pitch for n in c)) for s, c in sorted(onsets.items())]
    lean = _phrases(sung, score.meter.steps)
    return {step: (pitch, length) for step, length, pitch in sung if length >= 5 and lean[step] >= 0.7}


def bearers(score: Score, part: str, section: Section) -> dict[float, float]:
    """The notes that carry the message, and how much rests on each, from 0 to 1.

    Such a note trembles because it matters, and it grows while it trembles: it is handed on at its strongest, and does not fade.
    A song that is listened to has one greatest moment. Everything else stays below it, or there would be none.
    """
    if part != "lead" or score.spec["performance"]["style"] == "rigid":
        return {}
    found = {step: 0.6 for step in _long_goals(score, section)}
    if score.spec.get("purpose") == "listen" and not score.seamless:
        all_of_them = [(s.energy, pitch, length, s.id, step) for s in score.sections for step, (pitch, length) in _long_goals(score, s).items()]
        if all_of_them and (top := max(all_of_them, key=lambda g: g[:3]))[3] == section.id:
            found[top[4]] = 1.0
    return found


def played(steps: dict[float, float], notes: list[dict[str, Any]]) -> dict[int, float]:
    """The same notes as they were played: by tick instead of by written step."""
    from .compose import STEP
    result = {}
    for step, weight in steps.items():
        near = min((n["tick"] for n in notes), key=lambda t: abs(t - step * STEP), default=None)
        if near is not None and abs(near - step * STEP) < STEP:
            result[near] = weight
    return result


REST, STREAM = 0.74, ("pad", "lead", "counter", "bass", "texture")  # the usual expression, and the parts that a hand keeps shaping


def current(score: Score, part: str, section: Section, notes: list[dict[str, Any]], size: int) -> list[dict[str, Any]]:
    """The hand that goes on shaping a note after it was struck: a stream of expression for instruments that listen to it.

    One line runs through the whole section and follows the melody, and each held note blooms and lets go on top of it. The line
    returns to the same value at both ends, so sections join without a jump, and a note never begins with a leap in tone.
    """
    from .compose import STEP
    if part not in STREAM or score.spec["performance"]["style"] == "rigid" or not notes:
        return []
    bar, waves = score.meter.steps * STEP, tide(score, section)
    deep = 0.17 if part == "bass" else 0.2
    held: list[tuple[int, int]] = []  # stretches in which something is held, chords counted once
    for n in sorted(notes, key=lambda n: n["tick"]):
        if n["duration"] < 4 * STEP:
            continue
        begin, end = n["tick"], min(size, n["tick"] + n["duration"])
        if held and begin - held[-1][0] < STEP:
            held[-1] = held[-1][0], max(held[-1][1], end)
            continue
        if held and begin < held[-1][1]:
            held[-1] = held[-1][0], begin
        held.append((begin, end))
    bearing, second = played(bearers(score, part, section), notes), 960 * score.spec["bpm"] / 60
    carried = [(n["tick"], min(size, n["tick"] + n["duration"]), bearing[n["tick"]]) for n in notes
               if n["tick"] in bearing and n["duration"] >= 4 * STEP]
    held = [h for h in held if h[0] not in {c[0] for c in carried}]
    points: list[dict[str, Any]] = []
    for tick in range(0, size, STEP // 4 if carried else STEP // 2):
        at = tick / bar - 0.5
        i, part_of = max(0, min(len(waves) - 1, math.floor(at))), max(0.0, min(1.0, at - math.floor(at)))
        wave = waves[i] + (waves[min(len(waves) - 1, i + 1)] - waves[i]) * (part_of if at >= 0 else 0)
        edge = min(1.0, tick / bar, (size - tick) / bar)
        value = REST + 0.13 * wave * edge
        for begin, end in held:
            if begin <= tick < end:
                gone = (tick - begin) / (end - begin)
                value += deep * math.sin(math.pi * gone ** 0.8) ** 1.5  # it opens sooner than it closes
        for begin, end, weight in carried:
            if begin <= tick < end:  # nearly breaks, wavers, and grows through it until the last moment
                gone, age = (tick - begin) / (end - begin), (tick - begin) / second
                waver = 0.04 * math.sin(2 * math.pi * (2.3 * age + 0.4 * math.sin(1.7 * age))) * math.sin(math.pi * min(1, gone * 1.05))
                go = max(0.18, min(0.5, 2.5 * STEP / (end - begin)))  # letting go takes a moment, also after a short note
                grows = math.sin(math.pi / 2 * gone / (1 - go)) ** 2 if gone < 1 - go else math.cos(math.pi / 2 * (gone - 1 + go) / go) ** 2
                value += weight * ((0.97 - value) * grows + waver - 0.17 * math.sin(math.pi * min(1, gone / 0.55)))
        value = round(max(0.35, min(1.0, value)), 3)
        if not points or abs(points[-1]["value"] - value) >= 0.012:
            points.append({"tick": tick, "number": 11, "value": value})
    return points


ASIDE = 0.4  # how far a voice of a held chord steps back while another one speaks


def voices_apart(part: str, notes: list[dict[str, Any]], size: int) -> list[dict[str, Any]]:
    """A held chord as several players: each voice opens and gives way in its own time, below the line that they all share.

    A voice that has just moved speaks first, because that is what changed. The top one never steps far back. For one voice alone
    there is nobody to give way to. Only instruments that can shape single notes hear any of this.
    """
    from .compose import STEP
    if part not in ("pad", "texture"):
        return []
    chords: list[list[dict[str, Any]]] = []
    for n in sorted(notes, key=lambda n: (n["tick"], n["pitch"])):
        if chords and n["tick"] - chords[-1][0]["tick"] < STEP:
            chords[-1].append(n)
        else:
            chords.append([n])
    points: list[dict[str, Any]] = []
    for turn, chord in enumerate(chords):
        begin = chord[0]["tick"]
        before = {n["pitch"] for c in chords[max(0, turn - 6):turn] for n in c if n["tick"] + n["duration"] > begin - 2 * STEP}
        along = {n["pitch"] for c in chords[max(0, turn - 6):turn + 1] for n in c if n["tick"] + n["duration"] > begin + 2 * STEP}
        waiting = 0
        for n in sorted(chord, key=lambda n: n["pitch"]):
            moved = bool(before) and n["pitch"] not in before
            crest = 0.3 if moved else (0.5, 0.78, 0.64)[(waiting + turn) % 3]
            waiting += not moved
            if len(along) < 2 or n["duration"] < 6 * STEP:
                continue
            deep, last = ASIDE * (0.45 if n["pitch"] == max(along) else 1), None
            for tick in range(n["tick"], min(size, n["tick"] + n["duration"]), STEP // 2):
                gone = (tick - n["tick"]) / n["duration"]
                value = round(1 - deep * (1 - math.exp(-(((gone - crest) / 0.27) ** 2))), 3)
                if last is None or abs(last - value) >= 0.012:
                    points.append({"tick": tick, "number": 11, "pitch": n["pitch"], "value": value})
                    last = value
    return sorted(points, key=lambda p: p["tick"])


def voicing(pitch: int, chord: list[int]) -> float:
    """Two hands do not strike a chord as one block: the top note sings, the lowest carries, and the ones between step back."""
    if len(chord) < 3:
        return 0.0
    return 0.07 if pitch == max(chord) else 0.0 if pitch == min(chord) else -0.06


# Milliseconds a singer leans: into the beat when sure of the way, behind it in doubt.
LEANS = {"determined": -16, "hesitant": 9, "fulfilled": 4, "": 0}
JOINS = {"hesitant": 2, "determined": 0, "fulfilled": 7, "": 4}  # semitones: the widest step that is still one gesture


def slurs(notes: list[Note], how: str = "", longest: float = 16) -> set[float]:
    """The steps of the notes that lead into the next one without a new attack.

    Neighbors in one breath are joined. A leap, a repeated note, a rest and a strong landing begin anew, and
    after about a bar the player needs a new bow or breath. A slide that the composer wrote is always joined.
    """
    joined: set[float] = set()
    begin = notes[0].step if notes else 0.0
    for a, b in zip(notes, notes[1:]):
        apart = abs(b.pitch - a.pitch)
        if apart and a.slide:
            joined.add(a.step)
        elif a.slide is None and b.step > a.step and b.step - a.step - a.length <= 0.5 and 0 < apart <= JOINS[how] and not (b.accent >= 0.85 and apart > 2) \
                and b.step + b.length - begin <= longest:
            joined.add(a.step)
        else:
            begin = b.step
    return joined


def _held(score: Score, part: str) -> bool:
    """Parts made of long, even notes: that is their job."""
    return part in ("pad", "texture", "horns", "winds") or part == "bass" and score.base["bass"] == "sustain"


def perform(score: Score, part: str, section: Section, size: int, ahead: float = 0) -> list[dict[str, Any]]:
    from .compose import STEP
    from .perform import _finish
    low, high, place, loose = PLAYERS["guitar" if part == "keys" and score.base["keys"] == "guitar" else "electric bass" if part == "bass" and score.base["bass"] == "rock" else "rock hat" if part == "hat" and score.base["bass"] == "rock" else part]
    place, loose = score.base.get("places", {}).get(part, place), loose * score.base.get("tight", 1)
    room = score.base.get("headroom", HEADROOM)
    steps, ms, how = score.meter.steps, 960 * score.spec["bpm"] / 60_000, score.spec["performance"]
    human = how["humanize"] * 2
    machine = score.base.get("exact") or part in DRUMS and not score.base.get("drummer")
    if machine:
        place, loose = 0, 0 if part in DRUMS or part == "keys" else 3
    elif part == "lead" and score.spec.get("purpose") != "dance":
        place += LEANS[section.character]
    held = _held(score, part)
    rng, drift, result = _random(score, "form", "touch", part, section.id), 0.0, []
    written, solo = score.parts[part][section.id], section.energy < 0.45 and not machine
    onsets: dict[float, list[Note]] = {}
    for n in written:
        onsets.setdefault(n.step, []).append(n)
    lean = _phrases([(s, max(n.length for n in c), max(n.pitch for n in c)) for s, c in sorted(onsets.items())], steps) \
        if part in ("lead", "counter") or part == "keys" and score.base["keys"] == "drops" else {}
    more, longer, free = character.TOUCH[section.character if part in ("lead", "counter") else ""]
    single = sorted(written, key=lambda n: n.step) if part in ("lead", "counter") and all(len(c) == 1 for c in onsets.values()) else []
    tied = slurs(single, section.character, score.meter.steps * 1.25)
    great = {} if score.base.get("exact") or score.spec.get("purpose") == "dance" else bearers(score, part, section)
    order, waves = sorted(onsets), tide(score, section) if part in FOLLOW and not lean else []
    after = dict(zip(order, [*order[1:], math.inf]))
    for step, chord in sorted(onsets.items()):
        drift = 0.75 * drift + rng.gauss(0, loose * 0.66)  # each player drifts, and is pulled back
        bar = step / steps
        at = step * STEP + (how["swing"] * STEP if int(step) % 2 and step == int(step) and part not in ("pad", "texture") else 0)
        if part == "snare" and step != int(step):  # the strokes of a roll stay even inside a swung beat
            at += how["swing"] * STEP * (1 - abs(step % 2 - 1))
        shared = 0 if machine else _wander(score, section.start + bar) * score.base.get("tight", 1)
        slower = 0 if machine else ease(score, section, bar) * min(1.0, human)
        at += (room - ahead + slower + place + (drift + shared) * human * free * (2.2 if solo else 1)) * ms
        at += 40 * great.get(step, 0) ** 2 * min(1.0, human) * ms  # a breath before the note that matters
        breath = 0.17 * math.sin(math.pi * min(1, bar % 4 / 4 * 1.15)) + (0.2 if lean else 0.4) * (section.energy - 0.75)
        if waves:
            breath = 0.5 * breath + FOLLOW[part] * waves[max(0, min(len(waves) - 1, int(bar)))]
        together = rng.gauss(0, 0.045 if part not in DRUMS or not machine else 0.015) * human
        roll = 0 if machine else rng.uniform(5, 13) * (2.5 if solo else 1) * human  # ms between the fingers of a chord
        way = next((n.stroke for n in chord if n.stroke), 0)
        if way and not machine:  # a pick crosses all the strings in one move: slower when it is gentle, faster on the way up
            roll = {guitar.SLOW: 26, 1: 6.5, -1: 4.5}[way] * (1.35 - 0.6 * max(n.accent for n in chord)) * rng.uniform(0.85, 1.2) * human
        for i, n in enumerate(sorted(chord, key=lambda n: n.pitch, reverse=way < 0)):
            weight = lean.get(step, 0.82 * n.accent) - (0.25 * (1 - n.accent) if n.pitch < max(c.pitch for c in chord) and lean else 0)
            if part in ("keys", "pad") and not way:
                weight += voicing(n.pitch, [c.pitch for c in chord])
            if part == "snare" and n.accent > 0.8:  # everyone leans on the backbeat, so it stays put
                together *= 0.4
            force = min(1, max(0.02, weight + more + breath * (n.accent if part == "snare" else 1) + together + rng.gauss(0, 0.025) * human))
            late = (i * roll if part in ("keys", "lead", "pad") else 0) * ms
            length = n.length * STEP * (0.93 if part == "keys" else 0.97) * (1 if held or machine else rng.uniform(0.9, 1.04)) * longer - late
            if part in ("bass", "keys") and not held and n.length <= 2 and not n.palm and part not in score.base.get("pedal", ()):
                length *= 0.66 + 0.34 * min(1.0, n.accent / 0.8)  # light notes are let go early, and that is the groove
            if part == "bass" and held and after[step] - n.step - n.length < 1.5:
                length = (min(after[step], size / STEP) - n.step) * STEP + 45 * ms  # tied to the next note, with no hole between
            if n.palm:  # no two strokes of a resting hand are alike, and the string fades instead of being stopped
                force = min(1, max(0.02, force + rng.gauss(0, 0.05) * human))
                at += rng.gauss(0, 2.5) * human * ms
                if score.base.get("riff"):  # the hand stops it, and the silence after it belongs to the riff
                    length = min((after[step] - n.step) * STEP, riffs.MUTED_FOR["firm" if n.accent >= riffs.FIRM else "light"] * ms) * rng.uniform(0.88, 1.06)
                else:
                    length = max(length, min(after[step] - n.step, 1.6) * STEP * rng.uniform(0.9, 1))
            key = round(low + (high - low) * force)
            if part == "bass" and score.base["bass"] == "rock":  # in our maps a hand lies on the string up to a force of 40
                key = min(key, 38) if n.accent <= bassist.GHOST else max(key, 44)
            rim = 24 if part == "snare" and n.pitch == drummer.CROSS else 0  # wood on wood is quieter, so it is struck harder
            result.append((round(at + late), round(max(length, STEP * 0.3)), riffs.key_of(score, n), key + rim, step in tied))
    return _finish(result, size)


def pedal(score: Score, section: Section, size: int) -> list[dict[str, Any]]:
    """The sustain pedal: up as the harmony changes and down again just after, at least once in each bar."""
    from .compose import STEP
    ms, steps = 960 * score.spec["bpm"] / 60_000, score.meter.steps
    changes = {bar * steps * STEP for bar in range(section.bars)} | {round(b * steps * STEP) for b, _, _ in section.chords}
    points = []
    for begin in sorted(changes):
        points += [{"tick": max(0, round(begin + (HEADROOM - 5) * ms)), "number": 64, "value": 0.0},
                   {"tick": round(begin + (HEADROOM + 75) * ms), "number": 64, "value": 1.0}]
    return [*points, {"tick": size - 1, "number": 64, "value": 0.0}]


# ---------------------------------------------------------------- does it sound programmed?


def stiffness(score: Score, played: dict[str, dict[str, Any]]) -> list[str]:
    """What would give a performance away as programmed. Exact timing is only a fault for people, not for machines."""
    from .compose import STEP
    if score.spec["performance"]["style"] == "rigid":
        return []
    found, base, ms = [], score.base, 960 * score.spec["bpm"] / 60_000
    bar = score.meter.steps * STEP
    for part, sections in score.parts.items():
        notes = [(s.start * bar + n["tick"], n) for s in score.sections if s.id in sections for n in played[f"{s.id}-{part}"]["notes"]]
        if len(notes) < 12:
            continue
        person = not base.get("exact") and (part not in DRUMS or base.get("drummer"))
        force = [n["velocity"] for _, n in notes]
        middle = sum(force) / len(force)
        places = {n.step % score.meter.steps for s in sections.values() for n in s}
        if not _held(score, part) and (part not in DRUMS or len(places) > 2) and (sum((v - middle) ** 2 for v in force) / len(force)) ** 0.5 < 4:
            found.append(f"{part}: every note is played equally hard")
        if sum(v >= 120 for v in force) > 0.2 * len(force):
            found.append(f"{part}: a fifth of the notes are at full force")
        if person:
            off = [(t + STEP / 2) % STEP - STEP / 2 for t, _ in notes]
            if len({round(x / ms) for x in off}) < 5:
                found.append(f"{part}: a person would not be this exact")
            rings = part == "keys" and base.get("seated") and not orchestra.fights(score)  # a harp, whose strings fade by themselves
            if part not in DRUMS and not rings and not _held(score, part) and len({n["duration"] // 60 for _, n in notes}) < 3:
                found.append(f"{part}: all notes have the same length")
        for s in (s for s in score.sections if s.id in sections):
            here = played[f"{s.id}-{part}"]
            bars: dict[int, list[tuple[int, int, int]]] = {}
            for n in here["notes"]:
                bars.setdefault(n["tick"] // bar, []).append((round(n["tick"] % bar / ms), n["pitch"], n["velocity"]))
            same = sum(bars.get(b) == bars.get(b + 1) for b in range(s.bars - 1) if b in bars)
            if same > 1 and (person or part not in DRUMS):
                found.append(f"{part}: bars repeat without any change in {s.name}")
            if part in base.get("pedal", ()):
                ups = [c["tick"] for c in here.get("controllers", []) if c["number"] == 64 and c["value"] < 0.5]
                if not ups or max(b - a for a, b in zip([0, *ups], ups)) > bar * 1.1:
                    found.append(f"{part}: the pedal is not changed often enough in {s.name}")
        if part == "keys" and base["keys"] == "hands":
            for s in (s for s in score.sections if s.id in sections):
                struck: dict[float, list[int]] = {}
                for n in sections[s.id]:
                    struck.setdefault(n.step, []).append(n.pitch)
                if any(max(p) - sorted(p)[1] > SPAN for p in struck.values() if len(p) > 2):
                    found.append(f"keys: a chord is too wide for the hands in {s.name}")
    if len(crowd := _crowd(score)) > 3:
        found.append(f"{', '.join(crowd)} play almost without a rest")
    return list(dict.fromkeys(found))
