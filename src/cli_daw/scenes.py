"""Reads what happens in a game or film, and turns it into the pieces of one soundtrack.

"A battle soundtrack for my game about spaceships, with noir spy themes while talking to pilots" becomes two
pieces: a driving one, and a quiet one that stays under the voices. Both are built on the same idea in the
same key, so they belong to one world. It knows a list of scene words and reports the words it did not use.
"""

from __future__ import annotations

import hashlib
import random
import re
from typing import Any

from . import brief, compose, tune

Wishes = dict[str, Any]

# Scene: the words for it, how much it moves (0 to 1), and what music it asks for.
SCENES: dict[str, tuple[str, float, Wishes]] = {
    "battle": (r"battles?|combat|fight(?:s|ing)?|wars?|warfare|dogfights?|boss(?: fights?)?|attack(?:s|ed)?|showdown", 1.0,
               {"template": "synthwave", "band": "machines", "bpm": 128, "mood": ["tense", "aggressive"], "key": "D minor", "groove": "four",
                "chords": "loop", "density": 0.6, "purpose": "listen", "shape": "journey"}),
    "chase": (r"chas(?:e|es|ing)|race|racing|escap(?:e|es|ing)|pursuit", 0.95,
              {"template": "synthwave", "band": "machines", "bpm": 136, "mood": ["tense", "energetic"], "key": "E minor", "chords": "pedal",
               "groove": "four", "density": 0.6, "purpose": "listen", "shape": "build"}),
    "storm": (r"storms?|hurricanes?|earthquakes?|erupt\w+", 0.8,
              {"template": "synthwave", "bpm": 112, "mood": ["tense", "energetic"], "key": "D minor", "chords": "pedal", "purpose": "listen", "shape": "build"}),
    "victory": (r"victor(?:y|ious)|triumph(?:ant)?|win(?:s|ning)?", 0.8,
                {"template": "synthwave", "mood": ["hopeful", "bright"], "key": "D major", "bpm": 104}),
    "spy": (r"spy|spies|espionage|noir|detectives?|heist|undercover|secret agents?", 0.35,
            {"template": "trip-hop", "band": "trio", "bpm": 76, "mood": ["dark", "tense"], "key": "D minor", "chords": "descent", "groove": "half-time"}),
    "stealth": (r"stealth|sneak(?:s|ing)?|hiding|infiltrat\w+", 0.4,
                {"template": "trip-hop", "band": "electric", "bpm": 80, "mood": ["tense", "dark"], "key": "D minor", "chords": "vamp"}),
    "horror": (r"horror|monsters?|terror|haunted|zombies?|nightmares?|creepy", 0.3,
               {"template": "ambient", "band": "drift", "bpm": 54, "mood": ["unsettling", "cold"], "key": "D phrygian", "chords": "drone"}),
    "exploring": (r"explor(?:e|es|ing|ation)|adventures?|quests?|travel(?:s|ing|ling)?|wander(?:s|ing)?|open world|journey|voyage", 0.3,
                  {"template": "ambient", "mood": ["dreamy", "hopeful"], "bpm": 66}),
    "loss": (r"loss|losing|lost|death|dying|dead|died|dies|funeral|goodbye|farewell|grief|mourning|gone|burn(?:ed|t)(?: down)?|destroyed|ruins|widow(?:er)?|graves?", 0.2,
             {"template": "ambient", "band": "chamber", "bpm": 58, "mood": ["melancholic"], "key": "D minor"}),
    "rite": (r"pagans?|slavic|norse|vikings?|tribal|tribes?|shamans?|rituals?|rites?|druids?|heathens?|stone circles?|bagpipes?|lyres?", 0.45,
             {"template": "folk", "band": "folk", "guitar": "lyre", "bpm": 96, "mood": ["dark", "nostalgic"], "key": "D dorian", "purpose": "listen"}),
    "tavern": (r"taverns?|inns?|pubs?|saloons?|village (?:fairs?|feasts?|fest\w*)|feasts?|barn dances?", 0.55,
               {"template": "folk", "band": "folk", "guitar": "strum", "mood": ["warm", "energetic"], "key": "G major", "purpose": "dance"}),
    "frontier": (r"western|wild west|frontiers?|cowboys?|outlaws?|gunslingers?|deserts?|prairies?|canyons?|ranch(?:es)?", 0.35,
                 {"template": "folk", "band": "folk", "guitar": "wide", "bpm": 84, "mood": ["nostalgic", "tense"], "key": "A minor", "purpose": "listen"}),
    "rest": (r"camp(?:s|ing|fires?)?|home|villages?|safe room|shops?|resting|farm(?:s|ing)?|cozy|garden(?:s|ing)?", 0.2,
             {"template": "folk", "band": "folk", "guitar": "pick", "bpm": 72, "mood": ["warm", "nostalgic"], "key": "C major"}),
    "puzzle": (r"puzzles?|riddles?|myster(?:y|ies|ious)|secrets?", 0.25,
               {"template": "ambient", "band": "drift", "bpm": 68, "mood": ["dreamy", "tense"], "key": "D dorian", "chords": "vamp", "purpose": "background"}),
    "focus": (r"stud(?:y|ying)|focus(?:ing)?|homework|concentrat\w+", 0.2,
              {"template": "trip-hop", "band": "electric", "bpm": 76, "mood": ["warm", "dreamy"], "purpose": "background"}),
    "menu": (r"main menu|title screen|menus?", 0.2, {"template": "ambient", "mood": ["dreamy"], "purpose": "background"})}
