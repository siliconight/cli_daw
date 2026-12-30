"""Choices for people who would rather pick than write: the same few for a person, a script and an AI app.

They become the same values that a sentence becomes, so both ways can be mixed. A choice counts more than a word.
"""

from __future__ import annotations

from typing import Any

import jsonschema

from .errors import DawError

SPEED = {"very slow": 60, "slow": 74, "medium": 96, "fast": 124, "very fast": 144}  # beats per minute
TONE: dict[str, dict[str, list[str]]] = {"very dark": {"mood": ["dark"], "avoid": ["bright"]}, "dark": {"mood": ["dark"]}, "neutral": {},
                                         "bright": {"mood": ["bright"]}, "very bright": {"mood": ["bright"], "avoid": ["dark"]}}
FULLNESS = {"sparse": 0.2, "light": 0.35, "medium": 0.5, "full": 0.7, "dense": 0.85}
INSTRUMENTS = {"mixed": "some", "recorded": "all", "synths": "none"}
# mood: the composer's own words for it, whether it leans to major or minor, and a groove if it needs one
MOOD: dict[str, tuple[list[str], str, str]] = {
    "sad": (["melancholic"], "minor", ""), "melancholy": (["melancholic", "nostalgic"], "minor", ""), "happy": (["hopeful", "bright"], "major", ""),
    "playful": (["hopeful", "energetic"], "major", ""), "hopeful": (["hopeful"], "major", ""), "heroic": (["hopeful", "energetic"], "major", ""),
    "groovy": (["energetic", "warm"], "minor", "funk"), "energetic": (["energetic"], "minor", ""), "calm": (["serene"], "major", ""), "dreamy": (["dreamy"], "major", ""),
    "warm": (["warm"], "major", ""), "cold": (["cold"], "minor", ""), "nostalgic": (["nostalgic"], "minor", ""), "tense": (["tense"], "minor", ""),
    "scary": (["unsettling", "dark"], "minor", ""), "angry": (["aggressive"], "minor", ""), "gritty": (["gritty"], "minor", "")}

_pick = lambda options, about: {"type": "string", "enum": list(options), "description": about}  # noqa: E731


def _object(properties: dict[str, Any], about: str) -> dict[str, Any]:
    return {"type": "object", "additionalProperties": False, "properties": properties, "description": about}


SONG = _object({
    "mood": {"type": "array", "items": {"type": "string", "enum": list(MOOD)}, "minItems": 1, "maxItems": 3, "uniqueItems": True, "description": "One to three feelings"},
    "speed": _pick(SPEED, "How fast it moves"),
    "bpm": {"type": "integer", "minimum": 50, "maximum": 180, "description": "The exact speed, instead of speed"},
    "tone": _pick(TONE, "The color of the sounds"),
    "fullness": _pick(FULLNESS, "How much is going on"),
    "scale": _pick(("major", "minor"), "Major is mostly brighter, minor darker"),
    "instruments": _pick(INSTRUMENTS, "Real recorded instruments, synths, or both"),
    "drums": {"type": "boolean", "description": "Whether there are drums"},
    "loop": {"type": "boolean", "description": "Whether it repeats without a gap, for a game"},
    "minutes": {"type": "number", "minimum": 0.25, "maximum": 6}}, "Choices instead of, or besides, a sentence")

# Each choice is a word that the sound designer knows already.
_EFFECT_WORDS = {
    "weight": {"light": "light", "medium": "", "heavy": "heavy"}, "tone": {"dark": "dark", "neutral": "", "bright": "bright"},
    "distance": {"close": "close", "medium": "", "far": "distant"}, "room": {"dry": "dry", "medium": "", "echoing": "echoing"},
    "texture": {"smooth": "smooth", "medium": "", "crunchy": "crunchy", "squishy": "squishy"},
    "feel": {"gentle": "gentle", "neutral": "", "aggressive": "aggressive", "scary": "scary", "friendly": "friendly"},
    "length": {"short": "short", "medium": "", "long": "long"}}
_ABOUT = {"weight": "Small and light, or big and heavy", "tone": "Muffled or crisp", "distance": "How far away it is", "room": "How much the room answers",
          "texture": "The surface", "feel": "The character", "length": "How long it lasts"}
MATERIALS = ("metal", "wood", "stone", "glass", "gravel", "snow", "mud", "grass")


