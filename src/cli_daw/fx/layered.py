"""Sounds built from layers with a role each: contact, weight, texture, release and what is left behind.

The recipes know weapons, steps and weather, and the basic sounds are simple stand-ins. Here are the things between them: what is wet, sticky
and alive, what breaks, and what a hand picks up. Where a recording fits, it leads and says what the thing is, and the layers made by our own
synthesizer (patch.py) give it weight, movement and a clear moment of release. A made layer that does the same job as a recording steps back
for it. Without recordings, the made layers carry the sound alone.

Times are in milliseconds from the moment of contact. What comes before it, such as an arm that swings, has a negative time.
"""

from __future__ import annotations

import copy
import re
import zlib
from dataclasses import dataclass
from typing import Any

import numpy as np

from . import bones, events, ranged, samples, shooter
from .basics import Layer, _lasts, _varied, clatter, fall, grains, move, noise, struck, tone
from .recipes import Bench, high, low

KIND = "layered"  # the kind of a family made from one of these
ONCE, AROUND = -18.0, -25.0  # LUFS: the loudest moment of a single sound, and the average of a loop


@dataclass(frozen=True)
class Layered:
    name: str
    about: str
    says: re.Pattern[str]
    layers: list[Layer]
    seconds: float | None = None  # only for loops
    versions: int = 4
    wet: bool = False
    level: float = ONCE
    tone: tuple[float, float] = (-9, -13)  # the most that may lie below 120 Hz, and the least between 2 and 6 kHz, in dB of the whole
    longest: float = 4.0  # seconds, before what rings on is cut
    drive: float = 0.12  # how firmly the layers are pressed into one another. A blow in which everything lands at once needs more
    design: dict[str, Any] | None = None  # for one that was newly designed, see invent.py

    @property
    def loop(self) -> bool:
        return self.seconds is not None


LAYERED: dict[str, Layered] = {}


def layered(name: str, about: str, says: str, *parts: Layer | list[Layer], **more: Any) -> None:
    flat = [x for part in parts for x in (part if isinstance(part, list) else [part])]
    if more.get("seconds"):
        more = {**more, "versions": 1, "level": AROUND, "tone": more.get("tone", (-8, -18)) if not more.get("wet") else (-9, -18)}
    LAYERED[name] = Layered(name, about, re.compile(rf"\b(?:{says})\b" if says else r"(?!)"), flat, **more)


# ---------------------------------------------------------------- the parts that sounds are built from

def role(name: str, layer: Layer) -> Layer:
    return {"id": name, **layer}


def real(name: str, query: str, db: float = 0, at: float = 0, speed: tuple[float, float] = (0.92, 1.08), instead: dict[str, float] | None = None, **shaping: Any) -> Layer:
    """A recording. `instead` says how many dB the made layers of the same job step back when it is there. `length`, `skip`, `into` and `out` are in ms."""
    return {"id": name, "real": query, "db": db, "at": at, "speed": speed, "instead": instead or {}, **shaping}


def tick(db: float = -6, at: float = 0, ms: float = 7, hp: float = 1800, name: str = "contact") -> Layer:
    return role(name, noise("white", (0.15, ms, 0, 2), db, at, hp=hp, lp=11000))


def tap(lo: float, hi: float, ms: float, db: float = -5, at: float = 0, attack: float = 1.5, name: str = "contact") -> Layer:
    """A soft touch: noise between two tones."""
    return role(name, noise("pink", (attack, ms, 0, 4), db, at, hp=lo, lp=hi))


def mass(begin: float, end: float, ms: float, db: float = -6, at: float = 1, attack: float = 1.5, name: str = "mass", **more: Any) -> Layer:
    """Weight, with overtones for small speakers."""
    return role(name, tone("triangle", fall(begin, end, ms * 0.6), (attack, ms, 0, 10), db, at, **{"drive": 0.3, "lp": 700, **more}))


def swell(ms: float, top: float = 0.15, hold: float = 0.55, end: float = 0.6) -> list[list[float]]:
    """Up to its loudest at `top` of the way, down to `end` at `hold`, and gone at the end."""
    return move((0, 0), (ms * top, 1), (ms * max(hold, top + 0.02), end), (ms, 0))


def squelch(ms: float, db: float = 0, at: float = 4, one: tuple[float, float] = (350, 900), two: tuple[float, float] = (1600, 650), top: float = 0.15) -> list[Layer]:
    """Fluid that is pushed aside: two resonances in noise that move against each other, never evenly."""
    shape = swell(ms, top)
    return [role("squelch_low", noise("pink", (0, 1, 1, 1), db, at, bp=move((0, one[0]), (ms, one[1])), q=3.2, flow=[45, 0.35], uneven=[22, 16], swell=shape, drive=0.25)),
            role("squelch_high", noise("pink", (0, 1, 1, 1), db - 4, at, bp=move((0, two[0]), (ms, two[1])), q=3.6, flow=[35, 0.4], uneven=[16, 18], swell=shape, drive=0.2))]


def pockets(count: int, over: float, lo: float, hi: float, db: float = -7, at: float = 12, ms: float = 38, **more: Any) -> list[Layer]:
    """Trapped air that breaks free: small round tones that rise and fall back, each with a breath of noise."""
    how = {"low": round(lo / 560, 3), "high": round(hi / 560, 3), "spread": 11, **more}
    return [role("pockets", grains(tone("sine", move((0, 350), (ms * 0.45, 850), (ms, 500)), (2.5, ms, 0, 6), db, at, drive=0.15), count, over, **how)),
            role("pockets_air", grains(noise("pink", (0.6, ms * 0.35, 0, 3), db - 6, at, bp=1100, q=2.4), max(2, count), over, **{**how, "low": 0.6, "high": 1.8}))]


def stretch(ms: float, lo: float, hi: float, db: float = 0, at: float = 0, top: float = 0.85, name: str = "stretch") -> Layer:
    """Something sticky that holds, gives a little, and holds again."""
    return role(name, noise("pink", (0, 1, 1, 1), db, at, bp=move((0, lo * 1.15), (ms * 0.8, hi * 0.72), (ms, hi * 0.85)), q=2.6, flow=[30, 0.45], gate=[5, 26], uneven=[45, 14],
                            swell=move((0, 0), (ms * 0.12, 0.45), (ms * top, 1), (ms, 0)), drive=0.3))


def release(db: float = -4, at: float = 0, top: float = 450, ms: float = 95) -> list[Layer]:
    """The moment that suction or glue lets go."""
    return [role("release", tone("triangle", move((0, 125), (ms * 0.32, top), (ms, 90)), (6, ms, 0, 8), db, at, lp=1500, drive=0.2)),
            role("release_air", noise("pink", (3, ms * 0.4, 0, 5), db - 2, at + ms * 0.12, bp=760, q=1.8))]


def drops(count: int, over: float, db: float = -14, at: float = 60) -> list[Layer]:
    """What is left over falls, ever more slowly."""
    how = {"low": 0.65, "high": 2.0, "thin": 1.6, "fade": 9, "spread": 10}
    return [role("drops", grains(tone("sine", move((0, 760), (7, 640), (24, 1450)), (0.6, 26, 0, 4), db, at), count, over, **how)),
            role("drops_air", grains(noise("white", (0.2, 7, 0, 2), db - 3, at, bp=2300, q=1.3), count + 2, over, **how))]


def rub(ms: float, lo: float, hi: float, db: float = -10, at: float = 0, uneven: tuple[float, float] = (40, 12), top: float = 0.3, name: str = "rub") -> Layer:
    """Cloth, skin or air that moves along something."""
    return role(name, noise("pink", (0, 1, 1, 1), db, at, hp=lo, lp=hi, uneven=list(uneven), swell=swell(ms, top)))


def cracks(count: int, over: float, hz: float, db: float = 0, at: float = 2, ms: float = 7, name: str = "crack", **how: Any) -> Layer:
    return role(name, grains(noise("white", (0.1, ms, 0, 2), db, at, bp=hz, q=1.5, drive=0.25), count, over, **{"low": 0.5, "high": 1.9, "spread": 11, "thin": 1.3, **how}))


def rings(partials: list[tuple[float, float, float]], db: float = 0, at: float = 1, name: str = "body") -> Layer:
    return role(name, struck(partials, db, at))


def rush(ms: float, begin: float, end: float, db: float = -11, at: float = 0, top: float = 0.6, name: str = "air") -> Layer:
    """Air that is pushed out of the way."""
    return role(name, noise("pink", (0, 1, 1, 1), db, at, bp=move((0, begin), (ms, end)), q=1.1, swell=swell(ms, top, 0.8, 0.4)))


def slime(count: int = 1, over: float = 0, db: float = 0, at: float = 0, speed: tuple[float, float] = (0.6, 1.0), fade: float = 5, less: float = 7) -> list[Layer]:
    """Recorded slime: one squelch, or several that differ and grow softer. It leads, and the made fluid steps back."""
    away = {"squelch": less, "pockets_air": 3}
    return [real(f"slime_{i + 1}", "slime", db - fade * i / max(1, count - 1), at + over * i / max(1, count - 1), speed, away if i == 0 else None, align=i == 0, loose=i > 0) for i in range(count)]


def steady(name: str, color: str, db: float, **more: Any) -> Layer:
    """A part of a loop that never stops."""
    return {"id": name, "noise": color, "db": db, "at": 0, "steady": True, **more}


def throughout(name: str, layer: Layer) -> Layer:
    """Small events all the way around a loop."""
    return {**layer, "id": name, "at": 0, "steady": True}


def voiced(begin: float, middle: float, end: float, ms: float, db: float, at: float, mouth: list[tuple[Any, float, float]], top: float = 0.25, rough: float = 0.5, name: str = "throat") -> Layer:
    """A throat: a rough tone through a mouth."""
    return role(name, tone("saw", move((0, begin), (ms * 0.35, middle), (ms, end)), (0, 1, 1, 1), db, at, drift=[28, 1.6], uneven=[14, 20 * rough], swell=swell(ms, top, 0.65, 0.6),
                           formants=[list(m) for m in mouth], drive=0.3))


# ---------------------------------------------------------------- things that break, fall and are handled

layered("bone_break", "a bone that breaks", r"bones?(?! rattl)",
        real("snap_real", "twig snap|twig stick|twig crunch", 0, 0, (0.72, 1.0), {"snap": 9, "fracture": 4}, length=260, out=60, align=True, hp=300),
        real("splinter", "twig crunch", -7, 14, (0.6, 0.9), length=170, out=80, align=True, hp=350, lp=6500),
        tick(-6, 0, 7, 1800), rings([(1130, 26, 0), (2410, 18, -3), (4660, 11, -7)], 0, 2, "snap"), mass(210, 95, 80, -7, -4, lp=560), cracks(6, 62, 1300, -4, 12, 9, "fracture"), cracks(4, 95, 3100, -16, 34, 4, "bits"))
layered("wet_bone_break", "a bone that breaks inside a body", r"(?:compound|wet) fractures?",
        real("snap_real", "twig snap|twig stick|twig crunch", 0, 0, (0.7, 0.95), {"snap": 8, "fracture": 4}, length=240, out=60, align=True, hp=280), slime(2, 70, -5, 8, (0.65, 0.95)), real("flesh", "flesh", -8, 6, (0.7, 0.9), align=True),
        tick(-5, 0, 7), rings([(850, 34, 0), (1840, 24, -3), (3700, 14, -7)], 0, 1, "snap"), mass(190, 75, 105, -6, -15), cracks(7, 95, 1250, -5, 2, 9, "fracture"),
        squelch(150, -6, 8, (350, 800), (1400, 600)), release(-13, 45, 380, 70), drops(3, 170, -16, 72), wet=True)
layered("body_fall", "a body that falls to the ground", r"(?:body|bodies|corpses?|person|man|woman|character|enemy|enemies|soldiers?|players?)(?: \w+)? (?:fall|drop|collaps|hit\w* the (?:ground|floor))\w*(?: (?:on|on to|onto|to) (?:the )?(?:hard )?(?:ground|floor))?|body thuds?|ragdolls?",
        real("cloth", "cloth heavy", -1, 0, (0.55, 0.8), {"drag": 3}, align=True), real("ground", "footstep heel stone|footstep", -6, 4, (0.55, 0.75), align=True, lp=2600), real("second_real", "cloth heavy|cloth", -7, 85, (0.7, 1.0), align=True, loose=True),
        tap(120, 950, 80, -3, 0, 6), mass(98, 46, 175, 0, 8, drive=0.4), tap(200, 720, 90, -8, 75, 5, "second"), rub(230, 700, 3300, -12, -15, (30, 16), 0.2, "drag"), cracks(8, 160, 2600, -20, 30, 5, "bits"), tone=(-5, -18))
layered("claw_strike", "claws that tear into something", r"claws?(?: \w+)? (?:strik|swip|slash|attack|hit|scratch|rak)\w*|(?:strik|swip|slash|scratch|rak)\w* claws?|claws?",
        real("tear", "paper crumples|cloth", -5, 5, (0.55, 0.8), {"shear": 4}, length=190, out=90, align=True, hp=500, drive=0.35), real("flesh", "flesh", -4, 2, (0.75, 1.0), align=True),
        rush(105, 5000, 1300, -9, -80), tick(-3, 0, 13, 1600), mass(170, 90, 75, -5, 3), role("claws", {**noise("white", (0.2, 13, 0, 3), -7, 6, bp=2900, q=1.6), "repeat": [[0, 0, 1], [19, -2, 1.12], [41, -4, 0.92]]}),
        role("shear", noise("pink", (3, 95, 0, 8), -7, 12, bp=move((0, 2600), (100, 1100)), q=2.2, gate=[3, 12], drive=0.35)))
layered("electric_hit", "a blow with a shock in it", r"(?:electr\w+|taser|stun|shock)(?: \w+)? (?:hit|punch|strike|blow|attack|creature hit)s?|electrocut\w+|shocked",
        real("flesh", "flesh|cloth heavy", -5, 0, (0.8, 1.05), align=True), tap(500, 3000, 12, -7, 0, 0.4), mass(160, 75, 85, -4, 0),
        role("arc", {**noise("white", (0.5, 150, 0, 10), 0, 1, bp=2600, q=0.9, gate=[2, 11], uneven=[9, 18], drive=0.4), "ring": 63}), cracks(8, 190, 3300, -5, 12, 6, "sparks"),
        role("after", tone("saw", move((0, 320), (150, 215)), (4, 150, 0, 15), -13, 30, lp=2400, drift=[14, 2], uneven=[9, 16])))
