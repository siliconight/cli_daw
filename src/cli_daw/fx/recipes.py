"""How each kind of sound is built, as a sound designer would: attack, body, texture and tail.

A recipe picks recordings from the library where a real thing needs one, adds sounds made from nothing, and leaves
room for chance. Levels here are the peak of a layer after all of its shaping, in dB.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Any

import numpy as np

from ..errors import DawError
from . import events, repeats
from .places import PLACES, find
from .samples import FREE, TERMS, Item, search, slug_words
from .shape import smear_seconds

Sound = dict[str, Any]
FRAME = 1 / 24  # of a film. Two sounds this far apart are heard as two, see events.py
MAKE = {"hz", "hz_end", "decay", "glide", "density", "color", "rough", "material"}


class Bench:
    """Where one sound is built: its chance, the words that were asked for, and the recordings that fit them."""

    def __init__(self, library: dict[str, Item], rs: np.random.RandomState, words: list[str], source: str = "", traits: dict[str, int] | None = None):
        self.library = {k: v for k, v in library.items() if v["origin"]["license"] in FREE or v["origin"]["license"] == TERMS}  # see samples.allowed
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

    def pick(self, query: str, near: str = "", longer: float = 0.0, shorter: float = 1e9, sharp: bool = False, full: bool = False,
             clear: bool = False) -> str | None:
        """One recording. A sharp one has its energy above 2 kHz and next to nothing below 400 Hz, as steel has. A full one has it in between.
        A clear one is not hollow: its energy lies above 400 Hz."""
        found = self.pool(query)
        if sharp:
            found = [n for n in found if max(self.library[n]["bands"][:2]) < -12 and max(self.library[n]["bands"][3:]) > -7]
        if clear:
            found = [n for n in found if max(self.library[n]["bands"][:2]) < -9] or found
        if full:
            found = [n for n in found if self.library[n]["bands"][2] > -8 and self.library[n]["bands"][1] < -5] or found
        for test in (lambda n: longer <= self.library[n]["seconds"] <= shorter, lambda n: not near or near in self.library[n]["tags"],
                     lambda n: n not in self.used):
            found = [n for n in found if test(n)] or found
        if not found:
            return None
        found = [n for n in found if self.library[n].get("mine")] or found  # who adds sounds of their own wants to hear them
        self.used.append(name := found[self.rs.randint(len(found))])
        return name

    def take(self, name: str, sample: str, db: float, **shaping: Any) -> dict[str, Any]:
        """A recording. Slowed down, its rumble falls below hearing, where it would only take up level."""
        if shaping.get("speed", 1) < 0.8 and not any(f["kind"] == "high" for f in shaping.get("filters", [])):
            shaping["filters"] = [high(24), *shaping.get("filters", [])]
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
                   b.take("tail", third, b.u(-19, -10), at=round(FRAME, 4), speed=b.u(0.8, 1.1), length=2.2, filters=[low(b.u(5000, 9000), b.u(900, 1800), 1.2), high(90)],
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


def steel(b: Bench, name: str, db: float, at: float = 0.0, long: float = 1.0) -> dict[str, Any]:
    """A blade that rings: dozens of high tones that do not belong together, so that it is steel and not a bell."""
    return b.made(name, "knock", db, 1.1 * long, hz=b.u(700, 1100), material="blade", at=round(at, 4), envelope=fall(b.u(0.5, 0.9) * long), filters=[high(b.u(900, 1500))])


def sword(b: Bench) -> Sound:
    """Blade on blade, a blade that is drawn, or a blade that cuts into something soft."""
    draws = "sword draw"
    if b.traits.get("squelch", 0) > 0 or b.traits.get("wet", 0) > 0:  # no ringing: a cut, a blow, and what comes out
        layers = [b.made("body", "whoosh", -6, b.u(0.14, 0.22), hz=1500, hz_end=b.u(5000, 8000), glide=0.75, rough=0.3, filters=[high(900)]),
                  b.made("attack", "noise", b.u(-3, 0), 0.07, color=0, envelope=fall(b.u(0.03, 0.05)), filters=[high(1500), low(9000)], at=0.002, drive=0.5),
                  b.made("punch", "thump", b.u(-7, -4), 0.25, hz=b.u(170, 230), hz_end=b.u(65, 90), decay=b.u(0.03, 0.05)), steel(b, "metal", b.u(-20, -15), long=0.4)]
        if flesh := b.pick("slime|flesh crunch"):
            layers.append(b.take("flesh", flesh, b.u(-1, 2), speed=b.u(0.6, 0.95), at=b.u(0.004, 0.015), drive=b.u(0.2, 0.5), fade_out=0.05))
        if bone := b.pick("bite crunch|flesh crunch|body hit"):
            layers.append(b.take("bone", bone, b.u(-6, -2), speed=b.u(0.7, 1.0), filters=[high(300)], fade_out=0.05))
        return {"seconds": 0.9, "channels": 1, "drive": b.u(0.15, 0.35), "layers": layers}
    if b.has("draw", "unsheathe", "sheath"):
        layers = [steel(b, "ring", b.u(-9, -5), at=b.u(0.18, 0.28))]
        if blade := b.pick(draws):
            layers += [b.take("body", blade, 0, speed=b.u(0.62, 0.95), fade_out=0.05),
                       b.take("leather", b.pick(draws) or blade, b.u(-10, -5), speed=b.u(0.35, 0.5), filters=[high(500), low(6000)], fade_out=0.1)]
        else:
            layers += [b.made("body", "whoosh", 0, 0.4, hz=2500, hz_end=b.u(7000, 10000), glide=0.8, rough=0.9, filters=[high(1500)]),
                       b.made("leather", "drops", -9, 0.35, hz=4200, density=900, decay=0.0015, rough=0.7)]
        return {"seconds": 1.3, "channels": 1, "room": {"seconds": 0.5, "level_db": -17}, "layers": layers}
    late, metal = b.u(0.003, 0.012), "blade on blade" if b.pool("blade on blade") else "metal hit"
    layers = [steel(b, "body", b.u(-6, -2)), steel(b, "ring", b.u(-9, -5), at=late), b.made("punch", "thump", b.u(-13, -9), 0.2, hz=b.u(140, 220), hz_end=b.u(50, 80), decay=b.u(0.025, 0.045))]
    if first := b.pick(metal, sharp=True):
        second = b.pick(metal, sharp=True) or first
        layers += [b.take("attack", first, 0, speed=b.u(0.8, 1.15), drive=b.u(0.1, 0.4), fade_out=0.1),
                   b.take("grit", second, b.u(-5, -1), speed=b.u(0.45, 0.68), at=late, drive=b.u(0.3, 0.6), filters=[high(350)], fade_out=0.15)]  # the same steel far lower gives it body
        if blade := b.pick(draws):  # the edges slide apart again
            layers.append(b.take("scrape", blade, b.u(-11, -5), speed=b.u(0.7, 1.2), at=b.u(0.03, 0.09), filters=[high(1500)], fade_in=0.01, fade_out=0.08))
    else:
        layers.append(b.made("attack", "noise", 0, 0.05, color=1, envelope=fall(0.02), filters=[high(1500)], drive=0.4))
    return {"seconds": 1.4, "channels": 1, "drive": b.u(0.12, 0.3), "room": {"seconds": 0.5, "level_db": -18}, "layers": layers}


def armor(b: Bench) -> Sound:
    """A blow on a shield or on plate: dense lower metal that is choked at once, mail that rattles, and weight. Or mail that only moves."""
    mail = b.pick("armor")
    if b.has("rustle", "rattle", "movement", "move"):
        layers = [b.take("mail", mail, 0, speed=b.u(0.85, 1.15))] if mail else [b.made("mail", "drops", 0, 0.4, hz=4500, density=500, decay=0.004, rough=0.8, fade_out=0.2)]
        return {"seconds": 0.8, "channels": 1, "room": {"seconds": 0.4, "level_db": -20}, "layers": layers}
    layers = [b.made("body", "knock", b.u(-6, -2), 0.6, hz=b.u(260, 420), material="metal", envelope=fall(b.u(0.2, 0.4)), drive=b.u(0.2, 0.5)),
              b.made("punch", "thump", b.u(-8, -4), 0.3, hz=b.u(130, 190), hz_end=b.u(45, 65), decay=b.u(0.035, 0.06)),
              b.made("attack", "noise", b.u(-8, -4), 0.05, color=-3, envelope=fall(b.u(0.015, 0.03)), filters=[high(700)], drive=0.4), steel(b, "ring", b.u(-22, -17), long=0.5)]
    if plate := b.pick("metal hit", shorter=1.0, full=True):
        layers += [b.take("plate", plate, 0, speed=b.u(0.7, 1.0), drive=b.u(0.2, 0.5), filters=[high(160)], fade_out=0.1),
                   b.take("edge", b.pick("metal hit", sharp=True) or plate, b.u(-15, -10), speed=b.u(0.6, 0.9), filters=[high(800)], fade_out=0.1)]
    if mail:
        layers.append(b.take("mail", mail, b.u(-10, -5), speed=b.u(0.9, 1.2), at=b.u(0.02, 0.06), filters=[high(700)], fade_in=0.01))
    return {"seconds": 1.0, "channels": 1, "drive": b.u(0.15, 0.35), "room": {"seconds": 0.5, "level_db": -18}, "layers": layers}


def bow(b: Bench) -> Sound:
    """A shot: the string snaps, the limbs slap and the arrow leaves. Or a hit: the point bites, and the shaft trembles."""
    if b.has("hit", "impact", "thud", "strike"):
        soft = b.traits.get("squelch", 0) > 0 or b.traits.get("wet", 0) > 0
        hard = next((m for m in ("metal", "stone") if b.has(m)), "wood")
        layers = [b.made("punch", "thump", b.u(-12, -8), 0.2, hz=b.u(150, 200), hz_end=b.u(60, 85), decay=b.u(0.02, 0.035), rough=0.2),
                  b.made("body", "knock", b.u(-9, -6), 0.3, hz=b.u(420, 600), material=hard, filters=[high(400)]),
                  b.made("attack", "noise", b.u(-2, 0), 0.05, color=b.u(-1, 1), envelope=fall(b.u(0.015, 0.03)), filters=[high(1200)], drive=0.4),
                  b.made("shaft", "engine", b.u(-14, -9), 0.45, hz=b.u(24, 38), rough=0.3, at=0.006, envelope=fall(b.u(0.25, 0.42)), filters=[high(320), low(3200)]),
                  b.made("texture", "drops", b.u(-14, -9), 0.2, hz=2600, density=b.u(150, 400), decay=0.002, rough=0.6, at=0.01, envelope=[[0, 0], [0.2, -34]])]
        if target := b.pick("slime|flesh crunch" if soft else f"{hard} hit", full=True):
            layers.append(b.take("target", target, b.u(-3, 0), speed=b.u(1.0, 1.4), filters=[high(230 if soft else 480)], drive=b.u(0.1, 0.4), fade_out=0.08))
        if point := b.pick("bite crunch|flesh crunch"):
            layers.append(b.take("point", point, b.u(-9, -4), speed=b.u(1.1, 1.6), length=0.15, filters=[high(900)], fade_out=0.05))
        return {"seconds": 0.9, "channels": 1, "drive": b.u(0.1, 0.3), "layers": layers}
    heavy, length = b.has("crossbow"), b.u(0.28, 0.45)
    layers = [b.made("attack", "noise", b.u(-3, 0), 0.05, color=b.u(0, 2), envelope=fall(b.u(0.012, 0.025)), filters=[high(b.u(1400, 2400))], drive=0.3),
              b.made("string", "ring", b.u(-8, -4), 0.4, hz=b.u(95, 160), material="string", decay=b.u(0.04, 0.08), rough=b.u(0.6, 1), filters=[high(240)], drive=0.3),
              b.made("body", "knock", b.u(-9, -5), 0.3, hz=b.u(240, 380), material="wood", at=0.002, filters=[high(260)]),
              b.made("punch", "thump", b.u(-12, -8), 0.2, hz=170, hz_end=b.u(70, 95), decay=b.u(0.02, 0.035)),
              b.made("arrow", "whoosh", b.u(-6, -1), length, hz=b.u(1100, 1800), hz_end=b.u(3800, 6500), glide=b.u(0.12, 0.25), rough=b.u(0.2, 0.5), at=0.015, filters=[high(700)]),
              b.made("feathers", "engine", b.u(-20, -14), length, hz=b.u(45, 75), rough=0.4, at=0.02, envelope=fall(length), filters=[high(1200)])]
    if slap := b.pick("wood hit", sharp=True) or b.pick("wood hit"):
        layers.append(b.take("limbs", slap, b.u(-5, -1), speed=b.u(0.9, 1.4), length=0.2, filters=[high(450)], fade_out=0.08))
    if sleeve := b.pick("cloth"):
        layers.append(b.take("sleeve", sleeve, b.u(-19, -13), speed=b.u(1.0, 1.4), at=0.02, filters=[high(600)], fade_out=0.1))
    if heavy:
        layers.append(b.made("stock", "thump", -8, 0.25, hz=200, hz_end=75, decay=0.04))
        if latch := b.pick("metal hit", sharp=True):
            layers.append(b.take("latch", latch, b.u(-7, -3), speed=b.u(0.7, 1.0), length=0.25, fade_out=0.1))
        else:
            layers.append(steel(b, "latch", b.u(-9, -5), long=0.2))
    return {"seconds": round(length + 0.45, 3), "channels": 1, "drive": b.u(0.05, 0.25), "layers": layers}


def explosion(b: Bench) -> Sound:
    """No two blasts open alike: one cracks, one swells, one goes off twice. How long the fire burns and how dark it gets differ as well."""
    size, shot, metal = b.u(1.1, 3.0), b.pick("gunshot", "mid", 1.2), b.pick("gong|metal|brake|anvil", longer=1.0)
    swell, crack, dark = b.u(0, 0.045), b.u(-12, 1), b.u(-5, -1)
    layers = [b.made("attack", "noise", crack, 0.3, color=b.u(-3, 2), envelope=fall(b.u(0.04, 0.2)), drive=0.6),
              b.made("punch", "thump", b.u(-9, -1), 1.6, hz=b.u(75, 170), hz_end=b.u(26, 45), glide=b.u(0.03, 0.15), decay=b.u(0.15, 0.6)),
              b.made("body", "noise", 0, size + 0.6, color=dark, filters=[low(b.u(5000, 16000), b.u(200, 900), size)], envelope=fall(size * b.u(0.7, 1.3), 0.08), drive=0.7,
                     at=round(swell / 3, 4), fade_in=round(swell, 4)),
              b.made("texture", "drops", b.u(-19, -8), size, hz=b.u(700, 3000), density=b.u(40, 220), decay=b.u(0.005, 0.018), rough=0.8, at=b.u(0.08, 0.3),
                     envelope=[[0, -14], [0.2, 0], [round(size, 3), -34]], pan=b.u(-0.4, 0.4)),
              b.made("tail", "wind", b.u(-18, -9), size + 1.4, hz=b.u(60, 160), rough=0.5, at=0.1, fade_in=0.3, fade_out=size)]
    if shot:
        layers.append(b.take("crack", shot, b.u(-9, 0), speed=b.u(0.35, 0.8), drive=0.5, length=1.2, fade_out=0.6, align=True))
    if b.u(0, 1) < 0.35:  # something else goes up
        again = b.u(0.09, 0.4)
        layers += [b.made("second", "noise", b.u(-7, -2), 1.0, color=b.u(-4, 0), envelope=fall(b.u(0.15, 0.5)), drive=0.7, at=round(again, 4), pan=b.u(-0.5, 0.5)),
                   b.made("second_punch", "thump", b.u(-9, -4), 1.0, hz=b.u(80, 150), hz_end=b.u(30, 45), decay=b.u(0.15, 0.35), at=round(again, 4))]
    if metal and b.has("metal", "ship", "car", "vehicle", "robot"):
        layers.append(b.take("debris", metal, -12, speed=b.u(0.4, 0.7), at=0.08, fade_out=1.0))
    for i in range(3 if b.pool("rubble debris") else 0):  # what flew up comes down again
        layers.append(b.take(f"rubble_{i + 1}", b.pick("rubble debris") or "", b.u(-20, -11), speed=b.u(0.45, 1.0), at=round(b.u(0.35, 0.6) + b.u(0.2, 0.45) * i, 4), fade_out=0.08, pan=b.u(-0.7, 0.7)))
    return {"seconds": round(size + 1.6, 3), "drive": 0.45, "low_db": b.u(-1, 4), "room": {"seconds": 2.2, "level_db": -14, "before": 0.03}, "layers": layers}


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

# For each floor: the recorded steps to use, how fast they play, what gives it away, and the grit under the sole in Hz.
# The owner wants steps to be grit and click, as on gravel, and no hollow body (2026-12-24). Recorded wooden steps are hollow, so wood is only a hint.
FLOORS: dict[str, tuple[str, float, float, str, int]] = {
    "wood": ("footstep stone", 0.7, 0.88, "footstep wood", 1800), "tile": ("footstep stone", 1.1, 1.3, "", 4500), "concrete": ("footstep stone", 0.78, 0.95, "", 2600),
    "stone": ("footstep stone", 0.88, 1.12, "", 3200), "metal": ("footstep stone", 0.82, 1.02, "metal hit", 3600), "snow": ("footstep snow", 0.86, 1.1, "", 2000),
    "leaves": ("footstep leaves", 0.8, 1.2, "", 3800), "grass": ("footstep grass|footstep sand", 0.8, 1.1, "footstep leaves", 3000), "sand": ("footstep sand", 0.75, 1.1, "", 2500),
    "gravel": ("footstep gravel", 0.86, 1.16, "", 2200)}


def footstep(b: Bench) -> Sound:
    named = next((f for f in FLOORS if f in b.words), None)
    query, slow, fast, hint, scuff = FLOORS[named or "gravel"]
    later = b.u(0.06, 0.12)
    close = b.traits.get("far", 0) < 0
    # The low part of a step is made at the foot, and the ears are far from it. Only a step that is heard close up has weight.
    weight = b.made("weight", "thump", b.u(-26, -20) + 14 * close, 0.2, hz=b.u(110, 150), hz_end=b.u(60, 80), decay=b.u(0.015, 0.03), rough=0.1, at=0.004)
    heel = b.pick(query, clear=True) or (b.pick("footstep", clear=True) if not named else None)
    wet = b.traits.get("wet", 0) > 0 or b.traits.get("squelch", 0) > 0
    clear = [high(90 if close else b.u(200, 320))]  # what would sound hollow goes
    if heel:
        toe, grit = b.pick(query, clear=True) or heel, b.pick("footstep sand|footstep gravel", clear=True) or heel
        pace = b.u(slow, fast)
        layers = [b.take("heel", heel, 0, speed=pace, length=0.6, fade_out=0.08, filters=clear if FLOORS[named or "gravel"][0] == "footstep stone" else [high(60 if close else 130)]), weight,
                  b.take("toe", toe, b.u(-12, -5), speed=round(pace * b.u(0.95, 1.2), 4), at=later, length=0.4, filters=[high(b.u(250, 600))], fade_in=0.008, fade_out=0.1),
                  b.take("grit", grit, b.u(-14, -7), speed=b.u(1.0, 1.4), at=b.u(0.01, 0.06), length=0.3, filters=[high(b.u(1200, 3000))], fade_in=0.015, fade_out=0.12)]
        if hint and (floor := b.pick(hint, shorter=0.8)):
            layers.append(b.take("floor", floor, b.u(-12, -8), speed=b.u(0.85, 1.1), filters=[high(330)], fade_out=0.08))
    else:
        hard = {"wood": "wood", "metal": "metal"}.get(named or "", "stone")
        layers = [b.made("heel", "knock", b.u(-3, 0), 0.4, hz=b.u(380, 560), material=hard, rough=b.u(0.5, 1), glide=later, filters=clear), weight,
                  b.made("scuff", "noise", b.u(-7, -3), 0.2, color=-1, envelope=[[0, -8], [0.02, 0], [round(later, 4), -5], [0.19, -45]], filters=[high(600), low(scuff * 3)]),
                  b.made("grit", "drops", b.u(-8, -3), 0.2, hz=scuff, density=b.u(700, 1500), decay=0.0015, rough=0.7, at=0.004, envelope=[[0, 0], [round(later, 4), -4], [0.2, -36]], filters=[high(700)])]
    if wet and (puddle := b.pick("footstep wet")):
        layers.append(b.take("puddle", puddle, b.u(-3, 1), speed=b.u(0.8, 1.1), fade_out=0.06))
    if b.has("knight", "armored", "armor", "armour"):
        if step := b.pick("footstep armored"):
            layers.append(b.take("boot", step, b.u(-6, -2), speed=b.u(0.9, 1.1), filters=[high(300)], fade_out=0.03))
        if mail := b.pick("armor chainmail"):
            layers.append(b.take("mail", mail, b.u(-9, -4), speed=b.u(0.9, 1.2), at=b.u(0, 0.04), filters=[high(600)], fade_out=0.1))
    return {"seconds": 0.75, "channels": 1, "low_db": b.u(-3.5, -0.5), "high_db": b.u(-3, 1) - (4 if heel and query == "footstep stone" else 0), "layers": layers, **({} if named in (None, "gravel", "snow", "sand", "grass", "leaves") else
            {"room": {"seconds": 0.35, "level_db": -20, "before": 0.005}})}


def cloth(b: Bench) -> Sound:
    """Clothes, a cape or a sheet that moves. Or paper."""
    query = "paper" if b.has("paper", "page") else "cloth rustle|cloth"
    length = b.u(0.35, 0.8)
    air = b.made("air", "whoosh", b.u(-16, -10), length, hz=b.u(250, 500), hz_end=b.u(1200, 2400), glide=b.u(0.3, 0.6), rough=0.8)
    if first := b.pick(query, longer=0.25):
        layers = [b.take("body", first, 0, speed=b.u(0.85, 1.2), length=length, fade_in=0.01, fade_out=0.15),
                  b.take("texture", b.pick(query, longer=0.25) or first, b.u(-9, -3), speed=b.u(1.0, 1.5), at=b.u(0.03, 0.15), length=length, filters=[high(900)], fade_in=0.02, fade_out=0.15), air]
    else:
        layers = [b.made("body", "drops", 0, length, hz=1500, density=2500, decay=0.0012, rough=0.8, envelope=[[0, -20], [round(length * 0.3, 3), 0], [round(length, 3), -40]]), {**air, "db": -3}]
    return {"seconds": round(length + 0.25, 3), "channels": 1, "layers": layers}


def voice(b: Bench) -> Sound:
    """A person without words: effort, pain, a shout, a breath, a laugh. Only real voices sound like people."""
    wanted = {"hurt": "pain", "death": "pain", "dying": "pain", "die": "pain", "breathing": "breath", "shout": "yell", "effort": "grunt", "woman": "female", "man": "male"}
    about = [wanted.get(w, w) for w in b.words]
    kinds = [w for w in ("grunt", "pain", "yell", "breath", "cough", "gasp", "laugh", "scream", "yawn") if w in about] or ["grunt"]
    who = " female" if "female" in about else ""
    said = b.pick("|".join(f"voice {k}{who}" for k in kinds)) or b.pick("|".join(f"voice {k}" for k in kinds))
    room: Sound = {"seconds": 0.4, "level_db": -21, "before": 0.006}
    if not said:
        hz = b.u(170, 230) if who else b.u(95, 140)
        return {"seconds": 0.8, "channels": 1, "room": room, "layers": [b.made("body", "throat", 0, 0.5, hz=hz, hz_end=hz * 0.75, rough=0.2, envelope=[[0, -12], [0.05, 0], [0.3, -4], [0.5, -40]], filters=[low(6500)])]}
    length = min(b.library[said]["seconds"], 3.0)
    return {"seconds": round(length * 1.1 + 0.2, 3), "channels": 1, "room": room, "layers": [
        b.take("body", said, 0, speed=b.u(0.93, 1.07), length=round(length * 1.1, 3), fade_in=0.004, fade_out=0.05, drive=b.u(0, 0.12), filters=[high(75)])]}


def door(b: Bench) -> Sound:
    metal = b.has("metal", "iron", "steel", "vault", "bunker", "cell")
    drum, clang = b.pick("bass drum|bdrum|drum"), b.pick("anvil|brake|metal", shorter=6)
    layers = [b.made("punch", "thump", -8, 0.4, hz=b.u(120, 170), hz_end=b.u(48, 70), decay=b.u(0.05, 0.1)),
              b.made("attack", "knock", 1, 0.5, hz=b.u(100, 150), material="wood"),
              b.made("latch", "ring", b.u(-13, -8), 0.3, hz=b.u(1500, 2600), material="metal", decay=0.09, rough=0.9, at=b.u(0.03, 0.08)),
              b.made("texture", "noise", -9, 0.3, color=-5, envelope=fall(b.u(0.12, 0.22)))]
    if slam := b.pick("door slam", shorter=1.0):
        layers[0]["db"] = -13
        layers += [b.take("body", slam, 0, speed=b.u(0.75, 1.05), drive=b.u(0.1, 0.4), filters=[high(80)], fade_out=0.1),
                   b.take("frame", b.pick("door slam", shorter=1.0) or slam, b.u(-8, -3), speed=b.u(0.9, 1.3), at=b.u(0.01, 0.04), filters=[high(500)], fade_out=0.1)]
    elif drum:
        layers.append(b.take("body", drum, -3, speed=b.u(1.1, 1.5), drive=0.4, length=0.8, envelope=fall(0.7, 0.05)))
    if metal:
        layers.append(b.take("metal", clang, -4, speed=b.u(0.45, 0.7), filters=[low(6000, 1200, 0.8)], length=2, fade_out=0.8) if clang
                      else b.made("metal", "ring", -4, 2, hz=b.u(140, 240), decay=0.7, rough=0.8, filters=[low(5000)]))
    return {"seconds": 2.4 if metal else 1.3, "channels": 1, "drive": 0.25, "room": {"seconds": 1.6 if metal else 0.7, "level_db": -15}, "layers": layers}


def crunched(b: Bench, at: float, db: float, name: str = "bone") -> list[dict[str, Any]]:
    """What a blow breaks: a sliver of a dry crunch, low and squashed until it is as loud as the ear expects. It has the moment for itself."""
    long = b.u(0.07, 0.12)
    if found := b.pick("twig crunch|twig snap", shorter=0.7):
        speed = b.u(0.5, 0.68)
        return [b.take(name, found, db, at=round(at, 4), speed=speed, length=round(long * speed, 4), filters=[high(170), low(b.u(3200, 4600))], drive=b.u(0.6, 0.85), fade_out=0.045, align=True)]
    return [b.made(name, "drops", db - 2, long, hz=b.u(800, 1500), density=b.u(120, 220), decay=0.006, rough=0.8, at=round(at, 4), drive=0.7, filters=[high(170), low(4500)], envelope=fall(long * 1.6, 0.02))]


def impact(b: Bench) -> Sound:
    material = next((m for m in ("metal", "glass", "wood", "stone", "plastic", "crystal") if m in b.words), None)
    layers = [b.made("punch", "thump", b.u(-5, -1), 0.5, hz=b.u(130, 210), hz_end=b.u(45, 75), decay=b.u(0.05, 0.12)),
              b.made("attack", "noise", b.u(-2, 1), 0.2, color=b.u(-2, 1), envelope=fall(b.u(0.07, 0.16)), drive=0.3),
              b.made("texture", "drops", b.u(-20, -13), 0.5, hz=b.u(1500, 4000), density=b.u(80, 200), decay=0.004, rough=0.8, at=0.02, envelope=[[0, 0], [0.5, -30]])]
    metal = b.pick("anvil|brake|metal", shorter=8) if material == "metal" or b.source else None
    struck = {"glass": "glass break", "wood": "wood hit", "stone": "rubble debris"}.get(material or "body", "body hit") if material != "metal" else None
    if not material and not b.source and b.has("punch", "fist") and (first := b.pick("body hit")):  # one blow in three heights, and then what it did
        layers = [layers[0], b.take("body", first, 0, speed=b.u(0.6, 0.95), drive=b.u(0.2, 0.45), length=0.4, filters=[low(b.u(5000, 8000), 900, 0.05)], envelope=fall(0.34, 0.03), fade_out=0.05, align=True),
                  b.take("slap", b.pick("body hit") or first, b.u(-5, -1), speed=b.u(1.05, 1.45), length=0.13, filters=[high(b.u(900, 1500))], drive=0.3, fade_out=0.06, align=True)]
        if b.traits.get("size", 0) > -1 and b.traits.get("crunch", 0) > -1:
            layers += crunched(b, FRAME * b.u(1.1, 1.7), b.u(-7, -4))
    elif found := metal or (struck and b.pick(struck)):
        layers.append(b.take("body", found, 0, speed=b.u(0.6, 1.1), drive=b.u(0.1, 0.4), length=1.8, fade_out=0.4))
        second = b.pick("metal hit" if metal else struck or "body hit") or found
        layers.append(b.take("detail", second, b.u(-8, -3), speed=b.u(0.8, 1.3), at=b.u(0.002, 0.02), filters=[high(500)], fade_out=0.2))
    elif material in ("glass", "crystal", "metal", "plastic"):
        layers.append(b.made("body", "ring", 0, 1.6, hz=b.u(180, 420), material=material, decay=b.u(0.5, 1.1), rough=b.u(0.5, 1)))
    else:
        layers.append(b.made("body", "knock", 0, 0.6, hz=b.u(130, 260), material=material or "wood", rough=b.u(0.5, 1)))
    return {"seconds": 2.0 if material in ("metal", "crystal") else 1.1, "channels": 1, "drive": b.u(0.1, 0.35),
            "room": {"seconds": 0.8, "level_db": -18}, "layers": layers}


def shatter(b: Bench) -> Sound:
    shards = [b.made(f"shard_{i + 1}", "ring", b.u(-13, -5), 0.7, hz=b.u(1200, 4200), material="glass", decay=b.u(0.2, 0.6), rough=0.8,
                     at=round(0.01 + 0.5 * b.u(0, 1) ** 2, 4), pan=b.u(-0.6, 0.6)) for i in range(7)]
    if b.pool("glass break"):  # real glass breaks first, and its pieces fall one by one
        falls = [b.take(f"piece_{i + 1}", b.pick("glass break") or "", b.u(-16, -7) if i else 0, speed=b.u(0.75, 1.0) if i < 2 else b.u(1.0, 1.7),
                        at=0.0 if not i else round(0.02 + 0.6 * b.u(0, 1) ** 1.6, 4), fade_out=0.05) for i in range(6)]
        return {"seconds": 1.7, "channels": 1, "drive": b.u(0.05, 0.2), "room": {"seconds": 0.6, "level_db": -19}, "layers": [
            *falls, *shards[:4], b.made("punch", "thump", -13, 0.2, hz=260, hz_end=120, decay=0.03),
            b.made("dust", "drops", -13, 1.2, hz=b.u(4500, 6500), density=b.u(150, 300), decay=0.008, rough=0.7, envelope=[[0, -6], [0.12, 0], [1.2, -40]], filters=[high(1500)])]}
    return {"seconds": 1.7, "channels": 1, "room": {"seconds": 0.6, "level_db": -20}, "layers": [
        b.made("attack", "noise", 0, 0.12, color=3, envelope=fall(0.06), filters=[high(1200)]), b.made("punch", "thump", -9, 0.2, hz=260, hz_end=120, decay=0.03),
        b.made("body", "drops", -2, 1.2, hz=b.u(4500, 6500), density=b.u(150, 300), decay=0.012, rough=0.7, envelope=[[0, 0], [0.12, -4], [1.2, -40]], filters=[high(1500)]), *shards]}


# Weather, water and fire

def real(b: Bench, query: str, sound: Sound, under: float, speed: tuple[float, float] = (0.92, 1.08)) -> Sound:
    """A recorded background leads when there is one, and what was made goes underneath, so that no two are the same."""
    if name := b.pick(query):
        for layer in sound["layers"]:
            layer["db"] = round(layer["db"] - under, 2)
        sound["layers"].insert(0, b.take("recording", name, 0, speed=b.u(*speed), loop=True))
    return sound


def rain(b: Bench) -> Sound:
    size = b.amount("size")
    amount = 2 ** size
    loop = {"loop": True}
    layers = [b.made("body", "noise", -14 + 2 * amount, 13, color=-1.5, filters=[high(700), low(9000)], **loop),
              b.made("texture", "drops", 0, 13, hz=b.u(3000, 4500), density=900 * amount, decay=0.0022, rough=0.6, **loop),
              b.made("near", "drops", -5, 13, hz=b.u(1400, 2200), density=22 * amount, decay=0.007, rough=0.5, **loop),
              b.made("ground", "bubbles", -12, 13, hz=900, density=40 * amount, decay=0.03, rough=0.6, **loop)]
    if b.has("roof", "window", "metal", "tent", "umbrella", "car"):
        layers.append(b.made("roof", "drops", -4, 13, hz=b.u(500, 900), density=160 * amount, decay=0.008, rough=0.6, **loop))
    roof = b.has("roof", "window", "tent", "car")  # a downpour needs more drops than the recordings have
    return real(b, "rain skylight" if roof else "rain", {"seconds": 12, "loop": True, "layers": layers}, 18 - 6 * max(0, size))


def wind(b: Bench) -> Sound:
    b.amount("size")
    return {"seconds": 16, "loop": True, "layers": [
        b.made("body", "wind", 0, 18, hz=b.u(260, 480), rough=b.u(0.4, 0.8), loop=True),
        b.made("low", "wind", -5, 18, hz=b.u(80, 130), rough=0.4, loop=True),
        b.made("air", "wind", -14, 18, hz=b.u(1500, 2600), rough=0.7, loop=True)]}


def thunder(b: Bench) -> Sound:
    """From a bolt that tears the air close by to a long roll behind the hills. The nearer it is, the sharper it opens and the sooner it ends."""
    near, rolls = b.u(0, 1), int(b.u(3, 6.99))
    if b.has("rolling", "rumble", "rumbling"):
        near *= 0.3
    gap, claps, at = b.u(0.12, 0.3) + 0.4 * (1 - near), [], 0.0
    for i in range(rolls):
        claps.append(b.made(f"clap_{i + 1}", "noise", b.u(-10, 0), 1.8, color=b.u(-7, -4), at=round(at, 4), filters=[low(b.u(700, 2500) + 4500 * near, b.u(120, 220), 1.4)],
                            envelope=fall(b.u(0.6, 1.8), 0.03 + 0.2 * (1 - near)), drive=0.6, pan=b.u(-0.6, 0.6)))
        at += gap * b.u(0.4, 1.7)
    layers = [*claps, b.made("body", "wind", b.u(-8, 0), 7, hz=b.u(45, 110), rough=1, at=b.u(0.05, 0.6), fade_in=0.2, fade_out=5)]
    if near > 0.3:
        layers += [b.made("attack", "drops", -14 + 10 * near, 0.5, hz=b.u(1800, 3500), density=b.u(150, 450), decay=0.003, rough=0.8, envelope=[[0, 0], [b.u(0.2, 0.5), -40]]),
                   b.made("crackle", "noise", -12 + 12 * near, 3, color=b.u(-3, -1), filters=[low(9000, 500, 2)], drive=0.7,
                          envelope=[[0, -6], [0.1, 0], [b.u(0.2, 0.4), -14], [b.u(0.45, 0.8), b.u(-12, -3)], [b.u(1, 1.5), -20], [3, -60]])]
    return {"seconds": 7, "low_db": b.u(0, 4), "room": {"seconds": 3.5, "level_db": b.u(-12, -7), "before": 0.04}, "layers": layers}


def stream(b: Bench) -> Sound:
    size = b.amount("size")
    amount = 2 ** size
    return real(b, "small brook|river" if size < 0 else "river", {"seconds": 12, "loop": True, "layers": [
        b.made("body", "bubbles", 0, 13, hz=b.u(500, 800) / amount**0.5, density=140 * amount, decay=0.1, rough=0.5, loop=True),
        b.made("texture", "bubbles", -6, 13, hz=1900, density=260 * amount, decay=0.06, rough=0.6, loop=True),
        b.made("bed", "noise", -20 + 4 * amount, 13, color=-4, filters=[high(250), low(5000)], loop=True)]}, 16, (0.8, 0.95) if size > 0 else (0.92, 1.08))


def sea(b: Bench) -> Sound:
    waves = [b.made(f"wave_{i + 1}", "whoosh", b.u(-4, 0), b.u(5.5, 7.5), hz=b.u(140, 220), hz_end=b.u(1600, 3200), glide=b.u(0.35, 0.5), rough=0.3,
                    at=round(i * 6 + b.u(0, 1.2), 3), pan=b.u(-0.5, 0.5)) for i in range(3)]
    return real(b, "ocean", {"seconds": 18, "loop": True, "layers": [
        *waves, b.made("bed", "wind", -14, 20, hz=300, rough=0.3, loop=True),
        b.made("foam", "drops", -17, 20, hz=5000, density=1500, decay=0.002, rough=0.4, loop=True)]}, 10)


def woods(b: Bench) -> Sound:
    """The air of a forest: what was recorded there, over a little wind in the leaves."""
    return real(b, "forest ambience", {"seconds": 16, "loop": True, "layers": [
        b.made("air", "wind", -4, 18, hz=b.u(900, 1600), rough=0.5, loop=True), b.made("low", "wind", -8, 18, hz=b.u(150, 260), rough=0.4, loop=True),
        b.made("leaves", "drops", -14, 18, hz=b.u(3500, 5500), density=b.u(60, 160), decay=0.003, rough=0.8, loop=True)]}, 16)


def drop(b: Bench) -> Sound:
    splash = b.has("splash")
    count = 14 if splash else 1
    drops = [b.made(f"drop_{i + 1}", "tone", b.u(-14, -4) if splash else 0, 0.25, hz=(hz := b.u(500, 1500)), hz_end=hz * b.u(1.4, 2.2), glide=0.05, decay=b.u(0.02, 0.05), rough=0,
                     at=round(b.u(0, 0.4) ** 1.2 if splash else 0.012, 4)) for i in range(min(count, 12))]
    layers = [*drops, b.made("attack", "drops", -12, 0.05, hz=4000, density=400, decay=0.001, rough=0.3)]
    if splash and (water := b.pick("water splash")):
        layers = [b.take("body", water, 0, speed=b.u(0.6, 1.0), fade_out=0.15), b.take("texture", b.pick("water splash") or water, b.u(-9, -4), speed=b.u(0.9, 1.4), at=b.u(0.02, 0.1), fade_out=0.15),
                  *drops[:6], b.made("bubbles", "bubbles", -13, 1.1, hz=700, density=120, decay=0.08, rough=0.6, at=0.1, fade_out=0.6)]
    elif splash:
        layers += [b.made("body", "noise", 0, 0.9, color=-3, envelope=fall(0.6, 0.03), filters=[low(7000, 1200, 0.5), high(200)]),
                   b.made("texture", "bubbles", -4, 1.1, hz=700, density=120, decay=0.08, rough=0.6, at=0.08, fade_out=0.6)]
    return {"seconds": 1.6 if splash else 0.9, "channels": 1, "room": {"seconds": 1.0, "level_db": -16}, "layers": layers}


def fire(b: Bench) -> Sound:
    size = b.amount("size")
    amount = 2 ** size
    return real(b, "candle crackle", {"seconds": 12, "loop": True, "layers": [
        b.made("body", "wind", -5, 14, hz=b.u(110, 170), rough=0.5, loop=True),
        b.made("texture", "drops", 0, 14, hz=b.u(1800, 3000), density=14 * amount, decay=0.003, rough=1, loop=True),
        b.made("hiss", "drops", -13, 14, hz=5000, density=350, decay=0.001, rough=0.8, loop=True),
        b.made("snap", "drops", -4, 14, hz=900, density=2.2 * amount, decay=0.009, rough=0.8, loop=True)]}, -4 * size, (0.8, 1.0))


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
    if b.has("plane", "airplane", "aircraft") and (plane := b.pick("airplane flyby")):
        return {"layers": [b.take("recording", plane, 0, speed=b.u(0.85, 1.1), fade_in=0.5, fade_out=1.5)]}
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
              b.made("burst", "noise", 0, 2.4, color=b.u(-2.5, -1), filters=[low(b.u(7000, 12000), 300, 1.8)], envelope=fall(b.u(1.2, 2.0), 0.05), drive=0.7)]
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
    if b.has("coin", "gold", "money") and (coin := b.pick("coin")):
        return {"seconds": 0.9, "room": {"seconds": 0.6, "level_db": -19}, "layers": [
            b.take("body", coin, 0, speed=b.u(0.85, 1.15), fade_out=0.1), b.take("second", b.pick("coin") or coin, b.u(-10, -4), speed=b.u(0.9, 1.25), at=b.u(0.03, 0.11), fade_out=0.1)]}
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
    """Two notes, a wail that rises and falls, a pulsing horn, or quick beeps. "siren" and "klaxon" ask for one of them."""
    way = "wail" if b.has("siren") else "horn" if b.has("klaxon") else ("two", "wail", "horn", "beeps")[int(b.u(0, 3.999))]
    hz, rough = b.u(420, 950), b.u(0.05, 0.5)

    def horn(i: int, at: float, long: float, begin: float, end: float | None = None, level: float = 0) -> dict[str, Any]:
        return b.made(f"horn_{i + 1}", "engine", level, long, hz=begin, **({"hz_end": end} if end else {}), rough=rough, at=round(at, 3), fade_in=0.012, fade_out=0.025,
                      filters=[high(round(0.75 * min(begin, end or begin)))])  # a horn has no motor under it
    if way == "two":
        every, step = b.u(0.28, 0.6), (1.122, 1.189, 1.26, 1.335, 1.414, 1.498)[int(b.u(0, 5.999))]
        seconds, notes = 4 * every, [horn(i, i * every, every * b.u(0.7, 0.92), hz * (1 if i % 2 else step)) for i in range(4)]
    elif way == "wail":
        half, top = b.u(0.5, 1.4), b.u(1.35, 2.1)
        seconds, notes = 2 * half, [horn(0, 0, half, hz * 0.8, hz * 0.8 * top), horn(1, half, half, hz * 0.8 * top, hz * 0.8)]
    elif way == "horn":
        every, count = b.u(0.45, 0.9), 2
        low = hz * b.u(0.28, 0.5)
        seconds = count * every
        notes = [horn(2 * i + k, i * every, every * 0.68, low * (1 if not k else b.u(1.45, 1.52)), level=-5 * k) for i in range(count) for k in range(2)]
    else:
        every, count, rest = b.u(0.09, 0.16), int(b.u(2, 5.99)), b.u(0.25, 0.7)
        seconds, notes = count * every + rest, [horn(i, i * every, every * 0.6, hz * 1.5) for i in range(count)]
    return {"seconds": round(seconds, 3), "loop": True, "channels": 1, "drive": b.u(0.1, 0.5), "high_db": b.u(-4, 3), "room": {"seconds": b.u(0.6, 1.8), "level_db": b.u(-20, -11)}, "layers": notes}


def hit(b: Bench) -> Sound:
    """Any recordings of single hits that the user names."""
    first, second, third = b.pick(""), b.pick(""), b.pick("", longer=0.5)
    if not first:
        return impact(b)
    layers = [b.take("attack", first, 0, length=b.u(0.06, 0.15), speed=b.u(0.85, 1.25), filters=[high(b.u(500, 1500))], fade_out=0.04, align=True),
              b.take("body", second, -1, speed=b.u(0.75, 1.2), drive=b.u(0, 0.3), align=True), b.made("punch", "thump", b.u(-14, -8), 0.3, hz=150, hz_end=60, decay=0.05),
              b.take("tail", third, b.u(-14, -8), at=0.03, speed=b.u(0.7, 1.1), filters=[low(b.u(3000, 8000))], fade_in=0.03, align=True, skip=0.04)]
    return {"seconds": 3, "channels": 1, "low_db": b.u(-2, 2), "high_db": b.u(-2, 2), "layers": layers}


THINGS = {"kitchen": "kitchen", "dryer": "dryer", "twig": "twig", "branch": "twig", "stick": "twig", "undergrowth": "undergrowth", "log": "timber log", "timber": "timber log",
          "woodchips": "woodchips", "rock": "loose rocks", "rocks": "loose rocks", "pebble": "loose rocks", "gong": "gong", "crow": "crow call", "raven": "crow call"}


def foley(b: Bench) -> Sound:
    """An everyday thing, nearly as it was recorded. No blow or weight is added, because the recording already has its own."""
    thing = next((w for w in b.words if w in THINGS), "log")
    if not (name := b.pick(THINGS[thing])):
        return creature(b) if thing in ("crow", "raven") else impact(b)
    bird = thing in ("crow", "raven")
    return {"room": {"seconds": 1.2 if bird else 0.4, "level_db": -20 if bird else -22}, "layers": [
        b.take("recording", name, 0, speed=b.u(0.95, 1.05) if bird else b.u(0.9, 1.1), fade_out=0.02)]}


def own(b: Bench) -> Sound:
    """A recording of the user's for which there is no recipe, nearly as they made it."""
    if not (name := b.pick("")):
        raise DawError("sample_missing", f"The recording of '{b.source}' is no longer in My Samples.", "Put the file back, or make another sound. The finished versions are still there.")
    return {"room": {"seconds": 0.4, "level_db": -22}, "layers": [b.take("recording", name, 0, speed=b.u(0.88, 1.12), fade_out=0.02)]}


