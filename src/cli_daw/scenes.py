"""Reads what happens in a game or film, and turns it into the pieces of one soundtrack.

"A battle soundtrack for my game about spaceships, with noir spy themes while talking to pilots" becomes two
pieces: a driving one, and a quiet one that stays under the voices. Both are built on the same idea in the
same key, so they belong to one world. It knows a list of scene words and reports the words it did not use.
"""

from __future__ import annotations

import hashlib
import random
import re

from . import brief, compose, orchestra, thesaurus, tune
from .vocabulary import CALM, COLORS_ONLY, DRIVEN, FRAME, KEEPS, PLACES, SCENES, TALK, WILD, Wishes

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
    flavors, text = thesaurus.ahead(text)
    text = re.sub(r"\bbefore (?:the|an?) (?:\w+ )?\w+", " ", text.lower())  # the calm before the storm is not the storm
    if re.search(rf"\b(?:{PLACES['space'][0]}|{PLACES['neon'][0]}|{PLACES['machines'][0]})\b", text):
        text = re.sub(r"\bepic\b", " ", text)  # big, but not played by an old orchestra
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
    everywhere = [m for more in places for m in more["mood"]]
    living = [] if "neon" in here else [more for more in places if "players" in more]  # who lives there, and can play
    cues, ignored = [], []
    for part in parts:
        names = _named(part)
        if not names and len(parts) > 1 and any(map(_named, parts)):
            continue
        rest = re.sub(r"\b(?:video ?)?games?\b", " ", part)  # what it is for, not a wish for an endless loop
        for pattern in [*(SCENES[n][0] for n in names), *(w for w, _ in PLACES.values()), TALK]:
            rest = re.sub(rf"\b(?:{pattern})\b", " ", rest)
        said, unknown = brief.read(thesaurus.without(rest))
        both = _two_ways(part, names)
        for scene in names[:2 if both else 1] or ["theme"]:
            wanted = dict(SCENES[scene][2]) if names else {}
            home = next((more for more in living if not (names and more.get("alone"))), None) if scene not in KEEPS and not said.get("band") else None
            wild = scene in ("battle", "chase", "villain") and not {"band", "template"} & set(said) and not {"space", "neon", "machines"} & set(here) and re.search(rf"\b(?:{WILD})\b", text)
            if wild and not home:
                home = {"players": {"key": "D dorian", "sounds": {"cast": {"perc": ["Slit Drum", "Bobobo drums"], "kick": ["Frame Drum"]}}}}
            loud = scene in SCENES and SCENES[scene][1] >= 0.8 or wanted.get("band") == "orchestra"
            colors = [] if both or scene == "victory" else [m for n in names[1:] for m in SCENES[n][2]["mood"][:1]]
            if colors and names[1] in COLORS_ONLY:
                wanted["mood"] = [*colors, *wanted.get("mood", [])]
                wanted["key"] = SCENES[names[1]][2]["key"]
                colors = []
            mood = [m for m in everywhere if not (loud and m in ("serene", "warm"))]
            if said.get("template", "folk") != "folk" and "band" not in said and wanted.get("band") == "folk":
                wanted = {k: v for k, v in wanted.items() if k not in ("band", "guitar")}  # the style that was named has players of its own
                home = None
            if wanted.get("bpm") and not re.search(r"\bbpm\b", part) and not {"template", "band"} & set(said) and (pace := re.search(r"\b(?:slow|fast)\b", part)):
                said = {k: v for k, v in said.items() if k != "bpm"}  # slow and fast are meant for this scene
                wanted["bpm"] = round(wanted["bpm"] * (1.12 if pace[0] == "fast" else 0.85 if wanted["bpm"] > 60 else 0.94))  # what is slow already only slows a little
            if home:
                wanted = _at_home(home["players"], wanted, loud and not home.get("loud"), bool(names))
            for more in places if not home else []:
                if "template" in more and (scene in CALM or not names):
                    wanted = {"mood": wanted.get("mood", []), "purpose": wanted.get("purpose", "listen"), "template": more["template"]}
            if any(m.get("template") == "cyberpunk" for m in places) and (scene in DRIVEN or not names) and not {"band", "template"} & set(said):
                wanted = {k: v for k, v in wanted.items() if k not in ("groove", "chords", "shape", "key")}
                wanted |= {"template": "cyberpunk", "band": "cyberpunk", "mood": [m for m in wanted.get("mood", []) if m != "gritty"] or ["dark", "tense"]}
            if home and "guitar" in said:
                said = {k: v for k, v in said.items() if k != "guitar"} if home["players"].get("guitar") != "metal" else said
            theirs, mine = wanted.get("sounds", {}).get("cast", {}), said.get("sounds", {}).get("cast", {})
            asked = {**theirs, **mine}
            if theirs.get("pad") and mine.get("pad"):  # held chords can be shared
                asked["pad"] = list(dict.fromkeys([mine["pad"][0], *theirs["pad"], *mine["pad"]]))
            if asked:
                said = {**said, "sounds": {**wanted.get("sounds", {}), **said.get("sounds", {}), "cast": asked}}
            real = said.get("sounds", {}).get("recorded") == "all" or any(m.get("real") for m in places) and not home and not {"band", "template"} & set(said) and "recorded" not in said.get("sounds", {})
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
                cue["chords"] = "pedal" if cue.get("key", "").split()[-1:] and cue["key"].split()[-1] not in ("major", "minor") else "romantic"
                cue.pop("groove", None)
                if wild and "lead" not in cue["sounds"].get("cast", {}):
                    cue["sounds"]["cast"] = {**cue["sounds"].get("cast", {}), "texture": [orchestra.GROWLER]}
                    if "key" not in said:
                        cue |= {"key": f"C# {cue.get('key', 'D minor').split()[1]}", "home": True}
            if cue.get("guitar") == "strum" and {"serene", "melancholic", "dreamy"} & set(said.get("mood", [])):  # the room has gone quiet
                cue = {**cue, "guitar": "pick", "purpose": "listen", "mood": [m for m in cue["mood"] if m != "energetic"]}
            if cue.get("band") != "folk":
                cue.pop("guitar", None)
            if cue.get("meter", "4/4") != "4/4":
                cue.pop("groove", None)  # the named grooves count to four
            if re.search(rf"\b(?:{TALK})\b", part):
                cue["purpose"] = "background"  # voices come first
            if flavors:
                cue = {**thesaurus.color(cue, flavors), "flavors": flavors}
                cue["mood"] = cue["mood"][:4]
                if loud and "drums" not in said:
                    cue.pop("drums", None)  # a fight keeps its drums, however weightless
            if re.search(r"\b[a-g](?:#|b)?[ -](?:major|minor|dorian|phrygian|lydian|mixolydian)\b", part):
                cue["home"] = True  # the user chose it
            cues.append({**cue, "scene": scene, **({"choice": part.strip()} if both else {})})
        ignored += [w for w in unknown if w.strip("'") not in FRAME]
    seen: dict[str, Wishes] = {}
    for cue in cues:  # one piece for each scene
        seen.setdefault(cue["scene"], cue)
    kept = list(seen.values())
    left = [f"'{c['scene']}' (left out, so that the first {MOST} pieces are strong)" for c in kept[MOST:]]
    cues, ignored = sorted(kept[:MOST], key=lambda c: -SCENES[c["scene"]][1] if c["scene"] in SCENES else 0), left + ignored
    return cues, list(dict.fromkeys(ignored))