layered("zipper_open", "a zipper", r"(?:un)?zip(?:s|ped|ping|pers?)?(?: (?:open|clos|up|bag|jacket)\w*)?",
        real("bag", "bag zipper", -9, 0, (0.95, 1.1), length=430, out=60, hp=900),
        role("teeth", {**noise("white", (0.15, 5, 0, 1.5), 0, 0, bp=3300, q=1.6, drive=0.2), "repeat": [[round(430 * (i / 26) ** 0.86 + 1.5 * (-1) ** (i * 7 % 3), 1), round(-5 * abs(i / 26 - 0.6), 1), round(0.82 + 0.4 * i / 26, 3)] for i in range(27)]}),
        rub(440, 1300, 5200, -9, 0, (12, 12), 0.5, "slider"), rub(420, 300, 1200, -16, -10, name="fabric"), role("stop", noise("white", (0.2, 16, 0, 3), -5, 444, bp=2100, q=2.2)), rings([(2480, 24, 0), (3890, 16, -4)], -12, 445, "stop_ring"))
layered("gear_adjust", "a backpack or gear that is moved into place", r"(?:backpacks?|rucksacks?|gear|equipment|harness(?:es)?|belts?|bags?)(?: \w+)? (?:adjust|mov|shift|rustl|tighten|put\w* on|pick\w* up)\w*|(?:adjust|shoulder)\w* (?:a |the )?(?:backpack|gear|bag|harness)|backpacks?|rucksacks?",
        real("fabric", "cloth", 0, 0, (0.9, 1.15), {"stroke": 5}, length=340, out=120, align=True), real("chain", "chainmail|coin", -13, 70, (0.75, 1.0), {"hardware": 5}, length=220, out=90, align=True, loose=True),
        rub(320, 600, 2900, -2, 0, (32, 15), 0.3, "stroke"), mass(92, 78, 110, -13, 20), role("hardware", grains(struck([(1720, 22, 0), (2890, 14, -4)]), 4, 170, spread=9)) | {"db": -13, "at": 45}, tap(700, 2200, 28, -15, 260, 4, "settle"), versions=5)
layered("keys_jingle", "a bunch of keys", r"(?:bunch(?:es)? of |car |house )?keys?(?: \w+)? (?:jingl|rattl|shak|drop|pick)\w*|(?:jingl|rattl)\w* (?:of )?keys?|key ?rings?|keys",
        real("metal", "coin", -2, 0, (0.78, 1.0), {"ring": 5}, align=True), real("metal_two", "coin", -5, 95, (0.7, 0.95), align=True, loose=True), real("metal_three", "chainmail|coin", -9, 175, (0.85, 1.1), length=230, out=80, align=True, loose=True),
        role("ring", grains(struck([(3130, 70, 0), (4370, 55, -2), (5210, 42, -3), (6890, 30, -5), (8230, 20, -8)]), 10, 270, low=0.75, high=1.35, spread=10)) | {"db": -3, "at": 0},
        role("ticks", grains(noise("white", (0.1, 4, 0, 1), -7, 2, hp=3500), 12, 270, spread=10)), rub(290, 400, 1500, -20, -15, name="hand"), versions=5)
layered("bottle_handle", "a glass bottle that is picked up or set down", r"(?:glass )?(?:bottles?|jars?|flasks?|vials?)(?: \w+)? (?:handl|pick|set|put|clink|grab|plac)\w*(?: (?:up|down))?|clink\w* (?:glass(?:es)?|bottles?)|glass(?:es)? clink\w*",
        real("glass", "wood small|kitchen", -8, 0, (1.1, 1.35), align=True, length=120, out=50, hp=700), tick(-6, 0, 6, 2600), rings([(1490, 95, 0), (2510, 120, -2), (3830, 85, -5), (5620, 50, -9)], 0, 1), rub(190, 420, 1800, -17, -20, name="hand"),
        tap(550, 1500, 24, -10, 85, 1, "second"), rings([(1540, 60, 0), (2590, 48, -4)], -12, 86, "second_ring"))
layered("plastic_handle", "a plastic container that is handled", r"plastic(?: \w+)? (?:handl|pick|squeez|crush|crinkl|open|put|drop)\w*|plastic (?:bottles?|containers?|box(?:es)?|cups?|bags?)(?: \w+)?",
        real("knock", "wood small|kitchen", -8, 0, (1.15, 1.5), align=True, length=100, out=40), tap(900, 3400, 13, -4, 0, 0.4), rings([(245, 42, 0), (610, 34, -2), (1010, 24, -4), (1730, 14, -8)], 0, 1),
        role("flex", noise("pink", (2, 85, 0, 8), -6, 9, bp=move((0, 1500), (90, 800)), q=2.4, gate=[3, 15])), rub(130, 850, 2300, -14, 22, (16, 12)), role("recoil", {**noise("white", (0.2, 9, 0, 2), -9, 72, bp=1800, q=2), "repeat": [[0, 0, 1], [31, -4, 1.17]]}))
layered("item_place", "a thing that is put on a table", r"(?:put|plac|set)\w* (?:\w+ ){0,3}(?:down|on (?:a |the )?(?:table|desk|shelf))|(?:items?|objects?|cups?|books?|mugs?) (?:placed?|put|set|down)(?: (?:down|on) ?(?:a |the )?(?:table|desk|shelf)?)?",
        real("table", "wood hit", 0, 0, (0.9, 1.25), {"contact": 4, "table_ring": 7, "mass": 4}, align=True, length=230, out=110, lp=5000), tap(450, 2100, 20, -1, 0, 0.5), mass(145, 82, 70, -6), rings([(182, 80, 0), (415, 60, -4), (735, 38, -8)], -8, 1, "table_ring"),
        rub(120, 500, 1700, -16, 12, name="hand"), rub(95, 800, 2300, -13, 28, (9, 14), 0.2, "slide"), versions=5)
layered("metal_fall", "a metal thing that is dropped", r"(?:metal|iron|steel|tin)(?: \w+)? (?:fall|drop|clatter)\w*(?: (?:on|to) (?:the )?(?:floor|ground))?|(?:drop|fall)\w* (?:a |the )?(?:metal|iron|steel|wrench|spanner|tools?|cutlery|spoons?|forks?|pans?)(?: \w+)?|(?:wrench|spanner|tools?|cutlery|spoons?|forks?|pans?) (?:fall|drop|clatter)\w*",
        real("first", "metal tools|metal dishes|kitchen", 0, 0, (0.8, 1.1), align=True), real("bounce", "metal dishes|metal tools", -7, 150, (0.95, 1.25), align=True, loose=True), real("bounce_two", "metal tools|metal dishes", -12, 245, (1.05, 1.35), align=True, loose=True, length=250, out=100),
        tick(-7, 0, 9, 2200), mass(105, 58, 90, -9), rub(250, 900, 3200, -17, 190, (14, 16), 0.2, "skid"), role("clatter", grains(struck([(1310, 60, 0), (2170, 48, -1), (3190, 36, -2), (4730, 26, -4), (6350, 16, -6)]), 6, 330, low=0.7, high=1.4, spread=8, thin=0.8, fade=9)) | {"db": -9, "at": 2})
layered("box_crush", "a cardboard box that is crushed", r"cardboard(?: \w+)*|(?:crush|crumpl|open|squash)\w* (?:a |the )?(?:cardboard )?box(?:es)?|box(?:es)? (?:crush|crumpl|squash)\w*",
        real("paper", "paper crumples", 0, 0, (0.55, 0.78), {"fiber": 5, "press": 2}, length=420, out=160, align=True, lp=6000), rub(210, 150, 950, -1, 0, (26, 14), 0.45, "press"), role("fiber", grains(noise("white", (0.4, 9, 0, 2), -5, 10, bp=1600, q=1.2), 26, 220, spread=13)),
        rings([(132, 60, 0), (262, 45, -3), (524, 26, -8)], -8, 34, "panel"), rings([(151, 50, 0), (305, 34, -4)], -11, 118, "panel_two"), cracks(6, 205, 2400, -8, 42, 4, "crease"), rub(180, 120, 720, -15, 185, name="settle"))
layered("concrete_break", "stone, brick or concrete that breaks and falls", r"(?:concrete|bricks?|masonry|plaster)(?: \w+)? (?:break|crack|fall|crumbl|smash|shatter|collaps|chunk)\w*(?: fall\w*)?|(?:break|crack|smash)\w* (?:a |the )?(?:concrete|bricks?)(?: wall)?|(?:chunks?|pieces?) of (?:concrete|brick|stone)(?: fall\w*)?",
        real("rubble", "rubble stones", 0, 0, (0.6, 0.85), {"crack": 5}, align=True), real("rocks", "loose rocks", -4, 45, (0.65, 0.95), {"falling": 5}, align=True, loose=True), real("rocks_two", "loose rocks", -8, 190, (0.75, 1.1), align=True, loose=True),
        tap(300, 2300, 24, -4, 0, 0.6), mass(112, 54, 140, -6, 0, drive=0.45), cracks(12, 105, 1300, -1, 3, 10), role("falling", grains(noise("pink", (0.5, 26, 0, 4), -9, 55, bp=620, q=1.2), 9, 360, spread=11, thin=1.4, fade=8)), rub(380, 120, 850, -18, 65, (60, 10), 0.15, "dust"), tone=(-8, -14))
layered("insect_chatter", "a giant insect", r"(?:giant |huge |big |monster )(?:insects?|bugs?|ants?|beetles?|spiders?|wasps?|mantis\w*|scorpions?|cockroach\w*)(?: \w+)?|insectoids?(?: \w+)*|insect (?:creature|monster)s?(?: \w+)?|mandibles?(?: \w+)?",
        real("dry", "twig crunch", -10, 0, (1.1, 1.5), length=330, out=80, hp=900), role("mandibles", grains(noise("white", (0.1, 6, 0, 1.5), 0, 0, bp=1900, q=4, drive=0.3), 24, 420, low=0.75, high=1.4, spread=9, thin=0.9)),
        role("shell", grains(struck([(780, 16, 0), (1850, 11, -2), (3300, 8, -5)]), 18, 420, low=0.85, high=1.2, spread=10)) | {"db": -4, "at": 1}, role("flutter", {**noise("white", (0, 1, 1, 1), -9, 10, bp=3600, q=1.2, gate=[6, 30], swell=swell(400, 0.3)), "ring": 47}),
        role("buzz", tone("pulse", move((0, 150), (200, 215), (420, 135)), (0, 1, 1, 1), -10, 10, width=0.25, lp=1500, drift=[35, 2.5], gate=[14, 60], swell=swell(420, 0.35), drive=0.2)), rub(400, 900, 3500, -17, 15, (12, 18), name="legs"))
layered("wing_flaps", "large wings", r"(?:giant |huge |big |dragon |bird |bat |monster )?wings? (?:flap|beat)\w*|(?:flap|beat)\w* (?:of )?(?:\w+ )?wings?|wing ?beats?",
        *[real(f"cloth_{i + 1}", "cloth", -1 - 2 * i, 330 * i, (0.6, 0.85), {"down": 3} if i == 0 else None, length=230, out=110, align=True, loose=i > 0, lp=3500) for i in range(3)],
        role("down", {**noise("pink", (0, 1, 1, 1), 0, 0, lp=1100, hp=90, swell=swell(190, 0.3, 0.6, 0.45)), "repeat": [[0, 0, 1], [330, -1.5, 1], [655, -3, 1]]}),
        role("edge", {**noise("pink", (0, 1, 1, 1), -9, 9, bp=2300, q=0.9, uneven=[9, 14], swell=swell(120, 0.3)), "repeat": [[0, 0, 1], [330, -1.5, 1], [655, -3, 1]]}),
        role("body", {**tone("triangle", move((0, 165), (120, 90)), (9, 110, 0, 10), -10, 4, lp=500, drive=0.2), "repeat": [[0, 0, 1], [330, -1.5, 1.04], [655, -3, 0.97]]}),
        role("up", {**noise("pink", (0, 1, 1, 1), -12, 175, bp=780, q=0.9, swell=swell(150, 0.55, 0.75)), "repeat": [[0, 0, 1], [330, -1.5, 1.1]]}), tone=(-8, -16))
layered("robot_speech", "a robot that speaks without words", r"robot(?:ic)?(?: \w+)? (?:vocali[sz]ation|voice|speech|speak\w*|talk\w*)s?|(?:android|droid)s? (?:voice|speak\w*|talk\w*)s?",
        role("voice", tone("saw", move((0, 118), (90, 168), (190, 126), (300, 150), (420, 104)), (0, 1, 1, 1), 0, 0, fm=[1.5, 1.6, 0], formants=[[move((0, 480), (120, 720), (260, 420), (420, 560)), 6, 0], [move((0, 1700), (120, 1150), (260, 2100), (420, 1300)), 8, -3], [2600, 8, -9]],
                           swell=move((0, 0), (14, 1), (110, .8), (128, .12), (146, .9), (285, .8), (300, .2), (318, .85), (420, 0)))),
        role("servo", tone("triangle", move((0, 88), (210, 128), (430, 82)), (0, 1, 1, 1), -13, 0, swell=swell(430, 0.2), lp=900, drive=0.3)), role("digital", {**noise("white", (0, 1, 1, 1), -17, 20, bp=2800, q=2, gate=[8, 34], swell=swell(380, 0.3)), "ring": 410}), rings([(2100, 14, 0), (3400, 9, -4)], -10, 425, "end"))
layered("heart_beat", "a heartbeat", r"heart ?beats?|(?:beating|pounding|racing) hearts?|low health(?: \w+)*",
        role("first", {**tone("triangle", fall(98, 47, 70), (8, 150, 0, 14), 0, 20, drive=0.5, lp=520), "repeat": [[0, 0, 1], [930, 0, 1]]}), role("second", {**tone("triangle", fall(86, 45, 60), (8, 110, 0, 12), -5, 165, drive=0.5, lp=520), "repeat": [[0, 0, 1], [930, 0, 1]]}),
        role("chest", {**struck([(132, 85, 0), (243, 60, -4)], -7, 22), "repeat": [[0, 0, 1], [145, -5, 0.95], [930, 0, 1], [1075, -5, 0.95]]}), role("skin", {**noise("pink", (5, 45, 0, 8), -10, 20, hp=180, lp=900), "repeat": [[0, 0, 1], [145, -5, 0.9], [930, 0, 1], [1075, -5, 0.9]]}),
        steady("blood", "pink", -27, lp=480, hp=90, uneven=[300, 14]), seconds=1.86, tone=(-3, -40))
