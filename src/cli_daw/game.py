"""One sentence about a whole game becomes a list of all the music and sounds it needs, and then one folder for the game engine.

"Everything for a game at war in a medieval, a modern and a futuristic world" gives a menu theme, victory and defeat, and for each world
calm music, battle music, the theme of its faction and a set of effects. Each piece is an ordinary project, so it can be changed by itself.
The list is saved, so work that was stopped goes on where it was.
"""

from __future__ import annotations

import difflib
import json
import re
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any

from . import delivery, library, meter, music_setup, naming, progress, rights, sandbox, studio
from .errors import BLOCKED, DawError
from .files import save_own_json, sha256
from .fx import godot
from .wavefile import decode, encode, loops, say_loop

KIND, PLAN = "games", "game.json"

# World: the words for it, who fights there, how its music sounds, its effects, and the backgrounds that loop.
WORLDS: dict[str, tuple[str, str, str, str, str]] = {
    "medieval": ("medieval middle ages castle castles knight knights kingdom kingdoms viking vikings fantasy", "knights", "medieval orchestra",
                 "4 sword swings, 4 sword clashes, 4 bow shots, 4 arrow hits, 4 armor hits, 3 shield blocks, 6 heavy footsteps on stone, 6 footsteps on grass, 2 wooden doors", "wind, fire"),
    "modern": ("modern present contemporary today soldier soldiers military army tank tanks gun guns city", "soldiers", "gritty",
               "4 gunshots, 3 distant gunshots, 3 explosions, 3 distant explosions, 4 metal impacts, 6 footsteps on gravel, 3 glass shatters, 2 metal doors", "city, engine"),
    "futuristic": ("futuristic future sci-fi scifi space cyberpunk robot robots alien aliens starship starships spaceship spaceships galactic", "starfleet", "electronic cold",
                   "4 laser shots, 3 energy shields, 3 aggressive explosions, 4 whooshes, 6 footsteps on metal, 2 metal doors, 2 alarms", "spaceship, energy field"),
    "horror": ("horror haunted zombie zombies nightmare ghost ghosts", "monsters", "eerie",
               "4 scary creatures, 3 screams, 6 footsteps on wood, 2 wooden doors, 3 glass shatters, 3 scary whooshes", "wind, rain"),
    "adventure": ("adventure", "heroes", "adventure", "4 sword swings, 4 whooshes, 6 footsteps on grass, 6 footsteps on stone, 3 spells, 2 wooden doors", "wind, stream")}
# What sets the music of one world apart from the others, beyond its words. Medieval gets this from its orchestra.
LOOKS: dict[str, dict[str, dict[str, Any]]] = {
    "modern": {"battle": {"template": "trip-hop", "band": "electric", "bpm": 100, "groove": "boom-bap", "chords": "pedal", "density": 0.7},
               "explore": {"template": "trip-hop", "band": "trio", "bpm": 72, "groove": "half-time", "chords": "vamp", "density": 0.3},
               "faction": {"template": "trip-hop", "band": "electric", "bpm": 86, "groove": "half-time", "chords": "descent"}},
    "futuristic": {"battle": {"template": "cyberpunk", "band": "cyberpunk", "bpm": 128, "chords": "drone"}, "explore": {"band": "drift", "bpm": 60, "chords": "drone"},
                   "faction": {"template": "synthwave", "band": "layered", "bpm": 110, "chords": "loop"}},
    "horror": {"battle": {"bpm": 116, "chords": "pedal", "groove": "half-time"}}}
MENU_SOUNDS = "2 clicks, 2 confirms, 2 errors, 2 pickups"
_PEACE = re.compile(r"\b(?:cozy|farm\w*|puzzle\w*|peaceful|relax\w*|no (?:fight\w*|combat|battles?|violence))\b")
_MUSIC, _SOUNDS = re.compile(r"\b(?:music|soundtrack|songs?|themes?)\b"), re.compile(r"\b(?:sounds?|effects?|sfx|fx)\b")
MOST_WORLDS = 4
# How loud each kind of music is in a game, in LUFS. Calm music stays under the fight, so a change of music means something.
LEVELS, QUIETEST = {"battle": -16.0, "victory": -16.0, "faction": -17.0, "menu": -18.0, "explore": -18.0, "defeat": -18.0}, 3.0


