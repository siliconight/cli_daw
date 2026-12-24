"""The few things a person or their AI app asks for: make sounds, change them, take a change back, and see what there is.

Every project is known by its name and lives in the library folder. Nothing here takes a path, runs a command or reaches the network,
so the worst that a bad request can do is make a sound that nobody wanted.
"""

from __future__ import annotations

import secrets
from argparse import Namespace
from pathlib import Path
from typing import Any

from . import library, rights
from .errors import DawError
from .fx import commands
from .fx import project as fx
from .fx.recipes import RECIPES, SCENES, TRAITS

WORDS, MOST = 1000, 60


def _text(request: str) -> str:
    text = " ".join(str(request).split())
    if not text:
        raise DawError("invalid_input", "Say what it should sound like, such as 'heavy footsteps on gravel'.")
    if len(text) > WORDS:
        raise DawError("invalid_input", f"That is longer than {WORDS} characters.", "Describe the sounds in one or two sentences.")
    return text


def _deliver(project: fx.FxProject, folder: Path) -> dict[str, Any]:
    done = fx.export(project, [], "godot")
    where = library.deliver(Path(done["folder"]), folder)
    sources = {k: o for s in done["sounds"] for k, o in s["sources"].items()}
    return {"project": folder.name, "folder": str(where), "sounds": _families(project, done["sounds"]),
            "rights": {"clear_for_commercial_games": all(rights.clear(o) for o in sources.values()), "credit_needed": False,
                       "recordings_used": len(sources), "sheet": str(where / "RIGHTS.txt")}}


def _families(project: fx.FxProject, sounds: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for s in sounds:
        name = s["file"].removesuffix(".wav")
        result.setdefault(project.song["sounds"][name].get("family", name), []).append({"file": s["file"], "seconds": round(s["seconds"], 2), "loops": s["loop"]})
    return result


def make_effects(request: str, project: str = "", count: int | None = None, seconds: float | None = None) -> dict[str, Any]:
    """Make the sounds that a sentence asks for. A project that exists gets them added."""
    text = _text(request)
    known = [p["name"].lower() for p in library.listing("effects")]
    folder = library.find("effects", project) if project and library.title(project).lower() in known else library.new("effects", project or text)
    if (seconds is not None and not 0.05 <= seconds <= 120) or (count is not None and not 1 <= count <= MOST):
        raise DawError("invalid_input", f"Ask for 1 to {MOST} sounds of 0.05 to 120 seconds.")
    fresh = not folder.exists()
    try:
        made, facts, lines = commands.make(Namespace(project=str(folder / library.WORKING), text=text, count=count, seconds=seconds, name=None, title=folder.name,
                                                     seed=secrets.randbelow(10**6) + 1), MOST)  # so that two people never get the same sounds
        result = _deliver(made, folder)
    except DawError:
        if fresh and folder.is_dir() and not any(p.name != library.WORKING for p in folder.iterdir()):
            library.discard(folder)
        raise
    except Exception:
        if fresh:
            library.discard(folder)
        raise
    new = [f["family"] for f in facts["families"]]
    return {**result, "new": new, "not_understood": facts["unknown"], "notes": [n.strip() for n in lines if "different enough" in n or "Not made" in n]}


def change_effects(project: str, sound: str, request: str, count: int | None = None) -> dict[str, Any]:
    folder = library.find("effects", project)
    if count is not None and not 1 <= count <= MOST:
        raise DawError("invalid_input", f"Ask for 1 to {MOST} sounds.")
    opened = fx.FxProject.open(folder / library.WORKING)
    known = opened.song.get("families", {})
    name = sound if sound in known else opened.song["sounds"].get(sound, {}).get("family", sound)
    if name not in known and len(close := [k for k in known if sound and sound.lower().replace(" ", "_") in k]) == 1:
        name = close[0]  # "creature" is clear enough when only one sound has that word
    if name not in known:
        raise DawError("not_found", f"'{sound[:60]}' is not in this project.", f"Its sounds: {', '.join(known)}.")
    changed, _, lines = commands.change(Namespace(project=str(folder / library.WORKING), name=name, text=_text(request), count=count))
    return {**_deliver(changed, folder), "changed": name, "notes": [n for n in lines if "different enough" in n]}


def undo_effects(project: str) -> dict[str, Any]:
    """Take back the last change. The version it made stays on disk, and a new one is written without it."""
    folder = library.find("effects", project)
    opened = fx.FxProject.open(folder / library.WORKING)
    if not opened.song["sounds"]:
        raise DawError("nothing_to_undo", "There is nothing to undo.")
    action = opened.undo()
    if not opened.song["sounds"]:
        opened.redo()
        raise DawError("nothing_to_undo", "That was the first request of this project, so nothing would be left.", "Make a new project instead.")
    return {**_deliver(opened, folder), "undone": action}


def show_effects(project: str) -> dict[str, Any]:
    folder = library.find("effects", project)
    opened = fx.FxProject.open(folder / library.WORKING)
    done = library.versions(folder)
    return {"project": folder.name, "folder": str(done[-1][1] if done else folder), "versions": len(done),
            "sounds": {name: {"asked_for": f["words"], "count": sum(s.get("family") == name for s in opened.song["sounds"].values())}
                       for name, f in opened.song.get("families", {}).items()}}


def projects() -> dict[str, Any]:
    return {"folder": str(library.root()), "projects": [p for kind in library.KINDS for p in library.listing(kind)]}


def help_effects() -> dict[str, Any]:
    from .fx.places import PLACES
    from .fx.repeats import SAYS
    return {"kinds": [k for k in RECIPES if k != "hit"], "scenes": {k: ", ".join(s[2]) for k, s in SCENES.items()},
            "character": {"more": [a.split()[0] for a, _ in TRAITS.values() if a], "less": [b.split()[0] for _, b in TRAITS.values() if b]},
            "materials": ["metal", "wood", "stone", "glass", "gravel", "snow", "mud", "grass", "leather"],
            "places": [p.replace("_", " ") for p in PLACES], "echoes": list(SAYS.values()),
            "examples": ["sword clashes and bow shots for a medieval fight in a cave", "8 heavy footsteps on gravel", "distant explosion",
                         "large creature roar, wet and scary", "loopable rain on a metal roof", "laser with a tape echo"]}