layered("platform_move", "an elevator or a heavy platform that moves", r"(?:elevators?|lifts?|(?:heavy |moving )?platforms?)(?: \w+)* (?:mov|run|go|rid|loop)\w*|moving (?:elevator|platform|lift)s?|elevators?|freight lifts?",
        {"id": "drive", "osc": "triangle", "hz": 49, "db": -2, "at": 0, "steady": True, "drive": 0.45, "drift": [500, 0.25], "lp": 420}, {"id": "motor", "osc": "saw", "hz": 98, "db": -10, "at": 0, "steady": True, "lp": 720, "drift": [400, 0.2], "fm": [1.5, 0.9, 0], "uneven": [120, 6]},
        steady("rail", "pink", -6, hp=450, lp=1900, uneven=[70, 10], flow=[300, .2]), steady("shake", "pink", -9, bp=255, q=5, uneven=[45, 14]),
        throughout("joints", grains(struck([(415, 70, 0), (905, 45, -3), (1640, 26, -6)], -16), 5, 3000, loose=0, spread=4, low=.95, high=1.05)), seconds=3.0, tone=(-5, -24))

# ---------------------------------------------------------------- what is wet, sticky and alive

WET: dict[str, Any] = {"wet": True, "tone": (-9, -15)}
HEAVY: dict[str, Any] = {**WET, "tone": (-6, -17)}
_GOO = r"(?:goo|slime|gunk|ooze|jelly|gel|sludge|muck|mucus|snot)"
layered("slime_slap", "slime that slaps against something", rf"{_GOO}(?: \w+)? (?:slap|splat|hit|impact|splash|throw)\w*|(?:wet |gooey |organic |soft )*(?:splat\w*)|(?:gooey|slimy) (?:impact|hit|slap)s?|(?:throw|hit)\w* {_GOO}",
        slime(2, 75, 0, 0, (0.7, 1.05), 6), tap(480, 1900, 22, -4, 0, 2), mass(145, 65, 120, -6, 2), squelch(180, 0, 4, (400, 850), (1450, 750)), pockets(8, 160, 280, 950, -8), stretch(140, 700, 1700, -12, 48, 0.3), drops(7, 240, -15, 65), **WET)
layered("goo_squeeze", "a hand that squeezes something full of goo", rf"(?:squeez|squish|squelch|knead|squash)\w* (?:\w+ ){{0,4}}{_GOO}\w*(?: \w+)?|{_GOO}(?: \w+)? (?:squeez|squish|squash)\w*|squelch(?:es|ing)?|squish(?:ing)? sounds?",
        slime(3, 270, 0, 20, (0.5, 0.75), 3), tap(300, 1000, 44, -12, 0, 6), role("mass", tone("triangle", move((0, 140), (350, 95)), (0, 1, 1, 1), -8, 12, lp=600, drive=0.25, swell=swell(350, 0.4))), squelch(350, 0, 25, (350, 750), (1300, 600), 0.4), pockets(7, 280, 260, 800, -9, 50, 45),
        stretch(300, 450, 950, -12, 80), release(-10, 335, 300, 90), **WET)
layered("slime_pull", "sticky slime that is pulled apart", rf"(?:sticky )?{_GOO}(?: \w+)? (?:pull|stretch|separat|tear|apart)\w*(?: apart)?|(?:pull|stretch|separat)\w* (?:\w+ )?{_GOO}(?: apart)?|sticky (?:pull|stretch|separation|release)s?|(?:sticky )?goo strands?",
        slime(3, 330, -1, 40, (0.45, 0.7), -2), slime(1, 0, -3, 415, (0.75, 1.0))[0] | {"id": "slime_end", "instead": {}}, rub(230, 400, 950, -10, 0, (22, 14), 0.7, "strain"), stretch(430, 600, 2200, -1, 25), role("tension", tone("triangle", move((0, 160), (350, 240)), (0, 1, 1, 1), -15, 50, lp=700, drift=[25, 1.5], swell=swell(350, 0.8, 0.9))),
        pockets(8, 310, 700, 1700, -10, 100, 22), release(-3, 412, 480, 85), drops(5, 190, -15, 450), **WET)
layered("suction_pop", "a wet seal that lets go", r"suction(?: \w+)*|(?:wet |plunger )pops?|plungers?(?: \w+)?|(?:un)?cork(?:s|ing)?(?: \w+)?|wet release",
        slime(1, 0, -5, 142, (0.8, 1.15)), tap(100, 700, 60, -14, -60, 8, "seal"), stretch(165, 350, 1000, -8, 0, 0.92), role("cavity", tone("triangle", move((0, 180), (125, 340)), (0, 1, 1, 1), -12, 30, lp=800, uneven=[18, 10], swell=swell(125, 0.85, 0.92))), release(0, 145, 480, 110), cracks(3, 40, 1700, -10, 152, 5, "edge"),
        squelch(130, -13, 172, (500, 900), (1200, 700)), **WET)
layered("goo_peel", "sticky goo that is peeled off a wall", rf"(?:peel|scrap)\w* (?:\w+ ){{0,3}}{_GOO}(?: \w+)*|{_GOO}(?: \w+)? peel\w*|(?:sticky|adhesive|wet) (?:\w+ )?peel\w*",
        slime(4, 560, -1, 30, (0.5, 0.8), 1, 2), stretch(620, 550, 1800, 0, 10, 0.9), role("tug", tone("triangle", move((0, 180), (580, 115)), (0, 1, 1, 1), -14, 35, lp=600, uneven=[40, 16], swell=swell(580, 0.3))), pockets(14, 590, 400, 1300, -9, 40, 24),
        squelch(110, -5, 608, (400, 900), (1500, 700)), release(-6, 612, 400, 90), drops(4, 220, -16, 660), **WET)
layered("blob_fall", "a heavy blob that lands", rf"(?:\w+ )?blobs?(?: \w+)? (?:fall|drop|land|impact)\w*|(?:drop|fall)\w* (?:\w+ )?blobs?|(?:gelatinous|slimy) (?:\w+ )?(?:fall|drop|land)\w*|{_GOO} (?:fall|drop|land)\w*|blobs?",
        slime(3, 190, 0, 0, (0.42, 0.62), 7), real("splash", "water splash", -11, 8, (0.6, 0.8), length=330, out=200, align=True, lp=3000), tap(300, 1300, 38, -4, 0, 6), mass(106, 43, 215, -3, 0, drive=0.4), squelch(265, 0, 7, (260, 780), (1200, 460)),
        role("rebound", {**tone("triangle", move((0, 175), (70, 235), (140, 165)), (10, 120, 0, 15), -9, 85, lp=700, drive=0.2), "repeat": [[0, 0, 1], [115, -5, 1.06], [215, -11, 1.1]]}), pockets(9, 290, 230, 800, -9, 18, 48), drops(9, 350, -13, 85), **HEAVY)
layered("jelly_wobble", "jelly that wobbles", r"(?:jelly|jello|gelatin\w*|slime|pudding)(?: \w+)? (?:wobbl|jiggl|bounc|shak)\w*|(?:wobbl|jiggl)\w*(?: \w+)?|jell(?:y|o)",
        slime(1, 0, -4, 0, (0.6, 0.85)), tap(400, 1400, 23, -6, 0, 3), role("wobble", tone("triangle", move((0, 128), (55, 178), (115, 118), (180, 160), (255, 120), (335, 145), (450, 124)), (2, 420, 0, 20), 0, 2, lp=900, drive=0.35)),
        role("cavity", noise("pink", (0, 1, 1, 1), -4, 5, bp=move((0, 400), (55, 930), (115, 380), (180, 780), (255, 400), (335, 620), (420, 420)), q=3.2, drive=0.2, swell=move((0, 0), (12, 1), (85, .35), (150, .75), (220, .22), (295, .45), (420, 0)))), pockets(4, 260, 350, 900, -13, 45), drops(3, 220, -19, 120), **WET)
layered("wet_crush", "something soft and wet that is crushed", r"(?:wet|soft|juicy|rotten)(?: \w+){0,2} (?:crush|crunch|squash|smash|stomp|mash)\w*|(?:crush|squash|smash|stomp|mash)\w* (?:\w+ ){0,2}(?:fruits?|melons?|tomato(?:es)?|pumpkins?|eggs?|heads?|bugs?|insects?|guts|organs?)",
        slime(2, 65, 0, 0, (0.65, 0.95), 4), real("flesh", "flesh|bite", -2, 0, (0.7, 0.95), align=True), real("fiber", "twig crunch", -15, 8, (0.55, 0.75), length=160, out=70, align=True, lp=2600), tap(250, 1250, 38, -5, 0, 3), mass(175, 60, 140, -5, 2), squelch(190, 0, 4, (500, 1100), (2200, 700)),
        pockets(11, 160, 300, 1200, -8, 10, 22), cracks(10, 170, 950, -12, 20, 9, "collapse"), drops(5, 240, -15, 90), **WET)
layered("flesh_tear", "wet skin or flesh that tears", r"(?:flesh|skin|membranes?|meat|tissue|muscles?)(?: \w+)? (?:tear|rip|torn|shred|split)\w*|(?:tear|rip|shred)\w* (?:\w+ )?(?:flesh|skin|meat|membranes?|muscles?|apart)|(?:wet|gory) (?:tear|rip)\w*",
        real("rip", "paper crumples|cloth", -4, 0, (0.45, 0.65), {"tear": 3}, length=230, out=110, align=True, hp=350, lp=4200, drive=0.4), slime(2, 95, -1, 6, (0.6, 0.9), 4), rub(95, 450, 1200, -10, -80, (14, 12), 0.85, "strain"), role("tear", grains(noise("white", (0.2, 7, 0, 2), 0, 0, bp=1900, q=1.4, drive=0.3), 34, 115, low=0.55, high=1.8, spread=11)),
        mass(220, 90, 95, -8, 2), stretch(155, 600, 1800, -6, 10, 0.4), release(-9, 90, 620, 70), drops(6, 160, -15, 60), **WET)
layered("monster_chew", "a monster that eats", r"(?:chew|munch|eat|devour|feast|gnaw)\w* (?:\w+ ){0,3}(?:flesh|meat|bones?|bodies|body|victims?|corpses?|guts|brains?)|(?:monsters?|creatures?|zombies?|beasts?|dragons?|aliens?|ghouls?)(?: \w+)? (?:chew|munch|eat|devour|feast|bit|gnaw)\w*|(?:wet |gross |messy )(?:chew|eat|munch)\w*",
        *[x | {"id": f"{x['id']}_c{i}"} for i, at in enumerate((0, 420, 800)) for x in (real("bite", "bite|flesh", -1 - i, at, (0.6, 0.85), {"squelch": 3} if i == 0 else None, align=True, loose=i > 0), slime(1, 0, -1, at + 90, (0.5, 0.8))[0] | {"loose": i > 0})],
        real("bones", "twig crunch", -9, 20, (0.6, 0.8), length=230, out=90, align=True, lp=4200), {**mass(150, 75, 115, -6, 4), "repeat": [[0, 0, 1], [418, -1, 0.94], [802, -3, 1.05]]}, squelch(200, -2, 7, (350, 900), (1900, 700)), pockets(12, 900, 300, 950, -10, 15, 34),
        stretch(150, 550, 1700, -9, 215, 0.5), stretch(150, 520, 1500, -10, 620, 0.5, "stretch_two"), drops(5, 500, -16, 420), **WET)
layered("monster_swallow", "a large creature that swallows", r"(?:swallow|gulp)(?:s|ing|ed)?(?: \w+)*|(?:monsters?|creatures?|large \w+)(?: \w+)? (?:swallow|gulp)\w*",
        slime(2, 130, -1, 15, (0.42, 0.6), 4), real("animal", "creature monster", -15, 200, (0.4, 0.55), length=260, out=150, into=60, lp=1400), rush(130, 600, 1700, -11, -75), voiced(108, 84, 62, 215, -7, 0, [(320, 5, 0), (780, 6, -5)], 0.3, 0.4),
        squelch(225, 0, 10, (320, 700), (1450, 520), 0.35), pockets(5, 185, 220, 620, -7, 20, 55), mass(142, 92, 85, -5, 185, 6, "closing"), rub(230, 700, 2300, -17, 225, (40, 8), 0.3, "breath"), **HEAVY)
layered("jaws_open", "a wet mouth that opens", r"(?:monster |creature |wet |slimy )?(?:mouths?|jaws?|maws?)(?: \w+)? open\w*|saliva(?: \w+)*|drool\w*|slobber\w*|(?:open\w* )(?:its |a |the )?(?:mouth|jaws|maw)",
        slime(3, 210, 0, 15, (0.65, 1.0), 2, 4), mass(172, 110, 100, -13, 0, 5), stretch(255, 450, 1650, -1, 8, 0.8), role("cavity", noise("pink", (0, 1, 1, 1), -8, 20, formants=[[move((0, 420), (250, 640)), 6, 0], [move((0, 900), (250, 1250)), 7, -3], [1950, 8, -8]], uneven=[24, 14], swell=swell(260, 0.6, 0.8))),
        pockets(6, 220, 500, 1300, -11, 30, 20), release(-9, 236, 520, 60), drops(3, 180, -17, 255), **WET)
layered("jaws_close", "a wet mouth that shuts", r"(?:monster |creature |wet |slimy )?(?:mouths?|jaws?|maws?)(?: \w+)? (?:clos|shut|snap)\w*|(?:clos|shut|snap)\w* (?:its |a |the )?(?:mouth|jaws|maw)|(?:lip|jaw) ?smack\w*",
        slime(1, 0, -1, 2, (0.7, 1.0)), real("bite", "bite", -4, 0, (0.75, 1.0), align=True), rush(110, 1500, 520, -12, -55), tap(600, 2600, 22, -4, 0, 1.5), mass(156, 85, 100, -6, 3), squelch(130, 0, 6, (350, 800), (1500, 560)), pockets(4, 90, 350, 950, -9, 12, 26), role("seal", noise("pink", (3, 55, 0, 5), -12, 65, bp=600, q=4)), **WET)