def _worlds(text: str) -> list[str]:
    """The worlds that are named, in order. A typo is forgiven in words that are long enough to be sure."""
    vocabulary = {w: name for name, (words, *_) in WORLDS.items() for w in words.split()}
    long, found = [w for w in vocabulary if len(w) > 5], []
    for word in re.findall(r"[a-z][a-z'-]*", text.lower()):
        near = difflib.get_close_matches(word, long, 1, 0.78) if len(word) > 5 and word not in vocabulary else []
        name = vocabulary.get(word) or (vocabulary[near[0]] if near else None)
        if name and name not in found:
            found.append(name)
    return found[:MOST_WORLDS] or ["adventure"]


def _items(text: str) -> list[dict[str, Any]]:
    """Everything the game needs, the most important first, so that a list cut short is still useful."""
    low = text.lower()
    music, sounds = bool(_MUSIC.search(low)), bool(_SOUNDS.search(low))
    if music == sounds or re.search(r"\b(?:everything|audio)\b", low):
        music = sounds = True
    fight, worlds, items = not _PEACE.search(low), _worlds(low), []

    def song(world: str, moment: str, words: str, minutes: float, loop: bool = True) -> None:
        items.append({"id": f"{world}_{moment}", "kind": "music", "world": world, "moment": moment, "request": words, "minutes": minutes, "loops": loop})

    def effects(world: str, moment: str, words: str, seconds: float | None = None) -> None:
        items.append({"id": f"{world}_{moment}", "kind": "effects", "world": world, "moment": moment, "request": words, "seconds": seconds, "loops": bool(seconds)})
    if music:
        song("game", "menu", f"main menu music, {WORLDS[worlds[0]][2] if len(worlds) == 1 else 'dreamy'}", 1)
    if sounds:
        effects("game", "menu_sounds", MENU_SOUNDS)
    for world in worlds:
        _, faction, style, shots, around = WORLDS[world]
        if music and fight:
            song(world, "battle", f"{style} battle music", 1)
        if music:
            song(world, "explore", f"calm {style} exploring music", 1)
            song(world, "faction", f"{'proud heroic' if world != 'horror' else 'dark'} {style} theme for {faction}", 0.75)
        if sounds:
            effects(world, "sounds", shots)
            effects(world, "background", f"loopable {around}", 12)
    if music:
        song("game", "victory", "triumphant victory music", 0.25, False)
        if fight:
            song("game", "defeat", "sad music after losing, slow", 0.25, False)
    return items


NAMES = ("standard", "simple")  # SFX_Sword_Swing_Medieval_01, or medieval_whoosh_sword_01 as games before 0.7.1 have it
FILES = ("small", "wav")  # small OGG files made by Pressor, or the full-size WAV files as they are


def _file(folder: Path) -> Path:
    return folder / library.WORKING / PLAN


def _open(name: str) -> tuple[Path, dict[str, Any]]:
    folder = library.find(KIND, name)
    try:
        plan = json.loads(_file(folder).read_text(encoding="utf-8"))
        known = {i["id"]: i for i in _items(plan["request"])}
        # The list is written anew from the request. From the file come only choices, and names that are looked up in the library.
        items = [{**known[i["id"]], "project": library.title(i["project"]) if i.get("project") else ""} for i in plan["items"] if i["id"] in known]
        return folder, {"request": str(plan["request"]), "items": items, "files": plan.get("files") if plan.get("files") in FILES else FILES[0],
                        "names": plan.get("names") if plan.get("names") in NAMES else "simple"}  # an older game keeps the names that its scenes point to
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        raise DawError("invalid_project", f"The list of {folder.name} cannot be read.", "Plan the game again under a new name.") from None


