"""Designs a sound that nobody wrote a recipe for.

A sound is told as one to six parts. Each part says what happens, what it is made of, how large it is, when it begins and how long it goes on:
a click of metal, then rope that slides for half a second, then a heavy hit on stone. An AI app can tell the parts itself. For a plain sentence they are
read from the words: a golem is stone, waking up is a rumble with cracks. Every part becomes a few layers with a role each, as in layered.py, and
a recording of that material leads where the library has one.

What comes out is new and has not been judged by anybody, so the result always says so.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import Any

from ..errors import DawError
from . import places, repeats
from .basics import Layer, clatter, fall, grains, move, noise, struck, tone
from .layered import AROUND, LAYERED, ONCE, Layered, cracks, drops, mass, pockets, rattle, real, release, rings, role, rub, rush, squelch, stretch, swell

MOST_PARTS, MOST_LAYERS, LONGEST = 6, 22, 20.0
SIZES = {"tiny": -2, "small": -1, "medium": 0, "large": 1, "huge": 2}


@dataclass(frozen=True)
class Stuff:
    """How a material sounds: recordings of it being struck and being moved, its own tones, and where its friction lies."""
    hit: str = ""
    rub: str = ""
    own: tuple[tuple[float, float, float], ...] = ()  # hertz, milliseconds, dB
    grit: float = 1500  # the center of its small breaks
    band: tuple[float, float] = (400, 2400)
    weight: float = 0  # dB of low end more or less than usual
    clang: bool = False  # metal: many uneven tones instead of a few
    broken: str = ""  # recordings of it going to pieces
    by_size: tuple[tuple[str, float], ...] = ()  # small, medium and large things of it being struck: which recordings, and how many seconds they last at least


ALIVE = re.compile(r"\b(?:scream\w*|shout\w*|yell\w*|grunt\w*|groan\w* (?:man|woman|person)|moan\w*|cry(?:ing)?|cries|laugh\w*|voices?|speech|speak\w*|talk\w*|sing(?:s|ing|er)?|songs?|music(?! box)\w*|melod\w*|roar\w*|growl\w*|snarl\w*|howl\w*|bark\w*|meow\w*|neigh\w*|chirp\w*|piano|guitars?|violins?|drums?|flutes?|trumpets?|choirs?|orchestra\w*)\b")  # throats and instruments are never put together from parts
_LIVING = {"voice", "creature", "crowd", "birds", "crows", "insects"}
MADE_ANIMAL = re.compile(r"\b(mechanical|robot(?:ic)?|clockwork|toy|wind-?up|stone|glass|crystal|paper|origami|wooden|metal|ice|rubber) (?:spiders?|cats?|dogs?|horses?|lions?|tigers?|elephants?|rats?|mouse|mice|owls?|pigs?|cows?|whales?|trains?)\b")  # the thing is a machine or a statue, so parts can tell it
FEASIBLE = re.compile(r"balloons?|dice|creak\w*|hinges?|squeak\w*")  # there is no recording of these, but parts can tell them

STUFF: dict[str, Stuff] = {
    "wood": Stuff("wood hit|wood small", "twig stick|twig crunch", ((215, 60, 0), (490, 38, -3), (1130, 20, -7)), 1300, (300, 1700)),
    "metal": Stuff("metal clamour|metal tools", "chainmail|metal tools", ((610, 60, 0), (1430, 40, -2), (3170, 24, -5)), 3200, (900, 5200), -3, True, by_size=(
        ("metal small+metal tools+metal dishes+metal clamour", 0), ("metal hit+brake hammer", 0.25), ("brake hammer+brake susp+metal hit", 0.45))),
    "stone": Stuff("loose rocks|rubble stones", "rubble stones|loose rocks", ((165, 45, 0), (430, 26, -3), (1240, 12, -7)), 1400, (180, 1500), 2),
    "glass": Stuff("kitchen", "", ((1520, 90, 0), (2470, 110, -2), (3890, 70, -5)), 4200, (1800, 7000), -9, broken="break glass"),
    "ice": Stuff("", "", ((920, 50, 0), (2130, 38, -2), (4180, 22, -6)), 3300, (900, 5200), -2, broken="break glass"),
    "crystal": Stuff("", "", ((1240, 190, 0), (1930, 230, -2), (3110, 170, -4), (4790, 110, -7)), 4600, (2000, 8000), -9, broken="break glass"),
    "ceramic": Stuff("kitchen", "", ((880, 60, 0), (1910, 44, -3), (3440, 26, -6)), 2900, (800, 4200), -4),
    "bone": Stuff("twig snap|twig stick", "twig crunch", ((690, 30, 0), (1610, 20, -3), (3300, 11, -7)), 1700, (500, 2600), -3),
    "paper": Stuff("pageturn2 paper|paper crumples", "paper flips|paper crumples", (), 2600, (900, 5200), -10),
    "cloth": Stuff("blanket cloth|cloth heavy", "blanket cloth|cloth heavy", (), 1500, (300, 2600), -6),
    "leather": Stuff("cloth heavy|blanket cloth", "blanket cloth|cloth heavy", ((190, 30, 0), (420, 18, -5)), 900, (250, 1500), -3),
    "rope": Stuff("cloth heavy|wood small", "twig stick|blanket cloth", ((240, 24, 0),), 1000, (350, 1900), -4),
    "plastic": Stuff("wood small|kitchen", "", ((330, 38, 0), (890, 26, -3), (1870, 14, -7)), 2100, (700, 3200), -5),
    "rubber": Stuff("cloth heavy", "", ((150, 70, 0), (310, 40, -5)), 800, (250, 1400)),
    "earth": Stuff("footstep hard|undergrowth crunch", "undergrowth crunch|undergrowth", ((120, 40, 0),), 1100, (150, 1300), 2),
    "sand": Stuff("undergrowth crunch", "undergrowth rustling", (), 3000, (900, 5500), -5),
    "plants": Stuff("twig crunch|undergrowth", "undergrowth rustling|undergrowth", ((520, 16, 0),), 2000, (500, 3600), -6),
    "flesh": Stuff("flesh|body hit", "slime", ((130, 40, 0),), 900, (250, 1400)),
    "slime": Stuff("slime", "slime", (), 900, (250, 1500), -2),
    "water": Stuff("water splash", "water splash", (), 1200, (300, 2600), -4),
    "air": Stuff("", "", (), 2400, (400, 3000), -8),
    "steam": Stuff("", "", (), 4200, (1800, 9000), -12),
    "fire": Stuff("", "", (), 1900, (200, 2600), -4),
    "electricity": Stuff("", "", (), 3400, (1200, 6500), -8),
    "magic": Stuff("", "", ((980, 260, 0), (1570, 300, -2), (2710, 220, -4), (4330, 140, -7)), 3900, (700, 5200), -7),
    "machine": Stuff("metal tools|metal clamour", "ratchet", ((310, 50, 0), (870, 34, -3), (2140, 18, -7)), 2400, (300, 2600), 0, True)}


# ---------------------------------------------------------------- what can happen

def _body(m: Stuff, ms: float, db: float, at: float = 0) -> list[Layer]:
    """The material's own tones when it is struck."""
    if m.clang:
        return rattle("body", m.own[0][0] * 1.3, 6200, ms * 0.7, db, at)
    return [rings([(hz, d * ms / 60, g) for hz, d, g in m.own], db, at)] if m.own else [role("body", noise("pink", (1, ms, 0, 8), db, at, bp=(m.band[0] * m.band[1]) ** 0.5, q=1.2))]


def _hit(m: Stuff, ms: float) -> list[Layer]:
    return [real("hit", m.hit, 0, 0, (0.85, 1.12), {"body": 6, "contact": 3}, align=True, length=max(220, min(ms, 900)), out=120), tick_of(m, -5), *_body(m, min(150, 40 + ms / 6), -1), mass(170, 72, 90, -6 + m.weight, 0, drive=0.4)]


def tick_of(m: Stuff, db: float, at: float = 0) -> Layer:
    return role("contact", noise("white", (0.2, 9, 0, 2), db, at, bp=m.grit, q=0.8, drive=0.25))


def _break(m: Stuff, ms: float) -> list[Layer]:
    return [real("hit", m.broken or m.hit, 0, 0, (0.75, 1.0) if m.broken else (0.65, 0.9), {"body": 5, "crack": 3}, align=True, length=max(320, ms) if m.broken else 320, out=140), real("more", m.rub or m.hit, -6, ms * 0.18, (0.7, 1.05), align=True, loose=True, length=300, out=160), tick_of(m, -3), *_body(m, 90, -2),
            mass(150, 58, 120, -5 + m.weight, 0, drive=0.4), cracks(round(8 + ms / 60), ms * 0.8, m.grit, -3, 4, 9, fade=9), cracks(round(5 + ms / 120), ms, m.grit * 1.7, -13, ms * 0.12, 6, "bits", fade=8)]


