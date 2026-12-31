"""What comes before and after a shot or a blow: a trigger that clicks, cloth that moves, and what the bullet or the body does next.

When everything starts at once, the ear hears one noise. A frame or two between cause, event and result lets each be heard, as the owner's guide of
2026-12-31 asks. A frame is that of a film, 1/24 of a second. What comes before a blow also delays it, and a game has to know by how much. So it is
only there when it is asked for, it is equally long in a whole family, and the sound says when the blow lands (`hit`). Here are the words for it. The layers are in staging.py.
"""

from __future__ import annotations

import re

from . import shooter

LANDS = {"steel": "bullet_metal", "timber": "bullet_wood", "pane": "bullet_glass", "pond": "bullet_water", "masonry": "bullet_concrete", "vest": "bullet_armor", "victim": "bullet_body", "soil": "bullet_dirt", "ricochet": "bullet_ricochet"}
BEFORE = {"gunshot": "trigger", "impact": "whoosh"}
SAYS = {"trigger": "with a trigger click", "whoosh": "with a whoosh", "fall": "then he falls", "bone": "with a bone crunch", "steel": "then the bullet hits metal", "timber": "then the bullet hits wood",
        "pane": "then the bullet hits glass", "pond": "then the bullet hits water", "masonry": "then the bullet hits a wall", "vest": "then the bullet hits body armor", "victim": "then the bullet hits a body",
        "soil": "then the bullet hits the ground", "ricochet": "then a ricochet"}
FITS = {"gunshot": {"trigger", *LANDS}, "impact": {"whoosh", "bone", "fall"}}

_MARK = re.compile(rf"\[(no )?({'|'.join(SAYS)})\]")
_WEAPON = r"(?:pistol|hand ?gun|revolver|rifle|shot ?gun|smg|machine ?gun|sniper(?: rifle)?|carbine)"
_SHOT = rf"(?:gun ?shots?|gunfire|{_WEAPON} (?:shots?|blasts?|fire)|shots? from (?:an? |the )?{_WEAPON})"
_BLOW = r"(?:punch(?:es)?|kicks?|slaps?|uppercuts?|fists?|head ?butts?)"
_JOIN = r"(?:,? ?\b(?:and )?then\b|,? ?\bwith\b|,? ?\bfollowed by\b|(?<=\]) ?,?(?: and\b)?)(?: (?:an?|the|some|his|her|their|its))?"
_FILM = r"(?:cinematic|filmic|film|movie)(?:[ -]style)?"
_WHO = r"(?:(?:he|she|they|it|someone|the (?:man|woman|enemy|victim|other|body)|an? (?:man|woman|enemy)) )?"
_DOWN = rf"(?:body ?falls?|{_WHO}(?:falls?|falling|drops?|dropping|collaps\w+|goes down|hits? the (?:ground|floor))|(?:body|fall|thud)(?= (?:to|on|onto) the))(?: (?:down|over))?(?: (?:to|on|onto) the (?:ground|floor))?"
_FLIES = r"(?:(?:(?:the |a )?(?:bullets?|rounds?|slugs?)|it|that|which) )*(?:hit(?:s|ting)?|land(?:s|ing)? (?:in|on)|strik(?:es|ing)|(?:go(?:es|ing) )?into)(?: (?:an?|the|some))?(?: \w+)??"
_THINGS = (("vest", shooter._ARMOR), ("pane", shooter._GLASS), ("pond", shooter._WATER), ("timber", shooter._WOOD), ("steel", shooter._STEEL), ("masonry", shooter._CONCRETE), ("soil", shooter._DIRT), ("victim", shooter._BODY))
_AFTER_SHOT = (("trigger", r"(?:trigger(?:[ -](?:click|pull)\w*)?|(?:gun |weapon )?mechanism(?: click\w*)?|(?:mechanical |hammer |metal )?clicks?)(?: (?:first|before(?: it)?))?"),
               ("ricochet", r"(?:bullet )?ricochets?|(?:the |a )?bullet (?:that )?bounc\w+(?: off| away)?"), *((name, rf"{_FLIES} {thing}") for name, thing in _THINGS),
               *((name, rf"{thing} (?:bullet )?(?:impact|hit)s?") for name, thing in _THINGS), ("masonry", r"(?:bullet )?impacts?|(?:the |a )?bullet (?:hit\w*|land\w*)"))