def _save(folder: Path, plan: dict[str, Any]) -> None:
    save_own_json(_file(folder), {"schema_version": 1, "request": plan["request"], "files": plan["files"], "names": plan["names"], "items": [{"id": i["id"], "project": i.get("project", "")} for i in plan["items"]]})


def _made(item: dict[str, Any]) -> Path | None:
    """The newest finished version of a piece, if there is one."""
    if not item.get("project"):
        return None
    folder = library.folder(item["kind"], item["project"])
    done = library.versions(folder) if folder.is_dir() else []
    return done[-1][1] if done else None


def _look(item: dict[str, Any], items: list[dict[str, Any]]) -> dict[str, Any]:
    """How a piece should sound beside the others: the style of its world, and the melody idea and home note of the first piece made for it."""
    look = dict(LOOKS.get(item["world"], {}).get(item["moment"], {}))
    first = next((i for i in items if i is not item and i["kind"] == "music" and i["world"] == item["world"] != "game" and _made(i)), None)
    if first:
        spec = studio.Project.open(library.folder("music", first["project"]) / library.WORKING).song.get("composition", {}).get("spec", {})
        if spec.get("motif") and spec.get("key"):
            mode = "major" if item["moment"] == "faction" and item["world"] != "horror" else spec["key"].split()[1]
            look |= {"motif": spec["motif"], "key": f"{spec['key'].split()[0]} {mode}"}
    return look


def _facts(folder: Path, plan: dict[str, Any]) -> dict[str, Any]:
    items = [{k: i[k] for k in ("id", "kind", "request", "loops")} | {"done": bool(_made(i)), "project": i.get("project", "")} for i in plan["items"]]
    left = [i for i in items if not i["done"]]
    return {"game": folder.name, "request": plan["request"], "files": plan["files"], "names": plan["names"], "pieces": items, "left": len(left),
            "minutes_left": round(sum(_seconds(i) for i in plan["items"] if not _made(i)) / 60 + 0.5), "needs_music_setup": any(i["kind"] == "music" for i in left) and not music_setup.ready()}


def plan(request: str, name: str = "", leave_out: list[str] | None = None) -> dict[str, Any]:
    """Write down what the game needs. Nothing is made yet."""
    text = studio._text(request)
    items = _items(text)
    unknown = [i for i in leave_out or [] if not any(i in (x["id"], x["world"], x["moment"], x["kind"]) for x in items)]
    if unknown:
        raise DawError("invalid_input", f"'{unknown[0][:60]}' is not in the list.", f"It has: {', '.join(i['id'] for i in items)}.")
    items = [i for i in items if not {i["id"], i["world"], i["moment"], i["kind"]} & set(leave_out or [])]
    if not items:
        raise DawError("invalid_input", "That leaves nothing to make.")
    folder = library.new(KIND, name or " ".join([*dict.fromkeys(i["world"].title() for i in items if i["world"] != "game"), "Game"]))
    _file(folder).parent.mkdir(parents=True)
    made = {"request": text, "items": items, "files": FILES[0], "names": NAMES[0]}
    _save(folder, made)
    return _facts(folder, made)


def show(name: str) -> dict[str, Any]:
    return _facts(*_open(name))


def choose(name: str, files: str | None = None, names: str | None = None) -> dict[str, Any]:
    """Small files or full-size ones, and which sort of names, from now on. Changes nothing that was made."""
    folder, now = _open(name)
    for key, asked, known in (("files", files, FILES), ("names", names, NAMES)):
        if asked is not None and asked not in known:
            raise DawError("invalid_input", f"'{asked[:30]}' is not a choice for {key}.", f"Choose from: {', '.join(known)}.")
        now[key] = asked or now[key]
    _save(folder, now)
    return _facts(folder, now)


