"""Exports a project: master, mix, stems and MIDI from one render pass."""

from __future__ import annotations

import hashlib
import io
import json
import math
import platform
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

import mido
import numpy as np

from . import __version__, engine, meter, midi, progress, recorded, sfizz, vcse
from .catalog import Catalog
from .errors import BLOCKED, IO, DawError
from .files import app_home, promote, save_own_json, sha256
from .paths import managed
from .project import Project
from .render_test import verify_wav
from .song import MASTER, Song, find, new_id, track_events
from .sounds import HELD
from .timeline import Timeline
from .wavefile import decode, say_loop

RESIDUAL_LIMIT = -90.0  # dBFS: how closely the stems must add up to the mix


def audible(song: Song) -> tuple[list[Song], list[str]]:
    """Tracks that play, and the IDs of those left out by mute or solo."""
    solo = any(t.get("solo") for t in song["tracks"])
    playing = [t for t in song["tracks"] if not t.get("mute") and (t.get("solo") or not solo)]
    return playing, [t["id"] for t in song["tracks"] if t not in playing]


def freeze_key(song: Song, track: Song) -> str:
    """Changes with everything that the sound of the bare instrument depends on. Effects and faders come after it."""
    notes, controllers = track_events(song, track)
    parts = [track["instrument"], notes, controllers, song["tempo_map"], song["meter_map"], song["timebase"], song["sample_rate"],
             song["length_ticks"], song["tail"], __version__]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


# Copies of these may play at the same time, as every DAW lets them. Two exports then differ by no more than noise at -100 dBFS, and the
# synths among them start at random phases anyway. sfizz is not one: its copies draw takes from one hidden row of random numbers.
INDEPENDENT = ("Airwindows Consolidated", "OB-Xf", "Surge XT", "Surge XT Effects")


