"""The song format: validation, and turning clips into notes."""

from __future__ import annotations

import json
from functools import lru_cache
from importlib import resources
from typing import Any

import jsonschema

from .archive import split_safe
from .errors import DawError
from .timeline import bar_ticks

SCHEMA_VERSION = 1
MASTER = "master"
MAX_NOTES = 400_000
PLAYABLE = {"generated", "user-authored", "approved-library", "authorized-import"}
Song = dict[str, Any]


@lru_cache
def _validator(definition: str = "") -> jsonschema.Draft202012Validator:
    schema = json.loads(resources.files("cli_daw").joinpath("schemas/project.schema.json").read_text("utf-8"))
    if definition:
        schema = {"$ref": f"#/$defs/{definition}", "$defs": schema["$defs"]}
    return jsonschema.Draft202012Validator(schema)


def invalid(message: str, hint: str = "") -> DawError:
    return DawError("project_invalid", message, hint)


def check_shape(data: Any, definition: str = "") -> None:
    """Check the structure against the schema and name the first wrong field."""
    error = jsonschema.exceptions.best_match(_validator(definition).iter_errors(data))
    if error:
        where = ".".join(map(str, error.absolute_path)) or "the top level"
        raise invalid(f"At {where}: {error.message[:300]}")


def _increasing(points: list[dict[str, Any]], what: str, strict: bool = False) -> None:
    for a, b in zip(points, points[1:]):
        if b["tick"] < a["tick"] or (strict and b["tick"] == a["tick"]):
            raise invalid(f"{what} must be in time order.")


def _playable(origin: dict[str, Any], what: str) -> None:
    if origin["category"] not in PLAYABLE:
        raise DawError("rights_unclear", f"{what} is marked '{origin['category']}', so it cannot be used in a song.",
                       "Replace it, or record where it came from if you have the right to use it.")


def validate(song: Song) -> None:
    """Refuse anything that would not render as written."""
    check_shape(song)
    ppq, end = song["timebase"]["ppq"], song["length_ticks"]
    for key, what in (("tempo_map", "Tempo changes"), ("meter_map", "Time signatures")):
        if song[key][0]["tick"] != 0:
            raise invalid(f"{what} must start at tick 0.")
        _increasing(song[key], what, strict=True)
    for a, b in zip(song["meter_map"], song["meter_map"][1:]):
        if (b["tick"] - a["tick"]) % bar_ticks(ppq, a):
            raise invalid("A time signature must change at the start of a bar.")
    bar_ticks(ppq, song["meter_map"][-1])

    seen: set[str] = set()
    tracks, buses = song["tracks"], song["buses"]
    named = [*tracks, *buses, *(c for t in tracks for c in t["clips"]), *song.get("loops", []),
             *(i for n in [*tracks, *buses] for i in n.get("inserts", []))]
    for item in named:
        if item["id"] in seen:
            raise invalid(f"The ID '{item['id']}' is used twice.")
        seen.add(item["id"])
    sections = [s["id"] for s in song.get("sections", [])]
    if len(set(sections)) != len(sections):
        raise invalid("Two sections have the same ID.")

    for asset_id, asset in song.get("assets", {}).items():
        if split_safe(asset["file"]) is None or not asset["file"].startswith("assets/"):
            raise DawError("path_unsafe", f"The audio file '{asset_id}' points outside the project.")
        if asset["sample_rate"] != song["sample_rate"]:
            raise invalid(f"The audio file '{asset_id}' is {asset['sample_rate']} Hz, but the project is "
                          f"{song['sample_rate']} Hz.", "Convert the file first. It is never resampled silently.")
    _check_graph(tracks, buses)
    for node in [*tracks, *buses]:
        for key in ("gain_automation", "pan_automation"):
            _increasing(node.get(key, []), f"Automation on '{node['id']}'")
        for plugin in [*([node["instrument"]] if "instrument" in node else []), *node.get("inserts", [])]:
            for lane in plugin.get("automation", []):
                _increasing(lane["points"], f"Automation on '{node['id']}'")
            state = plugin.get("state")
            if state and "recorded" in plugin:
                raise invalid(f"'{node['id']}' cannot have both a recorded instrument and plugin settings.")
            if state:
                if split_safe(state["file"]) is None or not state["file"].startswith("plugin-state/"):
                    raise DawError("path_unsafe", f"The settings of '{node['id']}' point outside the project.")
                _playable(state["origin"], f"The settings of '{node['id']}'")

    total = 0
    patterns = song.get("patterns", {})
    for pattern_id, pattern in patterns.items():
        for event in [*pattern["notes"], *pattern.get("controllers", [])]:
            if event["tick"] >= pattern["length_ticks"]:
                raise invalid(f"The pattern '{pattern_id}' has an event after its end.")
    for track in tracks:
        if "frozen" in track and track["frozen"]["asset"] not in song.get("assets", {}):
            raise invalid(f"The recording of the frozen track '{track['id']}' is missing.")
        for clip in track["clips"]:
            if track["type"] == "audio":
                asset = song.get("assets", {}).get(clip["asset"])
                if not asset:
                    raise invalid(f"The clip '{clip['id']}' uses a missing audio file.")
                _playable(asset["origin"], f"The audio file '{clip['asset']}'")
                if clip.get("offset_frames", 0) + clip["frames"] > asset["frames"]:
                    raise invalid(f"The clip '{clip['id']}' reaches past the end of its audio file.")
                if clip["start_tick"] >= end:
                    raise invalid(f"The clip '{clip['id']}' starts after the end of the song.")
                continue
            pattern = patterns.get(clip["pattern"])
            if not pattern:
                raise invalid(f"The clip '{clip['id']}' uses the missing pattern '{clip['pattern']}'.")
            _playable(pattern["origin"], f"The pattern '{clip['pattern']}'")
            if clip["start_tick"] + clip["length_ticks"] > end:
                raise invalid(f"The clip '{clip['id']}' ends after the end of the song.")
            pitches = [n["pitch"] + clip.get("transpose", 0) for n in pattern["notes"]]
            if pitches and not 0 <= min(pitches) <= max(pitches) <= 127:
                raise invalid(f"The clip '{clip['id']}' is transposed outside the MIDI range.")
            repeats = clip["length_ticks"] // pattern["length_ticks"] + 2
            total += repeats * (len(pattern["notes"]) + len(pattern.get("controllers", [])))
            if total > MAX_NOTES:
                raise invalid("The song has too many notes.", f"The limit is {MAX_NOTES:,}.")
    for loop in song.get("loops", []):
        if not loop["start_tick"] < loop["end_tick"] <= end:
            raise invalid(f"The loop '{loop['id']}' is not inside the song.")
    known = seen | set(patterns) | set(song.get("assets", {}))
    for lock in song.get("locks", []):
        if lock not in known:
            raise invalid(f"The lock '{lock}' refers to something that does not exist.")