def make(name: str, most: int | None = None, files: str | None = None, names: str | None = None) -> dict[str, Any]:
    """Make what is still missing, then put everything into one folder for the game. `most` stops after so many pieces, and `files` and `names` are remembered."""
    if files or names:
        choose(name, files, names)
    folder, now = _open(name)
    left = [i for i in now["items"] if not _made(i)]
    if any(i["kind"] == "music" for i in left):
        music_setup.need()
    failed = []
    steps = [(_called(i), _seconds(i)) for i in left[:most]] + [(progress.SORT, progress.usual(progress.SORT))]
    with progress.job(folder.name, steps, pieces=True):
        _make(folder, now, left[:most], failed)
        result = collect(name) if any(map(_made, now["items"])) else {"game": folder.name}
    return {**result, "left": sum(not _made(i) for i in now["items"]), "failed": failed}


def _called(item: dict[str, Any]) -> str:
    return item["id"].replace("_", " ")


def _seconds(item: dict[str, Any]) -> float:
    """How long a piece usually takes to make on this computer."""
    if item["kind"] == "music":
        return sum(progress.usual(s, progress.size_of(item["minutes"] or studio.USUAL)) for s in progress.SONG)
    return progress.usual(progress.EFFECTS) + progress.usual(progress.SAVE)


def _make(folder: Path, now: dict[str, Any], left: list[dict[str, Any]], failed: list[dict[str, str]]) -> None:
    for item in left:
        studio._say(_called(item))
        title = f"{folder.name[:16].strip()} {item['id'].replace('_', ' ').title()}"
        try:
            if item["kind"] == "music":
                done = studio.make_song(item["request"], title, item["minutes"], {"loop": True} if item["loops"] else None, export=["wav"], look=_look(item, now["items"]))["songs"][0]
            else:
                done = studio.make_effects(item["request"], library.new("effects", title).name, seconds=item["seconds"], export=["wav"])
        except DawError as e:
            if e.exit_code == BLOCKED or e.code in ("disk_full", "write_failed"):
                raise  # the next piece would meet the same trouble
            failed.append({"piece": item["id"], "reason": e.message})
            continue
        item["project"] = done["project"]
        _save(folder, now)


def _gather(items: list[dict[str, Any]], work: Path, names: str = "simple") -> tuple[list[dict[str, Any]], dict[str, dict[str, list[str]]]]:
    """Copy the finished files under names that say what they are for. Gives each file's facts, and the effects of each world by kind."""
    files: list[dict[str, Any]] = []
    families: dict[str, dict[str, list[str]]] = {}
    taken: set[str] = set()
    for item in items:
        if not (made := _made(item)):
            continue
        if item["kind"] == "music":
            named, project = {f"{item['project']}.wav": (item["id"], "")}, library.folder("music", item["project"])
            song = studio.Project.open(project / library.WORKING).song
            beat = {"bpm": song["tempo_map"][0]["bpm"], "bar": song["meter_map"][0]["numerator"]}
        else:
            shown, named, beat = studio.fx.FxProject.open(library.folder("effects", item["project"]) / library.WORKING).song["sounds"], {}, {}
            for path in sorted(made.glob("*.wav")):
                family = shown.get(path.stem, {}).get("family", path.stem)
                named[path.name] = (f"{item['world']}_{path.stem}", family)
        titles: dict[str, str] = {}
        for source, (simple, family) in named.items():
            stem = simple
            if names == "standard":
                goes_on = item["loops"] if item["kind"] == "music" else loops((made / source).read_bytes())
                if family not in titles:
                    titles[family] = naming.apart(naming.effect(family, item["world"], goes_on, item["moment"] == "background") if family
                                                  else naming.music(item["world"], item["moment"], goes_on), taken)
                number = re.search(r"_(\d+)$", simple) if family else None
                stem = f"{titles[family]}_{int(number[1]) if number else 1:02d}"
            path = work / f"{stem}.wav"
            shutil.copyfile(made / source, path)
            if item["kind"] == "music" and item["loops"]:
                path.write_bytes(say_loop(path.read_bytes()))  # songs of 0.7.0 and older did not say so themselves
            files.append({"file": path.name, "sha256": sha256(path), "loop": loops(path.read_bytes()), "kind": item["kind"], "world": item["world"], "moment": item["moment"], "simple": simple, "family": family, "title": titles.get(family, family or simple),
                          "from": item["id"], **beat})
            if family:
                families.setdefault(item["world"], {}).setdefault(family, []).append(stem)
    return files, families


