"""The same actions as in mcp.py, for a person or an AI app that works in a terminal."""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

from . import connect, exports, fix, game, jobs, library, mcp, music_setup, power, problems, progress, revise, settings, small_files, studio, taste
from .errors import DawError


def _files(result: dict[str, Any]) -> list[str]:
    lines = [f"  {name}: {len(found)} file{'s' if len(found) != 1 else ''}{', loops' if found[0]['loops'] else ''}" for name, found in result["sounds"].items()]
    clear = result["rights"]["clear_for_commercial_games"]
    lines += [f"  Your taste: {', '.join(result['your_taste'])}"] if result.get("your_taste") else []
    lines += [f"  Learned from your changes. {n}" for n in result.get("learned", [])]
    lines += [f"  {name} is newly designed: {parts}. Nobody has judged it yet, so please listen." for name, parts in result.get("newly_designed", {}).items()]
    lines += _checked(result)
    return [f"{result['project']}:", *lines, *(f"  {n}" for n in [*result.get("notes", []), *result.get("export_notes", [])]),
            *([f"Also as {', '.join(sorted({f.split('/')[0] for f in result['other_types']}))}, in folders beside the WAV files."] if result.get("other_types") else []),
            f"Rights: {'free to use in commercial games, no credit needed' if clear else 'NOT CLEAR, read the sheet'}. See RIGHTS.txt.", f"Saved in {result['folder']}"]


def _checked(result: dict[str, Any]) -> list[str]:
    found = result.get("checked", {"fixed": [], "left": []})
    return [*(f"  Checked and put right: {n}" for n in found["fixed"]), *(f"  Checked, please listen: {n}" for n in found["left"])]


def cmd_song(args: argparse.Namespace) -> Any:
    jobs.tidy()
    result = studio.make_song(args.text, args.project or "", args.minutes, settings.read(args.set, settings.SONG), args.export)
    missed = [f"Not understood, and left out: {', '.join(result['not_understood'])}."] if result["not_understood"] else []
    return result, [*(line for s in result["songs"] for line in _song(s)), *result.get("notes", []), *missed]


def _song(s: dict[str, Any]) -> list[str]:
    return [f"{s['project']}: {progress.clock(s['seconds'])} long. Files: {', '.join(s['files'])}", *(f"  {n}" for n in s["export_notes"]), *(f"  Warning: {w}" for w in s["warnings"]), *_checked(s),
            *([f"Your taste: {', '.join(s['your_taste'])}"] if s.get("your_taste") else []), *(f"Learned from your changes. {n}" for n in s.get("learned", [])),
            f"Rights: {'free to use in commercial games, no credit needed' if s['rights']['clear_for_commercial_games'] else 'NOT FULLY CLEAR, read the sheet'}. See RIGHTS.txt.", f"Saved in {s['folder']}"]


def cmd_music(args: argparse.Namespace) -> Any:
    found = music_setup.plan()
    if not args.accept_licenses:
        if args.json or not sys.stdin.isatty():
            raise DawError("needs_consent", "Adding music needs a person who agrees to the download.", "Run 'daw music' in a terminal, or use the Start menu.", 4)
        print("To make songs, CLI DAW needs these free instruments. They are downloaded from their makers:\n")
        for i in found["plugins"]["items"]:
            print(f"  {i['name']} {i['version']} by {i['publisher']}: {i['license']}. {i['license_summary']}\n    {i['license_url']}")
        for s in found["recorded"]["sources"]:
            print(f"  {s['title']} by {s['maker']}: {s['license']}, {s['bytes'] / 1e6:.0f} MB")
        print(f"\nDownload: {found['download_bytes'] / 1e9:.1f} GB. You can stop at any time and continue later.")
        if input("Accept these licenses and download? [y/N] ").strip().lower() not in ("y", "yes"):
            raise DawError("license_not_accepted", "Nothing was downloaded.", "Run it again when you are ready.", 4)
    done = music_setup.install(say=lambda text: None if args.json else print(text, flush=True))
    return done, [f"Ready, with {done['sounds']} instruments and sounds. Try: daw song \"tense battle music in a snowy fortress\""]


