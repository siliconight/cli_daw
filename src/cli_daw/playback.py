"""Plays a song, or a finished file, through the computer's sound device.

A song that did not change since its last export is played from that export. Any other song is played while the engine
makes it, a little ahead of what is heard.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np

from . import bounce, engine, measure
from .errors import DawError
from .files import sha256
from .paths import managed
from .project import Project
from .song import MASTER
from .timeline import Timeline

AHEAD = 2.0  # seconds made before the sound starts, and kept ready while it plays
LONGEST = 3600.0
SETUP = 180.0  # seconds allowed for loading plugins, and for catching up to a later bar
NODE = {"id": MASTER, "trim_db": 0, "gain_db": 0, "pan": 0, "mute": False, "gain_automation": [], "pan_automation": [], "inserts": [], "sends": []}


def _run(work: Path, request: dict[str, Any], *, volume: float, silent: bool, device: str, period: int, ahead: float,
         readable: list[Path], confined: bool) -> dict[str, Any]:
    if volume > 0:
        raise DawError("invalid_input", "The volume can only be turned down.", "Use 0 or a negative number of dB.")
    rate, stop = request["sample_rate"], work / "stop"
    seconds = request["frames"] / rate
    request["playback"] = {"volume_db": volume, "silent": silent, "device": device, "period": period,
                           "buffer": max(period * 2, round(ahead * rate)), "stop_file": str(stop)}
    # Sound that cannot be made fast enough takes longer than itself, so there is time to spare.
    report = engine.call("play", request, timeout=SETUP + (request["start_frame"] / rate + seconds) * 4, work=work, readable=readable,
                         confined=confined, stop=stop)
    heard = report["playback"]
    return {"seconds": round(heard["frames_played"] / rate, 3), "sample_rate": rate, "silent": silent, **heard,
            "steady": not heard["underruns"] and not heard["late_calls"]}


def file(path: Path, *, times: int = 1, volume: float = 0.0, silent: bool = False, device: str = "default",
         period: int = 512, ahead: float = AHEAD) -> dict[str, Any]:
    """Play a finished recording, over and over if asked, with nothing between."""
    loaded = measure.load(path)
    audio, rate = loaded.samples, loaded.rate
    if times < 1 or not len(audio) or len(audio) * times > LONGEST * rate:
        raise DawError("invalid_input", "There is nothing to play, or it would take more than an hour.", "Play it fewer times.")
    with engine.work_folder() as work:
        raw = work / "audio.f32"
        with raw.open("wb") as out:
            for _ in range(times):
                np.asarray(audio, "<f4").tofile(out)
        frames = len(audio) * times
        clip = {"path": str(raw), "tick": 0, "offset": 0, "frames": frames}
        request = {"sample_rate": rate, "start_frame": 0, "frames": frames, "block_size": 512, "ppq": 960,
                   "tempo": [{"tick": 0, "micros_per_quarter": 500000}], "nodes": [NODE | {"clips": [clip]}], "outputs": [{"node": MASTER}]}
        return {"source": "file", "file": str(path)} | _run(work, request, volume=volume, silent=silent, device=device, period=period,
                                                            ahead=ahead, readable=[], confined=True)


def exported(project: Project) -> Path | None:
    """The newest whole export of exactly this version, if its file is still as it was written."""
    renders = managed(project.root, "renders")
    for path in sorted(renders.glob("*/render_manifest.json"), reverse=True) if renders.is_dir() else []:
        try:
            manifest = json.loads(path.read_text(encoding="utf-8"))
            if manifest["kind"] == "bounce" and manifest["snapshot"] == project.head["snapshot"]:
                found = next(f for f in manifest["files"] if f["role"] == "master")
                master = path.parent / "master.wav"
                if sha256(master) == found["sha256"]:
                    return master
        except (OSError, ValueError, KeyError, TypeError, StopIteration):
            continue
    return None


def song(project: Project, *, span: tuple[int, int] | None = None, live: bool = False, times: int = 1, volume: float = 0.0,
         silent: bool = False, device: str = "default", period: int = 512, ahead: float = AHEAD) -> dict[str, Any]:
    how: dict[str, Any] = {"volume": volume, "silent": silent, "device": device, "period": period, "ahead": ahead}
    if not span and not live and (known := exported(project)):
        return file(known, times=times, **how) | {"source": "export"}
    if times != 1:
        raise DawError("invalid_input", "Only a finished export can be repeated.", "Run 'daw bounce' or 'daw preview' first.")
    data, clock = project.song, Timeline(project.song)
    rate, tail = data["sample_rate"], data["tail"]
    start, end = (clock.sample(t) for t in (span or (0, data["length_ticks"])))
    if not span and tail["policy"] == "append":
        end += round(tail["seconds"] * rate)
    playing, omitted = bounce.audible(data)
    with engine.work_folder() as work:
        builder = bounce._Builder(project, work)
        request = {"sample_rate": rate, "start_frame": start, "frames": end - start, "block_size": 512, "ppq": clock.ppq,
                   "tempo": clock.tempo, "meter": clock.meter, "nodes": [builder.node(n) for n in [*playing, *data["buses"]]],
                   "outputs": [{"node": MASTER}]}
        plugins = list(builder.plugins.values())
        return {"source": "live", "tracks_left_out": omitted, "warnings": list(builder.warnings)} | _run(
            work, request, readable=[*(Path(p["folder"]) for p in plugins), *builder.shared],
            confined=all(p["confined"] for p in plugins), **how)
