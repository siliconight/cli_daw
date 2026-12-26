"""Changes to a song. Each function edits a copy that is validated and saved as one revision."""

from __future__ import annotations

import copy
import uuid
from pathlib import Path
from typing import Any

from . import airwindows, midi, recorded, sfizz, uhe, vcse
from .catalog import Catalog
from .errors import IO, DawError
from .files import sha256
from .project import Project
from .song import MASTER, PLAYABLE, Song, clip_events, find, find_clip, invalid, new_id
from .timeline import Timeline
from .wavefile import MAX_BYTES, decode


def new_song(name: str, *, bpm: float = 120, meter: str = "4/4", bars: int = 16, rate: int = 48000,
             key: str | None = None) -> Song:
    try:
        numerator, denominator = map(int, meter.split("/"))
    except ValueError:
        raise DawError("invalid_meter", f"'{meter}' is not a time signature.", "Write it like 4/4 or 7/8.") from None
    song: Song = {
        "schema_version": 1, "project_id": str(uuid.uuid4()), "name": name, "seed": 0, "sample_rate": rate,
        "timebase": {"ppq": 960}, "tempo_map": [{"tick": 0, "bpm": bpm}],
        "meter_map": [{"tick": 0, "numerator": numerator, "denominator": denominator}], "key": key,
        "length_ticks": 1, "tail": {"policy": "exact"}, "sections": [], "patterns": {}, "assets": {},
        "tracks": [], "buses": [{"id": MASTER, "name": "Master"}], "loops": [], "arrangement": None, "locks": []}
    if denominator not in (1, 2, 4, 8, 16, 32) or not 1 <= numerator <= 64:
        raise DawError("invalid_meter", f"'{meter}' is not supported.", "Use a time signature like 4/4 or 7/8.")
    song["length_ticks"] = Timeline(song).tick(bars + 1)
    return song


def origin(category: str | None, source: str, license: str | None) -> dict[str, str]:
    if category not in PLAYABLE:
        raise DawError("rights_unclear", f"It is not known whether you may use {source} in a song.",
                       "If you may, say where it comes from with --origin user-authored, approved-library "
                       "or authorized-import.")
    return {"category": category, "source": source, **({"license": license} if license else {})}


def plugin_spec(project: Project, name: str, *, patch: Path | None = None, state: Path | None = None,
                parameters: list[dict[str, Any]] | None = None, category: str | None = None,
                license: str | None = None) -> dict[str, Any]:
    if ours := next((n for n in vcse.OURS if n.lower() == name.lower()), None):
        vcse.ready(ours)
    found = Catalog().lookup(name)[2]
    spec: dict[str, Any] = {"plugin": {k: found[k] for k in ("class_id", "name", "vendor", "version")}}
    if patch and state:
        raise DawError("patch_invalid", "--patch cannot be combined with --state.")
    if source := patch or state:
        if patch:
            data, suffix, kind = uhe.patch_state(patch, found["name"]), ".state", "component"
            # Sounds that came with a plugin installed by 'daw setup' have a known origin.
            if any((p / "cli-daw-receipt.json").is_file() for p in patch.resolve().parents):
                category, license = category or "approved-library", license or "Included with Surge XT"
            elif patch.resolve().parent == vcse.FOLDER.resolve():
                category, license = category or "approved-library", license or vcse.LICENSE
        else:
            data, suffix, kind = read_limited(source, 64 * 1024 * 1024), ".vstpreset", "vstpreset"
        where = origin(category, source.name, license)
        file, digest = project.add_file("plugin-state", data, suffix)
        spec["state"] = {"file": file, "sha256": digest, "kind": kind, "name": source.stem, "origin": where}
    if parameters:
        spec["parameters"] = parameters
    return spec


def recorded_spec(name: str) -> dict[str, Any]:
    """An installed recorded instrument, played by sfizz."""
    found, spec = recorded.lookup(name), Catalog().lookup(sfizz.PLUGIN_NAME)[2]
    return {"plugin": {k: spec[k] for k in ("class_id", "name", "vendor", "version")},
            "recorded": {"id": found["id"], "name": found["name"], "sha256": sha256(found["path"]),
                         "license": found["license"], "source": found["source"],
                         **({"credit": found["credit"]} if "credit" in found else {})}}