class _Builder:
    """Turns a song into an engine request, copying what the engine needs into the work folder."""

    def __init__(self, project: Project, work: Path):
        self.project, self.work, self.song = project, work, project.song
        nodes = [*self.song["tracks"], *self.song["buses"]]
        used = {i["plugin"]["name"] for n in nodes for i in [*([n["instrument"]] if "instrument" in n else []), *n.get("inserts", [])]}
        for name in used & set(vcse.OURS):  # an update of the program brings new ones, and older songs must still play
            vcse.ready(name)
        self.catalog = Catalog()
        self.plugins: dict[str, dict[str, Any]] = {}
        self.warnings: list[str] = []
        self.raw: dict[str, str] = {}
        self.shared: set[Path] = set()  # folders with recordings, which plugins may read

    def plugin(self, spec: Song) -> dict[str, Any]:
        wanted = spec["plugin"]
        found = self.plugins.get(wanted["class_id"])
        if not found:
            try:
                found = self.catalog.resolve(wanted["class_id"])
            except DawError as e:
                e.message = e.message.replace(wanted["class_id"], wanted["name"])
                raise
            self.plugins[wanted["class_id"]] = found
            if wanted.get("version") and wanted["version"] != found["version"]:
                self.warnings.append(f"{found['name']} is version {found['version']}, but the project was made "
                                     f"with {wanted['version']}. It may sound different.")
        result = {"path": found["path"], "class_id": found["class_id"],
                  "parameters": spec.get("parameters", []), "automation": spec.get("automation", [])}
        if state := spec.get("state"):
            source = self.project.checked(state["file"], state["sha256"])
            copy = self.work / source.name
            if not copy.exists():
                shutil.copyfile(source, copy)
            result["state" if state["kind"] == "vstpreset" else "component_state"] = str(copy)
        if wanted := spec.get("recorded"):
            settings = self.work / f"recorded-{wanted['sha256'][:16]}.state"
            if not settings.exists():
                settings.write_bytes(sfizz.sfz_state(recorded.find_file(self.song["name"], wanted)))
            result["component_state"] = str(settings)
            self.shared.add(recorded.root())
        return result

    def audio(self, asset_id: str) -> str:
        if asset_id not in self.raw:
            asset = self.song["assets"][asset_id]
            decoded = decode(self.project.checked(asset["file"], asset["sha256"]).read_bytes())
            if len(decoded.samples) != asset["frames"] or decoded.rate != asset["sample_rate"]:
                raise DawError("file_changed", f"The audio file '{asset_id}' does not match the project.", "", IO)
            path = self.work / f"audio-{len(self.raw)}.f32"
            decoded.samples.astype("<f4").tofile(path)
            self.raw[asset_id] = str(path)
        return self.raw[asset_id]

    def node(self, item: Song) -> dict[str, Any]:
        node: dict[str, Any] = {
            "id": item["id"], "trim_db": item.get("trim_db", 0), "gain_db": item.get("gain_db", 0),
            "pan": item.get("pan", 0), "mute": item.get("mute", False),
            "gain_automation": item.get("gain_automation", []), "pan_automation": item.get("pan_automation", []),
            "inserts": [self.plugin(i) for i in item.get("inserts", []) if not i.get("bypass")],
            "sends": [{"to": s["bus"], "level_db": s["level_db"], "pre_fader": s.get("position") == "pre_fader"}
                      for s in item.get("sends", [])]}
        if "output" in item:
            node["output"] = item["output"]
        frozen = item.get("frozen")
        if frozen and frozen["key"] != freeze_key(self.song, item):
            self.warnings.append(f"'{item['id']}' changed after it was frozen, so its instrument plays again. Freeze it again to save time.")
            frozen = None
        if frozen:
            node["clips"] = [{"path": self.audio(frozen["asset"]), "tick": 0, "offset": 0, "frames": self.song["assets"][frozen["asset"]]["frames"],
                              "gain_db": 0, "fade_in": 0, "fade_out": 0}]
        elif item.get("type") == "instrument":
            notes, controllers = track_events(self.song, item)
            node.update(instrument=self.plugin(item["instrument"]),
                        notes=[{**n, "channel": n["channel"] - 1} for n in notes],
                        controllers=[{**c, "channel": c["channel"] - 1} for c in controllers])
        elif item.get("type") == "audio":
            node["clips"] = [{"path": self.audio(c["asset"]), "tick": c["start_tick"],
                              "offset": c.get("offset_frames", 0), "frames": c["frames"],
                              "gain_db": c.get("gain_db", 0), "fade_in": c.get("fade_in_frames", 0),
                              "fade_out": c.get("fade_out_frames", 0)} for c in item["clips"]]
        return node


def write_midi(song: Song, path: Path) -> None:
    """A type 1 file: tempo, time signatures and section names, then one track per instrument."""
    clock, clock_track = Timeline(song), []
    for t in clock.tempo:
        clock_track.append((t["tick"], mido.MetaMessage("set_tempo", tempo=t["micros_per_quarter"])))
    for m in song["meter_map"]:
        clock_track.append((m["tick"], mido.MetaMessage("time_signature", numerator=m["numerator"],
                                                        denominator=m["denominator"])))
    for s in song.get("sections", []):
        clock_track.append((clock.tick(s["start_bar"]), mido.MetaMessage("marker", text=s["name"])))
    lists = [(song["name"], clock_track)]
    for track in song["tracks"]:
        if track["type"] != "instrument":
            continue
        notes, controllers = track_events(song, track)
        # At the same tick: ends first, then controllers, then starts.
        events: list[tuple[int, int, mido.Message]] = []
        for n in notes:
            common = {"note": n["pitch"], "channel": n["channel"] - 1}
            events.append((n["tick"], 2, mido.Message("note_on", velocity=n["velocity"], **common)))
            events.append((n["tick"] + n["duration"], 0, mido.Message("note_off", velocity=0, **common)))
        for c in controllers:
            channel, value = c["channel"] - 1, c["value"]
            if "pitch" in c:
                if c["number"] != midi.AFTERTOUCH:  # MIDI 1.0 knows no other value for a single note
                    continue
                message = mido.Message("polytouch", channel=channel, note=c["pitch"], value=round(value * 127))
            elif c["number"] == midi.PITCH_BEND:
                message = mido.Message("pitchwheel", channel=channel, pitch=round(value * 16383) - 8192)
            elif c["number"] == midi.AFTERTOUCH:
                message = mido.Message("aftertouch", channel=channel, value=round(value * 127))
            else:
                message = mido.Message("control_change", channel=channel, control=c["number"], value=round(value * 127))
            events.append((c["tick"], 1, message))
        events.sort(key=lambda e: e[:2])
        lists.append((track["name"], [(tick, message) for tick, _, message in events]))
    song_file = mido.MidiFile(type=1, ticks_per_beat=clock.ppq, charset="utf-8")
    for name, items in lists:
        track, now = mido.MidiTrack([mido.MetaMessage("track_name", name=name)]), 0
        for tick, message in sorted(items, key=lambda i: i[0]):
            track.append(message.copy(time=tick - now))
            now = tick
        track.append(mido.MetaMessage("end_of_track", time=max(0, song["length_ticks"] - now)))
        song_file.tracks.append(track)
    buffer = io.BytesIO()
    song_file.save(file=buffer)
    with path.open("xb") as f:
        f.write(buffer.getvalue())
    if len(midi.load(path)["notes"]) != sum(len(track_events(song, t)[0]) for t in song["tracks"]
                                            if t["type"] == "instrument"):
        raise DawError("invalid_output", "The MIDI file failed its checks and was discarded.", "", IO)