TALK = r"talk(?:s|ing)?(?: to| with)?|dialog(?:ue)?s?|conversations?|speak(?:s|ing)?(?: to| with)?|chat(?:s|ting)?(?: to| with)?|briefings?|cutscenes?"
# Where it happens. The place colors every piece, and never starts one of its own.
PLACES: dict[str, tuple[str, Wishes]] = {
    "space": (r"(?:outer )?space ?ships?|(?:outer |deep )?space|galactic|galax(?:y|ies)|stars?|starships?|planets?|sci-?fi|cosmic", {"mood": ["cold"]}),
    "city": (r"cit(?:y|ies)|streets?", {"mood": ["gritty"], "template": "synthwave"}),
    "neon": (r"neon(?: cit(?:y|ies)| streets?)?|cyber ?punk|dystopian?|dystopia|megacit(?:y|ies)|hackers?|androids?|futuristic", {"mood": ["cold"], "template": "cyberpunk"}),
    "past": (r"medieval|castles?|kingdoms?|ancient|fantasy|dragons?|knights?|swords?|taverns?|vikings?", {"mood": ["nostalgic"], "real": True}),
    "stronghold": (r"fortress(?:es)?|strongholds?|citadels?|sieges?|besieged|dungeons?|warlords?|wizards?|sorcer(?:er|ers|y)|elves|elven|orcs?|dwarves|goblins?|trolls?", {"mood": [], "real": True}),
    "snow": (r"snow(?:y|ed|ing|storms?|fall)?|winter|wintry|arctic|tundra|glaciers?|blizzards?|frost(?:y|ed|bitten)?", {"mood": ["cold"]}),
    "sea": (r"seas?|oceans?|underwater|pirates?|sail(?:s|ing)?|rain(?:y|ing)?", {"mood": ["dreamy"]})}
COLORS_ONLY = ("spy", "horror")  # kinds of story: next to something that happens, they give it their color
DRIVEN = ("battle", "chase", "storm", "stealth", "spy", "horror")  # scenes that a machine can drive
CALM = ("menu", "exploring")  # scenes whose style may follow the place
FRAME = {"give", "great", "soundtrack", "soundtracks", "score", "video", "game", "games", "film", "movie", "my", "our", "while", "when", "on", "where",
         "other", "pilots", "pilot", "theme", "themes", "want", "need", "please", "good", "amazing", "epic", "cool", "awesome", "during", "you", "your",
         "i", "we", "am", "are", "is", "s", "is", "they", "their", "player", "players", "characters", "character", "people", "then", "scene", "scenes",
         "write", "create", "called", "there", "be", "by", "from", "into", "or", "ship", "ships", "between", "large", "big", "huge", "own", "level", "fun", "something", "through", "everyone", "comes", "got", "down", "down,", "final", "hero", "need", "beats", "his", "her", "about", "who", "has", "have", "walks", "thinks", "abandoned"}


