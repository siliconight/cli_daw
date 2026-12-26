"""The standard sound: how each part of a song is driven, shaped and widened.

A main part is two or three layered synths feeding one bus. The bus runs a channel strip in
the order of a tube channel strip (compressor, preamp, EQ), then width and movement. The EQ gives
each role its own space. Bass and kick stay in the center.
"""

from __future__ import annotations

import math
import random
from typing import Any

import numpy as np

from . import edit, vcse
from .errors import DawError
from .project import Project
from .song import Song, find, track_events
from .timeline import Timeline

Chain = list[tuple[str, dict[str, float]]]


def _cube(hz: float, low: float, span: float) -> float:
    return round(min(1.0, max(0.0, (hz - low) / span)) ** (1 / 3), 4)


def _gain(db: float) -> float:
    """The EQ control for a boost or cut at the center of a band."""
    change = 10 ** (db / 20) - 1
    level = abs(change) ** 0.5 if change <= 1 else change ** (1 / 3)
    return round(0.5 + (level / 4 if change > 0 else -level / 2), 4)


def eq_gain(db: float) -> float:
    return max(0.0, min(1.0, _gain(db)))


def eq_db(control: float) -> float:
    """The boost or cut that an EQ control gives."""
    level = 4 * (control - 0.5) if control > 0.5 else 2 * (control - 0.5)
    change = -(level**2) if level < 0 else level**2 if level <= 1 else level**3
    return 20 * math.log10(max(0.001, 1 + change))


REVERB_CUT = 280  # Hz
ECHO_BAND = (350, 4000)  # Hz. Lows in the echoes make mud, and highs compete with the notes.
TREMOLO = {"speed": 0.735, "depth": 0.12}  # for electric pianos


def cut_below(hz: float) -> tuple[str, dict[str, float]]:
    return "BiquadHiLo", {"highpass": round(min(1.0, max(0.0, (hz - 20) / 330)), 4)}


def cut_above(hz: float, rate: int) -> tuple[str, dict[str, float]]:
    """A steep high cut, 36 dB per octave. At twice the frequency almost nothing is left."""
    return "BiquadTriple", {"frequency": round(max(0.0, (hz / rate / 0.499 - 0.0001) / 0.9999) ** (1 / 3), 6)}


def eq(low: tuple[float, float], high: tuple[float, float], treble: tuple[float, float]) -> tuple[str, dict[str, float]]:
    """Three bells, each (Hz, dB): 20-2,220, 600-7,000 and 1,500-16,000 Hz.

    They are narrow: a cut at 6 kHz leaves 4 and 8 kHz as they are, half a dB louder even. For all the highs, use the shelf of Baxandall2.
    """
    return "Parametric", {"low-freq": _cube(low[0], 20, 2200), "low": _gain(low[1]),
                          "high-freq": _cube(high[0], 600, 6400), "high": _gain(high[1]),
                          "treble-freq": _cube(treble[0], 1500, 14500), "treble": _gain(treble[1])}


MASTER_MOST = 3.0  # dB. A master that needs more has a problem in one of its parts
RUMBLE = 25  # Hz, below what music needs and speakers can play
HARSH = 2900  # Hz, where ears are most easily hurt


def master_tone(low: float, high: float, air: float) -> tuple[str, dict[str, float]]:
    """Wide, gentle moves on the finished mix: weight at 80 Hz, presence at 3.5 kHz, air at 11 kHz."""
    low, high, air = (max(-MASTER_MOST, min(MASTER_MOST, v)) for v in (low, high, air))
    return eq((80, low), (3500, high), (11000, air))


def glue(loudness: float) -> tuple[str, dict[str, float]]:
    """A bus compressor, 2:1. Its 20 ms let the attacks through. The threshold follows the loudness this master aims for.

    Measured on the fullest section of an orchestral battle: 1.1 dB less in the loudest moments, 1.5 dB at most.
    """
    return "Logical4", {"threshold": round((loudness + 8 + 20) / 40, 4), "ratio": round((1 / 15) ** 0.5, 4),
                        "speed": round((19 / 99) ** 0.5, 4), "makeup": 0.55}


