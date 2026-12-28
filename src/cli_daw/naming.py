"""Names for the files of a game, so that each one says what it is without its folder.

  Category_Source_Action_[Material_Detail_Intensity_Distance_World_Loop]_Variant      SFX_Sword_Swing_Medieval_01.ogg
  AMB_World_Sound_Loop_Variant                                                        AMB_Medieval_Wind_Loop_01.ogg
  MUS_World_Role_Loop_Variant                                                         MUS_Medieval_Combat_Loop_01.ogg

A name without its number is the sound itself, whichever variation plays. The words come from the tables below and nowhere else, except
for a sound that no table knows, which keeps its own words.
"""

from __future__ import annotations

import re
from typing import Any

PATTERN = re.compile(r"(SFX|AMB|MUS|VO|UI|FOL)(?:_[A-Z][A-Za-z0-9]*){2,}_(?:0[1-9]|[1-9][0-9])")
LONGEST = 80  # with its ending

# What each kind of effect is: category, source, and what happens. Every recipe has a line here.
KINDS: dict[str, tuple[str, str, str]] = {
    "alarm": ("SFX", "Alarm", "Active"), "armor": ("SFX", "Armor", "Hit"), "boom": ("SFX", "Boom", "Impact"), "bow": ("SFX", "Bow", "Fire"), "city": ("AMB", "City", "Traffic"),
    "click": ("UI", "Menu", "Select"), "cloth": ("FOL", "Clothing", "Move"), "confirm": ("UI", "Menu", "Confirm"), "creature": ("SFX", "Creature", "Call"), "door": ("SFX", "Door", "Use"),
    "drop": ("SFX", "Water", "Drip"), "engine": ("SFX", "Engine", "Idle"), "error": ("UI", "Notification", "Error"), "explosion": ("SFX", "Explosion", "Blast"), "fire": ("SFX", "Fire", "Burn"),
    "foley": ("FOL", "Object", "Handle"), "footstep": ("FOL", "Footstep", "Walk"), "gunshot": ("SFX", "Gun", "Fire"), "hit": ("SFX", "Body", "Hit"), "impact": ("SFX", "Object", "Impact"),
    "laser": ("SFX", "Laser", "Fire"), "passing": ("SFX", "Vehicle", "Pass"), "pickup": ("UI", "Item", "Pickup"), "rain": ("AMB", "Weather", "Rain"), "riser": ("SFX", "Riser", "Build"),
    "sea": ("AMB", "Sea", "Waves"), "shatter": ("SFX", "Glass", "Break"), "shield": ("SFX", "EnergyShield", "Active"), "ship": ("SFX", "Spaceship", "Idle"), "spell": ("SFX", "Spell", "Cast"),
    "stream": ("AMB", "Stream", "Flow"), "sword": ("SFX", "Sword", "Impact"), "thunder": ("AMB", "Weather", "Thunder"), "voice": ("VO", "Person", "Shout"), "whoosh": ("SFX", "Air", "Whoosh"),
    "wind": ("AMB", "Weather", "Wind"), "woods": ("AMB", "Forest", "Birds")}
# A kind and a detail that together are something of their own.
PAIRS: dict[tuple[str, str], tuple[str, str, str]] = {("whoosh", "sword"): ("SFX", "Sword", "Swing"), ("bow", "hit"): ("SFX", "Arrow", "Impact"), ("armor", "block"): ("SFX", "Shield", "Block")}
# Sounds whose name holds the word of a kind, but which are something else.
WHOLE: dict[str, tuple[str, str, str]] = {
    "bow_draw": ("SFX", "Bow", "Draw"), "bow_loose": ("SFX", "Bow", "Release"), "bow_draw_shot": ("SFX", "Bow", "DrawShot"), "arrow_shield": ("SFX", "Arrow", "HitShield"), "arrow_armor": ("SFX", "Arrow", "HitArmor"),
    "arrow_flesh": ("SFX", "Arrow", "HitFlesh"), "arrow_wood": ("SFX", "Arrow", "HitWood"), "arrow_ground": ("SFX", "Arrow", "HitGround"), "arrow_rain": ("SFX", "Arrow", "Rain")}