def midi_leaves_out(song: Song) -> list[str]:
    """What the song has and a MIDI file cannot hold. Notes, tempo, sections, wheels, pedals and joined notes do go along."""
    nodes = [*song["tracks"], *song["buses"]]
    plugins = [(n, p) for n in nodes for p in [n.get("instrument"), *n.get("inserts", [])] if p]

    def names(found: Any) -> str:
        ids = list(dict.fromkeys(found))
        return ", ".join(ids[:6]) + (f" and {len(ids) - 6} more" if len(ids) > 6 else "")
    parts = [("The sounds themselves (another program plays the notes with its own)", [t["name"] for t in song["tracks"] if t["type"] == "instrument"]),
             ("Audio recordings", [t["name"] for t in song["tracks"] if t["type"] == "audio" and t["clips"]]),
             ("Volume and panning, fixed or moving", [n["name"] for n in nodes if any(n.get(k) for k in ("gain_db", "pan", "gain_automation", "pan_automation"))]),
             ("Effects", [n["name"] for n in nodes if n.get("inserts")]),
             ("Moving settings inside a plugin", [n["name"] for n, p in plugins if p.get("automation")]),
             ("Expression of single notes in a chord", [t["name"] for t in song["tracks"] if t["type"] == "instrument"
                                                        and any("pitch" in c and c["number"] != midi.AFTERTOUCH for c in track_events(song, t)[1])]),
             ("Mute and solo", [t["name"] for t in song["tracks"] if t.get("mute") or t.get("solo")])]
    return [f"{what}: {names(found)}" for what, found in parts if found]


LOOP_LEAD = 12.0  # seconds of the end to play before the start, so reverb and ringing notes carry over
LOOP_BLEND = 0.03  # seconds at the very end that fade into what is heard before the start


def _state(controllers: list[dict[str, Any]], tick: int) -> dict[tuple[int, int], float]:
    """Where every pedal and wheel stands just before a moment, by channel and number."""
    return {(c["channel"], c["number"]): c["value"] for c in controllers if c["tick"] < tick and "pitch" not in c}


REST = {7: 100 / 127, 10: 64 / 127, 11: 1.0, midi.PITCH_BEND: 8192 / 16383}  # where a controller stands before anybody moves it; the others at 0


