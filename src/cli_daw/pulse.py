"""Pulse: lays patterns out as sections, and defines loops.

It only places existing material on the project's own timeline. The spec is kept in the
project, so the same arrangement can be resolved again.
"""

from __future__ import annotations

import copy
from typing import Any

from .errors import BLOCKED, DawError
from .song import Song, check_shape, find, invalid, new_id
from .timeline import Timeline


def arrange(song: Song, spec: dict[str, Any], revision: int) -> tuple[Song, list[dict[str, Any]]]:
    """Returns the arranged song and the exact position of every clip placed."""
    check_shape(spec, "arrangement")
    if spec.get("base_revision") not in (None, revision):
        raise DawError("stale_revision", f"The arrangement was written for version {spec['base_revision']}, "
                       f"but the project is at version {revision}.", "Check it, then update base_revision.", BLOCKED)
    bars = sum(s["bars"] for s in spec["sections"])
    if spec.get("target_bars", bars) != bars:
        raise invalid(f"The sections add up to {bars} bars, but the target is {spec['target_bars']}.")
    song = copy.deepcopy(song)
    clock = Timeline(song)
    song["length_ticks"] = clock.tick(1 + bars)
    song["arrangement"] = {**spec, "base_revision": None}
    song["sections"], placed, bar = [], [], 1
    layers = [layer["track"] for s in spec["sections"] for layer in s["layers"]]
    for track_id in dict.fromkeys(layers):
        track = find(song, track_id, ("tracks",))
        if track["type"] != "instrument":
            raise invalid(f"'{track_id}' holds audio, so it cannot play a pattern.")
        track["clips"] = []
    for section in spec["sections"]:
        song["sections"].append({k: v for k, v in section.items() if k != "layers"} | {"start_bar": bar})
        for layer in section["layers"]:
            enter, leave = layer.get("enter_bar", 1), layer.get("exit_bar", section["bars"])
            if not enter <= leave <= section["bars"]:
                raise invalid(f"In '{section['id']}', '{layer['track']}' does not fit the section's bars.")
            start, end = clock.tick(bar + enter - 1), clock.tick(bar + leave)
            clip = {"id": new_id(song, f"{section['id']}-{layer['track']}"), "start_tick": start,
                    "length_ticks": end - start, "pattern": layer["pattern"]}
            if layer.get("transpose"):
                clip["transpose"] = layer["transpose"]
            find(song, layer["track"], ("tracks",))["clips"].append(clip)
            placed.append({"clip": clip["id"], "track": layer["track"], "bars": [bar + enter - 1, bar + leave - 1],
                           "start_frame": clock.sample(start), "end_frame": clock.sample(end)})
        bar += section["bars"]
    return song, placed


def define_loop(song: Song, name: str, start: int, end: int, repetitions: int = 1) -> dict[str, Any]:
    loop = {"id": new_id(song, name), "name": name, "start_tick": start, "end_tick": end,
            "repetitions": repetitions, "tail": "exact"}
    song.setdefault("loops", []).append(loop)
    return loop


def loop_frames(song: Song, loop: dict[str, Any]) -> dict[str, Any]:
    """The loop's exact range in samples. The end is not part of the loop."""
    clock = Timeline(song)
    start, end = clock.sample(loop["start_tick"]), clock.sample(loop["end_tick"])
    return {**loop, "bars": [clock.bar(loop["start_tick"]), clock.bar(loop["end_tick"]) - 1],
            "start_frame": start, "end_frame": end, "frames": end - start}