def harsh_cuts(audio: np.ndarray, frame: int) -> np.ndarray:
    """How far to turn 2 to 4 kHz down in each frame, in dB: only where it jumps out of what this song usually has there."""
    size = 1 << len(audio).bit_length()
    spectrum, freq = np.fft.rfft(audio, size, axis=0), np.fft.rfftfreq(size, 1 / 48000)
    spectrum[(freq < 2000) | (freq >= 4000)] = 0
    count = len(audio) // frame
    if not count:
        return np.zeros(0)
    band = np.fft.irfft(spectrum, size, axis=0)[:count * frame]
    level = 10 * np.log10((band.reshape(count, -1) ** 2).mean(1) + 1e-12)
    usual = np.percentile(level[level > level.max() - 25], 75)
    return np.clip((level - usual - 3) * 0.6, 0, MASTER_MOST)


# Each preamp setting expects about -18 LUFS going in; quieter material stays cleaner.
ROLES: dict[str, Chain] = {
    "pad": [cut_below(170), ("VariMu", {"intensity": 0.2}), ("Mackity", {"input": 0.18}),
            eq((420, -4), (1500, -4), (7000, 9)), ("StereoChorus", {"speed": 0.25, "depth": 0.3}),
            ("Wider", {"width": 0.58, "center": 0.5})],
    "lead": [cut_below(200), ("ButterComp2", {"compress": 0.4}), ("Mackity", {"input": 0.2}),
             eq((500, -2), (2200, 6), (6500, 6)), ("StereoChorus", {"speed": 0.35, "depth": 0.1})],
    "keys": [cut_below(150), ("ButterComp2", {"compress": 0.5}), ("Mackity", {"input": 0.2}),
             eq((350, -4), (3200, 7), (9000, 7))],
    # Pianos keep their body and their dark top. The preamp adds the weight.
    "piano": [cut_below(65), ("VariMu", {"intensity": 0.2}), ("Mackity", {"input": 0.2}),
              eq((220, 2), (1500, -1), (6000, -1))],
    "electric-piano": [cut_below(80), ("ButterComp2", {"compress": 0.4}), ("Mackity", {"input": 0.26}),
                       eq((280, 1), (1700, 3), (6000, 0))],
    # Recorded players already sound like themselves. Moves are small and alike, so that a melody stands in front of the others
    # and not apart from them. It leads by its level, and the synth settings above would make it harsh.
    "played-lead": [cut_below(110), ("VariMu", {"intensity": 0.2}), ("Mackity", {"input": 0.18}),
                    eq((350, -1), (2000, 1), (7000, -2))],
    "played": [cut_below(140), ("VariMu", {"intensity": 0.2}), ("Mackity", {"input": 0.18}),
               eq((420, -2), (1500, -1), (7000, 0)), ("Wider", {"width": 0.58, "center": 0.5})],
    "bass": [cut_below(32), ("VariMu", {"intensity": 0.25}), ("Mackity", {"input": 0.22}),
             eq((280, -4), (900, 6), (3000, 2))],
    # Electric guitars after their amplifier: out of the way of bass and cymbals, with the middle that a guitar is heard by.
    "electric-guitar": [cut_below(70), ("VariMu", {"intensity": 0.15}), ("Mackity", {"input": 0.12}),
                        eq((170, -1), (1600, 2), (7000, -2))],
    # An engine under a dark, slow harmony: nothing else plays between 100 Hz and 1 kHz, so its body stays whole.
    "engine-bass": [cut_below(32), ("VariMu", {"intensity": 0.25}), ("Mackity", {"input": 0.22}),
                    eq((280, 0), (900, 5), (3000, 0))],
    # The same, for songs that push: a lift at 62 Hz with a small dip above it, the way passive tube equalizers were used.
    "driving-bass": [cut_below(26), ("VariMu", {"intensity": 0.25}), ("Mackity", {"input": 0.22}),
                     eq((280, 0), (900, 5), (3000, 0)), eq((62, 5), (900, 0), (3000, 0)), eq((230, -2.5), (900, 0), (3000, 0))],
    # A bass guitar under a band: firm lows, less of what clouds the kick, and enough middle and grit to be followed on small speakers.
    "electric-bass": [cut_below(34), ("VariMu", {"intensity": 0.35}), ("Mackity", {"input": 0.34}),
                      eq((85, 2.5), (900, 4), (2600, 2)), eq((250, -2.5), (900, 0), (3000, 0))],
    # The same for roundwound strings, which rattle on the frets: weight and wood, and no lift where the buzz is.
    "round-bass": [cut_below(34), ("VariMu", {"intensity": 0.35}), ("Mackity", {"input": 0.22}),
                   eq((85, 2.5), (700, 1.5), (2600, -5)), eq((250, -1.5), (900, 0), (3000, 0))],
    # Slow styles: the weight is in the lowest octave, and the layer above it only hints at the tone.
    "deep-bass": [cut_below(28), ("VariMu", {"intensity": 0.2}), ("Mackity", {"input": 0.18}),
                  eq((280, -4), (900, -2), (3000, -6))],
    # Only the lowest octave. The bass's high cut comes after it, so no EQ is needed.
    "sub": [cut_below(28), ("VariMu", {"intensity": 0.2}), ("Mackity", {"input": 0.16})],
    "texture": [cut_below(300), ("VariMu", {"intensity": 0.2}), ("Tube2", {"input": 1.0, "tube": 0.8}),
                eq((500, -4), (1800, -3), (8000, 6)), ("StereoChorus", {"speed": 0.2, "depth": 0.4}),
                ("Wider", {"width": 0.7, "center": 0.45})],
    "kick": [("ButterComp2", {"compress": 0.2}), ("Mackity", {"input": 0.22}),
             eq((330, -7), (3500, 6), (7000, 0))],
    "snare": [cut_below(110), ("ButterComp2", {"compress": 0.3}), ("Mackity", {"input": 0.25}),
              eq((210, 4), (800, -4), (5500, 5))],
    # Toms and cymbals on one bus: the skin keeps its weight, and the wool between tom and guitar goes.
    "kit": [cut_below(42), ("ButterComp2", {"compress": 0.2}), ("Mackity", {"input": 0.2}),
            eq((420, -4), (3500, 3), (9000, 0))],
    "hats": [cut_below(350), ("ButterComp2", {"compress": 0.2}), ("Mackity", {"input": 0.18}),
             eq((500, -3), (2500, -3), (10000, 3))],
    # Behind heavy guitars: thick and dark. The fizz above belongs to nobody, and the stick is still heard.
    "dark-hats": [cut_below(420), cut_above(9500, 48000), ("ButterComp2", {"compress": 0.2}), ("Mackity", {"input": 0.2}),
                  eq((700, 0), (4200, -2), (10000, 0))],
}