def _crack(m: Stuff, ms: float) -> list[Layer]:
    return [real("hit", m.rub or m.hit, -3, 0, (0.7, 1.0), {"crack": 4}, align=True, length=240, out=110), cracks(round(6 + ms / 70), ms * 0.9, m.grit, 0, 0, 8, fade=5, thin=1.0), *_body(m, 45, -5), mass(190, 90, 60, -10 + m.weight, 0)]


def _scrape(m: Stuff, ms: float) -> list[Layer]:
    lo, hi = m.band
    return [real("rub", m.rub, -1, 0, (0.55, 0.8), {"friction": 5}, length=ms, out=min(200, ms / 3), into=min(80, ms / 5)), *([real("rub_two", m.rub, -3, ms * 0.45, (0.55, 0.85), loose=True, length=ms * 0.6, out=min(200, ms / 4), into=min(80, ms / 6))] if ms > 500 else []),
            role("friction", noise("pink", (0, 1, 1, 1), 0, 0, bp=move((0, lo * 1.6), (ms * 0.5, hi * 0.7), (ms, lo * 1.9)), q=1.6, gate=[6, 34], uneven=[55, 16], swell=swell(ms, 0.25, 0.8, 0.8), drive=0.35)), role("under", noise("pink", (0, 1, 1, 1), -7 + m.weight, 0, bp=max(120, lo * 0.8), q=1.4, uneven=[80, 14], swell=swell(ms, 0.25, 0.8, 0.8), drive=0.3)),
            cracks(round(3 + ms / 90), ms, m.grit, -13, 0, 7, "grit", thin=1)]


def _creak(m: Stuff, ms: float) -> list[Layer]:
    lo, hi = m.band
    return [real("rub", m.rub, -3, ms * 0.08, (0.34, 0.5), {"creak": 3}, length=ms * 0.85, out=min(200, ms / 3), into=min(90, ms / 5)), role("creak", noise("pink", (0, 1, 1, 1), 0, 0, bp=move((0, lo * 1.2), (ms * 0.6, (lo * hi) ** 0.5), (ms, lo * 1.5)), q=6, gate=[8, 46], uneven=[80, 18], swell=swell(ms, 0.45, 0.85, 0.8), drive=0.4)),
            role("strain", noise("pink", (0, 1, 1, 1), -9, 0, bp=(lo * hi) ** 0.5 * 1.7, q=3.5, gate=[4, 30], swell=swell(ms, 0.55, 0.9, 0.7)))]


def _rattle(m: Stuff, ms: float) -> list[Layer]:
    n = round(4 + ms / 55)
    source = struck([(hz, min(d, 40), g) for hz, d, g in (m.own or ((m.grit, 9, 0), (m.grit * 2.1, 6, -4)))])
    return [*[real(f"piece_{i + 1}", m.hit or m.rub, -2 - 3 * i, ms * (0.05 + 0.3 * i), (0.95, 1.3), {"pieces": 4} if i == 0 else None, align=True, loose=True, length=180, out=90) for i in range(3)], role("pieces", grains(source, n, ms * 0.92, low=0.72, high=1.45, spread=10, thin=1.0, fade=4)) | {"db": -2, "at": 0},
            role("ticks", grains(noise("white", (0.2, 7, 0, 2), 0, 0, bp=m.grit, q=1), n, ms * 0.92, spread=11, fade=4)) | {"db": -8, "at": 1}]


def _roll(m: Stuff, ms: float) -> list[Layer]:
    turns = max(3, round(ms / 210))
    beat = [[round(ms * 0.94 * (i / turns) ** 0.93, 1), round(-3 * (i % 2) - 4 * abs(i / turns - 0.4), 1), round(0.94 + 0.12 * (i * 7 % 3) / 2, 3)] for i in range(turns)]
    return [real("rub", m.rub or m.hit, -5, 0, (0.5, 0.75), length=ms, out=min(300, ms / 3), into=min(150, ms / 4)), role("low", noise("brown", (0, 1, 1, 1), -1 + m.weight, 0, lp=520, hp=70, uneven=[120, 14], swell=swell(ms, 0.35, 0.75, 0.8), drive=0.4)), role("surface", noise("pink", (0, 1, 1, 1), -4, 0, bp=(m.band[0] * m.band[1]) ** 0.5, q=1.1, uneven=[95, 18], swell=swell(ms, 0.35, 0.75, 0.7))),
            {**mass(150, 80, 70, -6 + m.weight, 0, name="bumps"), "repeat": beat}, {**role("knocks", noise("white", (0.4, 16, 0, 3), -9, 2, bp=m.grit * 0.7, q=1.1)), "repeat": beat}]


def _spin(m: Stuff, ms: float) -> list[Layer]:
    turns = max(3, round(ms / 120))
    each = [[round(ms * 0.93 * (i / turns) ** 0.85, 1), round(-7 * i / turns, 1), round(1.12 - 0.3 * i / turns, 3)] for i in range(turns)]
    return [{**role("turn", noise("pink", (0, 1, 1, 1), 0, 0, bp=move((0, m.band[0] * 1.5), (50, m.band[1] * 0.8), (110, m.band[0] * 1.5)), q=1.7, swell=swell(110, 0.45, 0.7, 0.4))), "repeat": each}, {**role("edge", noise("white", (0.4, 14, 0, 3), -8, 45, bp=m.grit, q=1.6)), "repeat": each}, real("rub", m.rub, -9, 0, (0.8, 1.1), length=ms, out=min(250, ms / 3), into=60)]


def _flap(m: Stuff, ms: float) -> list[Layer]:
    n = max(1, round(ms / 230))
    each = [[round(ms * 0.85 * i / n, 1), -2.0 * (i % 3), round(1 + 0.08 * (i % 2), 3)] for i in range(n)]
    return [*[real(f"rub_{i + 1}", m.rub or "blanket cloth", -1 - 2 * i, ms * 0.85 * i / n, (0.75, 1.05), {"push": 3} if i == 0 else None, align=True, loose=i > 0, length=260, out=130) for i in range(min(3, n))], {**role("push", noise("pink", (0, 1, 1, 1), 0, 0, bp=move((0, 420), (150, 900)), q=0.9, swell=swell(150, 0.28, 0.6, 0.4))), "repeat": each},
            {**role("edge", noise("pink", (0.5, 32, 0, 6), -5, 30, bp=m.grit, q=1, drive=0.25)), "repeat": each}]


def _tear(m: Stuff, ms: float) -> list[Layer]:
    return [real("rub", m.rub or m.hit, -1, 0, (0.55, 0.8), {"tear": 3}, align=True, length=ms, out=min(140, ms / 3), hp=300, drive=0.35), role("tear", grains(noise("white", (0.2, 7, 0, 2), 0, 0, bp=m.grit, q=1.3, drive=0.3), round(16 + ms / 14), ms * 0.9, low=0.55, high=1.8, spread=10)), stretch(ms, m.band[0] * 1.5, m.band[1], -6, 0, 0.6), mass(200, 100, 70, -11 + m.weight, 0)]


def _squeeze(m: Stuff, ms: float) -> list[Layer]:
    wet = m in (STUFF["flesh"], STUFF["slime"], STUFF["water"])
    return [real("rub", m.rub or m.hit, 0, 0, (0.5, 0.75), {"squelch": 4, "strain": 3}, length=ms, out=min(160, ms / 3), into=40), *(squelch(ms, 0, 0, top=0.4) if wet else [rub(ms, *m.band, -2, 0, (32, 16), 0.5, "strain")]), stretch(ms, m.band[0], m.band[1], -5, 0, 0.7), role("mass", tone("triangle", move((0, 150), (ms, 98)), (0, 1, 1, 1), -10 + m.weight, 0, lp=600, drive=0.25, swell=swell(ms, 0.4)))]


def _pour(m: Stuff, ms: float) -> list[Layer]:
    lo, hi = m.band
    return [real("rub", m.rub or m.hit, -4, 0, (0.7, 1.0), {"stream": 2}, length=ms, out=min(300, ms / 3), into=min(120, ms / 5)), role("stream", noise("pink", (0, 1, 1, 1), 0, 0, bp=(lo * hi) ** 0.5, q=0.9, flow=[70, 0.35], uneven=[50, 12], swell=swell(ms, 0.2, 0.8, 0.85))), role("grains", grains(noise("white", (0.2, 6, 0, 2), 0, 0, bp=m.grit, q=1.2), min(90, round(ms / 18)), ms * 0.95, spread=11, thin=1)) | {"db": -5, "at": 0},
            *(pockets(max(4, round(ms / 70)), ms * 0.9, 260, 900, -9, 0)[:1] if m in (STUFF["water"], STUFF["slime"]) else [])]


def _bubble(m: Stuff, ms: float) -> list[Layer]:
    return [real("rub", "slime", -7, 0, (0.42, 0.6), length=ms, out=min(300, ms / 3), into=60), *pockets(min(60, max(5, round(ms / 45))), ms * 0.92, 190, 900, 0, 0, 52), role("under", noise("pink", (0, 1, 1, 1), -9, 0, bp=520, q=1.3, flow=[150, 0.4], uneven=[90, 12], swell=swell(ms, 0.25, 0.85, 0.8)))]


