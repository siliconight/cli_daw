"""The same actions as in mcp.py, for a person or an AI app that works in a terminal."""

from __future__ import annotations

import argparse
import json
from typing import Any

from . import connect, mcp, studio


def _files(result: dict[str, Any]) -> list[str]:
    lines = [f"  {name}: {len(found)} file{'s' if len(found) != 1 else ''}{', loops' if found[0]['loops'] else ''}" for name, found in result["sounds"].items()]
    clear = result["rights"]["clear_for_commercial_games"]
    return [f"{result['project']}:", *lines, *(f"  {n}" for n in result.get("notes", [])),
            f"Rights: {'free to use in commercial games, no credit needed' if clear else 'NOT CLEAR, read the sheet'}. See RIGHTS.txt.", f"Saved in {result['folder']}"]


def cmd_make(args: argparse.Namespace) -> Any:
    result = studio.make_effects(args.text, args.project or "", args.count, args.seconds)
    missed = [f"Not understood, and left out: {', '.join(result['not_understood'])}."] if result["not_understood"] else []
    return result, missed + _files(result)


def cmd_remake(args: argparse.Namespace) -> Any:
    result = studio.undo_effects(args.project) if args.text is None else studio.change_effects(args.project, args.sound, args.text, args.count)
    return result, _files(result)


def cmd_library(args: argparse.Namespace) -> Any:
    if args.project:
        result = studio.show_effects(args.project)
        return result, [f"{result['project']}, {result['versions']} versions", *(f"  {n} ({s['count']}): {s['asked_for']}" for n, s in result["sounds"].items()), f"Newest: {result['folder']}"]
    result = studio.projects()
    return result, [f"Everything is in {result['folder']}", *(f"  {p['kind']}: {p['name']}, {p['versions']} versions" for p in result["projects"])]


def cmd_words(args: argparse.Namespace) -> Any:
    result = studio.help_effects()
    return result, [f"{k}: {', '.join(v) if isinstance(v, list) else json.dumps(v)}" for k, v in result.items()]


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
    p.add_argument("text", help="such as \"sword clashes and bow shots in a cave\"")
    p.add_argument("--project", help="its name; an existing project gets the sounds added")
    p.add_argument("--count", type=int, help="how many different ones of each")
    p.add_argument("--seconds", type=float)
    p = add("change", cmd_remake, "change a sound of a project in plain words")
    p.add_argument("project")
    p.add_argument("sound")
    p.add_argument("text", help="such as \"heavier and further away\"")
    p.add_argument("--count", type=int)
    p = add("take-back", cmd_remake, "undo the last change of a project")
    p.add_argument("project")
    p.set_defaults(text=None)
    add("library", cmd_library, "list your projects, or show one").add_argument("project", nargs="?")
    add("words", cmd_words, "what can be asked for")
    p = add("connect", cmd_connect, "let an AI app on this computer use CLI DAW")
    p.add_argument("app", nargs="*", help="such as claude; none lists the apps that were found")
    p.add_argument("--remove", action="store_true")
    commands.add_parser("mcp", help="answer an AI app over standard input and output").set_defaults(run=cmd_mcp)