def creature(b: Bench) -> Sound:
    """An everyday texture slowed far down, voices bent until they are nobody's, close in front of you.

    This is how film monsters are made. The scrape gives the size and the grit; animals, or a made throat, say that it is alive.
    They stay nearly dry, as the owner asked on 2026-12-24. A cave is there for those who ask for one.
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
    animals = "animal|creature growl|creature scream|roar"
    real = bool(b.pool(animals))
    for layer in layers if real else []:  # real throats lead, and the made ones only add size
        layer["db"] = round(layer["db"] - {"throat": 7, "rasp": 6, "scrape": 3, "under": 2}.get(layer["id"], 0), 2)
    for i, (name, db) in enumerate((("animal", 1), ("beast", -1), ("second", -6))):
        if voice := b.pick(animals, longer=0.4):
            layers.append(b.take(name, voice, db, speed=b.u(0.38, 0.7), at=round(0.05 + 0.12 * i, 3), length=round(length, 3), fade_in=0.05, fade_out=0.3, drive=b.u(0.3, 0.7)))
    return {"seconds": round(length + 0.4, 3), "drive": b.u(0.25, 0.45), "low_db": b.u(1, 4), "layers": layers,
            "room": {"seconds": 0.45, "level_db": -21, "before": 0.01}}


RECIPES: dict[str, tuple[Callable[[Bench], Sound], str]] = {
    "gunshot": (gunshot, "gunshot gun shot pistol rifle shotgun revolver firearm carbine handgun burst smg shoot"), "sword": (sword, "sword blade knife dagger clash clang sheath unsheathe parry"),
    "armor": (armor, "armor armour chainmail plate"),
    "bow": (bow, "bow arrow crossbow longbow archer archery shortbow"),
    "explosion": (explosion, "explosion explode blast grenade bomb detonation"), "laser": (laser, "laser pew blaster zap plasma phaser ray"),
    "footstep": (footstep, "footstep step walk walking run running boot stomp"), "door": (door, "door gate hatch slam"),
    "cloth": (cloth, "cloth clothes clothing fabric cape cloak rustle paper"),
    "voice": (voice, "voice grunt pain yell shout scream breath breathing cough gasp laugh yawn effort"),
    "impact": (impact, "impact hit punch smash crash thud strike bang knock bump collision"), "shatter": (shatter, "shatter glass break breaking window"),
    "rain": (rain, "rain raining rainfall drizzle downpour storm"), "wind": (wind, "wind windy breeze gust blizzard gale"),
    "thunder": (thunder, "thunder lightning thunderclap"), "stream": (stream, "stream river brook creek water waterfall"),
    "sea": (sea, "sea ocean wave surf beach shore"), "drop": (drop, "drop drip droplet splash plop"),
    "fire": (fire, "fire campfire flame burning bonfire torch fireplace"), "engine": (engine, "engine motor car truck vehicle motorcycle motorbike tank bus"),
    "passing": (passing, "passing pass passby flyby drive-by overtaking plane airplane aircraft"), "city": (city, "city traffic street urban downtown"),
    "ship": (ship, "spaceship spacecraft starship ship bridge cockpit reactor machinery"), "whoosh": (whoosh, "whoosh swoosh swing swipe swish woosh dash"),
    "riser": (riser, "riser rise build buildup uplifter swell"), "boom": (boom, "boom braam trailer sub drop-in cinematic"),
    "click": (click, "click button tap tick select hover menu"), "confirm": (confirm, "confirm success accept ok correct notification notify"),
    "error": (error, "error fail failure wrong denied deny cancel invalid buzzer"), "pickup": (pickup, "pickup coin collect powerup reward gem loot"),
    "spell": (spell, "spell magic magical cast teleport enchant heal portal"), "shield": (shield, "shield forcefield hum energy field"),
    "creature": (creature, "creature monster beast roar growl snarl howl dragon demon troll balrog ogre werewolf dinosaur"),
    "woods": (woods, "woods woodland wilderness"), "foley": (foley, " ".join(["foley", *THINGS])),
    "alarm": (alarm, "alarm siren alert warning klaxon"), "hit": (hit, ""), "own": (own, "")}
UNNAMED = {"hit", "own"}  # nobody asks for these by name

# The tone that each kind must reach: the most energy below 120 Hz and the least between 2 and 6 kHz, in dB of the whole.
# Real gunshots recorded close by have about -11 dB in that upper range, and real footsteps about -14. The owner asked for
# more highs in gunshots, as if too loud for the ear, and for less bass in footsteps (2026-12-24).
TONE = {"gunshot": (-6, -8.5), "sword": (-20, -7), "armor": (-9, -10), "bow": (-12, -9), "creature": (-3.5, -17), "explosion": (-3, -15), "laser": (-9, -12), "footstep": (-16, -13), "voice": (-20, -18), "cloth": (-20, -14), "door": (-5, -14),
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
             "loop loops looping loopable looped seamless game video scene ambience ambient falling single one someone something being by from against inside outside down up off".split())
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
              "vault", "bunker", "cell", "charge", "cannon", "draw", "scrape", "rattle", "rustle", "knight", "armored", "female", "male", "woman", "man", "hurt", "dying", "death", "page", "automatic", "machine", "robot", "race", "racing", "block"}
_SAME = {"metallic": "metal", "iron": "metal", "steel": "metal", "wooden": "wood", "woosh": "whoosh"}
_NUMBERS = "two three four five six seven eight nine ten eleven twelve".split()
STEADY = {"rain", "woods", "wind", "stream", "sea", "fire", "engine", "city", "ship", "shield", "alarm"}  # these loop, so one is enough
_WEAK = {"foley", "scream", "grunt", "yell", "rustle", "cape", "cloak", "armor", "armour", "plate", "shot", "impact", "strike", "shoot", "thud", "blast", "break", "breaking", "hit", "storm", "energy", "field", "warning", "burst"}  # another kind in the same phrase wins over these
_KNOWN = set(_KINDS) | set(_TRAITS) | _MATERIALS


# What is needed for a scene when no single sound is named. A word from each side has to be there.
SCENES: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "medieval": ("medieval knight castle viking fantasy", "fight battle combat war duel siege",
                 ("sword swing", "sword clash", "bow shot", "arrow hit", "armor hit", "footsteps on stone")),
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
    echo, bare = repeats.find(text)
    place, bare = find(bare)
    where = "" if not place else " in a " + place.replace("_", " ") if place != "field" else " outside"
    where += f" with {repeats.SAYS[echo]}" if echo else ""
    if scene == "medieval":
        bare = _SHIELDS.sub("armor hit", bare)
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
        same = [f for f in found if f[1]["kind"] == kind and own_words(f[1]) == own_words(asked) and f[1]["traits"] == asked["traits"]]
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
    tags = {t for i in library.values() if i["origin"]["license"] in FREE or i["origin"]["license"] == TERMS for t in i["tags"]}
    text = re.sub(r"\bshields? (?=blocks?\b|bash|hits?\b)", "armor ", text.lower().replace("engine room", "ship"))
    text = re.sub(r"\bdryer doors?(?: slam\w*)?", "dryer", text)
    wanted, text = events.read(text)
    echo, text = repeats.find(text)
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
        if kind and found == "foley":
            continue  # it says where, such as footsteps in a kitchen
        if kind and found and found != kind:
            also.append(found)
        kind = kind or found
    if not kind and (place == "forest" or "forest" in [*unknown, *details]) and not set(unknown) - {"forest"}:  # the place is all that was asked for
        kind, place, unknown = "woods", None, []
    if kind == "city" and place == "street":
        place = None
    details = [d for d in details if _KINDS.get(d, kind) not in also or d in _MATERIALS]
    return {"kind": kind, "also": list(dict.fromkeys(also)), "count": count, "details": list(dict.fromkeys(details)), "traits": traits, "place": place, "echo": echo, "events": wanted, "unknown": unknown,
            "many": bool(kind) and kind not in STEADY and any(_root(w, set(_KINDS)) and w.endswith("s") and w not in _KINDS and _KINDS.get(_root(w, set(_KINDS)) or "") == kind for p in parts for w in p)}


CHARACTER = {"gunshot", "sword", "armor", "bow", "impact", "footstep", "door", "shatter", "hit", "explosion"}  # things that touch, break or hit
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
    if crunch > -1 and not (crunch == 0 and any(x["id"] == "bone" for x in sound["layers"])):  # many tiny breaks right behind the blow, pushed until they bite
        length = b.u(0.07, 0.14) * (1 + 0.5 * max(0, crunch))
        add.append(b.made("crunch", "drops", b.u(-17, -12) + 6 * crunch + 4 * (kind == "gunshot"), length, hz=b.u(1500, 3600), density=b.u(350, 900), decay=b.u(0.0012, 0.003), rough=0.7,
                          at=b.u(0.002, 0.008), envelope=[[0, 0], [round(length, 4), -32]], drive=b.u(0.5, 0.8), filters=[high(700)]))
    if juice > -1 and not (kind in ("footstep", "bow", "cloth") and juice < 1):  # weight between bass and presence, where meat is. Steps and arrows stay light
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
    sound["layers"] = (sound["layers"] + add)[:24 if kind == "layered" else 16]
    if kind in CHARACTER and juice > -1 and b.traits.get("wet", 0) > -1:
        sound.setdefault("room", {"seconds": b.u(0.3, 0.5), "level_db": -20, "before": 0.008})  # nothing is presented bare
    return sound


LOUD = {"gunshot", "explosion", "thunder", "impact", "door"}


def put_in(sound: Sound, place: str, kind: str = "") -> Sound:
    """Move a sound to a real place. What the recipe assumed about its surroundings goes away."""
    about = PLACES[place]
    loud = 3.0 if kind in LOUD else -3.0 if kind == "creature" else 0.0  # a very loud sound is overload for the ear too, so more of its echo is heard. A creature is close
    sound["room"] = {"place": place, "seconds": about["seconds"], "level_db": round(about["level"] + loud, 2)}
    if not sound.get("loop"):
        if "size" in about and kind == "gunshot":  # its recorded tail is of open land
            sound["layers"] = [x for x in sound["layers"] if x["id"] != "tail"]
        sound["channels"] = 2
        if "seconds" in sound:
            sound["seconds"] = round(sound["seconds"] + 0.75 * max(0.0, about["seconds"] - 0.3) + (about["answers"][-1] * 0.8 if "answers" in about else 0), 3)
    return sound


CARRIES = {"gunshot": 500, "explosion": 800, "thunder": 1500, "boom": 800}  # what is loud enough to be heard from far off, and from how many meters


def flavor(sound: Sound, traits: dict[str, int], kind: str = "") -> Sound:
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
        if far > 0 and kind in CARRIES and not loop:  # the air darkens it, and spreads its lows over time
            sound["meters"] = CARRIES[kind] * 1.8 ** (far - 1)
            if "seconds" in sound:
                sound["seconds"] = round(sound["seconds"] + smear_seconds(sound["meters"]), 3)
        else:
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