def _again(points: list[dict[str, Any]], skip: int, lead: int) -> list[dict[str, Any]]:
    """Automation for the end of the song, followed by automation for all of it."""
    if not points:
        return []
    before = [p for p in points if p["tick"] <= skip]
    after = next((p for p in points if p["tick"] > skip), None)
    level = before[-1]["value"] if before else points[0]["value"]
    held = {"step": True} if before and before[-1].get("step") else {}  # a step holds until the next point
    if before and after and not held:
        a = before[-1]
        level += (after["value"] - a["value"]) * (skip - a["tick"]) / (after["tick"] - a["tick"])
    ending = [{**p, "tick": p["tick"] - skip} for p in points if skip < p["tick"] < skip + lead]
    last = {"tick": lead - 1, "value": points[-1]["value"]}
    start = [] if points[0]["tick"] == 0 else [{"tick": lead, "value": points[0]["value"]}]
    return [{"tick": 0, "value": level, **held}, *(p for p in ending if p["tick"] < lead - 1), last, *start,
            *({**p, "tick": p["tick"] + lead} for p in points)]


def _play_end_first(node: dict[str, Any], length: int, lead: int) -> None:
    skip = length - lead
    for kind in ("notes", "controllers", "clips"):
        if kind in node:
            events, before = node[kind], []
            if kind == "controllers":  # begin as the song would be there, and begin the song itself with nothing left over
                now, last = _state(events, skip + 1), _state(events, length)
                before = [{"tick": 0, "channel": c, "number": n, "value": v} for (c, n), v in now.items()]
                events = [*({"tick": 0, "channel": c, "number": n, "value": REST.get(n, 0.0)} for c, n in last), *events]
            node[kind] = [*before, *({**e, "tick": e["tick"] - skip} for e in node[kind] if skip <= e["tick"] < length)]
            node[kind] += [{**e, "tick": e["tick"] + lead} for e in events]
    for kind in ("gain_automation", "pan_automation"):
        node[kind] = _again(node[kind], skip, lead)
    for plugin in [*([node["instrument"]] if "instrument" in node else []), *node["inserts"]]:
        plugin["automation"] = [{**lane, "points": _again(lane["points"], skip, lead)} for lane in plugin["automation"]]


