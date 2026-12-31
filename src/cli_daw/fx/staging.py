"""The layers before and after a shot or a blow, and low waves that push together. events.py says why, and reads the words."""

from __future__ import annotations

import zlib
from typing import Any

import numpy as np

from . import layered
from .events import BEFORE, FITS, LANDS
from .recipes import FRAME, Bench, Sound, crunched, high, low
from .samples import Item
from .shape import RATE

NEAR = round(0.003 * RATE)  # a layer may move this far to meet the others. Nobody hears that as another moment
LOW = (40, 400)  # Hz: where waves are long enough to meet or to cancel


def _from(name: str, at: float, db: float, prefix: str, family: dict[str, Any], number: int, library: dict[str, Item], only: tuple[str, ...] = ()) -> tuple[list[dict[str, Any]], float]:
    """The layers of a designed sound, moved to where they are needed, and when the last one ends."""
    built = layered.build(name, family["seed"], number, library)
    layers = [x for x in built["layers"] if not only or x["id"].startswith(only)]
    first = min(x.get("at", 0) for x in layers) if only else 0
    for x in layers:
        x |= {"id": f"{prefix}_{x['id']}"[:64], "at": round(x.get("at", 0) - first + at, 5), "db": round(x["db"] + db, 2)}
    return layers, at + built["seconds"]


def stage(b: Bench, sound: Sound, kind: str, wanted: list[str], family: dict[str, Any], number: int) -> Sound:
    """Put what was asked for before and after the shot or the blow."""
    wanted = [w for w in wanted if w in FITS.get(kind, ())]
    if not wanted or sound.get("loop"):
        return sound
    layers, ends = sound["layers"], sound["seconds"]
    for name in wanted:
        if name in LANDS:  # films let a bullet take five to eight frames, because sooner the shot covers it
            more, last = _from(LANDS[name], FRAME * b.u(5.5, 7.5), -1, "land", family, number, b.library)
            for x in layers:
                if x["id"] == "tail":
                    x["db"] -= 5
            layers, ends = [x for x in layers if not x["id"].startswith("alive")] + more, max(ends, last)
        elif name == "fall":
            more, last = _from("body_fall", FRAME * b.u(13, 19), -2, "fall", family, number, b.library)
            layers, ends = [x for x in layers if not x["id"].startswith("alive")] + more, max(ends, last)
        elif name == "bone":  # asked for, so it is louder, and there is a second one
            layers = [x for x in layers if x["id"] != "bone"] + crunched(b, FRAME * b.u(1.1, 1.6), b.u(-3, 0)) + crunched(b, FRAME * b.u(2.4, 3.2), b.u(-9, -5), "bone_two")
    if (first := BEFORE[kind]) in wanted:
        same = np.random.RandomState([family["seed"], zlib.crc32(first.encode())])  # so that every version lands at the same moment
        hit = round(float(same.uniform(1.0, 1.3) if first == "trigger" else same.uniform(4.2, 5.2)) * FRAME, 3)
        for x in layers:
            x["at"] = round(x.get("at", 0) + hit, 5)
        if first == "trigger":
            before, _ = _from("gun_dry_fire", 0, -6, "trigger", family, number, b.library, ("hammer", "snap"))
        else:
            before = _swing(b, hit)
        layers, ends = before + layers, ends + hit
        sound["hit"] = hit
    return sound | {"layers": layers, "seconds": round(ends, 4)}


