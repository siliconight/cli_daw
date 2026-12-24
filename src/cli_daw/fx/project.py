"""An effects project: named sounds, each built from layers on a timeline in seconds.

Saving, undo and recovery are the same as for songs.
"""

from __future__ import annotations

import json
import uuid
from datetime import datetime
from functools import lru_cache
from importlib import resources
from typing import Any

import jsonschema
import numpy as np

from .. import meter
from ..errors import DawError
from ..files import promote, sha256, staging_name
from ..paths import managed
from ..project import Project
from ..wavefile import decode, encode
from . import samples, shape

RATE = shape.RATE
CEILING = -1.0  # dBTP
QUIET = 10 ** (-60 / 20)
Sound = dict[str, Any]


@lru_cache
def _validator() -> jsonschema.Draft202012Validator:
    return jsonschema.Draft202012Validator(json.loads(resources.files("cli_daw").joinpath("schemas/fx.schema.json").read_text("utf-8")))


def _invalid(message: str) -> DawError:
    return DawError("project_invalid", message)


def check(data: dict[str, Any]) -> None:
    """Refuse anything that would not render as written."""
    try:
        json.dumps(data, allow_nan=False)
    except ValueError:
        raise _invalid("Every number must be a real one.") from None
    if error := jsonschema.exceptions.best_match(_validator().iter_errors(data)):
        where = ".".join(map(str, error.absolute_path)) or "the top level"
        raise _invalid(f"At {where}: {error.message[:300]}")
    for name, sound in data["sounds"].items():
        if len({layer["id"] for layer in sound["layers"]}) != len(sound["layers"]):
            raise _invalid(f"Two layers of '{name}' have the same name.")
        for layer in sound["layers"]:
            asset = data["assets"].get(layer["asset"])
            if not asset:
                raise _invalid(f"The layer '{layer['id']}' of '{name}' uses a missing recording.")
            if round(layer.get("from", 0) * RATE) >= asset["frames"]:
                raise _invalid(f"The layer '{layer['id']}' of '{name}' starts after its recording has ended.")
            times = [p[0] for p in layer.get("envelope", [])]
            if any(b <= a for a, b in zip(times, times[1:])):
                raise _invalid(f"The envelope of '{layer['id']}' in '{name}' must be in time order.")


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


def _layer(source: np.ndarray, layer: dict[str, Any]) -> np.ndarray:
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
    return shape.pan(audio, layer.get("pan", 0), layer.get("pan_to")) * 10 ** (layer.get("gain_db", 0) / 20)


def render(project: FxProject, name: str) -> tuple[np.ndarray, dict[str, Any]]:
    """One finished sound: it starts at once, ends in silence, and is exactly as long as it was asked to be."""
    if name not in project.song["sounds"]:
        raise DawError("not_found", f"There is no sound called '{name}'.", "See them with 'daw fx show PROJECT'.")
    sound = project.song["sounds"][name]
    parts = []
    for layer in sound["layers"]:
        if layer.get("mute"):
            continue
        asset = project.song["assets"][layer["asset"]]
        source = decode(project.checked(asset["file"], asset["sha256"]).read_bytes()).samples.astype(np.float64)
        parts.append((round(layer.get("at", 0) * RATE), _layer(source, layer)))
    mixed = np.zeros((max((at + len(a) for at, a in parts), default=0), 2))
    for at, audio in parts:
        mixed[at:at + len(audio)] += audio
    loud = np.abs(mixed).max(1, initial=0)
    if not len(loud) or loud.max() < 1e-6:
        raise DawError("sound_empty", f"'{name}' is silent.", "Add a layer, or turn one up.")
    if sound.get("channels") == 1:
        mixed = np.repeat(mixed.mean(1, keepdims=True), 2, 1)
        loud = np.abs(mixed).max(1)
        if loud.max() < 1e-6:
            raise DawError("sound_empty", f"The two sides of '{name}' cancel out in mono.", "Make it stereo, or change a layer.")
    lead = max(0, int(np.argmax(loud > loud.max() * QUIET)) - RATE // 2000)
    mixed = mixed[lead:]
    length = round(sound["seconds"] * RATE) if "seconds" in sound else len(mixed)
    cut = len(mixed) > length
    mixed = np.vstack([mixed, np.zeros((max(0, length - len(mixed)), 2))])[:length]
    seconds = length / RATE
    mixed = shape.fade(mixed, 0.00025, min(seconds / 4, 0.03 if cut else 0.005)) * 10 ** (sound.get("gain_db", 0) / 20)
    peak = meter.true_peak(mixed)
    lowered = max(0.0, peak - CEILING)
    if lowered:
        mixed *= 10 ** (-(lowered + 0.02) / 20)
    return mixed, {"seconds": round(seconds, 6), "frames": length, "channels": sound.get("channels", 2),
                   "loudness": round(meter.loudness(mixed), 1), "peak_db": round(peak - lowered, 2), "lowered_db": round(lowered, 1)}


def sources(project: FxProject, name: str) -> dict[str, dict[str, Any]]:
    assets = project.song["assets"]
    return {layer["asset"]: assets[layer["asset"]]["origin"] for layer in project.song["sounds"][name]["layers"] if not layer.get("mute")}


def export(project: FxProject, names: list[str]) -> dict[str, Any]:
    """Write finished WAV files, with a list of everything that went into them."""
    names = list(dict.fromkeys(names)) or list(project.song["sounds"])
    if not names:
        raise DawError("not_found", "This project has no sounds yet.", "Add one with 'daw fx add'.")
    done = []
    rendered = {}
    for name in names:
        rendered[name] = render(project, name)
        samples.check_free(sources(project, name))
    final = managed(project.root, f"renders/{datetime.now():%Y%m%d-%H%M%S}-r{project.head['revision']}-{uuid.uuid4().hex[:4]}")
    staged = staging_name(final)
    staged.mkdir(parents=True)
    try:
        for name, (audio, facts) in rendered.items():
            path = staged / f"{name}.wav"
            path.write_bytes(encode(audio, RATE, facts["channels"]))
            done.append({"file": path.name, "sha256": sha256(path), **facts, "sources": sources(project, name)})
        (staged / "sources.json").write_text(json.dumps({"schema_version": 1, "project": project.song["name"],
                                                         "revision": project.head["revision"], "sounds": done}, indent=2, ensure_ascii=False), encoding="utf-8")
        promote(staged, final)
    finally:
        if staged.exists():
            for file in staged.iterdir():
                file.unlink()
            staged.rmdir()
    return {"folder": str(final), "sounds": done}
