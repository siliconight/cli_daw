"""Which way of breaking a bone a sentence means.

There are too many ways to say it for a list of phrases. So three things are read apart: the part of the body, what happens to it, and what with.
"Chop his arm off", "arm chopped off" and "a sword takes off an arm" are then the same.
"""

from __future__ import annotations

import re

_SMALL = r"(?:fingers?|wrists?|toes?|thumbs?|knuckles?|(?:small|tiny|little|thin) bones?)"
_SKULL = r"(?:skulls?|craniums?|heads?)"
_RIBS = r"(?:ribs?|rib ?cages?|sternums?)"
_SPINE = r"(?:spines?|vertebra\w*|necks?|backbones?)"
_LONG = r"(?:legs?|thighs?|shins?|knee ?(?:caps?|s)?|femurs?|ankles?|elbows?)"
_LIMB = r"(?:arms?|legs?|limbs?|hands?|feet|foot|shoulders?)"
_BONE = r"(?:bones?|bony)"
_ANY = f"(?:{_SMALL}|{_SKULL}|{_RIBS}|{_SPINE}|{_LONG}|{_LIMB}|{_BONE}|collar ?bones?|jaw ?bones?)"

_BREAK = r"(?:break\w*|broke|broken|crack\w*|snap\w*|crunch(?:es|ed|ing)?|fractur\w*|shatter\w*|crush\w*|smash\w*|split\w*|bash\w*|splinter\w*|crackl\w*|pop(?:s|ped|ping)?|cav(?:e|es|ed|ing) in|collaps\w*|bust\w*)"
_CUT = r"(?:cut\w*|chop\w*|hack\w*|slic\w*|lop\w*|tear\w*|torn|tore|rip\w*|tak\w*|took|hew\w*|saw(?:n|ed|s|ing)|sever\w*|cleav\w*)"
_AXE = r"(?:axes?|hatchets?|cleavers?|halberds?|battle ?axes?|poleaxe?s?)"
_CLUB = r"(?:maces?|hammers?|clubs?|flails?|mauls?|war ?hammers?|morning ?stars?|cudgels?|blunt)"
_BLADE = r"(?:swords?|blades?|greatswords?|longswords?|scythes?|sabers?|sabres?|kni(?:fe|ves)|daggers?|katanas?)"
_GRIND = r"(?:grind\w*|ground|scrap(?:e|es|ed|ing)|saw(?:s|ed|ing)?|twist\w*|wrench\w*|stuck|pull\w*|grat(?:e|es|ed|ing))"
_SMEAR = r"(?:smear\w*|drag(?:s|ged|ging)?(?: out)?|draw(?:n|ing) out|pulveri[sz]\w*|mangl\w*|pulp\w*|long|slow|lengthy|stretched)"
_SEVERED = r"(?:sever(?:s|ed|ing)?|amputat\w*|dismember\w*|decapitat\w*|behead\w*)"
_FINISH = (r"(?:finish(?:er|ers|ing)?(?: \w+)? (?:moves?|blows?|hits?|strikes?|kills?|attacks?)|finishers?|finish (?:him|her|them)|fatalit(?:y|ies)|executions?|execute (?:him|her|them)"
           r"|(?:kill|killing|final|fatal|death|deadly|execution|executing) (?:blows?|moves?|hits?|strikes?)(?! (?:of|on)\b))")
_WET = r"(?:wet|gory|gore|bloody|juicy|gooey|compound|messy|visceral)"
_MORE = r"(?:lengths?|sounds?|sfx|effects?|games?|kinds?|sorts?|types?|packs?|sets?|collections?|variations?|for|an?|the|of|in|on|my|me|with|and|some|his|her|their|its|your|by|to|into|through|from|being|gets?|getting|is|are|off|out|against|someone\W?s?|enem(?:y|ies)\W?s?|open|s)"

# These have a neck, a leg or a head of their own, and armor and beasts are not bones.
_OTHER = re.compile(r"\b(?:chairs?|tables?|desks?|stools?|guitars?|violins?|bottles?|lamps?|lights?|armou?r\w*|greaves|(?:neck|arm|leg|wrist|shin|head) guards?|plates?|braces?|china|doors?|gates?|arrow ?heads?|heads? ?up|twigs?|branch\w*"
                    r"|roar\w*|growl\w*|footsteps?|walk\w*|steps?|chew\w*|munch\w*|eat\w*|devour\w*|gnaw\w*|feast\w*|(?<!axe )(?<!blade )(?<!sword )bit(?:e|es|ing)|rattl\w*|ui|click\w*|arrows?)\b")
_FIGHT = re.compile(r"\b(?:hack(?:ing)?(?: and | n | & |[ -])+slash\w*|medieval|melee|combat|fight\w*|battles?|variety|various|assorted|different|all (?:kinds|sorts)|(?:packs?|sets?|collections?|variations?) of|(?:packs?|sounds?|sound effects|sfx|collections?|variations?)$)")

