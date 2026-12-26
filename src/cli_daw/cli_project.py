"""Commands that work on projects."""

from __future__ import annotations

import argparse
import copy
import math
import tempfile
from pathlib import Path
from typing import Any

from . import assemble, audition, bounce, brief, compose, delivery, edit, evidence, intent, listen, measure, originality, picture, playback, players, production, progress, pulse, recorded, render_test, repair, reuse, revise, scenes, sfizz, sounds, vcse
from .catalog import Catalog
from .errors import BLOCKED, DawError
from .files import sha256
from .project import Project, edited_outside, read_json
from .render_test import parse_parameters
from .song import MASTER, PLAYABLE, find, new_id
from .timeline import Timeline

GRIDS = {"1/4": 1, "1/8": 2, "1/16": 4, "1/32": 8, "1/8t": 3, "1/16t": 6}


def number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError
    return value


def saved(project: Project, song: dict[str, Any], action: str, **extra: Any) -> tuple[dict[str, Any], list[str]]:
    revision = project.commit(song, action)
    return {"revision": revision, "action": action, **extra}, [f"{action}. Saved as version {revision}."]


def cmd_init(args: argparse.Namespace) -> Any:
    root = Path(args.project)
    if args.source:
        song = read_json(Path(args.source))
        if not isinstance(song, dict):
            raise DawError("project_invalid", "The song file must contain a JSON object.")
        song.pop("saved", None)
        song = {**edit.new_song(root.name), **song}
        song["project_id"] = edit.new_song("")["project_id"]
    else:
        song = edit.new_song(args.name or root.name, bpm=args.bpm, meter=args.meter, bars=args.bars, rate=args.rate,
                             key=args.key)
    project = Project.create(root, song)
    return {"project": str(project.root), "revision": 1}, [f"Created {project.root}"]


