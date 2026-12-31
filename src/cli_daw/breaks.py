"""Breakbeats of the late 1990s: who strikes what, and the drums heard again as a sample.

Five beats in 4/4. The backbeat is dependable, and the kicks, the quiet strokes on the snare and the gaps around it make the movement. Which
strokes are hard and which are soft matters more than chance does, so a song keeps its pattern and only the ends of phrases differ.

The second half is the sound. The kit plays two bars, these are pressed, roughened and played at another speed like an old record, cut into
pieces at every stroke, and put together again under the clean kit. It is made from the song's own drums, never from somebody's recording.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

import numpy as np

from .fx import shape

if TYPE_CHECKING:
    from .compose import Note, Score, Section

PART = "break"  # its bus, beside those of the kit
Bars = tuple[tuple[int, ...], tuple[int, ...]]


@dataclass(frozen=True)
class Break:
    """Steps are sixteenths, and everything has two bars, so that the second answers the first."""
    about: str
    bpm: int
    kick: Bars
    ghosts: Bars
    soft_hats: tuple[int, ...] = ()  # light ones between the eighths
    open_hat: float = 0.0  # how hard the hat that opens on the last eighth of a phrase is, or 0 for none
    claps: Bars = ((), ())  # the tambourine or shaker, where one plays
    skips: tuple[int, ...] = ()  # hats left out in the second bar
    swing: float = 0.0
    late: float = 0.0  # ms by which the backbeat drags
    ends: tuple[str, ...] = ("shuffle", "gap")  # how phrases may end
    # The sampled layer.
    speed: float = 1.0  # above 1 the drums get smaller and brighter, below 1 heavier
    keeps: tuple[float, float] = (120, 12000)  # Hz. The clean kick owns what lies below
    dirt: float = 0.4
    press: float = 8.0  # ratio of the compressor
    bits: int = 16
    rate: int = 48000  # of the old sampler
    level: float = -4.0  # dB beside the clean kit
    edits: tuple[str, ...] = ("plain", "plain", "plain", "answer")


BREAKS: dict[str, Break] = {
    "breakbeat": Break("syncopated kicks around a clear backbeat", 125, ((0, 6, 8, 11), (0, 6, 8, 15)), ((3, 9), (3, 9)), open_hat=0.62, swing=0.1, speed=1.06, keeps=(110, 13000), dirt=0.35, press=6, level=-4.0, edits=("plain", "plain", "plain", "answer")),
    "big-beat": Break("few strokes, heavy and repeated", 115, ((0, 2, 8, 10), (0, 2, 8, 10)), ((), (15,)), claps=((4, 12), (4, 12)), swing=0.06, late=4, ends=("gap", "shuffle"), speed=0.94, keeps=(85, 11000), dirt=0.75, press=12, bits=14, level=-1.5, edits=("plain", "plain", "plain", "stop")),
    "jungle": Break("chopped phrases with restless quiet strokes", 162, ((0, 7, 10), (0, 10)), ((3, 6, 9, 11), (3, 7, 9, 14)), soft_hats=(5, 13), ends=("shuffle", "gap", "shuffle"), speed=1.26, keeps=(150, 14000), dirt=0.45, press=8, bits=13, rate=32000, level=-0.5, edits=("plain", "answer", "plain", "shuffle", "plain", "answer", "plain", "backwards")),
    "drum-and-bass": Break("a firm two-step with a rolling break below it", 170, ((0, 10), (0, 10)), ((7, 13), (7, 13)), claps=((3, 11), (3, 11)), ends=("shuffle", "gap"), speed=1.14, keeps=(220, 13000), dirt=0.4, press=8, level=-5.0, edits=("plain", "plain", "plain", "answer", "plain", "plain", "plain", "shuffle")),
    "dusty": Break("slow, heavy and dragging, with room between the strokes", 82, ((0, 6, 10), (0, 6, 10)), ((11,), (11,)), open_hat=0.42, skips=(6,), swing=0.16, late=13, ends=("gap", "plain"), speed=0.9, keeps=(75, 7500), dirt=0.55, press=9, bits=12, rate=26000, level=-3.0, edits=("plain", "plain", "plain", "backwards"))}


def plays(spec: dict[str, Any]) -> bool:
    return spec.get("groove") in BREAKS


def settings(base: dict[str, Any], groove: str) -> dict[str, Any]:
    """What a band changes for one of these beats: a recorded kit that a person could have played, on time where it is fast."""
    from .players import KIT
    beat = BREAKS[groove]
    fast = beat.bpm > 140
    levels = dict(base["levels"])
    return {"swing": beat.swing, "cast": {**base.get("cast", {}), "snare": KIT["snare"], "hat": KIT["hat"], "kick": ["Bass Drum 1"], "perc": ["Tambourine"] if groove == "big-beat" else ["Shaker, Small"]},
            "recorded": {**base.get("recorded", {}), "kick": [1, 0], "snare": [1], "hat": [1], "perc": [1]},
            "layers": {**base.get("layers", {}), "kick": 2, "snare": 1, "hat": 1, "perc": 1},  # a short electronic kick stands behind the real one
            "drums": {**base.get("drums", {}), "hat": 0.3, "kick": 0.36, "snare": 0.4, "perc": 0.6}, "places": {"snare": beat.late, "hat": 1.0 if fast else 4.0}, "tight": 0.3 if fast else 0.7,
            "levels": {**levels, PART: round(10 * float(np.log10(sum(10 ** (levels[p] / 10) for p in ("kick", "snare", "hat")))) + beat.level, 1)}}


# ---------------------------------------------------------------- the notes

def _ending(kind: str) -> list[tuple[int, float]]:
    """Strokes on the snare in the last beat of a phrase, and nothing for a gap."""
    return [(12, 0.62), (13, 0.3), (14, 0.5), (15, 0.74)] if kind == "shuffle" else []


def _bar(beat: Break, bar: int, energy: float) -> dict[str, list[tuple[int, int, float]]]:
    """One bar as (step, key, force) for each drum."""
    from .players import OPEN_HAT
    i, calm = bar % 2, energy < 0.45
    kicks = beat.kick[i] if not calm else tuple(s for s in beat.kick[i] if s in (0, 8, 10))
    rows = {"kick": [(s, 36, 0.95 if s == 0 else 0.78 if s % 4 == 0 else 0.62) for s in kicks],
            "snare": [(4, 60, 0.97), (12, 60, 1.0)],
            "hat": [(s, 60, 0.66 if s % 4 == 0 else 0.4) for s in range(0, 16, 2) if not (i and s in beat.skips)],
            "perc": [(s, 60, 0.6 if s % 4 == 0 else 0.35) for s in beat.claps[i]] if not calm else []}
    if not calm:
        rows["snare"] += [(s, 60, 0.13 + 0.07 * (s % 2 == 0) + 0.05 * (s in (11, 15))) for s in beat.ghosts[i]]
        rows["hat"] += [(s, 60, 0.2) for s in beat.soft_hats]
    if beat.open_hat and bar % 4 == 3 and energy >= 0.5:  # an accent, and never the pulse
        rows["hat"] = [h for h in rows["hat"] if h[0] != 14] + [(14, OPEN_HAT, beat.open_hat)]
    return rows


def write(score: Score) -> None:
    if not plays(score.spec) or not score.spec["drums"]:
        return
    from .compose import DRUMS, Note, chance
    beat, steps = BREAKS[score.spec["groove"]], score.meter.steps
    made: dict[str, dict[str, list[Note]]] = {d: {} for d in DRUMS if d not in score.spec["without"]}
    for section in score.sections:
        rng: random.Random = chance(score.spec, "drums", "break", section.id)
        rows: dict[str, list[Note]] = {d: [] for d in DRUMS}
        for bar in range(section.bars):
            last = bar == section.bars - 1
            strokes = _bar(beat, bar, section.energy)
            if section.energy >= 0.45 and (last or bar % 8 == 7):  # the loop is steady, so that an edit has something to interrupt
                kind = rng.choice(beat.ends)
                if kind != "plain":
                    strokes = {d: [x for x in v if x[0] < 12] for d, v in strokes.items()}
                    strokes["snare"] += [(s, 60, f) for s, f in _ending(kind)]
            for drum, hits in strokes.items():
                rows[drum] += [Note(bar * steps + s, 1, key, round(force, 3)) for s, key, force in hits]
        for drum, notes in rows.items():
            if drum in made and drum in section.enters and notes:
                made[drum][section.id] = sorted(notes, key=lambda n: n.step)
    for drum in DRUMS:
        score.parts.pop(drum, None)
    score.parts.update({d: v for d, v in made.items() if v})


# ---------------------------------------------------------------- the sample

def _pressed(audio: np.ndarray, rate: int, ratio: float, attack: float = 4.0, release: float = 85.0) -> np.ndarray:
    """A hard compressor, for what it brings up: the room, the tails and the quiet strokes. It hears both sides together."""
    block = max(1, rate // 1000)
    count = -(-len(audio) // block)
    padded = np.pad(np.abs(audio).max(1), (0, count * block - len(audio)))
    peaks = 20 * np.log10(padded.reshape(count, block).max(1) + 1e-6)
    line = float(np.percentile(peaks, 95)) - 20
    wanted, now, held = np.maximum(0, peaks - line) * (1 - 1 / ratio), 0.0, np.zeros(count)
    for i, w in enumerate(wanted):
        now += (w - now) * (1 - np.exp(-1 / (attack if w > now else release)))
        held[i] = now
    gain = np.interp(np.arange(len(audio)), np.arange(count) * block + block / 2, held)
    return audio * 10 ** (-gain / 20)[:, None]


def aged(audio: np.ndarray, beat: Break, rate: int) -> np.ndarray:
    """The whole phrase through one chain, so that kick, snare, hats and room react to each other."""
    low, high = beat.keeps
    peak = float(np.abs(audio).max(initial=0))
    if not peak:
        return audio
    made = shape.drive(shape.filtered(audio / peak, "high", low), beat.dirt)
    made = _pressed(made, rate, beat.press)
    if beat.rate < rate:
        narrow = shape.resample(shape.filtered(made, "low", beat.rate * 0.42), rate / beat.rate)
        made = shape.resample(narrow, beat.rate / rate, len(audio))
    if beat.bits < 16:
        size = 2.0 ** (beat.bits - 1) / max(1e-9, float(np.abs(made).max()))
        made = np.round(made * size) / size
    return shape.filtered(made, "low", high)[:len(audio)]


def _piece(phrase: np.ndarray, begin: int, end: int, length: int, speed: float, rate: int, reverse: bool = False) -> np.ndarray:
    """One slice at another speed, cut or left silent where the next one starts. Its ends are smooth, so that nothing clicks."""
    source = np.take(phrase, np.arange(begin, end), axis=0, mode="wrap")
    source = shape.fade(source, 0.0008, min(0.012, len(source) / rate / 4))
    if abs(speed - 1) > 1e-3:
        source = shape.resample(source, speed)
    if reverse:
        source = source[::-1]
    result = np.zeros((length, 2))
    result[:min(length, len(source))] = source[:length]
    if len(source) > length:
        result = shape.fade(result, 0, min(0.006, length / rate / 4))
    return result


def cuts(notes: list[tuple[int, float]]) -> list[int]:
    """The steps at which the phrase is cut: every stroke, and each half bar."""
    return sorted({0, 16, *(s for s, _ in notes)})


def order(edit: str, slices: list[int]) -> list[tuple[int, int, float, bool]]:
    """What plays when: (step, the slice that it takes, how much faster, backwards). The first bar and a half always stay."""
    plain = [(s, s, 1.0, False) for s in slices]
    if edit == "plain":
        return plain
    kept = [x for x in plain if x[0] < 24]
    snare = 4
    if edit == "stop":  # nothing, and then the loop is bigger when it comes back
        return kept
    if edit == "answer":  # the end of the first bar comes again, a little higher
        return kept + [(24 + s - 8, s, 1.06, False) for s in slices if 8 <= s < 16]
    if edit == "shuffle":
        return kept + [(24, 0, 1.0, False), (26, snare, 1.12, False), (28, snare, 1.0, False), (30, snare, 1.12, False), (31, snare, 1.26, False)]
    if edit == "backwards":
        return [x for x in plain if x[0] < 29] + [(29, snare, 1.0, True)]
    raise ValueError(edit)


def rebuilt(phrase: np.ndarray, starts: list[float], slices: list[int], edit: str, speed: float, rate: int) -> np.ndarray:
    """Two bars put together from the pieces. `starts` are the samples at which each of the 33 steps begins."""
    size, found = round(starts[32]), order(edit, slices)
    result = np.zeros((size, 2))
    ends = {s: next((n for n in slices if n > s), 32) for s in slices}
    for i, (at, source, faster, back) in enumerate(found):
        source = source if source in ends else max(s for s in slices if s <= source)
        until = found[i + 1][0] if i + 1 < len(found) else 32
        a, b = round(starts[at]), round(starts[until])
        if edit == "stop" and i == len(found) - 1:
            b = min(b, round(starts[24]))
        result[a:b] += _piece(phrase, round(starts[source]), round(starts[ends[source]]), b - a, speed * faster, rate, back)
    return result


def muffled(audio: np.ndarray) -> np.ndarray:
    """The same beat from the next room, for the start of a song and the moment before it comes back."""
    return shape.filtered(audio, "low", 900)[:len(audio)]


def held_back(audio: np.ndarray, most: float = 0.89) -> np.ndarray:
    """No sample of the file may reach full scale."""
    return audio * min(1.0, most / max(1e-9, float(np.abs(audio).max(initial=0))))


def polarity(layer: np.ndarray, kit: np.ndarray) -> float:
    """Two recordings of one stroke can cancel each other, so the sample may have to be turned over."""
    n = min(len(layer), len(kit))
    return -1.0 if float((layer[:n] * kit[:n]).sum()) < 0 else 1.0


def plan(score: Score) -> list[tuple[Section, int, str, int]]:
    """Which version plays in each pair of bars, and for how many steps: (section, bar, edit, steps). The muffled one opens a song and fills
    its break. Where the drummer stops, the sample stops too, so that a silence before a big moment stays one."""
    from .compose import DRUMS
    beat, result = BREAKS[score.spec["groove"]], []
    for section, after in zip(score.sections, [*score.sections[1:], None]):
        kit = any(section.id in score.parts.get(d, {}) for d in ("kick", "snare"))
        quiet = section.energy < 0.45
        first = max((section.enters.get(d, 0) for d in ("kick", "snare") if d in section.enters), default=0) if kit else section.bars // 2
        if section.kind == "outro" and not kit:
            continue
        for n, bar in enumerate(range(first + first % 2, section.bars - 1, 2)):
            begin = bar * 16
            strokes = [x.step - begin for d in DRUMS if d in score.parts for x in score.parts[d].get(section.id, []) if 0 <= x.step - begin < 32]
            until = min(32, (int(max(strokes)) // 4 + 1) * 4) if strokes else 0 if kit else 28 if after and after.kind == "peak" and bar >= section.bars - 2 else 32
            if until:
                result.append((section, bar, "muffled" if quiet else beat.edits[n % len(beat.edits)], until))
    return result
