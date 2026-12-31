"""The user's own sounds: one folder that a person fills, and that the program only ever reads.

    CLI DAW/My Samples/
      READ ME FIRST.txt
      Made by me/              recordings of their own
      Free for everyone (CC0)/ what its maker gave to everybody
      Bought or not sure/      everything else, and whatever lies loose in My Samples

Which folder a file is in is what the user says about it, and nothing here can check that. So it is written down as their word, and never
as a fact. Every file is a stranger's: only WAV and FLAC are read, by readers of our own that cannot run anything, within limits, and a
link is never followed. What is used is a clean copy in the program's own library. The originals are not changed, moved or deleted.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import time
import zipfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from . import by_hand, library, sandbox
from .errors import IO, DawError
from .files import app_home, save_own_json
from .fx import samples
from .paths import is_link
from .recorded.own import NOTE

FOLDER = "My Samples"
MINE, FREE, OTHER = "Made by me", "Free for everyone (CC0)", "Bought or not sure"
SHELVES = {MINE: "Yours", FREE: "CC0-1.0", OTHER: samples.TERMS}
HAND = {by_hand.SHELF: samples.TERMS}  # only the window ever looks into this one
MAKERS = {MINE: "you", FREE: "a maker that you know", OTHER: "a maker that you know", by_hand.SHELF: "a maker that you know"}
AUDIO = {".wav", ".flac"}
OTHER_AUDIO = {".mp3", ".ogg", ".m4a", ".aac", ".wma", ".aif", ".aiff", ".opus", ".caf"}
INSTRUMENT, PACKED = {".sfz", ".dspreset"}, {".zip", ".dslibrary"}
MOST_FILES, MOST_BYTES = 20000, 300_000_000  # in the whole folder, and in one recording
WHOLE = "whole"  # a folder with this name keeps its recordings in one piece
SERIES = 5  # so many files "door slam 01", "door slam 02" are sounds that somebody has cut already, so they stay in one piece too
AT_ONCE = 25  # files between two saves, so that a long import can be stopped and goes on later
SPARE = 1_000_000_000  # bytes that stay free on the disk

NOTICE = """YOUR FILES ARE YOUR RESPONSIBILITY
CLI DAW cannot control which files you put here. It cannot know who owns them, what is in them, or whether you may use them, and neither
the program nor its makers can answer for that. Only add sounds that you made yourself or have permission to use. The folder you choose is
your own statement about a sound.

What CLI DAW does do:
  - It never uploads your files. It has no server to send them to. An AI app that you connect can see their names, but not their sound.
  - It only reads the originals. It never changes, moves or deletes them.
  - It reads WAV and FLAC files and sample instruments as sound, and never runs anything. Other files are left alone, and damaged ones
    are refused with a reason.
  - It lists every sound of yours in the RIGHTS.txt of what it was used in, with what you said about it. A sound from "Bought or not
    sure" is used only when you ask for your own sounds, and the sheet then says NOT CLEAR, because only its terms can tell.

It does not scan for viruses, and this is not legal advice. The program comes without a warranty: see sections 7 and 8 of its license."""

GUIDE = f"""MY SAMPLES: your own sounds for CLI DAW

1. Put your files into the folder that is true for them:
     {MINE}     you recorded or made them
     {FREE}     their maker gave them to everybody
     {OTHER}     everything else, such as a sample pack that you bought
     {by_hand.SHELF}     what no AI app may use. Only you can, in the window of CLI DAW
2. Give them plain names that say what they are: "metal sword clash 1.wav", "dog bark.wav". A folder's name counts too.
3. Ask as always, such as "sword clashes in a cave". Yours are picked first where the words fit.
   To be sure, say it: "a dog barking, using my sounds".

To see what was found, and why a file was left out:   daw samples

Good to know
  - Sound effects: WAV (16-bit, 24-bit or 32-bit float) or FLAC, mono or stereo. Convert MP3 and others to WAV first.
  - A recording of many hits is cut into one sound for each. Put it into a folder called "Whole" to keep it in one piece.
    A pack with numbered files, such as "door slam 01.wav" to "door slam 05.wav", is cut already and stays as it is.
  - Instruments for songs: a folder, .zip or .dslibrary with SFZ or Decent Sampler files. Or a folder of single notes with the note in
    each name, such as "Kalimba C4.wav", "Kalimba E4.wav", "Kalimba G4.wav".
  - To stop using a sound, take it out of here. What you made with it keeps working.
  - Updating or removing CLI DAW leaves this folder alone.