def _hiss(m: Stuff, ms: float) -> list[Layer]:
    lo, hi = max(900, m.band[0]), max(5200, m.band[1])
    return [role("jet", noise("pink", (0, 1, 1, 1), 0, 0, hp=lo, lp=hi, uneven=[26, 9], swell=swell(ms, 0.08, 0.5, 0.55))), role("mouth", noise("pink", (0, 1, 1, 1), -4, 0, bp=move((0, 2600), (ms, 1300)), q=1.8, uneven=[34, 10], swell=swell(ms, 0.1, 0.5, 0.5))), role("puff", noise("pink", (2, 45, 0, 8), -4, 0, bp=700, q=1.1))]


def _whoosh(m: Stuff, ms: float) -> list[Layer]:
    return [real("wind", "whoosh swing", -5, ms * 0.25, (0.8, 1.2), {"air": 2}, length=ms * 0.7, out=min(200, ms / 3), into=30), rush(ms, 420, 1900, 0, 0, 0.55), role("edge", noise("pink", (0, 1, 1, 1), -7, 0, bp=move((0, 1500), (ms * 0.6, 4200), (ms, 1800)), q=1.6, swell=swell(ms, 0.58, 0.8, 0.35))), *([rub(ms, *m.band, -13, 0, (30, 16), 0.55, "trace")] if m is not STUFF["air"] else [])]


def _hum(m: Stuff, ms: float) -> list[Layer]:
    shape = swell(ms, 0.25, 0.8, 0.85)
    return [role("hum", tone("triangle", 98, (0, 1, 1, 1), -8, 0, drive=0.45, lp=900, drift=[420, 0.3], uneven=[140, 6], swell=shape)), role("whir", tone("saw", 196, (0, 1, 1, 1), -4, 0, lp=2100, hp=180, drift=[300, 0.4], uneven=[90, 8], fm=[1.41, 0.5, 0], swell=shape)), role("air", noise("pink", (0, 1, 1, 1), -5, 0, bp=(m.band[0] * m.band[1]) ** 0.5, q=1.1, uneven=[110, 9], swell=shape))]


def _click(m: Stuff, ms: float) -> list[Layer]:
    second = min(70, max(24, ms * 0.35))
    return [real("hit", m.hit, -2, second, (1.1, 1.5), {"body": 5}, align=True, length=110, out=60, hp=350), role("contact", {**noise("white", (0.15, 6, 0, 2), -4, 0, bp=m.grit, q=0.9, drive=0.25), "repeat": [[0, -5, 1.2], [round(second, 1), 0, 1]]}), *_body(m, 28, -2, second), mass(230, 120, 38, -9 + m.weight, second)]


def _ratchet(m: Stuff, ms: float) -> list[Layer]:
    n = max(3, round(ms / 85))
    each = [[round(ms * 0.94 * i / n + 5 * (-1) ** (i * 5 % 3), 1), -3.0 * (i % 2), round(0.94 + 0.05 * (i * 5 % 3), 3)] for i in range(n)]
    each[0][0] = 0
    return [real("teeth_real", "ratchet mid|metal tools", -2, 0, (0.8, 1.05), {"teeth": 4}, length=ms, out=min(120, ms / 3)), {**role("teeth", noise("white", (0.2, 8, 0, 2), 0, 0, bp=2300, q=1.2, drive=0.3)), "repeat": each}, {**rings([(560, 17, 0), (1310, 11, -3), (2870, 7, -6)], -2, 0, "pawl"), "repeat": each}, {**mass(190, 110, 34, -11, 0), "repeat": each}]


def _grind(m: Stuff, ms: float) -> list[Layer]:
    lo, hi = m.band
    return [real("rub", m.rub or m.hit, -2, 0, (0.4, 0.58), {"friction": 3}, length=ms, out=min(260, ms / 3), into=min(100, ms / 5)), real("rub_two", m.hit or m.rub, -7, ms * 0.4, (0.42, 0.6), loose=True, length=ms * 0.55, out=min(260, ms / 4), into=min(100, ms / 6)), role("friction", noise("pink", (0, 1, 1, 1), 0, 0, bp=move((0, lo * 1.3), (ms * 0.6, lo * 2.4), (ms, lo * 1.4)), q=2.2, gate=[12, 52], uneven=[90, 20], swell=swell(ms, 0.2, 0.85, 0.85), drive=0.5)),
            role("low", noise("brown", (0, 1, 1, 1), -2 + m.weight, 0, lp=420, hp=60, uneven=[75, 18], swell=swell(ms, 0.2, 0.85, 0.85), drive=0.5)), cracks(round(4 + ms / 80), ms * 0.95, m.grit, -9, 0, 9, "grit", thin=1)]


def _rumble(m: Stuff, ms: float) -> list[Layer]:
    return [real("rub", m.rub or "timber log", -9, 0, (0.32, 0.45), length=ms, out=min(400, ms / 3), into=min(200, ms / 4), lp=1600), role("low", noise("brown", (0, 1, 1, 1), 0, 0, lp=260, hp=38, uneven=[130, 16], swell=swell(ms, 0.35, 0.75, 0.8), drive=0.55)), role("over", noise("pink", (0, 1, 1, 1), -7, 0, bp=330, q=0.9, uneven=[85, 18], swell=swell(ms, 0.35, 0.75, 0.75), drive=0.4)), cracks(round(3 + ms / 160), ms * 0.9, m.grit * 0.7, -15, 0, 11, "grit", thin=1)]


def _grow(m: Stuff, ms: float) -> list[Layer]:
    lo, hi = m.band
    return [*[real(f"rub_{i + 1}", m.rub or m.hit, -7 + 2 * i, ms * (0.05 + 0.29 * i), (0.5, 0.8), {"crack": 2} if i == 0 else None, loose=True, length=ms * 0.32, out=min(160, ms / 6), into=40) for i in range(3)], cracks(round(12 + ms / 40), ms * 0.95, m.grit, -1, 0, 7, thin=0.7), role("strain", noise("pink", (0, 1, 1, 1), -3, 0, bp=move((0, lo), (ms, (lo * hi) ** 0.5 * 1.4)), q=3.2, gate=[6, 36], uneven=[60, 16], swell=swell(ms, 0.85, 0.94, 0.7), drive=0.35)),
            role("under", noise("pink", (0, 1, 1, 1), -8 + m.weight, 0, bp=move((0, 140), (ms, 330)), q=1.5, uneven=[90, 14], swell=swell(ms, 0.85, 0.94, 0.7)))]


def _shimmer(m: Stuff, ms: float) -> list[Layer]:
    own = STUFF["magic"].own if not m.own or m.clang else m.own
    return [role("sparks", grains(struck([(hz, d * 0.7, g) for hz, d, g in own]), round(8 + ms / 45), ms * 0.8, low=0.61, high=1.83, spread=11, thin=1.1, fade=7)) | {"db": -2, "at": 0}, role("breath", noise("pink", (0, 1, 1, 1), -3, 0, bp=move((0, 900), (ms * 0.6, 3400), (ms, 2200)), q=1.5, uneven=[70, 9], swell=swell(ms, 0.4, 0.7, 0.5))), role("dust", grains(noise("white", (0.2, 5, 0, 2), 0, 0, hp=5000), round(ms / 22), ms * 0.95, spread=12)) | {"db": -13, "at": 0},
            role("under", tone("triangle", move((0, 118), (ms * 0.6, 171), (ms, 150)), (0, 1, 1, 1), -10, 0, lp=700, drift=[60, 1.2], swell=swell(ms, 0.45, 0.7, 0.5)))]


def _buzz(m: Stuff, ms: float) -> list[Layer]:
    return [role("arc", {**noise("white", (0, 1, 1, 1), 0, 0, bp=2700, q=0.9, gate=[4, 26], uneven=[14, 18], swell=swell(ms, 0.12, 0.8, 0.8), drive=0.35), "ring": 71}), role("low", tone("pulse", 98, (0, 1, 1, 1), -7, 0, width=0.3, lp=1700, hp=60, drift=[18, 1.5], gate=[9, 60], swell=swell(ms, 0.12, 0.8, 0.8), drive=0.3)), cracks(round(4 + ms / 45), ms * 0.95, 3600, -5, 0, 5, "sparks", thin=1)]


def _pop(m: Stuff, ms: float) -> list[Layer]:
    return [real("hit", m.hit, -5, 0, (1.0, 1.3), align=True, length=160, out=90), *release(0, 0, 460, min(130, 60 + ms / 8)), tick_of(m, -6), *([drops(4, ms * 0.7, -15, 40)[0]] if m in (STUFF["flesh"], STUFF["slime"], STUFF["water"]) else [cracks(3, ms * 0.4, m.grit, -12, 10, 6, "bits")])]


