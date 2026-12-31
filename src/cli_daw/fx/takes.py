"""Recordings of the very thing: a real bow for a bow, sheet steel for steel.

A sound in layered.py was often built from the nearest recording there was, such as a twig for the wood of a bow. Where the thing itself has been
recorded since, it leads: the stand-ins for it leave, and the made layers that did its job step back. Without these recordings nothing changes.
Their tags are words of their own, so that no other recipe finds them by accident.
"""

from __future__ import annotations

from .layered import LAYERED, Layer, real


def leads(sound: str, *takes: Layer) -> None:
    LAYERED[sound].layers[:0] = list(takes)


def take(query: str, db: float, at: float, speed: tuple[float, float], leave: str = "", back: dict[str, float] | None = None, name: str = "take", **shaping: object) -> Layer:
    """`leave` names the recordings that stood in for this one, and `back` says how far the made layers step back."""
    return real(name, query, db, at, speed, back, leave=leave.split(), align=shaping.pop("align", True), **shaping)


NEAR = (0.94, 1.07)  # these are the things themselves, so they play at nearly their own speed

# ---------------------------------------------------------------- bows and crossbows
leads("bow_draw", take("bowstring drawn", 0, 20, NEAR, "wood wood_two", {"creak": 11, "tension": 8, "leather": 5}, align=False, length=900, out=200, into=60, hp=140))
leads("bow_loose", take("bowstring release", 1, 0, NEAR, "limbs", {"string": 7, "slap": 5, "knock": 9, "mass": 2}, length=430, out=220, hp=80))
leads("bow_draw_shot", take("bowstring drawn", -4, 20, NEAR, "wood", {"creak": 10}, align=False, length=860, out=160, into=60, hp=140),
      take("bowstring release", 2, 1080, NEAR, "limbs", {"string": 7, "slap": 5, "knock": 9, "mass": 2}, "take_two", length=430, out=220, hp=80))
leads("crossbow_shot", take("crossbow release", 1, 0, NEAR, "latch stock prod", {"click": 5, "string": 6, "slap": 4, "knock": 8, "mass": 1}, length=420, out=220, hp=70))
leads("crossbow_load", take("crossbow latch|crossbow lever", -1, 1270, NEAR, "lock", {"catch": 9, "mass": 3}, length=300, out=160, hp=120),
      take("crossbow place", -7, 1520, NEAR, "bolt", {"slide": 7, "seat": 7}, "take_two", length=600, out=250, into=20, hp=200, align=False))
leads("arrow_nock", take("bowstring nock", 1, 90, NEAR, "wood", {"click": 6, "snap": 9, "string": 5}, length=330, out=170, hp=160))
leads("arrow_quiver", take("quiver take", 0, 0, NEAR, "sleeve shaft_real", {"slide": 9, "leather": 9, "shafts": 7, "free": 5}, align=False, length=620, out=200, into=15, hp=110))
leads("arrow_pass", take("arrow pass", 0, 0, NEAR, "air", {"flight": 8, "hiss": 6, "feathers": 7}, align=False, into=40, out=120, hp=180))
leads("arrow_volley", *(take("bowstring release", -2 - 2 * (i % 2), 25 + 88 * i, (0.88, 1.12), f"limbs_{i + 1}", {"strings": 3, "slaps": 2} if not i else None, f"take_{i + 1}", loose=True, length=330, out=170, hp=110) for i in range(4)))