def _at_home(players: Wishes, wanted: Wishes, loud: bool, happens: bool) -> Wishes:
    """What the scene wants, played by the people of the place. In a big scene they join an orchestra, and otherwise they play it alone."""
    if not happens:
        return dict(players)
    if loud:
        cast = {p: names for p, names in players.get("sounds", {}).get("cast", {}).items() if p in ("keys", "kick", "perc")}
        mode = players.get("key", "D minor").split()[1]
        kept = {k: v for k, v in wanted.items() if k not in ("groove", "sounds", "template", "band")}
        dark = {"tense", "aggressive", "dark"} & set(wanted.get("mood", []))
        if not (dark and mode in ("major", "lydian", "mixolydian")):  # nobody goes to war in a sunny key
            kept["key"] = f"{wanted.get('key', 'D minor').split()[0]} {mode}"
        return {**kept, "template": "synthwave", "band": "orchestra", **({"sounds": {"cast": cast}} if cast else {})}
    color = {k: wanted[k] for k in ("mood", "bpm", "purpose", "shape", "drums") if k in wanted}
    if {"dark", "tense", "unsettling", "melancholic"} & set(wanted.get("mood", [])) and players.get("key", "").split()[-1:] in (["major"], ["lydian"], ["mixolydian"]):
        color["key"] = f"{players['key'].split()[0]} minor"
    if players.get("meter", "4/4") == "3/4" and "bpm" in color:
        color["bpm"] = round(color["bpm"] * 1.6)  # a bar of three is one step
    elif players.get("meter") == "6/8" and "bpm" in color:
        color["bpm"] = round(color["bpm"] * 1.45)
    return {**players, **color}


def seed_of(text: str) -> int:
    """Every sentence starts somewhere else, and the same sentence always in the same place."""
    return int.from_bytes(hashlib.sha256(" ".join(text.lower().split()).encode()).digest()[:3], "big")


def one_world(cues: list[Wishes], seed: int, minutes: float) -> list[Wishes]:
    """Give every piece the first one's idea and home note. Tempo, players and chords stay their own."""
    made: list[Wishes] = []
    for i, cue in enumerate(cues):
        cue = {"seed": seed + i, "minutes": minutes, **{k: v for k, v in cue.items() if k not in ("scene", "choice", "home")}}
        if made:
            tonic = made[0]["key"].split()[0]
            cue["key"] = f"{tonic} {cue.get('key', 'D minor').split()[1]}"
            cue["motif"] = made[0]["motif"]
        elif "key" in cue and not cues[i].get("home"):  # not every battle is fought in the same key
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
