"""Which sound around a gun fight a sentence means: where a bullet lands, what hands do with a weapon, gas, blasts, doors and boots.

As with bones and bows, the parts are read apart: what it is about, and what happens to it. A plain shot is not here, because recordings of real
guns have a recipe of their own, and neither is anything about arrows, lasers or blades. The layers are in shooter_sounds.py.
"""

from __future__ import annotations

import re

_BULLET = r"(?:bullets?|gunfire|gun ?shots?|rounds?|slugs?|buckshot|pellets?)"
_ONLY = r"(?:bullets?|slugs?|buckshot|pellets?)"  # what can be in a wall. Gunshots in the woods are only heard there
_HIT = r"(?:hit\w*|strik\w*|struck|impact\w*|slam\w*|smack\w*|thud\w*|land(?:s|ed|ing)?|punch\w*|pierc\w*|penetrat\w*|go(?:es|ing)? (?:in ?to|through))"
_IS = r"(?:into|in|on|off|against|through)"
_GUN = r"(?:guns?|pistols?|handguns?|revolvers?|rifles?|shotguns?|smgs?|sub ?machine ?guns?|machine ?guns?|carbines?|weapons?|firearms?|snipers?)"
_MAG = r"(?:mags?|magazines?|clips?)"
_CASING = r"(?:(?:shell|bullet|cartridge|brass|ammo|spent) ?(?:casings?|cases?|shells?)|casings?|spent (?:brass|shells?)|(?:empty |shotgun )?shells?|brass|cartridges?)"
_FALL = r"(?:fall\w*|fell|drop\w*|hit\w*|land\w*|bounc\w*|clatter\w*|tinkl\w*|eject\w*|roll\w*)"
_GROUND = r"(?:ground|floors?|concrete|tiles?|pavement)"
_IN = r"(?:insert\w*|seat(?:s|ed|ing)?|push\w*|slam\w*|slap\w*|load\w*|put\w*|click\w* in|slid\w* in|shov\w*|in(?:to)?)"
_OUT = r"(?:remov\w*|removal|pull\w*|tak\w*|took|slid\w* out|out|eject\w*)"

_DIRT = r"(?:dry )?(?:dirt|ground|earth|soil|sand|gravel|grass|mud)"
_CONCRETE = r"(?:concrete|cement|stones?|rocks?|bricks?|walls?|pavement|asphalt|tiles?|plaster|rubble)"
_STEEL = r"(?:metal\w*|steel|iron|car|vehicle|tank|barrels?|pipes?|signs?|hull|plates?)"
_WOOD = r"(?:wood(?:en)?|trees?|planks?|crates?|logs?|doors?|fences?|tables?)"
_GLASS = r"(?:glass|windows?|windshields?|mirrors?|bottles?)"
_WATER = r"(?:water|rivers?|lakes?|puddles?|ponds?|sea)"
_BODY = r"(?:flesh|bod(?:y|ies)|unarmou?red (?:targets?|enem(?:y|ies))|players?|persons?|people|m[ae]n|enem(?:y|ies)|soldiers?|meat|chests?|targets?|zombies?|creatures?|monsters?)"
_ARMOR = r"(?:(?:body |ballistic |tactical )?armou?r(?:ed)?(?: (?:vests?|plates?|targets?|enem(?:y|ies)|soldiers?))?|kevlar|(?:bullet ?proof |ballistic )?vests?|flak jackets?)"
_HELMET = r"(?:helmets?|helms?)"

# What has other names, recipes or places of its own.
_OTHER = re.compile(r"\b(?:arrows?|bows?|crossbows?|swords?|axes?|blades?|spears?|lasers?|plasma|sci ?fi|ray ?guns?|nail ?guns?|water ?guns?|toy|magic|spells?|magazine page|newspapers?|camera|music|songs?|ui|menu)\b")


def _near(a: str, b: str, between: int = 3) -> str:
    return rf"\b{a}\b(?: \w+){{0,{between}}}? \b{b}\b|\b{b}\b(?: \w+){{0,{between}}}? \b{a}\b"


def _lands(what: str) -> str:
    return (rf"\b{_BULLET}\b(?: \w+){{0,3}}? \b{_HIT}\b(?: \w+){{0,3}}? \b{what}\b|\b{_ONLY} {_IS}(?: \w+){{0,2}}? \b{what}\b|\b{what}\b(?: \w+){{0,3}}? \b(?:hit|struck|shot|pierced)(?: \w+)? (?:by|with)(?: \w+)?? \b{_BULLET}\b"
            rf"|\b(?:{what} {_BULLET}|{_BULLET} {what}) (?:hit|impact|strike|thud)s?\b|\b{_BULLET} (?:hit|impact|strike)s?(?: \w+)?? {what}\b")