SETTING = {"rest": 0.4}  # often only where something else happens, so it counts for less
MOST = 3  # pieces from one sentence; more would each get less of a face
APART = 0.4  # how differently two scenes must move before they cannot share one piece


def _named(text: str) -> list[str]:
    """The scenes in these words, the one that dominates first: named most often, then named first."""
    hits = {name: [m.start() for m in re.finditer(rf"\b(?:{words})\b", text)] for name, (words, *_) in SCENES.items()}
    found = sorted((n for n, at in hits.items() if at), key=lambda n: (-len(hits[n]) * SETTING.get(n, 1), hits[n][0]))
    happens = [n for n in found if SCENES[n][1] >= 0.8]
    return [*happens, *(n for n in found if n not in happens)] if any(n in COLORS_ONLY for n in found) else found


def _two_ways(text: str, names: list[str]) -> bool:
    """Whether two scenes weigh the same and want opposite music. Mixing them would give neither."""
    def weight(name: str) -> int:
        return len(re.findall(rf"\b(?:{SCENES[name][0]})\b", text))
    if len(names) < 2 or names[1] in COLORS_ONLY:
        return False
    return weight(names[0]) == weight(names[1]) and abs(SCENES[names[0]][1] - SCENES[names[1]][1]) >= APART


def read(text: str) -> tuple[list[Wishes], list[str]]:
    """The pieces the text asks for, liveliest first, and the words nobody understood.

    What dominates leads, and the rest only colors it. When two scenes in one breath weigh the same and pull
    apart, both are written as a choice, and marked with the same `choice`.
    """
    text = text.lower()
    parts: list[str] = []
    for clause in re.split(r"[.;,\n]|\b(?:with|then|but|plus|also)\b|\band\b(?=\s+(?:an?|some|then|also)\b|(?:\s+\w+){0,2}\s+(?:music|themes?|songs?|tracks?)\b)", text):
        # A clause starts a piece when it holds a scene that the piece before it does not. Otherwise it says more about that one.
        fresh = [n for n in _named(clause) if not parts or n not in _named(parts[-1])]
        if parts and not (fresh and _named(parts[-1])):
            parts[-1] += " " + clause
        else:
            parts.append(clause)
    here = [name for name, (words, _) in PLACES.items() if re.search(rf"\b(?:{words})\b", text)]
    if {"space", "neon"} & set(here):
        here = [name for name in here if name != "stronghold"]  # a fortress between the stars has no old instruments
    places = [PLACES[name][1] for name in here]
    mood = [m for more in places for m in more["mood"]]
    cues, ignored = [], []
    for part in parts:
        names = _named(part)
        if not names and len(parts) > 1 and any(map(_named, parts)):
            continue
        rest = re.sub(r"\b(?:video ?)?games?\b", " ", part)  # what it is for, not a wish for an endless loop
        for pattern in [*(SCENES[n][0] for n in names), *(w for w, _ in PLACES.values()), TALK]:
            rest = re.sub(rf"\b(?:{pattern})\b", " ", rest)
        said, unknown = brief.read(rest)
        both = _two_ways(part, names)
        for scene in names[:2 if both else 1] or ["theme"]:
            wanted = dict(SCENES[scene][2]) if names else {}
            colors = [] if both or scene == "victory" else [m for n in names[1:] for m in SCENES[n][2]["mood"][:1]]
            if colors and names[1] in COLORS_ONLY:
                wanted["mood"] = [*colors, *wanted.get("mood", [])]
                wanted["key"] = SCENES[names[1]][2]["key"]
                colors = []
            for more in places:
                if "template" in more and (scene in CALM or not names):
                    wanted = {"mood": wanted.get("mood", []), "purpose": wanted.get("purpose", "listen"), "template": more["template"]}
            if any(m.get("template") == "cyberpunk" for m in places) and (scene in DRIVEN or not names) and not {"band", "template"} & set(said):
                wanted = {k: v for k, v in wanted.items() if k not in ("groove", "chords", "shape", "key")}
                wanted |= {"template": "cyberpunk", "band": "cyberpunk", "mood": [m for m in wanted.get("mood", []) if m != "gritty"] or ["dark", "tense"]}
            real = said.get("sounds", {}).get("recorded") == "all" or any(m.get("real") for m in places) and "sounds" not in said
            # Three moods at most: the scene's own, unless the words name others.
            cue: Wishes = {**wanted, **said, "mood": list(dict.fromkeys([*said.get("mood", [])[:2], *wanted.get("mood", [])[:2 if colors else 3], *colors, *mood]))[:3]}
            if cue.get("band") == "folk":
                real = False  # these are people with instruments already
            if real:  # played by people: recordings on every part, or piano and strings when there are no drums
                small = SCENES[scene][1] < 0.5 if names else cue.get("template", "ambient") == "ambient"
                cue["sounds"] = {**cue.get("sounds", {}), "recorded": "all"}
                cue["band"] = said.get("band") or ("chamber" if cue.get("template", "ambient") == "ambient" else "layered" if small else "orchestra")
            if re.search(r"\borchestra(?:l)?\b|\bsymphon", text) and "band" not in said:
                cue["band"] = "orchestra"  # one orchestra plays the whole soundtrack
            if cue.get("band") == "orchestra":  # its real players keep a synth behind them
                cue["sounds"] = {k: v for k, v in cue.get("sounds", {}).items() if k != "recorded" or "acoustic" in text}
                cue["chords"] = "romantic"
                cue.pop("groove", None)
            if cue.get("guitar") == "strum" and {"serene", "melancholic", "dreamy"} & set(said.get("mood", [])):  # the room has gone quiet
                cue = {**cue, "guitar": "pick", "purpose": "listen", "mood": [m for m in cue["mood"] if m != "energetic"]}
            if cue.get("band") != "folk":
                cue.pop("guitar", None)
            if re.search(rf"\b(?:{TALK})\b", part):
                cue["purpose"] = "background"  # voices come first
            cues.append({**cue, "scene": scene, **({"choice": part.strip()} if both else {})})
        ignored += [w for w in unknown if w.strip("'") not in FRAME]
    seen: dict[str, Wishes] = {}
    for cue in cues:  # one piece for each scene
        seen.setdefault(cue["scene"], cue)
    kept = list(seen.values())
    left = [f"'{c['scene']}' (left out, so that the first {MOST} pieces are strong)" for c in kept[MOST:]]
    cues, ignored = sorted(kept[:MOST], key=lambda c: -SCENES[c["scene"]][1] if c["scene"] in SCENES else 0), left + ignored
    return cues, list(dict.fromkeys(ignored))