def airwindows_spec(project: Project, effect: str, settings: dict[str, float] | None = None) -> dict[str, Any]:
    """One Airwindows effect, chosen by name."""
    data = airwindows.effect_state(effect, settings)
    spec = plugin_spec(project, airwindows.PLUGIN_NAME)
    file, digest = project.add_file("plugin-state", data, ".state")
    where = {"category": "user-authored", "source": "Settings chosen by name"}
    return {**spec, "state": {"file": file, "sha256": digest, "kind": "component", "name": effect, "origin": where}}


def read_limited(path: Path, limit: int) -> bytes:
    try:
        if path.stat().st_size > limit:
            raise DawError("too_large", f"{path.name} is too large.")
        return path.read_bytes()
    except OSError as e:
        raise DawError("file_missing", f"{path} cannot be read.", "Check the file name.", IO) from e


def add_midi(song: Song, track: Song, path: Path, start: int, where: dict[str, str]) -> tuple[Song, list[str]]:
    """Turn a MIDI file into one pattern and one clip. The song keeps its own tempo."""
    if track["type"] != "instrument":
        raise invalid(f"'{track['id']}' holds audio, not notes.")
    source, ppq = midi.load(path), song["timebase"]["ppq"]

    def scale(tick: int) -> int:
        return (tick * ppq + source["ppq"] // 2) // source["ppq"]
    notes = [{"tick": scale(n["tick"]), "pitch": n["pitch"], "velocity": n["velocity"], "channel": n["channel"] + 1,
              "duration": max(1, scale(n["tick"] + n["duration"]) - scale(n["tick"]))} for n in source["notes"]]
    if not notes:
        raise DawError("invalid_midi", "The MIDI file contains no notes.")
    controllers = [{**c, "tick": scale(c["tick"]), "channel": c["channel"] + 1} for c in source["controllers"]]
    clock = Timeline(song)
    last = start + max([n["tick"] + n["duration"] for n in notes] + [c["tick"] + 1 for c in controllers])
    # Round up to a whole bar, so the pattern can repeat.
    end = clock.tick(int(-(-clock.bar(last) // 1)))
    pattern = new_id(song, path.stem)
    song["patterns"][pattern] = {"name": path.stem, "length_ticks": end - start, "notes": notes,
                                 "controllers": controllers, "origin": where}
    clip = {"id": new_id(song, f"{track['id']}-{path.stem}"), "start_tick": start, "length_ticks": end - start,
            "pattern": pattern}
    track["clips"].append(clip)
    warnings = []
    if [t["micros_per_quarter"] for t in source["tempo"]] != [clock.tempo[0]["micros_per_quarter"]]:
        warnings.append("The MIDI file has its own tempo. The song's tempo is used instead.")
    if source["ignored"]:
        warnings.append(f"Ignored in the MIDI file: {', '.join(source['ignored'])}.")
    return clip, warnings


def add_audio(project: Project, song: Song, track: Song, path: Path, start: int, where: dict[str, str]) -> Song:
    if track["type"] != "audio":
        raise invalid(f"'{track['id']}' plays notes, not audio.", "Add an audio track with 'daw track add --audio'.")
    data = read_limited(path, MAX_BYTES)
    audio = decode(data)
    if audio.rate != song["sample_rate"]:
        raise DawError("rate_mismatch", f"{path.name} is {audio.rate} Hz, but the project is {song['sample_rate']} Hz.",
                       "Convert the file first. It is never resampled silently.")
    file, digest = project.add_file("assets", data, ".wav")
    assets = song["assets"]
    asset = next((k for k, a in assets.items() if a["sha256"] == digest), None)
    if not asset:
        asset = new_id(song, path.stem)
        assets[asset] = {"file": file, "sha256": digest, "name": path.stem, "frames": len(audio.samples),
                         "sample_rate": audio.rate, "channels": audio.channels, "origin": where}
    clip = {"id": new_id(song, f"{track['id']}-{path.stem}"), "start_tick": start, "asset": asset,
            "frames": len(audio.samples)}
    track["clips"].append(clip)
    return clip


# Notes

def own_pattern(song: Song, clip: Song) -> Song:
    """Give a clip its own notes, so editing it cannot change other clips."""
    pattern = song["patterns"][clip["pattern"]]
    users = [c for t in song["tracks"] for c in t["clips"] if c.get("pattern") == clip["pattern"]]
    planned = {layer["pattern"] for s in (song.get("arrangement") or {}).get("sections", []) for layer in s["layers"]}
    if (len(users) == 1 and clip["pattern"] not in planned and pattern["length_ticks"] == clip["length_ticks"]
            and not clip.get("offset_ticks") and not clip.get("transpose")):
        return pattern
    notes, controllers = clip_events(song, clip)
    for event in [*notes, *controllers]:
        event["tick"] -= clip["start_tick"]
    name = new_id(song, f"{clip['id']}-notes")
    song["patterns"][name] = {"length_ticks": clip["length_ticks"], "notes": notes, "controllers": controllers,
                              "origin": {**copy.deepcopy(pattern["origin"]), "parent": clip["pattern"]}}
    clip.pop("offset_ticks", None)
    clip.pop("transpose", None)
    clip["pattern"] = name
    return song["patterns"][name]


def change_notes(song: Song, clip_id: str, action: str, *, bars: str | None = None, pitch: int | None = None,
                 semitones: int = 0, grid: int = 0, velocity: int | None = None, length: int | None = None) -> int:
    """Transpose, quantize, delete or set notes. Returns how many notes were selected."""
    track, clip = find_clip(song, clip_id)
    if track["type"] != "instrument":
        raise invalid(f"'{clip_id}' is audio, so it has no notes.")
    if action == "transpose" and not bars and pitch is None:
        clip["transpose"] = clip.get("transpose", 0) + semitones  # the shared notes stay as they are
        if not clip["transpose"]:
            del clip["transpose"]
        return len(clip_events(song, clip)[0])
    pattern = own_pattern(song, clip)
    begin, end = Timeline(song).span(bars) if bars else (clip["start_tick"], clip["start_tick"] + clip["length_ticks"])
    chosen = [n for n in pattern["notes"]
              if begin <= clip["start_tick"] + n["tick"] < end and pitch in (None, n["pitch"])]
    if not chosen:
        raise DawError("nothing_selected", "No notes match that selection.", "Check the bars and pitch.")
    own = {id(n): [c for c in pattern.get("controllers", []) if c.get("pitch") == n["pitch"] and c.get("channel", 1) == n.get("channel", 1)
                   and n["tick"] <= c["tick"] < n["tick"] + n["duration"]] for n in chosen}  # what shapes only this note goes where it goes
    before = {id(n): n["tick"] for n in chosen}
    for note in chosen:
        if action == "transpose":
            note["pitch"] += semitones
            if not 0 <= note["pitch"] <= 127:
                raise invalid("That would move notes outside the MIDI range.")
        elif action == "quantize":
            at = clip["start_tick"] + note["tick"]
            tick = (at + grid // 2) // grid * grid - clip["start_tick"]
            note["tick"] = tick if 0 <= tick < pattern["length_ticks"] else note["tick"]
        elif action == "set":
            note["velocity"] = velocity if velocity is not None else note["velocity"]
            note["duration"] = length if length is not None else note["duration"]
        for c in own[id(note)]:
            c.update(pitch=note["pitch"], tick=min(pattern["length_ticks"] - 1, c["tick"] + note["tick"] - before[id(note)]))
    if action == "delete":
        gone = {id(n) for n in chosen} | {id(c) for shapes in own.values() for c in shapes}
        pattern["notes"] = [n for n in pattern["notes"] if id(n) not in gone]
        if "controllers" in pattern:
            pattern["controllers"] = [c for c in pattern["controllers"] if id(c) not in gone]
    elif any(own.values()):
        pattern["controllers"].sort(key=lambda c: c["tick"])
    pattern["notes"].sort(key=lambda n: (n["tick"], n["pitch"]))
    return len(chosen)


def add_note(song: Song, clip_id: str, at: int, length: int, pitch: int, velocity: int) -> None:
    track, clip = find_clip(song, clip_id)
    if track["type"] != "instrument":
        raise invalid(f"'{clip_id}' is audio, so it has no notes.")
    tick = at - clip["start_tick"]
    if not 0 <= tick < clip["length_ticks"]:
        raise invalid("That position is outside the clip.")
    pattern = own_pattern(song, clip)
    pattern["notes"].append({"tick": tick, "duration": length, "pitch": pitch, "velocity": velocity, "channel": 1})
    pattern["notes"].sort(key=lambda n: (n["tick"], n["pitch"]))


# Mixer

def remove(song: Song, wanted: str) -> str:
    """Remove a track, bus, clip or loop. Returns what it was."""
    if wanted == MASTER:
        raise invalid("The master bus cannot be removed.")
    for kind in ("tracks", "buses", "loops"):
        for item in song.get(kind, []):
            if item["id"] == wanted:
                if kind == "buses" and any(wanted == n.get("output") or wanted in [s["bus"] for s in n.get("sends", [])]
                                           for n in [*song["tracks"], *song["buses"]]):
                    raise invalid(f"Other tracks still feed '{wanted}'.", "Reroute them first.")
                song[kind].remove(item)
                return kind[:-1].replace("buse", "bus")
            for clip in item.get("clips", []):
                if clip["id"] == wanted:
                    item["clips"].remove(clip)
                    return "clip"
            for insert in item.get("inserts", []):
                if insert["id"] == wanted:
                    item["inserts"].remove(insert)
                    return "effect"
    raise DawError("not_found", f"The project has nothing called '{wanted}'.", "See 'daw inspect PROJECT'.")


def set_send(song: Song, source: str, bus: str, level: float | None, pre: bool) -> None:
    """Set a send's level. None removes it."""
    node = find(song, source)
    find(song, bus, ("buses",))
    sends = [s for s in node.get("sends", []) if s["bus"] != bus]
    if level is not None:
        sends.append({"bus": bus, "level_db": level, "position": "pre_fader" if pre else "post_fader"})
    node["sends"] = sends


def parse_points(text: str, clock: Timeline) -> list[dict[str, Any]]:
    """'1=0,9=-6,17=-6!' : bar=value. A '!' holds the value until the next point."""
    points = []
    for item in text.split(","):
        bar, _, value = item.strip().partition("=")
        step = value.endswith("!")
        try:
            points.append({"tick": clock.tick(float(bar)), "value": float(value.rstrip("!")), **({"step": True} if step else {})})
        except (ValueError, OverflowError):
            raise DawError("invalid_automation", f"'{item}' is not a point.", "Write BAR=VALUE, like 9=-6.") from None
    return sorted(points, key=lambda p: p["tick"])


def automate(song: Song, target: str, control: str, points: list[dict[str, Any]]) -> None:
    """Replace a control's automation. No points removes it."""
    if control in ("gain", "pan"):
        node, key = find(song, target), f"{control}_automation"
        node.pop(key, None)
        if points:
            node[key] = points
        return
    if not control.isdigit():
        raise DawError("invalid_automation", f"'{control}' cannot be automated.",
                       "Use gain, pan or a parameter ID from 'daw plugins inspect'.")
    for node in [*song["tracks"], *song["buses"]]:
        for plugin in ([node["instrument"]] if node["id"] == target and "instrument" in node else
                       [i for i in node.get("inserts", []) if i["id"] == target]):
            lanes = [a for a in plugin.get("automation", []) if a["id"] != int(control)]
            plugin["automation"] = lanes + ([{"id": int(control), "points": points}] if points else [])
            return
    raise DawError("not_found", f"'{target}' is not an instrument track or an effect.", "See 'daw inspect PROJECT'.")
