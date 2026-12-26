"""The two hundred basic sounds as finished files, in one folder that a game can use at once.

The installed program carries them ready made, as small OGG files. Without those, such as in a copy of the source code, they are made here.
"""

from __future__ import annotations

import json
import shutil
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from . import delivery, library, progress, rights, sandbox
from .errors import DawError
from .files import app_folder, promote, sha256, staging_name
from .fx import basics, godot, vary
from .fx import project as fx

FOLDER, CARRIED, INDEX = "Basic Sounds", "basic-sounds", "sounds.json"
SEED = 1
MAKING = 90  # seconds that it takes to make all of them
GUIDE = """BASIC SOUNDS

200 sounds for every common thing in a game, in several versions each where they repeat. CLI DAW made them from nothing, so they are free
to use, change and sell with your game, without credit. Use them from the first day, and replace the ones that matter most with something
of your own later.

- LIST.txt names all of them.
- In Godot 4: copy this folder into your project, with the .import files. Give a .tres file to an AudioStreamPlayer, and it plays another version each time.
- In any other engine: use the audio files as they are. The ones that end in "_loop" repeat without a seam.
- They are dry, so that your game can add its own rooms. Most are mono, for sounds with a place in the world. Backgrounds are stereo.
- To change one, ask CLI DAW, such as: "a basic laser, darker and heavier".
"""


def _pressed(folder: Path, sounds: list[dict[str, Any]], kept: Path) -> Path:
    """Small copies of finished files. They stay in `kept`, named after the original, so nothing is pressed twice."""
    kept.mkdir(parents=True, exist_ok=True)
    if wanted := [s for s in sounds if not (kept / f"{s['sha256']}.ogg").is_file()]:
        small = delivery.optimize(folder, wanted, "sfx")
        for f in small["files"]:
            staged = staging_name(kept / f["from_sha256"])
            shutil.copyfile(Path(small["folder"]) / f["file"], staged)
            staged.replace(kept / f"{f['from_sha256']}.ogg")
        if small["failed"]:
            raise DawError("pressor_failed", "No small copy: " + ", ".join(f"{f['file']}, {f['reason']}" for f in small["failed"]) + ".")
    result = folder / "pressed"
    result.mkdir()
    for s in sounds:
        shutil.copyfile(kept / f"{s['sha256']}.ogg", result / f"{Path(s['file']).stem}.ogg")
    return result


def _group(name: str, where: Path, kept: Path | None) -> list[dict[str, Any]]:
    """Make one group in a folder of its own, and list what is in it. With `kept`, as small copies."""
    chosen = [b for b in basics.BASICS.values() if b.group == name]
    target = where / basics.GROUPS[name][0]
    with tempfile.TemporaryDirectory(prefix="cli-daw-basic-", ignore_cleanup_errors=True) as temporary:
        project = fx.FxProject.create(Path(temporary) / "p", fx.empty(FOLDER))
        data, made = project.song, {}
        for b in chosen:
            sandbox.check_stop()
            made[b.name] = vary.put(project, data, b.name, {"kind": basics.KIND, "words": b.name, "seed": SEED, "count": b.versions})["sounds"]
        project.commit(data, "Make the basic sounds")
        done = fx.export(project, [])
        folder, end = Path(done["folder"]), "wav"
        if kept:
            folder, end = _pressed(folder, done["sounds"], kept), "ogg"
        target.mkdir(parents=True)
        for names in made.values():
            for n in names:
                shutil.copyfile(folder / f"{n}.{end}", target / f"{n}.{end}")
    more = godot.resources({k: [f"{n}.{end}" for n in names] for k, names in made.items()})
    if kept:
        more |= godot.imports([n for b in chosen if b.loop for n in made[b.name]])
    for file, text in more.items():
        (target / file).write_text(text, encoding="utf-8", newline="\n")
    facts = {s["file"].removesuffix(".wav"): s for s in done["sounds"]}
    return [{"number": b.number, "name": b.name, "about": b.words, "folder": target.name, "files": [f"{n}.{end}" for n in made[b.name]], "loops": b.loop,
             "stereo": b.stereo, "seconds": round(facts[made[b.name][0]]["seconds"], 2), "sha256": [sha256(target / f"{n}.{end}") for n in made[b.name]]} for b in chosen]