def reverb(project: Project, bpm: float, decay: float) -> list[dict[str, Any]]:
    """A shared reverb that leaves room for the dry sound. For a return bus, so it is fully wet.

    The predelay lets each attack be heard before the reverb arrives. It lasts a 1/64 note,
    from 20 to 60 ms, and the reverb then takes about 35 ms more to build. The low cut keeps the
    wet sound out of the way of the bass and the body of each part.
    """
    wait = min(0.06, max(0.02, 60 / bpm / 16))
    space = {"id": "reverb", **edit.plugin_spec(project, "Surge XT Effects", parameters=[
        {"id": 887087884, "value": 0.3666667}, {"id": 720135347, "value": 1.0},  # Reverb 2, only wet
        {"id": 720135338, "value": round((math.log2(wait) + 8) / 9, 4)}, {"id": 720135340, "value": decay}])}
    try:
        effect, settings = cut_below(REVERB_CUT)
        return [space, {"id": "reverb-low-cut", **edit.airwindows_spec(project, effect, settings)}]
    except DawError as e:
        if e.code not in ("plugin_not_found", "plugin_unapproved", "plugin_missing"):
            raise
        return [space]


def echo_seconds(bpm: float) -> float:
    """Three sixteenths, which fall between the notes of a straight rhythm, or two in a slow song."""
    return 60 / bpm * (0.75 if bpm >= 78 else 0.5)


