"""How each kind of sound is built, as a sound designer would: attack, body, texture and tail.

A recipe picks recordings from the library where a real thing needs one, adds sounds made from nothing, and leaves
room for chance. Levels here are the peak of a layer after all of its shaping, in dB.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import numpy as np

from .places import PLACES, find
from .samples import FREE, Item, search, slug_words

Sound = dict[str, Any]
MAKE = {"hz", "hz_end", "decay", "glide", "density", "color", "rough", "material"}


class Bench:
    """Where one sound is built: its chance, the words that were asked for, and the recordings that fit them."""

    def __init__(self, library: dict[str, Item], rs: np.random.RandomState, words: list[str], source: str = "", traits: dict[str, int] | None = None):
        self.library = {k: v for k, v in library.items() if v["origin"]["license"] in FREE}
        self.rs, self.words, self.source = rs, words, source
        self.used: list[str] = []
        self.traits = dict(traits or {})

    def u(self, low: float, high: float) -> float:
        return round(float(self.rs.uniform(low, high)), 4)

    def amount(self, trait: str) -> int:
        """A trait that the recipe takes care of itself, such as how hard it rains."""
        return self.traits.pop(trait, 0)

    def has(self, *words: str) -> bool:
        return any(w in self.words for w in words)

    def pool(self, query: str) -> list[str]:
        """Recordings for a query, narrowed by every word of the request that some of them carry."""
        found = [n for q in ((self.source,) if self.source else query.split("|")) for n, _ in search(q, self.library)]
        for word in self.words:
            closer = [n for n in found if any(t.startswith(word) for t in self.library[n]["tags"])]
            found = closer if len(closer) >= 2 else found
        return found

    def pick(self, query: str, near: str = "", longer: float = 0.0, shorter: float = 1e9) -> str | None:
        found = self.pool(query)
        for test in (lambda n: longer <= self.library[n]["seconds"] <= shorter, lambda n: not near or near in self.library[n]["tags"],
                     lambda n: n not in self.used):
            found = [n for n in found if test(n)] or found
        if not found:
            return None
        self.used.append(name := found[self.rs.randint(len(found))])
        return name

    def take(self, name: str, sample: str, db: float, **shaping: Any) -> dict[str, Any]:
        return {"id": name, "sample": sample, "db": db, **shaping}

    def made(self, name: str, kind: str, db: float, seconds: float, **settings: Any) -> dict[str, Any]:
        make = {"kind": kind, "seconds": round(seconds, 4), "seed": int(self.rs.randint(1 << 31)), **{k: v for k, v in settings.items() if k in MAKE}}
        return {"id": name, "make": make, "db": db, **{k: v for k, v in settings.items() if k not in MAKE}}


def low(hz: float, end: float | None = None, over: float | None = None, kind: str = "low") -> dict[str, Any]:
    return {"kind": kind, "begin": round(hz, 1), **({"end": round(end, 1)} if end else {}), **({"over": round(over, 4)} if over else {})}


def high(hz: float) -> dict[str, Any]:
    return low(hz, kind="high")


def fall(seconds: float, start: float = 0.0) -> list[list[float]]:
    """An even fall by 60 dB."""
    return [[0, 0], [round(max(0.001, start), 4), 0], [round(max(0.001, start) + seconds, 4), -60]]


# Weapons

def gunshot(b: Bench) -> Sound:
    """A real shot is far louder than any speaker. What tells the ear so is overload: highs that are pushed until they tear."""
    shots = "gunshot"
    first, second, third = b.pick(shots, "near"), b.pick(shots, "near", 0.4), b.pick(shots, "mid", 1.2)
    hold = b.u(0.35, 0.8)
    layers = [b.made("punch", "thump", b.u(-7, -2), 0.5, hz=b.u(130, 220), hz_end=b.u(38, 62), decay=b.u(0.05, 0.13), rough=0.2, at=0.001)]
    if first and second and third:
        layers += [b.take("attack", first, b.u(-3, 0), length=b.u(0.06, 0.16), speed=b.u(0.9, 1.4), filters=[high(b.u(500, 1800))],
                          drive=b.u(0.1, 0.45), fade_out=0.03, align=True),
                   b.take("body", second, b.u(-3, 0), speed=b.u(0.72, 1.15), length=hold, filters=[low(b.u(9000, 16000), b.u(1500, 3500), hold)],
                          envelope=fall(hold * 1.3, 0.03), drive=b.u(0.05, 0.35), fade_out=0.05, align=True),
                   b.take("overload", second, b.u(4, 8), speed=b.u(0.95, 1.3), length=0.3, filters=[high(b.u(1500, 2600))], drive=b.u(0.8, 1),
                          envelope=fall(b.u(0.2, 0.34), b.u(0.03, 0.06)), fade_out=0.05, align=True),
                   b.take("tail", third, b.u(-19, -10), at=0.03, speed=b.u(0.8, 1.1), length=2.2, filters=[low(b.u(5000, 9000), b.u(900, 1800), 1.2), high(90)],
                          fade_in=0.03, fade_out=1.0, align=True, skip=0.05)]
    else:
        layers += [b.made("attack", "noise", 0, 0.12, color=b.u(-1, 2), envelope=fall(b.u(0.03, 0.07)), filters=[high(b.u(700, 1800))], drive=0.4),
                   b.made("body", "noise", 0, 0.7, color=b.u(-5, -3), envelope=fall(b.u(0.25, 0.5)), filters=[high(180)], drive=0.5),
                   b.made("overload", "noise", b.u(1, 4), 0.3, color=-4, filters=[high(b.u(900, 1600)), low(b.u(6500, 9000))], drive=b.u(0.8, 1), envelope=fall(b.u(0.16, 0.26), 0.03)),
                   b.made("tail", "noise", -20, 2, color=-6, at=0.04, envelope=fall(b.u(1.2, 1.9)), fade_in=0.05)]
    sound: Sound = {"seconds": b.u(1.4, 2.1), "channels": 1, "drive": b.u(0.15, 0.4), "low_db": b.u(0, 3), "high_db": b.u(2, 5), "layers": layers}
    if b.has("burst", "automatic", "machine", "smg"):
        gap, count = 60 / b.u(550, 900), int(b.rs.randint(3, 7))
        single = [{**x, **({"length": min(x.get("length", 1), 0.35)} if "sample" in x else {})} for x in layers if x["id"] in ("attack", "body", "overload")]
        last = [{**x, "at": round(x.get("at", 0) + gap * (count - 1), 4)} for x in layers]
        repeats = [{**x, "id": f"{x['id']}_{i + 1}", "at": round(gap * i + b.u(0, 0.004), 4), "speed": round(x["speed"] * b.u(0.97, 1.03), 4), "db": x["db"] + b.u(-1.5, 0)}
                   for i in range(count - 1) for x in single if "speed" in x]
        sound |= {"layers": repeats + last, "seconds": round(sound["seconds"] + gap * (count - 1), 4)}
    return sound


def sword(b: Bench) -> Sound:
    hz, clash = b.u(700, 1500), b.has("clash", "hit", "block", "parry", "clang")
    if b.traits.get("squelch", 0) > 0 or b.traits.get("wet", 0) > 0:  # into something soft: no ringing, a cut and a blow
        return {"seconds": 0.9, "channels": 1, "drive": b.u(0.15, 0.35), "layers": [
            b.made("body", "whoosh", -5, b.u(0.14, 0.22), hz=1500, hz_end=b.u(5000, 8000), glide=0.75, rough=0.3, filters=[high(900)]),
            b.made("attack", "noise", b.u(-3, 0), 0.07, color=0, envelope=fall(b.u(0.03, 0.05)), filters=[high(1500), low(9000)], at=0.002, drive=0.5),
            b.made("punch", "thump", b.u(-4, -1), 0.25, hz=b.u(170, 230), hz_end=b.u(65, 90), decay=b.u(0.04, 0.07)),
            b.made("metal", "ring", b.u(-20, -15), 0.5, hz=hz * 1.6, decay=0.15, rough=0.5)]}
    ring = b.made("body", "ring", -4, 1.8, hz=hz, decay=b.u(0.5, 1.1), rough=b.u(0.3, 0.7), at=0 if clash else 0.05, fade_in=0 if clash else 0.12)
    if clash:
        return {"seconds": 1.6, "channels": 1, "drive": 0.2, "layers": [
            ring, b.made("texture", "ring", -7, 1.2, hz=hz * b.u(1.3, 1.7), decay=0.5, rough=0.8, at=b.u(0.004, 0.02)),
            b.made("attack", "noise", 0, 0.05, color=2, envelope=fall(0.025), filters=[high(1500)]),
            b.made("punch", "thump", -10, 0.2, hz=240, hz_end=110, decay=0.03)]}
    return {"seconds": 1.3, "channels": 1, "layers": [
        ring, b.made("texture", "whoosh", -3, b.u(0.3, 0.5), hz=1500, hz_end=b.u(6000, 9000), glide=0.6, rough=0.2, filters=[high(900)]),
        b.made("attack", "drops", -8, 0.35, hz=5000, density=b.u(300, 700), decay=0.0015, rough=0.6, fade_out=0.1)]}


def bow(b: Bench) -> Sound:
    """A shot: the string snaps, the wood shakes and the arrow leaves. Or a hit: a thud, the point biting, and the shaft trembling."""
    heavy = b.has("crossbow")
    if b.has("hit", "impact", "thud", "strike"):
        hard = next((m for m in ("metal", "stone") if b.has(m)), "wood")
        return {"seconds": 0.9, "channels": 1, "drive": b.u(0.1, 0.3), "layers": [
            b.made("punch", "thump", b.u(-5, -2), 0.25, hz=b.u(170, 240), hz_end=b.u(80, 110), decay=b.u(0.03, 0.05), rough=0.4),
            b.made("body", "ring", b.u(-4, -1), 0.4, hz=b.u(230, 380), material=hard, decay=b.u(0.3, 0.6) if hard != "metal" else 0.25, rough=0.8),
            b.made("attack", "noise", b.u(-2, 0), 0.05, color=b.u(-1, 1), envelope=fall(b.u(0.015, 0.03)), filters=[high(1200)], drive=0.4),
            b.made("shaft", "engine", b.u(-13, -8), 0.45, hz=b.u(24, 38), rough=0.3, at=0.006, envelope=fall(b.u(0.25, 0.42)), filters=[high(180), low(2600)]),
            b.made("texture", "drops", b.u(-17, -12), 0.2, hz=2600, density=b.u(150, 400), decay=0.002, rough=0.6, at=0.01, envelope=[[0, 0], [0.2, -34]])]}
    length = b.u(0.28, 0.45)
    layers = [b.made("attack", "noise", b.u(-3, 0), 0.05, color=b.u(0, 2), envelope=fall(b.u(0.012, 0.025)), filters=[high(b.u(1400, 2400))], drive=0.3),
              b.made("string", "ring", b.u(-6, -2), 0.4, hz=b.u(95, 160), material="string", decay=b.u(0.05, 0.1), rough=b.u(0.4, 0.8)),
              b.made("body", "ring", b.u(-6, -3), 0.35, hz=b.u(180, 320), material="wood", decay=b.u(0.35, 0.7), rough=0.7, at=0.002),
              b.made("punch", "thump", b.u(-9, -5), 0.2, hz=170, hz_end=b.u(70, 95), decay=b.u(0.025, 0.045)),
              b.made("arrow", "whoosh", b.u(-9, -4), length, hz=b.u(1100, 1800), hz_end=b.u(3800, 6500), glide=b.u(0.12, 0.25), rough=b.u(0.2, 0.5), at=0.015, filters=[high(700)]),
              b.made("feathers", "engine", b.u(-20, -14), length, hz=b.u(45, 75), rough=0.4, at=0.02, envelope=fall(length), filters=[high(1200)])]
    if heavy:
        layers += [b.made("latch", "ring", b.u(-7, -4), 0.3, hz=b.u(700, 1100), material="metal", decay=0.06, rough=0.7),
                   b.made("stock", "thump", -3, 0.25, hz=200, hz_end=75, decay=0.05)]
    return {"seconds": round(length + 0.45, 3), "channels": 1, "drive": b.u(0.05, 0.25), "layers": layers}


def explosion(b: Bench) -> Sound:
    size, shot, metal = b.u(1.6, 2.6), b.pick("gunshot", "mid", 1.2), b.pick("gong|metal|brake|anvil", longer=1.0)
    layers = [b.made("attack", "noise", -1, 0.3, color=b.u(-2, 1), envelope=fall(b.u(0.08, 0.16)), drive=0.6),
              b.made("punch", "thump", -4, 1.6, hz=b.u(90, 140), hz_end=b.u(26, 38), glide=b.u(0.05, 0.12), decay=b.u(0.3, 0.55)),
              b.made("body", "noise", 0, size + 0.6, color=b.u(-4, -2.5), filters=[low(b.u(9000, 15000), b.u(300, 600), size)], envelope=fall(size * 1.2, 0.08), drive=0.7),
              b.made("texture", "drops", b.u(-17, -11), size, hz=b.u(900, 2200), density=b.u(60, 160), decay=0.012, rough=0.8, at=b.u(0.12, 0.25),
                     envelope=[[0, -14], [0.2, 0], [round(size, 3), -34]], pan=b.u(-0.4, 0.4)),
              b.made("tail", "wind", b.u(-16, -11), size + 1.4, hz=b.u(70, 120), rough=0.5, at=0.1, fade_in=0.3, fade_out=size)]
    if shot:
        layers.append(b.take("crack", shot, -3, speed=b.u(0.4, 0.65), drive=0.5, length=1.2, fade_out=0.6, align=True))
    if metal and b.has("metal", "ship", "car", "vehicle", "robot"):
        layers.append(b.take("debris", metal, -12, speed=b.u(0.4, 0.7), at=0.08, fade_out=1.0))
    return {"seconds": round(size + 1.6, 3), "drive": 0.45, "low_db": b.u(0, 3), "room": {"seconds": 2.2, "level_db": -14, "before": 0.03}, "layers": layers}


def laser(b: Bench) -> Sound:
    """A struck spring, as film blasters are made: the sweep comes from high tones that run ahead. A longer wire makes a cannon."""
    big = b.has("cannon") or b.traits.get("size", 0) > 0
    wire, hz, length = b.u(0.05, 0.085) if big else b.u(0.018, 0.045), b.u(600, 1000) if big else b.u(800, 1700), b.u(0.5, 0.75) if big else b.u(0.28, 0.45)
    charge = b.u(0.16, 0.24) if b.has("charge") or big else 0.0
    layers = [b.made("body", "spring", 0, length, hz=hz, glide=wire, decay=b.u(0.09, 0.2), rough=b.u(0.1, 0.5), at=charge, drive=b.u(0.25, 0.55)),
              b.made("second", "spring", b.u(-7, -3), length, hz=hz * b.u(0.55, 0.8), glide=wire * b.u(1.1, 1.5), decay=b.u(0.1, 0.2), rough=0.6, at=round(charge + b.u(0, 0.004), 4), drive=b.u(0.3, 0.7)),
              b.made("attack", "noise", b.u(-9, -5), 0.03, color=1, envelope=fall(0.014), filters=[high(1800)], at=charge),
              b.made("punch", "thump", b.u(-9, -4) + 4 * big, 0.3, hz=b.u(190, 250), hz_end=45 if big else 70, decay=0.11 if big else 0.05, at=charge)]
    if charge:  # the same wire backwards: it gathers before it fires
        layers.append(b.made("charge", "spring", -9, charge, hz=hz, glide=wire, decay=0.15, rough=0.4, reverse=True, fade_in=round(charge * 0.7, 3), fade_out=0.004))
    return {"seconds": round(charge + length + 0.35, 3), "channels": 1, "drive": b.u(0.1, 0.35), "room": {"seconds": 0.35, "level_db": -18, "before": 0.006}, "layers": layers}


# Foley

SURFACES = {"wood": (190, "wood", 1400), "metal": (320, "metal", 4200), "stone": (260, "stone", 3200), "concrete": (240, "stone", 2600), "tile": (420, "stone", 4500)}


def footstep(b: Bench) -> Sound:
    weight = b.made("weight", "thump", b.u(-20, -14), 0.2, hz=b.u(110, 150), hz_end=b.u(60, 80), decay=b.u(0.015, 0.03), rough=0.1, at=0.004)
    surface = next((s for s in SURFACES if s in b.words), None)
    if not surface and (heel := b.pick("footstep")):
        toe, grit = b.pick("footstep"), b.pick("footstep")
        return {"seconds": 0.75, "channels": 1, "low_db": b.u(-3.5, -0.5), "high_db": b.u(-3, 1.5), "layers": [
            b.take("heel", heel, 0, speed=b.u(0.86, 1.16), length=0.6, fade_out=0.1), weight,
            b.take("toe", toe, b.u(-12, -5), speed=b.u(0.9, 1.2), at=b.u(0.05, 0.13), length=0.4, filters=[high(b.u(150, 500))], fade_in=0.01, fade_out=0.12),
            b.take("grit", grit, b.u(-17, -9), speed=b.u(1.1, 1.5), at=b.u(0.01, 0.06), length=0.3, filters=[high(b.u(1500, 3500))], fade_in=0.015, fade_out=0.12)]}
    hz, material, scuff = SURFACES[surface or "stone"]
    hz *= b.u(0.85, 1.2)
    later = b.u(0.05, 0.1)
    knock = [b.made(n, "ring", db, 0.6, hz=hz * m, material=material, decay=b.u(0.5, 1.0) if material != "metal" else b.u(0.12, 0.3), rough=0.6, at=at)
             for n, db, m, at in (("heel", 0, 1, 0), ("toe", b.u(-9, -4), b.u(1.2, 1.5), later))]
    return {"seconds": 0.6, "channels": 1, "low_db": b.u(-3.5, -0.5), "high_db": b.u(-4, 1), "room": {"seconds": 0.35, "level_db": -20, "before": 0.005}, "layers": [
        *knock, weight, b.made("grit", "drops", b.u(-15, -9), 0.16, hz=scuff, density=b.u(500, 1100), decay=0.0012, rough=0.5, at=0.004,
                               envelope=[[0, 0], [0.16, -30]], filters=[high(500)])]}


def door(b: Bench) -> Sound:
    metal = b.has("metal", "iron", "steel", "vault", "bunker", "cell")
    drum, clang = b.pick("bass drum|bdrum|drum"), b.pick("anvil|brake|metal", shorter=6)
    layers = [b.made("punch", "thump", -8, 0.4, hz=b.u(120, 170), hz_end=b.u(48, 70), decay=b.u(0.05, 0.1)),
              b.made("attack", "ring", 0, 0.5, hz=b.u(170, 260), material="wood", decay=1.0, rough=0.9),
              b.made("latch", "ring", b.u(-13, -8), 0.3, hz=b.u(1500, 2600), material="metal", decay=0.09, rough=0.9, at=b.u(0.03, 0.08)),
              b.made("texture", "noise", -9, 0.3, color=-5, envelope=fall(b.u(0.12, 0.22)))]
    if drum:
        layers.append(b.take("body", drum, -3, speed=b.u(1.1, 1.5), drive=0.4, length=0.8, envelope=fall(0.7, 0.05)))
    if metal:
        layers.append(b.take("metal", clang, -4, speed=b.u(0.45, 0.7), filters=[low(6000, 1200, 0.8)], length=2, fade_out=0.8) if clang
                      else b.made("metal", "ring", -4, 2, hz=b.u(140, 240), decay=0.7, rough=0.8, filters=[low(5000)]))
    return {"seconds": 2.4 if metal else 1.3, "channels": 1, "drive": 0.25, "room": {"seconds": 1.6 if metal else 0.7, "level_db": -15}, "layers": layers}


def impact(b: Bench) -> Sound:
    material = next((m for m in ("metal", "glass", "wood", "stone", "plastic", "crystal") if m in b.words), None)
    layers = [b.made("punch", "thump", b.u(-5, -1), 0.5, hz=b.u(130, 210), hz_end=b.u(45, 75), decay=b.u(0.05, 0.12)),
              b.made("attack", "noise", b.u(-2, 1), 0.2, color=b.u(-2, 1), envelope=fall(b.u(0.07, 0.16)), drive=0.3),
              b.made("texture", "drops", b.u(-20, -13), 0.5, hz=b.u(1500, 4000), density=b.u(80, 200), decay=0.004, rough=0.8, at=0.02, envelope=[[0, 0], [0.5, -30]])]
    metal = b.pick("anvil|brake|metal", shorter=8) if material == "metal" or b.source else None
    drum = b.pick("bass drum|bdrum|drum") if not material else None
    if found := metal or drum:
        layers.append(b.take("body", found, 0, speed=b.u(0.6, 1.2), drive=b.u(0.1, 0.4), length=1.8, fade_out=0.6))
    else:
        layers.append(b.made("body", "ring", 0, 1.6, hz=b.u(180, 420), material=material or "wood", decay=b.u(0.5, 1.1), rough=b.u(0.5, 1)))
    return {"seconds": 2.0 if material in ("metal", "crystal") else 1.1, "channels": 1, "drive": b.u(0.1, 0.35),
            "room": {"seconds": 0.8, "level_db": -18}, "layers": layers}


def shatter(b: Bench) -> Sound:
    shards = [b.made(f"shard_{i + 1}", "ring", b.u(-13, -5), 0.7, hz=b.u(1200, 4200), material="glass", decay=b.u(0.2, 0.6), rough=0.8,
                     at=round(0.01 + 0.5 * b.u(0, 1) ** 2, 4), pan=b.u(-0.6, 0.6)) for i in range(7)]
    return {"seconds": 1.7, "channels": 1, "room": {"seconds": 0.6, "level_db": -20}, "layers": [
        b.made("attack", "noise", 0, 0.12, color=3, envelope=fall(0.06), filters=[high(1200)]), b.made("punch", "thump", -9, 0.2, hz=260, hz_end=120, decay=0.03),
        b.made("body", "drops", -2, 1.2, hz=b.u(4500, 6500), density=b.u(150, 300), decay=0.012, rough=0.7, envelope=[[0, 0], [0.12, -4], [1.2, -40]], filters=[high(1500)]), *shards]}


# Weather, water and fire

def rain(b: Bench) -> Sound:
    amount = 2 ** b.amount("size")
    loop = {"loop": True}
    layers = [b.made("body", "noise", -14 + 2 * amount, 13, color=-1.5, filters=[high(700), low(9000)], **loop),
              b.made("texture", "drops", 0, 13, hz=b.u(3000, 4500), density=900 * amount, decay=0.0022, rough=0.6, **loop),
              b.made("near", "drops", -5, 13, hz=b.u(1400, 2200), density=22 * amount, decay=0.007, rough=0.5, **loop),
              b.made("ground", "bubbles", -12, 13, hz=900, density=40 * amount, decay=0.03, rough=0.6, **loop)]
    if b.has("roof", "window", "metal", "tent", "umbrella", "car"):
        layers.append(b.made("roof", "drops", -4, 13, hz=b.u(500, 900), density=160 * amount, decay=0.008, rough=0.6, **loop))
    return {"seconds": 12, "loop": True, "layers": layers}


def wind(b: Bench) -> Sound:
    b.amount("size")
    return {"seconds": 16, "loop": True, "layers": [
        b.made("body", "wind", 0, 18, hz=b.u(260, 480), rough=b.u(0.4, 0.8), loop=True),
        b.made("low", "wind", -5, 18, hz=b.u(80, 130), rough=0.4, loop=True),
        b.made("air", "wind", -14, 18, hz=b.u(1500, 2600), rough=0.7, loop=True)]}


def thunder(b: Bench) -> Sound:
    claps = [b.made(f"clap_{i + 1}", "noise", b.u(-8, 0), 1.6, color=b.u(-6, -4), at=round(i * b.u(0.12, 0.4), 4), filters=[low(b.u(1500, 6000), 150, 1.4)],
                    envelope=fall(b.u(0.8, 1.6), 0.03), drive=0.6, pan=b.u(-0.6, 0.6)) for i in range(4)]
    return {"seconds": 7, "low_db": 3, "room": {"seconds": 3.5, "level_db": -9, "before": 0.04}, "layers": [
        *claps, b.made("body", "wind", -3, 7, hz=b.u(55, 90), rough=1, at=0.1, fade_in=0.2, fade_out=5),
        b.made("attack", "drops", -7, 0.5, hz=2500, density=300, decay=0.003, rough=0.8, envelope=[[0, 0], [0.5, -40]]),
        b.made("crackle", "noise", -3, 3, color=-2, filters=[low(9000, 500, 2)], envelope=[[0, -6], [0.1, 0], [0.35, -14], [0.5, -5], [1.1, -20], [3, -60]], drive=0.7)]}


def stream(b: Bench) -> Sound:
    amount = 2 ** b.amount("size")
    return {"seconds": 12, "loop": True, "layers": [
        b.made("body", "bubbles", 0, 13, hz=b.u(500, 800) / amount**0.5, density=140 * amount, decay=0.1, rough=0.5, loop=True),
        b.made("texture", "bubbles", -6, 13, hz=1900, density=260 * amount, decay=0.06, rough=0.6, loop=True),
        b.made("bed", "noise", -20 + 4 * amount, 13, color=-4, filters=[high(250), low(5000)], loop=True)]}


def sea(b: Bench) -> Sound:
    waves = [b.made(f"wave_{i + 1}", "whoosh", b.u(-4, 0), b.u(5.5, 7.5), hz=b.u(140, 220), hz_end=b.u(1600, 3200), glide=b.u(0.35, 0.5), rough=0.3,
                    at=round(i * 6 + b.u(0, 1.2), 3), pan=b.u(-0.5, 0.5)) for i in range(3)]
    return {"seconds": 18, "loop": True, "layers": [
        *waves, b.made("bed", "wind", -14, 20, hz=300, rough=0.3, loop=True),
        b.made("foam", "drops", -17, 20, hz=5000, density=1500, decay=0.002, rough=0.4, loop=True)]}


def drop(b: Bench) -> Sound:
    splash = b.has("splash")
    count = 14 if splash else 1
    drops = [b.made(f"drop_{i + 1}", "tone", b.u(-14, -4) if splash else 0, 0.25, hz=(hz := b.u(500, 1500)), hz_end=hz * b.u(1.4, 2.2), glide=0.05, decay=b.u(0.02, 0.05), rough=0,
                     at=round(b.u(0, 0.4) ** 1.2 if splash else 0.012, 4)) for i in range(min(count, 12))]
    layers = [*drops, b.made("attack", "drops", -12, 0.05, hz=4000, density=400, decay=0.001, rough=0.3)]
    if splash:
        layers += [b.made("body", "noise", 0, 0.9, color=-3, envelope=fall(0.6, 0.03), filters=[low(7000, 1200, 0.5), high(200)]),
                   b.made("texture", "bubbles", -4, 1.1, hz=700, density=120, decay=0.08, rough=0.6, at=0.08, fade_out=0.6)]
    return {"seconds": 1.6 if splash else 0.9, "channels": 1, "room": {"seconds": 1.0, "level_db": -16}, "layers": layers}


def fire(b: Bench) -> Sound:
    amount = 2 ** b.amount("size")
    return {"seconds": 12, "loop": True, "layers": [
        b.made("body", "wind", -5, 14, hz=b.u(110, 170), rough=0.5, loop=True),
        b.made("texture", "drops", 0, 14, hz=b.u(1800, 3000), density=14 * amount, decay=0.003, rough=1, loop=True),
        b.made("hiss", "drops", -13, 14, hz=5000, density=350, decay=0.001, rough=0.8, loop=True),
        b.made("snap", "drops", -4, 14, hz=900, density=2.2 * amount, decay=0.009, rough=0.8, loop=True)]}


# Vehicles and places

def engine(b: Bench) -> Sound:
    hz = b.u(38, 55) if b.has("truck", "tank", "bus") else b.u(120, 170) if b.has("motorcycle", "motorbike", "bike") else b.u(60, 95)
    if b.has("fast", "race", "racing"):
        hz *= 2
    return {"seconds": 6, "loop": True, "channels": 1, "drive": 0.3, "layers": [
        b.made("body", "engine", 0, 8, hz=hz, rough=b.u(0.3, 0.7), loop=True),
        b.made("low", "engine", -6, 8, hz=hz / 2, rough=0.3, filters=[low(300)], loop=True),
        b.made("air", "noise", -22, 8, color=-3, filters=[high(500)], loop=True)]}


def passing(b: Bench) -> Sound:
    side, length = 1 if b.rs.randint(2) else -1, b.u(2.6, 4.0)
    hz = b.u(110, 200)
    move = {"pan": -0.9 * side, "pan_to": 0.9 * side}
    top = round(length / 2, 3)
    bell = [[0, -34], [round(top * 0.6, 3), -14], [top, 0], [round(top * 1.4, 3), -13], [round(length, 3), -36]]
    return {"seconds": round(length, 3), "layers": [
        b.made("body", "engine", 0, length, hz=hz, hz_end=hz * 0.72, rough=0.4, envelope=bell, **move),
        b.made("texture", "whoosh", -2, length, hz=250, hz_end=b.u(2500, 4000), glide=0.5, rough=0.3, **move)]}


def city(b: Bench) -> Sound:
    cars = [b.made(f"car_{i + 1}", "whoosh", b.u(-13, -5), b.u(4, 7), hz=130, hz_end=b.u(700, 1500), glide=b.u(0.4, 0.6), rough=0.2, at=round(i * 6 + b.u(0, 3), 3),
                   pan=(p := b.u(-0.9, 0.9)), pan_to=-p) for i in range(4)]
    return {"seconds": 24, "loop": True, "layers": [
        b.made("bed", "noise", -5, 26, color=-6, filters=[low(900), high(45)], loop=True), b.made("air", "wind", -14, 26, hz=500, rough=0.2, loop=True), *cars,
        b.made("hum", "engine", -12, 26, hz=44, rough=0.6, filters=[low(400)], loop=True)]}


def ship(b: Bench) -> Sound:
    hz = b.u(42, 60)
    return {"seconds": 16, "loop": True, "low_db": 1, "room": {"seconds": 2.5, "level_db": -12}, "layers": [
        b.made("body", "noise", 0, 18, color=-7, filters=[low(b.u(250, 420)), high(30)], loop=True),
        b.made("hum", "engine", -6, 18, hz=hz, rough=0.1, filters=[low(500)], loop=True),
        b.made("air", "wind", -12, 18, hz=b.u(900, 1500), rough=0.15, loop=True),
        *(b.made(f"creak_{i + 1}", "scrape", b.u(-26, -19), b.u(0.3, 0.8), hz=b.u(20, 60), rough=0.7, fade_out=0.1, at=b.u(0, 15), pan=b.u(-0.8, 0.8)) for i in range(3))]}


# Movement and trailer

def whoosh(b: Bench) -> Sound:
    length = b.u(0.45, 0.9)
    side = 0.7 if b.rs.randint(2) else -0.7
    layers = [b.made("body", "whoosh", 0, length, hz=b.u(180, 320), hz_end=b.u(1800, 4500), glide=b.u(0.45, 0.65), rough=b.u(0.1, 0.5), pan=-side, pan_to=side),
              b.made("texture", "whoosh", b.u(-10, -5), length * 0.9, hz=b.u(900, 1500), hz_end=b.u(5000, 9000), glide=b.u(0.45, 0.65), rough=0.4, at=0.02)]
    if metal := b.pick("gong scrape|gong|metal", longer=1.0):
        layers.append(b.take("tail", metal, b.u(-14, -8), reverse=True, length=round(length, 3), speed=b.u(1.0, 1.6), fade_in=round(length * 0.6, 3), fade_out=0.06, filters=[high(400)]))
    return {"seconds": round(length + 0.25, 3), "room": {"seconds": 0.7, "level_db": -19}, "layers": layers}


def riser(b: Bench) -> Sound:
    length, hz = b.u(3.5, 5), b.u(70, 130)
    grow = [[0, -40], [round(length * 0.6, 3), -14], [round(length, 3), 0]]
    layers = [b.made("body", "scrape", -4, length, hz=hz * 0.3, hz_end=hz * 3, rough=0.7, envelope=grow, drive=0.4),
              b.made("texture", "noise", -3, length, color=-2, filters=[low(300, 11000, length), high(150)], envelope=grow),
              b.made("pulse", "engine", -9, length, hz=6, hz_end=26, rough=0.2, envelope=grow, filters=[high(120)])]
    if gong := b.pick("gong", longer=3):
        layers.append(b.take("metal", gong, -7, reverse=True, length=round(length, 3), fade_in=round(length * 0.7, 3)))
    return {"seconds": round(length + 0.6, 3), "room": {"seconds": 1.5, "level_db": -14}, "layers": layers}


def boom(b: Bench) -> Sound:
    drum, gong, hit = b.pick("bass drum|bdrum|drum"), b.pick("gong", longer=2), b.pick("anvil|brake|metal", shorter=8)
    layers = [b.made("punch", "thump", -4, 3, hz=b.u(80, 120), hz_end=b.u(27, 40), glide=0.12, decay=b.u(0.6, 1.1)),
              b.made("attack", "noise", 0, 0.2, color=0, envelope=fall(0.1), drive=0.5),
              b.made("crunch", "noise", 0, 2.4, color=b.u(-2.5, -1), filters=[low(b.u(7000, 12000), 300, 1.8)], envelope=fall(b.u(1.2, 2.0), 0.05), drive=0.7)]
    if drum:
        layers.append(b.take("body", drum, -1, speed=b.u(0.5, 0.75), drive=0.55))
    if hit:
        layers.append(b.take("metal", hit, b.u(-5, -1), speed=b.u(0.5, 0.9), drive=0.4, length=3, fade_out=1.5))
    layers.append(b.take("tail", gong, -9, speed=b.u(0.35, 0.6), length=3, filters=[low(9000, 400, 3.5)], drive=0.3, fade_out=2.5, pan=-0.4, pan_to=0.4) if gong
                  else b.made("tail", "ring", -12, 5, hz=b.u(60, 95), decay=2.5, rough=0.9))
    return {"seconds": 5, "drive": 0.2, "high_db": 3, "room": {"seconds": 3.5, "level_db": -11, "before": 0.03}, "layers": layers}


# Interface, science fiction and magic

def click(b: Bench) -> Sound:
    hz = b.u(900, 2400)
    return {"seconds": 0.12, "layers": [
        b.made("body", "ring", 0, 0.08, hz=hz * 0.6, material="bar", decay=b.u(0.008, 0.02), rough=0.3),
        b.made("attack", "ring", b.u(-8, -3), 0.05, hz=hz * 1.9, material=("wood", "plastic", "glass")[b.rs.randint(3)], decay=0.2, rough=0.4)]}


def _notes(b: Bench, steps: tuple[int, ...], every: float, decay: float, material: str = "crystal", rough: float = 0.05) -> list[dict[str, Any]]:
    base = b.u(420, 760)
    notes = [(round(i * every, 4), base * 2 ** (s / 12)) for i, s in enumerate(steps)]
    return [x for i, (at, hz) in enumerate(notes) for x in (
        b.made(f"note_{i + 1}", "ring", -2, decay * 5, hz=hz, material="bar", decay=decay * 1.3, rough=rough, at=at),
        b.made(f"bell_{i + 1}", "ring", -9, decay * 5, hz=hz * 2, material=material, decay=decay, rough=0.1, at=at))]


def confirm(b: Bench) -> Sound:
    steps = [(0, 7), (0, 4, 7), (0, 5), (0, 12), (0, 7, 12)][b.rs.randint(5)]
    return {"seconds": 0.7, "room": {"seconds": 0.8, "level_db": -17}, "layers": _notes(b, steps, b.u(0.06, 0.09), 0.09)}


def error(b: Bench) -> Sound:
    layers = _notes(b, [(0, -1), (0, 0), (0, -6), (1, -5)][b.rs.randint(4)], b.u(0.1, 0.15), 0.07, "plastic", 0.6)
    return {"seconds": 0.8, "drive": 0.2, "layers": [{**x, "speed": 0.5} for x in layers]}


def pickup(b: Bench) -> Sound:
    steps = [(0, 5), (0, 4, 7, 12), (0, 7, 12), (0, 2, 7), (0, 5, 9, 12)][b.rs.randint(5)]
    return {"seconds": 0.9, "room": {"seconds": 1.0, "level_db": -16}, "layers": [
        *({**x, "speed": 1.6} for x in _notes(b, steps, b.u(0.045, 0.08), 0.13)), b.made("texture", "drops", -17, 0.5, hz=8000, density=90, decay=0.02, rough=0.5, fade_out=0.4)]}


def spell(b: Bench) -> Sound:
    base = b.u(260, 480)
    bells = [b.made(f"spark_{i + 1}", "ring", b.u(-16, -8), 1.2, hz=base * [2, 3, 4, 5, 6, 8][b.rs.randint(6)], material="crystal", decay=0.4, rough=0.3,
                    at=b.u(0.1, 0.9), pan=b.u(-0.8, 0.8)) for i in range(7)]
    return {"seconds": 2.6, "room": {"seconds": 2.4, "level_db": -9}, "layers": [
        b.made("body", "ring", -3, 1.6, hz=base, material="crystal", decay=0.6, rough=0.4, fade_in=0.15),
        b.made("texture", "whoosh", 0, 1.2, hz=500, hz_end=b.u(5000, 8000), glide=0.5, rough=0.4, pan=-0.7, pan_to=0.7),
        b.made("dust", "drops", -11, 1.6, hz=7000, density=250, decay=0.012, rough=0.5, envelope=[[0, -20], [0.5, 0], [1.6, -40]]),
        b.made("punch", "thump", -6, 0.6, hz=150, hz_end=50, decay=0.15, at=0.45), *bells]}


def shield(b: Bench) -> Sound:
    hz = b.u(55, 95)
    return {"seconds": 8, "loop": True, "layers": [
        b.made("body", "engine", -3, 10, hz=hz, rough=0.05, filters=[low(1200)], loop=True),
        b.made("texture", "wind", -6, 10, hz=b.u(1200, 2200), rough=0.2, loop=True),
        b.made("fizz", "drops", -10, 10, hz=6000, density=60, decay=0.003, rough=0.9, loop=True)]}


def alarm(b: Bench) -> Sound:
    hz, every = b.u(520, 900), 0.5
    notes = [b.made(f"horn_{i + 1}", "engine", 0, 0.42, hz=hz * (1 if i % 2 else 1.335), rough=0.12, fade_in=0.015, at=round(i * every, 3), fade_out=0.03) for i in range(4)]
    return {"seconds": 2, "loop": True, "channels": 1, "drive": 0.3, "room": {"seconds": 1.2, "level_db": -14}, "layers": notes}


def hit(b: Bench) -> Sound:
    """Any recordings of single hits that the user names."""
    first, second, third = b.pick(""), b.pick(""), b.pick("", longer=0.5)
    if not first:
        return impact(b)
    layers = [b.take("attack", first, 0, length=b.u(0.06, 0.15), speed=b.u(0.85, 1.25), filters=[high(b.u(500, 1500))], fade_out=0.04, align=True),
              b.take("body", second, -1, speed=b.u(0.75, 1.2), drive=b.u(0, 0.3), align=True), b.made("punch", "thump", b.u(-14, -8), 0.3, hz=150, hz_end=60, decay=0.05),
              b.take("tail", third, b.u(-14, -8), at=0.03, speed=b.u(0.7, 1.1), filters=[low(b.u(3000, 8000))], fade_in=0.03, align=True, skip=0.04)]
    return {"seconds": 3, "channels": 1, "low_db": b.u(-2, 2), "high_db": b.u(-2, 2), "layers": layers}


def creature(b: Bench) -> Sound:
    """An everyday texture slowed far down, voices bent until they are nobody's, and a huge real place around them.

    This is how film monsters are made. The scrape gives the size and the grit; animals, or a made throat, say that it is alive.
    """
    growl, slow = b.has("growl", "snarl", "purr"), b.u(0.4, 0.6)
    length = b.u(1.3, 2.0) if growl else b.u(1.8, 2.8)
    top = 0.35 if growl else b.u(0.18, 0.32)  # when it is loudest
    swell = [[0, -30], [round(length * top * 0.4, 3), -7], [round(length * top, 3), 0], [round(length * 0.7, 3), -4], [round(length, 3), -40]]
    pitch = b.u(48, 78)
    layers = [
        {**b.made("scrape", "scrape", b.u(-4, -1), length * slow, hz=b.u(50, 95), rough=b.u(0.6, 1), envelope=swell, drive=b.u(0.35, 0.65)), "speed": slow},
        b.made("throat", "throat", 0, length, hz=pitch, hz_end=pitch * b.u(0.55, 0.8), rough=b.u(0.6, 1), at=0.02, envelope=swell, drive=b.u(0.45, 0.8)),
        b.made("under", "throat", b.u(-6, -2), length, hz=pitch * b.u(0.5, 0.6), hz_end=pitch * 0.4, rough=1, at=b.u(0.03, 0.09), envelope=swell, drive=b.u(0.4, 0.7), filters=[low(900)]),
        b.made("rasp", "throat", b.u(-11, -6), length * 0.8, hz=pitch * b.u(1.9, 2.6), hz_end=pitch * 1.3, rough=1, at=b.u(0.04, 0.12), envelope=swell, drive=0.8, filters=[high(900)]),
        b.made("gravel", "drops", b.u(-20, -14), length, hz=b.u(900, 1800), density=b.u(150, 350), decay=0.004, rough=0.8, envelope=swell)]
    animals = "roar|growl|animal|horse|donkey|tiger|lion|pig|monster"
    for i, (name, db) in enumerate((("animal", -1), ("beast", -5))):
        if voice := b.pick(animals, longer=0.4):
            layers.append(b.take(name, voice, db, speed=b.u(0.38, 0.7), at=round(0.05 + 0.12 * i, 3), length=round(length, 3), fade_in=0.05, fade_out=0.3, drive=b.u(0.3, 0.7)))
    return {"seconds": round(length + 2.1, 3), "drive": b.u(0.25, 0.45), "low_db": b.u(1, 4), "layers": layers,
            "room": {"place": "cave", "seconds": PLACES["cave"]["seconds"], "level_db": -7.0}}


RECIPES: dict[str, tuple[Callable[[Bench], Sound], str]] = {
    "gunshot": (gunshot, "gunshot gun shot pistol rifle shotgun revolver firearm carbine handgun burst smg shoot"), "sword": (sword, "sword blade knife dagger clash clang sheath parry"),
    "bow": (bow, "bow arrow crossbow longbow archer archery shortbow"),
    "explosion": (explosion, "explosion explode blast grenade bomb detonation"), "laser": (laser, "laser pew blaster zap plasma phaser ray"),
    "footstep": (footstep, "footstep step walk walking run running boot stomp"), "door": (door, "door gate hatch slam"),
    "impact": (impact, "impact hit punch smash crash thud strike bang knock bump collision"), "shatter": (shatter, "shatter glass break breaking window"),
    "rain": (rain, "rain raining rainfall drizzle downpour storm"), "wind": (wind, "wind windy breeze gust blizzard gale"),
    "thunder": (thunder, "thunder lightning thunderclap"), "stream": (stream, "stream river brook creek water waterfall"),
    "sea": (sea, "sea ocean wave surf beach shore"), "drop": (drop, "drop drip droplet splash plop"),
    "fire": (fire, "fire campfire flame burning bonfire torch fireplace"), "engine": (engine, "engine motor car truck vehicle motorcycle motorbike tank bus"),
    "passing": (passing, "passing pass passby flyby drive-by overtaking"), "city": (city, "city traffic street urban downtown"),
    "ship": (ship, "spaceship spacecraft starship ship bridge cockpit reactor machinery"), "whoosh": (whoosh, "whoosh swoosh swing swipe swish woosh dash"),
    "riser": (riser, "riser rise build buildup uplifter swell"), "boom": (boom, "boom braam trailer sub drop-in cinematic"),
    "click": (click, "click button tap tick select hover menu"), "confirm": (confirm, "confirm success accept ok correct notification notify"),
    "error": (error, "error fail failure wrong denied deny cancel invalid buzzer"), "pickup": (pickup, "pickup coin collect powerup reward gem loot"),
    "spell": (spell, "spell magic magical cast teleport enchant heal portal"), "shield": (shield, "shield forcefield hum energy field"),
    "creature": (creature, "creature monster beast roar growl snarl howl dragon demon troll balrog ogre werewolf dinosaur"),
    "alarm": (alarm, "alarm siren alert warning klaxon"), "hit": (hit, "")}

# The tone that each kind must reach: the most energy below 120 Hz and the least between 2 and 6 kHz, in dB of the whole.
# Real gunshots recorded close by have about -11 dB in that upper range, and real footsteps about -14. The owner asked for
# more highs in gunshots, as if too loud for the ear, and for less bass in footsteps (2026-12-24).
TONE = {"gunshot": (-6, -8.5), "sword": (-20, -9), "bow": (-9, -11), "creature": (-3.5, -17), "explosion": (-3, -15), "laser": (-9, -12), "footstep": (-14, -16), "door": (-5, -14),
        "impact": (-6, -14), "thunder": (-3, -24), "drop": (-20, -18), "fire": (-8, -14), "engine": (-4, -18), "passing": (-6, -15), "city": (-4, -22),
        "ship": (-2, -28), "boom": (-2.5, -19), "whoosh": (-12, -9), "riser": (-8, -12), "shield": (-4, -18), "error": (-12, -16), "wind": (-8, -20), "hit": (-5, -16)}

# Words that change any sound. The number says which way.
TRAITS: dict[str, tuple[str, str]] = {
    "size": ("heavy big huge large massive deep giant powerful strong fat thick", "light small tiny little thin weak high delicate"),
    "far": ("distant far faraway away background offscreen", "near close nearby upfront"),
    "bright": ("bright crisp sharp clear shiny", "dark muffled dull dampened warm muted"),
    "wet": ("echoing echo reverb spacious wet", "dry tight"),
    "crunch": ("crunchy crispy crackly crackling", "smooth clean"),
    "juice": ("juicy tasty meaty punchy satisfying beefy fleshy", "lean"),
    "squelch": ("squishy squelchy slimy gooey bloody gory sticky slippery flesh meat blood gore guts mud muddy", ""),
    "alive": ("alive lively living organic", "static lifeless"),
    "dread": ("scary visceral primal terrifying horrifying horrific creepy menacing evil sinister demonic haunting frightening", "friendly cute funny happy"),
    "rough": ("aggressive dirty distorted gritty brutal harsh nasty overloaded", "soft gentle quiet subtle calm"),
    "long": ("long slow lasting", "short quick fast brief snappy")}
FILLER = set("a an the of for my me in on at to with and or some sound sounds effect effects sfx noise noises please make give through over under into further farther ui room strike like as is it that very really "
             "game video scene single one someone something being by from against inside outside down up off".split())
MORE, LESS = {"more", "much", "very", "really", "extra"}, {"less", "not", "without", "no", "never"}


def _root(word: str, known: set[str]) -> str | None:
    """The word itself, or what is left of a plural, 'heavier', 'heaviest' or 'echoey'."""
    forms = [word, word.removesuffix("s"), word.removesuffix("es")]
    for end in ("ier", "iest", "er", "est", "y", "ing", "ed"):
        if word.endswith(end) and len(word) > len(end) + 2:
            stem = word.removesuffix(end)
            forms += [stem, stem + "y", stem + "e", stem[:-1] if stem[-1] == stem[-2] else stem]
    return next((f for f in forms if f in known), None)


_KINDS = {w: kind for kind, (_, words) in RECIPES.items() for w in words.split()}
_TRAITS = {w: (trait, side) for trait, sides in TRAITS.items() for side, words in zip((1, -1), sides) for w in words.split()}
_MATERIALS = {"metal", "metallic", "iron", "steel", "glass", "wood", "wooden", "stone", "concrete", "tile", "plastic", "crystal", "roof", "tent", "umbrella",
              "vault", "bunker", "cell", "charge", "cannon", "automatic", "machine", "robot", "race", "racing", "block"}
_SAME = {"metallic": "metal", "iron": "metal", "steel": "metal", "wooden": "wood", "woosh": "whoosh"}
_NUMBERS = "two three four five six seven eight nine ten eleven twelve".split()
STEADY = {"rain", "wind", "stream", "sea", "fire", "engine", "city", "ship", "shield", "alarm"}  # these loop, so one is enough
_WEAK = {"shot", "impact", "strike", "shoot", "thud", "blast", "break", "breaking", "hit", "storm", "energy", "field", "warning"}  # another kind in the same phrase wins over these
_KNOWN = set(_KINDS) | set(_TRAITS) | _MATERIALS


# What is needed for a scene when no single sound is named. A word from each side has to be there.
SCENES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "medieval": ("medieval knight castle viking fantasy", "fight battle combat war duel siege",
                 ("sword swing", "sword clash", "bow shot", "arrow hit", "metal impact", "footsteps on stone")),
    "firefight": ("gun modern military shooter army soldier", "fight battle combat war firefight",
                  ("gunshots", "distant gunshots", "explosion", "footsteps on concrete", "metal impact")),
    "space": ("space sci-fi scifi galactic starship alien", "fight battle combat war dogfight", ("laser shots", "explosion", "shield", "whoosh", "alarm", "spaceship")),
    "menu": ("menu interface ui hud", "sounds effects set kit pack", ("click", "confirm", "error", "pickup"))}
_SCENE = {w for a, b, _ in SCENES.values() for w in (a + " " + b).split()} - {"space", "gun", "menu", "sounds", "effects"}
_SHIELDS = re.compile(r"\bshields?\b(?: (?:blocks?|bash(?:es)?|hits?))?")


def requests(text: str, library: dict[str, Item]) -> tuple[list[str], int | None]:
    """The single sounds that a sentence asks for, each in words of its own, and how many of each if it says so once for all.

    "Swords and bows in a cave" gives "swords in a cave" and "bows in a cave". A scene, such as medieval fighting, colors the sounds that
    are named, and when none is named it says which sounds are needed.
    """
    text = " " + " ".join(text.lower().split()) + " "
    words = {_root(w, _SCENE | {"space", "gun", "menu", "sounds", "effects"}) or w for w in slug_words(text)}
    scene = next((s for s, (a, b, _) in SCENES.items() if words & set(a.split()) and words & set(b.split())), None)
    place, bare = find(text)
    where = "" if not place else " in a " + place.replace("_", " ") if place != "field" else " outside"
    if scene == "medieval":
        bare = _SHIELDS.sub("metal impact", bare)
    pieces = [p for p in re.split(r"[,;.&+]|\b(?:and|plus|also|then|with|or)\b", bare) if slug_words(p)]
    found: list[tuple[str, dict[str, Any]]] = []
    waiting = ""
    for piece in pieces:
        asked = understand(f"{waiting} {piece}", library)
        kind = asked["kind"]
        if not kind or (scene and not set(_named(piece)) - set(" ".join(SCENES[scene][:2]).split())):
            if found and not waiting:  # it says more about the sound before it
                found[-1] = (f"{found[-1][0]}, {piece.strip()}", understand(f"{found[-1][0]}, {piece}", library))
            else:
                waiting += f" {piece.strip()}"
            continue
        phrase, waiting = f"{waiting} {piece}".strip(), ""
        same = [f for f in found if f[1]["kind"] == kind and own_words(f[1]) == own_words(asked)]
        if not same:
            found.append((" ".join(phrase.split()), asked))
    if not found:
        return ([f"{s}{where}" for s in SCENES[scene][2]] if scene else [text.strip()]), None
    if len(found) == 1:
        return [text.strip()], None
    first, count = found[0][1], None
    result = []
    for phrase, asked in found:
        if asked is not first and not any(asked["traits"].values()) and any(first["traits"].values()) and _leads(found[0][0]):
            phrase = f"{_leads(found[0][0])} {phrase}"  # "distant gunshots and explosions" are both distant
        result.append(phrase + where)
    if first["count"] and not any(f[1]["count"] for f in found[1:]):
        count = first["count"]
    return result, count


def own_words(asked: dict[str, Any]) -> list[str]:
    """The details that make one sound different from another of its kind, without the names of the kind itself."""
    names = set(RECIPES[asked["kind"]][1].split()) - {"crossbow"}
    return [d for d in asked["details"] if d not in names and d != "shoot"]


def _named(text: str) -> list[str]:
    return [w for w in slug_words(text) if _root(w, set(_KINDS))]


def _leads(phrase: str) -> str:
    """The words before the sound itself that say what it is like."""
    result = []
    for word in slug_words(phrase):
        root = _root(word, _KNOWN)
        if root in _KINDS:
            break
        if root in _TRAITS or word in MORE | LESS:
            result.append(word)
    return " ".join(result)


def understand(text: str, library: dict[str, Item]) -> dict[str, Any]:
    """What a plain sentence asks for: the kind of sound, details, traits, and the words that mean nothing here."""
    tags = {t for i in library.values() if i["origin"]["license"] in FREE for t in i["tags"]}
    text = text.lower().replace("engine room", "ship")
    place, rest = find(text)
    if place and place not in ("cave", "forest") and not any(_root(w, set(_KINDS)) for w in slug_words(rest)) and any(_root(w, set(_KINDS)) for w in slug_words(text)):
        place, rest = None, text  # the place is the sound itself, such as "in the city"
    parts = [slug_words(p) for p in re.split(r"\b(?:on|in|at|with|from|over|through|against|inside|under|near|for|into|down)\b|[,;.]", rest)]
    kind, count, details, unknown, also = None, None, [], [], []
    traits = dict.fromkeys(TRAITS, 0)
    for part in parts:
        side = 1
        found = None
        for word in part:
            if word in _NUMBERS:
                count = _NUMBERS.index(word) + 2
                continue
            if word.isdigit():
                count = int(word)
                continue
            if word in LESS or word in MORE:
                side = -1 if word in LESS else side
                continue
            known = _root(word, _KNOWN)
            if known in _TRAITS and not (known == "light" and "lightning" in part):
                trait, way = _TRAITS[known]
                traits[trait] = max(-2, min(2, traits[trait] + way * side))
                side = 1
            elif known in _KINDS and not (found and known in _WEAK):
                found = _KINDS[known]
            if known and known not in _TRAITS:
                details.append(_SAME.get(known, known))
            elif not known and (tag := _root(word, tags)) and len(word) > 2 and word not in FILLER:
                details.append(tag)
            elif not known and word not in FILLER and not _root(word, _SCENE):
                unknown.append(word)
        if kind and found and found != kind:
            also.append(found)
        kind = kind or found
    if kind == "city" and place == "street":
        place = None
    details = [d for d in details if _KINDS.get(d, kind) not in also or d in _MATERIALS]
    return {"kind": kind, "also": list(dict.fromkeys(also)), "count": count, "details": list(dict.fromkeys(details)), "traits": traits, "place": place, "unknown": unknown,
            "many": bool(kind) and kind not in STEADY and any(_root(w, set(_KINDS)) and w.endswith("s") and w not in _KINDS and _KINDS.get(_root(w, set(_KINDS)) or "") == kind for p in parts for w in p)}


CHARACTER = {"gunshot", "sword", "bow", "impact", "footstep", "door", "shatter", "hit", "explosion"}  # things that touch, break or hit
MOIST = CHARACTER - {"gunshot", "explosion"}  # where "wet" means the thing itself, and not its echo


def _menace(b: Bench, sound: Sound, kind: str) -> Sound:
    """Something alive and far too large is inside the sound: a throat under it, stone that groans behind it, and more depth."""
    dread, length = b.amount("dread"), b.u(0.7, 1.1)
    swell = [[0, -14], [0.06, 0], [round(length * 0.5, 3), -8], [round(length, 3), -40]]
    sound["low_db"] = round(min(12, sound.get("low_db", 0) + 2 * dread), 2)
    if kind != "creature":
        sound["layers"] = sound["layers"][:12] + [
            b.made("menace", "throat", b.u(-13, -9) + 2 * dread, length, hz=b.u(38, 62), hz_end=b.u(24, 34), rough=1, at=0.01, envelope=swell, drive=b.u(0.4, 0.7), filters=[low(2200)]),
            {**b.made("groan", "scrape", b.u(-19, -14) + 2 * dread, length * 0.5, hz=b.u(50, 90), rough=0.9, at=0.03, envelope=swell, drive=0.5), "speed": 0.5}]
        if "seconds" in sound:
            sound["seconds"] = round(max(sound["seconds"], length + 0.3), 3)
    return sound


def season(b: Bench, sound: Sound, kind: str) -> Sound:
    """What makes a blow feel good, as the owner asked on 2026-12-24: crunchy, alive, juicy, and wet when it should be.

    A little of the first three is always there. The words bring more, or take them away.
    """
    crunch, juice, squelch, alive = (b.amount(t) for t in ("crunch", "juice", "squelch", "alive"))
    if kind in MOIST and b.traits.get("wet", 0) > 0:
        squelch += b.amount("wet")
    if b.traits.get("dread", 0) > 0 and not sound.get("loop"):
        sound = _menace(b, sound, kind)
    if kind not in CHARACTER and not (crunch or juice or squelch):
        return sound
    add, step = [], kind == "footstep"
    if crunch > -1:  # many tiny breaks right behind the blow, pushed until they bite
        length = b.u(0.07, 0.14) * (1 + 0.5 * max(0, crunch))
        add.append(b.made("crunch", "drops", b.u(-17, -12) + 6 * crunch + 4 * (kind == "gunshot"), length, hz=b.u(1500, 3600), density=b.u(350, 900), decay=b.u(0.0012, 0.003), rough=0.7,
                          at=b.u(0.002, 0.008), envelope=[[0, 0], [round(length, 4), -32]], drive=b.u(0.5, 0.8), filters=[high(700)]))
    if juice > -1 and not (step and juice < 1):  # weight between bass and presence, where meat is. Footsteps stay light
        add.append(b.made("juice", "thump", b.u(-13, -9) + 4 * juice - 7 * (kind == "gunshot"), 0.22, hz=b.u(320, 460), hz_end=b.u(130, 190), glide=b.u(0.015, 0.03), decay=b.u(0.03, 0.06), rough=0.6,
                          at=0.002, drive=b.u(0.3, 0.6)))
    if squelch > 0:
        add += [b.made("squelch", "bubbles", b.u(-6, -2) + 3 * (squelch - 1), b.u(0.22, 0.38), hz=b.u(420, 900), density=b.u(110, 220), decay=b.u(0.03, 0.06), rough=b.u(0.6, 1),
                       at=b.u(0.008, 0.02), envelope=[[0, 0], [0.12, -5], [0.38, -34]], drive=b.u(0.3, 0.6), filters=[high(180)]),
                b.made("splat", "whoosh", b.u(-10, -6), b.u(0.1, 0.18), hz=b.u(900, 1500), hz_end=b.u(300, 500), glide=0.12, rough=0.9, at=0.004, drive=0.4)]
    for i in range(0 if alive < 0 else (2 if step else 3) + 2 * alive):  # small things that move afterwards, never twice the same
        at = b.u(0.05, 0.3)
        add.append(b.made(f"alive_{i + 1}", "drops", b.u(-27, -19) + 3 * alive, b.u(0.012, 0.05), hz=b.u(1200, 5200), density=b.u(80, 400), decay=b.u(0.001, 0.004), rough=0.8, at=at,
                          fade_out=0.008, **({"pan": b.u(-0.7, 0.7)} if sound.get("channels") != 1 else {})))
    sound["layers"] = (sound["layers"] + add)[:16]
    if kind in CHARACTER and juice > -1 and b.traits.get("wet", 0) > -1:
        sound.setdefault("room", {"seconds": b.u(0.3, 0.5), "level_db": -20, "before": 0.008})  # nothing is presented bare
    return sound


LOUD = {"gunshot", "explosion", "thunder", "impact", "door"}


def put_in(sound: Sound, place: str, kind: str = "") -> Sound:
    """Move a sound to a real place. What the recipe assumed about its surroundings goes away."""
    about = PLACES[place]
    loud = 3.0 if kind in LOUD else 0.0  # a very loud sound is overload for the ear too, so more of its echo is heard
    sound["room"] = {"place": place, "seconds": about["seconds"], "level_db": round(about["level"] + loud, 2)}
    if not sound.get("loop"):
        if "size" in about and kind == "gunshot":  # its recorded tail is of open land
            sound["layers"] = [x for x in sound["layers"] if x["id"] != "tail"]
        sound["channels"] = 2
        if "seconds" in sound:
            sound["seconds"] = round(sound["seconds"] + 0.75 * max(0.0, about["seconds"] - 0.3) + (about["answers"][-1] * 0.8 if "answers" in about else 0), 3)
    return sound


def flavor(sound: Sound, traits: dict[str, int]) -> Sound:
    """Apply the words that change any sound."""
    size, far, bright, wet, rough, long = (traits.get(t, 0) for t in ("size", "far", "bright", "wet", "rough", "long"))
    loop = sound.get("loop")

    def shift(ids: tuple[str, ...], db: float) -> None:
        for layer in sound["layers"]:
            if layer["id"].startswith(ids):
                layer["db"] = round(layer["db"] + db, 2)

    def more(name: str, by: float, low: float, high: float) -> None:
        sound[name] = round(max(low, min(high, sound.get(name, 0) + by)), 3)
    speed = 2 ** (-0.28 * size - (0.2 * long if not loop else 0))
    if speed != 1:
        for layer in sound["layers"]:
            layer["speed"] = round(max(0.1, min(10, layer.get("speed", 1) * speed)), 4)
            if "at" in layer and not loop:
                layer["at"] = round(layer["at"] / speed, 4)
            if "envelope" in layer:
                layer["envelope"] = [[round(t / speed, 4), db] for t, db in layer["envelope"]]
    if size:
        shift(("body", "punch", "weight", "low"), 2.0 * size)
        more("low_db", 2.5 * size, -15, 12)
    if far:
        shift(("attack", "overload", "crack", "near", "grit", "latch", "snap"), -7.0 * far)
        shift(("punch", "weight"), -3.0 * far)
        shift(("tail",), 4.0 * far)
        more("high_db", -8.0 * far if far > 0 else 2.0, -24, 9)
    if bright:
        more("high_db", 5.0 * bright if bright > 0 else 12.0 * bright, -24, 12)
    if rough:
        more("drive", 0.22 * rough, 0, 0.9)
        shift(("attack",), 2.0 * rough if rough > 0 else 3.0 * rough)
        shift(("overload",), 3.0 * rough if rough > 0 else 9.0 * rough)
    if (wet > 0 or far > 0) and "room" in sound and "place" in sound["room"]:
        sound["room"]["level_db"] = round(min(4, sound["room"]["level_db"] + 6 * max(wet, 0) + 5 * max(far, 0)), 2)
    elif wet > 0 or far > 0:
        room = sound.setdefault("room", {"seconds": 0.8, "level_db": -20})
        reach = max(wet, 0) + max(far, 0) * 0.7
        room["seconds"] = round(min(8, room["seconds"] * 1.6**reach + 0.6 * reach), 3)
        room["level_db"] = round(min(-2, room["level_db"] + 7 * reach), 2)
    if wet < 0:
        sound.pop("room", None)
    if "seconds" in sound and not loop:
        sound["seconds"] = round(max(0.03, sound["seconds"] / speed + (sound["room"]["seconds"] * 0.6 if wet > 0 or far > 0 else 0)), 3)
    return sound
