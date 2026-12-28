"""Which bow, arrow or other thrown weapon a sentence means.

As with bones, the parts are read apart: the weapon, what happens to it, and what it hits.
"""

from __future__ import annotations

import re

_ARROW = r"(?:arrows?|(?:crossbow |ballista )bolts?|quarrels?|arrow ?heads?)"
_BOW = r"(?:bows?|long ?bows?|short ?bows?|bow ?strings?|recurves?)"
_CROSSBOW = r"(?:cross ?bows?|arbalests?)"
_SHOOT = r"(?:shoot\w*|shots?|fir(?:e|es|ed|ing)|releas\w*|loos(?:e|es|ed|ing)|launch\w*|let(?:s|ting)? (?:go|fly)|twang\w*)"
_DRAW = r"(?:draw(?:s|n|ing)?|drew|pull(?:s|ed|ing)?|stretch\w*|bend(?:s|ing)?|bent|tension\w*|tens(?:e|es|ing)|creak\w*|tighten\w*)"
_LOAD = r"(?:load\w*|reload\w*|crank\w*|wind(?:s|ing)?|wound|cock(?:s|ed|ing)?|span(?:s|ned|ning)?|ratchet\w*|winch\w*|draw(?:s|n|ing)?|pull(?:s|ed|ing)? back)"
_HIT = r"(?:hit\w*|strik\w*|struck|impact\w*|into|in|on|thud\w*|thunk\w*|stick\w*|stuck|pierc\w*|land(?:s|ed|ing)?|bounc\w*|glanc\w*|deflect\w*|ricochet\w*|block\w*|against|embed\w*|punctur\w*|off)"
_BODY = r"(?:flesh|bod(?:y|ies)|chests?|people|persons?|m[ae]n|enem(?:y|ies)|creatures?|monsters?|soldiers?|guards?|knights?|goblins?|orcs?|animals?|deers?|backs?|shoulders?|legs?|arms?|heads?|head ?shots?|necks?|throats?|faces?|eyes?|meat|skin|him|her|them|someone|player|character)"
_WOOD = r"(?:wood\w*|trees?|targets?|doors?|logs?|planks?|walls?|posts?|fences?|barrels?|crates?|bullseyes?)"
_ARMOR = r"(?:armou?r\w*|helmets?|helms?|plates?|metal|steel|iron|chain ?mail|breastplates?|stones?|rocks?)"
_GROUND = r"(?:ground|dirt|earth|grass|mud|soil|sand|snow|floors?)"
_FLY = r"(?:fl(?:y|ies|ying|ew|ight)|fly ?by\w*|pass\w*|past|whiz\w*|whoosh\w*|whistl\w*|zip(?:s|ping)?|zoom\w*|by|near miss\w*|miss(?:es|ed|ing)?|air|swish\w*|hiss\w*)"
_THROW = r"(?:thr[oe]w\w*|toss\w*|hurl\w*|fl[iu]ng\w*|spin\w*|whirl\w*|swing\w*|fly\w*)"

# Other things with these names.
_OTHER = re.compile(r"\b(?:violins?|cellos?|violas?|fiddles?|rainbows?|ship|ships|boats?|hair|ribbon|tie|ties|keys?|cursor|menu|ui|button|click\w*|lightning|energy|laser)\b")
_MANY = re.compile(r"\b(?:ranged weapons?|archery|archers?|bows? arrows?|arrows? bows?)\b.*\b(?:sounds?|sfx|effects?|packs?|sets?|collections?|variety|various|different|assorted|all kinds|all sorts)\b"
                   r"|\b(?:sounds?|sfx|effects?|packs?|sets?|collections?|variety|various|different|assorted|kinds|sorts)\b.*\b(?:ranged weapons?|archery|archers?|bows? arrows?|arrows? bows?)\b|\branged weapons?$|^(?:medieval )?archery$")

WEAPONS = ["bow_draw", "bow_loose", "bow_draw_shot", "crossbow_load", "crossbow_shot", "arrow_nock", "arrow_quiver", "arrow_pass", "arrow_volley", "arrow_rain", "arrow_flesh", "arrow_wood", "arrow_shield",
           "arrow_armor", "arrow_ground", "arrow_pull", "ballista_shot", "catapult_throw", "blade_throw", "sling_throw"]