# Said by the kind already.
SPARE = {("bow", "shot"), ("laser", "shot"), ("armor", "hit"), ("shield", "field"), ("ship", "field")}
BEDS = {"city": "Traffic", "engine": "Engine", "fire": "Fire", "rain": "Rain", "sea": "Waves", "shield": "EnergyField", "ship": "Spaceship", "stream": "Stream", "wind": "Wind", "woods": "Birds"}
MATERIALS = ("concrete", "asphalt", "gravel", "dirt", "sand", "mud", "grass", "leaves", "snow", "ice", "water", "wood", "metal", "glass", "plastic", "leather", "fabric", "ceramic", "stone", "flesh")
INTENSITY, DISTANCE = ("light", "medium", "heavy"), ("close", "mid", "distant")
MUSIC = {"battle": "Combat", "explore": "Exploration", "faction": "Theme", "menu": "MainMenu", "victory": "Victory", "defeat": "Defeat"}


def pascal(text: str) -> str:
    """'two words' becomes 'TwoWords'. Only plain letters and digits stay."""
    return "".join(w[:1].upper() + w[1:] for w in re.findall(r"[A-Za-z0-9]+", text))


def music(world: str, moment: str, loop: bool) -> str:
    """The name of a song, without its number."""
    place = [] if world == "game" else [pascal(world)]
    role = "Theme" if moment == "menu" else None
    return "_".join(["MUS", *place, MUSIC.get(moment, pascal(moment)), *([role] if role else []), "Loop" if loop else "Stinger"])


def effect(family: str, world: str, loop: bool, background: bool = False) -> str:
    """The name of a sound, without its number, from the name that its project gives it."""
    text, _, again = family.partition("_take_")
    words = [w for w in text.lower().split("_") if w]
    kind = next((w for w in words if w in KINDS), None)
    place = [] if world == "game" else [pascal(world)]
    end = [*([f"Set{again}"] if again.isdigit() else []), *place, *(["Loop"] if loop else [])]
    if text.lower() in WHOLE:
        (category, source, action), words = WHOLE[text.lower()], []
    elif kind:
        words.remove(kind)
        words = [w for w in words if (kind, w) not in SPARE]
        pair = next((w for w in words if (kind, w) in PAIRS), None)
        words = [w for w in words if w != pair]
        category, source, action = PAIRS[kind, pair] if pair else KINDS[kind]
    else:  # one of the basic sounds, or a name of the user's own
        category, source, action, words = "SFX", pascal(words[0]) if words else "Sound", pascal(" ".join(words[1:])) or "Play", []
        source = source if source[0].isalpha() else f"Sound{source}"
        action = action if action[0].isalpha() else f"No{action}"
    known = {*MATERIALS, *INTENSITY, *DISTANCE}
    more = [pascal(w) for group in (MATERIALS, None, INTENSITY, DISTANCE) for w in words if (w in group if group else w not in known)]
    more = [w if w[0].isalpha() else f"No{w}" for w in more]
    if background and kind in BEDS:
        return "_".join(["AMB", *(place or ["Any"]), BEDS[kind], *more, *[e for e in end if e not in place]])
    return "_".join([category, source, action, *more, *end])


def apart(name: str, taken: set[str]) -> str:
    """The name, or one beside it when it is taken. Capital letters make no difference, because some disks see none."""
    head, loop = (name[:-5], "_Loop") if name.endswith("_Loop") else (name, "")
    found = next(n for i in range(1, 99) if (n := name if i == 1 else f"{head}_Alt{i}{loop}").lower() not in taken)
    taken.add(found.lower())
    return found


def wrong(names: list[str]) -> list[str]:
    """What breaks the rules among finished file names. Empty when all is well."""
    found = [n for n in names if not PATTERN.fullmatch(n.rpartition(".")[0]) or n.rpartition(".")[2] not in ("wav", "ogg", "flac") or len(n) > LONGEST]
    low = [n.rpartition(".")[0].lower() for n in names]
    return found + sorted({n for n, k in zip(names, low) if low.count(k) > 1 and n not in found})


def card(name: str) -> dict[str, Any]:
    """The parts of a finished name, for the list of files."""
    stem, _, number = name.rpartition(".")[0].rpartition("_")
    return {"logicalId": stem, "category": stem.partition("_")[0], "variant": int(number), "playback": "Loop" if stem.endswith("_Loop") else "Stinger" if stem.endswith("_Stinger") else "OneShot"}