def echo(project: Project, bpm: float) -> list[dict[str, Any]]:
    """A tape echo in time with the song, for a return bus. Each repeat is darker and thinner than the last,
    so the echoes stay behind the notes. Only the wet sound loses its lows and highs."""
    rate = project.song["sample_rate"]
    speed = 88200 * max(1, min(4, int(rate / 44100))) / (rate * echo_seconds(bpm))
    settings = {"time": round(((speed - 1) / 25) ** 0.25, 6), "regen": 0.62, "frequency": round(((1100 / rate - 0.0001) / 0.4) ** (1 / 3), 6),
                "resonance": 0.5, "flutter": 0.45, "mix": 1.0}
    low, high = cut_below(ECHO_BAND[0]), cut_above(ECHO_BAND[1], rate)
    return [{"id": "tape-echo", **edit.airwindows_spec(project, "TapeDelay2", settings)},
            {"id": "echo-low-cut", **edit.airwindows_spec(project, *low)}, {"id": "echo-high-cut", **edit.airwindows_spec(project, *high)}]


def room(project: Project) -> list[dict[str, Any]]:
    """One real-sounding room for everybody, for a return bus. Most of what glues a band together."""
    effect, settings = cut_below(REVERB_CUT / 1.6)
    return [{"id": "room", **edit.airwindows_spec(project, "kWoodRoom", {"length": 0.35, "mix": 1.0})},
            {"id": "room-low-cut", **edit.airwindows_spec(project, effect, settings)}]


DISTANT = {"length": 0.8, "position": 0.75, "early": 0.3, "mix": 0.75}


def distant(project: Project, track: str) -> list[dict[str, Any]]:
    """Far back in a hall, for held strings: mostly room and little of the player. The beginning of every sampled note is what
    gives such strings away. From here it rises half as steeply, and the notes grow out of each other."""
    return [{"id": f"{track}-distance", **edit.airwindows_spec(project, "kWoodRoom", DISTANT)}]


# Our own amplifier's knobs in the order of its parameters: input, channel, volume, tone, tremolo speed and intensity, cabinet, output, sag, bias
AMP_KNOBS = ("input", "bright", "volume", "tone", "speed", "intensity", "cabinet", "output", "sag", "bias", "variation")
AMP_REST = {"input": 0.5, "bright": 0, "volume": 0.5, "tone": 0.5, "speed": 0.4, "intensity": 0, "cabinet": 2 / 3, "output": 0.5, "sag": 0.5, "bias": 0.5, "variation": 0}
AMPS = {  # light strokes stay clean in the first and only growl in the second. More gain would make all strokes alike
    "edge": {"input": 0.6, "volume": 0.52, "tone": 0.55},
    "driven": {"input": 0.75, "bright": 1, "volume": 0.72, "tone": 0.45, "sag": 0.3},
}
# The high-gain one: input, channel (rhythm, crunch, lead), bright, pre, post, bass, middle, treble, presence, resonance, sag, gate, cabinet, output
IRON_KNOBS = ("input", "channel", "bright", "pre", "post", "bass", "mid", "treble", "presence", "resonance", "sag", "gate", "cabinet", "output")
TIGHT = {"input": 0.6, "channel": 1, "bright": 0, "pre": 0.33, "post": 0.3, "bass": 0.58, "mid": 0.72, "treble": 0.52, "presence": 0.38, "resonance": 0.55, "sag": 0.33,
         "gate": 0.3, "cabinet": 2 / 3, "output": 0.54}


def _knobs(names: tuple[str, ...], values: dict[str, float]) -> list[dict[str, Any]]:
    return [{"id": i + 1, "value": round(values[k], 6)} for i, k in enumerate(names)]


def amplifier(project: Project, track: str, sound: str, take: int = 0) -> list[dict[str, Any]]:
    """An electric guitar needs one: the recordings are the bare signal of the pickup. The second guitar stands in front of another amplifier of
    the same kind, with its microphone elsewhere, so that two of them are wide and not one twice.

    A heavy song has two amplifiers that differ in everything: one is tight and has the bite, the other is loose and has the body. Neither
    could carry the wall of guitars alone."""
    if sound == "heavy" and not take:
        return [{"id": f"{track}-amplifier", **edit.plugin_spec(project, vcse.HEAVY, parameters=_knobs(IRON_KNOBS, TIGHT))}]
    knobs = {**AMP_REST, **AMPS["driven" if sound == "heavy" else sound], **({"variation": 4 / 7, "cabinet": 1 / 3} if take else {})}
    return [{"id": f"{track}-amplifier", **edit.plugin_spec(project, vcse.AMPLIFIER, parameters=_knobs(AMP_KNOBS, knobs))}]