{NOTICE}
"""
_ROLES = (("bass", r"bass(?!oon)|contrabass|tuba|808"), ("kick", r"kicks?|bass ?drums?"), ("snare", r"snares?|claps?"), ("hat", r"hi ?-?hats?|hats?|cymbals?"),
          ("perc", r"drums?|toms?|perc\w*|shakers?|congas?|bongos?|tambourines?|kit"), ("pad", r"pads?|choirs?|strings|ensembles?|drones?"),
          ("lead", r"flutes?|violins?|leads?|whistles?|trumpets?|sax\w*|oboes?|clarinets?|fiddles?|cellos?|violas?|recorders?|ocarinas?"),
          ("keys", r"pianos?|keys|organs?|harps?|guitars?|bells?|marimbas?|kalimbas?|celestas?|vibraphones?|music ?box\w*|lutes?|banjos?|zithers?"))
State = dict[str, Any]


HAND_GUIDE = """NO AI: sounds that no AI app may use

Some makers sell sounds under the condition that no AI program uses them. Put those here, as WAV or FLAC files with plain names.

  - Only the window of CLI DAW uses them, when you tick "Use my bought sounds". You type or click there yourself.
  - CLI DAW does not offer these files to an AI app, and does not tell it their names. The same goes for what you make with them, which
    is in the folder "Made by Hand".
  - Songs do not use them.

What CLI DAW cannot do: an AI app that you allow to read any file on your computer can open this folder by itself. Do not give it access
to your CLI DAW folder. And whether a maker's terms allow what you do is between you and them: read them, or ask and keep the answer.
"""


BOUGHT_GUIDE = f"""BOUGHT OR NOT SURE: sounds that somebody else holds the rights to

Read what the maker allows before you use them. Many makers say that their sounds may not be used to train AI.

What CLI DAW does: it sends an AI app names, settings and results as text, and never the sound itself. It trains nothing.

What only you can do:
  - Do not upload these files to a chat with an AI app.
  - An AI app that may read files on your computer can open these by itself. Allow that only if the maker's terms do.
  - To be safe, switch off training in the settings of your AI app. Look under "Privacy" or "Data" for a switch about using your chats or
    content to improve or train its models. CLI DAW cannot see or change that switch.
  - If the maker allows no AI app at all, put the files into "{by_hand.SHELF}" instead.
"""
BOUGHT_NOTE = ("Sounds from 'Bought or not sure' are in it. CLI DAW sent no audio to an AI app. Do not upload those files to a chat, and if their maker "
               "forbids AI training, switch it off in the privacy settings of your AI app. CLI DAW cannot see that switch.")


def bought_note(used: bool) -> list[str]:
    """The reminder for work with bought sounds. At the window no AI app is involved, so there is nothing to remind of."""
    return [BOUGHT_NOTE] if used and not by_hand.person() else []


def shelves() -> dict[str, str]:
    """The shelves that this process may look into, and the license that each one stands for."""
    return HAND if by_hand.on() else SHELVES


def folder() -> Path:
    return library.root() / FOLDER


def prepare() -> None:
    """Create the folder with its three shelves and the text that explains them. An existing text is the user's to change."""
    where = folder()
    if is_link(where):
        return
    for name in (*SHELVES, *HAND):
        (where / name).mkdir(parents=True, exist_ok=True)
    for path, text in ((where / "READ ME FIRST.txt", GUIDE), (where / OTHER / "ABOUT THIS FOLDER.txt", BOUGHT_GUIDE),
                       (where / by_hand.SHELF / "ABOUT THIS FOLDER.txt", HAND_GUIDE)):
        try:
            with path.open("x", encoding="utf-8") as f:
                f.write(text)
        except FileExistsError:
            pass


def _state_path() -> Path:
    return by_hand.home() / "my-samples.json"