def cmd_small_files(args: argparse.Namespace) -> Any:
    item = small_files.plan()
    if not item["installed"] and not args.accept_license:
        if args.json or not sys.stdin.isatty():
            raise DawError("needs_consent", "Adding FFmpeg needs a person who agrees to the download.", "Run 'daw small-files' in a terminal, or use 'Add more sounds' in the Start menu.", 4)
        print(f"Small OGG files for games need {item['name']} {item['version']}, by {item['publisher']}.\n  {item['license']}. {item['license_summary']}\n  {item['license_url']}\n"
              f"\nDownload: {item['download_bytes'] / 1e6:.0f} MB from {item['download']}")
        if input("Accept this license and download? [y/N] ").strip().lower() not in ("y", "yes"):
            raise DawError("license_not_accepted", "Nothing was downloaded.", "Run it again when you are ready.", 4)
    return {"folder": small_files.install()}, ["Ready. Try: daw export PROJECT ogg"]


def cmd_make(args: argparse.Namespace) -> Any:
    jobs.tidy()
    result = studio.make_effects(args.text, args.project or "", args.count, args.seconds, settings.read(args.set, settings.effect_schema()), args.export)
    missed = [f"Not understood, and left out: {', '.join(result['not_understood'])}."] if result["not_understood"] else []
    return result, missed + _files(result)


def cmd_design(args: argparse.Namespace) -> Any:
    from .fx import invent
    if args.list:
        facts = studio.help_effects()["design_sound"]
        return facts, ["What a part does:", *(f"  {k:<9}{v}" for k, v in facts["does"].items()), f"Materials: {', '.join(facts['of'])}", f"Sizes: {', '.join(facts['size'])}"]
    jobs.tidy()
    result = studio.design_effect(args.name, [invent.from_line(p) for p in args.part], args.how, args.project or "", args.count, args.loop, args.seconds, args.export)
    missed = [f"Not understood, and left out: {', '.join(result['not_understood'])}."] if result["not_understood"] else []
    return result, missed + _files(result)


def cmd_remake(args: argparse.Namespace) -> Any:
    jobs.tidy()
    if args.text is None:
        result = studio.undo(args.project)
    elif args.sound is None:
        result = studio.change_song(args.project, args.text, args.export)
    else:
        result = studio.change_effects(args.project, args.sound, args.text, args.count, args.export)
    return result, _files(result) if "sounds" in result else [*result.get("understood", []), *(f"Not understood: {w}." for w in result.get("not_understood", [])), *(revise.said(result["measured"]) if "measured" in result else []), *_song(result)]


def cmd_samples(args: argparse.Namespace) -> Any:
    found = studio.my_samples()
    made = [f"  {n} from \"{shelf}\"" for shelf, n in found["shelves"].items() if n]
    return found, [f"Your own sounds go into {found['folder']}", *(["", f"{found['sound_count']} sounds are ready:", *made, *(f"    {s['name']}, {s['seconds']:g} s" for s in found["sounds"][:30])] if made else ["", "Nothing is in there yet. READ ME FIRST.txt in that folder says how it works."]),
                   *([f"    ... {found['sound_count'] - 30} more"] if found["sound_count"] > 30 else []),
                   *([f"Instruments for songs: {', '.join(found['instruments'])}"] if found["instruments"] else []),
                   *([f"Waiting until songs are installed, see 'daw music': {', '.join(found['instruments_waiting'])}"] if found["instruments_waiting"] else []),
                   *(["", "Left out:", *(f"  {f['file']}: {f['reason']}" for f in found["left_out"][:30])] if found["left_out"] else []), "", *found["notice"].splitlines()]


def cmd_library(args: argparse.Namespace) -> Any:
    if args.project:
        result = studio.show(args.project)
        if "sounds" not in result:
            return result, [f"{result['project']}, {result['versions']} versions, {result['bpm']:g} BPM", f"  Parts: {', '.join(result['parts'])}", f"Newest: {result['folder']}"]
        return result, [f"{result['project']}, {result['versions']} versions", *(f"  {n} ({s['count']}): {s['asked_for']}" for n, s in result["sounds"].items()), f"Newest: {result['folder']}"]
    result = studio.projects()
    return result, [f"Everything is in {result['folder']}", *(f"  {p['kind']}: {p['name']}, {p['versions']} versions" for p in result["projects"])]