# ---------------------------------------------------------------- where a bullet lands
leads("bullet_metal", take("steel dull knock|steel knock", 0, 0, (0.95, 1.3), "plate", {"plate_made": 4}, length=460, out=300, hp=150), take("sheet steel", -7, 3, (1.0, 1.35), "", {"scratch": 4}, "take_two", length=280, out=200, hp=400))
leads("bullet_armor", take("sheet steel|steel knock", -4, 0, (0.62, 0.82), "plate", {"ring": 4, "bulk": 1}, length=190, out=120, hp=230, lp=6500, drive=0.4))
leads("bullet_helmet", take("steel dull knock|steel knock", 0, 0, (1.05, 1.35), "shell", {"ping": 5, "hollow": 2}, length=300, out=190, hp=200))
leads("bullet_wood", take("plank knock", 0, 0, (1.0, 1.3), "wood", {"knock": 5}, length=230, out=130, hp=120), take("plank crack", -1, 2, (0.95, 1.3), "splinter", {"fibers": 4}, "take_two", length=230, out=130, hp=350))
leads("bullet_concrete", take("rock break", 0, 0, (0.75, 1.05), "stone", {"chip": 4, "fracture": 2}, length=280, out=170, hp=130), take("rock fall", -8, 80, (0.9, 1.3), "chunk", {"debris": 4}, "take_two", loose=True, length=340, out=200, hp=250))
leads("bullet_glass", take("pane shatter", 0, 0, (0.92, 1.2), "glass", {"pane": 3, "web": 5}, hp=200), take("pane shatter", -7, 95, (1.0, 1.35), "glass_two", {"shards": 4}, "take_two", loose=True, hp=500))

# ---------------------------------------------------------------- doors, walls and what breaks
leads("door_kick", take("plank knock", 1, 0, (0.6, 0.82), "wood", {"panel": 3, "bulk": 2}, length=340, out=200, hp=70, drive=0.4), take("plank crack", -4, 7, (0.75, 1.0), "", {"splinters": 5}, "take_two", length=260, out=150, hp=300))
leads("door_breach", take("plank crack", 0, 4, (0.6, 0.85), "splinter", {"fibers": 4}, length=360, out=220, hp=180), take("plank fall", -4, 200, (0.65, 0.9), "wood_two", {"panel": 3}, "take_two", loose=True, length=480, out=260, hp=110))
leads("furniture_break", take("plank crack", 0, 0, (0.65, 0.9), "crack_real", {"fibers": 4}, length=340, out=190, hp=140), take("plank fall", -4, 260, (0.8, 1.05), "wood_two", {"fall": 3}, "take_two", loose=True, length=400, out=230, hp=120))
leads("wall_collapse", *(take("rock fall" if i % 2 else "rock break|rock fall", -1.5 - 2 * (i % 2), at, (0.48, 0.78), f"stones_{i + 1}", {"debris": 2} if not i else None, f"take_{i + 1}", loose=True, hp=60) for i, at in enumerate((0, 210, 470, 690, 980))))
leads("trash_can_hit", take("sheet steel", 0, 0, (0.55, 0.78), "can", {"drum": 4}, hp=100), take("steel fall", -5, 205, (0.7, 0.95), "lid_real", {"lid": 4}, "take_two", loose=True, hp=180))
leads("vault_open", take("steel gate", 0, 0, (0.55, 0.72), "latch_real", {"latch": 4}, length=420, out=240, hp=80))
leads("metal_door_open", take("steel gate", -1, 0, (0.75, 0.95), "latch_real", {"latch": 5}, length=300, out=170, hp=120), take("hinge creak", -8, 220, (0.6, 0.8), "", {"strain": 3, "drag": 2}, "take_two", align=False, loose=True, into=40, out=120, hp=200))

# ---------------------------------------------------------------- sparks and what a person wears
leads("equipment_short", take("electric arc", -2, 42, (0.85, 1.1), "", {"arc": 5, "second": 2}, align=False, length=700, out=200, hp=300, lp=9000))
leads("electric_blast", take("electric arc", -5, 6, (0.75, 0.95), "", {"arc": 4, "second": 3}, align=False, length=900, out=350, hp=250, lp=8000))
leads("gun_holster", take("leather squeeze", -1, 10, NEAR, "", {"leather": 6}, align=False, length=420, out=170, into=20, hp=180), take("buckle", -9, 290, (1.0, 1.25), "buckle_real", {"buckle": 5}, "take_two", length=140, out=70, hp=700))
leads("tactical_gear", take("buckle", -8, 36, (0.95, 1.2), "buckle_real", {"buckle": 6}, length=190, out=100, hp=600), take("leather squeeze", -7, 60, NEAR, "", {"pouch": 3}, "take_two", align=False, length=330, out=150, into=20, hp=220))
leads("boot_mud", take("mud tread", 0, 0, (0.85, 1.05), "mud", {"sole": 2, "squelch": 1}, hp=70))