def _burn(m: Stuff, ms: float) -> list[Layer]:
    return [role("flame", noise("brown", (0, 1, 1, 1), 0, 0, lp=900, hp=80, uneven=[60, 14], swell=swell(ms, 0.15, 0.75, 0.7), drive=0.35)), role("flare", noise("pink", (0, 1, 1, 1), -3, 0, bp=move((0, 2600), (ms * 0.15, 1300), (ms, 900)), q=0.9, uneven=[38, 14], swell=swell(ms, 0.08, 0.5, 0.45))), cracks(round(4 + ms / 60), ms * 0.95, 2100, -6, 0, 7, "sparks", thin=1), real("rub", "twig crunch", -14, ms * 0.2, (0.9, 1.3), loose=True, length=260, out=130)]


def _drip(m: Stuff, ms: float) -> list[Layer]:
    n = max(1, round(ms / 260))
    each = [[round(ms * 0.85 * i / n + 23 * (i * 3 % 4), 1), -2.0 * (i % 3), round(0.9 + 0.13 * (i * 5 % 4), 3)] for i in range(n)]
    return [role("drop", {**tone("sine", move((0, 520), (30, 950), (80, 620)), (1.5, 80, 0, 8), 0, 2), "repeat": each}), role("contact", {**noise("white", (0.2, 9, 0, 2), -6, 0, bp=2400, q=1.1), "repeat": each}), real("hit", "water splash", -14, 0, (1.3, 1.7), length=90, out=50, align=True, hp=500)]


# What happens, how long it takes when nobody says, whether it can go on without an end, and how to say it.
@dataclass(frozen=True)
class Act:
    make: Callable[[Stuff, float], list[Layer]]
    ms: float
    lasting: bool
    about: str


ACTS: dict[str, Act] = {
    "hit": Act(_hit, 300, False, "something strikes, lands or closes"), "break": Act(_break, 700, False, "it goes to pieces"), "crack": Act(_crack, 350, False, "it gets a crack or snaps"), "click": Act(_click, 120, False, "a latch, a switch, a lock"),
    "pop": Act(_pop, 220, False, "a seal or a bubble lets go"), "tear": Act(_tear, 420, False, "it is ripped"), "whoosh": Act(_whoosh, 420, False, "it moves fast through the air"), "flap": Act(_flap, 460, False, "a sheet or a wing that beats or unfolds"),
    "scrape": Act(_scrape, 700, True, "it is dragged or slides along something"), "grind": Act(_grind, 1100, True, "something heavy turns or moves with resistance"), "creak": Act(_creak, 800, True, "it bends under a load, or a hinge"),
    "rattle": Act(_rattle, 600, True, "loose pieces shake"), "roll": Act(_roll, 1200, True, "it rolls"), "spin": Act(_spin, 900, True, "it turns fast"), "ratchet": Act(_ratchet, 800, True, "teeth click past, as in a winch or clockwork"),
    "squeeze": Act(_squeeze, 500, False, "it is pressed or stretched"), "pour": Act(_pour, 1200, True, "grains or liquid flow"), "bubble": Act(_bubble, 1200, True, "air rises through liquid"), "drip": Act(_drip, 700, True, "drops fall"),
    "hiss": Act(_hiss, 700, True, "gas escapes"), "hum": Act(_hum, 1500, True, "a steady motor or field"), "buzz": Act(_buzz, 600, True, "electricity or a fault"), "burn": Act(_burn, 1100, True, "a flame"),
    "rumble": Act(_rumble, 1500, True, "deep shaking"), "grow": Act(_grow, 1300, False, "it spreads or forms, slowly at first"), "shimmer": Act(_shimmer, 1100, True, "light, magic, an apparition")}


# ---------------------------------------------------------------- from parts to layers

def _sized(layer: Layer, size: int) -> Layer:
    """Large things sound lower and hold on for longer."""
    if not size:
        return layer
    by = 0.8**size
    if "real" in layer:
        return {**layer, "speed": tuple(min(2.0, max(0.3, s * by**0.8)) for s in layer["speed"])}
    result = dict(layer)
    for key in ("hz", "bp", "lp", "hp"):
        if key in result:
            result[key] = [[p[0], min(18000, max(30, round(p[1] * by, 2)))] for p in result[key]] if isinstance(result[key], list) else min(18000, max(30, round(result[key] * by, 2)))
    if "partials" in result:
        result["partials"] = [[min(18000, round(hz * by, 2)), round(d / by**0.7, 2), g] for hz, d, g in result["partials"]]
    return result


def _forever(layer: Layer, total: float) -> Layer:
    """A part that goes all the way around a loop: it neither begins nor ends, and small events are spread over the whole."""
    result = {k: v for k, v in layer.items() if k != "swell"}
    if "grains" in result:
        now = result["grains"]
        result["grains"] = {**now, "count": max(2, min(200, round(now["count"] * total / max(1, now["over"])))), "over": round(total, 1), "thin": 1.0, "fade": 0}
        return {**result, "at": 0, "steady": True}
    if "repeat" in result:  # evenly spread, and as loud at the end as at the beginning
        n = len(result["repeat"])
        result["repeat"] = [[round(total * i / n + result["at"], 1), r[1] if abs(r[1]) <= 3 else 0, 1 + 0.04 * (i * 5 % 3 - 1)] for i, r in enumerate(result["repeat"])]
        return {**result, "at": 0}
    for key in ("hz", "bp", "lp", "hp"):
        if isinstance(result.get(key), list):
            result[key] = round(sum(p[1] for p in result[key]) / len(result[key]), 1)
    result.pop("env", None)
    return {**result, "at": 0, "steady": True}


@dataclass(frozen=True)
class Part:
    does: str
    of: str = "wood"
    size: str = "medium"
    at: float = 0.0  # seconds
    seconds: float | None = None
    db: float = 0.0


def told(part: Part) -> str:
    return f"{part.size + ' ' if part.size != 'medium' else ''}{part.of} {part.does}"


def _carried(layer: Layer, ms: float) -> list[Layer]:
    """Most recordings of friction are short, so a long movement is carried by several of them, one after the other."""
    if not layer["id"].startswith("rub") or layer["id"] == "rub_two" or layer.get("length", 0) < 700:
        return [layer]
    n = min(5, round(ms / 420))
    each = ms / n
    return [{**layer, "id": f"{layer['id']}_{i + 1}", "at": layer["at"] + each * i * 0.94, "length": each * 1.35, "out": min(layer.get("out", 150), each / 2), "into": min(layer.get("into", 40), each / 4), "loose": i > 0, "db": layer["db"] - (i % 2),
             "instead": layer["instead"] if i == 0 else {}} for i in range(n)]


# Judged by ear and good, so they keep the recordings they were judged with.
_KEPT = {(("scrape", "metal", "medium"), ("hit", "metal", "medium")), (("rattle", "metal", "tiny"), ("ratchet", "metal", "tiny"), ("click", "metal", "tiny"), ("click", "metal", "tiny"))}


def _struck(part: Part, kept: bool) -> tuple[Stuff, float]:
    """The material, with recordings that suit the size of the thing when it is struck, and how long those last at least."""
    m = STUFF[part.of]
    if not m.by_size or kept or part.does not in ("hit", "break", "rattle"):
        return m, 0
    size = SIZES[part.size]
    query, longer = m.by_size[1 + (size > 0) - (size < 0)]
    return replace(m, hit=query), longer


def _layers(parts: list[Part], total: float | None) -> list[Layer]:
    found: list[Layer] = []
    kept = tuple((p.does, p.of, p.size) for p in parts) in _KEPT
    for n, p in enumerate(parts, 1):
        act, size = ACTS[p.does], SIZES[p.size]
        ms = 1000 * p.seconds if p.seconds else act.ms * 1.18**size
        steady = total is not None and act.lasting and not p.seconds
        whole = max(60, 1000 * total if steady else ms)
        stuff, longer = _struck(p, kept)
        made = [y for x in act.make(stuff, whole) if x.get("real", "-") for y in (_carried(x, whole) if "real" in x else [x])]
        for layer in made:
            layer = _sized(layer, size)
            if longer and layer.get("real") == stuff.hit:
                layer["longer"] = longer
            if steady and "real" not in layer:
                layer = _forever(layer, 1000 * total)
            if "real" in layer:  # rumble below what the thing itself does only takes room away. The recordings of cloth have the most
                layer.setdefault("hp", 170 if "cloth" in layer["real"] else 40 if p.does in ("rumble", "roll", "grind") else 70)
            layer = {**layer, "id": f"p{n}_{layer['id']}", "db": round(layer["db"] + p.db, 2), "at": round(layer["at"] + 1000 * p.at, 2)}
            if "real" in layer:
                layer["instead"] = {f"p{n}_{k}": v for k, v in layer["instead"].items()}
            found.append(layer)
    if len(found) > MOST_LAYERS:  # the softest ones go, but each part keeps its first two
        first = {id(x) for n in range(1, len(parts) + 1) for x in [y for y in found if y["id"].startswith(f"p{n}_")][:2]}
        spare = sorted((x for x in found if id(x) not in first), key=lambda x: x["db"])[: len(found) - MOST_LAYERS]
        gone = {id(x) for x in spare}
        found = [x for x in found if id(x) not in gone]
    return found


def _whole(parts: list[Part]) -> float:
    return max(p.at + (p.seconds or ACTS[p.does].ms * 1.18 ** SIZES[p.size] / 1000) for p in parts)


