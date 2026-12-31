"""Families: many sounds of one kind, all different and all from the same world.

The same words, seed and library always give the same family.
"""

from __future__ import annotations

import threading
import zlib
from typing import Any

import numpy as np

from .. import meter, quality
from ..errors import DawError
from ..wavefile import decode
from . import project as fx
from . import basics, invent, layered, repeats, samples, staging
from .make import make
from .recipes import RECIPES, TONE, Bench, flavor, put_in, season, understand

RATE = fx.RATE
ALIKE = 3.5  # dB. Two real shots from one gun in one place differ by about 2.2, and shots from different guns by about 10.
SPIKE = 16.0  # dB from the loudest moment up to the peak
TORN = {"gunshot": 12.5, "bow": 13.0}  # kinds that should sound overloaded are pushed further
LOUDEST = -16.0  # LUFS, for one-shots
AMBIENT = -24.0  # LUFS, for loops
SMALL = -9.0  # dB: the least that a basic sound has above 200 Hz, against the whole
_EDGES = np.round(np.array([0, 0.008, 0.02, 0.045, 0.09, 0.18, 0.35, 0.7, 1.4]) * RATE).astype(int)
_BANDS = np.geomspace(60, 16000, 17)


def fingerprint(audio: np.ndarray) -> np.ndarray:
    """What the ear compares: level in 16 bands over eight stretches of time, without how loud the whole is."""
    mono = audio.mean(1)
    rows = []
    for a, b in zip(_EDGES, _EDGES[1:]):
        part = np.zeros(max(b - a, 1024))
        found = mono[a:b]
        part[:len(found)] = found
        power = np.abs(np.fft.rfft(part, 1 << 16 if len(part) > 8192 else 1 << 13)) ** 2
        freq = np.fft.rfftfreq((len(power) - 1) * 2, 1 / RATE)
        total = np.concatenate([[0], np.cumsum(power)])
        at = np.searchsorted(freq, _BANDS)
        rows.append((total[at[1:]] - total[at[:-1]]) / len(power) / 2 / (b - a))
    levels = 10 * np.log10(np.array(rows) + 1e-15)
    top = levels.max()
    return np.maximum(levels, top - 50) - top


def distance(one: np.ndarray, other: np.ndarray) -> float:
    """How different two sounds are, in dB, where at least one of them can be heard. A difference in level does not count."""
    heard = np.maximum(one, other) > -45
    gap = (one - other)[heard]
    return float(np.sqrt(np.mean((gap - gap.mean()) ** 2)))


class Shelf:
    """Recordings from the library, read once."""

    def __init__(self, library: dict[str, samples.Item]):
        self.library, self.audio, self.lock = library, {}, threading.Lock()

    def __call__(self, name: str) -> np.ndarray:
        with self.lock:
            if name not in self.audio:
                self.audio[name] = decode(samples.read(name, self.library)[1]).samples.astype(np.float64)
            return self.audio[name]