def _near(a: str, b: str, between: int = 3) -> str:
    return rf"\b{a}\b(?: \w+){{0,{between}}}? \b{b}\b|\b{b}\b(?: \w+){{0,{between}}}? \b{a}\b"


def _hits(what: str) -> str:
    return rf"\b{_ARROW}\b(?: \w+){{0,4}}? \b{_HIT}\b(?: \w+){{0,3}}? \b{what}\b|\b{what}\b(?: \w+){{0,3}}? \b(?:hit|struck|pierced|shot) (?:by|with)(?: \w+)?? \b{_ARROW}\b|\b(?:{what} {_ARROW}|{_ARROW} {what}) (?:hit|impact|strike|thud)s?\b"


_RULES = [(name, re.compile(pattern)) for name, pattern in (
    ("catapult_throw", r"\b(?:catapults?|trebuchets?|mangonels?|onagers?|siege engines?)\b"),
    ("arrow_pull", rf"\b(?:pull\w*|remov\w*|yank\w*|rip\w*|tak\w*|tear\w*)\b(?: \w+){{0,3}}? \b{_ARROW}\b(?: \w+){{0,2}}? (?:out|from|off)\b(?!.*\bquivers?\b)|\b{_ARROW} (?:being )?(?:pulled|removed|yanked|ripped|torn) (?:out|from)\b(?!.*\bquivers?\b)"),
    ("arrow_quiver", rf"\bquivers?\b|\b(?:grab|draw|pull|tak)\w* (?:an? |the |another )?{_ARROW}$"),
    ("arrow_nock", rf"\b(?:nock\w*|notch\w*)\b|{_near(_ARROW, r'(?:on|onto|to) (?:the |a )?(?:bow ?)?string', 2)}"),
    ("arrow_rain", rf"\b(?:arrows|bolts)\b(?: \w+){{0,2}}? \b(?:rain\w*|hail\w*|com\w* down|falling|fall|land\w* (?:all )?around|pour\w*)|\b(?:rain|hail|shower|storm)(?:ing|s)?\b(?: \w+){{0,2}}? \barrows\b"),
    ("arrow_shield", _hits("shields?")), ("arrow_armor", _hits(_ARMOR)), ("arrow_flesh", rf"{_hits(_BODY)}|\bshot (?:by|with) an arrow\b|\b{_ARROW} head ?shots?\b"), ("arrow_wood", _hits(_WOOD)), ("arrow_ground", _hits(_GROUND)),
    ("ballista_shot", r"\b(?:ballistas?|ballistae|scorpion (?:shot|bolt))\b"),
    ("arrow_volley", rf"\b(?:volley|volleys|barrage|salvo)\b(?: \w+){{0,2}}? \b(?:arrows|bolts|archers|bows)\b|\b(?:arrow|bow|archer\w*) (?:volley|barrage|salvo)\w*|\b(?:many|several|hundreds?|dozens?|army|line|group)\b(?: \w+){{0,3}}? \b(?:archers|bows|arrows)\b|\barchers\b(?: \w+){{0,3}}? \b{_SHOOT}\b"),
    ("crossbow_load", _near(_CROSSBOW, _LOAD)),
    ("crossbow_shot", rf"\b{_CROSSBOW}\b"),
    ("bow_draw_shot", rf"\b{_DRAW}\b.*\b{_SHOOT}\b.*\b(?:{_BOW}|{_ARROW})\b|\b(?:{_BOW}|{_ARROW})\b.*\b{_DRAW}\b.*\b{_SHOOT}\b|\b{_DRAW}\b(?: \w+){{0,3}}? \b{_BOW}\b.*\b{_SHOOT}\b|\bbow arrows?$|\bfull (?:bow|draw)\b(?: \w+)?? (?:shot|draw)"),
    ("bow_draw", _near(_BOW, _DRAW)),
    ("bow_loose", rf"\blet(?:s|ting)?(?: \w+){{0,2}}? {_ARROW} (?:fly|go)\b"),
    ("arrow_pass", rf"\b{_ARROW}\b(?: \w+){{0,3}}? \b{_FLY}\b|\b{_FLY}\b(?: \w+)?? \b{_ARROW}\b"),
    ("bow_loose", rf"\b(?:long ?bows?|bow ?strings?)\b|\b{_BOW} (?:releas|twang|loos|fir|launch)\w*|\b(?:releas|loos|twang|fir)\w*\b(?: \w+){{0,3}}? \b(?:{_BOW}|{_ARROW})\b|\b{_ARROW} (?:being |is |gets )?(?:releas|loos|launch|fir|shot)\w*"),
    ("blade_throw", rf"{_near('(?:kni(?:fe|ves)|daggers?|axes?|hatchets?|tomahawks?|shurikens?|javelins?|spears?)', _THROW)}|\bthrowing (?:knives|knife|axes?|daggers?|stars?)\b|\bjavelins?\b"),
    ("sling_throw", r"\b(?:sling ?shots?|slings?|bolas?)\b"))]