def _state() -> State:
    """What was found the last time. When it cannot be read, everything is simply looked at again."""
    try:
        found = json.loads(_state_path().read_text(encoding="utf-8"))["found"]
        return {k: v for k, v in found.items() if isinstance(v, dict)}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


@contextmanager
def _alone() -> Iterator[None]:
    """Two programs that read the folder at the same moment would add everything twice."""
    import msvcrt
    by_hand.home().mkdir(parents=True, exist_ok=True)
    with (by_hand.home() / "my-samples.lock").open("a+b") as f:
        while True:
            sandbox.check_stop()
            f.seek(0)
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                time.sleep(0.2)
        try:
            yield
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)


def _walk(where: Path) -> list[Path]:
    """Every real file under a folder. Links lead out of it, so they are not followed."""
    result: list[Path] = []
    for base, folders, names in os.walk(where, followlinks=False):
        folders[:] = sorted(f for f in folders if not f.startswith(".") and not is_link(Path(base) / f))
        for name in sorted(names):
            path = Path(base) / name
            if not name.startswith(".") and name.lower() not in ("desktop.ini", "thumbs.db") and not is_link(path) and path.is_file():
                result.append(path)
                if len(result) > MOST_FILES * 4:
                    return result
    return result


def _mark(paths: list[Path]) -> str:
    """Changes when a file does. Reading every file each time would take too long."""
    seen = hashlib.sha256()
    for p in paths:
        about = p.stat()
        seen.update(f"{p}|{about.st_size}|{about.st_mtime_ns}\n".encode())
    return seen.hexdigest()


def _is_instrument(files: list[Path]) -> bool:
    if any(p.suffix.lower() in INSTRUMENT for p in files):
        return True
    audio = [p for p in files if p.suffix.lower() in AUDIO]
    notes = [m[0].lower() for p in audio if (m := NOTE.search(p.stem))]
    return len(set(notes)) >= 3 and len(notes) >= 0.8 * len(audio)


def _in_zip(path: Path) -> bool:
    try:
        with zipfile.ZipFile(path) as z:
            return any(Path(n).suffix.lower() in INSTRUMENT | {".dslibrary"} for n in z.namelist())
    except (OSError, zipfile.BadZipFile, ValueError, NotImplementedError):
        return False


def _series(files: list[Path]) -> set[Path]:
    """The recordings that are one of a numbered row, as in every bought pack. A pause inside of one belongs to the sound."""
    rows: dict[tuple[Path, str], list[Path]] = {}
    for path in files:
        if path.suffix.lower() in AUDIO and (row := re.fullmatch(r"(.*?\D)\d{1,4}", path.stem)):
            rows.setdefault((path.parent, row[1].lower()), []).append(path)
    return {p for row in rows.values() if len(row) >= SERIES for p in row}


def look() -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    """What is in the folder now: each sound or instrument by its place in it, and why other files are left out."""
    where = folder()
    found: dict[str, dict[str, Any]] = {}
    left: dict[str, str] = {}
    if not where.is_dir() or is_link(where):
        return found, left
    count = 0

    def one(path: Path, shelf: str, cut: bool = False) -> None:
        nonlocal count
        name, end = path.relative_to(where).as_posix(), path.suffix.lower()
        if end in AUDIO:
            count += 1
            if count > MOST_FILES:
                left[name] = f"There are more than {MOST_FILES} recordings. Take some out."
            elif path.stat().st_size > MOST_BYTES:
                left[name] = f"It is larger than {MOST_BYTES // 1_000_000} MB."
            else:
                found[name] = {"shelf": shelf, "kind": "sound", "files": [path], "mark": _mark([path]) + (" cut" if cut else ""), "cut": cut}
        elif end in PACKED and _in_zip(path):
            found[name] = {"shelf": shelf, "kind": "instrument", "files": [path], "mark": _mark([path])}
        elif end in PACKED:
            left[name] = "Unpack it first."
        elif end in OTHER_AUDIO:
            left[name] = "Convert it to WAV first."
    for entry in sorted(where.iterdir()):
        if is_link(entry) or (entry.name.lower() == by_hand.SHELF.lower()) != by_hand.on():
            continue
        shelf = by_hand.SHELF if by_hand.on() else entry.name if entry.name in SHELVES else OTHER  # nothing was said about it, so nothing is promised
        for item in sorted(entry.iterdir()) if (entry.name in SHELVES or by_hand.on()) and entry.is_dir() else [entry]:
            if is_link(item) or item.name.startswith("."):
                continue
            files = _walk(item) if item.is_dir() else [item] if item.is_file() else []
            if item.is_dir() and _is_instrument(files):
                found[item.relative_to(where).as_posix()] = {"shelf": shelf, "kind": "instrument", "files": files, "mark": _mark(files)}
            else:
                rows = _series(files)
                for path in files:
                    one(path, shelf, path in rows)
    return found, left


