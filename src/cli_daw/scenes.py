"""Reads what happens in a game or film, and turns it into the pieces of one soundtrack.

"A battle soundtrack for my game about spaceships, with noir spy themes while talking to pilots" becomes two
pieces: a driving one, and a quiet one that stays under the voices. Both are built on the same idea in the
same key, so they belong to one world. It knows a list of scene words and reports the words it did not use.
"""

from __future__ import annotations

import re
from typing import Any

from . import brief, compose, tune

Wishes = dict[str, Any]

# Scene: the words for it, how much it moves (0 to 1), and what music it asks for.
SCENES: dict[str, tuple[str, float, Wishes]] = {
    "battle": (r"battles?|combat|fight(?:s|ing)?|war(?:fare)?|dogfights?|boss(?: fights?)?|attack(?:s|ed)?|showdown", 1.0,
               {"template": "synthwave", "band": "machines", "bpm": 128, "mood": ["tense", "aggressive"], "key": "D minor", "groove": "four",
                "chords": "loop", "density": 0.6, "purpose": "listen", "shape": "journey"}),
    "chase": (r"chas(?:e|es|ing)|race|racing|escap(?:e|es|ing)|pursuit", 0.95,
              {"template": "synthwave", "band": "machines", "bpm": 136, "mood": ["tense", "energetic"], "key": "E minor", "chords": "pedal",
               "groove": "four", "density": 0.6, "purpose": "listen", "shape": "build"}),
    "victory": (r"victor(?:y|ious)|triumph(?:ant)?|win(?:s|ning)?", 0.8,
                {"template": "synthwave", "mood": ["hopeful", "bright"], "key": "D major", "bpm": 104}),
    "spy": (r"spy|spies|espionage|noir|detectives?|heist|undercover|secret agents?", 0.35,
            {"template": "trip-hop", "band": "trio", "bpm": 76, "mood": ["dark", "tense"], "key": "D minor", "chords": "descent", "groove": "half-time"}),
    "stealth": (r"stealth|sneak(?:s|ing)?|hiding|infiltrat\w+", 0.4,
                {"template": "trip-hop", "band": "electric", "bpm": 80, "mood": ["tense", "dark"], "key": "D minor", "chords": "vamp"}),
    "horror": (r"horror|monsters?|terror|haunted", 0.3,
               {"template": "ambient", "band": "drift", "bpm": 54, "mood": ["unsettling", "cold"], "key": "D phrygian", "chords": "drone"}),
    "exploring": (r"explor(?:e|es|ing|ation)|travel(?:s|ing|ling)?|wander(?:s|ing)?|open world|journey|voyage", 0.3,
                  {"template": "ambient", "mood": ["dreamy", "hopeful"], "bpm": 66}),
    "loss": (r"los(?:s|ing)|death|dying|funeral|goodbye|grief|mourning", 0.2,
             {"template": "ambient", "band": "chamber", "bpm": 58, "mood": ["melancholic"], "key": "D minor"}),
    "rest": (r"camp(?:fire)?|home|village|safe room|shops?|resting", 0.2,
             {"template": "trip-hop", "band": "electric", "bpm": 72, "mood": ["warm", "nostalgic"]}),
    "menu": (r"main menu|title screen|menus?", 0.2, {"template": "ambient", "mood": ["dreamy"], "purpose": "background"})}
TALK = r"talk(?:s|ing)?(?: to| with)?|dialog(?:ue)?s?|conversations?|speak(?:s|ing)?(?: to| with)?|chat(?:s|ting)?(?: to| with)?|briefings?|cutscenes?"
# Where it happens. The place colors every piece, and never starts one of its own.
PLACES: dict[str, tuple[str, Wishes]] = {
    "space": (r"(?:outer )?space ?ships?|(?:outer |deep )?space|galactic|galax(?:y|ies)|stars?|starships?|planets?|sci-?fi|cosmic", {"mood": ["cold"]}),
    "city": (r"cit(?:y|ies)|streets?|neon|cyberpunk", {"mood": ["gritty"]}),
    "past": (r"medieval|castles?|kingdoms?|ancient|fantasy", {"mood": ["nostalgic"]})}
FRAME = {"give", "great", "soundtrack", "soundtracks", "score", "video", "game", "games", "film", "movie", "my", "our", "while", "when", "on", "where",
         "other", "pilots", "pilot", "theme", "themes", "want", "need", "please", "good", "amazing", "epic", "cool", "awesome", "during", "you", "your",
         "i", "we", "am", "are", "is", "s", "is", "they", "their", "player", "players", "characters", "character", "people", "then", "scene", "scenes",
         "write", "create", "called", "there", "be", "by", "from", "into", "or", "ship", "ships", "between", "large", "big", "huge", "own", "level", "fun"}


