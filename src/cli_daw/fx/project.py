"""An effects project: named sounds, each built from layers on a timeline in seconds.

Saving, undo and recovery are the same as for songs.
"""

from __future__ import annotations

import json
import os
import re
import uuid
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import lru_cache, partial
from importlib import resources
from typing import Any

import jsonschema
import numpy as np

from .. import meter, power, rights, sandbox
from ..archive import split_safe
from ..errors import DawError
from ..files import promote, sha256, staging_name
from ..paths import managed
from ..project import Project
from ..wavefile import decode, encode
from . import godot, places, repeats, samples, shape
from .make import make

RATE = shape.RATE
CEILING = -1.0  # dBTP
NAME = re.compile(r"[a-z0-9][a-z0-9_]{0,63}")
MOST_RECORDED, MOST_STRETCHED, MOST_LAYERS, MOST_ALL = 3600, 240, 1800, 36_000  # seconds
QUIET = 10 ** (-60 / 20)
Sound = dict[str, Any]


@lru_cache
def _validator() -> jsonschema.Draft202012Validator:
    return jsonschema.Draft202012Validator(json.loads(resources.files("cli_daw").joinpath("schemas/fx.schema.json").read_text("utf-8")))


def _invalid(message: str) -> DawError:
    return DawError("project_invalid", message)


def _heavy(name: str, sound: Sound, data: dict[str, Any]) -> float:
    """Seconds of audio to work on for one sound. A small file can ask for a huge amount, so it is counted before anything is played."""
    total = 0.0
    for layer in sound["layers"]:
        whole = layer["make"]["seconds"] if "make" in layer else data["assets"].get(layer["asset"], {}).get("frames", 0) / RATE
        seconds, speed = min(whole, layer.get("length", whole)), layer.get("speed", 1)
        if speed < 1:
            seconds /= speed
            if seconds > MOST_STRETCHED:
                raise _invalid(f"The layer '{layer['id']}' of '{name}' is stretched to more than {MOST_STRETCHED} seconds.")
        total += seconds
    if total > MOST_LAYERS:
        raise _invalid(f"The layers of '{name}' are longer than {MOST_LAYERS // 60} minutes together.")
    return total


def check(data: dict[str, Any]) -> None:
    """Refuse anything that would not render as written."""
    try:
        json.dumps(data, allow_nan=False)
    except ValueError:
        raise _invalid("Every number must be a real one.") from None
    if error := jsonschema.exceptions.best_match(_validator().iter_errors(data)):
        where = ".".join(map(str, error.absolute_path)) or "the top level"
        raise _invalid(f"At {where}: {error.message[:300]}")
    for name in [*data["sounds"], *data.get("families", {}), *data["assets"]]:
        if not NAME.fullmatch(name) or not split_safe(f"{name}.wav"):  # such as "con", which Windows takes for a device
            raise _invalid(f"{name[:70]!r} cannot be the name of a file.")
    if sum(a["frames"] for a in data["assets"].values()) > MOST_RECORDED * RATE:
        raise _invalid(f"The project holds more than {MOST_RECORDED // 60} minutes of recordings.")
    if sum(_heavy(name, sound, data) for name, sound in data["sounds"].items()) > MOST_ALL:
        raise _invalid("The project is too large to export. Split it into smaller ones.")
    for name, sound in data["sounds"].items():
        if len({layer["id"] for layer in sound["layers"]}) != len(sound["layers"]):
            raise _invalid(f"Two layers of '{name}' have the same name.")
        if sound.get("loop") and "seconds" not in sound:
            raise _invalid(f"The loop '{name}' needs a length in seconds.")
        if "family" in sound and sound["family"] not in data.get("families", {}):
            raise _invalid(f"'{name}' belongs to a missing family.")
        for layer in sound["layers"]:
            times = [p[0] for p in layer.get("envelope", [])]
            if any(b <= a for a, b in zip(times, times[1:])):
                raise _invalid(f"The envelope of '{layer['id']}' in '{name}' must be in time order.")
            if layer.get("loop") and not sound.get("loop"):
                raise _invalid(f"The layer '{layer['id']}' can only loop in a sound that loops, and '{name}' does not.")
            if "make" in layer:
                continue
            asset = data["assets"].get(layer["asset"])
            if not asset:
                raise _invalid(f"The layer '{layer['id']}' of '{name}' uses a missing recording.")
            if round(layer.get("from", 0) * RATE) >= asset["frames"]:
                raise _invalid(f"The layer '{layer['id']}' of '{name}' starts after its recording has ended.")