def _check_graph(tracks: list[Song], buses: list[Song]) -> None:
    routes: dict[str, set[str]] = {}
    names = {b["id"] for b in buses}
    if MASTER not in names:
        raise invalid("The project has no master bus.")
    for node in [*tracks, *buses]:
        sends = [s["bus"] for s in node.get("sends", [])]
        if node["id"] == MASTER:
            if "output" in node or sends:
                raise invalid("The master bus is the last stop and cannot feed anything.")
            routes[MASTER] = set()
            continue
        if "output" not in node:
            raise invalid(f"'{node['id']}' has no output.", "Route it to 'master' or another bus.")
        if MASTER in sends or len({node["output"], *sends}) != 1 + len(sends):
            raise invalid(f"'{node['id']}' feeds the same bus twice, or sends directly to the master bus.")
        for target in (node["output"], *sends):
            if target not in names:
                raise invalid(f"'{node['id']}' feeds '{target}', which is not a bus.")
        routes[node["id"]] = {node["output"], *sends}
    done: set[str] = set()
    while len(done) < len(routes):
        ready = {n for n, targets in routes.items() if n not in done and targets <= done}
        if not ready:
            raise DawError("graph_cycle", "Audio is routed in a circle: "
                           + ", ".join(sorted(set(routes) - done)) + ".", "Change one of these outputs or sends.")
        done |= ready