_RULES = [(name, re.compile(pattern)) for name, pattern in (
    ("bullet_ricochet", r"\bricochet\w*\b|\bbullets? (?:bounc|glanc|deflect)\w*"),
    ("bullet_flyby", rf"\b(?:bullets?|rounds?)\b(?: \w+){{0,2}}? \b(?:whiz\w*|fly\w*|flies|flew|pass\w*|zip\w*|whistl\w*|crack\w* past|snap\w* past|past|by|near ?miss\w*|miss\w*)\b(?!.*\b(?:hit|hits|hitting)\b)|\bbullet ?(?:near ?miss|fly ?by|whiz\w*|crack|pass\w*)\b|\bnear miss(?:es)?\b|\bshots? (?:past|over) (?:your|my|the) heads?\b"),
    ("bullet_helmet", _lands(_HELMET) + r"|\bhead ?shot(?: \w+)? helmets?\b|\bhelmet (?:hit|impact)s?\b"),
    ("bullet_armor", _lands(_ARMOR) + r"|\bbody armou?r (?:hit|impact)s?\b|\barmou?red target (?:hit|impact)?"),
    ("bullet_glass", _lands(_GLASS)), ("bullet_water", _lands(_WATER)), ("bullet_wood", _lands(_WOOD)), ("bullet_metal", _lands(_STEEL)), ("bullet_concrete", _lands(_CONCRETE)),
    ("shell_load", rf"\b(?:load\w*|insert\w*|push\w*|reload\w*)\b(?: \w+){{0,4}}? \b(?:shells?|cartridges?)\b|\b(?:shells?|cartridges?)\b(?: \w+){{0,3}}? \b(?:load\w*|insert\w*)\b|\b(?:re)?load\w* (?:a |the )?shot ?guns?\b|\bshot ?gun (?:re)?load\w*"),
    ("casing_fall", rf"\b(?!shells?\b|brass\b|cartridges?\b){_CASING}\b|\b{_CASING}\b(?: \w+){{0,3}}? \b{_FALL}\b|\b{_FALL}\b(?: \w+){{0,2}}? \b{_CASING}\b"),
    ("bullet_dirt", _lands(_DIRT)), ("bullet_body", _lands(_BODY) + r"|\bunarmou?red target\b"),
    ("blunt_hit", r"\b(?:heavy )?blunt(?: \w+){0,2} (?:impact|hit|blow|strike|force|trauma|weapon)s?\b|\bblunt force\b"),
    ("gun_reload", rf"\b(?:full |complete |whole )(?:{_GUN} )?reload\w*"),
    ("mag_drop", rf"\b{_MAG}\b(?: \w+){{0,2}}? \b(?:fall\w*|drop\w*|hit\w*|land\w*|clatter\w*|bounc\w*)\b|\bdrop\w*\b(?: \w+){{0,2}}? \b{_MAG}\b"),
    ("mag_release", rf"\b{_MAG}(?: \w+)?? (?:releas\w*|latch|catch|button)\b|\breleas\w* (?:the |a )?{_MAG}\b"),
    ("mag_out", rf"\b(?:remov\w*|pull\w*|tak\w*|eject\w*|slid\w*)\b(?: \w+){{0,2}}? \b{_MAG}\b(?: \w+)?? \b(?:out|from)\b|\b(?:remov\w*|eject\w*)\b(?: \w+){{0,2}}? \b{_MAG}\b|\b{_MAG}\b(?: \w+){{0,2}}? \b{_OUT}\b"),
    ("mag_in", rf"\b{_IN}\b(?: \w+){{0,3}}? \b{_MAG}\b|\b{_MAG}\b(?: \w+){{0,2}}? (?:insert\w*|{_IN})\b|\b(?:{_GUN} )magazines?$"),
    ("shotgun_pump", r"\b(?:shot ?guns?|pump)\b(?: \w+){0,3}? \b(?:pump\w*|rack\w*|cock\w*)\b|\b(?:pump\w*|rack\w*|cock\w*)\b(?: \w+){0,2}? \bshot ?guns?\b|\bpump action (?:rack\w*|cycl\w*|slide)\b"),
    ("slide_rack", r"\b(?:pistol|hand ?gun|gun|weapon)s?(?: \w+)? slides?\b(?! (?:over|along|across))|\bslides?\b(?: \w+){0,3}? \b(?:rack\w*|pull\w* back|pistol|handgun)\b|\brack\w*\b(?: \w+){0,3}? \b(?:slides?|pistols?|hand ?guns?|guns?|weapons?|rounds?)\b|\b(?:cock\w*|chamber\w*)\b(?: \w+){0,2}? \b(?:pistols?|hand ?guns?|guns?|weapons?|rounds?)\b|\b(?:pistol|gun|weapon) (?:cock|rack)\w*"),
    ("bolt_cycle", r"\b(?:rifle|sniper|gun|weapon)s?(?: \w+)? bolts?\b(?! (?:hit|impact))|\bbolts?\b(?: \w+){0,3}? \b(?:rifles?|snipers?)\b|\bbolt[ -]?actions?(?: \w+)?? (?:cycl\w*|reload\w*|rack\w*|work\w*)\b|\bcharging handles?\b|\b(?:rack|cock|chamber|cycl)\w*\b(?: \w+){0,2}? \b(?:rifles?|snipers?|smgs?|(?:sub ?)?machine ?guns?|bolts?)\b"),
    ("safety_switch", r"\b(?:(?:gun|weapon|rifle|pistol) )?safet(?:y|ies)(?: (?:\w+ )?)?(?:selectors?|switch\w*|catch\w*|click\w*|levers?|off|on|toggle\w*)\b|\bfire (?:mode )?selectors?\b|\b(?:switch|flick|click|tak)\w* (?:off )?the safety\b|\b(?:gun|weapon|rifle|pistol) safety\b"),
    ("gun_misfire", rf"\bmis ?fir\w*|\b{_GUN}\b(?: \w+){{0,2}}? \b(?:jam\w*|malfunction\w*)\b|\bjammed {_GUN}\b"),
    ("gun_dry_fire", rf"\bdry ?fir\w*|\b(?:empty|unloaded|out of ammo) {_GUN}(?: click\w*)?|\b{_GUN}\b(?: \w+){{0,2}}? \b(?:out of ammo|empty|click\w*)\b|\bout of ammo\b|\bempty (?:click|chamber|{_MAG})\w*|\btrigger (?:click|pull)\w*|\bempty trigger\b"),
    ("gun_holster", rf"\b(?:un)?holster\w*|\b(?:put\w*|stow\w*|sling\w*)\b(?: \w+){{0,2}}? \b{_GUN}\b(?: \w+)?? \b(?:away|down|back)\b|\bput\w* away(?: \w+)? {_GUN}\b"),
    ("gun_pickup", rf"\b(?:pick\w*|grab\w*)\b(?: \w+){{0,3}}? \b{_GUN}\b|\b{_GUN}\b(?: \w+)?? \b(?:pick ?ups?|picked up|grab\w*|equip\w*)\b|\bequip\w*(?: \w+)?? {_GUN}\b"),
    ("gun_reload", rf"\breload\w*(?: (?:an? |the |my |his |her )?(?:\w+ )?{_GUN})?$|\b{_GUN}(?: being)? reload\w*|\breload\w*\b(?: \w+){{0,2}}? \b{_GUN}\b"),
    ("gun_suppressed", r"\b(?:silenced|suppressed)(?: (?:pistols?|hand ?guns?|guns?|rifles?|smgs?|weapons?|gun ?shots?|shots?|gunfire|fir(?:e|ing)|discharges?|snipers?))*|\bsilencers?\b|\bsuppressors?\b"),
    ("flashbang_blast", r"\bflash ?bangs?\b|\bstun ?grenades?\b|\bflash grenades?\b"),
    ("smoke_grenade", r"\bsmoke ?(?:grenades?|bombs?|canisters?)\b"),
    ("electric_blast", r"\b(?:electr\w+|transformers?|generators?|fuse ?box(?:es)?|power box(?:es)?|computers?)(?: \w+){0,2}? (?:explo\w+|blow\w* up|blast\w*)\b|\bexplo\w+ (?:transformers?|generators?|fuse ?box\w*)\b"),
    ("vehicle_blast", r"\b(?:vehicles?|cars?|trucks?|vans?|jeeps?|tanks?|bus(?:es)?|helicopters?)(?: \w+){0,2}? (?:explo\w+|blow\w* up)\b|\bexplo\w+ (?:vehicles?|cars?|trucks?|vans?|jeeps?|tanks?)\b"),
    ("door_kick", r"\bkick\w*\b(?: \w+){0,3}? \bdoors?\b|\bdoors?\b(?: \w+){0,3}? \bkick\w*\b"),
    ("door_breach", r"\bdoors? (?:being |is |gets )?(?:destr\w+|breach\w*|blown|blast\w*|smash\w*|explo\w+|splinter\w*|break\w*|broken|bash\w*)\b|\b(?:destroy\w*|breach\w*|blast\w*|smash\w*|break\w*|bash\w*|blow\w*)\b(?: \w+){0,2}? \bdoors?\b"),
    ("wall_collapse", r"\b(?:walls?|buildings?|ceilings?|roofs?|structures?|bridges?|towers?)(?: \w+)?? (?:collaps\w*|crumbl\w*|fall\w* down|com\w* down|cav\w* in)\b|\bcollaps\w* (?:walls?|buildings?|ceilings?|roofs?|structures?|bridges?|towers?)\b|\bdemolish\w* (?:walls?|buildings?)\b"),
    ("vault_open", r"\b(?:bank )?vaults?(?: doors?)?(?: (?:mechanisms?|open\w*|unlock\w*|lock\w*|doors?|turn\w*))+\b|\b(?:open|unlock)\w* (?:a |the )?(?:bank )?vaults?\b|\bvault doors?\b"),
    ("metal_door_open", r"\b(?:metal|steel|iron|bunker|industrial|security|blast)(?: \w+)? doors?(?: \w+)?? (?:open|creak|swing)\w*|\bopen\w* (?:a |the )?(?:heavy )?(?:metal|steel|iron|bunker|industrial|security|blast) doors?\b"),
    ("furniture_break", r"\b(?:furniture|chairs?|tables?|shel(?:f|ves)|cupboards?|cabinets?|desks?|wardrobes?|benche?s?)(?: \w+)?? (?:break\w*|smash\w*|destr\w+|splinter\w*|shatter\w*)\b|\b(?:break\w*|broken|smash\w*|destroy\w*) (?:a |the |some |wooden )*(?:furniture|chairs?|tables?|shel(?:f|ves)|cupboards?|cabinets?|desks?|wardrobes?)\b"),
    ("fence_hit", r"\bchain ?link(?: fences?)?|\b(?:wire|metal|mesh) fences?"),
    ("trash_can_hit", r"\b(?:trash|garbage|rubbish|dust) ?(?:cans?|bins?)|\bdumpsters?"),
    ("equipment_short", r"\b(?:electr(?:ic|ical|onic|onics))(?: \w+)? (?:damage\w*|short\w*|malfunction\w*|break\w*|broken|fail\w*)\b|\bshort circuits?\b|\b(?:damaged|broken|shot up) (?:electronics|electrical (?:equipment|panels?)|computers?|control panels?|terminals?)\b|\b(?:computers?|control panels?|terminals?|monitors?) (?:damage\w*|short\w* out|sparking)\b"),
    ("piston_move", r"\bhydraulics?(?! (?:doors?|press))|\bpistons?|\bpneumatics?(?! (?:doors?|drills?))"),
    ("pressure_equalize", r"\b(?:pressure|air ?locks?)(?: \w+)?? (?:equali[sz]\w*|balanc\w*)\b|\b(?:equali[sz]\w*|balanc\w*) (?:the )?pressure\b|\b(?:de)?pressuri[sz](?:e|es|ed|ing|ation)\b"),
    ("steam_burst", r"\bsteam (?:releas\w*|burst\w*|vent\w*|jets?|blast\w*|escap\w*|valves?)\b|\b(?:burst|jet|blast|releas\w*)(?: of)? steam\b"),
    ("gas_leak", r"\b(?:gas|air|pipe)(?: \w+)? leak\w*|\bleak\w* (?:gas|air|pipes?|valves?)\b"),
    ("exhaust_vent", r"\bexhausts?(?: \w+)? (?:vent\w*|outtakes?|burst\w*|releas\w*|valves?)\b|\b(?:gas|exhaust) outtakes?\b|\bvents? (?:blow\w*|releas\w*|gas|exhaust)\b"),
    ("gas_burst", r"\b(?:compressed )?(?:gas|co2|air pressure|pressure|compressed air) (?:discharg\w*|burst\w*|releas\w*|vent\w*|valves?|blast\w*|escap\w*)\b|\b(?:discharg\w*|burst|releas\w*|blast)(?: of)? (?:gas|co2|pressure|compressed air)\b"),
    ("boot_mud", r"\bboots?(?: ?steps?)?(?: \w+){0,2}? (?:in|into|on|through) (?:the |deep |wet |thick )*mud\b|\bmud(?:dy)? boot ?steps?\b|\bmuddy boots?\b"),
    ("hard_landing", r"\b(?:land(?:s|ed|ing)?)(?: \w+)?? (?:heav(?:y|ily)|hard)\b|\b(?:heavy|hard) landings?\b|\b(?:player|character|soldier) (?:land|landing|lands)\b(?! (?:soft|light|quiet|gentl))|\blanding (?:after|from) (?:a )?(?:long |high )?(?:fall|jump)\b"),
    ("ground_slide", r"\b(?:player|character|soldier|body|knee|combat|tactical|power)(?: \w+)? slid(?:e|es|ing)\b|\bslid(?:e|es|ing) (?:on|over|along|across|in) (?:the )?(?:ground|floor|concrete|gravel|dirt)\b"),
    ("tactical_gear", r"\b(?:tactical|combat|military|soldier'?s?|army) (?:gear|equipment|vests?|kit|harness|webbing|rigs?)|\bgear (?:movement|rattle|foley)\b"))]