@lru_cache(maxsize=64)
def _designed(name: str, parts: tuple[Part, ...], loop: bool, seconds: float | None) -> Layered:
    total = (seconds or max(3.0, min(12.0, _whole(list(parts))))) if loop else None
    low = any(p.does in ("rumble", "roll", "grind", "hum") for p in parts) or any(SIZES[p.size] > 0 for p in parts)
    dull = all(p.does in ("rumble", "hum", "bubble", "drip", "creak") for p in parts)
    return Layered(name, " then ".join(told(p) for p in sorted(parts, key=lambda p: p.at)), re.compile(r"(?!)"), _layers(list(parts), total), total, 1 if loop else 4, False, AROUND if loop else ONCE, (-5 if low else -9, -30 if dull else -18), LONGEST)


def thing(name: str, design: dict[str, Any]) -> Layered:
    """The sound of a family that was designed. The design is kept in the project, so it can be changed and made again."""
    return replace(_designed(name, tuple(Part(**p) for p in design["parts"]), bool(design.get("loop")), design.get("seconds")), design=design)


def of(family: dict[str, Any]) -> Layered:
    """The thing that a layered family is made as: one of the known ones, or its own design."""
    name = family["words"].partition(",")[0]
    return thing(name, family["design"]) if "design" in family else LAYERED[name]


def design(parts: list[Part], loop: bool = False, seconds: float | None = None) -> dict[str, Any]:
    """The design as a project keeps it."""
    return {"parts": [{k: v for k, v in (("does", p.does), ("of", p.of), ("size", p.size), ("at", round(p.at, 3)), ("seconds", p.seconds and round(p.seconds, 3)), ("db", round(p.db, 1))) if v is not None} for p in parts], **({"loop": True} if loop else {}), **({"seconds": seconds} if loop and seconds else {})}


# ---------------------------------------------------------------- from words to parts

# What things are made of, by the words for the material or for the thing.
MADE_OF: dict[str, str] = {
    "wood": r"wood(?:en)?|timber|planks?|logs?|bamboo|barrels?|crates?|chests?|cupboards?|drawers?|chairs?|tables?|ladders?|windmills?|watermills?|carts?|wagons?|drawbridges?|catapults?|oars?|totems?|puppets?|broom\w*|boomerangs?|looms?|yo-?yos?|bookshel\w*|shel(?:f|ves)|barnacles?|rafts?|canoes?|masts?|bridges?|staffs?|pendulums?",
    "metal": r"metal\w*|iron|steel|brass|copper|bronze|tin|rust(?:y|ed)|chains?|anchors?|spikes?|cages?|hooks?|levers?|bolts?|nails?|gears?|cogs?|padlocks?|manacles?|shackles?|portcullis|gates?|grates?|traps?|springs?|scissors|shears|needles?|crowns?|goblets?|tools?|ice ?skates?|skates?|rails?|typewriters?|lanterns?|coins?|pipes?|bells?|hinges?|cans?|zippers?|magnet\w*|robots?|mechs?|turrets?|nanobots?|swords?|keys?|anvils?|harpoons?|buckets?|armou?r|cannons?|shovels?|axes?|knives|knife|blades?|safes?|vaults?|coils?|barbed wire|cutlery|spoons?|forks?|submarines?|hulls?",
    "stone": r"ston(?:e|es|y)|rocks?|boulders?|golems?|gargoyles?|statues?|tombs?|tombstones?|gravestones?|sarcophag\w*|pillars?|altars?|obelisks?|marble|granite|bricks?|slabs?|ruins?|temples?|pyramids?|pressure plates?|millstones?|whetstones?|catacombs?",
    "glass": r"glass\w*|lens(?:es)?|mirrors?|windows?|beakers?|test tubes?|jars?|bottles?|vials?|flasks?|bulbs?|chandeliers?|lamps?|marbles?", "ice": r"ic(?:e|y)|icicles?|frost\w*|frozen|freez\w*|glaciers?",
    "crystal": r"crystals?|crystalline|gems?|gemstones?|jewels?|diamonds?|rub(?:y|ies)|emeralds?|runes?|orbs?", "ceramic": r"ceramic|porcelain|clay|potter(?:y|s)|pots?|vases?|urns?|tiles?|cups?|plates?|mugs?",
    "bone": r"skeletons?|antlers?|horns?|t(?:oo|ee)th|tusks?|fangs?|shells?|carapaces?|bones?", "paper": r"papers?|scrolls?|books?|pages?|maps?|letters?|envelopes?|cards?|parchment|newspapers?|origami|wrapping paper|tickets?|money|banknotes?|cardboard",
    "cloth": r"cloth\w*|fabric|silk|sails?|flags?|banners?|curtains?|umbrellas?|parachutes?|kites?|tents?|capes?|cloaks?|sheets?|blankets?|towels?|pillows?|mattress\w*|dress\w*|clothes|carpets?|ribbons?|gliders?", "leather": r"leather|saddles?|whips?|belts?|boots?|gloves?|straps?|bellows",
    "rope": r"ropes?|cords?|strings?|nets?|cables?|pulleys?|vines?|webs?|cobwebs?|threads?|fishing (?:lines?|reels?|rods?)|knots?|lasso\w*|bungee", "plastic": r"plastic|toys?|lego|vinyl|syringes?|cartridges?|consoles?|pens?|lids?|wax|dice|dominoes|keyboards?|buttons?|bags?",
    "rubber": r"rubber\w*|tires?|tyres?|elastic|slinky|trampolines?|hoses?|balloons?|balls?", "earth": r"earth|soil|dirt|graves?|ground|roots?|mole\w*|burrow\w*|worms?|clay soil|quicksand|avalanches?|landslides?", "sand": r"sand\w*|dust\w*|hourglass(?:es)?|desert|gravel|salt|sugar|grain|powder|ash(?:es)?|spores?|snow\w*",
    "plants": r"plants?|lea(?:f|ves)|flowers?|petals?|grass|bush(?:es)?|trees?|branch(?:es)?|mushrooms?|fung(?:us|i)|ivy|thorns?|hay|straw|scarecrows?|nests?|seeds?|acorns?|treants?|ents?|moss", "flesh": r"flesh|meat|tentacles?|muscles?|organs?|skin|eye ?balls?|tongues?|brains?|worms?|leech\w*|parasites?|jellyfish|octopus\w*|hearts?|hands?|cocoons?|snails?",
    "slime": r"slim\w*|goo\w*|ooz\w*|mucus|jelly|gel|glue|honey|tar|swamps?|bogs?|snot|lava|magma", "water": r"water\w*|liquids?|potions?|puddles?|fountains?|waves?|rivers?|wells?|aquariums?|fish(?:es)?|cauldrons?|soup|brew\w*|inks?|wine|milk", "air": r"air\w*|breezes?|ghosts?|spirits?|wraiths?|phantoms?|specters?|spectres?|shadows?|smoke|clouds?|vacuums?|gusts?",
    "steam": r"steam\w*|gas(?:es)?|vapou?r\w*|valves?|pressure|pistons?|hydraulics?|pneumatic\w*|airlocks?|geysers?", "fire": r"fir(?:e|es|y)|flam(?:e|es|ing)|match(?:es)?|candles?|torch(?:es)?|embers?|fuses?|lighters?|coals?|furnaces?|phoenix",
    "electricity": r"electri\w*|holograms?|holographic|lightning|sparks?|tesla|circuits?|neon|screens?|computers?|terminals?|glitch\w*|static|plasma|energy|batter(?:y|ies)|wires?|cyber\w*|digital|force ?fields?|emp",
    "magic": r"magic\w*|portals?|spells?|enchant\w*|time|souls?|stars?|dreams?|aura\w*|curses?|fair(?:y|ies)|pixies?|wands?|dimension\w*|astral|cosmic|void|gravity|teleport\w*|rift\w*|celestial|holy|arcane|mana|black holes?|moon\w*|sun\w*",
    "machine": r"machin\w*|mechanis\w*|mechanical|clocks?|clockwork|wind-?up|contraptions?|engines?|motors?|elevators?|conveyors?|cranes?|winch\w*|windlass|printers?|vending|gadgets?|devices?|drills?|treadmills?|looms?|music box"}