def build(target: Path, kept: Path | None = None, say: Any = None) -> dict[str, Any]:
    """Make all of them in a new folder. With a folder for the pressed copies they become small OGG files, which needs FFmpeg.
    One sound that cannot be pressed does not cost the work on the others: after a repair, only that one is pressed again."""
    staged = staging_name(target)
    staged.mkdir(parents=True)
    try:
        def group(name: str) -> tuple[list[dict[str, Any]], str]:
            try:
                made = _group(name, staged, kept)
            except DawError as e:
                return [], e.message
            if say:
                say(basics.GROUPS[name][0])
            return made, ""
        with ThreadPoolExecutor(3 if kept else 1) as pool:
            results = list(pool.map(group, basics.GROUPS))
        if wrong := [message for _, message in results if message]:
            raise DawError("pressor_failed", " ".join(wrong))
        listed = [s for made, _ in results for s in made]
        lines = ["BASIC SOUNDS", ""]
        for about in dict.fromkeys(s["folder"] for s in listed):
            lines += [about, *(f"  {s['number']:>3}  {s['name']:<24}{len(s['files'])} version{'s' if len(s['files']) > 1 else ' '}  {s['seconds']:>6.2f} s{'  repeats' if s['loops'] else ''}"
                               for s in listed if s["folder"] == about), ""]
        index = {"schema_version": 1, "made_by": "CLI DAW", "sounds": listed}
        sheet = rights.effects(FOLDER, [{"file": f, "made": True, "sources": {}} for s in listed for f in s["files"]])
        for file, text in {INDEX: json.dumps(index, indent=1), "LIST.txt": "\n".join(lines), "RIGHTS.txt": sheet, "HOW TO USE.txt": GUIDE}.items():
            (staged / file).write_text(text, encoding="utf-8", newline="\n")
        promote(staged, target)
    finally:
        if staged.exists():
            shutil.rmtree(staged)
    return index


def _index(folder: Path) -> dict[str, Any] | None:
    try:
        found = json.loads((folder / INDEX).read_text(encoding="utf-8"))
        return found if isinstance(found["sounds"], list) and len(found["sounds"]) == len(basics.BASICS) else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def carried() -> Path | None:
    """The finished files inside the installed program."""
    found = app_folder()
    return found / CARRIED if found and _index(found / CARRIED) else None


def place(make: bool = True) -> Path | None:
    """Put them beside the user's own work, once. What is already there is never changed."""
    library.prepare()
    target = library.root() / FOLDER
    if _index(target):
        return target
    if target.exists():  # something else has that name, or it was changed: leave it
        target = next(t for i in range(2, 9999) if _index(t := library.root() / f"{FOLDER} {i}") or not t.exists())
        if target.exists():
            return target
    if source := carried():
        staged = staging_name(target)
        try:
            shutil.copytree(source, staged)
            promote(staged, target)
        finally:
            if staged.exists():
                shutil.rmtree(staged)
    elif make:
        with progress.job(FOLDER, [(about, MAKING / len(basics.GROUPS)) for about, _, _ in basics.GROUPS.values()]):
            build(target, say=progress.step)
    else:
        return None
    return target


def basic_sounds(words: str = "") -> dict[str, Any]:
    """The folder of basic sounds, and the ones that fit the words."""
    chosen = {b.name for b in basics.find(words[:200])}
    if not chosen:
        raise DawError("not_found", f"No basic sound fits '{words[:60]}'.", f"Groups: {', '.join(g[0] for g in basics.GROUPS.values())}. Or make it with make_sound_effects.")
    folder = place()
    assert folder
    listed = (_index(folder) or {"sounds": []})["sounds"]
    whole = len(chosen) == len(basics.BASICS)
    found = [{"name": s["name"], "folder": s["folder"], "files": s["files"], "seconds": s["seconds"], "loops": s["loops"]} for s in listed if s["name"] in chosen]
    return {"folder": str(folder), "count": len(found), "sounds": {g: [s["name"] for s in found if s["folder"] == g] for g in dict.fromkeys(s["folder"] for s in found)} if whole else found,
            "rights": {"clear_for_commercial_games": True, "credit_needed": False, "recordings_used": 0, "sheet": str(folder / "RIGHTS.txt")}}