SPRING = {887087884: 0.9333333, 720135338: 0.5, 720135339: 0.5, 720135340: 0.5, 720135341: 0.5, 720135342: 0.3, 720135343: 0.0, 720135344: 0.0, 720135345: 0.45}
# Surge XT's spring reverb: its type, then size, decay, reflections, damping, spin, chaos, knock and mix


def spring(project: Project, track: str) -> list[dict[str, Any]]:
    """An old guitar amplifier with a spring in it, for a steel guitar that carries the tune: warm, dark above 3 kHz, and a small
    metal shimmer behind each note. Next to the strings, every stroke of the pick was sharper than the rest of the band."""
    chain = [("tube", "Tube2", {"input": 0.45, "tube": 0.2}), ("ease", "VariMu", {"intensity": 0.2}),  # before the EQ, because a tube adds highs
             ("tone", *eq((260, 1.5), (3200, -9), (6500, -12))), ("speaker", *cut_above(3400, project.song["sample_rate"]))]
    return [*({"id": f"{track}-amp-{name}", **edit.airwindows_spec(project, effect, settings)} for name, effect, settings in chain),
            {"id": f"{track}-amp-spring", **edit.plugin_spec(project, "Surge XT Effects", parameters=[{"id": k, "value": v} for k, v in SPRING.items()])}]


def plate(project: Project) -> list[dict[str, Any]]:
    """A plate for the whole mix, for a return that every bus feeds alike. That puts all players in the same place.

    Of the six plates we can use, this one dies away most evenly: 1.2 to 1.5 seconds from 250 Hz to 4 kHz. Its own low cut
    is too gentle, so another one comes first. It waits 20 ms, and then needs 8 ms more to begin.
    """
    effect, settings = cut_below(REVERB_CUT)
    return [{"id": "plate-low-cut", **edit.airwindows_spec(project, effect, settings)},
            {"id": "plate-reverb", **edit.airwindows_spec(project, "kPlateB", {"decay": 0.15, "predelay": 0.2, "mix": 1.0})}]


def role_inserts(project: Project, target: str, role: str) -> list[dict[str, Any]]:
    """The standard effects for one part, ready to add to a track or bus."""
    if role not in ROLES:
        raise DawError("role_unknown", f"There is no standard sound for '{role}'.", f"Choose from: {', '.join(ROLES)}.")
    return numbered(target, [(effect, edit.airwindows_spec(project, effect, settings)) for effect, settings in ROLES[role]])