def seed_of(text: str) -> int:
    """Every sentence starts somewhere else, and the same sentence always in the same place."""
    return int.from_bytes(hashlib.sha256(" ".join(text.lower().split()).encode()).digest()[:3], "big")


def one_world(cues: list[Wishes], seed: int, minutes: float) -> list[Wishes]:
    """Give every piece the first one's idea and home note. Tempo, players and chords stay their own."""
    made: list[Wishes] = []
    for i, cue in enumerate(cues):
        cue = {"seed": seed + i, "minutes": minutes, **{k: v for k, v in cue.items() if k not in ("scene", "choice")}}
        if made:
            tonic = made[0]["key"].split()[0]
            cue["key"] = f"{tonic} {cue.get('key', 'D minor').split()[1]}"
            cue["motif"] = made[0]["motif"]
        elif "key" in cue:  # not every battle is fought in the same key
            cue["key"] = f"{random.Random(seed).choice('CDEFGA')} {cue['key'].split()[1]}"
        spec = compose.complete(cue)
        if not made:
            for more in range(20):  # the idea everything rests on has to work as a bare tune
                score = compose.write({**spec, "seeds": {**spec.get("seeds", {}), "melody": seed + more}})
                if not tune.problems(score):
                    break
            cue = {**cue, "seeds": score.spec["seeds"], "key": spec["key"], "motif": [[a / 4, n / 4, d] for a, n, d in score.motif]}
        made.append(cue)
    return made