def _swing(b: Bench, hit: float) -> list[dict[str, Any]]:
    """An arm in a sleeve, loudest a frame and a half before the blow, and over before it. Nobody would hear it over the blow."""
    over, peak = round(hit - 0.4 * FRAME, 4), round(hit - 1.5 * FRAME, 4)
    before = [b.made("whoosh", "whoosh", -11, over, hz=b.u(300, 450), hz_end=b.u(1300, 2000), glide=over, rough=0.8, envelope=[[0, -26], [peak, 0], [over, -30]], fade_in=0.004)]
    for name, query, db, speed in (("swing", "swing", -8, b.u(0.8, 1.1)), ("sleeve", "cloth heavy", -14, b.u(0.8, 1.1))):
        if found := b.pick(query):
            long = min(over, b.library[found]["seconds"] / speed)
            begin = over - long
            before.append(b.take(name, found, db, at=round(begin, 4), speed=speed, length=round(long * speed, 4), filters=[high(220), low(7000)],
                                 envelope=[[0, -20], [round(max(0.01, peak - begin), 4), 0], [round(long, 4), -24]], fade_out=0.01))
    return before


def _lows(audio: np.ndarray, size: int) -> np.ndarray:
    """What a layer has between the two limits, with soft edges."""
    hz = np.fft.rfftfreq(2 * size, 1 / RATE)
    keep = np.clip((hz - LOW[0] * 0.6) / (LOW[0] * 0.4), 0, 1) * np.clip((LOW[1] * 1.3 - hz) / (LOW[1] * 0.3), 0, 1)
    return np.fft.irfft(np.fft.rfft(audio, 2 * size) * keep, 2 * size)[:size]


def together(sound: Sound, ready: dict[str, np.ndarray]) -> None:
    """Line up the low waves of the layers that make one blow, so that they push at the same time instead of against each other.

    The layer with the most weight stays where it is. The others may move by up to three milliseconds, or be turned upside down, which nobody can
    hear on its own. Layers that come later are events of their own, and stay where they are.
    """
    if sound.get("loop"):
        return
    size = round(0.12 * RATE)
    found = []
    for layer in sound["layers"]:
        audio = ready[layer["id"]]
        found.append([layer, round(layer.get("at", 0) * RATE), float((_lows(audio[:size].mean(1), size) ** 2).sum()) * 10 ** (layer.get("gain_db", 0) / 10)])
    guide = max(found, key=lambda f: f[2])
    group = sorted((f for f in found if abs(f[1] - guide[1]) <= 0.008 * RATE and f[2] > guide[2] * 10 ** -2.2), key=lambda f: -f[2])
    if len(group) < 2:
        return
    begin, wide = guide[1] - round(0.008 * RATE) - NEAR, size + 2 * NEAR + round(0.02 * RATE)

    def placed(layer: dict[str, Any], at: int) -> np.ndarray:
        audio = ready[layer["id"]].mean(1) * 10 ** (layer.get("gain_db", 0) / 20)
        room = np.zeros(wide)
        part = audio[:max(0, wide - (at - begin))]
        room[at - begin:at - begin + len(part)] = part
        return _lows(room, wide)

    sum_ = placed(guide[0], guide[1])
    steps = np.arange(-NEAR, NEAR + 1, 4)
    for layer, at, _ in group[1:]:
        own = placed(layer, at)
        fits = np.array([float(sum_ @ np.roll(own, d)) for d in steps])
        now, best = float(sum_ @ own), float(np.abs(fits).max())
        power = float(sum_ @ sum_ + own @ own)
        if power + 2 * best > 1.03 * (power + 2 * now):  # at least a little is won
            good = np.flatnonzero(np.abs(fits) >= 0.92 * best)
            pick = min(good, key=lambda i: (abs(int(steps[i])), fits[i] < 0))
            move, turn = int(steps[pick]), bool(fits[pick] < 0)
            layer["at"] = round(layer.get("at", 0) + move / RATE, 6)
            if turn:
                layer["flip"], ready[layer["id"]] = True, -ready[layer["id"]]
            own = np.roll(own, move) * (-1 if turn else 1)
        sum_ = sum_ + own
    early = min(layer.get("at", 0) for layer in sound["layers"])
    if early < 0:
        for layer in sound["layers"]:
            layer["at"] = round(layer.get("at", 0) - early, 6)