def cmd_game(args: argparse.Namespace) -> Any:
    if not args.go_on:
        found = game.plan(args.text, args.name or "", args.leave_out)
    else:
        found = game.show(args.text)
    shown = [f"{found['game']}: {len(found['pieces'])} pieces", *(f"  [{'x' if p['done'] else ' '}] {p['id']:<24} {p['request']}" for p in found["pieces"])]
    if (args.files or args.names) and not args.make and not args.go_on:
        found = game.choose(found["game"], args.files, args.names)
    if not args.make and not args.go_on:
        return found, [*shown, f"Making them takes about {found['minutes_left']} minute{'s' if found['minutes_left'] != 1 else ''}. Start with: daw game \"{found['game']}\" --go-on"]
    if not args.json:
        print("\n".join(shown), flush=True)
    done = game.make(found["game"], args.most, args.files, args.names)
    return done, [f"  Not made: {f['piece']}. {f['reason']}" for f in done["failed"]] + \
        ([f"Saved in {done['folder']}", f"{done['songs']} songs and {done['sounds']} sounds, {done['megabytes']:g} MB.", *done["notes"]] if "folder" in done else []) + \
        ([f"{done['left']} pieces are still missing. Go on with: daw game \"{done['game']}\" --go-on"] if done["left"] else [])


def cmd_export(args: argparse.Namespace) -> Any:
    if args.usual:
        exports.remember(kinds := exports.read(args.usual))
        return {"usual": kinds}, [f"From now on, new songs and sounds are saved as: {', '.join(kinds)}."]
    if args.project and args.types:
        result = studio.export(args.project, args.types)
        return result, [*(f"  {f}" for f in result["files"]), *(f"  {n}" for n in result["notes"]), f"Saved in {result['folder']}" if result["files"] else "Everything you asked for was there already."]
    now = exports.usual()
    return {"types": exports.KINDS, "usual": now}, [*(f"{'* ' if k in now else '  '}{k:<6} {about}" for k, about in exports.KINDS.items()), "", "* is what you get when you say nothing.",
        "For one song:     daw song \"a tavern dance\" --export mp3,midi", "For what you have: daw export \"A Tavern Dance\" mp3", "For all new ones:  daw export --usual wav,mp3"]


def cmd_progress(args: argparse.Namespace) -> Any:
    found = progress.running()
    while args.watch and found and not args.json:
        for f in found:
            print(f"{f['making']}: {progress.bar(f)}", flush=True)
        time.sleep(args.every)
        found = progress.running()
    return {"running": found}, [f"{f['making']}: {progress.bar(f)}" for f in found] or ["Nothing is being made right now."]


def cmd_power(args: argparse.Namespace) -> Any:
    if args.choice:
        power.choose(args.choice)
        power.apply()
    now = power.mode()
    return {"mode": now, "processors": power.cores()}, [f"{'* ' if m == now else '  '}{m:<6} {about}" for m, about in power.MODES.items()] + ["Change it with: daw power light, or daw power full"]


def cmd_taste(args: argparse.Namespace) -> Any:
    if args.forget or args.back_to_default:
        done = taste.forget(everything=True) if args.back_to_default else taste.forget(number=int(args.forget)) if args.forget.isdigit() else taste.forget(part=args.forget)
        return done, [*(f"Forgotten: {f}" for f in done["forgotten"]), f"Your taste as it was is still in {done['old_file']}"]
    if args.text or args.set:
        done = taste.remember(args.text or "", "effects" if args.effects else "songs", args.only_for or "", settings.read(args.set, settings.SONG))
        return done, [f"From now on: {done['remembered']}", *(f"Instead of: {r}" for r in done["replaced"])]
    found = taste.show()
    return found, [*(f"{r['number']:>3}  {r['kind']:<8} {r['rule']}   ({r['how']})" for r in found["rules"]), found["note"],
                   *(["Try: daw taste \"softer drums\", or daw taste \"less reverb\" --for metal"] if not found["rules"] else []), f"File: {found['file']}"]


def cmd_settings(args: argparse.Namespace) -> Any:
    result = studio.all_settings()
    return result, ["For songs, such as: daw song --set mood=sad --set speed=slow --set tone=dark", *settings.shown(result["songs"]), "",
                    "For sound effects, such as: daw make --set kind=footsteps --set material=gravel --set weight=heavy", *settings.shown(result["sound_effects"]),
                    "", "A sentence can be added to both. With --json, this list is a JSON schema."]