def effect_schema() -> dict[str, Any]:
    from .fx.places import PLACES
    from .fx.recipes import RECIPES, UNNAMED
    return _object({"kind": _pick(sorted("footsteps" if k == "footstep" else k for k in RECIPES if k not in UNNAMED), "What makes the sound"), "material": _pick(MATERIALS, "What it is made of, or stands on"),
                    "place": _pick(sorted(p.replace("_", " ") for p in PLACES), "Where it happens"),
                    **{k: _pick(v, _ABOUT[k]) for k, v in _EFFECT_WORDS.items()}}, "Choices instead of, or besides, a sentence")


def _check(chosen: dict[str, Any], schema: dict[str, Any]) -> None:
    if error := jsonschema.exceptions.best_match(jsonschema.Draft202012Validator(schema).iter_errors(chosen)):
        where = ".".join(map(str, error.absolute_path))
        raise DawError("invalid_input", f"{where + ': ' if where else ''}{error.message[:200]}", "See every choice with 'daw settings'.")


def song(chosen: dict[str, Any]) -> dict[str, Any]:
    """The composer's own values for these choices."""
    _check(chosen, SONG)
    moods = [MOOD[m] for m in chosen.get("mood", [])]
    tone = TONE[chosen.get("tone", "neutral")]
    wishes: dict[str, Any] = {}
    if mood := list(dict.fromkeys([w for words, _, _ in moods for w in words] + tone.get("mood", []))):
        wishes["mood"] = [m for m in mood if m not in tone.get("avoid", [])]
    if "avoid" in tone:
        wishes["avoid"] = tone["avoid"]
    if "bpm" in chosen or "speed" in chosen:
        wishes["bpm"] = float(chosen.get("bpm") or SPEED[chosen["speed"]])
    if scale := chosen.get("scale") or (moods[0][1] if moods else ""):
        wishes["key"] = f"D {scale}"  # the home note is drawn anew for every song
    if groove := next((g for _, _, g in moods if g), ""):
        wishes["groove"] = groove
    if "fullness" in chosen:
        wishes["density"] = FULLNESS[chosen["fullness"]]
    if "instruments" in chosen:
        wishes["sounds"] = {"recorded": INSTRUMENTS[chosen["instruments"]]}
    if "drums" in chosen:
        wishes["drums"] = chosen["drums"]
    if chosen.get("loop"):
        wishes["shape"] = "seamless"
    if "minutes" in chosen:
        wishes["minutes"] = chosen["minutes"]
    return wishes


def effect(chosen: dict[str, Any], text: str = "") -> str:
    """A sentence for these choices, around the one that was written."""
    _check(chosen, effect_schema())
    words = [_EFFECT_WORDS[k][chosen[k]] for k in _EFFECT_WORDS if k in chosen]
    named = [chosen[k] for k in ("material", "kind") if k in chosen]
    return " ".join([*(w for w in words if w), *named, text, *(["in a", chosen["place"]] if "place" in chosen else [])]).strip()


def read(pairs: list[str], schema: dict[str, Any]) -> dict[str, Any]:
    """NAME=CHOICE pairs from a command line. Several moods are separated by commas."""
    found: dict[str, Any] = {}
    for pair in pairs:
        name, _, value = pair.partition("=")
        kind = schema["properties"].get(name.strip().lower(), {}).get("type")
        value, name = value.strip().lower(), name.strip().lower()
        try:
            found[name] = [v.strip() for v in value.split(",")] if kind == "array" else {"yes": True, "true": True, "no": False, "false": False}[value] if kind == "boolean" \
                else int(value) if kind == "integer" else float(value) if kind == "number" else value
        except (ValueError, KeyError):
            raise DawError("invalid_input", f"'{pair[:80]}' cannot be read.", "Write it like mood=sad,calm or drums=no. See every choice with 'daw settings'.") from None
    return found


def shown(schema: dict[str, Any]) -> list[str]:
    lines = []
    for name, p in schema["properties"].items():
        options = p.get("enum") or p.get("items", {}).get("enum") or (["yes", "no"] if p["type"] == "boolean" else [f"{p['minimum']} to {p['maximum']}"])
        lines.append(f"  {name:<12} {', '.join(options)}" + (f"   ({p['description']})" if "description" in p else ""))
    return lines