# What is left of a sentence only says more when it is none of these.
_USED = re.compile(rf"\b(?:{_BULLET}|{_HIT}|{_IS}|{_GUN}|{_MAG}|{_CASING}|{_FALL}|{_GROUND}|an?|the|my|your|his|her|their|some|of|by|with|from|to|at|and|then|is|are|being|gets?|getting|someone|player|"
                   r"heavily|hard|bricks?|steel|wooden|kevlar|past|near|miss|pistons?|sounds?|sfx|effects?|noises?|movements?|mov(?:e|es|ing)|rustl\w*|rattl\w*|collisions?|knock\w*|kick\w*|over|shak\w*|climb\w*|handling|clicks?|clicking|foley)\b")

IMPACTS = ["bullet_dirt", "bullet_concrete", "bullet_metal", "bullet_wood", "bullet_glass", "bullet_water", "bullet_body", "bullet_armor", "bullet_helmet", "bullet_ricochet", "bullet_flyby"]
RELOADS = ["mag_release", "mag_out", "mag_in", "mag_drop", "slide_rack", "bolt_cycle", "shotgun_pump", "shell_load"]
HANDLING = [*RELOADS, "gun_dry_fire", "gun_misfire", "safety_switch", "gun_pickup", "gun_holster", "casing_fall"]
GAS = ["gas_burst", "exhaust_vent", "gas_leak", "piston_move", "pressure_equalize", "steam_burst"]
PLAYER = ["boot_mud", "hard_landing", "ground_slide", "tactical_gear"]
WORLD = ["blunt_hit", "flashbang_blast", "smoke_grenade", "electric_blast", "vehicle_blast", "door_breach", "wall_collapse", "metal_door_open", "door_kick", "furniture_break", "fence_hit", "trash_can_hit", "equipment_short", "vault_open"]
ALL = [*IMPACTS, "gun_suppressed", *HANDLING, *GAS, *WORLD, *PLAYER]