layered("wet_cough", "a creature with a wet cough", r"(?:wet|congested|sick|monster|creature|zombie|gurgling)(?: \w+)? coughs?(?:ing)?|(?:cough|chok|gag|retch|vomit)\w*(?: \w+)? (?:blood|slime|up)|(?:chok|gagg?|retch|vomit|puk)(?:s|es|ed|ing)?",
        real("cough", "cough", 0, 0, (0.62, 0.8), {"throat": 8, "expel": 6}, align=True), slime(2, 110, -4, 18, (0.6, 0.9), 3), rush(120, 700, 1900, -14, -95, 0.8), voiced(132, 118, 84, 165, -2, 0, [(330, 5, 0), (820, 6, -4), (1420, 7, -9)], 0.12, 0.8),
        role("expel", noise("pink", (3, 170, 0, 12), -1, 0, hp=450, lp=3000, uneven=[13, 16])), pockets(6, 165, 300, 900, -9, 12, 30), rub(220, 380, 1300, -15, 130, (30, 12), 0.2, "breath"), **WET)
layered("monster_gurgle", "a deep gurgle in a throat", r"(?:gurgl|burbl)\w*(?: \w+)?|(?:monsters?|creatures?|deep \w+|stomachs?)(?: \w+)? (?:gurgl|burbl)\w*|stomachs?(?: \w+)?|(?:burp|belch)\w*",
        real("animal", "creature monster|animal growl", -7, 0, (0.38, 0.55), {"throat": 4}, length=640, out=250, into=60, lp=2200), slime(3, 480, -4, 30, (0.42, 0.62), 2, 3), voiced(62, 96, 56, 650, -3, 0, [(move((0, 260), (300, 480), (650, 240)), 5, 0), (move((0, 700), (300, 1050), (650, 620)), 6, -4)], 0.3, 1.0),
        squelch(620, -2, 10, (260, 700), (1100, 480), 0.3), pockets(20, 590, 180, 700, -5, 12, 46), role("escape", noise("pink", (0, 1, 1, 1), -13, 40, hp=900, lp=2800, gate=[12, 60], swell=swell(540, 0.3))), mass(150, 80, 150, -9, 575, 12, "gulp"), **HEAVY)
layered("tongue_lash", "a long tongue that shoots out and back", r"tongues?(?: \w+)*|slurp\w*(?: \w+)?|lick(?:s|ing|ed)?(?: \w+)?",
        slime(2, 210, -1, 10, (0.7, 1.05), 0, 3), slime(1, 0, -1, 345, (0.9, 1.25))[0] | {"id": "slime_back", "instead": {}}, rush(82, 500, 1250, -9, 0, 0.4), stretch(320, 450, 1900, -2, 5, 0.6), role("muscle", tone("triangle", move((0, 170), (280, 112)), (0, 1, 1, 1), -12, 7, lp=600, swell=swell(280, 0.3))),
        pockets(6, 280, 400, 1100, -11, 25, 24), role("slurp", noise("pink", (0, 1, 1, 1), -3, 340, bp=move((0, 1850), (180, 460)), q=3.4, uneven=[11, 14], swell=swell(180, 0.5, 0.8), drive=0.25)), role("slurp_body", tone("triangle", move((0, 280), (180, 92)), (0, 1, 1, 1), -11, 340, lp=800, swell=swell(180, 0.5, 0.8))), drops(3, 150, -17, 480), **WET)
layered("egg_hatch", "an alien egg that hatches", r"(?:alien |monster |dragon |creature |spider |giant )*eggs?(?: \w+)? (?:hatch|crack|open|burst)\w*|hatch(?:es|ing)? (?:\w+ )?eggs?|hatchlings?",
        real("shell", "twig crunch", -2, 0, (0.8, 1.1), {"crack": 5}, length=200, out=90, align=True, hp=500), slime(4, 440, -1, 40, (0.5, 0.85), 5, 5), cracks(9, 115, 2300, -3, 0, 7), rings([(910, 24, 0), (2310, 17, -3), (3850, 11, -7)], -6, 0, "shell_ring"), mass(140, 75, 140, -8, 5),
        squelch(320, 0, 18, (400, 850), (1800, 700), 0.35), stretch(340, 600, 1900, -7, 42), release(-6, 305, 480, 120), pockets(8, 330, 300, 900, -11, 70), drops(9, 550, -12, 260), **WET)
layered("cocoon_open", "a cocoon that opens", r"(?:cocoons?|chrysalis|pods?|husks?)(?: \w+)* (?:open|split|tear|burst|hatch)\w*|(?:alien |organic )?(?:cocoons?|pods?)|shed\w* (?:its |the )?skin|moult\w*|molt\w*",
        real("split", "paper crumples|twig crunch", -4, 0, (0.45, 0.65), {"crack": 4}, length=260, out=120, align=True, hp=400, lp=5000), slime(4, 430, 0, 45, (0.45, 0.75), 2, 4), cracks(20, 160, 1900, -4, 0, 7), squelch(460, 0, 15, (320, 900), (1700, 520), 0.4), role("flex", {**struck([(182, 110, 0), (421, 80, -4)], -11, 30), "repeat": [[0, 0, 1], [170, -3, 1.08]]}),
        stretch(430, 700, 2000, -5, 55), release(-5, 425, 380, 130), pockets(8, 380, 300, 900, -11, 80), drops(9, 540, -14, 380), **WET)
layered("wet_hit", "a blow against something soft and wet", r"(?:wet|gory|bloody|gooey|juicy|squishy) (?:\w+ )?(?:hit|punch|impact|strike|blow|smack|thud)(?:s|es)?|(?:hit|punch|strik)\w* (?:a |the )?(?:soft|slimy|gooey|wet) (?:creature|monster|body|thing)s?|gore(?: \w+)?",
        real("flesh", "flesh", 0, 0, (0.75, 1.0), {"contact": 3}, align=True), slime(2, 45, -1, 3, (0.7, 1.0), 6), tap(850, 2900, 15, -3, 0, 0.5), mass(155, 65, 120, -3, 0, drive=0.4), squelch(145, 0, 3, (380, 900), (1800, 700)), pockets(6, 115, 300, 1300, -8, 8, 26), rub(130, 500, 1450, -11, 14, (14, 14), 0.2, "squish"), drops(5, 180, -16, 40), **WET)
layered("wet_slash", "a blade that cuts into something wet", r"(?:wet|gory|bloody|gooey) (?:\w+ )?(?:slash|cut|slice|stab)(?:s|es)?|(?:slash|slic|stabb?|cut)\w* (?:\w+ ){0,3}(?:flesh|meat|creature|monster|slime)s?|(?:flesh|meat) (?:cut|slash|stab|slic)\w*",
        real("rip", "paper crumples|cloth", -9, 2, (0.75, 1.0), length=120, out=60, align=True, hp=900, drive=0.3), real("flesh", "flesh", -1, 3, (0.85, 1.1), align=True), slime(2, 60, -1, 8, (0.8, 1.15), 5), rush(75, 4200, 1500, -13, -55), tick(-3, 0, 11, 2100), mass(180, 95, 80, -7, 2),
        role("shear", grains(noise("white", (0.2, 8, 0, 2), 0, 4, bp=1600, q=1.8, drive=0.25), 22, 110, low=0.6, high=1.7, spread=10)), squelch(150, -5, 9, (350, 1000), (1700, 650)), stretch(95, 600, 1700, -11, 32, 0.6), drops(7, 180, -13, 30), **WET)
layered("wet_shell_crack", "armor of shell that cracks, wet inside", r"(?:organic|insect|alien|monster|creature|crab|bug)(?: \w+)? (?:armou?r|shells?|carapaces?|exoskeletons?)(?: \w+)*|(?:shells?|carapaces?|exoskeletons?)(?: \w+)? (?:crack|break|smash|split|crunch)\w*",
        real("shell", "twig snap|twig stick|twig crunch", 0, 0, (0.7, 0.95), {"crack": 5, "body": 5}, length=220, out=90, align=True, hp=300), slime(2, 90, -3, 14, (0.65, 0.95), 4), tick(-3, 0, 12, 1900), rings([(430, 60, 0), (1160, 42, -2), (2870, 24, -5)], -2, 1), cracks(9, 100, 2000, -4, 3, 8), mass(125, 60, 160, -5, 8),
        squelch(180, -1, 8, (350, 850), (1600, 600)), stretch(125, 600, 1900, -9, 28, 0.5), cracks(5, 220, 1500, -16, 80, 6, "bits"), drops(5, 250, -14, 80), **WET)
layered("creature_burst", "a soft creature that bursts", r"(?:creatures?|monsters?|slimes?|bod(?:y|ies)|zombies?|enem(?:y|ies)|heads?|pustules?|boils?|guts)(?: \w+)? (?:burst|ruptur|explod|splatter|pop)\w*|(?:gory|wet|gooey|bloody|slimy) (?:explosion|burst|splatter)s?|giblets?|gibs?",
        slime(4, 210, 0, 0, (0.55, 0.95), 8), real("flesh", "flesh", -1, 0, (0.6, 0.85), align=True), real("splash", "water splash", -7, 4, (0.7, 0.9), length=460, out=300, align=True, lp=4500), tap(900, 3600, 19, -2, 0, 0.6), mass(145, 45, 175, -2, 0, drive=0.45), squelch(260, 0, 2, (300, 900), (2400, 520), 0.08),
        cracks(12, 180, 1500, -9, 7, 9, "tears"), pockets(11, 230, 280, 1000, -9, 14), drops(20, 460, -9, 22), tap(110, 660, 130, -12, 165, 14, "settle"), **HEAVY)
layered("wet_fall", "a wet creature that falls", r"(?:wet|slimy|heavy|dead)(?: \w+)? (?:creatures?|monsters?|beasts?)(?: \w+)? (?:fall|drop|collaps|land)\w*|(?:wet|slimy|bloody) (?:\w+ )?(?:body )?(?:falls?|drops?|collapse)|(?:creatures?|monsters?) (?:heavy )?(?:fall|collaps|drop)\w*",
        slime(3, 170, 0, 0, (0.48, 0.72), 6), real("cloth", "cloth heavy", -4, 0, (0.5, 0.65), align=True), real("flesh", "flesh", -7, 66, (0.6, 0.8), align=True, loose=True), tap(280, 1700, 44, -3, 0, 5), mass(92, 41, 215, -1, 0, drive=0.45), squelch(220, 0, 6, (320, 850), (1900, 560)),
        mass(110, 55, 140, -8, 62, 4, "second"), pockets(10, 260, 250, 900, -9, 20, 42), drops(8, 350, -14, 115), **HEAVY)
layered("flesh_wall", "a wall of flesh that gives way", r"(?:flesh|organic|living|meat)(?: \w+)? walls?(?: \w+)*|walls? of (?:flesh|meat)(?: \w+)*",
        slime(3, 360, -1, 20, (0.4, 0.58), 1, 4), tap(350, 1250, 48, -7, 0, 6), role("wall", tone("triangle", move((0, 135), (260, 112), (520, 140)), (0, 1, 1, 1), -5, 2, lp=700, drive=0.35, uneven=[70, 8], swell=swell(520, 0.35))), squelch(520, 0, 18, (250, 760), (1500, 520), 0.55), pockets(9, 400, 160, 600, -8, 55, 60),
        role("creak", noise("pink", (0, 1, 1, 1), -10, 75, bp=move((0, 450), (390, 1100)), q=6, gate=[8, 34], swell=swell(390, 0.8, 0.9), drive=0.3)), role("rebound", {**tone("triangle", move((0, 120), (60, 190), (130, 115)), (9, 120, 0, 12), -9, 535, lp=700, drive=0.25), "repeat": [[0, 0, 1], [110, -6, 1.08], [205, -12, 1.12]]}), **HEAVY)
layered("blood_spurt", "blood that spurts", r"(?:blood|slime|organic|wet)(?: \w+)? (?:spurt|spray|squirt|gush|splash|splatter|splat)\w*|(?:spurt|squirt|gush)\w*(?: \w+)*",
        slime(2, 60, -5, 0, (0.95, 1.3), 4, 2), real("splash", "water splash", -5, 0, (1.0, 1.3), {"jet": 3}, length=300, out=180, align=True, hp=350), mass(150, 85, 85, -9, 0, 3), role("jet", noise("pink", (6, 230, 0, 15), 0, 3, bp=move((0, 900), (45, 2100), (230, 1000)), q=1.2, uneven=[14, 16], flow=[30, 0.4])),
        role("flutter", noise("pink", (0, 1, 1, 1), -8, 6, bp=560, q=4, gate=[7, 26], swell=swell(210, 0.2))), pockets(8, 190, 350, 1100, -9, 10, 22), drops(14, 270, -10, 22), drops(3, 340, -15, 170)[0] | {"id": "last"}, **WET)
layered("blood_drip", "a thick drop that falls", rf"(?:blood|slime|goo|thick|viscous|ooze)(?: \w+)? (?:drip|drop)(?:s|ping|let|lets)?(?: \w+)*|drip\w* (?:of )?(?:blood|slime|goo)",
        real("water", "water splash", -16, 0, (1.3, 1.7), length=90, out=50, align=True, hp=500), role("neck", noise("pink", (0, 1, 1, 1), -11, -120, bp=move((0, 450), (130, 1000)), q=4, gate=[8, 30], swell=swell(140, 0.85, 0.92))), tap(1000, 4000, 12, -6, 0, 0.4),
        role("drop", tone("sine", move((0, 500), (32, 900), (85, 580)), (2, 90, 0, 8), 0, 2)), squelch(100, -10, 5, (400, 800), (1100, 600)), role("small", grains(tone("sine", move((0, 900), (20, 1500)), (0.6, 22, 0, 3), -13, 45), 2, 90, low=0.8, high=1.5)), rub(140, 200, 700, -19, 55, name="settle"), versions=6, **WET)
