"""Reads a few plain words into a CompositionSpec, without an AI model.

It knows a fixed list of words and says which ones it did not use. The Phase 5 planner will
fill in the same spec.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from typing import Any

from . import kit, riffs, thesaurus, vocabulary
from .files import app_home, save_own_json

TEMPLATES = {"trip-hop": "trip-hop|trip hop|triphop|downtempo|lo-?fi", "synthwave": "synthwave|retrowave|outrun|80s",
             "cyberpunk": "cyber ?punk|dystopian?|dystopia|futuristic|megacit(?:y|ies)|hackers?|androids?|driving drones?",
             "folk": "folk|bluegrass|country|western|americana|campfire song|(?:acoustic )?guitars?",
             "ambient": "ambient|drone|meditation|soundscape"}
MOODS = {
    "melancholic": "melanchol\\w*|sad|lonely|wistful|sorrow\\w*|mournful|griev\\w+|heartbr\\w+|bittersweet|vulnerable|isolated|desolate", "nostalgic": "nostalgi\\w*|vintage|retro|sentimental|remin\\w+|familiar|faded",
    "hopeful": "hopeful|uplifting|happy|optimistic|triumphant|heroic|victorious|majestic|inspir\\w+|joyful|cheerful|noble|celebratory|courageous|playful", "serene": "serene|calm|peaceful|gentle|quiet|tranquil|restful|meditative|comforting|tender|delicate|reassuring|soothing",
    "unsettling": "unsettling|scary|spooky|horror|eerie|creepy|uneasy|haunting|ominous|sinister|uncanny|alien|threatening|dreadful|foreboding|menacing|paranoid", "tense": "tense|anxious|suspense\\w*|restless|nervous|urgent|anticipat\\w+|claustrophobic|unresolved", "dark": "dark|night|noir|gloomy|brooding|oppressive",
    "warm": "warm|cozy|soulful|romantic|intimate|earthy|embracing|compassionate|heartfelt", "bright": "bright|sunny|brilliant|lively|optimism", "cold": "cold|icy|frozen|detached|sterile|clinical|mechanical", "gritty": "gritty|dirty|raw|industrial|abrasive|grainy|rebellious",
    "dreamy": "dreamy|dream|floating|hazy|ethereal|celestial|magical|mystical|wondrous|enchant\\w+|weightless|surreal|mysterious|dreamlike|otherworldly", "energetic": "energetic|driving|upbeat|exhilarating|adventurous|infectious|rhythmic|funky|athletic", "aggressive": "aggressive|angry|harsh|furious|relentless|defiant|hostile|confrontational|explosive|destructive|dangerous"}
GROOVES = {"boom-bap": "boom[ -]?bap", "half-time": "half[ -]?time", "one-drop": "one[ -]?drop|reggae|dub", "funk": "funk|funky|groovy",
           "breakbeat": "break ?beats?(?: drums?)?|(?:chopped|sampled) (?:breaks?|drums?)", "big-beat": "big[ -]?beats?", "drum-and-bass": "drum (?:and|n|'n'|&) bass|dnb",
           "jungle": "jungle (?:beats?|breaks?|drums? (?:and|n|'n'|&) bass)", "dusty": "dusty(?= (?:beats?|drums?|breaks?|grooves?|(?:trip|hip)[ -]?hop))",
           "two-step": "two[ -]?step|2[ -]?step", "four": "four[ -]on[ -]the[ -]floor", "backbeat": "back ?beat"}
SHAPES = {"seamless": "(?:seamless|game|looping|looped|endless)(?: loops?)?|loops? (?:seamlessly|forever)",
          "verse-chorus": "verses?(?:,? and |[ /-]+)(?:a )?chorus(?:es)?|(?:with a )?(?:big )?chorus|pop song", "aaba": "aaba",
          "build": "slow build|builds?(?:[ -]?up)?(?: slowly)?|crescendo|trailer", "through": "through[ -]composed|straight through",
          "sting": "jingles?|stingers?|fanfares?|stings?"}
CHORDS = {"loop": "(?:four|4)[ -]chords?(?: loops?)?", "vamp": "(?:two|2)[ -]chords?(?: vamp)?|vamp", "drone": "(?:one|1|single)[ -]chord",
          "pedal": "pedal (?:point|note|tone|bass)|held bass(?: note)?", "long": "(?:long|eight[ -]chord|8[ -]chord) (?:chord )?progression",
          "blues": "(?:(?:12|twelve)[ -]bar )?blue(?:s|sy)", "descent": "(?:descending|falling|walking down) bass(?: ?line)?|lament",
          "romantic": "romantic(?: harmony| chords?)?|(?:rich|chromatic|classical) (?:harmony|chords?)"}
BANDS = {"folk": "folk band",
         "trio": "(?:(?:jazz|piano|live|acoustic) )?trio|live band", "machines": "drum machines?",
         "chamber": "piano and strings|chamber",
         "orchestra": "(?:full |whole |symphony |symphonic )?orchestra(?:l)?|symphon(?:ic|y)|philharmonic"}
PURPOSES = {"background": "background|underscore|under(?:neath)? (?:a |the )?(?:dialog(?:ue)?|scene|voice|speech)|(?:for |while )?(?:studying|working|reading)|menu",
            "dance": "danc(?:e|ing|eable)|club|party", "listen": "(?:for )?(?:close|focused) listening"}
PIANOS = {"Rhodes": "rhodes", "electric-piano": "electric pianos?|e-?pianos?|wurl(?:y|ie|i|itzer)s?|pianet", "earthy-piano": "(?:(?:earthy|warm|felt|real|upright|acoustic) )?pianos?"}
GUITARS = {"strum": "strum\\w*|jigs?|reels?|bluegrass", "pick": "finger ?pick\\w*|campfire", "wide": "western|desert|prairie|frontier",
           "lyre": "lyres?|pagans?|slavic|norse|vikings?|rituals?|shamans?|tribal(?! drums)|druids?|bagpipes?",
           "metal": "(?:(?:heavy|doom|sludge|groove|nu|thrash|death|stoner)[ -]?)metal|metal(?= (?:guitars?|riffs?|bands?|songs?|music|tracks?|battle|boss|for|in|with)\\b)|(?:heavy|hard|stoner)[ -]rock|djent|drop[ -]d|"
                    "(?:heavy|distorted|crushing|chunky) (?:guitars?|riffs?)",
           "rock": "(?:(?:alternative|alt|indie|garage|post)[ -]?)?rock(?: (?:band|song))?|grunge|electric guitars?|(?:electric )?bass guitar|electric bass"}
WITHOUT = {"drums": ("kick", "snare", "hat", "perc"), "melody": ("lead", "counter"), "lead": ("lead", "counter"), "bass": ("bass",),
           "keys": ("keys",), "percussion": ("perc",), "(?:hi-?hats?|cymbals)(?: or cymbals)?": ("hat",)}
FLOOR_TOM = "(?:heavy |low |deep )?(?:floor[ -]?|tribal )toms?(?:[ -](?:beats?|grooves?|pulse|stomp|drums|drumming))?|tom[ -](?:heavy|driven)|low drums"
ACTION = "chas(?:e|es|ing)|pursuit|rac(?:e|es|ing)|escap(?:e|es|ing)|battles?|fight(?:s|ing)?|combat|boss"  # scenes in which everybody runs
SMALL = {"a", "an", "the", "and", "but", "with", "in", "of", "for", "to", "at", "piece", "song", "songs", "track", "tracks", "tune", "beat", "beats", "music", "scene", "band", "about", "long",
         "very", "make", "me", "some", "it", "is", "that", "feel", "feeling", "atmospheric", "not"}


def moods_of(words: Iterable[str]) -> set[str]:
    """Which of the known moods these words speak of."""
    return {mood for mood, known in MOODS.items() if any(re.fullmatch(known, w.lower()) for w in words)}


def read(text: str) -> tuple[dict[str, Any], list[str]]:
    """The wishes found in the text, and the words that were not understood."""
    rest, spec = " " + text.lower() + " ", {}

    def take(pattern: str) -> re.Match[str] | None:
        nonlocal rest
        found = re.search(pattern, rest)
        if found:
            rest = rest[:found.start()] + " " + rest[found.end():]
        return found

    if found := take(r"\b(\d+(?:\.\d+)?)[ -]*(?:minutes?|mins?)\b"):
        spec["minutes"] = float(found[1])
    if found := take(r"\b(\d+)[ -]*(?:seconds?|secs?)\b"):
        spec["minutes"] = round(int(found[1]) / 60, 3)
    if found := take(r"\b(\d+(?:\.\d+)?)\s*bpm\b"):
        spec["bpm"] = float(found[1])
    if found := take(r"\b(\d{1,2}/[48])\b"):
        spec["meter"] = found[1]
    if found := take(r"\b([a-g](?:#|b)?)[ -](major|minor|dorian|phrygian|lydian|mixolydian)\b"):
        spec["key"] = f"{found[1][0].upper()}{found[1][1:]} {found[2]}"
    without: list[str] = []
    for name, parts in WITHOUT.items():
        if take(rf"\b(?:no|without|minus)\s+(?:any\s+)?{name}\b"):
            without += parts
            if name == "drums":
                spec["drums"] = False
    if take(r"\bwith (?!(?:war|tribal|hand|jungle|pounding) )(?:\w+ ){0,2}drums\b"):
        spec["drums"] = True
    avoid = [mood for mood, words in MOODS.items() if take(rf"\b(?:not|never|no)\s+(?:too\s+|so\s+)?(?:{words})\b")]
    if take(r"\b(?:(?:no|without a?) key changes?)\b"):
        spec["key_change"] = False
    elif take(r"\b(?:with a )?(?:key change|modulat\w+)\b"):
        spec["key_change"] = True
    for name, pattern in BANDS.items():
        if take(r"\b(?:" + pattern + r")\b"):
            spec["band"] = name
            break
    styled: dict[str, Any] = {}  # what a style that was named brings along, where nothing else was said
    for words, wishes in [*vocabulary.STYLES.values(), *thesaurus.PERIODS.values()]:
        if take(rf"\b(?:{words})\b"):
            styled = {**wishes, **styled}
            rest = re.sub(rf"\b(?:{words})\b", " ", rest)
    if flavors := thesaurus.find(rest):
        rest = thesaurus.without(rest)
    if styled and {"band", "template"} <= set(styled):
        spec = {**{k: styled[k] for k in ("template", "band", "guitar") if k in styled and not (k == "guitar" and "band" in spec)}, **spec}
    for field, choices in (("chords", CHORDS), ("shape", SHAPES), ("purpose", PURPOSES)):
        for name, words in choices.items():
            if field not in spec and take(rf"\b(?:{words})\b"):
                spec[field] = name
    if take(rf"\b(?:{FLOOR_TOM})\b"):
        spec["groove"] = kit.FLOOR
    for name, words in GROOVES.items():
        if "groove" not in spec and take(rf"\b(?:{words})\b"):
            spec["groove"] = name
    for name, words in GUITARS.items():
        if "guitar" not in spec and re.search(rf"\b(?:{words})\b", rest):
            spec["guitar"], spec["template"], spec["band"] = name, "folk", spec.get("band", "folk")
            if "jig" in rest and "meter" not in spec:
                spec["meter"] = "6/8"
            if name != "wide" or "western" not in rest:
                take(rf"\b(?:{words})\b")
    if "hat" in without and spec.get("guitar") in riffs.STYLES and "groove" not in spec:
        spec["groove"] = kit.FLOOR  # somebody else has to keep the time
    if kit.floor(spec) and not {"guitar", "band"} & set(spec) and not any(re.search(rf"\b(?:{w})\b", rest) for w in TEMPLATES.values()):
        spec |= {"guitar": "rock", "template": "folk", "band": "folk"}  # it is a rock drummer's beat
    for name, words in TEMPLATES.items():
        if "template" not in spec and take(rf"\b(?:{words})\b"):
            spec["template"] = name
    cast: dict[str, list[str]] = {}
    for words, (part, names, played) in vocabulary.INSTRUMENTS.items():
        if (part not in cast or part == "pad") and take(rf"\b(?:(?:with|and|on) (?:an? )?)?(?:{words})\b"):
            cast[part] = [*names[:1], *cast[part], *names[1:]] if part in cast else names  # an organ and a choir can both hold a chord
            if played and not {"template", "band"} & set(spec):  # an instrument with keys, strings or bars of its own needs somebody who can play it
                spec |= {"template": "folk", "band": "folk", "guitar": played}
    for name, words in PIANOS.items():
        if "sounds" not in spec and take(rf"\b(?:{words})\b"):
            spec["sounds"] = {"keys": name}
    if take(r"\b(?:sub[ -]?bass|deep bass|808s?|just (?:a )?(?:low )?sub)\b"):
        spec["sounds"] = {**spec.get("sounds", {}), "bass": "sub"}
    if take(r"\b(?:acoustic|organic|orchestral|(?:with |played on )?(?:real|live|recorded) instruments?)\b"):
        spec["sounds"] = {**spec.get("sounds", {}), "recorded": "all"}
    elif take(r"\b(?:electronic|all[ -]synths?|only synths|synths only)\b"):
        spec["sounds"] = {**spec.get("sounds", {}), "recorded": "none"}
    if cast:
        spec["sounds"] = {**spec.get("sounds", {}), "cast": cast}
    mood = [m for m, words in MOODS.items() if take(rf"\b(?:{words})\b")]
    for words in MOODS.values():
        rest = re.sub(rf"\b(?:{words})\b", " ", rest)
    mood += [m for m, words in vocabulary.FEELINGS.items() if take(rf"\b(?:{words})\b") and m not in mood]
    for words in vocabulary.FEELINGS.values():
        rest = re.sub(rf"\b(?:{words})\b", " ", rest)
    if take(rf"\b(?:{ACTION})\b"):
        mood += [m for m in ("energetic",) if m not in mood]
        spec.setdefault("drums", "drums" not in {n for n, p in WITHOUT.items() if set(p) <= set(without)})
        if "band" not in spec:
            spec.setdefault("template", "synthwave")
        if "bpm" not in spec and not re.search(r"\bslow\b", rest):
            rest += " fast "
    if take(r"\bslow\b") and "bpm" not in spec:
        spec["bpm"] = {"synthwave": 88, "ambient": 56}.get(spec.get("template", ""), 70)
    elif take(r"\bfast\b") and "bpm" not in spec:
        spec["bpm"] = {"trip-hop": 98, "ambient": 84}.get(spec.get("template", ""), 124)
    if "bpm" in styled and "bpm" in spec and not re.search(r"\bbpm\b", text.lower()):  # slow and fast are meant for this style
        spec["bpm"] = round(styled["bpm"] * (0.85 if re.search(r"\bslow\b", text.lower()) else 1.12))
    if take(r"\b(?:sparse|minimal|simple)\b"):
        spec["density"], spec["restraint"] = 0.25, 0.85
    elif take(r"\b(?:busy|dense|complex)\b"):
        spec["density"], spec["restraint"] = 0.8, 0.3
    if take(r"\b(?:(?:melody|tune|lead) (?:all the way|all the time|throughout)|(?:constant|nonstop|non-stop|lots of|a lot of) (?:melody|melodies)|melody[- ]driven)\b"):
        spec["restraint"] = 0.0
    elif take(r"\b(?:(?:very |quite )?(?:restrained|understated)|less is more|(?:little|hardly any|barely any|less) (?:melody|lead)|(?:lots of |more )?(?:room|space) to breathe)\b"):
        spec["restraint"] = 0.85
    mood += [m for m in styled.get("mood", []) if m not in mood]
    if styled:
        both = {**styled.get("sounds", {}), **spec.get("sounds", {})}
        both |= {"cast": {**styled.get("sounds", {}).get("cast", {}), **spec.get("sounds", {}).get("cast", {})}}
        both = {k: v for k, v in both.items() if v}
        spec = {**{k: v for k, v in styled.items() if k not in ("mood", "sounds", "guitar")}, **spec, **({"sounds": both} if both else {})}
        if spec.get("meter", "4/4") != "4/4" and "groove" in styled:
            spec.pop("groove", None)  # these are written in fours
    spec |= {"mood": mood} if mood else {}
    spec |= {"avoid": avoid} if avoid else {}
    if flavors:
        spec = {**thesaurus.color(spec, flavors), "flavors": flavors}
    spec |= {"without": sorted(set(without))} if without else {}
    # Names of artists and songs are never used: the music is written from the traits above.
    names = re.findall(r"\b(?:like|sounds like|in the style of)\s+([^,.;]+)", rest)
    for name in names:
        rest = rest.replace(name, " ")
    ignored = [f"'{n.strip()}' (names are not imitated; describe the feel instead)" for n in names if n.strip()]
    left = [w for w in re.findall(r"\d{2,4}s\b|[a-z][a-z'-]+", rest) if w not in SMALL and w not in ("like", "style", "sounds", "feel", "feels", "feeling")]
    return spec, ignored + [f"'{w}'" for w in dict.fromkeys(left)]


def _recent_path() -> Any:
    return app_home() / "recent-sounds.json"


def recent_sounds() -> set[str]:
    try:
        return {s for song in json.loads(_recent_path().read_text(encoding="utf-8"))["songs"][-3:] for s in song}
    except (OSError, ValueError, KeyError, TypeError):
        return set()


def remember_sounds(ids: list[str]) -> None:
    try:
        songs = json.loads(_recent_path().read_text(encoding="utf-8"))["songs"]
    except (OSError, ValueError, KeyError, TypeError):
        songs = []
    save_own_json(_recent_path(), {"songs": [*songs[-9:], ids]})