def cmd_words(args: argparse.Namespace) -> Any:
    result = studio.help_effects()
    return result, [f"{k}: {', '.join(v) if isinstance(v, list) else json.dumps(v)}" for k, v in result.items()]


def cmd_repair(args: argparse.Namespace) -> Any:
    done = fix.run(say=lambda text: None if args.json else print(text, flush=True))
    return done, [*(f"  Repaired: {m}." for m in done["mended"]), *(f"  Needs you: {n}" for n in done["needs_you"]),
                  "Everything is in order." if done["ok"] and not done["mended"] else "Done."]


def cmd_trust(args: argparse.Namespace) -> Any:
    kind = library.kind_of(args.project)
    project = jobs.OPEN[kind].open(library.find(kind, args.project) / library.WORKING if not Path(args.project).is_dir() else Path(args.project))
    project.trust()
    return {"project": str(project.root)}, ["This project now counts as made on this computer."]


def cmd_report(args: argparse.Namespace) -> Any:
    path = problems.report()
    return {"file": str(path)}, [f"Saved {path}", "It was sent to nobody. Read it, then share it with whoever helps you."]


def cmd_connect(args: argparse.Namespace) -> Any:
    if args.app:
        done = [(connect.remove if args.remove else connect.add)(a) for a in args.app]
        return {"apps": done}, [f"{d['app']}: {('removed' if args.remove else 'connected') if d['changed'] else 'nothing to change'}. Close the app completely and open it again." for d in done]
    known = {k: a["name"] for k, a in connect.apps().items()}
    shown = {"mcpServers": {connect.ENTRY: connect.entry()}}
    return {"found": known, "entry": shown}, ["Apps found: " + (", ".join(f"{n} (daw connect {k})" for k, n in known.items()) or "none"),
                                            "Any other app that speaks MCP can use this entry in its settings:", *json.dumps(shown, indent=2).splitlines()]


def cmd_mcp(args: argparse.Namespace) -> tuple[Any, int]:
    mcp.serve()
    raise SystemExit(0)