class FxProject(Project):
    FILE = "fx.json"

    @staticmethod
    def check(song: dict[str, Any]) -> None:
        check(song)

    def files(self) -> dict[str, str]:
        return {a["file"]: a["sha256"] for a in self.song["assets"].values()}


def empty(name: str) -> dict[str, Any]:
    return {"schema_version": 1, "project_id": str(uuid.uuid4()), "name": name[:200], "assets": {}, "sounds": {}}


def use(project: FxProject, data: dict[str, Any], sample: str) -> str:
    """Copy a library sample into the project, so that the project still works when the library changes."""
    item, content = samples.read(sample)
    if known := next((k for k, a in data["assets"].items() if a["sha256"] == item["sha256"]), None):
        return known
    file, digest = project.add_file("assets", content, ".wav")
    name = sample[:60]
    while name in data["assets"]:
        name = f"{sample[:55]}_{uuid.uuid4().hex[:4]}"
    data["assets"][name] = {"file": file, "sha256": digest, "frames": len(decode(content).samples), "origin": item["origin"]}
    return name


def shaped(layer: dict[str, Any], read: Callable[[str], np.ndarray]) -> np.ndarray:
    """One layer with all of its changes, but not yet its level."""
    return shape_source(make(layer["make"]) if "make" in layer else read(layer["asset"]), layer)


def one_side(source: np.ndarray, side: str) -> np.ndarray:
    return np.repeat(source[:, [int(side == "right")]], 2, 1)


def shape_source(source: np.ndarray, layer: dict[str, Any]) -> np.ndarray:
    if "side" in layer:
        source = one_side(source, layer["side"])
    begin = round(layer.get("from", 0) * RATE)
    end = begin + max(1, round(layer["length"] * RATE)) if "length" in layer else len(source)
    audio = source[begin:end]
    if layer.get("reverse"):
        audio = audio[::-1]
    if (speed := layer.get("speed", 1)) != 1:
        audio = shape.resample(audio, speed)
    if layer.get("pitch"):
        audio = shape.pitch(audio, layer["pitch"])
    for f in layer.get("filters", []):
        audio = shape.filtered(audio, f["kind"], f["begin"], f.get("end"), f.get("over"))
    audio = shape.drive(audio, layer.get("drive", 0))
    if "envelope" in layer:
        audio = audio * shape.envelope(len(audio), layer["envelope"])[:, None]
    audio = shape.fade(audio, layer.get("fade_in", 0), layer.get("fade_out", 0))
    if layer.get("flip"):
        audio = -audio
    return shape.pan(audio, layer.get("pan", 0), layer.get("pan_to"))


def tidy(data: dict[str, Any]) -> None:
    """Forget recordings and families that no sound uses."""
    used = {x["asset"] for s in data["sounds"].values() for x in s["layers"] if "asset" in x}
    data["assets"] = {k: a for k, a in data["assets"].items() if k in used}
    families = {s.get("family") for s in data["sounds"].values()}
    if "families" in data:
        data["families"] = {k: f for k, f in data["families"].items() if k in families}


def recording(project: FxProject, name: str) -> np.ndarray:
    asset = project.song["assets"][name]
    path = project.checked(asset["file"], asset["sha256"])
    audio = decode(path.read_bytes()).samples if path.stat().st_size <= asset["frames"] * 8 + 1_000_000 else ()
    if len(audio) != asset["frames"]:
        raise DawError("file_changed", f"The recording '{name}' is not as long as the project says.", "Do not use this project unless you trust its source.")
    return audio.astype(np.float64)


def _finish(sound: Sound, mixed: np.ndarray) -> np.ndarray:
    """What happens to all layers together: drive, tone, the way it came, its echoes, and the room."""
    mixed = shape.tilt(shape.drive(mixed, sound.get("drive", 0)), sound.get("low_db", 0), sound.get("high_db", 0))
    if "meters" in sound and not sound.get("loop"):
        mixed = shape.away(mixed, sound["meters"])
    if "echo" in sound and not sound.get("loop"):  # before the room, which softens the echoes
        mixed = repeats.echoed(mixed, sound["echo"]["kind"], sound["echo"].get("level_db"))
    if room := sound.get("room"):
        if "place" in room:
            return places.around(mixed, room["place"], room["seconds"], room["level_db"])
        mixed = shape.room(mixed, room["seconds"], room["level_db"], room.get("before", 0.015))
    return mixed


