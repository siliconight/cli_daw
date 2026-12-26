"""Our own synth. An instrument is a recipe: a small JSON file that the plugin also uses as its saved state.

The plugin checks every name and number in a recipe and refuses what it does not know, so the
limits are written down in one place only (engine/synth/patch.cpp).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .errors import BLOCKED, DawError

PLUGIN_NAME, SUFFIX, MAX_BYTES = "VCSE", ".vcse", 64 * 1024
AMPLIFIER, HEAVY = "Woodgrain", "Iron Current"  # our own guitar amplifiers, which are effects: a small combo, and one with much gain
OURS = (PLUGIN_NAME, AMPLIFIER, HEAVY)
FOLDER = Path(__file__).parent / "instruments"
LICENSE = "Our own instrument, free to use in anything"


def recipe(path: Path) -> dict[str, Any]:
    try:
        with path.open("rb") as f:
            data = f.read(MAX_BYTES + 1)
    except OSError as e:
        raise DawError("patch_missing", f"{path} cannot be read.", "Check the file name.") from e
    try:
        found = json.loads(data)
        if len(data) > MAX_BYTES or found["format"] != "vcse-1" or not isinstance(found["name"], str) or not isinstance(found["sound"], dict):
            raise ValueError
    except (ValueError, KeyError, TypeError, RecursionError):
        raise DawError("patch_invalid", f"{path.name} is not a valid recipe for {PLUGIN_NAME}.", "Compare it with the ones in the instruments folder.") from None
    return found


def patch_state(path: Path) -> bytes:
    return json.dumps(recipe(path), ensure_ascii=False).encode()


def instruments() -> list[dict[str, Any]]:
    """The recipes that come with the program."""
    return [{**recipe(p), "path": p} for p in sorted(FOLDER.glob("*" + SUFFIX))]


def find(name: str) -> dict[str, Any]:
    known = instruments()
    found = [i for i in known if name.lower() in (i["name"].lower(), i["path"].stem)]
    if not found:
        raise DawError("not_found", f"There is no instrument named '{name}'.", f"Choose from: {', '.join(i['name'] for i in known)}.")
    return found[0]


def describe(path: Path) -> dict[str, Any] | None:
    """The same facts the sound library keeps for every other synth."""
    found = recipe(path)
    roles, tags, intent = found.get("roles"), found.get("tags"), found.get("intent", [])
    if not all(isinstance(v, list) and all(isinstance(w, str) for w in v) for v in (roles, tags, intent)):
        return None
    return {"synth": PLUGIN_NAME, "name": found["name"], "roles": sorted(roles), "tags": sorted(tags), "intent": sorted(intent),
            "license": LICENSE if path.resolve().parent == FOLDER.resolve() else "Made by the user"}


def ready(name: str = PLUGIN_NAME) -> bool:
    """Put one of our own plugins on the plugin list. It is built together with the engine and lies next to it,
    so it is trusted exactly as much, and still runs confined."""
    from . import engine
    from .catalog import Catalog, fingerprint
    try:
        path = (engine.engine_path().parent / f"{name}.vst3").resolve()
    except DawError:
        return False
    if not path.is_dir():
        return False
    catalog = Catalog()
    entry = catalog.plugins.get(str(path), {})
    others = [k for k, e in catalog.plugins.items()
              if k != str(path) and any(c["name"] == name for c in e.get("classes", []))]
    if entry.get("fingerprint") != fingerprint(path) or others or entry["status"] in ("missing", "changed"):
        for key in others:  # a copy elsewhere, for use in another DAW
            del catalog.plugins[key]
        entry = catalog.approve(path)
    return entry["status"] == "ready"  # one that crashed stays out until it is built again


def role(found: dict[str, Any]) -> str:
    """The part an instrument is for, or its event if it is a sound effect."""
    return found["roles"][0] if found["roles"] else found["name"].lower()


# What each kind of instrument plays to show itself: (beat, length, pitch, force)
_SCALE = [0, 3, 5, 7, 10, 12]
PHRASES: dict[str, list[tuple[float, float, int, float]]] = {
    "bass": [(0, 1.8, 28, .9), (2, .4, 40, .7), (2.5, .4, 28, .85), (3, .9, 31, .8), (4, .2, 33, .5), (4.5, .2, 33, .7), (5, .2, 33, .9),
             (5.5, .2, 33, 1), (6, 1.8, 35, .6), (8, 3.6, 28, .95)],
    "lead": [(0, 1.45, 64, .6), (1.4, .7, 67, .7), (2, 1.9, 71, .85), (4, .9, 69, .6), (4.8, .9, 67, .5), (5.6, 2.2, 64, .7), (8, .5, 76, .8),
             (8.5, 3, 74, .95)],
    "keys": [*((i * .5, .5, 57 + s, .45 + .09 * i) for i, s in enumerate(_SCALE)), (3.5, 2, 72, .9), (3.5, 2, 64, .7), (3.5, 2, 57, .7),
             (6, .5, 81, .5), (6.5, .5, 84, .7), (7, 3, 88, .85)],
    "pad": [*((0, 3.9, p, .6) for p in (45, 57, 60, 64)), *((4, 5, p, .75) for p in (41, 57, 60, 65))],
    **{drum: [(i * .5, .3, key, f) for i, f in enumerate((1, .35, .6, .35, .95, .4, .7, .5, 1, .35, .6, .45, 1, .7, .85, 1))]
       for drum, key in (("kick", 36), ("snare", 60), ("perc", 60))},
    # Effects: the length of the note is the length of the event
    "impact": [(0, 1, 36, 1), (6, .4, 43, .6)], "riser": [(0, 8, 48, .95)], "transition": [(0, 2.5, 60, .9), (5, 2.5, 67, .6)],
    "texture": [(0, 12, 40, .8), (0, 12, 47, .6)],
    "signal": [(0, .3, 76, .8), (.3, .6, 83, .9), (3, .3, 79, .9), (3.4, .3, 79, .9), (3.8, .6, 72, 1)],
    "hat": [(i * .5, .25, 60 + 4 * (i % 4 == 2), .45 + .5 * (i % 2 == 0)) for i in range(16)],
}


def write_phrase(role: str, out: Path, notes: list[tuple[float, float, int, float]] | None = None) -> float:
    """Saves the phrase as MIDI. Returns its length in seconds, with room for the last note to end."""
    import mido
    notes = notes or PHRASES.get(role, PHRASES["lead"])
    events = sorted([(round(at * 960), 1, p, round(1 + 126 * f)) for at, _, p, f in notes] +
                    [(round((at + length) * 960), 0, p, 0) for at, length, p, _ in notes])
    track, now = mido.MidiTrack([mido.MetaMessage("set_tempo", tempo=600_000)]), 0
    for at, on, p, v in events:
        track.append(mido.Message("note_on" if on else "note_off", note=p, velocity=v, time=at - now))
        now = at
    file = mido.MidiFile(ticks_per_beat=960)
    file.tracks.append(track)
    file.save(out)
    return now / 960 * 0.6 + 1.5