BREAKS = ["bone_snap", "bone_chop", "rib_crush", "skull_split", "bone_splinter", "spine_crackle", "limb_sever", "bone_grind", "bone_smear", "bone_finisher"]  # from short to long


def _near(a: str, b: str, between: int = 3) -> str:
    """Either order, with a few words between them at most: "breaks a shield with his arm" breaks no arm."""
    return rf"\b{a}\b(?: \w+){{0,{between}}}? \b{b}\b|\b{b}\b(?: \w+){{0,{between - 1}}}? \b{a}\b"


_RULES = [(name, re.compile(pattern)) for name, pattern in (
    ("bone_grind", rf"{_near(_GRIND, _BONE, 4)}"),
    ("limb_sever", rf"\b{_SEVERED}\b|(?=.*\boff\b)(?:{_near(_CUT, f'(?:{_LIMB}|{_SKULL}|{_SMALL})')})|{_near(_BLADE, f'(?:{_BONE}|{_LIMB}|necks?)', 4)}"),
    ("bone_smear", rf"\b(?:smear\w*|pulveri[sz]\w*|mangl\w*|pulp\w*)\b(?: \w+){{0,3}}? \b{_ANY}\b|\b{_ANY}\b(?: \w+){{0,2}}? \b(?:smear\w*|pulveri[sz]\w*|mangl\w*|pulp\w*)\b|\b{_SMEAR}\b(?: \w+)?? \b{_BONE}\b(?: \w+)?? \b(?!splinter){_BREAK}\b"),
    ("bone_snap", rf"{_near(_BREAK, _SMALL)}|\b(?:quick|short|tiny|small|little)(?: \w+)? bone\b(?: \w+)?? {_BREAK}\b"),
    ("skull_split", f"{_near(_BREAK, _SKULL)}|{_near(f'(?:{_AXE}|{_CLUB})', _SKULL, 4)}"),
    ("rib_crush", _near(_BREAK, _RIBS)),
    ("spine_crackle", rf"{_near(_BREAK, _SPINE)}|\b{_BREAK} (?:(?:\w+ ){{0,3}}?(?:his|her|their|my|your) |(?:a|the) )?backs?\b(?! \w)|\bbacks? ?(?:breaking|breaks|cracking|snapping)\b"),
    ("bone_splinter", rf"\b(?:splinter\w*|shards?)\b(?: \w+){{0,3}}? \b{_ANY}\b|\b{_ANY}\b(?: \w+)?? \b(?:splinter\w*|shards?)\b|{_near(_BREAK, _LONG)}|\blong bones? (?:break|snap)\w*"),
    ("bone_chop", f"{_near(_AXE, f'(?:{_BONE}|{_LIMB}|necks?)', 4)}|{_near('(?:chop|hack|hew|cleav)[a-z]*', f'(?:{_BONE}|{_LIMB}|necks?)')}"),
    ("rib_crush", f"{_near(_CLUB, f'(?:{_BONE}|{_RIBS}|{_LIMB}|chests?)', 4)}|{_near('crush[a-z]*', _BONE)}"),
    ("bone_finisher", rf"\b{_FINISH}\b"),
    ("bone_break", f"{_near(_BREAK, _ANY)}"))]
_USED = re.compile(rf"\b(?:him|them|moves?|quick|{_FINISH}|{_SEVERED}|{_ANY}|{_BREAK}|{_CUT}|{_AXE}|{_CLUB}|{_BLADE}|{_GRIND}|{_SMEAR}|{_MORE}|shards?|hit\w*|strik\w*|skeletons?|backs?|chests?|cages?|half|apart|war)\b")


def _rest(text: str, used: re.Pattern[str] = _USED) -> str:
    return " ".join(re.sub(r"[^\w\s,]", " ", used.sub(" ", text)).split()).strip(" ,")


def asked(text: str) -> tuple[str, str] | None:
    """The name of the sound, and the words that say more about it, or nothing when the sentence is about something else."""
    text = " ".join(re.sub(r"['\u2019]s\b", " his", text.lower()).replace("-", " ").split())
    if _OTHER.search(text):
        return None
    name = next((n for n, pattern in _RULES if pattern.search(text)), None)
    if name == "bone_break" and re.search(rf"\b{_WET}\b", text):
        return "wet_bone_break", _rest(re.sub(rf"\b{_WET}\b", " ", text, count=1))
    return (name, _rest(text)) if name else None


def whole_set(text: str) -> str | None:
    """What is left of a sentence that asks for many kinds of breaking bones, or nothing when it asks for something else."""
    text = " ".join(text.lower().split())
    if not re.search(rf"\b{_BONE}\b", text) or not _FIGHT.search(text) or _OTHER.search(text) or re.search(r"\b(?:battle|fight\w*|combat)(?: \w+)? with\b", text):
        return None
    left = _FIGHT.sub(" ", text)
    if (one := asked(left)) and one[0] not in ("bone_break", "wet_bone_break"):
        return None  # sounds of one kind, such as an axe
    return _rest(left)