layered("sludge_step", "a boot that sinks into sludge", r"(?:foot ?steps?|boots?|steps?|walk\w*|stepp?\w*)(?: \w+)? (?:in|into|through|entering|on)(?: \w+)? (?:sludge|slime|goo|swamp|bog|muck|guts|gore)|(?:sludge|slime|swamp|bog|goo|slimy|gooey) (?:foot ?)?steps?",
        real("mud", "footstep mud", 0, 0, (0.6, 0.85), {"squelch": 4}, align=True), slime(2, 90, -2, 12, (0.5, 0.75), 4), tap(400, 1700, 34, -6, 0, 3), mass(122, 56, 140, -5, 1), squelch(255, 0, 5, (260, 700), (1600, 520), 0.25), pockets(8, 220, 200, 750, -9, 15, 42), rub(230, 200, 800, -12, 35, (26, 16), 0.3, "compact"), drops(5, 210, -15, 50), versions=6, **WET)
layered("sludge_pull", "a boot that is pulled out of sludge", r"(?:boots?|foot|feet|legs?)(?: \w+)? (?:pull|stuck|free|out)\w*(?: (?:free|out))?(?: (?:of|from|in)(?: \w+)? (?:mud|sludge|slime|swamp|bog|goo))?|(?:pull|suck)\w* (?:\w+ ){0,3}(?:mud|sludge|swamp|bog)",
        slime(3, 270, -1, 20, (0.45, 0.65), -2, 3), real("mud", "footstep mud", -2, 292, (0.65, 0.9), align=True), rub(160, 350, 950, -9, 0, (20, 14), 0.8, "strain"), stretch(285, 500, 1800, 0, 15, 0.92), role("hold", tone("triangle", move((0, 160), (250, 100)), (0, 1, 1, 1), -12, 25, lp=500, swell=swell(250, 0.6, 0.8))),
        pockets(6, 220, 220, 800, -9, 45, 38), release(-1, 290, 450, 120), drops(6, 260, -13, 330), **WET)
layered("puddle_step", "a quick step through a slimy puddle", r"(?:runn?\w*|foot ?steps?|steps?|walk\w*)(?: \w+)? (?:through|in|into|across)(?: \w+){0,2} (?:slimy|wet|shallow|bloody)? ?puddles?|puddle (?:foot ?)?steps?",
        real("mud", "footstep mud", 0, 0, (0.9, 1.15), {"squelch": 3}, align=True), real("splash", "water splash", -7, 2, (1.0, 1.35), {"spray": 4}, length=230, out=150, align=True, hp=300), slime(1, 0, -7, 85, (0.9, 1.2))[0] | {"instead": {}}, tap(400, 1800, 30, -4, 0, 1), mass(150, 76, 90, -8, 2),
        role("spray", noise("pink", (4, 155, 0, 12), -1, 3, bp=move((0, 900), (50, 1900), (160, 900)), q=1.3, uneven=[13, 12])), pockets(4, 120, 350, 1000, -11, 8, 24), drops(9, 200, -11, 15), versions=6, **WET)
layered("slime_drip", "slime that lets go and lands", rf"{_GOO}(?: \w+)? (?:fall\w*|let\w* go|land\w*) (?:from|off|on)\w*(?: \w+)*|(?:slim|goo|snott?)y drips?",
        stretch(180, 350, 900, -8, -150, 0.9), release(-7, 0, 300, 45), tap(1000, 3500, 12, -6, 190, 0.5), role("drop", tone("sine", move((0, 360), (38, 750), (105, 500)), (3, 110, 0, 8), 0, 192, drive=0.1)), slime(1, 0, -5, 190, (0.9, 1.3))[0] | {"instead": {}}, squelch(100, -10, 200, (380, 800), (1200, 600)), drops(2, 120, -14, 235), versions=5, **WET)
layered("drain_gulp", "a drain that gulps", r"drains?(?: \w+)*|(?:sinks?|toilets?|bath\w*)(?: \w+)? (?:drain|gurgl|empty)\w*|glug\w*|wet vacuums?",
        slime(3, 280, -4, 30, (0.42, 0.6), 0, 2), role("intake", noise("pink", (0, 1, 1, 1), -5, 0, bp=move((0, 1800), (350, 520)), q=1.4, uneven=[28, 12], swell=swell(360, 0.75, 0.9, 0.8))), role("cavity", tone("triangle", move((0, 240), (140, 385), (310, 122)), (0, 1, 1, 1), -7, 20, lp=900, drift=[24, 1.5], gate=[24, 70], swell=swell(310, 0.6, 0.8))),
        squelch(330, 0, 25, (260, 800), (1400, 420), 0.6), pockets(12, 360, 220, 850, -6, 30, 36), release(-3, 320, 500, 130), drops(4, 280, -15, 420), **WET)
layered("flesh_door", "a door of flesh", r"(?:organic|flesh|living|biological|slimy)(?: \w+)? (?:doors?|gates?|hatch(?:es)?|sphincters?)(?: \w+)*|sphincters?",
        slime(5, 620, 0, 40, (0.42, 0.7), 3, 4), rub(240, 350, 950, -10, 0, (30, 14), 0.8, "seal"), role("muscle", tone("triangle", move((0, 96), (350, 128), (720, 88)), (0, 1, 1, 1), -5, 25, lp=560, drive=0.45, uneven=[80, 10], swell=swell(720, 0.4))), stretch(690, 500, 2000, -3, 50, 0.6), squelch(650, 0, 60, (280, 820), (1700, 480), 0.45),
        pockets(14, 630, 250, 850, -9, 70, 40), release(-3, 690, 420, 150), drops(7, 450, -14, 770), **HEAVY)

# ---------------------------------------------------------------- wet loops

layered("slime_drag", "something wet that is dragged", r"(?:wet|slimy|bloody)?(?: \w+)?(?:body|corpse|creature|monster|flesh|meat)(?: \w+)? drag(?:s|ged|ging)?(?: \w+)*|drag(?:s|ged|ging)? (?:\w+ ){0,3}(?:body|corpse|creature|monster|meat)(?: \w+)*|(?:wet|slimy) (?:\w+ ){0,3}drag(?:s|ged|ging)?(?: \w+)*",
        *[real(f"slime_{i + 1}", "slime", -7 - 2 * (i % 2), 60 + 390 * i, (0.45, 0.75), loose=True) for i in range(6)], real("cloth", "cloth", -5, 200, (0.7, 0.9), length=900, out=300, into=150, align=True), real("cloth_two", "cloth", -7, 1400, (0.65, 0.9), length=800, out=300, into=150, align=True),
        steady("pressure", "pink", -4, lp=800, hp=90, uneven=[130, 14]), steady("friction_low", "pink", 0, bp=620, q=2.6, flow=[90, .5], uneven=[60, 16]), steady("friction_high", "pink", -5, bp=1500, q=2.8, flow=[70, .45], uneven=[45, 18]), steady("slip", "pink", -6, bp=950, q=3.5, flow=[60, .5], gate=[18, 90]),
        throughout("pockets", pockets(24, 2500, 250, 800, -11)[0]), seconds=2.5, **WET)
layered("wet_breathing", "a creature that breathes with fluid in its lungs", r"(?:wet|creature|monster|zombie|congested|sick|gurgling|alien)(?: \w+)? breath\w*(?: \w+)*|breath\w* (?:creature|monster|zombie)s?|death rattles?",
        role("inhale", noise("pink", (0, 1, 1, 1), -4, 60, formants=[[move((0, 700), (650, 950)), 3, 0], [1500, 4, -3], [2500, 4, -9]], uneven=[34, 12], swell=swell(680, 0.6, 0.8, 0.7))), role("exhale", noise("pink", (0, 1, 1, 1), 0, 1000, formants=[[move((0, 620), (900, 420)), 3, 0], [move((0, 1250), (900, 900)), 4, -4], [2200, 4, -12]], uneven=[40, 12], swell=swell(980, 0.2, 0.5, 0.6))),
        role("rasp", tone("saw", move((0, 74), (400, 92), (900, 62)), (0, 1, 1, 1), -11, 1010, drift=[22, 3], uneven=[12, 24], swell=swell(900, 0.25), formants=[[420, 4, 0], [980, 5, -5]], drive=0.3)), role("chest", noise("pink", (0, 1, 1, 1), -13, 1000, lp=420, hp=110, swell=swell(950, 0.25))),
        pockets(12, 820, 220, 800, -9, 1050, 38), slime(1, 0, -16, 1180, (0.42, 0.55))[0] | {"instead": {}}, slime(1, 0, -18, 1600, (0.42, 0.55))[0] | {"id": "slime_two", "instead": {}}, seconds=2.4, **WET)
layered("goo_pour", "thick goo that pours", rf"(?:pour|flow|ooz|spill)\w* (?:\w+ ){{0,2}}(?:{_GOO}|honey|syrup|oil|lava)|(?:{_GOO}|honey|syrup)(?: \w+)? (?:pour|flow|ooz|spill)\w*",
        *[real(f"slime_{i + 1}", "slime", -9, 120 + 560 * i, (0.42, 0.6), loose=True) for i in range(5)], steady("flow_low", "pink", 0, bp=430, q=2.2, flow=[160, .5], uneven=[90, 12]), steady("flow_high", "pink", -6, bp=1250, q=2.4, flow=[130, .45], uneven=[70, 14]), steady("mass", "brown", -9, lp=420, hp=130, uneven=[220, 10]),
        steady("ribbon", "pink", -12, bp=900, q=5, flow=[110, .5], gate=[20, 80]), throughout("pockets", pockets(34, 3000, 190, 700, -6, 0, 55)[0]), seconds=3.0, **WET)
layered("slime_bubbles", "a thick pool that bubbles", rf"(?:thick |slimy |toxic |acid )?(?:{_GOO}|mud|tar|acid|toxic waste|swamp)(?: \w+)? (?:bubbl|boil|simmer)\w*(?: \w+)?|bubbl\w* (?:\w+ )?(?:{_GOO}|mud|tar|acid|toxic waste|pools?|swamp)|(?:thick|toxic) (?:\w+ )?(?:pools?|bubbles?)",
        *[real(f"slime_{i + 1}", "slime", -8 - 2 * (i % 3), [90, 700, 830, 1900, 2650, 3300][i], (0.4, 0.6), loose=True) for i in range(6)], steady("bed", "pink", -8, hp=200, lp=1200, uneven=[260, 12]), throughout("large", pockets(18, 4000, 170, 480, 0, 0, 85)[0]), throughout("small", pockets(46, 4000, 480, 1700, -9, 0, 22)[0]),
        steady("cavity", "pink", -12, bp=560, q=4, flow=[180, .6], gate=[40, 220]), throughout("pops", cracks(16, 4000, 1500, -13, 0, 6, spread=12)), seconds=4.0, **WET)
layered("sludge_pipe", "sludge in a pipe", r"(?:sludge|slime|sewage|goo)(?: \w+)? (?:in|through|inside|down)(?: \w+)? (?:pipes?|sewers?|tubes?)|(?:sewers?|sludge|sewage)(?: \w+)?|pipes? (?:gurgl|flow)\w*",
        *[real(f"slime_{i + 1}", "slime", -11, 300 + 900 * i, (0.4, 0.55), loose=True, lp=2200) for i in range(4)], steady("low_flow", "pink", -3, lp=400, hp=110, uneven=[300, 12]), steady("moving", "pink", 0, bp=640, q=2.4, flow=[200, .6], uneven=[110, 12]), steady("pipe", "pink", -5, formants=[[184, 9, 0], [433, 10, -2], [921, 11, -6]], uneven=[70, 12]),
        throughout("gurgles", pockets(26, 4000, 160, 780, -6, 0, 75)[0]), steady("air", "pink", -12, bp=1200, q=2.8, gate=[15, 120], flow=[90, .4]), throughout("knocks", grains(tone("triangle", fall(150, 82, 60), (4, 110, 0, 10), -13, lp=520, drive=0.3), 5, 4000, spread=8)), seconds=4.0, **WET)
layered("slime_vent", "a vent that pulses with slime", r"(?:organic|flesh|slime|alien|living|pulsing)(?: \w+)? (?:valves?|vents?|hearts?|nests?|hives?)(?: \w+)*|puls\w* (?:\w+ )?(?:valve|vent|flesh|nest|hive)s?",
        *[x for i, (at, db) in enumerate(((40, 0), (1120, -4), (2270, -1))) for x in (real(f"slime_{i + 1}", "slime", db - 3, at + 15, (0.42, 0.65), loose=True),)],
        {**mass(112, 70, 175, -3, 40, 10), "repeat": [[0, 0, 1], [1080, -4, 1.05], [2230, -1, 0.96]]}, *[{**x, "repeat": [[0, 0, 1], [1080, -4, 1], [2230, -1, 1]]} for x in squelch(230, 0, 44, (280, 800), (1500, 520), 0.35)],
        role("wall", {**struck([(163, 120, 0), (342, 85, -4)], -9, 48), "repeat": [[0, 0, 1], [1080, -4, 1.04], [2230, -1, 0.97]]}), {**release(-8, 235, 400, 90)[0], "repeat": [[0, 0, 1], [1080, -5, 1.1], [2230, -1, 0.95]]}, throughout("bubbling", pockets(20, 3300, 200, 700, -13, 0, 42)[0]), steady("around", "pink", -21, bp=480, q=1.4, flow=[300, .4], uneven=[200, 10]), seconds=3.3, **WET)


# ---------------------------------------------------------------- bones in a fight, from a snap to a finishing blow

# A break is one moment. What makes it long is what follows: more breaks that run on, splinters, and wet weight that is dragged behind the blow.
BONES: dict[str, Any] = {"wet": True, "tone": (-7, -13)}
_SNAP, _CRUNCH = "twig snap|twig stick|twig crunch", "twig crunch|twig snap"


def trail(name: str, query: str, count: int, over: float, db: float, at: float, speed: tuple[float, float], fade: float = 8, bend: float = 1.0, **shaping: Any) -> list[Layer]:
    """The same kind of recording again and again, each another one, softer and overlapping, so that a blow smears. `bend` above 1 starts dense and thins out."""
    return [real(f"{name}_{i + 1}", query, db - fade * i / max(1, count - 1), at + over * (i / max(1, count - 1)) ** bend, speed, align=True, loose=i > 0, **shaping) for i in range(count)]