_USED = re.compile(rf"\b(?:{_ARROW}|{_BOW}|{_CROSSBOW}|{_SHOOT}|{_DRAW}|{_LOAD}|{_HIT}|{_BODY}|{_WOOD}|{_ARMOR}|{_GROUND}|{_FLY}|{_THROW}|shields?|quivers?|nock\w*|notch\w*|bow ?strings?|strings?|ballista\w*|catapults?|trebuchets?|mangonels?"
                   r"|onagers?|siege|engines?|kni(?:fe|ves)|daggers?|axes?|hatchets?|tomahawks?|shurikens?|javelins?|spears?|sling\w*|bolas?|volleys?|barrages?|salvos?|archers?|archery|rain\w*|hail\w*|showers?|storm|many|several|hundreds?|dozens?"
                   r"|army|line|group|ranged|weapons?|medieval|sounds?|sfx|effects?|packs?|sets?|collections?|variety|various|different|assorted|all|kinds?|sorts?|full|held|holds?|around|down|com(?:e|es|ing)|fall\w*|remov\w*|yank\w*|rip\w*|tak\w*|grab\w*"
                   r"|for|an?|the|of|my|me|with|and|some|his|her|their|its|your|being|gets?|getting|is|are|out|from|onto|to|up|back|at|then|through|over|as|it|bolts?|games?|i|need|want|head|hand)\b")


def together(text: str) -> str:
    """The same sentence without the "and" that belongs to one sound: "bow and arrow", "draw and release"."""
    text = re.sub(r"\b(bows?) (?:and|&|n) (arrows?)\b", r"\1 \2", text, flags=re.I)
    if not re.search(rf"\b(?:{_BOW}|{_ARROW})\b", text, re.I):
        return text
    text = re.sub(r"\b(miss\w*|fl(?:y|ies|ying|ew)) and (hit\w*|land\w*|stick\w*|strik\w*)\b", r"\1 \2", text, flags=re.I)
    return re.sub(rf"\b({_DRAW}|nock\w*|held|holds?|bow)\b((?: \w+){{0,3}}?),? (?:and|then|and then) ({_SHOOT}|held|holds?)\b", r"\1\2 \3", text, flags=re.I)


def _plain(text: str) -> str:
    return " ".join(re.sub(r"['\u2019]s\b", " his", together(text.lower())).replace("-", " ").split())


def _rest(text: str) -> str:
    return " ".join(re.sub(r"[^\w\s,]", " ", _USED.sub(" ", text)).split()).strip(" ,")


def asked(text: str) -> tuple[str, str] | None:
    """The name of the sound, and the words that say more about it, or nothing when the sentence is about something else."""
    text = _plain(text)
    if _OTHER.search(text):
        return None
    name = next((n for n, pattern in _RULES if pattern.search(text)), None)
    return (name, _rest(text)) if name else None


def shot(text: str) -> str | None:
    """What else is said of a plain shot with a bow, or nothing when an arrow hits something or it is a crossbow."""
    text = _plain(text)
    if re.search(rf"\b(?:{_CROSSBOW}|hit\w*|impact\w*|thud\w*|strik\w*|struck)\b", text):
        return None
    return " ".join(re.sub(rf"\b(?:{_BOW}|{_ARROW}|{_SHOOT}|archers?|archery|sounds?|effects?|sfx)\b", " ", text).split()).strip(" ,")


def whole_set(text: str) -> str | None:
    """What is left of a sentence that asks for the sounds of archery or of ranged weapons in general."""
    text = _plain(text)
    if _OTHER.search(text) or not _MANY.search(text):
        return None
    return _rest(text)