def clip_events(song: Song, clip: Song) -> tuple[list[Song], list[Song]]:
    """A clip's notes and controllers at song time, repeated and cut to fit the clip."""
    pattern = song["patterns"][clip["pattern"]]
    length, begin = pattern["length_ticks"], clip["start_tick"]
    end, transpose = begin + clip["length_ticks"], clip.get("transpose", 0)
    notes, controllers = [], []
    origin = begin - clip.get("offset_ticks", 0) % length
    for start in range(origin, end, length):
        for note in pattern["notes"]:
            tick = start + note["tick"]
            if begin <= tick < end:
                notes.append({"tick": tick, "duration": min(note["duration"], end - tick),
                              "pitch": note["pitch"] + transpose, "velocity": note["velocity"],
                              "channel": note.get("channel", 1), **({"slur": True} if note.get("slur") else {})})
        for c in pattern.get("controllers", []):
            if begin <= start + c["tick"] < end:
                own = {"pitch": min(127, max(0, c["pitch"] + transpose))} if "pitch" in c else {}
                controllers.append({**c, **own, "tick": start + c["tick"], "channel": c.get("channel", 1)})
    return notes, controllers


def _join(notes: list[Song], overlap: int) -> list[Song]:
    """Play the slurs: each joined note lasts until the next one, or a moment longer where overlapping notes really join.
    Elsewhere an overlap would only be two notes at once."""
    result = []
    for i, n in enumerate(notes):
        n = dict(n)
        if n.pop("slur", False):
            after = next((m for m in notes[i + 1:] if m["tick"] > n["tick"] and m["channel"] == n["channel"]), None)
            if after and after["pitch"] != n["pitch"]:
                n["duration"] = after["tick"] - n["tick"] + min(overlap, after["duration"] // 2)
        result.append(n)
    return result


def track_events(song: Song, track: Song) -> tuple[list[Song], list[Song]]:
    """Everything a track plays, as its own instrument plays it."""
    notes: list[Song] = []
    controllers: list[Song] = []
    playing = track.get("playing", {})
    shaped = {name for name, p in song["patterns"].items() if p.get("origin", {}).get("category") == "generated"}
    for clip in track["clips"]:
        n, c = clip_events(song, clip)
        n.sort(key=lambda n: (n["tick"], n["channel"], n["pitch"]))
        notes += _join(n, song["timebase"]["ppq"] // 20 if playing.get("joins") else 0)
        if "wheel" in playing:
            c = [{**e, "value": e["value"] * playing["wheel"]} if e["number"] == 1 else e for e in c]
        # Written for instruments that are known to answer. In others it may do nothing, or only turn the volume down.
        controllers += c if playing.get("expression") or not clip["pattern"] in shaped else [e for e in c if e["number"] != 11]
    notes.sort(key=lambda n: (n["tick"], n["channel"], n["pitch"]))
    controllers.sort(key=lambda c: c["tick"])
    return notes, controllers


def find(song: Song, wanted: str, kinds: tuple[str, ...] = ("tracks", "buses")) -> Song:
    for kind in kinds:
        for item in song.get(kind, []):
            if item["id"] == wanted:
                return item
    choices = ", ".join(i["id"] for kind in kinds for i in song.get(kind, [])) or "none yet"
    raise DawError("not_found", f"The project has nothing called '{wanted}' here.", f"Available: {choices}.")


def find_clip(song: Song, wanted: str) -> tuple[Song, Song]:
    for track in song["tracks"]:
        for clip in track["clips"]:
            if clip["id"] == wanted:
                return track, clip
    raise DawError("not_found", f"The project has no clip called '{wanted}'.", "See 'daw inspect PROJECT'.")


def new_id(song: Song, wanted: str) -> str:
    """The wanted ID, or the same with a number if it is taken."""
    base = "".join(c if c.isascii() and c.isalnum() else "-" for c in wanted.lower()).strip("-")[:50] or "item"
    used = {i["id"] for i in [*song["tracks"], *song["buses"], *song.get("loops", [])]}
    used |= {c["id"] for t in song["tracks"] for c in t["clips"]}
    used |= {i["id"] for n in [*song["tracks"], *song["buses"]] for i in n.get("inserts", [])}
    used |= set(song.get("patterns", {})) | set(song.get("assets", {}))
    candidate, n = base, 2
    while candidate in used:
        candidate, n = f"{base}-{n}", n + 1
    return candidate


def locked_view(song: Song, item: str) -> Any:
    """Everything a lock on this item protects."""
    patterns = song.get("patterns", {})
    for track in song["tracks"]:
        if track["id"] == item:
            return track, {c["pattern"]: patterns[c["pattern"]] for c in track["clips"] if "pattern" in c}
        for clip in track["clips"]:
            if clip["id"] == item:
                return clip, patterns.get(clip.get("pattern", ""))
    for kind in ("buses", "loops"):
        for entry in song.get(kind, []):
            if entry["id"] == item:
                return entry
    return patterns.get(item) or song.get("assets", {}).get(item)