_SET = r"(?:sounds?|sfx|effects?|packs?|sets?|collections?|foley|noises)"
_SETS = [(re.compile(pattern), names) for pattern, names in (
    (rf"\b(?:bullet|gun ?shot|gunfire) (?:impacts?|hits?)(?: {_SET})+$|^(?:different |various |many |all )?bullet (?:impacts|hits)$|\bbullets? (?:impact|hit)\w*(?: {_SET})? (?:for|on) (?:different|various|all|every|many) (?:surfaces?|materials?)\b", IMPACTS),
    (rf"\b(?:gun |weapon |rifle |pistol |shotgun )?reload(?:ing)? {_SET}$", RELOADS),
    (rf"\b(?:gun|weapon|firearm)s? (?:handling|foley|mechanic(?:s|al)?)(?: {_SET})*$", HANDLING),
    (rf"\b(?:fps|(?:first|third) person|(?:tactical |military |four player |co ?op )?shooter)(?: games?)?(?: {_SET})+$|^{_SET} for (?:an? |my )?(?:\w+ )?(?:fps|(?:first person )?shooter)(?: games?)?$", ALL))]


def _plain(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s,']", " ", text.lower()).split())


def asked(text: str) -> tuple[str, str] | None:
    """The name of the sound, and the words that say more about it, or nothing when the sentence is about something else."""
    text = _plain(text)
    if _OTHER.search(text):
        return None
    for name, pattern in _RULES:
        if found := pattern.search(text):
            return name, " ".join(_USED.sub(" ", f"{text[:found.start()]} {text[found.end():]}").split()).strip(" ,")
    return None


def whole_set(text: str) -> tuple[str, list[str]] | None:
    """What is left of a sentence that asks for a whole group of these, and the sounds of that group."""
    text = _plain(text)
    if _OTHER.search(text):
        return None
    for pattern, names in _SETS:
        if found := pattern.search(text):
            return " ".join(f"{text[:found.start()]} {text[found.end():]}".split()).strip(" ,"), names
    return None