def smear(ms: float, db: float = -6, at: float = 20, lo: float = 420, hi: float = 1500, top: float = 0.12) -> list[Layer]:
    """Wet weight that is dragged along behind a blow, in uneven jerks."""
    return [role("squelch_drag", noise("pink", (0, 1, 1, 1), db, at, bp=move((0, hi), (ms * 0.35, hi * 0.6), (ms, lo)), q=1.9, flow=[60, 0.45], uneven=[38, 18], swell=swell(ms, top, 0.45, 0.45), drive=0.35)),
            role("drag_grit", noise("pink", (0, 1, 1, 1), db - 7, at, bp=move((0, 3200), (ms, 1300)), q=1.3, gate=[4, 24], uneven=[26, 16], swell=swell(ms, top, 0.4, 0.4), drive=0.4))]


layered("bone_snap", "a small bone that snaps", "",
        real("snap_real", _SNAP, 0, 0, (0.95, 1.25), {"snap": 7, "fracture": 4}, length=110, out=40, align=True, hp=450), slime(1, 0, -13, 6, (1.0, 1.3))[0], tick(-3, 0, 5, 2200), rings([(1480, 18, 0), (3120, 12, -3)], -1, 1, "snap"), mass(230, 120, 45, -10, 0), cracks(3, 40, 2300, -7, 6, 5, "fracture"), versions=6, **BONES)
layered("bone_chop", "an axe that goes through bone", "",
        real("snap_real", _SNAP, 0, 0, (0.6, 0.8), {"snap": 6, "fracture": 4}, length=230, out=80, align=True, hp=220), real("flesh", "flesh", -3, 0, (0.7, 0.9), align=True), real("wood", "wood hit", -8, 0, (0.7, 0.9), length=140, out=80, align=True, lp=1800),
        slime(2, 80, -5, 14, (0.6, 0.85)), rush(90, 2600, 900, -12, -85), tick(-1, 0, 12, 1600), rings([(520, 42, 0), (1260, 28, -3), (2850, 14, -7)], 0, 1, "snap"), mass(165, 62, 130, -4, 0, drive=0.45), cracks(8, 130, 1500, -4, 8, 9, "fracture"), smear(210, -10, 25), drops(3, 160, -18, 90), versions=5, **BONES)
layered("rib_crush", "a mace that crushes ribs", "",
        real("snap_real", _SNAP, -2, 0, (0.55, 0.75), {"snap": 6, "fracture": 4}, length=260, out=100, align=True, hp=200), real("cloth", "cloth heavy", -9, 0, (0.55, 0.75), align=True, hp=110), trail("rib", _CRUNCH, 6, 560, 1, 45, (0.6, 0.95), 7, 1.2, length=190, out=90, hp=280),
        slime(2, 150, -7, 40, (0.5, 0.75)), tap(180, 1400, 40, -3, 0, 2), mass(138, 60, 150, -9, 0, drive=0.5), rings([(390, 60, 0), (870, 40, -3), (1900, 20, -8)], -3, 2, "snap"), cracks(20, 600, 1250, 0, 20, 12, "fracture"), smear(620, -6, 40, 340, 1200), versions=5, **BONES)
layered("skull_split", "a skull that splits", "",
        real("snap_real", _SNAP, 0, 0, (0.5, 0.65), {"snap": 3, "fracture": 4}, length=240, out=90, align=True, hp=180), real("shell", "wood hit", -4, 0, (0.8, 1.05), length=200, out=120, align=True, lp=2600), trail("piece", _CRUNCH, 3, 170, -7, 70, (0.7, 1.0), 6, 1, length=130, out=60, hp=350),
        slime(3, 260, -3, 35, (0.45, 0.7), 6), tick(-2, 0, 9, 1700), rings([(310, 85, 0), (745, 60, -2), (1390, 34, -5), (2700, 16, -9)], 1, 0, "hollow"), mass(150, 70, 120, -5, 0, drive=0.4), cracks(7, 150, 1700, -5, 5, 9, "fracture"), squelch(300, -7, 45, (300, 760), (1300, 480), 0.2), drops(6, 320, -16, 160), versions=5, **BONES)
layered("bone_splinter", "a long bone that splinters", "",
        real("bend", "twig stick|twig crunch", -10, -230, (0.4, 0.55), length=240, out=60, into=80, hp=250, lp=3500), real("snap_real", _SNAP, 0, 0, (0.7, 0.9), {"snap": 6, "fracture": 3}, length=260, out=90, align=True, hp=280), trail("splinter", _CRUNCH, 6, 520, -4, 60, (0.85, 1.35), 13, 1.5, length=140, out=70, hp=600),
        role("creak", noise("pink", (0, 1, 1, 1), -11, -240, bp=move((0, 520), (230, 1300)), q=6, gate=[5, 24], swell=swell(240, 0.9, 0.96, 0.9), drive=0.35)), tick(-3, 0, 8, 2000), rings([(690, 40, 0), (1720, 28, -2), (3650, 14, -6)], 0, 0, "snap"), mass(185, 80, 95, -7, 0),
        cracks(24, 560, 2500, -8, 15, 6, "fracture", fade=12), slime(2, 200, -9, 60, (0.7, 1.0)), smear(300, -15, 40, 600, 1900), versions=5, **BONES)
layered("spine_crackle", "a spine that breaks joint by joint", "",
        trail("joint", _SNAP, 8, 900, -5, 0, (0.6, 1.0), -4, 0.8, length=130, out=60, hp=260), real("last", _SNAP, 2, 1010, (0.5, 0.65), length=300, out=120, align=True, hp=180), slime(4, 820, -7, 60, (0.45, 0.7), -2, 3), tick(-8, 0, 8),
        role("snap", {**rings([(610, 34, 0), (1490, 24, -3), (3100, 12, -7)], -6, 0), "repeat": [[0, -3, 1.1], [190, -4, 0.96], [350, -2, 1.05], [520, -3, 0.9], [660, -1, 1], [800, -2, 0.93], [1012, 3, 0.74]]}), role("twist", noise("pink", (0, 1, 1, 1), -10, 0, bp=move((0, 480), (1000, 1100)), q=3.5, gate=[8, 40], uneven=[60, 16], swell=swell(1010, 0.9, 0.96, 0.8), drive=0.3)),
        cracks(18, 900, 1800, -10, 20, 7, "fracture", fade=0, thin=0.8), mass(150, 62, 150, -4, 1010, name="mass_end"), smear(320, -9, 1025, 320, 1100), versions=5, **BONES)
layered("limb_sever", "a sword that takes off a limb", "",
        rush(150, 1100, 4200, -8, -140, 0.85), real("rip", "paper crumples|cloth", -7, 0, (0.55, 0.75), length=260, out=140, align=True, hp=500, lp=5500, drive=0.35), real("snap_real", _SNAP, 0, 26, (0.65, 0.85), {"snap": 6, "fracture": 4}, length=220, out=80, align=True, hp=240), real("flesh", "flesh", -3, 3, (0.75, 0.95), align=True),
        slime(3, 330, -3, 45, (0.5, 0.85), 7), tick(-2, 0, 14, 2400), rings([(760, 34, 0), (1840, 22, -3), (3900, 12, -7)], -2, 26, "snap"), mass(170, 68, 120, -6, 24), cracks(7, 90, 1700, -6, 30, 8, "fracture"), smear(480, -8, 40, 380, 2000), role("jet", noise("pink", (12, 330, 0, 20), -12, 110, bp=move((0, 1900), (330, 800)), q=1.1, uneven=[18, 16])), drops(13, 600, -13, 200), versions=5, **BONES)
layered("bone_grind", "a blade that is twisted in bone", "",
        real("first", _SNAP, -6, 0, (0.55, 0.7), length=170, out=80, align=True, hp=220), trail("tooth", _CRUNCH, 9, 1250, -4, 90, (0.42, 0.7), -3, 1, length=210, out=110, into=20, hp=240, lp=5200), real("end", _SNAP, 0, 1420, (0.6, 0.8), length=260, out=100, align=True, hp=220), slime(4, 1150, -8, 130, (0.42, 0.62), 0, 2),
        role("grind", noise("pink", (0, 1, 1, 1), -3, 30, bp=move((0, 900), (420, 1700), (800, 1000), (1390, 2100)), q=2.8, gate=[9, 38], uneven=[55, 20], swell=move((0, 0), (90, .8), (420, 1), (620, .3), (900, .85), (1370, 1), (1400, 0)), drive=0.5)),
        role("grind_low", noise("pink", (0, 1, 1, 1), -4, 30, bp=move((0, 260), (420, 420), (800, 280), (1390, 460)), q=2.4, gate=[14, 46], uneven=[70, 16], swell=move((0, 0), (90, .8), (420, 1), (620, .35), (900, .85), (1370, 1), (1400, 0)), drive=0.4)), cracks(26, 1350, 1600, -7, 60, 8, "fracture", fade=0, thin=1),
        rings([(560, 40, 0), (1330, 26, -3)], -3, 1420, "snap"), mass(160, 70, 130, -5, 1420, name="mass_end"), smear(260, -10, 1435, 350, 1200), versions=4, **BONES)
layered("bone_smear", "a blow that crushes bone and drags through", "",
        real("snap_real", _SNAP, 0, 0, (0.48, 0.62), {"snap": 6, "fracture": 3}, length=330, out=140, align=True, hp=170), real("flesh", "flesh", -3, 0, (0.55, 0.75), align=True), trail("run", _CRUNCH, 8, 1050, -2, 50, (0.42, 0.75), 12, 1.25, length=250, out=150, into=10, hp=220, lp=6000), slime(4, 1150, -2, 60, (0.4, 0.6), 7, 5),
        tap(260, 1900, 26, -3, 0, 1), rings([(450, 55, 0), (1080, 36, -3), (2350, 18, -8)], -2, 0, "snap"), mass(150, 46, 240, -3, 0, drive=0.5), cracks(34, 1150, 1350, -6, 15, 11, "fracture", fade=13), smear(1300, -3, 25, 280, 1500, 0.08), pockets(8, 900, 240, 800, -13, 250, 40), drops(6, 500, -17, 1000), versions=4, **BONES)
layered("bone_finisher", "a finishing blow: crack, crunch, tear and fall", "",
        rush(210, 420, 2100, -8, -200, 0.88), real("snap_real", _SNAP, 0, 0, (0.5, 0.65), {"fracture": 3}, length=280, out=110, align=True, hp=180), real("flesh", "flesh", -3, 0, (0.6, 0.8), align=True), trail("run", _CRUNCH, 5, 520, -4, 70, (0.5, 0.85), 7, 1.1, length=210, out=110, hp=240), real("second", _SNAP, -1, 760, (0.6, 0.75), length=250, out=100, align=True, hp=220),
        slime(4, 900, -3, 90, (0.42, 0.7), 4, 4), role("rip", noise("pink", (0, 1, 1, 1), -6, 330, bp=move((0, 900), (430, 2300)), q=1.8, gate=[4, 20], uneven=[30, 16], swell=swell(440, 0.9, 0.96, 0.9), drive=0.4)), {**mass(140, 48, 200, -2, 0, drive=0.5), "repeat": [[0, 0, 1], [760, -4, 1.1]]},
        cracks(22, 850, 1500, -6, 20, 10, "fracture", fade=6), smear(620, -7, 780, 280, 1300), real("cloth", "cloth heavy", -5, 1390, (0.5, 0.7), align=True, loose=True), mass(92, 44, 230, -5, 1385, name="mass_body"), tap(150, 900, 80, -8, 1385, 5, "body"), smear(700, -10, 1400, 260, 900)[0] | {"id": "squelch_end"}, drops(9, 1000, -15, 1100), versions=4, **{**BONES, "tone": (-6, -14)})


# ---------------------------------------------------------------- bows, crossbows and other things that throw

# No free recording of a bow was found, so real wood, cloth, metal and flesh lead, and the string and the flight are made here.
LIGHT: dict[str, Any] = {"tone": (-9, -16)}
_LIMBS = "wood hit|wood small"


def twang(db: float = -5, at: float = 0, begin: float = 165, ms: float = 70) -> list[Layer]:
    """A bowstring that is stopped short: a slap and a shiver, too brief to be a note."""
    return [role("string", tone("saw", fall(begin, begin * 0.62, ms), (0.4, ms, 0, 8), db, at, hp=220, lp=3200, drift=[9, 4], drive=0.35)), role("slap", noise("white", (0.2, 14, 0, 3), db + 2, at, bp=1500, q=0.9, drive=0.35))]


def flight(ms: float, db: float = -4, at: float = 12, begin: float = 1300, end: float = 4200, top: float = 0.2) -> list[Layer]:
    """An arrow in the air: thin wind, and feathers that flutter."""
    return [role("flight", noise("pink", (0, 1, 1, 1), db, at, bp=move((0, begin), (ms, end)), q=1.6, uneven=[24, 10], swell=swell(ms, top, 0.5, 0.35))),
            role("feathers", {**noise("white", (0, 1, 1, 1), db - 9, at, bp=3600, q=1.2, gate=[5, 11], swell=swell(ms, top, 0.5, 0.35))})]


def rattle(name: str, low: float, high: float, ms: float, db: float, at: float = 0, **more: Any) -> list[Layer]:
    """Metal that is struck, without a note."""
    return [role(f"{name}_{i + 1}", x) for i, x in enumerate(clatter(low, high, ms, db - 4, at, **more))]


def quiver(db: float = -9, at: float = 4, ms: float = 330, hz: float = 31) -> Layer:
    """The shaft that trembles after it has struck."""
    return role("shaft", tone("pulse", fall(hz * 1.25, hz, ms * 0.5), (1, ms, 0, 20), db, at, width=0.2, hp=330, lp=2600, drive=0.3))


layered("bow_draw", "a bow that is drawn", "", real("wood", "twig stick|twig crunch", -4, 60, (0.36, 0.5), {"creak": 3}, length=420, out=160, into=60, hp=250, lp=4200), real("wood_two", "twig stick|twig crunch", -7, 420, (0.4, 0.55), length=380, out=160, into=50, hp=280, lp=4500, loose=True), real("sleeve", "cloth", -8, 0, (0.75, 0.95), length=520, out=200, into=40, hp=300),
        role("creak", noise("pink", (0, 1, 1, 1), -2, 20, bp=move((0, 420), (850, 980)), q=6, gate=[7, 42], uneven=[70, 18], swell=swell(880, 0.75, 0.88, 0.8), drive=0.35)), role("tension", noise("pink", (0, 1, 1, 1), -12, 60, bp=move((0, 1300), (820, 2300)), q=4, gate=[4, 27], swell=swell(830, 0.85, 0.94, 0.8))), rub(700, 350, 1700, -15, 0, (45, 14), 0.4, "leather"), versions=5, **LIGHT)