# What happens, by verbs. Each is a small course of events: act, when it begins, and how long it lasts, both in parts of the whole, and its level. The first number is the length in seconds.
_Step = tuple[str, float, float, float]
HAPPENS: list[tuple[str, float, list[_Step]]] = [
    (r"wak(?:es?|ing)(?: up)?|awak\w*|com(?:es?|ing) (?:alive|to life)|ris(?:es?|ing)|aris\w*|animat\w*|stand(?:s|ing)? up", 2.2, [("rumble", 0, 1, -4), ("crack", 0.12, 0.3, -2), ("grind", 0.3, 0.55, 0), ("hit", 0.86, 0.14, -2)]),
    (r"grow\w*|sprout\w*|spread\w*|form(?:s|ing)|crystalli[sz]\w*|bloom\w*|blossom\w*|solidif\w*|freez\w*|mutat\w*|transform\w*|morph\w*|evolv\w*", 1.6, [("grow", 0, 1, 0)]),
    (r"assembl\w*|construct\w*|buil(?:d|ds|t|ding)|repair\w*|reconstruct\w*|snap(?:s|ping)? together", 1.7, [("rattle", 0, 0.7, -3), ("ratchet", 0.15, 0.6, -4), ("click", 0.55, 0.1, -1), ("click", 0.88, 0.12, 1)]),
    (r"lock(?:s|ed|ing)?(?: on| in| into place)?|unlock\w*|latch\w*|attach\w*|clamp\w*|dock\w*|socket\w*|insert\w*|slot\w*|click\w*|snap(?:s|ping)? (?:in|on|shut)|trigger\w*|activat\w*|switch\w*|toggl\w*|cock(?:s|ed|ing)", 0.35, [("scrape", 0, 0.45, -8), ("click", 0.35, 0.4, 0)]),
    (r"lower\w*|rais(?:es?|ed|ing)|lift\w*|hoist\w*|crank\w*|winch\w*|wind(?:s|ing) up", 2.4, [("creak", 0, 0.85, -2), ("ratchet", 0, 0.85, -3), ("hit", 0.88, 0.12, 0)]),
    (r"open(?:s|ed|ing)?|unfold\w*|unroll\w*|unfurl\w*|deploy\w*|extend\w*|unwrap\w*", 0.9, [("click", 0, 0.12, -6), ("@open", 0.08, 0.8, 0)]),
    (r"clos(?:e|es|ed|ing)|shut\w*|slam\w*|fold\w*|roll(?:s|ing)? up|retract\w*", 0.7, [("@open", 0, 0.7, -4), ("hit", 0.68, 0.32, 0)]),
    (r"emerg\w*|com(?:es?|ing) (?:out|up)|appear\w*|shoot(?:s|ing)? (?:up|out)|spring(?:s|ing)? (?:up|out)|pop(?:s|ping)? (?:up|out)|eject\w*|spawn\w*|surfac\w*", 0.9, [("@appear", 0, 0.75, 0), ("hit", 0.5, 0.4, -2)]),
    (r"disappear\w*|vanish\w*|dissolv\w*|fad(?:es?|ing)|evaporat\w*|disintegrat\w*|crumbl\w*|decay\w*|wither\w*|leav(?:es|ing) (?:a|the|his|her|its)", 1.3, [("@fade", 0, 1, 0), ("@dust", 0.15, 0.85, -5)]),
    (r"slow(?:s|ed|ing)?(?: down)?|revers(?:es?|ed|ing)|rewind\w*|warp\w*|distort\w*|stop(?:s|ping)|frozen in", 1.6, [("shimmer", 0, 1, -3), ("rumble", 0.1, 0.9, -3), ("whoosh", 0, 0.9, -2)]),
    (r"flicker\w*|glitch\w*|malfunction\w*|short(?:s|ing)? out|crackl\w*|spark\w*|zap\w*|buzz\w*|stutter\w*", 0.9, [("buzz", 0, 1, 0), ("click", 0.1, 0.12, -7)]),
    (r"glow\w*|shimmer\w*|sparkl\w*|shin(?:es?|ing)|twinkl\w*|glimmer\w*|radiat\w*|enchant\w*|charg(?:es?|ing)(?: up)?", 1.3, [("shimmer", 0, 1, 0), ("hum", 0, 1, -9)]),
    (r"releas\w*|leak\w*|vent(?:s|ing)|escap\w*|spray\w*|hiss\w*|deflat\w*|exhal\w*|puff\w*|blow(?:s|n|ing)? out|extinguish\w*|spew\w*", 0.9, [("pop", 0, 0.2, -5), ("hiss", 0.03, 0.95, 0)]),
    (r"light(?:s|ing)?|lit|ignit\w*|strik(?:es?|ing) a match|flar(?:es?|ing)|kindl\w*", 1.1, [("scrape", 0, 0.22, -3), ("burn", 0.14, 0.86, 0)]), (r"burn\w*|smolder\w*|smoulder\w*|sizzl\w*|scorch\w*|melt\w*", 1.5, [("burn", 0, 1, 0), ("hiss", 0, 1, -8)]),
    (r"wrap\w*|coil(?:s|ed|ing) (?:around|up)|strangl\w*|wrung|constrict\w*|grab\w*|grip\w*|grasp\w*|squeez\w*|squash\w*|press\w*|knead\w*|stretch\w*|tighten\w*|twist\w*|wring\w*", 0.8, [("squeeze", 0, 0.9, 0), ("creak", 0.25, 0.7, -5)]),
    (r"tear\w*|torn|rip\w*|shred\w*|unzip\w*|peel\w*", 0.6, [("tear", 0, 1, 0)]), (r"pull(?:s|ed|ing)?|yank\w*|extract\w*|uproot\w*|pluck\w*|tug\w*", 0.7, [("creak", 0, 0.6, -2), ("pop", 0.6, 0.35, 0)]),
    (r"drag\w*|slid\w*|scrap\w*|push\w*|shov\w*|skat\w*|scratch\w*|carv\w*|saw(?:s|n|ing)|fil(?:es|ing)|sand(?:s|ing) down|sharpen\w*|skid\w*|shuffl\w*|crawl\w*|slither\w*|wip(?:es?|ing)|sweep\w*|brush\w*|writ(?:es?|ing)|draw(?:s|ing)", 1.0, [("scrape", 0, 1, 0)]),
    (r"grind\w*|churn\w*|mill(?:s|ing)|crush\w*|bor(?:es|ing)|drill\w*|dig\w*|burrow\w*|tunnel\w*", 1.6, [("grind", 0, 1, 0), ("rumble", 0, 1, -6)]),
    (r"turn\w*|rotat\w*|revolv\w*|swivel\w*|steer\w*|crank\w*|operat\w*", 1.8, [("creak", 0, 0.95, -1), ("roll", 0, 1, -5)]), (r"spin\w*|whirl\w*|twirl\w*|whir\w*|reel\w*", 1.2, [("spin", 0, 1, 0)]),
    (r"roll\w*|tumbl\w*|wheel\w*", 1.8, [("roll", 0, 1, 0)]), (r"bounc\w*|hop(?:s|ping)|spring\w*", 0.8, [("hit", 0, 0.25, 0), ("hit", 0.42, 0.2, -5), ("hit", 0.7, 0.15, -10)]),
    (r"rattl\w*|shak\w*|jingl\w*|jangl\w*|clink\w*|clatter\w*|vibrat\w*|trembl\w*|shiver\w*|chatter\w*|dangl\w*|swing\w*|sway\w*", 0.9, [("rattle", 0, 1, 0)]), (r"flap\w*|flutter\w*|billow\w*|wav(?:es|ing)|flip\w*|turn(?:s|ing)? (?:a |the )?pages?|unveil\w*", 0.7, [("flap", 0, 1, 0)]),
    (r"tick(?:s|ing)?|tock\w*|wound|winding|ratchet\w*|clockwork|count(?:s|ing) down|typ(?:es?|ing)|typewriters?", 1.2, [("ratchet", 0, 1, 0)]), (r"pour\w*|flow\w*|spill\w*|trickl\w*|sift\w*|scatter\w*|sprinkl\w*|settl\w*|drain\w*|gush\w*", 1.4, [("pour", 0, 1, 0)]),
    (r"bubbl(?:es|ing|ed)|cauldrons?|boil\w*|brew\w*|simmer\w*|stir\w*|ferment\w*|gurgl\w*", 1.6, [("bubble", 0, 1, 0)]), (r"drip\w*|leak\w* drops", 1.0, [("drip", 0, 1, 0)]), (r"splash\w*|dunk\w*|div(?:es?|ing)", 0.9, [("hit", 0, 0.4, 0), ("pour", 0.05, 0.9, -4)]),
    (r"hum\w*|run(?:s|ning)|idl\w*|puls\w*|throb\w*|power\w* (?:up|on)|start(?:s|ing)? up|boot\w* up", 1.8, [("click", 0, 0.08, -6), ("hum", 0.02, 0.98, 0)]), (r"power\w* (?:down|off)|shut\w* down|di(?:es|ed|ying)", 1.6, [("hum", 0, 0.8, 0), ("click", 0.8, 0.12, -4)]),
    (r"whips?|whipp\w*|lash\w*", 0.5, [("whoosh", 0, 0.75, -3), ("crack", 0.62, 0.38, 0)]), (r"fl(?:y|ies|ying|ew)|pass\w*|swoosh\w*|whoosh\w*|swish\w*|zoom\w*|launch\w*|thrown?|throw\w*|toss\w*|hurl\w*|leap\w*|jump\w*|dash\w*|glid\w*|soar\w*|haunt\w*", 0.7, [("whoosh", 0, 1, 0)]), (r"hover\w*|float\w*|levitat\w*", 2.0, [("hum", 0, 1, -2), ("shimmer", 0, 1, -7)]),
    (r"rumbl\w*|quak\w*|collaps\w*|erupt\w*|cav(?:es|ing) in|shift\w*", 2.0, [("rumble", 0, 1, 0), ("break", 0.15, 0.6, -2), ("pour", 0.35, 0.65, -8)]), (r"creak\w*|squeak\w*|groan\w*|bend\w*|strain\w*", 1.1, [("creak", 0, 1, 0)]),
    (r"break\w*|broken|smash\w*|shatter\w*|burst\w*|explod\w*|destroy\w*|split\w*", 0.8, [("break", 0, 1, 0)]), (r"crack\w*|snap\w*|chip\w*|splinter\w*", 0.45, [("crack", 0, 1, 0)]), (r"pop\w*|uncork\w*", 0.3, [("pop", 0, 1, 0)]),
    (r"fall\w*|fell|drop\w*|crash\w*|collid\w*|toppl\w*", 1.0, [("hit", 0, 0.4, 0), ("@land", 0.05, 0.95, -3)]),
    (r"hit\w*|strik\w*|knock\w*|bang\w*|thud\w*|thump\w*|land\w*|slap\w*|tap(?:s|ped|ping)?|bump\w*|pound\w*|stamp\w*|hammer\w*|forg\w*|plac\w*|stack\w*|impact\w*|stab\w*|pierc\w*", 0.4, [("hit", 0, 1, 0)])]