MOST = 3  # pieces from one sentence; more would each get less of a face
APART = 0.4  # how differently two scenes must move before they cannot share one piece


def _named(text: str) -> list[str]:
    """The scenes in these words, the one that dominates first: named most often, then named first."""
    hits = {name: [m.start() for m in re.finditer(rf"\b(?:{words})\b", text)] for name, (words, *_) in SCENES.items()}
    return sorted((n for n, at in hits.items() if at), key=lambda n: (-len(hits[n]), hits[n][0]))


def _two_ways(text: str, names: list[str]) -> bool:
    """Whether two scenes weigh the same and want opposite music. Mixing them would give neither."""
    def weight(name: str) -> int:
        return len(re.findall(rf"\b(?:{SCENES[name][0]})\b", text))
    return len(names) > 1 and weight(names[0]) == weight(names[1]) and abs(SCENES[names[0]][1] - SCENES[names[1]][1]) >= APART


def read(text: str) -> tuple[list[Wishes], list[str]]:
    """The pieces the text asks for, liveliest first, and the words nobody understood.

    What dominates leads, and the rest only colors it. When two scenes in one breath weigh the same and pull
    apart, both are written as a choice, and marked with the same `choice`.
    """
    text = text.lower()
    parts: list[str] = []
    for clause in re.split(r"[.;,\n]|\b(?:with|then|but|plus|also|and)\b", text):
        # A clause starts a piece when it holds a scene that the piece before it does not. Otherwise it says more about that one.
        fresh = [n for n in _named(clause) if not parts or n not in _named(parts[-1])]
        if parts and not (fresh and _named(parts[-1])):
            parts[-1] += " " + clause
        else:
            parts.append(clause)
    mood = [m for words, more in PLACES.values() if re.search(rf"\b(?:{words})\b", text) for m in more["mood"]]
    cues, ignored = [], []
    for part in parts:
        names = _named(part)
        if not names:
            continue
        rest = re.sub(r"\b(?:video ?)?games?\b", " ", part)  # what it is for, not a wish for an endless loop
        for pattern in [*(SCENES[n][0] for n in names), *(w for w, _ in PLACES.values()), TALK]:
            rest = re.sub(rf"\b(?:{pattern})\b", " ", rest)
        said, unknown = brief.read(rest)
        both = _two_ways(part, names)
        for scene in names[:2 if both else 1]:
            wanted = SCENES[scene][2]
            # Three moods at most: the scene's own, unless the words name others.
            cue: Wishes = {**wanted, **said, "mood": list(dict.fromkeys([*said.get("mood", [])[:2], *wanted.get("mood", []), *mood]))[:3]}
            if re.search(rf"\b(?:{TALK})\b", part):
                cue["purpose"] = "background"  # voices come first
            cues.append({**cue, "scene": scene, **({"choice": part.strip()} if both else {})})
        ignored += [w for w in unknown if w.strip("'") not in FRAME]
    seen: dict[str, Wishes] = {}
    for cue in cues:  # one piece for each scene
        seen.setdefault(cue["scene"], cue)
    kept = list(seen.values())
    left = [f"'{c['scene']}' (left out, so that the first {MOST} pieces are strong)" for c in kept[MOST:]]
    cues, ignored = sorted(kept[:MOST], key=lambda c: -SCENES[c["scene"]][1]), left + ignored
    return cues, list(dict.fromkeys(ignored))


def one_world(cues: list[Wishes], seed: int, minutes: float) -> list[Wishes]:
    """Give every piece the first one's idea and home note. Tempo, players and chords stay their own."""
    made: list[Wishes] = []
    for i, cue in enumerate(cues):
        cue = {"seed": seed + i, "minutes": minutes, **{k: v for k, v in cue.items() if k not in ("scene", "choice")}}
        if made:
            tonic = made[0]["key"].split()[0]
            cue["key"] = f"{tonic} {cue.get('key', 'D minor').split()[1]}"
            cue["motif"] = made[0]["motif"]
        spec = compose.complete(cue)
        if not made:
            for more in range(20):  # the idea everything rests on has to work as a bare tune
                score = compose.write({**spec, "seeds": {**spec.get("seeds", {}), "melody": seed + more}})
                if not tune.problems(score):
                    break
            cue = {**cue, "seeds": score.spec["seeds"], "key": spec["key"], "motif": [[a / 4, n / 4, d] for a, n, d in score.motif]}
        made.append(cue)
    return made