layered("bow_loose", "a longbow that looses an arrow", "", real("limbs", _LIMBS, 0, 0, (0.75, 1.0), {"knock": 6}, length=170, out=90, align=True, hp=170), real("sleeve", "cloth", -11, 8, (0.95, 1.2), length=160, out=90, align=True, hp=500), real("air", "whoosh swing", -10, 5, (1.3, 1.7), length=300, out=180, hp=700), twang(-3), rings([(270, 34, 0), (610, 22, -3), (1240, 12, -7)], -3, 1, "knock"), mass(160, 85, 60, -9, 0), flight(330, -3), versions=6, **LIGHT)
layered("bow_draw_shot", "a bow that is drawn, held and loosed", "", real("wood", "twig stick|twig crunch", -7, 40, (0.36, 0.5), {"creak": 3}, length=420, out=160, into=60, hp=250, lp=4200), real("sleeve", "cloth", -12, 0, (0.75, 0.95), length=480, out=200, into=40, hp=300), role("creak", noise("pink", (0, 1, 1, 1), -7, 20, bp=move((0, 420), (700, 980)), q=6, gate=[7, 42], uneven=[70, 18], swell=swell(760, 0.8, 0.9, 0.7), drive=0.35)),
        real("limbs", _LIMBS, 1, 1080, (0.75, 1.0), {"knock": 6}, length=170, out=90, align=True, hp=170), twang(-1, 1080), rings([(270, 34, 0), (610, 22, -3), (1240, 12, -7)], -2, 1081, "knock"), mass(160, 85, 60, -8, 1080), flight(360, -2, 1092), versions=5, **LIGHT)
layered("crossbow_shot", "a crossbow that shoots", "", real("latch", "metal tools", -7, -14, (1.1, 1.5), {"click": 5}, length=80, out=40, align=True, hp=900), real("stock", _LIMBS, 0, 0, (0.55, 0.75), {"knock": 5}, length=230, out=120, align=True, hp=110), real("prod", "metal clamour", -14, 2, (0.5, 0.65), length=150, out=90, align=True, hp=350, lp=3500),
        tick(-7, -16, 4, 2600, "click"), twang(-2, 0, 125, 55), rings([(205, 46, 0), (470, 30, -2), (1010, 15, -6)], -1, 1, "knock"), mass(170, 66, 95, -5, 0, drive=0.4), flight(240, -4, 8, 1900, 5200, 0.12), versions=6, tone=(-8, -15))
layered("crossbow_load", "a crossbow that is wound and loaded", "", real("handle", "metal tools", -12, 20, (0.9, 1.2), length=160, out=80, align=True, hp=500), real("wood", "twig stick|twig crunch", -10, 200, (0.36, 0.5), {"creak": 3}, length=520, out=200, into=80, hp=250, lp=4000), real("lock", "metal tools", -2, 1270, (0.75, 0.95), {"catch": 5}, length=150, out=80, align=True, hp=350), real("bolt", _LIMBS, -9, 1640, (1.3, 1.6), length=110, out=60, align=True, hp=600),
        rattle("ratchet", 1500, 5200, 20, -5, 90, repeat=[[round(118 * i + 9 * (-1) ** (i * 5 % 3), 1), round(-3 * (i % 2) + i * 0.3, 1), round(0.9 + 0.025 * i, 3)] for i in range(10)]), role("pawl", {**struck([(620, 16, 0), (1430, 10, -3)], -9, 92), "repeat": [[round(118 * i + 9 * (-1) ** (i * 5 % 3), 1), round(-2 * (i % 2), 1), round(0.95 + 0.02 * i, 3)] for i in range(10)]}),
        role("creak", noise("pink", (0, 1, 1, 1), -11, 120, bp=move((0, 380), (1080, 900)), q=5.5, gate=[8, 50], swell=swell(1130, 0.85, 0.94, 0.8), drive=0.35)), rattle("catch", 700, 3800, 32, -3, 1270), mass(190, 100, 50, -10, 1270), rub(210, 600, 2400, -13, 1500, (20, 14), 0.5, "slide"), tap(700, 2600, 14, -10, 1640, 1, "seat"), versions=4, **LIGHT)
layered("arrow_nock", "an arrow that is put on the string", "", real("wood", _LIMBS, -4, 90, (1.5, 1.9), {"click": 4}, length=80, out=40, align=True, hp=800), real("sleeve", "cloth", -9, 0, (0.95, 1.2), length=180, out=90, into=20, hp=500), rub(95, 900, 3200, -9, 0, (12, 14), 0.6, "slide"), tick(-3, 90, 5, 2100, "click"), rings([(880, 16, 0), (1990, 10, -4)], -4, 90, "snap"), role("string", tone("saw", 190, (0.5, 38, 0, 6), -13, 97, hp=300, lp=2200, drift=[8, 3])), versions=5, **LIGHT)
layered("arrow_quiver", "an arrow that is pulled from a quiver", "", real("sleeve", "cloth", -5, 0, (0.85, 1.1), {"leather": 3}, length=330, out=140, into=30, hp=300), real("shaft_real", "twig crunch", -13, 40, (1.1, 1.4), length=200, out=100, hp=700), rub(270, 700, 2600, -4, 15, (18, 14), 0.55, "slide"), rub(300, 250, 1100, -11, 0, (34, 14), 0.4, "leather"), role("shafts", grains(struck([(930, 15, 0), (2050, 9, -4)]), 6, 230, spread=9)) | {"db": -9, "at": 20}, role("free", noise("pink", (0, 1, 1, 1), -10, 250, bp=move((0, 1500), (110, 3400)), q=1.5, swell=swell(110, 0.3))), versions=5, **LIGHT)
layered("arrow_pass", "an arrow that flies past", "", real("air", "whoosh swing", -7, 60, (1.5, 2.0), {"flight": 2}, length=300, out=170, into=60, hp=800), role("flight", noise("pink", (0, 1, 1, 1), 0, 0, bp=move((0, 3100), (190, 2900), (270, 1700), (480, 1250)), q=2.2, uneven=[20, 9], swell=move((0, 0), (110, .16), (190, .8), (215, 1), (260, .6), (350, .15), (480, 0)))),
        role("hiss", noise("white", (0, 1, 1, 1), -9, 0, hp=4200, lp=11000, swell=move((0, 0), (170, .3), (210, 1), (250, .4), (380, 0)))), role("feathers", tone("pulse", move((0, 96), (190, 92), (260, 66), (450, 58)), (0, 1, 1, 1), -13, 0, width=0.25, hp=700, lp=4200, drift=[12, 4], swell=move((0, 0), (170, .5), (215, 1), (280, .4), (450, 0)))), versions=6, tone=(-20, -9))
layered("arrow_volley", "many archers who loose together", "", [real(f"limbs_{i + 1}", _LIMBS, -5 - (i % 3) * 2, 25 + 62 * i, (0.75, 1.15), length=150, out=80, align=True, loose=True, hp=220) for i in range(6)], real("cloth", "cloth heavy", -12, 60, (0.8, 1.0), align=True), role("strings", grains(tone("saw", fall(160, 100, 60), (0.4, 60, 0, 8), 0, 0, hp=240, lp=2800, drive=0.35), 22, 420, low=0.75, high=1.3, spread=11)) | {"db": -5, "at": 0},
        role("slaps", grains(noise("white", (0.2, 13, 0, 3), 0, 0, bp=1500, q=0.9, drive=0.3), 24, 420, low=0.7, high=1.5, spread=11)) | {"db": -4, "at": 0}, role("arrows", grains(noise("pink", (60, 260, 0, 60), 0, 0, bp=move((0, 1500), (320, 3800)), q=1.8), 20, 620, low=0.75, high=1.35, spread=9)) | {"db": -4, "at": 60}, role("cloud", noise("pink", (0, 1, 1, 1), -8, 120, bp=move((0, 1200), (1500, 2600)), q=0.9, uneven=[60, 10], swell=swell(1500, 0.3, 0.55, 0.4))), mass(140, 80, 90, -12, 10), versions=4, tone=(-10, -13))
layered("arrow_rain", "arrows that come down all around", "", [real(f"hit_{i + 1}", ("wood hit", "footstep hard|footstep grassy", "wood small|wood hit", "footstep hard|footstep grassy", "cloth heavy")[i % 5], -2 - (i * 5 % 4) * 2, 330 + 175 * i + 60 * (i * 3 % 4), (0.9, 1.3), length=190, out=110, align=True, loose=True, hp=150) for i in range(10)],
        role("falling", grains(noise("pink", (110, 120, 0, 25), 0, 0, bp=move((0, 3700), (240, 2100)), q=2.2), 26, 2000, low=0.75, high=1.3, spread=11)) | {"db": -4, "at": 0}, role("points", grains(noise("white", (0.2, 12, 0, 3), 0, 0, bp=1700, q=1, drive=0.3), 30, 2050, low=0.5, high=1.5, spread=12)) | {"db": -4, "at": 260}, role("thuds", grains(tone("triangle", fall(190, 90, 40), (0.6, 55, 0, 8), 0, 0, lp=800, drive=0.3), 24, 2050, low=0.75, high=1.35, spread=11)) | {"db": -6, "at": 262},
        role("shafts", grains(tone("pulse", fall(40, 31, 90), (1, 170, 0, 15), 0, 0, width=0.2, hp=330, lp=2400), 9, 2000, low=0.85, high=1.2, spread=9)) | {"db": -13, "at": 270}, versions=4, tone=(-9, -14))
layered("arrow_flesh", "an arrow that hits a body", "", real("flesh", "flesh", -4, 0, (0.95, 1.25), {"squelch": 2}, align=True, lp=6000), real("cloth", "cloth heavy|cloth", -9, 0, (0.8, 1.05), length=170, out=100, align=True), slime(1, 0, -7, 8, (0.85, 1.15))[0], rush(70, 2400, 4200, -11, -72, 0.85), tick(-7, 0, 6, 1900), tap(420, 1900, 34, -6, 0, 1.5, "bite"), mass(165, 82, 110, -1, 1, drive=0.5), squelch(120, -4, 4, (420, 900), (1700, 750)), quiver(-16, 6, 170, 36), drops(2, 140, -20, 60), versions=6, wet=True, tone=(-7, -14))
layered("arrow_wood", "an arrow that hits wood", "", real("wood", "wood hit", 0, 0, (0.95, 1.25), {"knock": 6}, length=210, out=110, align=True, hp=160), real("splinter", "twig snap|twig crunch", -10, 1, (1.2, 1.6), length=80, out=40, align=True, hp=900), rush(70, 2400, 4200, -13, -72, 0.85), tick(-6, 0, 7, 2000), rings([(335, 48, 0), (760, 30, -2), (1580, 16, -6)], -1, 0, "knock"), mass(190, 95, 65, -6, 0), quiver(-7), versions=6, **LIGHT)
layered("arrow_shield", "an arrow that hits a shield", "", real("wood", "wood hit", 0, 0, (0.65, 0.85), {"knock": 5}, length=260, out=140, align=True, hp=120), real("rim", "metal clamour", -13, 2, (0.8, 1.05), length=220, out=140, align=True, hp=700), rush(65, 2400, 4200, -13, -68, 0.85), tick(-10, 0, 9, 2000), rings([(215, 95, 0), (490, 60, -2), (980, 28, -6)], -9, 1, "knock"), role("knock_board", noise("pink", (1, 120, 0, 12), 0, 0, bp=fall(620, 380, 60), q=1.6, drive=0.45)), mass(160, 82, 150, -2, 0, drive=0.5), rattle("rattle", 900, 4200, 45, -14, 3), quiver(-10, 5, 260, 28), versions=6, tone=(-8, -15))
layered("arrow_armor", "an arrow that glances off armor", "", real("plate", "metal clamour", 0, 0, (0.95, 1.3), {"clank": 6}, length=300, out=200, align=True, hp=380), real("mail", "chainmail", -9, 6, (0.95, 1.2), length=200, out=120, align=True, hp=500), rush(65, 2400, 4200, -13, -68, 0.85), tick(-2, 0, 5, 3000), rattle("clank", 1100, 7000, 75, -2, 0), mass(210, 110, 45, -11, 0), role("away", noise("pink", (0, 1, 1, 1), -11, 14, bp=move((0, 4300), (260, 1900)), q=2.4, gate=[5, 22], swell=swell(260, 0.12))), role("fall", grains(struck([(760, 18, 0), (1720, 11, -4)]), 3, 130, spread=7, fade=5)) | {"db": -17, "at": 330}, versions=6, tone=(-14, -9))
layered("arrow_ground", "an arrow that sticks in the ground", "", real("earth", "footstep hard|footstep grassy", 0, 0, (0.75, 1.0), {"grit": 3}, length=180, out=110, align=True, hp=110), rush(70, 2400, 4200, -11, -72, 0.85), tap(260, 1500, 30, -3, 0, 1.2), mass(170, 82, 75, -5, 0), role("grit", grains(noise("white", (0.2, 7, 0, 2), 0, 0, bp=2300, q=1.2), 9, 90, spread=10, thin=1.4, fade=8)) | {"db": -10, "at": 4}, quiver(-9, 5, 240, 29), versions=6, tone=(-8, -15))
layered("arrow_pull", "an arrow that is pulled out of a body", "", real("flesh", "flesh", -3, 330, (0.7, 0.9), align=True), slime(3, 270, -3, 30, (0.5, 0.75), -3, 5), real("cloth", "cloth", -13, 0, (0.8, 1.0), length=300, out=130, into=30, hp=300), stretch(330, 500, 1500, -4, 0, 0.94), rub(320, 500, 1500, -14, 0, (22, 16), 0.8, "strain"), squelch(150, -3, 325, (420, 950), (1700, 700)), release(-4, 322, 430, 95), drops(6, 300, -14, 380), versions=5, **WET)
layered("ballista_shot", "a ballista that shoots", "", real("frame", "timber log|wood hit", 0, 0, (0.5, 0.7), {"knock": 4}, length=420, out=240, align=True, hp=60), real("limbs", "wood hit", -3, 4, (0.45, 0.6), length=260, out=140, align=True, hp=90), real("iron", "metal clamour", -9, -12, (0.5, 0.65), length=240, out=150, align=True, hp=250), twang(-2, 0, 82, 130), rings([(118, 120, 0), (265, 80, -2), (590, 40, -6)], 0, 1, "knock"), mass(105, 46, 210, -4, 0, drive=0.5), role("rope", noise("pink", (1, 130, 0, 15), -8, 5, bp=700, q=1.4, uneven=[14, 16])), flight(560, -4, 14, 700, 2300, 0.18), cracks(6, 260, 1100, -14, 60, 9, "settle"), versions=4, tone=(-6, -18))
layered("catapult_throw", "a catapult that throws", "", real("release_real", "metal clamour", -9, 0, (0.5, 0.65), length=200, out=120, align=True, hp=300), real("creak_real", "twig stick|twig crunch", -7, 40, (0.32, 0.42), {"creak": 3}, length=380, out=160, into=40, hp=160, lp=3200), real("stop", "timber log|wood hit", 1, 430, (0.45, 0.62), {"knock": 4}, length=480, out=280, align=True, hp=55), real("shake", "timber log|wood hit", -9, 640, (0.6, 0.8), length=300, out=200, align=True, loose=True, hp=90),
        role("creak", noise("pink", (0, 1, 1, 1), -7, 10, bp=move((0, 260), (420, 640)), q=5, gate=[10, 44], swell=swell(430, 0.7, 0.9, 0.8), drive=0.35)), rush(430, 240, 900, -4, 20, 0.88, "arm"), rings([(92, 150, 0), (205, 95, -2), (470, 45, -6)], 0, 431, "knock"), mass(98, 43, 260, -3, 430, drive=0.5), role("rope", noise("pink", (1, 120, 0, 15), -8, 436, bp=620, q=1.4, uneven=[14, 16])), role("load", noise("pink", (0, 1, 1, 1), -8, 450, bp=move((0, 700), (650, 300)), q=1.2, uneven=[40, 10], swell=swell(650, 0.15))), cracks(8, 380, 1000, -14, 520, 9, "settle"), versions=4, tone=(-6, -19))