def _level(files: list[dict[str, Any]], work: Path) -> None:
    """Set the songs of a game to levels that fit each other. Songs are only turned down, so nothing can clip. The quietest one
    decides how far the others come down, up to a limit."""
    songs = [(f, decode((work / f["file"]).read_bytes())) for f in files if f["kind"] == "music"]
    loud = [meter.loudness(a.samples, a.rate) - LEVELS[f["moment"]] for f, a in songs]
    heard = [over for over in loud if over > -40]  # silence has no level to meet
    goal = max(-QUIETEST, min([0.0, *heard]))
    for (f, audio), over in zip(songs, loud):
        if over > goal:
            (work / f["file"]).write_bytes(encode(audio.samples * 10 ** ((goal - over) / 20), audio.rate, 2, f["loop"]))
            f["sha256"] = sha256(work / f["file"])


def _assets(game: str, files: list[dict[str, Any]], staged: Path, standard: bool) -> dict[str, Any]:
    """A list for programs: every file, what it is, how to play it, and where its rights are written down. An id stays the same when a file is made again or gets another name."""
    rows = []
    for f in files:
        music = f["kind"] == "music"
        place = f"{'music' if music else 'sounds/' + f['world']}/{f['name']}"
        rows.append({"assetId": str(uuid.uuid5(uuid.NAMESPACE_OID, f"cli-daw/{game}/{f['simple']}")), "filename": f["name"], "path": place, **(naming.card(f["name"]) if standard else {}),
                     "world": f["world"], "sound": f["moment"] if music else f["family"], "loop": f["loop"], "simpleName": f["simple"],
                     **({"bpm": f["bpm"], "beatsInABar": f["bar"]} if "bpm" in f else {}),
                     "play": f'GameAudio.{"music" if music else "sound"}("{f["world"]}", "{f["moment"] if music else f["family"]}")',
                     "sha256": sha256(staged / place), "rights": f"rights/{f['from']}.txt"})
    return {"schemaVersion": 1, "game": game, "names": "standard" if standard else "simple", "assets": rows}