def roles(name: str) -> list[str]:
    """What an instrument may play in a song, from its name. What it cannot do well is found out when it is measured."""
    text = re.sub(r"[_\-]+", " ", name.lower())
    found = [role for role, words in _ROLES if re.search(rf"\b(?:{words})\b", text)]
    if "kick" in found:
        found = [r for r in found if r not in ("bass", "perc")]
    return found or ["keys", "lead"]


def _add_sounds(shelf: str, items: dict[str, dict[str, Any]], state: State, say: Callable[[str], None], done: int, total: int) -> int:
    names = list(items)
    for at in range(0, len(names), AT_ONCE):
        sandbox.check_stop()
        say(f"Reading your own sounds, {done} of {total}")
        part = names[at:at + AT_ONCE]
        for whole in (False, True):
            chosen = {str(items[n]["files"][0]): n for n in part if (items[n]["cut"] or WHOLE in [p.lower() for p in Path(n).parts[:-1]]) == whole}
            if not chosen:
                continue
            result = samples.add(folder() / shelf if shelf != OTHER else folder(), license=shelves()[shelf], maker=MAKERS[shelf], split=not whole,
                                 files=[Path(p) for p in chosen], said=shelf)
            reasons = {s["path"]: s for s in result["skipped"]}
            for path, name in chosen.items():
                made = result["from"].get(path, [])
                if not made and reasons.get(path, {}).get("again"):
                    continue  # another program is still writing it, so it is tried again the next time
                state[name] = {"mark": items[name]["mark"], "kind": "sound", "names": made,
                               **({"left_out": reasons[path]["reason"]} if not made and path in reasons else {})}
        done += len(part)
        _save(state)
    return done


def _save(state: State) -> None:
    save_own_json(_state_path(), {"schema_version": 1, "found": state})


def _add_instrument(name: str, item: dict[str, Any], state: State) -> None:
    from . import recorded
    source = folder() / name
    title = re.sub(r"\s+", " ", re.sub(r"[_]+", " ", source.stem if source.is_file() else source.name)).strip()[:60]
    size = sum(p.stat().st_size for p in item["files"])
    if shutil.disk_usage(app_home()).free < 2 * size + SPARE:
        raise DawError("disk_full", "There is not enough free space for a copy of it.", "Free some space.", IO)
    for number in range(1, 100):
        try:
            made = recorded.add(source, roles=roles(title), license=SHELVES[item["shelf"]], name=title if number == 1 else f"{title} {number}", family="Yours", tags=["mine"], notes=True)
            break
        except DawError as e:
            if e.code != "already_exists":
                raise
    state[name] = {"mark": item["mark"], "kind": "instrument", "names": [i["name"] for i in made["instruments"]], "title": made["name"]}


def _drop(entry: dict[str, Any]) -> None:
    """New sounds no longer use it. What was made with it has its own copy, and its rights are still known."""
    from . import recorded
    if entry.get("kind") == "sound":
        samples.retire(entry.get("names", []))
    elif entry.get("title") and entry["title"].lower() in {i["source"].lower() for i in recorded.own.load()}:
        recorded.own.remove(entry["title"])