def _onset(audio: np.ndarray) -> int:
    """Where the blow lands: shortly before the first sample that comes near the peak of the first 100 ms."""
    loud = np.abs(audio[:RATE // 10]).max(1)
    return max(0, int(np.argmax(loud > loud.max() * 0.5)) - RATE // 2000)


def settle(sound: dict[str, Any], shelf: Shelf, meet: bool = True) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """Turn a recipe into exact settings: blows line up, and each layer gets the level that was asked for.

    The shaped layers come back too, so that they need not be made twice.
    """
    ready = {}
    for layer in sound["layers"]:
        source = make(layer["make"]) if "make" in layer else shelf(layer["sample"])
        if "speed" in layer:
            layer["speed"] = round(layer["speed"], 2)
        skip = layer.pop("skip", 0)
        if "sample" in layer and (sound.get("channels") == 1 or "place" in sound.get("room", {})):  # two microphones cancel each other's highs when mixed to one, so use one
            left, right = (source[:RATE // 2] ** 2).sum(0)
            layer["side"] = "left" if left >= right else "right"
            source = fx.one_side(source, layer["side"])
        if layer.pop("align", False):
            at = _onset(source) / RATE + skip
            if at + 0.05 < len(source) / RATE:
                layer["from"] = round(at, 6)
        layer["fade_in"] = max(layer.get("fade_in", 0), 0.0005) if "from" in layer else layer.get("fade_in", 0)
        rest = len(source) / RATE - layer.get("from", 0)
        if layer.get("length", 0) > rest:
            del layer["length"]
        if "sample" in layer:
            layer["fade_out"] = max(layer.get("fade_out", 0), 0.01)
        audio = ready[layer["id"]] = fx.shape_source(source, layer)
        peak = float(np.abs(audio).max(initial=0))
        layer["gain_db"] = round(max(-90, min(40, layer.pop("db") - 20 * np.log10(max(peak, 1e-6)))), 2)
    if meet:
        staging.together(sound, ready)
    for layer in sound["layers"]:
        for name in [k for k, v in layer.items() if v == 0 and k not in ("make",)]:
            del layer[name]
    return sound, ready


def asked_for(family: dict[str, Any], library: dict[str, samples.Item]) -> dict[str, Any]:
    """What the words of a family mean. A basic or layered sound is named first, and only what follows says how it should differ."""
    if family["kind"] == layered.KIND:
        more = family["words"].partition(",")[2]
        return understand(layered.stuff(more)[1] if invent.of(family).wet else more, library)
    return understand(family["words"].partition(",")[2] if family["kind"] == basics.KIND else family["words"], library)


def _basic(family: dict[str, Any], asked: dict[str, Any], number: int) -> dict[str, Any]:
    sound = basics.build(family["words"].partition(",")[0], family["seed"], number)
    if sound.get("loop") and "seconds" in family:
        raise DawError("invalid_input", "A basic loop has a fixed length.", "Leave the length out. It repeats for as long as the game plays it.")
    sound = flavor(sound, asked["traits"], family["kind"])
    if sound.get("loop"):  # its layers fit the circle exactly
        for layer in sound["layers"]:
            layer.pop("speed", None)
    if "seconds" in family:
        sound["seconds"] = family["seconds"]
    return put_in(sound, asked["place"], family["kind"]) if asked["place"] else sound


def _layered(family: dict[str, Any], asked: dict[str, Any], number: int, library: dict[str, samples.Item]) -> dict[str, Any]:
    more = family["words"].partition(",")[2]
    sound = layered.build(invent.of(family), family["seed"], number, library, more)
    if sound.get("loop") and "seconds" in family:
        raise DawError("invalid_input", "This loop has a fixed length.", "Leave the length out. It repeats for as long as the game plays it.")
    traits = asked["traits"]
    if not sound.get("loop"):
        sound = season(Bench(library, np.random.RandomState([family["seed"], number]), [], "", traits), sound, family["kind"])
    sound = flavor(sound, traits, family["kind"])
    if sound.get("loop"):  # what goes all the way around fits the circle exactly
        for layer in sound["layers"]:
            if "make" in layer and layer["make"]["patch"].get("round"):
                layer.pop("speed", None)
    if "seconds" in family:
        sound["seconds"] = family["seconds"]
    sound = put_in(sound, asked["place"], family["kind"]) if asked["place"] else sound
    return _echoed(sound, asked, family)


def _echoed(sound: dict[str, Any], asked: dict[str, Any], family: dict[str, Any]) -> dict[str, Any]:
    if not asked["echo"]:
        return sound
    if sound.get("loop"):
        raise DawError("invalid_input", "A background that repeats without an end has no room for echoes.", "Leave the echo out, or say 'echoing' for a larger room.")
    sound["echo"] = {"kind": asked["echo"]}
    if "seconds" in sound and "seconds" not in family:
        sound["seconds"] = round(sound["seconds"] + repeats.lasts(asked["echo"]), 3)
    return sound


def plan(family: dict[str, Any], library: dict[str, samples.Item], number: int, shelf: Shelf) -> tuple[dict[str, Any], dict[str, np.ndarray]]:
    """One candidate for a family. Only the family's words, its seed and the number decide what it is."""
    asked = asked_for(family, library)
    if family["kind"] == basics.KIND:
        return settle(_basic(family, asked, number), shelf, meet=False)  # people have judged these, and they stay as they are
    if family["kind"] == layered.KIND:
        return settle(_layered(family, asked, number, library), shelf)
    rs = np.random.RandomState([family["seed"], zlib.crc32(family["kind"].encode()), number])
    bench = Bench(library, rs, asked["details"], family.get("from", ""), asked["traits"])
    sound = RECIPES[family["kind"]][0](bench)
    if asked["echo"] and sound.get("loop"):
        raise DawError("invalid_input", "A background that repeats without an end has no room for echoes.", "Leave the echo out, or say 'echoing' for a larger room.")
    if "seconds" in family:
        sound["seconds"] = family["seconds"]
        if sound.get("loop"):
            for layer in sound["layers"]:
                if layer.get("loop") and "make" in layer:
                    layer["make"]["seconds"] = min(120, family["seconds"] + 2)
    sound = staging.stage(bench, season(bench, sound, family["kind"]), family["kind"], asked["events"], family, number)
    if asked["place"]:
        sound = put_in(sound, asked["place"], family["kind"])
    return settle(_echoed(flavor(sound, bench.traits, family["kind"]), asked, family), shelf)


def dense(sound: dict[str, Any], ready: dict[str, np.ndarray], audio: np.ndarray, facts: dict[str, Any], spike: float = SPIKE) -> tuple[np.ndarray, dict[str, Any]]:
    """Push a sound that is all spike and no weight into saturation, so that it can be as loud as the others."""
    for _ in range(4):
        if sound.get("loop") or facts["peak_db"] - facts["loudness"] <= spike or sound.get("drive", 0) >= 0.9:
            break
        sound["drive"] = round(min(0.9, sound.get("drive", 0) + 0.2), 3)
        audio, facts = fx.mix(sound, lambda layer: ready[layer["id"]])
    return audio, facts


def balance(sound: dict[str, Any], ready: dict[str, np.ndarray], kind: str, traits: dict[str, int], tone: tuple[float, float] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    """Mix a sound, and correct its tone when it comes out dull or boomy for its kind, unless that was asked for."""
    audio, facts = fx.mix(sound, lambda layer: ready[layer["id"]])
    if traits["rough"] >= 0:
        audio, facts = dense(sound, ready, audio, facts, TORN.get(kind, SPIKE))
    if not (tone := tone or TONE.get(kind)):
        return audio, facts
    most = tone[0] + 2 * traits["size"]
    least = tone[1] + 4 * traits["bright"] * (1 if traits["bright"] > 0 else 2.5) - (30 if "meters" in sound else 8) * max(0, traits["far"])
    for _ in range(3):
        found = meter.bands(audio)
        low, high = min(0.0, most - found[0]), max(0.0, least - found[3])
        if low > -0.7 and high < 0.7:
            break
        old = sound.get("low_db", 0), sound.get("high_db", 0)
        sound["low_db"], sound["high_db"] = round(max(-14, old[0] + 1.3 * low), 2), round(min(12, old[1] + 1.2 * high), 2)
        if (sound["low_db"], sound["high_db"]) == old:
            break
        audio, facts = fx.mix(sound, lambda layer: ready[layer["id"]])
    return audio, facts


def _heard(sound: dict[str, Any], ready: dict[str, np.ndarray]) -> tuple[np.ndarray, dict[str, Any]]:
    """Mix a basic sound. When nearly all of it lies below 200 Hz, a telephone or a small speaker would play nothing, so it gets less bass."""
    audio, facts = fx.mix(sound, lambda layer: ready[layer["id"]])
    for _ in range(3):
        power = np.abs(np.fft.rfft(audio.mean(1))) ** 2
        above = 10 * np.log10(power[round(200 * len(audio) / RATE):].sum() / power.sum() + 1e-9)
        if above > SMALL - 0.5:
            break
        sound["low_db"] = round(max(-14, sound.get("low_db", 0) - 1.3 * (SMALL - above)), 2)
        audio, facts = fx.mix(sound, lambda layer: ready[layer["id"]])
    return audio, facts


def complete(sound: dict[str, Any], ready: dict[str, np.ndarray], kind: str, traits: dict[str, int], tone: tuple[float, float] | None = None) -> tuple[np.ndarray, dict[str, Any], np.ndarray]:
    """Balance a sound, and only then put it in its place, so that the place may be as dark or bright as it is.

    The last result is for comparing sounds: two of them are not alike because they share a room.
    """
    room = sound.get("room")
    if kind == basics.KIND:
        audio, facts = _heard(sound, ready)
        return audio, facts, fingerprint(audio)
    if kind == layered.KIND:
        audio, facts = balance(sound, ready, kind, traits, tone)
        return audio, facts, fingerprint(audio)
    if not room or "place" not in room:
        audio, facts = balance(sound, ready, kind, traits)
        return audio, facts, fingerprint(audio)
    del sound["room"]
    dry, _ = balance(sound, ready, kind, traits)
    sound["room"] = room
    return *fx.mix(sound, lambda layer: ready[layer["id"]]), fingerprint(dry)


def grow(family: dict[str, Any], library: dict[str, samples.Item], shelf: Shelf | None = None) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The sounds of a family. Those that come out too alike or with a fault are replaced, and all are equally loud."""
    shelf, count = shelf or Shelf(library), family["count"]
    chosen: list[tuple[dict[str, Any], np.ndarray, float]] = []
    faulty: list[tuple[list[str], tuple[dict[str, Any], np.ndarray, float]]] = []
    dropped, tried, aim = 0, 0, None
    traits = asked_for(family, library)["traits"]
    plain = basics.BASICS.get(family["words"].partition(",")[0]) if family["kind"] == basics.KIND else None
    built = invent.of(family) if family["kind"] == layered.KIND else None
    alike, ceiling = (0.8, basics.PEAKS.get(plain.group, fx.CEILING)) if plain else (1.5 if built else ALIKE, fx.CEILING)

    def attempt(number: int) -> tuple[dict[str, Any], np.ndarray, float, float, list[str]]:
        sound, ready = plan(family, library, number, shelf)
        audio, facts, looks = complete(sound, ready, family["kind"], traits, built.tone if built else None)
        # its loudness, and the loudest it could be without going over the ceiling
        faults = [] if plain else quality.effect(audio, bool(facts["loop"]), RATE)  # people have judged the basic sounds, and they stay as they are
        return sound, looks, facts["loudness"] + facts["lowered_db"], facts["loudness"] + ceiling - facts["peak_db"], faults
    while len(chosen) < count and tried < 24 + 5 * count and len(faulty) < 6 + count:  # when it is the nature of the thing, more of it does not help
        size = min(24, max(1, count - len(chosen) + (count > 1) * 2)) if tried or count < 12 else 24
        made = fx.each(attempt, range(tried, tried + size))
        tried += size
        if aim is None:
            loop = made[0][0].get("loop")
            aim = min(plain.level if plain else built.level if built else AMBIENT if loop else LOUDEST, float(np.percentile([m[3] for m in made], 0 if len(made) <= 3 else 45 if built else 10)))  # a few that are all spike are replaced, and never make the others quiet
        for sound, print_, loud, reach, faults in made:
            if len(chosen) == count:
                break
            if (count > 1 and reach < aim - 0.05) or any(distance(print_, other) < alike for _, other, _ in chosen):
                dropped += 1
                continue
            if faults:
                faulty.append((faults, (sound, print_, loud)))
                continue
            chosen.append((sound, print_, loud))
    left = sorted(faulty, key=lambda f: len(f[0]))[:count - len(chosen)]  # better one with a small fault, and saying so, than none
    chosen += [f[1] for f in left]
    if not chosen:
        raise DawError("sound_empty", "No sound could be made.", "Try other words.")
    for sound, _, loud in chosen:
        sound["gain_db"] = round(max(-90, min(40, aim - loud - 0.02)), 2)
    closest = min((distance(a[1], b[1]) for i, a in enumerate(chosen) for b in chosen[:i]), default=None)
    return [c[0] for c in chosen], {"count": len(chosen), "tried": tried, "dropped": dropped, "replaced_faults": len(faulty) - len(left), "faults": sorted({w for f in left for w in f[0]}), "loudness": round(aim, 1),
                                    "closest_db": None if closest is None else round(closest, 1)}


def put(project: fx.FxProject, data: dict[str, Any], name: str, family: dict[str, Any]) -> dict[str, Any]:
    """Make a family, or make it again after its words changed, and place it in the project."""
    library = samples.allowed(samples.load(), family.get("mine", False))
    sounds, facts = grow(family, library)
    data["sounds"] = {k: s for k, s in data["sounds"].items() if s.get("family") != name}
    data.setdefault("families", {})[name] = family
    width = max(2, len(str(len(sounds))))
    known: dict[str, str] = {}
    names = []
    for number, sound in enumerate(sounds, 1):
        for layer in sound["layers"]:
            if "sample" in layer:
                sample = layer.pop("sample")
                known[sample] = known.get(sample) or fx.use(project, data, sample)
                layer["asset"] = known[sample]
        names.append(full := name if family["count"] == 1 else f"{name}_{number:0{width}}")
        if full in data["sounds"]:
            raise DawError("invalid_input", f"There is already a sound called '{full}'.", "Choose another name with --name.")
        data["sounds"][full] = {**sound, "family": name}
    fx.tidy(data)
    return {**facts, "sounds": names, "recordings": len(known), "mine": sum(bool(library[k].get("mine")) for k in known),
            "terms": sum(library[k]["origin"].get("license") == samples.TERMS for k in known)}