def add_commands(commands: Any, common: argparse.ArgumentParser) -> None:
    def add(name: str, run: Any, help: str) -> argparse.ArgumentParser:
        p = commands.add_parser(name, parents=[common], help=help)
        p.set_defaults(project_run=run)
        return p
    p = add("make", cmd_make, "make sound effects from a sentence, in your CLI DAW folder")
    p.add_argument("text", nargs="?", default="", help="such as \"sword clashes and bow shots in a cave\"")
    p.add_argument("--set", action="append", default=[], metavar="NAME=CHOICE", help="a choice instead of words; see 'daw settings'")
    p.add_argument("--project", help="its name; an existing project gets the sounds added")
    p.add_argument("--count", type=int, help="how many different ones of each")
    p.add_argument("--seconds", type=float)
    p.add_argument("--export", metavar="TYPES", help="file types besides WAV, such as mp3 or mp3,midi; see 'daw export'")
    p = add("design", cmd_design, "build a new sound from parts, when there is no recipe for it")
    p.add_argument("name", nargs="?", default="", help="such as \"stone golem waking\"")
    p.add_argument("--part", action="append", default=[], metavar="PART", help="such as \"huge stone rumble at 0 for 2\"; up to six")
    p.add_argument("--how", default="", help="such as \"darker, in a cave\"")
    p.add_argument("--list", action="store_true", help="show what a part can be")
    p.add_argument("--project", help="its name; an existing project gets the sound added")
    p.add_argument("--count", type=int)
    p.add_argument("--loop", action="store_true")
    p.add_argument("--seconds", type=float, help="length of a loop")
    p.add_argument("--export", metavar="TYPES")
    p = add("song", cmd_song, "make a song from a sentence, in your CLI DAW folder")
    p.add_argument("text", nargs="?", default="", help="such as \"tense battle music in a snowy fortress\"")
    p.add_argument("--set", action="append", default=[], metavar="NAME=CHOICE", help="a choice instead of words; see 'daw settings'")
    p.add_argument("--project", help="its name")
    p.add_argument("--minutes", type=float)
    p.add_argument("--export", metavar="TYPES", help="file types besides WAV, such as mp3 or mp3,midi; see 'daw export'")
    p = add("game", cmd_game, "plan and make all the music and sounds of a whole game, sorted for Godot")
    p.add_argument("text", help="a sentence about the game, or its name together with --go-on")
    p.add_argument("--name", help="what the game is called")
    p.add_argument("--leave-out", action="append", default=[], metavar="PIECE")
    p.add_argument("--make", action="store_true", help="make everything right away")
    p.add_argument("--go-on", action="store_true", help="make what is still missing, and renew the folder")
    p.add_argument("--most", type=int, help="stop after so many pieces")
    p.add_argument("--files", choices=game.FILES, help="small: OGG files about a tenth of the size, made by Pressor (usual). wav: full size. With --go-on, it can be changed later")
    p.add_argument("--names", choices=game.NAMES, help="standard: SFX_Sword_Swing_Medieval_01, for studios and other tools (usual for new games). simple: medieval_sword_01. With --go-on, it can be changed later")
    add("music", cmd_music, "download the free instruments that songs need").add_argument("--accept-licenses", action="store_true", help="you have read them and agree")
    add("small-files", cmd_small_files, "download FFmpeg, which small OGG files need").add_argument("--accept-license", action="store_true", help="you have read it and agree")
    p = add("change", cmd_remake, "change a sound or a song in plain words")
    p.add_argument("project")
    p.add_argument("text", help="such as \"heavier and further away\", or \"softer drums\"")
    p.add_argument("--sound", help="which sound of an effects project")
    p.add_argument("--export", metavar="TYPES", help="file types besides WAV, such as mp3 or mp3,midi; see 'daw export'")
    p.add_argument("--count", type=int)
    p = add("take-back", cmd_remake, "undo the last change of a project")
    p.add_argument("project")
    p.set_defaults(text=None, export=None)
    add("samples", cmd_samples, "sounds of your own: where they go, and what was found")
    add("library", cmd_library, "list your projects, or show one").add_argument("project", nargs="?")
    add("fix", cmd_repair, "check this installation and your projects, and mend what is broken")
    add("report", cmd_report, "write a problem report that you can read and share")
    add("trust", cmd_trust, "say that you trust whoever made a project on another computer").add_argument("project", help="its name or its folder")
    p = add("export", cmd_export, "save a project as MP3, FLAC, OGG, MIDI or stems, or choose what you usually get")
    p.add_argument("project", nargs="?")
    p.add_argument("types", nargs="?", help="such as mp3, or mp3,midi")
    p.add_argument("--usual", metavar="TYPES", help="what every new song and sound is saved as from now on")
    p = add("progress", cmd_progress, "how far the songs and sounds are that are being made right now, also in another window")
    p.add_argument("--watch", action="store_true", help="keep showing it until everything is done")
    p.add_argument("--every", type=float, default=5, metavar="SECONDS", help=argparse.SUPPRESS)
    p = add("power", cmd_power, "how much of the computer CLI DAW may take")
    p.add_argument("choice", nargs="?", choices=list(power.MODES))
    p = add("taste", cmd_taste, "what you like: tell it once, and every new song or sound follows it")
    p.add_argument("text", nargs="?", help="such as \"softer drums, darker keys\". Without it, your taste is shown")
    p.add_argument("--effects", action="store_true", help="for sound effects instead of songs, such as \"darker, crunchy\"")
    p.add_argument("--for", dest="only_for", metavar="WORDS", help="only for some, such as metal, or footsteps")
    p.add_argument("--set", action="append", default=[], metavar="NAME=CHOICE", help=f"a choice for every song: {', '.join(taste.CHOICES)}. See 'daw settings'")
    p.add_argument("--forget", metavar="WHAT", help="a number from the list, or a part such as drums")
    p.add_argument("--back-to-default", action="store_true", help="forget all of it. The old file is kept beside the new one")
    add("settings", cmd_settings, "every choice for songs and sound effects, for those who would rather pick than write")
    add("words", cmd_words, "what can be asked for")
    p = add("connect", cmd_connect, "let an AI app on this computer use CLI DAW")
    p.add_argument("app", nargs="*", help="such as claude; none lists the apps that were found")
    p.add_argument("--remove", action="store_true")
    commands.add_parser("mcp", help="answer an AI app over standard input and output").set_defaults(run=cmd_mcp)