def cmd_inspect(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song, clock = project.song, Timeline(project.song)
    seconds = clock.sample(song["length_ticks"]) / song["sample_rate"]
    lines = [f"{song['name']}, version {project.head['revision']}",
             f"{clock.bar(song['length_ticks']) - 1:g} bars, {int(seconds // 60)}:{seconds % 60:06.3f}, "
             f"{song['tempo_map'][0]['bpm']:g} BPM, {song['meter_map'][0]['numerator']}/{song['meter_map'][0]['denominator']}"
             + (f", {song['key']}" if song.get("key") else "")]
    for s in song.get("sections", []):
        lines.append(f"  Bars {s['start_bar']} to {s['start_bar'] + s['bars'] - 1}: {s['name']}")
    for node in [*song["tracks"], *song["buses"]]:
        state = [f"{node.get('gain_db', 0):g} dB"] + [k for k in ("mute", "solo") if node.get(k)]
        if node["id"] in song.get("locks", []):
            state.append("locked")
        lines.append(f"{node['id']}: {node['name']} ({', '.join(state)})" + (f" -> {node['output']}" if "output" in node else ""))
        if "instrument" in node:
            sound = node["instrument"].get("state", {}).get("name")
            lines.append(f"  Plays {node['instrument']['plugin']['name']}" + (f", {sound}" if sound else ""))
        for i in node.get("inserts", []):
            lines.append(f"  Effect {i['id']}: {i['plugin']['name']}" + (" (bypassed)" if i.get("bypass") else ""))
        for s in node.get("sends", []):
            lines.append(f"  Sends to {s['bus']} at {s['level_db']:g} dB")
        for c in node.get("clips", []):
            lines.append(f"  Clip {c['id']} at bar {clock.bar(c['start_tick']):g}")
    for loop in song.get("loops", []):
        lines.append(f"Loop {loop['id']}: bars {clock.bar(loop['start_tick']):g} to {clock.bar(loop['end_tick']) - 1:g}")
    return {**project.head, "seconds": seconds, "song": song}, lines


def cmd_validate(args: argparse.Namespace) -> Any:
    """Check the project and its files. Loads no plugins."""
    project = Project.open(Path(args.project))
    for name, digest in project.files().items():
        project.checked(name, digest)
    return {**project.head, "files_checked": len(project.files())}, [
        f"The project is valid. {len(project.files())} files match."]


def cmd_apply(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = edited_outside(Path(args.song))
    return saved(project, song, f"Apply {Path(args.song).name}")


def cmd_set(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    bars = Timeline(song).bar(song["length_ticks"]) - 1
    if args.bpm is not None:
        if len(song["tempo_map"]) > 1:
            raise DawError("project_invalid", "The song has several tempos.", "Edit them with 'daw apply'.")
        song["tempo_map"][0]["bpm"] = args.bpm
    if args.bars is not None:
        song["length_ticks"] = Timeline(song).tick(args.bars + 1)
        bars = args.bars
    if args.key is not None:
        song["key"] = args.key or None
    if args.loop:
        song["tail"] = {"policy": "loop"}
    elif args.tail is not None:
        song["tail"] = {"policy": "append", "seconds": args.tail} if args.tail else {"policy": "exact"}
    return saved(project, song, f"Change song settings ({bars:g} bars)")


def cmd_track(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    if args.action == "add":
        track: dict[str, Any] = {"id": new_id(song, args.id), "name": args.name or args.id, "clips": [], "output": args.output}
        if args.audio + bool(args.plugin) + bool(args.recorded) != 1:
            raise DawError("project_invalid", "Choose one of --plugin NAME, --recorded NAME or --audio.")
        track["type"] = "audio" if args.audio else "instrument"
        if not args.audio:
            track["instrument"] = plugin_from(project, args)
        song["tracks"].append(track)
        return saved(project, song, f"Add track {track['id']}", id=track["id"])
    track = find(song, args.id, ("tracks",))
    if args.plugin or args.recorded:
        track["instrument"] = plugin_from(project, args)
    elif args.param:
        changed = {p["id"]: p for p in parse_parameters(args.param)}
        kept = [p for p in track["instrument"].get("parameters", []) if p["id"] not in changed]
        track["instrument"]["parameters"] = kept + list(changed.values())
    apply_mix(track, args)
    return saved(project, song, f"Change track {args.id}")


def plugin_from(project: Project, args: argparse.Namespace) -> dict[str, Any]:
    if getattr(args, "recorded", None):
        if args.plugin or args.patch or args.state or args.param:
            raise DawError("invalid_input", "--recorded cannot be combined with --plugin, --patch, --state or --param.")
        return edit.recorded_spec(args.recorded)
    return edit.plugin_spec(project, args.plugin, patch=Path(args.patch) if args.patch else None,
                            state=Path(args.state) if args.state else None, parameters=parse_parameters(args.param or []),
                            category=args.origin, license=args.license)


def apply_mix(node: dict[str, Any], args: argparse.Namespace) -> None:
    for key, option in (("gain_db", "gain"), ("trim_db", "trim"), ("pan", "pan"), ("mute", "mute"), ("solo", "solo"),
                        ("output", "output"), ("name", "name")):
        if getattr(args, option, None) is not None:
            node[key] = getattr(args, option)


def cmd_bus(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    if args.action == "add":
        bus = {"id": new_id(song, args.id), "name": args.name or args.id, "output": args.output or MASTER}
        song["buses"].insert(-1, bus)
        return saved(project, song, f"Add bus {bus['id']}", id=bus["id"])
    apply_mix(find(song, args.id, ("buses",)), args)
    return saved(project, song, f"Change bus {args.id}")


def cmd_effect(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    node = find(song, args.target)
    if args.airwindows:
        if args.patch or args.state or args.param:
            raise DawError("invalid_input", "--airwindows cannot be combined with --patch, --state or --param.")
        name, settings = parse_airwindows(args.airwindows)
        spec = edit.airwindows_spec(project, name, settings)
    else:
        spec = plugin_from(project, args)
        name = spec["plugin"]["name"]
    insert = {"id": new_id(song, args.id or f"{args.target}-{name}"), **spec}
    node.setdefault("inserts", []).append(insert)
    return saved(project, song, f"Add {name} to {args.target}", id=insert["id"])


def parse_airwindows(text: str) -> tuple[str, dict[str, float]]:
    """Read 'Tube2:input=0.5,tube=0.3'."""
    name, _, rest = text.partition(":")
    settings: dict[str, float] = {}
    for item in filter(None, rest.split(",")):
        key, _, value = item.partition("=")
        try:
            settings[key.strip().lower()] = float(value)
        except ValueError:
            raise DawError("parameter_invalid", f"'{item}' is not a setting.",
                           "Write it like Tube2:input=0.5,tube=0.3") from None
    return name.strip(), settings


def cmd_send(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    edit.set_send(song, args.source, args.bus, None if args.off else args.level, args.pre)
    return saved(project, song, f"{'Remove' if args.off else 'Set'} the send from {args.source} to {args.bus}")


def cmd_clip(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    track, path = find(song, args.track, ("tracks",)), Path(args.file)
    start = Timeline(song).tick(args.bar)
    where = edit.origin(args.origin, path.name, args.license)
    warnings: list[str] = []
    if path.suffix.lower() in (".mid", ".midi"):
        clip, warnings = edit.add_midi(song, track, path, start, where)
    else:
        clip = edit.add_audio(project, song, track, path, start, where)
    result, lines = saved(project, song, f"Add clip {clip['id']}", id=clip["id"], warnings=warnings)
    return result, lines + [f"Warning: {w}" for w in warnings]


def cmd_note(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    ppq = song["timebase"]["ppq"]
    beats = getattr(args, "length", None)
    length = None if beats is None else max(1, round(beats * ppq))
    if args.action == "add":
        edit.add_note(song, args.clip, Timeline(song).tick(args.bar), length or ppq, args.pitch, args.velocity)
        return saved(project, song, f"Add a note to {args.clip}")
    grid = 0
    if args.action == "quantize":
        grid, rest = divmod(ppq, GRIDS[args.grid])
        if rest:
            raise DawError("invalid_grid", f"The project's timing is too coarse for {args.grid}.")
    count = edit.change_notes(song, args.clip, args.action, bars=args.bars, pitch=args.pitch,
                              semitones=getattr(args, "semitones", 0), grid=grid,
                              velocity=getattr(args, "velocity", None), length=length)
    verb = {"transpose": "Transpose", "quantize": "Quantize", "delete": "Delete", "set": "Change"}[args.action]
    return saved(project, song, f"{verb} {count} notes in {args.clip}", notes=count)


def cmd_remove(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    kind = edit.remove(song, args.id)
    return saved(project, song, f"Remove {kind} {args.id}")


def cmd_automate(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    points = edit.parse_points(args.points, Timeline(song)) if args.points else []
    edit.automate(song, args.target, args.control, points)
    return saved(project, song, f"{'Automate' if points else 'Clear'} {args.control} on {args.target}")


def cmd_channel(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    node = find(song, args.target)
    node["inserts"] = [*node.get("inserts", []), *production.role_inserts(project, args.target, args.role)]
    return saved(project, song, f"Add the standard {args.role} sound to {args.target}")


def cmd_pump(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    if args.off:
        edit.automate(song, args.target, "gain", [])
        return saved(project, song, f"Stop pumping {args.target}")
    start, end = Timeline(song).span(args.bars) if args.bars else (0, None)
    style = "duck" if args.style == "auto" and args.follow else args.style
    count = production.pump(song, args.target, style=style, depth_db=args.depth, recover_beats=args.recover,
                            follow=args.follow, start=start, end=end, mix=args.mix)
    return saved(project, song, f"Pump {args.target}", movements=count)


def cmd_lfo(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    start, end = Timeline(song).span(args.bars) if args.bars else (0, None)
    count = production.lfo(song, args.target, args.shape, control=args.control, bars=args.every, depth=args.depth,
                           start=start, end=end, seed=args.seed, curve_up=args.curve_up,
                           curve_down=args.curve_down, mix=args.mix)
    return saved(project, song, f"Move {args.control} on {args.target}", movements=count)


def cmd_compose(args: argparse.Namespace) -> Any:
    wishes, ignored = brief.read(args.words or "")
    if args.spec:
        wishes = {**wishes, **read_json(Path(args.spec))}
    for name in ("template", "bpm", "meter", "key", "minutes", "bars", "seed", "shape", "chords", "band", "purpose"):
        if (value := getattr(args, name)) is not None:
            wishes[name] = value
    if args.bars is not None:
        wishes.pop("minutes", None)
    if "exclude" not in wishes.get("sounds", {}) and not args.plan:
        # Recent songs' sounds are left out, so new songs do not all share one palette.
        wishes["sounds"] = {**wishes.get("sounds", {}), "exclude": sorted(brief.recent_sounds())}
    notes = [f"Not used: {w}." for w in ignored]
    if args.plan:
        spec = compose.complete(wishes)
        score, report = assemble.original_score(spec)
        plan = assemble.plan_of(score, {})
        return {"spec": score.spec, "plan": plan, "originality": report}, show_plan(score.spec, plan) + notes + ["Nothing was saved."]
    size = progress.size_of(wishes.get("minutes") or 3)
    with progress.job(Path(args.project).name, [(s, progress.usual(s, size)) for s in progress.SONG[:4]], size):
        project, result = assemble.build(Path(args.project), wishes, balance=not args.no_balance, say=progress.step)
    made = project.song["composition"]
    brief.remember_sounds([s["id"] for part in made["plan"]["sounds"].values() for s in part])
    lines = show_plan(made["spec"], made["plan"])
    lines += [f"  {part}: " + ", ".join(f"{s['name']} ({s['synth']})" for s in found) for part, found in made["plan"]["sounds"].items()]
    lines += notes + [f"Warning: {w}" for w in result["warnings"]] + show_originality(result["originality"])
    ending = [f"Created {project.root}. Hear it: daw bounce \"{project.root}\""]
    if args.export:
        checked = repair.run(project)
        exported = bounce.run(project)
        result |= {"repair": checked, "export": exported}
        ending = [*repair.lines(checked), f"Created {project.root}", f"Your song: {Path(exported['folder']) / 'master.wav'}"]
    return {"project": str(project.root), "revision": project.head["revision"], "spec": made["spec"], "plan": made["plan"],
            "not_used": ignored, **result}, lines + ending


def cmd_soundtrack(args: argparse.Namespace) -> Any:
    cues, ignored = scenes.read(args.words)
    if cues[0]["scene"] == "theme":
        ignored.append(f"No scene was recognized, so this follows the mood. Scenes it knows: {', '.join(sorted(scenes.SCENES))}")
    names, pieces, lines = [c["scene"] for c in cues], scenes.one_world(cues, scenes.seed_of(args.words) if args.seed is None else args.seed, args.minutes), []
    if choices := [c["scene"] for c in cues if "choice" in c]:
        lines.append(f"Those words can be read in two ways, so here are both: {' and '.join(choices)}. Keep the one that fits.")
    folder, made = Path(args.folder), []
    if not args.plan:
        folder.mkdir(parents=True, exist_ok=True)
    for name, wishes in zip(names, pieces):
        wishes = {**wishes, "title": name.capitalize()}
        lines.append(f"{name.capitalize()}:")
        if args.plan:
            score, _ = assemble.original_score(compose.complete(wishes))
            plan, spec = assemble.plan_of(score, {}), score.spec
        else:
            wishes["sounds"] = {**wishes.get("sounds", {}), "exclude": sorted(brief.recent_sounds())}
            size = progress.size_of(wishes.get("minutes") or args.minutes or 3)
            with progress.job(name.capitalize(), [(s, progress.usual(s, size)) for s in progress.SONG[:4]], size):
                project, result = assemble.build(folder / name, wishes, say=progress.step)
            spec, plan = project.song["composition"]["spec"], project.song["composition"]["plan"]
            brief.remember_sounds([s["id"] for part in plan["sounds"].values() for s in part])
            lines += [f"Warning: {w}" for w in result["warnings"]]
        made.append({"scene": name, "spec": spec, "plan": plan, **({} if args.plan else {"project": str(folder / name)})})
        lines += show_plan(spec, plan)
    lines += [f"Not used: {w}." for w in ignored] + (["Nothing was saved."] if args.plan else [f"Hear one: daw bounce \"{folder / names[0]}\""])
    return {"pieces": made, "not_used": ignored}, lines


def show_plan(spec: dict[str, Any], plan: dict[str, Any]) -> list[str]:
    seconds = plan["bars"] * 240 / spec["bpm"] * int(spec["meter"].split("/")[0]) / int(spec["meter"].split("/")[1])
    room = plan.get("restraint", {})
    return [f"{spec.get('title', 'Untitled')}: {spec['template']}, {spec['key']}, {spec['meter']}, {spec['bpm']:g} BPM, "
            f"{plan['bars']} bars, {int(seconds // 60)}:{int(seconds % 60):02}",
            "  " + ", ".join([*([f"Players: {spec['band']}"] if "band" in spec else []), *([f"Shape: {spec['shape']}"] if "shape" in spec else []), f"chords: {spec.get('chords', 'your own')}"]),
        f"  It says: {plan['intent']['says']} To feel: {plan['intent']['feel']}. Made for: {plan['intent']['for']}.",
        *([f"  It holds still from bar {turn['holds_from_bar']}, and breaks in bar {turn['breaks_in_bar']}."] if (turn := plan["intent"].get("turn")) else []),
        *([f"  The tune is heard in {room['bars_with_the_tune']} of {plan['bars']} bars. It was taken out where nothing would miss it."] if room.get("left_out") else [])] + [
        f"  Bar {s['start_bar']}: {s['name']}{' (raised key)' if s.get('raised') else ''}, {' '.join(c[2] for c in s['chords'][:8])}" for s in plan["sections"]]


def show_originality(report: dict[str, Any]) -> list[str]:
    lines = [f"The melody resembles {f['source']}. Listen before you release it." for f in report["findings"]]
    checked = report["checked"]
    return lines or [f"No similar melody among the {checked['public_domain_melodies']} old tunes and "
                     f"{checked['your_songs']} of your songs checked. Other music was not compared."]


def cmd_vary(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    result = assemble.vary(project, args.layer, args.seed)
    return result, [f"Wrote new {args.layer}, seed {result['seed']}. Saved as version {result['revision']}. "
                    "Everything else is unchanged."] + show_originality(result["originality"])


def cmd_originality(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = project.song
    tunes = [originality.melody_of(song["patterns"][k]["notes"]) for k in sorted(
        {c["pattern"] for t in song["tracks"] if t["type"] == "instrument" for c in t["clips"]})]
    report = originality.check(tunes, song["project_id"])
    return report, show_originality(report)


def cmd_presets(args: argparse.Namespace) -> Any:
    if args.action == "scan":
        result = sounds.scan([Path(f) for f in args.folder], say=lambda text: None if args.json else print(text, flush=True))
        return result, [f"Measured {result['measured']} new sounds, {result['failed']} failed.",
                        *(f"  {role}: {count} usable" for role, count in result["roles"].items())]
    if args.action == "audition":
        order = audition.reel(sounds.load(), args.role, Path(args.out), args.count)
        return {"output": str(Path(args.out).absolute()), "sounds": order}, [
            f"Saved {args.out}. The {args.role} sounds in it, in order:",
            *(f"  {int(s['at']) // 60}:{int(s['at']) % 60:02}  {s['name']} ({s['synth']}), ID {s['id']}" for s in order),
            f"Say what you think with: daw presets rate ID 1-5 --role {args.role}"]
    if args.action == "rate":
        rated = sounds.rate(sounds.load(), args.sound, args.score, args.role, args.note or "")
        effect = "New songs will not use it." if args.score <= sounds.REFUSED else "New songs will prefer it." if args.score > 3 else "Noted."
        return {"rated": rated}, [f"{rated[0]['name']} ({', '.join(r['role'] for r in rated)}): {args.score} of 5. {effect}"]
    if args.action == "status":
        found = audition.status(sounds.load())
        return {"roles": found}, [f"{role}: {s['usable']} usable, {s['rated']} rated, {len(s['approved'])} of {s['needed']} approved"
                                  + (f" ({', '.join(s['approved'])})" if s["approved"] else "") for role, s in found.items()]
    words = [w for text in args.mood or [] for w in text.lower().split(",")]
    words = [m for w in words for m in ([w] if w in sounds.WORDS or w in sounds.CHARACTERS else sorted(brief.moods_of([w])) or [w])]
    unknown = [w for w in words if w not in sounds.WORDS and w not in sounds.CHARACTERS]
    found = sounds.rank(sounds.load(), args.role, mood=words, avoid=args.avoid)[:args.top]
    return {"sounds": found, "unknown_words": unknown}, [
        f"{s['score']:.2f}  {s['name']} ({s['synth']}, ID {s['id']}): {', '.join(s['tags'])}" for s in found] + [
        f"No measured meaning for '{w}'." for w in unknown] or ["No sound fits. Try fewer words to avoid."]


def cmd_recorded(args: argparse.Namespace) -> Any:
    if args.action == "list":
        found = [{k: i[k] for k in ("name", "family", "roles", "id")} for i in recorded.instruments()]
        return {"instruments": found}, [f"{i['name']} ({i['family']}): {', '.join(i['roles']) or 'no part of its own'}" for i in found] or [
            "None are installed. See what they are with 'daw recorded plan'."]
    if args.action == "remove":
        gone = recorded.own.remove(args.name)
        sounds.scan([])
        return {"removed": gone}, [f"New songs will not use {', '.join(gone)}. Songs that already do still play."]
    if args.action == "add":
        result = recorded.add(Path(args.library), roles=args.role, license=args.license, name=args.name, family=args.family,
                              tags=[w for t in args.tag or [] for w in t.lower().split(",") if w])
        measured = sounds.scan([])
        lines = [f"Added {result['name']}: {', '.join(i['name'] for i in result['instruments'])}.", f"Measured {measured['measured']} sounds."]
        lines += [f"Left out: {', '.join(f'{k} ({n})' if n > 1 else k for k, n in result['left_out'].items())}."] if result["left_out"] else []
        lines += [f"Could not read {b}" for b in result["unreadable"]]
        lines += [f"Read its terms before you release anything: {', '.join(result['notes'])}"] if result["notes"] else []
        return {**result, "measured": measured}, lines
    dest = Path(args.dest) if args.dest else None
    plan = recorded.plan(dest)
    if args.action == "plan":
        lines = [f"{s['title']} by {s['maker']}, from {s['from']}\n  {s['files']} files, {s['bytes'] / 1e9:.2f} GB, license {s['license']}\n"
                 + (f"  Credit needed: {s['credit']}\n" if s["credit"] else "") +
                 f"  {'; '.join(s['instruments'])}" for s in plan["sources"]]
        return plan, [*lines, f"They would be saved in {plan['folder']}.", "Nothing was downloaded. To download them: daw recorded install"]
    def say(text: str) -> None:
        if not args.json:
            print(text, flush=True)
    result = recorded.install(dest, say=say)
    say("Measuring how they sound.")
    measured = sounds.scan([], say=say)
    lines = [f"The recorded instruments are in {result['folder']}.", f"Measured {measured['measured']} sounds."]
    if not any(c["name"] == sfizz.PLUGIN_NAME for e in Catalog().plugins.values() if e["status"] == "ready" for c in e.get("classes", [])):
        lines.append("sfizz plays them, and it is not ready yet. Install it, approve it with 'daw plugins approve', then use 'daw presets scan'.")
    return {**result, "measured": measured}, lines


def cmd_instruments(args: argparse.Namespace) -> Any:
    if args.action == "list":
        found = [{"name": i["name"], "family": i["family"], "roles": i["roles"], "sounds_like": i["card"]["hear"], "intent": i["intent"],
                  "scenes": i["scenes"], "avoid": i["avoid"], "file": str(i["path"])} for i in vcse.instruments()]
        return {"instruments": found}, [f"{i['name']} ({i['family']}): {i['sounds_like']}" for i in found]
    found = vcse.find(args.name)
    if not vcse.ready():
        raise DawError("plugin_missing", f"Our synth {vcse.PLUGIN_NAME} is not next to the engine, or it failed its check.",
                       "Build it with 'python scripts/dev.py build'.", BLOCKED)
    with tempfile.TemporaryDirectory(prefix="cli-daw-play-") as folder:
        midi = Path(folder) / "phrase.mid"
        seconds = vcse.write_phrase(vcse.role(found), midi)
        result = render_test.render(vcse.PLUGIN_NAME, midi, Path(args.out), patch=found["path"], seconds=seconds)
    return result, [f"Saved {found['name']} as {result['output']}"]


def cmd_lock(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song = copy.deepcopy(project.song)
    locks = [i for i in song.get("locks", []) if i != args.id]
    song["locks"] = locks + ([args.id] if args.command == "lock" else [])
    return saved(project, song, f"{args.command.capitalize()} {args.id}")


def cmd_undo(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    action = project.undo() if args.command == "undo" else project.redo()
    word = "Undid" if args.command == "undo" else "Redid"
    return {**project.head, "action": action}, [f"{word}: {action}. Saved as version {project.head['revision']}."]


def cmd_recover(args: argparse.Namespace) -> Any:
    project = Project(Path(args.project))
    if args.command == "recover" and args.revision is not None:
        revision = project.restore(args.revision)
        return project.head, [f"Restored version {args.revision} as version {revision}."]
    items = project.history()
    if not items:
        raise DawError("project_missing", f"There are no saved versions at {project.root}.", "Check the folder name.")
    lines = [f"{h['revision']}: " + (f"{h['action']} ({h['created']})" if h["usable"] else f"damaged. {h['problem']}")
             + (" (current)" if h["current"] else "") for h in items]
    if args.command == "recover":
        lines.append("Restore one with --revision NUMBER. Nothing is deleted.")
    return {"versions": items}, lines


def cmd_backup(args: argparse.Namespace) -> Any:
    target = Project.open(Path(args.project)).backup(Path(args.out))
    return {"backup": str(target)}, [f"Backed up to {target}. Exports in renders are not included."]


def cmd_arrange(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    song, placed = pulse.arrange(project.song, read_json(Path(args.spec)), project.head["revision"])
    if args.preview:
        lines = [f"Bars {p['bars'][0]} to {p['bars'][1]}: {p['clip']}" for p in placed] + ["Nothing was saved."]
        return {"placed": placed}, lines
    return saved(project, song, f"Arrange {len(placed)} clips", placed=placed)


def cmd_loop(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    if args.action == "list":
        loops = [pulse.loop_frames(project.song, i) for i in project.song.get("loops", [])]
        return {"loops": loops}, [f"{i['id']}: samples {i['start_frame']} to {i['end_frame']}" for i in loops] or ["No loops."]
    song = copy.deepcopy(project.song)
    loop = pulse.define_loop(song, args.name, *Timeline(song).span(args.bars), args.repeat)
    return saved(project, song, f"Define loop {loop['id']}", loop=pulse.loop_frames(song, loop))


def cmd_analyze(args: argparse.Namespace) -> Any:
    """Measure a render, or say what another one has that it does not."""
    project = Project.open(Path(args.project))
    span = None
    if args.range:
        try:
            begin, end = (number(x) for x in args.range.split(":"))
        except ValueError:
            raise DawError("invalid_input", f"'{args.range}' is not a stretch of time.", "Write it in seconds, such as 12.4:13.1.") from None
        span = begin, end
    wanted = args.source or ["master"]
    asked = {"wanted": wanted, "profile": args.profile, "section": args.section or "", "span": span}
    report = evidence.analyze(project, args.render, **asked)
    if not args.against:
        pages = [str(picture.draw(project, report, name)) for name in report["sources"]] if args.picture else []
        return {**report, "pictures": pages}, evidence.lines(report) + [f"Picture: {p}" for p in pages]
    other = evidence.analyze(project, args.against, **asked)
    found = [evidence.compare(other, report, name) for name in report["sources"]]
    return {"comparisons": found, "before": other["folder"], "after": report["folder"]}, [line for f in found for line in evidence.compared(f)]


def cmd_bounce(args: argparse.Namespace) -> Any:
    small = delivery.size(args.max_size) if getattr(args, "max_size", None) else None
    project = Project.open(Path(args.project))
    if args.command == "preview":
        span, label = bounce.span_of(project.song, args.bars, args.loop)
        result = bounce.run(project, span=span, label=f"preview-{label}")
    else:
        with progress.job(project.root.name, [(progress.EXPORT, progress.usual(progress.EXPORT))]):
            result = bounce.run(project, stems=args.stems, mix=args.mix, with_midi=args.midi, sample_format=args.format, fresh=args.fresh)
    master = result["files"][0]
    level = "silent" if master["silent"] else f"peak {master['peak_dbfs']:.1f} dBFS"
    lines = [f"Nothing changed since this export, so it is used again: {result['folder']}" if result["reused"] else f"Saved {result['folder']}", f"{result['seconds']:g} seconds, {result['sample_rate']} Hz, {level}",
             *(f"  {f['file']}" for f in result["files"])]
    if result["tracks_left_out"]:
        lines.append(f"Muted or not soloed: {', '.join(result['tracks_left_out'])}")
    if left := result.get("midi_leaves_out"):
        lines += ["The MIDI file cannot hold:", *(f"  {item}" for item in left)]
    lines += [f"Include this credit when you release it: {c}" for c in result["credits"]]
    lines += [f"Warning: {w}" for w in result["warnings"]]
    if small or getattr(args, "optimize", False):
        folder = Path(result["folder"])
        if (folder / "small").exists():
            raise DawError("output_exists", f"{folder / 'small'} already has smaller copies.", "Delete that folder first, or export with --fresh.")
        master_only = [{"file": master["file"], "sha256": sha256(folder / master["file"]), "loop": project.song["tail"]["policy"] == "loop"}]
        made = delivery.optimize(folder, master_only, "music", small)
        return {**result, "small": made}, lines + delivery.lines(made)
    return result, lines


def cmd_play(args: argparse.Namespace) -> Any:
    target = Path(args.target)
    how = {"times": args.times, "volume": args.volume, "silent": args.check}
    if not args.json:
        print("Playing. Press Ctrl+C to stop." if not args.check else "Checking in silence. Press Ctrl+C to stop.", flush=True)
    if target.is_file():
        if args.bars or args.loop or args.live:
            raise DawError("invalid_input", "Bars, loops and --live are for projects, not for files.")
        done = playback.file(target, **how)
    else:
        project = Project.open(target)
        span = bounce.span_of(project.song, args.bars, args.loop)[0] if args.bars or args.loop else None
        done = playback.song(project, span=span, live=args.live, **how)
    what = {"file": "the file", "export": "the last export, because nothing changed since", "live": "the song while it was made"}[done["source"]]
    lines = [f"Played {done['seconds']:.1f} seconds on {done['device']}: {what}.", *(f"Warning: {w}" for w in done.get("warnings", []))]
    if done["underruns"]:
        lines.append(f"The computer could not keep up {done['underruns']} times, so there were gaps. 'daw bounce' first, and play that.")
    elif done["late_calls"]:
        lines.append(f"Windows was late {done['late_calls']} times, which can sound like a click.")
    elif args.check:
        lines.append("No gaps.")
    return done, lines


def cmd_listen(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    if args.against:
        made = listen.compare(project, Project.open(Path(args.against)), project.root / "renders" / "compare")
        return made, [f"Saved A.wav and B.wav in {made['folder']}, both at {made['matched_lufs']} LUFS.",
                      "Choose the one you prefer first. answer.json then says which is which."]
    report = listen.run(project)
    return report, listen.lines(report)


def cmd_revise(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    if args.check:
        revise.measured(project)
        done = revise.prove(project, args.words)
    else:
        done = revise.run(project, args.words, save=not args.dry_run, hear=args.compare)
    lines = [*done["understood"], *(f"Not understood: {w}." for w in done["not_understood"])]
    lines.append(f"Saved as version {done['revision']}. 'daw undo' goes back." if done["saved"] else "Nothing was saved.")
    if proof := done.get("proof"):
        lines += revise.said(proof)
    if heard := done.get("compare"):
        lines += [f"Before: {heard['before']}", f"After:  {heard['after']}", f"Parts that sound different: {', '.join(heard['parts_that_changed']) or 'none'}"]
    return done, lines


def cmd_repair(args: argparse.Namespace) -> Any:
    done = repair.run(Project.open(Path(args.project)), focus=args.focus, save=not args.dry_run)
    return done, repair.lines(done)


def cmd_freeze(args: argparse.Namespace) -> Any:
    project = Project.open(Path(args.project))
    if args.command == "unfreeze":
        done = bounce.unfreeze(project, args.track)
        return done, [f"'{args.track}' plays its instrument again. Saved as version {done['revision']}."]
    done = bounce.freeze(project, args.track)
    return done, [f"Recorded {done['seconds']:g} s of '{args.track}' ({done['megabytes']:g} MB). Saved as version {done['revision']}.",
                  "Its notes and sound are kept. When they change, the instrument plays again.",
                  *(["Recorded instruments can choose other takes of a note than before."] if done["recorded"] else [])]


def cmd_measure(args: argparse.Namespace) -> Any:
    audio = measure.load(Path(args.file))
    report = measure.report(audio.samples.astype("float64"), audio.rate, audio.channels)
    return report, measure.words(report)


def cmd_cut(args: argparse.Namespace) -> Any:
    done = measure.cut(Path(args.file), Path(args.out), bars=args.bars, bpm=args.bpm, beats=args.beats, start=args.start)
    return done, [f"Saved {done['file']}: {args.bars:g} bars at {done['bpm']:g} BPM, {done['frames']} samples, from {done['start_seconds']:g} s.",
                  "It repeats without a gap. The recording was not changed."]


def cmd_reused(args: argparse.Namespace) -> Any:
    done = reuse.check(Path(args.file), Path(args.folder))
    lines = [f"{f['name']} is heard at {f['at_seconds']:g} s ({f['agreeing']} matching points)." for f in done["found"]]
    lines = lines or [f"None of the {done['compared']} recordings was found."]
    if done["too_short_to_tell"]:
        lines.append(f"Too short or too plain to tell: {len(done['too_short_to_tell'])}.")
    return done, [*lines, "Copies at another speed or pitch are not found."]


def cmd_provenance(args: argparse.Namespace) -> Any:
    items = bounce.provenance(Project.open(Path(args.project)).song)
    lines = [f"{i['kind']} {i['id']}: {i['category']}" + "".join(f", {i[k]}" for k in ("source", "license") if i.get(k))
             for i in items]
    return {"sources": items}, (lines or ["The song has no material yet."]) + [
        "This lists what was recorded. It is not legal advice."]


def add_commands(commands: Any, common: argparse.ArgumentParser) -> None:
    """Every project command prints lines for people, or its result with --json."""
    base = argparse.ArgumentParser(add_help=False, parents=[common])
    base.add_argument("project", help="project folder")
    rights = argparse.ArgumentParser(add_help=False)
    rights.add_argument("--origin", choices=sorted(PLAYABLE), help="where the material comes from")
    rights.add_argument("--license", help="the license or permission you have")
    plugin = argparse.ArgumentParser(add_help=False, parents=[rights])
    plugin.add_argument("--patch", help="a sound file: .fxp for Surge XT, .h2p for u-he synths")
    plugin.add_argument("--state", help="saved plugin settings (.vstpreset)")
    plugin.add_argument("--param", action="append", metavar="ID=VALUE")
    mixer = argparse.ArgumentParser(add_help=False)
    mixer.add_argument("--gain", type=number, metavar="DB")
    mixer.add_argument("--trim", type=number, metavar="DB", help="level before the effects")
    mixer.add_argument("--pan", type=number, help="-1 is left, 1 is right")
    mixer.add_argument("--mute", action=argparse.BooleanOptionalAction)
    mixer.add_argument("--name")

    def add(name: str, run: Any, help: str, *parents: Any, group: Any = commands) -> argparse.ArgumentParser:
        parser = group.add_parser(name, parents=[base, *parents], help=help)
        parser.set_defaults(project_run=run)
        return parser

    def group(name: str, help: str) -> Any:
        return commands.add_parser(name, help=help).add_subparsers(dest="action", required=True)

    p = add("init", cmd_init, "create a project")
    p.add_argument("--from", dest="source", metavar="FILE", help="start from a song written as JSON")
    p.add_argument("--name")
    p.add_argument("--bpm", type=number, default=120)
    p.add_argument("--meter", default="4/4")
    p.add_argument("--bars", type=int, default=16)
    p.add_argument("--rate", type=int, default=48000, choices=[44100, 48000, 88200, 96000])
    p.add_argument("--key")
    add("inspect", cmd_inspect, "show what is in a project")
    add("validate", cmd_validate, "check a project and its files without loading plugins")
    add("apply", cmd_apply, "save an edited song file as a new version").add_argument("song")
    p = add("set", cmd_set, "change tempo, length, key or tail")
    p.add_argument("--bpm", type=number)
    p.add_argument("--bars", type=int)
    p.add_argument("--key")
    p.add_argument("--tail", type=number, metavar="SECONDS", help="extra time after the last bar; 0 ends exactly")
    p.add_argument("--loop", action="store_true", help="export so that the end leads into the start without a gap")

    tracks = group("track", "add or change tracks")
    p = add("add", cmd_track, "add a track", plugin, group=tracks)
    p.add_argument("id")
    p.add_argument("--plugin", help="instrument name or class ID")
    p.add_argument("--recorded", metavar="NAME", help="a recorded instrument from 'daw recorded list'")
    p.add_argument("--audio", action="store_true", help="a track for recordings")
    p.add_argument("--name")
    p.add_argument("--output", default=MASTER)
    p = add("set", cmd_track, "change a track's level, pan, routing or sound", plugin, mixer, group=tracks)
    p.add_argument("id")
    p.add_argument("--plugin")
    p.add_argument("--recorded", metavar="NAME")
    p.add_argument("--solo", action=argparse.BooleanOptionalAction)
    p.add_argument("--output")
    buses = group("bus", "add or change buses and returns")
    p = add("add", cmd_bus, "add a bus", group=buses)
    p.add_argument("id")
    p.add_argument("--name")
    p.add_argument("--output")
    p = add("set", cmd_bus, "change a bus", mixer, group=buses)
    p.add_argument("id")
    p.add_argument("--output")
    p = add("effect", cmd_effect, "add an effect to a track or bus", plugin)
    p.add_argument("target")
    which = p.add_mutually_exclusive_group(required=True)
    which.add_argument("--plugin")
    which.add_argument("--airwindows", metavar="EFFECT[:SETTING=VALUE,...]", help="an Airwindows effect by name")
    p.add_argument("--id")
    p = add("send", cmd_send, "send part of a track to a bus")
    p.add_argument("source")
    p.add_argument("bus")
    p.add_argument("--level", type=number, default=-12, metavar="DB")
    p.add_argument("--pre", action="store_true", help="take the signal before the fader")
    p.add_argument("--off", action="store_true", help="remove the send")

    p = add("clip", cmd_clip, "add a MIDI or WAV file to a track", rights)
    p.add_argument("track")
    p.add_argument("file")
    p.add_argument("--bar", type=number, default=1)
    notes = group("note", "edit notes in a clip")
    for name, help in (("transpose", "move notes up or down"), ("quantize", "move notes onto the beat"),
                       ("delete", "delete notes"), ("set", "change velocity or length")):
        p = add(name, cmd_note, help, group=notes)
        p.add_argument("clip")
        p.add_argument("--bars", help="only these bars of the song, like 9:12")
        p.add_argument("--pitch", type=int, help="only this pitch")
        if name == "transpose":
            p.add_argument("--semitones", type=int, required=True)
        if name == "quantize":
            p.add_argument("--grid", choices=list(GRIDS), default="1/16")
        if name == "set":
            p.add_argument("--velocity", type=int)
            p.add_argument("--length", type=number, metavar="BEATS")
    p = add("add", cmd_note, "add a note", group=notes)
    p.add_argument("clip")
    p.add_argument("--bar", type=number, required=True, help="position, like 2.5 for halfway through bar 2")
    p.add_argument("--pitch", type=int, required=True)
    p.add_argument("--velocity", type=int, default=90)
    p.add_argument("--length", type=number, default=1, metavar="BEATS")
    add("remove", cmd_remove, "remove a track, bus, clip, effect or loop").add_argument("id")
    p = add("automate", cmd_automate, "change a control over time")
    p.add_argument("target")
    p.add_argument("control", help="gain (dB added), pan, or a parameter ID")
    p.add_argument("--points", help="BAR=VALUE,... such as 1=-20,5=0; leave out to clear")

    p = add("channel", cmd_channel, "add the standard drive, EQ and width for a role")
    p.add_argument("target")
    p.add_argument("--role", required=True, choices=list(production.ROLES))
    p = add("pump", cmd_pump, "add gentle pumping that suits the tempo")
    p.add_argument("target")
    p.add_argument("--follow", metavar="TRACK", help="dip on this track's notes, such as the kick")
    p.add_argument("--style", choices=("auto", "swell", "duck"), default="auto",
                   help="swell rises across each bar; duck dips on the beat")
    p.add_argument("--depth", type=number, metavar="DB")
    p.add_argument("--recover", type=number, default=0.75, metavar="BEATS")
    p.add_argument("--bars", help="such as 9:16")
    p.add_argument("--mix", type=number, default=1, help="0 to 1: how much of the pumping to blend in")
    p.add_argument("--off", action="store_true")
    p = add("lfo", cmd_lfo, "move volume or panning in a repeating shape")
    p.add_argument("target")
    p.add_argument("--shape", required=True, choices=list(production.SHAPES))
    p.add_argument("--control", choices=("gain", "pan"), default="gain")
    p.add_argument("--every", type=number, default=1, metavar="BARS", help="length of one cycle")
    p.add_argument("--depth", type=number, help="dB for gain, 0 to 1 for pan")
    p.add_argument("--bars", help="such as 9:16")
    p.add_argument("--curve-up", type=number, default=0, help="bend the rise: -1 early, 0 straight, 1 late")
    p.add_argument("--curve-down", type=number, default=0, help="bend the fall: -1 early, 0 straight, 1 late")
    p.add_argument("--mix", type=number, default=1, help="0 to 1: how much of the movement to blend in")
    p.add_argument("--seed", type=int, default=1, help="for the random shape")
    p = commands.add_parser("soundtrack", parents=[common], help="write the pieces for a game or film from one sentence")
    p.set_defaults(project_run=cmd_soundtrack)
    p.add_argument("folder", help="a folder for the pieces, one project each")
    p.add_argument("words", help='such as "a space battle, with noir spy themes while talking to pilots"')
    p.add_argument("--minutes", type=number, default=2)
    p.add_argument("--seed", type=int, help="another number gives another version")
    p.add_argument("--plan", action="store_true", help="show the plan without creating projects")
    p = add("compose", cmd_compose, "write an original song")
    p.add_argument("words", nargs="?", help='such as "slow, melancholic trip-hop, 3 minutes"')
    p.add_argument("--spec", help="a CompositionSpec in a JSON file")
    p.add_argument("--template", choices=sorted(t.stem for t in compose.TEMPLATES.glob("*.json")))
    p.add_argument("--bpm", type=number)
    p.add_argument("--meter")
    p.add_argument("--key", help='such as "D minor"')
    p.add_argument("--minutes", type=number)
    p.add_argument("--bars", type=int)
    p.add_argument("--seed", type=int)
    p.add_argument("--shape", choices=list(compose.SHAPES), help="how the song is laid out")
    p.add_argument("--chords", choices=compose.CHORD_STYLES, help="how the chords behave")
    p.add_argument("--band", choices=[*players.BANDS, players.LAYERED], help="who plays the song")
    p.add_argument("--purpose", choices=intent.PURPOSES, help="what the music is for")
    p.add_argument("--export", action="store_true", help="also check the mix, repair it if needed, and save the finished audio")
    p.add_argument("--no-balance", action="store_true", help="skip the test render that sets the levels")
    p.add_argument("--plan", action="store_true", help="show the plan without creating a project")
    p = add("vary", cmd_vary, "write one layer of a composed song again")
    p.add_argument("layer", choices=list(compose.PARTS_OF))
    p.add_argument("--seed", type=int)
    add("originality", cmd_originality, "compare the melodies with known ones")
    library = group("presets", "measure and search your installed sounds")
    p = library.add_parser("scan", parents=[common], help="play and measure every sound in some folders")
    p.add_argument("folder", nargs="*", help="recorded instruments are always included")
    p.set_defaults(project_run=cmd_presets)
    p = library.add_parser("search", parents=[common], help="find sounds by role and mood")
    p.add_argument("--role", required=True, choices=list(sounds.ROLES))
    p.add_argument("--mood", action="append", metavar="WORDS", help="such as melancholic,warm")
    p.add_argument("--avoid", action="append", metavar="WORD", help="leave out sounds with this tag")
    p.add_argument("--top", type=int, default=10)
    p.set_defaults(project_run=cmd_presets)
    p = library.add_parser("audition", parents=[common], help="save a listening clip of sounds nobody has rated yet")
    p.add_argument("--role", required=True, choices=list(sounds.ROLES))
    p.add_argument("--out", required=True, metavar="FILE.wav")
    p.add_argument("--count", type=int, choices=range(1, 9), default=5)
    p.set_defaults(project_run=cmd_presets)
    p = library.add_parser("rate", parents=[common], help="say how good a sound is, from 1 to 5")
    p.add_argument("sound", help="its name or ID")
    p.add_argument("score", type=int, help="1 fails, 3 is usable, 5 carries a song")
    p.add_argument("--role", choices=list(sounds.ROLES), help="only when it plays this part")
    p.add_argument("--note", help="what you heard")
    p.set_defaults(project_run=cmd_presets)
    p = library.add_parser("status", parents=[common], help="show which parts have approved sounds")
    p.set_defaults(project_run=cmd_presets)
    own = group("instruments", "instruments of our own synth")
    p = own.add_parser("list", parents=[common], help="show them")
    p.set_defaults(project_run=cmd_instruments)
    p = own.add_parser("play", parents=[common], help="save a short phrase that shows what one can do")
    p.add_argument("name")
    p.add_argument("--out", required=True, metavar="FILE.wav")
    p.set_defaults(project_run=cmd_instruments)
    real = group("recorded", "recordings of real instruments")
    for name, help in (("plan", "show what would be downloaded, and its license"), ("install", "download and measure them"),
                       ("list", "show the installed ones")):
        p = real.add_parser(name, parents=[common], help=help)
        p.set_defaults(project_run=cmd_recorded, dest=None)
        if name != "list":
            p.add_argument("--dest", metavar="FOLDER", help="where to keep them")
    p = real.add_parser("add", parents=[common], help="add a library you downloaded: Decent Sampler or SFZ")
    p.add_argument("library", help="a folder, .zip or .dslibrary file")
    p.add_argument("--role", action="append", required=True, choices=list(sounds.ROLES), help="what it may play in a song")
    p.add_argument("--license", required=True, metavar="TEXT", help="what its maker allows, kept with every song that uses it")
    p.add_argument("--name")
    p.add_argument("--family", default="Sounds", help="such as Bells or Pianos")
    p.add_argument("--tag", action="append", metavar="WORDS", help="such as dark,soft")
    p.set_defaults(project_run=cmd_recorded)
    p = real.add_parser("remove", parents=[common], help="keep a library you added out of new songs")
    p.add_argument("name")
    p.set_defaults(project_run=cmd_recorded)
    p = add("arrange", cmd_arrange, "lay patterns out as sections")
    p.add_argument("--spec", required=True)
    p.add_argument("--preview", action="store_true", help="show the result without saving")
    loops = group("loop", "define loops")
    p = add("define", cmd_loop, "define a loop", group=loops)
    p.add_argument("name")
    p.add_argument("--bars", required=True)
    p.add_argument("--repeat", type=int, default=1)
    add("list", cmd_loop, "show loops and their exact samples", group=loops)

    add("lock", cmd_lock, "protect a track, clip or pattern from changes").add_argument("id")
    add("unlock", cmd_lock, "allow changes again").add_argument("id")
    add("undo", cmd_undo, "undo the last change")
    add("redo", cmd_undo, "redo what was undone")
    add("history", cmd_recover, "show saved versions")
    p = add("recover", cmd_recover, "bring back a saved version")
    p.add_argument("--revision", type=int)
    add("backup", cmd_backup, "copy a project to a new folder").add_argument("--out", required=True)
    add("provenance", cmd_provenance, "show where the material came from")
    p = add("preview", cmd_bounce, "render only some bars")
    which = p.add_mutually_exclusive_group(required=True)
    which.add_argument("--bars", help="such as 9:16")
    which.add_argument("--loop")
    p = commands.add_parser("play", parents=[common], help="hear a song, or a WAV or FLAC file")
    p.set_defaults(project_run=cmd_play)
    p.add_argument("target", metavar="PROJECT_OR_FILE")
    which = p.add_mutually_exclusive_group()
    which.add_argument("--bars", help="such as 9:16")
    which.add_argument("--loop")
    p.add_argument("--live", action="store_true", help="play the instruments now, even if an export of this version exists")
    p.add_argument("--times", type=int, default=1, help="repeat a file or an export without a gap")
    p.add_argument("--volume", type=float, default=0.0, metavar="DB", help="0 or lower")
    p.add_argument("--check", action="store_true", help="play in silence, and report whether the computer keeps up")
    p = add("listen", cmd_listen, "measure the exported song against its plan")
    p.add_argument("--against", metavar="PROJECT", help="save this song and another as blind clips at the same loudness")
    p = add("revise", cmd_revise, "change a song with plain words")
    p.add_argument("words", help='such as "softer drums, brighter melody"')
    how = p.add_mutually_exclusive_group()
    how.add_argument("--dry-run", action="store_true", help="show what would change, and save nothing")
    how.add_argument("--compare", action="store_true", help="also save the same bars before and after")
    how.add_argument("--check", action="store_true", help="export the song, measure whether the change is really there, and correct it if not")
    p = add("repair", cmd_repair, "find clipping and a covered melody, and fix them with small fader moves")
    p.add_argument("--focus", metavar="PART", help="the part that must be heard; the melody if none is named")
    p.add_argument("--dry-run", action="store_true", help="show what would change, and save nothing")
    for name, text in (("freeze", "record an instrument track, so that exports take less time"), ("unfreeze", "play the instrument again")):
        p = add(name, cmd_freeze, text)
        p.set_defaults(command=name)
        p.add_argument("track")
    p = commands.add_parser("measure", parents=[common], help="loudness, peaks, tone, width and tempo of a WAV or FLAC file")
    p.set_defaults(project_run=cmd_measure)
    p.add_argument("file")
    p = commands.add_parser("cut", parents=[common], help="cut an exact loop from a recording")
    p.set_defaults(project_run=cmd_cut)
    p.add_argument("file")
    p.add_argument("out")
    p.add_argument("--bars", type=number, default=4)
    p.add_argument("--beats", type=int, default=4, help="beats in one bar")
    p.add_argument("--bpm", type=number, help="found by itself when the pulse is clear")
    p.add_argument("--start", type=number, metavar="SECONDS")
    p = commands.add_parser("reused", parents=[common], help="look for known recordings inside a finished file")
    p.set_defaults(project_run=cmd_reused)
    p.add_argument("file")
    p.add_argument("--in", dest="folder", required=True, help="folder with the recordings to look for")
    p = add("analyze", cmd_analyze, "measure a finished render: levels, loudness, tone and stereo, section by section")
    p.add_argument("--render", default="latest", help="the name of its folder; the newest if left out")
    p.add_argument("--source", action="append", metavar="NAME", help="master, mix, the ID of a stem, or all; can be given again")
    where = p.add_mutually_exclusive_group()
    where.add_argument("--section", help="only this section")
    where.add_argument("--range", metavar="FROM:TO", help="only these seconds, such as 12.4:13.1")
    p.add_argument("--profile", choices=list(evidence.PROFILES), default="standard", help="quick is about three times faster")
    how = p.add_mutually_exclusive_group()
    how.add_argument("--picture", action="store_true", help="also save a page that shows loudness and frequencies over time")
    how.add_argument("--against", metavar="RENDER", help="an earlier render: say what changed since then")
    p = add("bounce", cmd_bounce, "export the finished song")
    p.add_argument("--stems", action="store_true", help="also one file per track and return, plus the mix")
    p.add_argument("--mix", action="store_true", help="also the mix before the master bus")
    p.add_argument("--midi", action="store_true")
    p.add_argument("--fresh", action="store_true", help="render again even when nothing changed")
    p.add_argument("--format", default="pcm24", choices=["pcm24", "float32"], help="format of the master")
    p.add_argument("--optimize", action="store_true", help="also a much smaller OGG copy, made by Pressor")
    p.add_argument("--max-size", help="the size that copy should stay under, such as 4MB")


def run(args: argparse.Namespace, say: Any) -> tuple[Any, int]:
    result, lines = args.project_run(args)
    if not args.json:
        say(*lines)
    return result, 0