_AFTER_BLOW = (("whoosh", r"(?:\w+ )?(?:whoosh\w*|swish\w*|swoosh\w*|swings?)(?: (?:first|before(?: it)?))?"),
               ("bone", r"(?:(?:broken|breaking|cracking|crunching) (?:bones?|nose|jaws?|ribs?)|(?:bones?|nose|jaw|ribs?)[ -](?:crunch|break|crack|snap)\w*)"), ("fall", _DOWN))


def mark(text: str, kind: str = "") -> str:
    """A sentence in which what comes before and after a shot or a blow has a mark of its own: "a punch, then he falls" becomes "a punch [fall]".

    `kind` is what the words are about when they do not say so, because they change a sound that is there. Every other sentence stays as it is.
    """
    found = text
    if kind in FITS:
        found = ("gunshot with " if kind == "gunshot" else "punch with ") + re.sub(r"^(?:(?:please|now|also|add|and|then|with|make it|have) )+", "", text.strip(), flags=re.I)
    found = _swap(rf"(\b(?!gun ?shot){_WEAPON} shots?) (?:(?:that|which) )?(?=hit(?:s|ting) )", r"\1 with ", found)
    found = _swap(rf"(\b{_BLOW}),? and (?=(?:he|she|they|the (?:man|woman|enemy|victim|body)) )", r"\1 with ", found)
    for subject, first, after in ((_SHOT, "trigger", _AFTER_SHOT), (_BLOW, "whoosh", _AFTER_BLOW)):
        if not re.search(rf"\b{subject}\b", found, re.I):
            continue
        so_far = rf"(\b{subject}\b[^,;.\[\]]*?(?: \[[^\]]*\])*)"
        for _ in range(6):  # each time one more, because the next may lean on the one before it
            old = found
            for name, words in after:
                found = _swap(rf"{so_far},? ?\b(?:without|(?:with )?no)(?: (?:an?|the|any))? (?:{words})(?!\w)", rf"\1 [no {name}]", found)
                found = _swap(rf"{so_far}{_JOIN} (?:{words})(?!\w)", rf"\1 [{name}]", found)
            if found == old:
                break
        near = r"|(?:extreme )?close[ -]?ups?(?: of)?(?: an?)?" if first == "trigger" else ""
        found = _swap(rf"\b(?:{_FILM}{near}) ((?:\w+ ){{0,2}}?{subject})\b", rf"\1 [{first}]", found)
    found = _swap(rf"(\b{_SHOT}),?(?: in)?(?: an?)? close[ -]?ups?\b", r"\1 [trigger]", found)
    found = _swap(rf"\b(?:knock ?out|k\.?o\.?) ({_BLOW})\b", r"\1 [fall]", found)
    if not marked(found):
        return text
    return re.sub(r"^(?:gunshot|punch)(?: with\b)?\s*", "", found) if kind in FITS else found


def _swap(pattern: str, to: str, text: str) -> str:
    return re.sub(pattern, to, text, flags=re.I)


def marked(text: str) -> bool:
    return bool(_MARK.search(text))


def read(text: str) -> tuple[list[str], str]:
    """The marks of a sentence, and the sentence without them. What was said last counts."""
    wanted: dict[str, bool] = {}
    for no, name in _MARK.findall(text):
        wanted.pop(name, None)
        wanted[name] = not no
    return [k for k, yes in wanted.items() if yes], _MARK.sub(" ", text) if wanted else text