# What a thing does when only the thing is named.
USUAL = {"wood": "creaks", "metal": "rattles", "stone": "grinds", "glass": "clinks", "ice": "cracks", "crystal": "shimmers", "ceramic": "clinks", "bone": "rattles", "paper": "flips", "cloth": "flaps", "leather": "creaks", "rope": "creaks", "plastic": "clicks", "rubber": "stretches",
         "earth": "crumbles", "sand": "pours", "plants": "shakes", "flesh": "squeezes", "slime": "squeezes", "water": "splashes", "air": "passes", "steam": "hisses", "fire": "burns", "electricity": "buzzes", "magic": "shimmers", "machine": "ticks"}
_SOFT, _LOOSE = {"cloth", "paper", "leather", "rope", "plants"}, {"air", "steam", "fire", "electricity", "magic"}
_BIG = [(re.compile(rf"\b(?:{p})\b"), s) for p, s in ((r"tiny|minuscule|micro\w*|nano\w*|miniature|insects?", "tiny"), (r"small|little|light|delicate|thin", "small"), (r"huge|giant|gigantic|enormous|colossal|massive|titan\w*|drawbridges?|golems?|windmills?", "huge"), (r"large|big|heavy|great|boulders?|gates?", "large"))]
_MADE = [(name, re.compile(rf"\b(?:{p})\b")) for name, p in MADE_OF.items()]
_DOES = [(re.compile(rf"\b(?:{p})\b"), seconds, steps) for p, seconds, steps in HAPPENS]
_LOOPS = re.compile(r"\b(?:loops?|looping|looped|ambience|ambient|background|constant(?:ly)?|continuous(?:ly)?|steady|endless(?:ly)?|idle)\b")
_FAINT = {"flying", "driving", "passing", "creaks", "creaking", "creak", "pulled", "pulling", "pull", "pulls", "dropped", "drop", "start", "run", "running", "draw", "drawing", "light", "sway", "files", "file"}  # too vague to give up a tested recipe for
_LONG = [(re.compile(rf"\b(?:{p})\b"), by) for p, by in ((r"very long|very slow(?:ly)?", 2.2), (r"long|slow(?:ly)?|gradual(?:ly)?", 1.6), (r"very (?:short|quick(?:ly)?|fast)", 0.45), (r"short|quick(?:ly)?|fast|sudden(?:ly)?|rapid(?:ly)?", 0.65))]
_ASK = re.compile(r"\b(?:invent|design|create|make up|come up with)\b(?: me)?(?: an?| some)?(?: new| original)?(?: sounds?| effects?| sfx)?(?: for| of)?:?|\b(?:sounds?|effects?|sfx) (?:of|for)\b|\b(?:an?|the|of|its?|his|her|their|being|on|in|into|with|to|from|through|along|around|and|then|sounds?|effects?|sfx|against|over|up|down|out|off|is|are|one|very|walls?|floors?|ceilings?)\b")


_AWAY = re.compile(r"\b(?:on|onto|in|into|through|against|around|across|along|over|under|out of|from|inside|with|by)\b")


def wanted(text: str) -> bool:
    """Whether the user asks in so many words for something that is newly designed."""
    return re.search(r"\b(?:invent|(?:design|create|make)(?: me)? an? (?:new|original|unique)) (?:sounds?|effects?|sfx)?", text.lower()) is not None or re.match(r"\s*(?:invent|design)\b", text.lower()) is not None


def _step(does: str, of: str) -> str:
    """What opening, appearing and fading are depends on what does it."""
    if does == "@open":
        return "flap" if of in _SOFT else "shimmer" if of in ("magic", "crystal") else "buzz" if of == "electricity" else "squeeze" if of in ("flesh", "slime") else "hiss" if of == "steam" else "grind" if of == "stone" else "creak" if of == "wood" else "scrape"
    if does == "@land":
        return "break" if of in ("glass", "crystal", "ice", "ceramic", "earth", "stone") else "pour" if of in ("sand", "water", "plants") else "flap" if of in _SOFT else "squeeze" if of in ("flesh", "slime") else "hiss" if of in _LOOSE else "rattle"
    if does == "@appear":
        return "shimmer" if of in _LOOSE else "grow" if of in ("plants", "flesh", "slime", "ice", "crystal") else "scrape"
    if does in ("@fade", "@dust"):
        return ("shimmer" if of in _LOOSE | {"crystal"} else "crack") if does == "@fade" else ("hiss" if of in _LOOSE else "pour")
    return does


def read(text: str) -> tuple[list[Part], bool, list[str]] | None:
    """The parts of a sentence, whether it goes on without an end, and the words that it did not use. Nothing when neither a material nor an event is in it."""
    text = " ".join(text.lower().replace("\u2019", "'").split())
    made = sorted((m.start(), name, m[0]) for name, pattern in _MADE for m in pattern.finditer(text))
    does = [(m, seconds, steps) for pattern, seconds, steps in _DOES for m in pattern.finditer(text)]
    said = {m[0] for m, _, _ in does}
    made = [x for x in made if x[2] not in said or len(made) == 1]  # "sparks" may be a thing or an event
    if not made and not does:
        return None
    away = _AWAY.search(text)  # what stands behind "on" or "through" is what the thing meets, unless nothing else is named
    ahead = [x for x in made if not away or x[0] < away.start()]
    if away and ahead:
        made = ahead + [x for x in made if x not in ahead]
    names = list(dict.fromkeys(name for _, name, _ in made))
    near = {name for _, name, _ in ahead} or set(names)
    plain = [n for n in names if n in near and re.search(rf"\b(?:{n}(?:en|y)?|{'metallic|rusty|iron|steel|' if n == 'metal' else ''}{n})\b", text)]  # a material that is called by its name wins over what a thing is usually made of
    first = plain[0] if plain else names[0] if names else "air" if does and does[0][2][0][0] in ("whoosh", "hiss") else "stone" if does and does[0][2][0][0] in ("rumble", "grind") else "wood"
    second = next((n for n in names if n != first), first)
    if not does:
        does = [(m, s, st) for pattern, s, st in _DOES for m in pattern.finditer(USUAL[first])][:1]
    does.sort(key=lambda d: (d[0].start(), -len(d[0][0])))
    events, end = [], -1
    for m, seconds, steps in does:
        if m.start() >= end or m.string != text:
            events.append((seconds, steps))
            end = m.end()
    events = events[:3]
    size = next((s for pattern, s in _BIG if pattern.search(text)), "medium")
    slow = next((by for pattern, by in _LONG if pattern.search(text)), 1.0) * 1.15 ** SIZES[size]
    loop = _LOOPS.search(text) is not None
    parts, at = [], 0.0
    for seconds, steps in events:
        whole = min(8.0, seconds * slow)
        steps = steps if not parts or len(events) < 3 else steps[-1:]
        for i, (does_, begin, share, db) in enumerate(steps):
            of = second if does_ == "hit" and i == len(steps) - 1 and len(steps) > 1 else first
            act = _step(does_, of)
            goes_on = loop and ACTS[act].lasting
            parts.append(Part(act, of, size, 0.0 if goes_on else round(at + begin * whole, 3), None if goes_on else round(max(0.06, share * whole), 3), db))
        at += whole * 0.85
    if loop:
        parts = [p for p in parts if p.seconds is None] or [Part("hum", first, size)]
    left = text
    for pattern in (*(d[0] for d in _DOES), _ASK, _LOOPS, *(p for _, p in _MADE), *(p for p, _ in _BIG), *(p for p, _ in _LONG)):
        left = pattern.sub(" ", left)
    return parts[:MOST_PARTS], loop, re.findall(r"\d+|[a-z][a-z'-]+", left)