def numbered(target: str, chain: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
    """Names for a chain. An effect that comes twice gets a number."""
    names = [f"{target}-{effect.lower()}" for effect, _ in chain]
    return [{"id": name + (f"-{names[:i].count(name) + 1}" if name in names[:i] else ""), **insert} for i, (name, (_, insert)) in enumerate(zip(names, chain))]


# Surge XT's flanger, as control: value. Slow, low and light: at a higher mix it hollows out the low mids that it should move.
FLANGER = {887087884: 0.4, 720135338: 0.0, 720135339: 0.0, 720135340: 0.3, 720135341: 0.35, 720135342: 0.33, 720135343: 0.2, 720135344: 0.3,
           720135345: 0.3, 720135346: 0.2, 720135347: 0.53, 849359077: 0.1}


def flanger(project: Project, track: str) -> list[dict[str, Any]]:
    """Movement for the body of a bass. Never on the sub, which has to stand still in the center."""
    return [{"id": f"{track}-flanger", **edit.plugin_spec(project, "Surge XT Effects", parameters=[{"id": k, "value": v} for k, v in FLANGER.items()])}]




# One cycle of each shape as (position, level), both 0 to 1. Where each one fits:
SHAPES: dict[str, list[tuple[float, float]]] = {
    "ramp": [(0, 0), (1, 1)],  # rises, then resets: slow pumping, builds, basses
    "saw": [(0, 1), (1, 0)],  # hits, then falls away: plucky pulses, dub echoes
    "sine": [(i / 8, round(0.5 - 0.5 * math.cos(math.pi * i / 4), 4)) for i in range(9)],  # breathing pads
    "triangle": [(0, 0), (0.5, 1), (1, 0)],  # even sweeps: panning, slow textures
    "square": [(0, 1), (0.5, 1), (0.5, 0), (1, 0)],  # on and off: gates and stutters
    "random": [],  # smooth wandering: keeps ambiences and textures from repeating
}


def _free(song: Song, target: str, control: str) -> Song:
    node = find(song, target)
    if node.get(f"{control}_automation"):
        raise DawError("automation_exists", f"'{target}' already changes its {control} over time.",
                       f"Clear it with 'daw automate PROJECT {target} {control}', or use a bus it feeds.")
    return node


def _store(node: Song, control: str, points: list[Song]) -> None:
    if len(points) > 10_000:
        raise DawError("invalid_input", "That is too many changes.", "Use fewer bars or a slower movement.")
    node[f"{control}_automation"] = points


def _blend(change_db: float, mix: float) -> float:
    """The level of a moving sound mixed with the same sound left alone."""
    return change_db if mix == 1 else 20 * math.log10(1 - mix + mix * 10 ** (change_db / 20))


def _bend(steps: list[tuple[float, float]], up: float, down: float) -> list[tuple[float, float]]:
    """Split each rise and fall into short lines that follow its curve."""
    result = steps[:1]
    for (x0, y0), (x1, y1) in zip(steps, steps[1:]):
        if x0 == x1 or y0 == y1:
            result.append((x1, y1))
            continue
        power = 4 ** (up if y1 > y0 else down)
        result += [(x0 + (x1 - x0) * i / 16, y0 + (y1 - y0) * (i / 16) ** power) for i in range(1, 17)]
    return result


def lfo(song: Song, target: str, shape: str, *, control: str = "gain", bars: float = 1, depth: float | None = None,
        start: int = 0, end: int | None = None, seed: int = 1, curve_up: float = 0, curve_down: float = 0,
        mix: float = 1) -> int:
    """Move a track's or bus's volume or panning in a repeating shape, locked to the song's bars.

    Volume moves between `depth` dB below its normal level and that level. Panning moves
    `depth` to each side of where the track sits. Curves bend the rises and falls of ramp, saw and
    triangle: 0 is a straight line, above 0 moves late, below 0 moves early. `mix` blends the
    moving sound with the steady one. Returns the number of cycles.
    """
    if shape not in SHAPES or control not in ("gain", "pan"):
        raise DawError("invalid_input", f"There is no '{shape}' movement for {control}.",
                       f"Shapes: {', '.join(SHAPES)}. Controls: gain, pan.")
    depth = depth if depth is not None else (4 if control == "gain" else 0.4)
    if not 0 < depth <= (24 if control == "gain" else 1) or not 1 / 32 <= bars <= 64:
        raise DawError("invalid_input", "That movement is out of range.",
                       "Use up to 24 dB for gain, up to 1 for pan, and 1/32 to 64 bars for each cycle.")
    if not (-1 <= curve_up <= 1 and -1 <= curve_down <= 1 and 0 < mix <= 1):
        raise DawError("invalid_input", "That curve or mix is out of range.",
                       "Use -1 to 1 for the curves, and more than 0 up to 1 for the mix.")
    if (curve_up or curve_down) and shape not in ("ramp", "saw", "triangle"):
        raise DawError("invalid_input", f"The {shape} shape has a fixed curve.", "Use ramp, saw or triangle.")
    node, clock = _free(song, target, control), Timeline(song)
    end = song["length_ticks"] if end is None else min(end, song["length_ticks"])
    if not 0 <= start < end:
        raise DawError("invalid_bars", "Those bars are outside the song.")
    fade, chance = max(1, song["timebase"]["ppq"] // 80), random.Random(seed)  # jumps take a few ms: no clicks
    rest = 0.0 if control == "gain" else float(node.get("pan", 0))

    def value(level: float) -> float:
        moved = _blend(-depth * (1 - level), mix) if control == "gain" else rest + mix * depth * (2 * level - 1)
        return round(moved if control == "gain" else max(-1.0, min(1.0, moved)), 4)

    curve: list[tuple[int, float]] = [(0, rest)] if start > 0 else []
    if start > fade:
        curve.append((start - fade, rest))
    first, cycles, level = clock.bar(start), 0, chance.random()
    while (a := clock.tick(first + cycles * bars)) < end:
        b = clock.tick(first + (cycles + 1) * bars)
        steps = SHAPES[shape]
        if shape == "random":
            following = chance.random()
            steps = [(x, level + (following - level) * eased) for x, eased in SHAPES["sine"][:5]]
            steps, level = [(x * 2, y) for x, y in steps], following
        elif curve_up or curve_down or mix < 1:
            steps = _bend(steps, curve_up, curve_down)
        for n, (where, height) in enumerate(steps):
            tick = a + round((b - a) * where)
            if n + 1 < len(steps) and steps[n + 1][0] == where or n + 1 == len(steps):
                tick -= fade  # arrive just before the next step begins
            if not curve or tick > curve[-1][0]:
                curve.append((tick, value(height)))
        cycles += 1
    last = end - fade if end < song["length_ticks"] else end
    kept = [p for p in curve if p[0] < last]
    if len(kept) < len(curve):  # cut the last cycle where the bars end
        (t0, v0), (t1, v1) = kept[-1], curve[len(kept)]
        kept.append((last, round(v0 + (v1 - v0) * (last - t0) / (t1 - t0), 4)))
    if end < song["length_ticks"]:
        kept.append((end, rest))
    _store(node, control, [{"tick": t, "value": v} for t, v in kept])
    return cycles


SLOW_BPM = 100  # below this, pumping is one rise across each bar


def pump(song: Song, target: str, *, style: str = "auto", depth_db: float | None = None,
         recover_beats: float = 0.75, follow: str | None = None, hits: list[int] | None = None, start: int = 0, end: int | None = None,
         mix: float = 1) -> int:
    """Gentle pumping that suits the song, as plain volume automation.

    `swell` starts each bar low and rises in a straight line, which suits slow songs. `duck` dips
    on every beat, on every note of the `follow` track or at the ticks in `hits`, which suits faster ones. `auto` picks
    by tempo. Returns the number of movements.
    """
    if style == "auto":
        style = "swell" if song["tempo_map"][0]["bpm"] < SLOW_BPM else "duck"
    if style == "swell":
        return lfo(song, target, "ramp", bars=1, depth=5 if depth_db is None else depth_db, start=start, end=end,
                   mix=mix)
    depth_db = 4 if depth_db is None else depth_db
    if style != "duck" or not 0 < depth_db <= 24 or not 0.05 <= recover_beats <= 16 \
            or not 0 < mix <= 1:
        raise DawError("invalid_input", "That pumping is out of range.",
                       "Use the style swell or duck, a depth up to 24 dB, a recovery of 0.05 to 16 beats and a mix up to 1.")
    node, ppq = _free(song, target, "gain"), song["timebase"]["ppq"]
    end = song["length_ticks"] if end is None else min(end, song["length_ticks"])
    if hits is not None:
        pass
    elif follow:
        source = find(song, follow, ("tracks",))
        if source["type"] != "instrument":
            raise DawError("invalid_input", f"'{follow}' holds audio, not notes.", "Follow a track that plays notes.")
        hits = sorted({n["tick"] for n in track_events(song, source)[0]})
    else:
        hits = list(range(start, end, ppq))
    hits = [t for t in hits if start <= t < end]
    if not hits:
        raise DawError("invalid_input", "There is nothing to pump to in that part of the song.")
    attack, recover = max(1, ppq // 80), round(recover_beats * ppq)
    points = [{"tick": t, "value": 0.0} for t in (0, hits[0] - attack)] if hits[0] > attack else []
    for i, hit in enumerate(hits):
        following = hits[i + 1] - attack if i + 1 < len(hits) else None
        for part in (0, 0.15, 0.35, 0.6, 1):  # quick at first, then easing back to full level
            tick = hit + round(recover * part)
            if following is not None and tick >= following:
                break
            points.append({"tick": tick, "value": round(_blend(-depth_db * (1 - part) ** 1.6, mix), 3)})
        # Hold until just before the next hit, then drop over a few milliseconds without a click.
        if following is not None and following > points[-1]["tick"]:
            points.append({"tick": following, "value": points[-1]["value"]})
    _store(node, "gain", points)
    return len(hits)