def _circle(sound: Sound, parts: list[tuple[int, np.ndarray, bool]]) -> np.ndarray:
    """A loop: steady layers run around it, and what rings past the end is heard at the beginning."""
    length = round(sound["seconds"] * RATE)
    mixed = np.zeros((length, 2))
    for at, audio, steady in parts:
        if steady:
            audio = shape.around(audio, length)
        for begin in range(0, len(audio), length):
            piece = audio[begin:begin + length]
            mixed[(at + begin + np.arange(len(piece))) % length] += piece
    before = round((places.rings(sound.get("room")) + 0.2) * RATE)  # what the loop played just before it starts again
    lead = mixed[np.arange(-before, 0) % length]
    return _finish(sound, np.vstack([lead, mixed, mixed[:min(length, 2400)]]))[before:before + length]


def mix(sound: Sound, shaped: Callable[[dict[str, Any]], np.ndarray]) -> tuple[np.ndarray, dict[str, Any]]:
    """One finished sound: it starts at once, ends in silence or runs into its own beginning, and is exactly as long as asked."""
    parts = [(round(layer.get("at", 0) * RATE), shaped(layer) * 10 ** (layer.get("gain_db", 0) / 20), bool(layer.get("loop")))
             for layer in sound["layers"] if not layer.get("mute")]
    if not parts:
        raise DawError("sound_empty", "This sound has no layers that play.", "Add a layer.")
    if loop := sound.get("loop", False):
        mixed = _circle(sound, parts)
    else:
        size = max(at + len(a) for at, a, _ in parts)
        if "seconds" in sound:  # nothing after the end can be heard, but leave room for a late start
            size = min(size, round((sound["seconds"] + 0.5) * RATE))
        mixed = np.zeros((size, 2))
        for at, audio, _ in parts:
            mixed[at:at + len(audio)] += audio[:max(0, size - at)]
        mixed = _finish(sound, mixed)
    loud = np.abs(mixed).max(1, initial=0)
    if not len(loud) or loud.max() < 1e-6:
        raise DawError("sound_empty", "This sound is silent.", "Add a layer, or turn one up.")
    if sound.get("channels") == 1:
        mixed = np.repeat(mixed.mean(1, keepdims=True), 2, 1)
        loud = np.abs(mixed).max(1)
        if loud.max() < 1e-6:
            raise DawError("sound_empty", "The two sides of this sound cancel out in mono.", "Make it stereo, or change a layer.")
    lead = 0 if loop or "hit" in sound else max(0, int(np.argmax(loud > loud.max() * QUIET)) - RATE // 2000)
    mixed = mixed[lead:]
    length = round(sound["seconds"] * RATE) if "seconds" in sound else len(mixed)
    cut = len(mixed) > length
    mixed = np.vstack([mixed, np.zeros((max(0, length - len(mixed)), 2))])[:length]
    seconds = length / RATE
    if not loop:
        mixed = shape.fade(mixed, 0.00025, min(seconds / 4, max(0.03, seconds / 8) if cut else 0.005))
    mixed = mixed * 10 ** (sound.get("gain_db", 0) / 20)
    peak = meter.true_peak(mixed)
    lowered = max(0.0, peak - CEILING)
    if lowered:
        mixed *= 10 ** (-(lowered + 0.02) / 20)
    return mixed, {"seconds": round(seconds, 6), "frames": length, "channels": sound.get("channels", 2),
                   "loudness": round((meter.loudness if loop else meter.momentary)(mixed), 1), "peak_db": round(peak - lowered, 2), "lowered_db": round(lowered, 1), "loop": loop, **({"hit_seconds": sound["hit"]} if "hit" in sound else {})}


def render(project: FxProject, name: str, read: Callable[[str], np.ndarray] | None = None) -> tuple[np.ndarray, dict[str, Any]]:
    sandbox.check_stop()
    if name not in project.song["sounds"]:
        raise DawError("not_found", f"There is no sound called '{name}'.", "See them with 'daw fx show PROJECT'.")
    try:
        return mix(project.song["sounds"][name], partial(shaped, read=read or partial(recording, project)))
    except DawError as e:
        e.message = f"{name}: {e.message}"
        raise


def each(function: Callable[[Any], Any], items: Iterable[Any], heaviest: float = 0) -> list[Any]:
    """Work on a few at once, and on fewer when they are long, to spare the memory. The results keep their order."""
    with ThreadPoolExecutor(max(1, min(6, power.cores(), int(600 / max(heaviest, 1))))) as pool:
        return list(pool.map(function, items))


def _known() -> dict[str, dict[str, Any]]:
    try:
        return samples.origins()
    except DawError:
        return {}


def sources(project: FxProject, name: str) -> dict[str, dict[str, Any]]:
    """Where its recordings come from, and whether this computer's own library says the same about exactly these recordings."""
    assets, known = project.song["assets"], _known()
    return {layer["asset"]: {**assets[layer["asset"]]["origin"], "checked": known.get(assets[layer["asset"]]["sha256"]) == assets[layer["asset"]]["origin"]} for layer in project.song["sounds"][name]["layers"]
            if not layer.get("mute") and "asset" in layer}


def made(project: FxProject, name: str) -> list[str]:
    """The layers that the application made itself, which nobody else has a say in."""
    return [f"{layer['id']}: {layer['make']['kind']}" for layer in project.song["sounds"][name]["layers"]
            if not layer.get("mute") and "make" in layer]


def pick(project: FxProject, names: list[str]) -> list[str]:
    """Sounds by name. The name of a family means all of its sounds, and no name means everything."""
    sounds, chosen = project.song["sounds"], []
    for name in names:
        chosen += [name] if name in sounds else [n for n, s in sounds.items() if s.get("family") == name]
        if not chosen or chosen[-1] != name and sounds[chosen[-1]].get("family") != name:
            raise DawError("not_found", f"There is no sound or family called '{name}'.", "See them with 'daw fx show PROJECT'.")
    return list(dict.fromkeys(chosen)) or list(sounds)


def export(project: FxProject, names: list[str], target: str = "") -> dict[str, Any]:
    """Write finished WAV files, with a list of everything that went into them, and what the target program needs."""
    names = pick(project, names)
    if not names:
        raise DawError("not_found", "This project has no sounds yet.", "Add one with 'daw fx add'.")
    used = {name: sources(project, name) for name in names}
    for name in names:
        samples.check_free(used[name])
    needed = {asset for name in names for asset in used[name]}
    read = dict(zip(needed, each(partial(recording, project), needed))).__getitem__
    final = managed(project.root, f"renders/{datetime.now():%Y%m%d-%H%M%S}-r{project.head['revision']}-{uuid.uuid4().hex[:4]}")
    staged = staging_name(final)
    staged.mkdir(parents=True)
    try:
        def finish(name: str) -> dict[str, Any]:
            audio, facts = render(project, name, read)
            path = staged / f"{name}.wav"
            path.write_bytes(encode(audio, RATE, facts["channels"], loop=facts["loop"]))
            return {"file": path.name, "sha256": sha256(path), **facts, "sources": used[name], "made": made(project, name)}
        done = each(finish, names, max(_heavy(n, project.song["sounds"][n], project.song) for n in names))
        (staged / "sources.json").write_text(json.dumps({"schema_version": 1, "project": project.song["name"],
                                                         "revision": project.head["revision"], "sounds": done}, indent=2, ensure_ascii=False), encoding="utf-8")
        (staged / "RIGHTS.txt").write_text(rights.effects(project.song["name"], done), encoding="utf-8")
        if target == "godot":
            families: dict[str, list[str]] = {}
            for name in names:
                families.setdefault(project.song["sounds"][name].get("family", name), []).append(f"{name}.wav")
            for file, text in {**godot.resources(families), "HOW_TO_USE.txt": godot.GUIDE}.items():
                (staged / file).write_text(text, encoding="utf-8", newline="\n")
        promote(staged, final)
    finally:
        if staged.exists():
            for file in staged.iterdir():
                file.unlink()
            staged.rmdir()
    return {"folder": str(final), "sounds": done}