_ONLY_HOW = re.compile(rf"(?:{'|'.join(STUFF)}|wooden|metal\w*|iron|steel|brass|copper|bronze|rust(?:y|ed)|stony|stones?|marble|granite|glassy|icy|frozen|frosty|crystalline|bony|earthy|sandy|dust(?:y)?|watery|airy|fiery|electric\w*|digital|magical|holy|arcane|cosmic|energy|mechanical|slimy|gooey|leathery|pressure|static|cyber\w*)")
_HOLLOW = re.compile(r"\b(?:it|its|he|she|they|them|this|that|which|then|finally|slowly|quickly|loudly|softly|a|an|the|and|is|are|down|up|out|off|open|shut|again|away|apart|over|around|to|the ground|ground|floor|pieces|into|onto|on|in)\b")


def names_a_thing(text: str) -> bool:
    """Whether a thing is named, and not only what something is made of or what it does."""
    return any(not _ONLY_HOW.fullmatch(m[0]) and not any(p.fullmatch(m[0]) for p, _, _ in _DOES) for _, pattern in _MADE for m in pattern.finditer(text.lower()))


def goes_on(text: str) -> bool:
    """Whether words only tell what happens next to a thing that was named before: "and then collapses"."""
    left = text.lower()
    if not any(p.search(left) for p, _, _ in _DOES):
        return False
    for p, _, _ in _DOES:
        left = p.sub(" ", left)
    return not _HOLLOW.sub(" ", left).strip(" ,.")


def happens(words: list[str]) -> bool:
    """Whether one of these words says what happens. A recipe that has to leave such a word out would make another sound than the one that was asked for."""
    rest = " ".join(w for w in words if w not in _FAINT)
    return any(pattern.search(rest) for pattern, _, _ in _DOES)


def instead(kind: str, text: str, left: list[str]) -> bool:
    """Whether a new design comes closer than a tested recipe that had to leave these words out."""
    if kind in _LIVING:
        return False
    thing_left = any(pattern.search(" ".join(left)) for _, pattern in _MADE)
    if kind in ("basic", "impact", "shatter", "ship", "drop") and thing_left:  # those are plain sounds that say nothing about the thing
        return True
    if kind == "passing" and re.search(r"\b(?:ghosts?|spirits?|wraiths?|phantoms?|spect(?:er|re)s?|shadows?|souls?|paper)\b", text.lower()):  # not a car
        return True
    if kind == "ship" and re.search(r"\b(?:wood\w*|rope|stone|suspension|creak\w*) bridges?\b|\bbridges? (?:creak|sway|swing|collaps|snap)\w*", text.lower()):  # not the bridge of a ship
        return True
    if kind == "drop" and re.search(r"\b(?:coins?|nails?|keys?|tools?|books?|boxe?s?|logs?|rocks?|stones?|bricks?|pebbles?|swords?|weapons?|plates?|cups?)\b", text.lower()):  # not a drop of water
        return True
    if kind == "wind" and re.search(r"\b(?:winding|wind-?up|wound)\b", text.lower()):  # a spring, not the weather
        return True
    if kind == "door":  # that is what a door does
        left = [w for w in left if not re.fullmatch(r"open\w*|clos\w*|shut\w*|slam\w*", w)]
    return happens(left)


def asked(text: str, seconds: float | None = None) -> tuple[Layered, str] | None:
    """A new sound for these words, with the words that say more about it, or nothing when they do not say enough to go by."""
    echo, bare = repeats.find(" ".join(text.lower().split()))
    place, bare = places.find(f" {bare} ")
    if not (found := read(bare)):
        return None
    parts, loop, left = found
    if seconds and not loop:
        by = seconds / _whole(parts)
        parts = [replace(p, at=p.at * by, seconds=(p.seconds or ACTS[p.does].ms / 1000) * by) for p in parts]
    where = [] if not place else ["outside"] if place == "field" else [f"in a {place.replace('_', ' ')}"]
    more = " ".join([*left, *where, *([f"with {repeats.SAYS[echo]}"] if echo else [])])
    return thing(title(bare), design(parts, loop, seconds)), more


def title(text: str) -> str:
    """A short name from the words that matter: "a giant stone golem waking up" is stone_golem_waking."""
    text = re.sub(r"\b\d+\b", " ", text.lower())
    for pattern in (_ASK, _LOOPS, re.compile(r"\b(?:distant|far|close|nearby|loud|quiet)\b"), *(p for p, _ in _LONG)):
        text = pattern.sub(" ", text)
    words = [w for w in re.findall(r"[a-z][a-z0-9]*", text) if len(w) > 1]
    name = "_".join(words[:4]) or "new_sound"
    return name[:40].strip("_")


_CHANGES = [(re.compile(rf"\b(?:(?:much|a lot) )?(?:{p})\b"), by, size) for p, by, size in ((r"longer|slower", 1.45, 0), (r"shorter|quicker|faster", 0.68, 0), (r"bigger|larger", 1.15, 1), (r"smaller|tinier", 0.87, -1))]


def changed(design: dict[str, Any], text: str) -> tuple[dict[str, Any], str] | None:
    """The design with another length or size, and the words that ask for something else."""
    text, said = text.lower(), False
    parts, seconds = [Part(**p) for p in design["parts"]], design.get("seconds")
    for pattern, by, size in _CHANGES:
        if not (m := pattern.search(text)):
            continue
        said, by = True, by**1.6 if m[0].startswith(("much", "a lot")) else by
        text = pattern.sub(" ", text)
        names = list(SIZES)
        parts = [replace(p, at=min(20.0, p.at * by), seconds=None if p.seconds is None else max(0.03, min(20.0, p.seconds * by)), size=names[max(0, min(4, names.index(p.size) + size))]) for p in parts]
        seconds = seconds and max(0.5, min(30.0, seconds * by))
    left = " ".join(re.sub(r"\b(?:a bit|bit|little|make|it|and|more|slightly)\b", " ", text).split()).strip(" ,.")
    return (globals()["design"](parts, bool(design.get("loop")), seconds), left) if said else None


def from_parts(told_: Any, loop: bool = False, seconds: float | None = None) -> dict[str, Any]:
    """A design from parts that an app or a person told, checked with plain messages."""
    if not isinstance(told_, list) or not 1 <= len(told_) <= MOST_PARTS:
        raise DawError("invalid_input", f"Tell 1 to {MOST_PARTS} parts.")
    parts = []
    for n, p in enumerate(told_, 1):
        if not isinstance(p, dict) or set(p) - {"does", "of", "size", "at", "seconds", "db"}:
            raise DawError("invalid_input", f"Part {n} may only have: does, of, size, at, seconds, db.")
        for key, known in (("does", ACTS), ("of", STUFF), ("size", SIZES)):
            if key in p or key != "size":
                if not isinstance(p.get(key), str) or p[key] not in known:
                    raise DawError("invalid_input", f"Part {n}: '{str(p.get(key))[:30]}' is not known for '{key}'.", f"Choose from: {', '.join(known)}.")
        for key, lo, hi in (("at", 0, 19.9), ("seconds", 0.03, 20), ("db", -30, 6)):
            if key in p and (isinstance(p[key], bool) or not isinstance(p[key], (int, float)) or not lo <= p[key] <= hi):
                raise DawError("invalid_input", f"Part {n}: '{key}' has to be a number from {lo:g} to {hi:g}.")
        parts.append(Part(**p))
    if _whole(parts) > LONGEST:
        raise DawError("invalid_input", f"All parts together may last {LONGEST:g} seconds.")
    if seconds is not None and not 0.5 <= seconds <= 30:
        raise DawError("invalid_input", "A loop can be 0.5 to 30 seconds long.")
    return design(parts, loop, seconds)


_WHAT = re.compile(rf"(?:(?P<size>{'|'.join(SIZES)}) )?(?P<of>{'|'.join(STUFF)}) (?P<does>{'|'.join(ACTS)})(?: at (?P<at>[\d.]+))?(?: for (?P<seconds>[\d.]+))?(?: (?P<db>[+-]?[\d.]+) ?db)?")


def from_line(line: str) -> dict[str, Any]:
    """A part as it is typed in a terminal: "huge stone rumble at 0.3 for 2 -4db"."""
    if not (m := _WHAT.fullmatch(" ".join(line.lower().replace(",", " ").split()))):
        raise DawError("invalid_input", f"'{line[:60]}' is not a part.", "Write it as SIZE MATERIAL EVENT at SECONDS for SECONDS, such as 'huge stone rumble at 0 for 2'. 'daw design --list' shows the words.")
    try:
        return {k: v if k in ("size", "of", "does") else float(v) for k, v in m.groupdict().items() if v is not None}
    except ValueError:
        raise DawError("invalid_input", f"'{line[:60]}' has a number that cannot be read.") from None


def described(design: dict[str, Any]) -> str:
    """What a design is made of, in words for the user."""
    parts = [Part(**p) for p in design["parts"]]
    return " + ".join(told(p) + (f" at {p.at:.2g} s" if p.at else "") for p in sorted(parts, key=lambda p: p.at)) + (", going around without an end" if design.get("loop") else "")