def _sheet(name: str, items: list[dict[str, Any]], staged: Path) -> bool:
    """One short rights sheet for the game, and the full sheet of every piece in a folder beside it."""
    lines, clear = [], True
    (staged / "rights").mkdir()
    for item in items:
        if not (made := _made(item)):
            continue
        text = (made / "RIGHTS.txt").read_text(encoding="utf-8")
        yes = "Use in a commercial game, film or video:  YES" in text and studio.owned(item["kind"], item["project"])
        clear &= yes
        shutil.copyfile(made / "RIGHTS.txt", staged / "rights" / f"{item['id']}.txt")
        lines.append(f"  {'YES' if yes else 'CHECK'}  {item['id']}")
    (staged / "RIGHTS.txt").write_text(
        f"RIGHTS SHEET: {rights.one_line(name)}\n\nUse in a commercial game:  {'YES' if clear else 'NOT YET. Read the sheets marked CHECK.'}\nPay royalties or fees:     {'NO' if clear else 'CHECK'}\n\n"
        "Every piece, with its own full sheet in the folder 'rights'\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return clear


def collect(name: str) -> dict[str, Any]:
    """Put the newest version of every piece into one folder that a game engine can take in, as small files if that was chosen and FFmpeg is installed."""
    folder, now = _open(name)
    standard = now["names"] == "standard"
    if not any(map(_made, now["items"])):
        raise DawError("not_found", "Nothing of this game is finished yet.", "Make it first.")
    studio._say(progress.SORT)
    with tempfile.TemporaryDirectory(prefix="cli-daw-game-", ignore_cleanup_errors=True) as temporary:
        work, staged = Path(temporary) / "work", Path(temporary) / "done"
        work.mkdir()
        staged.mkdir()
        files, families = _gather(now["items"], work, now["names"])
        _level(files, work)
        small, notes = set(), []
        for kind, role in (("music", "music"), ("effects", "sfx")):
            chosen = [f for f in files if f["kind"] == kind]
            if not chosen or now["files"] == "wav":
                continue
            studio._say(f"Making the {'music' if kind == 'music' else 'sound'} files smaller.")
            try:
                done = delivery.optimize(work, chosen, role)
                (work / "small").rename(work / f"small-{role}")
                small |= {Path(f["file"]).stem for f in done["files"]}
                notes += [f"{f['file']} stays a WAV file: {f['reason']}" for f in done["failed"]]
            except DawError as e:
                notes.append(f"The {'music' if kind == 'music' else 'sound'} files are full-size WAV files. {e.message}")
        sandbox.check_stop()
        for f in files:
            stem = Path(f["file"]).stem
            f["name"] = f"{stem}.ogg" if stem in small else f["file"]
            place = staged / ("music" if f["kind"] == "music" else f"sounds/{f['world']}")
            place.mkdir(parents=True, exist_ok=True)
            source = work / f"small-{'music' if f['kind'] == 'music' else 'sfx'}" / f["name"] if stem in small else work / f["file"]
            shutil.copyfile(source, place / f["name"])
            if stem in small:
                beats = round((work / f["file"]).stat().st_size / (3 * 2 * 48000) * f["bpm"] / 60) if "bpm" in f else 0
                (place / f"{f['name']}.import").write_text(godot.ogg_import(f["loop"], f.get("bpm", 0), beats, f.get("bar", 4)), encoding="utf-8", newline="\n")
        names = {Path(f["file"]).stem: f["name"] for f in files}
        if standard and (bad := naming.wrong(list(names.values()))):
            raise DawError("invalid_output", f"'{bad[0][:90]}' does not follow the naming standard.", "Use the simple names for this game: --names simple.")
        lists = {(f["world"], f["family"]): f"{f['title']}.tres" for f in files if f["family"]}
        scores = {f["world"]: f"MUS_{naming.pascal(f['world'])}_Adaptive.tres" if standard else f"{f['world']}.tres" for f in files}
        for world, kinds in families.items():
            for family, stems in kinds.items():
                if len(stems) > 1:
                    (staged / "sounds" / world / lists[world, family]).write_text(godot.randomizer([names[s] for s in stems]), encoding="utf-8", newline="\n")
        for world in dict.fromkeys(f["world"] for f in files if f["kind"] == "music" and f["loop"] and f["world"] != "game"):
            clips = {f["moment"]: f["name"] for f in files if f["kind"] == "music" and f["world"] == world and f["loop"]}
            (staged / "music" / scores[world]).write_text(godot.interactive(clips), encoding="utf-8", newline="\n")
        (staged / "game_audio.gd").write_text(godot.player(files, families, names, lists, scores), encoding="utf-8", newline="\n")
        (staged / "HOW_TO_USE.txt").write_text(godot.GAME_GUIDE + (godot.NAMES_GUIDE if standard else ""), encoding="utf-8")
        (staged / "assets.json").write_text(json.dumps(_assets(folder.name, files, staged, standard), indent=1), encoding="utf-8", newline="\n")
        clear = _sheet(folder.name, now["items"], staged)
        size = sum(p.stat().st_size for p in staged.rglob("*") if p.is_file())
        where = library.deliver(staged, folder)
    return {"game": folder.name, "folder": str(where), "songs": sum(f["kind"] == "music" for f in files), "sounds": sum(f["kind"] == "effects" for f in files),
            "megabytes": round(size / 1e6, 1), "clear_for_commercial_games": clear, "notes": notes}