def _close_loop(path: Path, lead: int, sample_format: str) -> None:
    """Drop the extra audio before the start, and blend the last moment into it.

    What came just before the first sample is then also what ends the file, so nothing jumps
    when a player goes back to the start.
    """
    header, width = (58, 4) if sample_format == "float32" else (44, 3)
    raw = path.read_bytes()
    head, body = bytearray(raw[:header]), raw[header:]
    cut = lead * 2 * width

    def read(data: bytes) -> np.ndarray:
        if width == 4:
            return np.frombuffer(data, "<f4").astype(np.float64)
        wide = np.zeros((len(data) // 3, 4), np.uint8)
        wide[:, 1:] = np.frombuffer(data, np.uint8).reshape(-1, 3)
        return (wide.view("<i4")[:, 0] >> 8).astype(np.float64)

    rise = np.repeat(np.linspace(0, 1, lead), 2)
    ending = read(body[-cut:]) * (1 - rise) + read(body[:cut]) * rise
    if width == 4:
        done = ending.astype("<f4").tobytes()
    else:
        done = np.rint(ending).astype("<i4").view(np.uint8).reshape(-1, 4)[:, :3].tobytes()
    body = body[cut:-cut] + done
    head[4:8] = (header - 8 + len(body)).to_bytes(4, "little")
    head[-4:] = len(body).to_bytes(4, "little")
    if width == 4:
        head[-12:-8] = (len(body) // 8).to_bytes(4, "little")  # the frame count kept beside float audio
    path.write_bytes(bytes(head) + body)


def stem_residual(stems: list[Path], mix: Path) -> float | None:
    """RMS level of what is left after subtracting every stem from the mix."""
    header = 58
    size = mix.stat().st_size - header
    total, step = 0.0, 1 << 23
    for at in range(0, size, step):
        def part(path: Path) -> np.ndarray:
            return np.fromfile(path, "<f4", min(step, size - at) // 4, offset=header + at).astype(np.float64)
        rest = part(mix)
        for stem in stems:
            rest -= part(stem)
        total += float((rest**2).sum())
    return 10 * math.log10(total / (size // 4)) if total else None


def run(project: Project, *, stems: bool = False, mix: bool = False, with_midi: bool = False,
        span: tuple[int, int] | None = None, label: str = "", sample_format: str = "pcm24",
        block_size: int = 512, fresh: bool = False) -> dict[str, Any]:
    """Render to a new folder under renders/. With a span, only those ticks are kept.

    An export of exactly the same song with the same plugins is found and used again, unless a fresh one is asked for.
    """
    song = project.song
    clock = Timeline(song)
    rate = song["sample_rate"]
    start, end = (clock.sample(t) for t in (span or (0, song["length_ticks"])))
    tail = song["tail"]
    if not span and tail["policy"] == "append":
        end += round(tail["seconds"] * rate)
    lead = blend = 0
    if not span and tail["policy"] == "loop":
        if len(song["tempo_map"]) > 1 or len(song["meter_map"]) > 1:
            raise DawError("invalid_loop", "A seamless loop needs one tempo and one time signature.",
                           "Use 'daw set --tail SECONDS' to export the song with an ending instead.")
        length, one = song["length_ticks"], clock.tick(2)
        bars = math.ceil(LOOP_LEAD * rate / clock.sample(one))
        audio = any(t["type"] == "audio" for t in song["tracks"])  # a recording may reach across the whole song
        lead = length if audio else min(length, bars * one)
        blend = min(round(LOOP_BLEND * rate), clock.sample(lead) // 2)
        start = clock.sample(lead)
        end = clock.sample(lead + length)
    frames = end - start
    playing, omitted = audible(song)
    needed = [*playing, *song["buses"]]
    feeding = [n["id"] for n in needed if n.get("output") == MASTER]

    outputs: list[dict[str, Any]] = [{"node": MASTER, "file": "master.wav", "format": sample_format, "role": "master"}]
    if mix or stems:
        outputs.append({"node": MASTER, "tap": "input", "file": "mix.wav", "format": "float32", "role": "mix"})
    if stems:
        outputs += [{"node": n, "tap": "edge", "to": MASTER, "file": f"stems/{i:02}-{n}.wav", "format": "float32",
                     "role": "stem"} for i, n in enumerate(feeding, 1)]

    size = sum(frames * (8 if o["format"] == "float32" else 6) for o in outputs)
    (app_home() / "work").mkdir(parents=True, exist_ok=True)
    for place in (app_home(), project.root):
        if shutil.disk_usage(place).free < size * 2.2 + 50_000_000:
            raise DawError("disk_full", f"The export needs about {size * 2.2 / 1e6:.0f} MB free on {place.anchor}",
                           "Free some space and try again.", IO)

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    name = f"{stamp}-r{project.head['revision']}" + (f"-{label}" if label else "")
    renders = managed(project.root, "renders")
    renders.mkdir(exist_ok=True)
    staged = renders / f".{name}.{uuid.uuid4().hex[:8]}.partial"
    try:
        with engine.work_folder() as work:
            (work / "stems").mkdir()
            builder = _Builder(project, work)
            request = {
                "sample_rate": rate, "start_frame": start, "frames": frames, "block_size": block_size,
                "ppq": clock.ppq, "tempo": clock.tempo, "meter": clock.meter,
                "nodes": [builder.node(n) for n in needed],
                "independent": sorted({p["path"] for p in builder.plugins.values() if p["name"] in INDEPENDENT}),
                "outputs": [{"path": str(work / o["file"])} | {k: o[k] for k in ("node", "tap", "to", "format") if k in o}
                            for o in outputs]}
            if lead:
                request.update(start_frame=start - blend, frames=frames + blend)
                for node in request["nodes"]:
                    _play_end_first(node, song["length_ticks"], lead)
            plugins = list(builder.plugins.values())
            key = _cache_key(request, work, song, plugins, [sample_format, stems, mix, with_midi, label, block_size, blend])
            if not fresh and (known := _again_whole(renders, key)):
                return known
            with progress.rendering(Path(request["outputs"][0]["path"]), request["frames"] * (8 if sample_format == "float32" else 6)):
                report = engine.call("render", request, timeout=max(120.0, end / rate * 20), work=work,
                                     readable=[*(Path(p["folder"]) for p in plugins), *builder.shared],
                                     confined=confined(project, plugins))
            staged.mkdir()
            files = []
            for output, measured in zip(outputs, report["outputs"]):
                source, target = work / output["file"], staged / output["file"]
                if lead:
                    verify_wav(source, frames + blend, rate, output["format"])
                    _close_loop(source, blend, output["format"])
                verify_wav(source, frames, rate, output["format"])
                if lead and output["format"] == "pcm24":
                    source.write_bytes(say_loop(source.read_bytes()))  # game engines read there that it repeats
                target.parent.mkdir(exist_ok=True)
                shutil.copyfile(source, target)
                digest = sha256(target)
                if digest != sha256(source):
                    raise DawError("write_failed", "An exported file was not written correctly.", "", IO)
                files.append({"file": output["file"], "role": output["role"], "node": output["node"],
                              "format": output["format"], "sha256": digest, **measured})
        if with_midi:
            write_midi(song, staged / "song.mid")
            files.append({"file": "song.mid", "role": "midi", "sha256": sha256(staged / "song.mid")})

        warnings = list(builder.warnings)
        residual = None
        if stems:
            residual = stem_residual([staged / f["file"] for f in files if f["role"] == "stem"], staged / "mix.wav")
            if residual is not None and residual > RESIDUAL_LIMIT:
                raise DawError("invalid_output", f"The stems do not add up to the mix ({residual:.0f} dBFS).", "", IO)
        master = files[0]
        if master["silent"]:
            warnings.append("The result is completely silent.")
        if master["clipped_samples"]:
            warnings.append(f"The master was too loud: {master['clipped_samples']} samples were clipped. "
                            "Turn down the master bus.")
        if not span and not lead and (master["end_peak_dbfs"] or -200) > -60:
            warnings.append("The sound is cut off at the end. End the notes earlier, fade the master, "
                            "or add a tail with 'daw set --tail SECONDS'.")
        listening = None
        if song.get("composition") and not span and not master["silent"]:
            finished = decode((staged / master["file"]).read_bytes()).samples
            listening = {"true_peak_dbtp": meter.true_peak(finished), **meter.translation(finished)}
            warnings += [text for bad, text in (
                (listening["true_peak_dbtp"] > -1, "The master rises above -1 dBTP between its samples. Some players will distort it."),
                (listening["whisper_loss"] > 2, "Turned down low, this loses much of itself: too much of it is bass."),
                (listening["loud_sub"] > -8, "Turned up loud, the bass takes over."),
                (listening["loud_edge"] > -2, "Turned up loud, the highs are sharp.")) if bad]
        for node_id, node in report["nodes"].items():
            if node["unmapped_controllers"]:
                numbers = ", ".join(map(str, node["unmapped_controllers"]))
                warnings.append(f"'{node_id}' does not respond to MIDI controllers {numbers}.")
            if node["pre_fader"]["silent"] and not span and any(t["id"] == node_id and t["clips"] for t in playing):
                warnings.append(f"'{node_id}' has clips but makes no sound.")

        warnings += [f"Check your rights to {name} before you release this song. {reason}"
                     for name, reason in sorted(HELD.items()) if any(p["name"] == name for p in plugins)]

        manifest = {
            "schema_version": 1, "cache_key": key, "kind": "preview" if span else "bounce", "project_id": song["project_id"],
            "name": song["name"], "revision": project.head["revision"], "snapshot": project.head["snapshot"],
            "seed": song.get("seed", 0), "sample_rate": rate, "channels": 2, "start_frame": start, "frames": frames,
            "seconds": frames / rate, "tail": tail, "files": files, "stem_residual_dbfs": residual, "listening": listening,
            "tracks_left_out": omitted, "nodes": report["nodes"],
            "plugins": [{k: p[k] for k in ("name", "vendor", "version", "class_id", "fingerprint")} for p in plugins],
            "sources": provenance(song), "engine_version": __version__, "os": platform.platform(),
            "block_size": block_size, "warnings": warnings, "credits": credits(song),
            **({"midi_leaves_out": midi_leaves_out(song)} if with_midi else {})}
        if manifest["credits"]:
            (staged / "CREDITS.txt").write_text("\n".join(manifest["credits"]) + "\n", encoding="utf-8")
        with (staged / "render_manifest.json").open("x", encoding="utf-8", newline="\n") as f:
            json.dump(manifest, f, indent=2, ensure_ascii=False)
        # The folder gets its real name last, so an interrupted export never looks finished.
        target = renders / name
        if target.exists():
            target = renders / f"{name}-{uuid.uuid4().hex[:4]}"
        promote(staged, target)
        _remember_export(key, target / "render_manifest.json")
    except OSError as e:
        raise DawError("write_failed", "The export could not be written.",
                       "Check the free space and that you can write to the project folder.", IO) from e
    finally:
        if staged.exists():
            shutil.rmtree(staged)  # our own unfinished export
    return {"folder": str(target), "reused": False, **{k: manifest[k] for k in RESULT if k in manifest}}


RESULT = ("frames", "sample_rate", "seconds", "files", "stem_residual_dbfs", "tracks_left_out", "warnings", "credits", "midi_leaves_out")


def _cache_key(request: dict[str, Any], work: Path, song: Song, plugins: list[dict[str, Any]], options: list[Any]) -> str:
    """Changes with anything that can change the result: the song, its files, the plugins, the engine and the options."""
    place = json.dumps(str(work))[1:-1]
    text = json.dumps([request, song, sorted((p["class_id"], p["fingerprint"]) for p in plugins), options, __version__,
                       sha256(engine.engine_path())], sort_keys=True).replace(place, "")
    return hashlib.sha256(text.encode()).hexdigest()


def _again_whole(renders: Path, key: str) -> dict[str, Any] | None:
    """An earlier export with this key, if every one of its files is still as it was written."""
    known = _exports().get(key)  # a shared project could hold a forged one
    for path in sorted(renders.glob("*/render_manifest.json"), reverse=True) if known else ():
        try:
            if sha256(path) != known:
                continue
            made = json.loads(path.read_text(encoding="utf-8"))
            if made.get("cache_key") == key and all(sha256(managed(path.parent, f["file"])) == f["sha256"] for f in made["files"]):
                return {"folder": str(path.parent), "reused": True, **{k: made[k] for k in RESULT if k in made}}
        except (DawError, OSError, ValueError, KeyError, TypeError):
            continue
    return None


def _exports() -> dict[str, str]:
    try:
        found = json.loads((app_home() / "exports.json").read_text(encoding="utf-8"))
        return found if isinstance(found, dict) else {}
    except (OSError, ValueError):
        return {}


def _remember_export(key: str, manifest: Path) -> None:
    save_own_json(app_home() / "exports.json", dict(list({**_exports(), key: sha256(manifest)}.items())[-500:]))


def confined(project: Project, plugins: list[dict[str, Any]]) -> bool:
    """Whether to lock the plugins in. A stranger's project may not bring its settings to a plugin that runs with the user's rights."""
    if all(p["confined"] for p in plugins):
        return True
    if not project.ours():
        raise DawError("project_not_trusted", "This project was made on another computer, and uses a plugin that you allowed to run without protection.",
                       "If you trust whoever made it, run 'daw trust PROJECT' first.", BLOCKED)
    return False


def freeze(project: Project, name: str) -> dict[str, Any]:
    """Record a track's instrument, and play the recording from now on. Its notes and its sound stay in the project."""
    song = json.loads(json.dumps(project.song))
    track = find(song, name, ("tracks",))
    if track["type"] != "instrument":
        raise DawError("invalid_input", f"'{name}' is a recording already.")
    if song["tail"]["policy"] == "loop":
        raise DawError("invalid_loop", "A song that loops without a gap cannot have frozen tracks yet.", "Freeze before you turn the loop on.")
    track.pop("frozen", None)
    clock, rate = Timeline(song), song["sample_rate"]
    frames = clock.sample(song["length_ticks"]) + (round(song["tail"]["seconds"] * rate) if song["tail"]["policy"] == "append" else 0)
    with engine.work_folder() as work:
        builder = _Builder(project, work)
        node = builder.node(track) | {"trim_db": 0, "gain_db": 0, "pan": 0, "mute": False, "gain_automation": [], "pan_automation": [], "inserts": [], "sends": [], "output": MASTER}
        plugins = list(builder.plugins.values())
        master = {"id": MASTER, "trim_db": 0, "gain_db": 0, "pan": 0, "mute": False, "gain_automation": [], "pan_automation": [], "inserts": [], "sends": []}
        out = work / "frozen.wav"
        engine.call("render", {"sample_rate": rate, "start_frame": 0, "frames": frames, "block_size": 512, "ppq": clock.ppq, "tempo": clock.tempo, "meter": clock.meter,
                               "nodes": [node, master], "outputs": [{"node": MASTER, "path": str(out), "format": "float32"}]},
                    timeout=max(120.0, frames / rate * 20), work=work, readable=[*(Path(p["folder"]) for p in plugins), *builder.shared],
                    confined=confined(project, plugins))
        verify_wav(out, frames, rate, "float32")
        data = out.read_bytes()
    file, digest = project.add_file("assets", data, ".wav")
    asset = next((k for k, a in song["assets"].items() if a["sha256"] == digest), None) or new_id(song, f"{name}-frozen")
    song["assets"][asset] = {"file": file, "sha256": digest, "name": f"{track['name']}, frozen"[:200], "frames": frames, "sample_rate": rate, "channels": 2,
                             "origin": {"category": "user-authored", "source": f"Recorded from the track '{name}' of this project"}}
    track["frozen"] = {"asset": asset, "key": freeze_key(song, track)}
    revision = project.commit(song, f"Freeze {name}")
    return {"track": name, "revision": revision, "seconds": round(frames / rate, 3), "megabytes": round(len(data) / 1e6, 1),
            "recorded": "recorded" in track["instrument"]}


def unfreeze(project: Project, name: str) -> dict[str, Any]:
    song = json.loads(json.dumps(project.song))
    track = find(song, name, ("tracks",))
    if "frozen" not in track:
        raise DawError("invalid_input", f"'{name}' is not frozen.")
    asset = track.pop("frozen")["asset"]
    if not any(asset in (t.get("frozen", {}).get("asset"), *(c.get("asset") for c in t["clips"])) for t in song["tracks"]):
        del song["assets"][asset]
    return {"track": name, "revision": project.commit(song, f"Unfreeze {name}")}


def provenance(song: Song) -> list[dict[str, Any]]:
    """Where every pattern, recording and plugin setting in the song came from."""
    result = [{"kind": "pattern", "id": k, **p["origin"]} for k, p in song.get("patterns", {}).items()]
    result += [{"kind": "audio", "id": k, "sha256": a["sha256"], **a["origin"]} for k, a in song.get("assets", {}).items()]
    for node in [*song["tracks"], *song["buses"]]:
        for plugin in [node.get("instrument"), *node.get("inserts", [])]:
            if plugin and "state" in plugin:
                result.append({"kind": "plugin settings", "id": node["id"], "name": plugin["state"].get("name", ""),
                               "sha256": plugin["state"]["sha256"], **plugin["state"]["origin"]})
            if plugin and "recorded" in plugin:
                used = plugin["recorded"]
                result.append({"kind": "recorded instrument", "id": node["id"], "name": used["name"], "file": used["id"],
                               "sha256": used["sha256"], "category": "approved-library",
                               "source": f"{used['source']}, {used['name']}", "license": used["license"],
                               **({"credit": used["credit"]} if "credit" in used else {})})
    return result


def credits(song: Song) -> list[str]:
    """The credits that licenses ask for when this song is released."""
    return sorted({i["credit"] for i in provenance(song) if i.get("credit")})


def span_of(song: Song, bars: str | None, loop: str | None) -> tuple[tuple[int, int], str]:
    if loop:
        found = find(song, loop, ("loops",))
        return (found["start_tick"], found["end_tick"]), f"loop-{loop}"
    start, end = Timeline(song).span(bars or "1")
    if start >= song["length_ticks"]:
        raise DawError("invalid_bars", "Those bars are after the end of the song.")
    return (start, min(end, song["length_ticks"])), "bars-" + (bars or "1").replace(":", "-")