layered("blade_throw", "a knife or an axe that is thrown", "", [real(f"air_{i + 1}", "whoosh swing", -4 - 2 * i, 105 * i, (1.35, 1.7), {"turn": 3} if i == 0 else None, length=130, out=70, into=15, loose=i > 0, hp=450) for i in range(3)], real("sleeve", "cloth", -13, 0, (1.0, 1.25), length=150, out=80, hp=400), role("turn", {**noise("pink", (0, 1, 1, 1), 0, 10, bp=move((0, 1100), (45, 2500), (95, 900)), q=1.6, swell=swell(95, 0.45, 0.7, 0.4)), "repeat": [[0, 0, 1], [104, -2, 1.08], [206, -5, 1.15], [306, -9, 1.22]]}), role("edge", {**noise("white", (0, 1, 1, 1), -10, 30, bp=5200, q=2, swell=swell(60, 0.4)), "repeat": [[0, 0, 1], [104, -2, 1], [206, -5, 1], [306, -9, 1]]}), versions=6, tone=(-14, -12))
layered("sling_throw", "a sling that is swung and lets go", "", [real(f"air_{i + 1}", "whoosh swing", -9 + 2 * i, [0, 290, 540, 750][i], (0.95 + 0.12 * i, 1.1 + 0.12 * i), {"swing": 3} if i == 0 else None, length=220, out=110, into=40, loose=i > 0, hp=250) for i in range(4)], role("swing", {**noise("pink", (0, 1, 1, 1), -4, 0, bp=move((0, 500), (90, 1150), (190, 480)), q=1.8, swell=swell(190, 0.48, 0.7, 0.45)), "repeat": [[0, -5, 0.9], [290, -3, 1], [540, -1, 1.12], [750, 0, 1.25]]}),
        role("snap", noise("white", (0.2, 12, 0, 3), -3, 905, bp=1900, q=1.1, drive=0.35)), role("strap", noise("pink", (1, 45, 0, 6), -7, 906, bp=800, q=1.2)), flight(300, -5, 915, 1700, 3400), versions=5, tone=(-12, -14))


# ---------------------------------------------------------------- words for the stuff itself

# Wetness, thickness and stickiness are different things, so each has its own words, and each its own layers.
STUFF: dict[str, tuple[str, str]] = {
    "thick": (r"thick(?:er)?|viscous|dense[r]?|syrupy", r"thin(?:ner)?|runn(?:y|ier)|watery"), "sticky": (r"stick(?:y|ier)|gluey|tacky|adhesive|gooe(?:y|ier)", r"slipper(?:y|ier)"),
    "bubbly": (r"bubbl(?:y|ier)|gassy|gurgl(?:y|ier)", ""), "wet": (r"wet(?:ter)?|juic(?:y|ier)|dripping|soaked|drenched|slim(?:y|ier)", r"dr(?:y|ier)"),
    "springy": (r"springy|bounc(?:y|ier)|rubbery|elastic|wobbl(?:y|ier)", "")}
_STUFF = [(name, side, re.compile(rf"\b(?:(less|not so|not as|much|far|very|a lot|way|more|even) )?(?:{words})\b")) for name, sides in STUFF.items() for side, words in zip((1, -1), sides) if words]


def stuff(words: str) -> tuple[dict[str, int], str]:
    """How thick, sticky, bubbly, wet and springy it should be, from -2 to 2, and the words that are left."""
    found = dict.fromkeys(STUFF, 0)
    for name, side, pattern in _STUFF:
        for m in pattern.finditer(words):
            much = {"less": -1, "not so": -1, "not as": -1, "much": 2, "far": 2, "very": 2, "a lot": 2, "way": 2}.get(m[1] or "", 1)
            found[name] = max(-2, min(2, found[name] + side * much))
        words = pattern.sub(" ", words)
    return found, " ".join(words.split())


def _of(layer: Layer, *names: str) -> bool:
    return layer["id"].startswith(names)


def _mixed(layers: list[Layer], how: dict[str, int]) -> list[Layer]:
    """Change what the stuff is made of. Each quality has layers of its own, so that sticky is not only louder."""
    thick, sticky, bubbly, wet, springy = (how[k] for k in STUFF)
    for x in layers:
        if thick:
            slow = 1.3 ** thick
            x["at"] = x["at"] * slow if x["at"] > 0 else x["at"]
            if "real" in x:
                x["speed"] = tuple(max(0.3, s / slow**0.7) for s in x["speed"])
            elif not x.get("steady"):
                _slower(x, slow)
            for key in ("bp", "lp"):
                if key in x and _of(x, "squelch", "stretch", "drops", "pockets", "flow", "friction", "slip", "ribbon"):
                    x[key] = _times(x[key], 0.84**thick)
        if "grains" in x:
            many = 1.6**bubbly if _of(x, "pockets", "small", "large", "gurgles", "bubbling") else 1.6**wet * 0.7**thick if _of(x, "drops") else 1
            x["grains"]["count"] = max(1, round(x["grains"]["count"] * many))
        x["db"] += (4 * sticky * _of(x, "stretch", "strain", "slip", "ribbon") + 3 * sticky * _of(x, "release", "seal") + 3.5 * bubbly * _of(x, "pockets", "small", "large", "gurgles", "bubbling")
                    + (3 if wet > 0 else 7) * wet * _of(x, "squelch", "drops", "splash", "spray", "slime", "friction", "flow") + 5 * springy * _of(x, "rebound", "wobble", "wall", "mass"))
    if springy > 0 and not any(_of(x, "rebound", "wobble") for x in layers) and not any(x.get("steady") for x in layers):
        layers.append(role("rebound", {**tone("triangle", move((0, 125), (55, 195), (120, 118)), (8, 120, 0, 12), -9 + 3 * springy, 95, lp=800, drive=0.25), "repeat": [[0, 0, 1], [105, -5, 1.07], [198, -11, 1.12]]}))
    return layers


def _times(value: Any, by: float) -> Any:
    return [[p[0], round(p[1] * by, 3)] for p in value] if isinstance(value, list) else round(value * by, 3)


def _slower(x: Layer, by: float) -> None:
    """Everything that takes time takes this much more of it."""
    for key in ("hz", "bp", "lp", "hp", "swell"):
        if isinstance(x.get(key), list):
            x[key] = [[round(p[0] * by, 2), p[1]] for p in x[key]]
    if "formants" in x:
        x["formants"] = [[[[round(p[0] * by, 2), p[1]] for p in hz] if isinstance(hz, list) else hz, q, db] for hz, q, db in x["formants"]]
    if "env" in x:
        a, d, s, r = x["env"]
        x["env"] = [round(a * by, 2), round(d * by, 2), s, r]
    if "grains" in x:
        x["grains"]["over"] = round(x["grains"]["over"] * by, 1)
    if "repeat" in x:
        x["repeat"] = [[round(ms * by, 1), db, k] for ms, db, k in x["repeat"]]


# ---------------------------------------------------------------- from the tables to a sound

def _recorded(x: Layer, bench: Bench) -> dict[str, Any] | None:
    """A layer from the library, or nothing when no recording fits. In "a+b|c" the recordings of a and b are one choice, and c is for when there are none."""
    if not (name := next((n for q in x["real"].split("|") if (n := bench.pick(q.replace("+", "|"), longer=x.get("longer", 0)))), None)):
        return None
    filters = [high(x["hp"])] if "hp" in x else []
    filters += [low(x["lp"])] if "lp" in x else []
    more: dict[str, Any] = {"speed": bench.u(*x["speed"])}
    if "length" in x:  # of what is heard, however fast it plays
        more["length"] = round(x["length"] / 1000 * more["speed"], 4)
    for key, ms in (("fade_in", "into"), ("fade_out", "out")):
        if ms in x:
            more[key] = x[ms] / 1000
    return bench.take(x["id"], name, x["db"], align=bool(x.get("align")), **more, **({"filters": filters} if filters else {}), **({"drive": x["drive"]} if "drive" in x else {}))


def build(name: str | Layered, seed: int, number: int, library: dict[str, samples.Item], words: str = "") -> dict[str, Any]:
    """One version of a sound, as the layers of an effects project. Each has other recordings, times and tones, within what the thing allows."""
    thing = LAYERED[name] if isinstance(name, str) else name
    rs = np.random.RandomState([seed, zlib.crc32(thing.name.encode()), number])
    bench, u = Bench(library, rs, []), rs.uniform
    layers = _mixed(copy.deepcopy(thing.layers), stuff(words)[0]) if thing.wet else copy.deepcopy(thing.layers)
    pace, pitch, bright, force = (1.0 if thing.loop else u(0.88, 1.14)), 2 ** (u(-1.2, 1.2) / 12), u(0.88, 1.13), u(-1, 1)
    made: list[tuple[str, float, dict[str, Any]]] = []
    back: dict[str, float] = {}
    left: set[str] = set()  # stand-ins, once the thing itself is there
    for x in (x for x in layers if "real" in x):
        if x["id"] not in left and (found := _recorded(x, bench)):
            left.update(x.get("leave", ()))
            for key, db in x["instead"].items():
                back[key] = max(back.get(key, -90), db)
            at = x["at"] * pace + (u(-14, 14) if x.get("loose") else 0)
            found["db"] = round(found["db"] + (u(-1.5, 1.5) if x.get("loose") else 0), 2)
            made.append((x["id"], at, found))
    for x in (x for x in layers if "real" not in x):
        name_, db, at = x.pop("id"), x.pop("db"), x.pop("at")
        always = x.pop("steady", False)
        if "grains" in x and not always:
            x["grains"]["count"] = max(1, round(x["grains"]["count"] * u(0.72, 1.3)))
        x = _varied(x, rs, pitch, 1.0, bright, thing.loop)
        if not always:
            _slower(x, pace)
        db += u(-1.5, 1.5) + (0.8 * force if name_ in ("mass", "contact", "release") else 0) - next((v for k, v in back.items() if name_.startswith(k)), 0)
        at = at * pace + (u(-5, 5) if at > 8 else 0)
        seconds = thing.seconds if always else min(60, max(0.012, _lasts(x)))
        if always:
            x["round"] = True
        made.append((name_, at, {"id": name_, "make": {"kind": "patch", "seconds": round(float(seconds), 4), "seed": int(rs.randint(1 << 31)), "patch": x}, "db": round(float(db), 2)}))
    first = min(0.0, *(at for _, at, _ in made))
    result, ends = [], []
    for name_, at, layer in made:
        begins = max(0.0, (at - first) / 1000)
        result.append({**layer, **({"at": round(begins, 5)} if begins > 0 else {})})
        lasts = layer["make"]["seconds"] if "make" in layer else min(layer.get("length", 60), library[layer["sample"]]["seconds"]) / layer["speed"]
        ends.append(begins + lasts)
    if thing.loop:
        return {"seconds": thing.seconds, "channels": 1, "loop": True, "layers": result}
    return {"seconds": round(min(thing.longest, max(ends)) + 0.25, 4), "channels": 1, "drive": thing.drive, "layers": result, "room": {"seconds": 0.35, "level_db": -23, "before": 0.008}}  # nothing is presented bare


def asked(text: str, other: bool = False) -> tuple[Layered, str] | None:
    """The sound that these words mean, with the words that say more about it. The longest name that fits wins, and the first of equals.

    When the words also name something `other`, a single word is not enough: a bone dragon that roars is a dragon."""
    if events.marked(text):
        return None  # a shot or a blow, with more around it
    if found := bones.asked(text) or ranged.asked(text) or shooter.asked(text):
        return LAYERED[found[0]], found[1]
    text = " ".join(text.lower().split())
    hits = [(m, x) for x in LAYERED.values() for m in x.says.finditer(text) if not other or " " in m[0]]
    if not hits:
        return None
    m, x = max(hits, key=lambda h: len(h[0][0]))
    return x, " ".join(f"{text[:m.start()]} {text[m.end():]}".split())


from . import shooter_sounds  # noqa: E402, F401, I001  (it adds its sounds to LAYERED, and is built from the parts above)
from . import takes  # noqa: E402, F401  (and this one gives some of them better recordings)