def sync(say: Callable[[str], None] = lambda _: None, *, instruments: bool = False) -> dict[str, Any]:
    """Take in what is new or changed in the folder, and let go of what is gone from it. Without changes this takes a moment.

    Instruments take longer, because they are copied and measured, so only songs and 'daw samples' ask for them.
    """
    from . import music_setup, sounds
    with _alone():
        found, left = look()
        before = _state()
        state = {k: v for k, v in before.items() if k in found}
        for name in [k for k in before if k not in found or found[k]["mark"] != before[k].get("mark") or before[k].get("shelf", found[k]["shelf"]) != found[k]["shelf"]]:
            if name in found and found[name]["kind"] == "instrument" and not (instruments and music_setup.ready()):
                continue  # it changed, and it can wait
            _drop(before[name])
            state.pop(name, None)
        if len(state) != len(before):
            state = {k: v for k, v in state.items() if "left_out" not in v}  # the double of a recording that is gone may now be wanted
            _save(state)
        new = {k: v for k, v in found.items() if k not in state or v["mark"] != state[k].get("mark")}
        fresh = {k: v for k, v in new.items() if v["kind"] == "sound"}
        needed = sum(v["files"][0].stat().st_size for v in fresh.values())
        if fresh:
            app_home().mkdir(parents=True, exist_ok=True)
            if shutil.disk_usage(app_home()).free < 4 * needed + SPARE:  # a short FLAC becomes a longer WAV
                raise DawError("disk_full", "There is not enough free space for copies of your own sounds.", "Free some space, or take some files out of My Samples.", IO)
        done = 0
        for shelf in shelves():
            if items := {k: v for k, v in fresh.items() if v["shelf"] == shelf}:
                done = _add_sounds(shelf, items, state, say, done, len(fresh))
        waiting = [k for k, v in new.items() if v["kind"] == "instrument"]
        if waiting and instruments and music_setup.ready():
            for name in waiting:
                say(f"Reading your instrument {Path(name).name}")
                try:
                    _add_instrument(name, found[name], state)
                except DawError as e:
                    state[name] = {"mark": found[name]["mark"], "kind": "instrument", "names": [], "left_out": e.message}
                _save(state)
            say("Measuring your instruments")
            sounds.scan([])
            waiting = []
    return {"folder": str(folder()), "added": sum(len(state[k].get("names", [])) for k in new if k in state), "waiting": waiting,
            "sounds": sum(len(v["names"]) for v in state.values() if v["kind"] == "sound"),
            "instruments": sorted(n for v in state.values() if v["kind"] == "instrument" for n in v["names"]),
            "left_out": {**left, **{k: v["left_out"] for k, v in state.items() if "left_out" in v}, **(_unfit(state) if instruments else {})}}


def _unfit(state: State) -> dict[str, str]:
    """Instruments that were measured and can play no part, and why."""
    from . import sounds
    known = {s["name"]: s for s in sounds.load(required=False)["sounds"].values() if sounds.yours(s)}
    result = {}
    for name in (n for v in state.values() if v["kind"] == "instrument" for n in v["names"]):
        s = known.get(name)
        if s and not [r for r in s["measured"] if r not in s["problems"]]:
            result[name] = f"No part of a song can use it: {', '.join(sorted(set(s['problems'].values()))) or 'it has too few notes'}."
    return result


def quietly(say: Callable[[str], None] = lambda _: None, *, instruments: bool = False) -> str:
    """As `sync`, for a request that can go on without it. Gives a note for the user when something is wrong."""
    try:
        sync(say, instruments=instruments)
    except DawError as e:
        return f"Your own sounds could not be read: {e.message}"
    except OSError:
        return "Your own sounds could not be read. Another program may be using the folder."
    return ""


def shown() -> dict[str, Any]:
    """Everything in the folder, for a person or an AI app. Names come from outside, so they are cut short and kept on one line."""
    prepare()
    done = sync(instruments=True)

    def plain(text: str) -> str:
        return "".join(c if c.isprintable() else " " for c in text)[:120]
    mine = {k: v for k, v in samples.load().items() if v.get("mine")}
    return {"folder": done["folder"], "shelves": {shelf: sum(v["origin"].get("said") == shelf for v in mine.values()) for shelf in SHELVES},
            "sounds": [{"name": k, "seconds": v["seconds"], "from": v["origin"]["said"], "found_by": v["tags"][:12]} for k, v in sorted(mine.items())[:200]],
            "sound_count": len(mine), "instruments": [plain(i) for i in done["instruments"]],
            "instruments_waiting": [plain(w) for w in done["waiting"]],
            "left_out": [{"file": plain(k), "reason": v} for k, v in sorted(done["left_out"].items())[:100]], "notice": NOTICE}
