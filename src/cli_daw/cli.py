"""The daw command."""

from __future__ import annotations

import argparse
import json
import sys
import unicodedata
from pathlib import Path
from typing import Any

from . import __version__, bootstrap, cli_project, doctor, power, problems, progress, render_test, studio_commands
from .catalog import Catalog, standard_folders
from .errors import DawError
from .files import app_folder
from .fx import commands as fx_commands

LABELS = {"needs_approval": "needs approval", "ready": "ready", "quarantined": "quarantined",
          "failed": "failed", "changed": "changed since approval", "missing": "missing",
          "incompatible": "incompatible", "approved": "approved"}


def clean(value: object) -> str:
    """Plugin and file names are untrusted: drop terminal control characters."""
    return "".join(c for c in str(value) if unicodedata.category(c)[0] != "C")


def say(*lines: object) -> None:
    for line in lines:
        print(clean(line))


def cmd_doctor(args: argparse.Namespace) -> tuple[Any, int]:
    checks = doctor.run()
    problems = any(c["state"] == "problem" for c in checks)
    if not args.json:
        for c in checks:
            say(f"[{c['state']}] {c['check']}: {c['detail']}")
            if c["fix"]:
                say(f"    {c['fix']}")
    return {"ready": not problems, "checks": checks}, 4 if problems else 0


def rows(catalog: Catalog, status: str | None = None) -> list[dict[str, Any]]:
    return [{"name": e["name"], "status": e["status"], "reason": e.get("reason", ""), "path": path,
             "plugins": [{k: c[k] for k in ("name", "vendor", "version", "class_id", "categories")}
                         for c in e.get("classes", [])]}
            for path, e in sorted(catalog.plugins.items()) if status in (None, e["status"])]


def show(items: list[dict[str, Any]], empty: str) -> None:
    for item in items:
        say(f"{item['name']}: {LABELS[item['status']]}")
        if item["reason"]:
            say(f"    {item['reason']}")
        say(f"    {item['path']}")
    if not items:
        say(empty)


def cmd_plugins(args: argparse.Namespace) -> tuple[Any, int]:
    catalog = Catalog()
    if args.action == "inspect":
        _, entry, item = catalog.lookup(args.name)
        if not args.json:
            say(f"{item['name']} {item['version']} by {item['vendor']} ({', '.join(item['categories'])})",
                f"Class ID: {item['class_id']}", f"Latency: {item['latency_samples']} samples",
                f"Outputs: {len(item['audio_outputs'])}, parameters: {len(item['parameters'])}")
            for p in item["parameters"][:args.limit]:
                say(f"  {p['id']}: {p['name']} {p['units']} (default {p['default']:.3f})")
            if len(item["parameters"]) > args.limit:
                say(f"  ... {len(item['parameters']) - args.limit} more. Use --limit or --json.")
        return {"fingerprint": entry["fingerprint"], **item}, 0
    if args.action == "approve":
        entry = catalog.approve(Path(args.path), trusted=args.trusted)
        if not args.json:
            say(f"{entry['name']}: {LABELS[entry['status']]}")
            if entry["reason"]:
                say(f"    {entry['reason']}")
        return entry, 0 if entry["status"] == "ready" else 5
    if args.action == "quarantine":
        if args.release:
            entry = catalog.release(args.release)
            if not args.json:
                say(f"{entry['name']} left quarantine. Approve it again before using it.")
            return entry, 0
        items = rows(catalog, "quarantined")
        if not args.json:
            show(items, "Nothing is quarantined.")
        return items, 0
    if args.action == "scan":
        folders = [Path(f) for f in args.folder] if args.folder else standard_folders()
        for folder in args.folder or []:
            if not Path(folder).is_dir():
                raise DawError("folder_missing", f"{folder} is not a folder.", "Check the path.")
        catalog.scan(folders)
    items = rows(catalog)
    if not args.json:
        show(items, "No VST3 plugins found.")
        if any(i["status"] == "needs_approval" for i in items):
            say("", "Plugins are programs. Approve only those you trust: daw plugins approve PATH")
    return items, 0


def cmd_render_test(args: argparse.Namespace) -> tuple[Any, int]:
    result = render_test.render(
        args.plugin, Path(args.midi), Path(args.out), effects=args.effect, seconds=args.seconds,
        rate=args.rate, block_size=args.block_size, sample_format=args.format,
        parameters=args.param, effect_parameters=args.effect_param,
        state=Path(args.state) if args.state else None, patch=Path(args.patch) if args.patch else None,
        sfz=Path(args.sfz) if args.sfz else None, sounds=Path(args.sounds) if args.sounds else None,
        save_state=Path(args.save_state) if args.save_state else None)
    if not args.json:
        peak = "silent" if result["silent"] else f"peak {result['peak_dbfs']:.1f} dBFS"
        say(f"Saved {result['output']}",
            f"{result['frames'] / result['sample_rate']:g} seconds, {result['sample_rate']} Hz, {peak}")
        for setting in result["settings"]:
            say(f"{setting['name']}: {setting['display']}")
        for warning in result["warnings"]:
            say(f"Warning: {warning}")
    return result, 0


def show_plan(plan: dict[str, Any]) -> None:
    for i in plan["items"]:
        say(f"{i['name']} {i['version']} by {i['publisher']}" + (" (installed)" if i["installed"] else ""),
            f"    Download: {i['download_bytes'] / 1e6:.0f} MB, installed: {i['installed_bytes'] / 1e6:.0f} MB",
            f"    From: {i['download']}", f"    To: {i['folder']}",
            f"    License: {i['license']}. {i['license_summary']}", f"    {i['license_url']}",
            f"    SHA-256: {i['sha256_origin']}")


def downloading(done: int, total: int) -> None:
    if sys.stderr.isatty():
        print(f"\rDownloading: {done * 100 // total}%", end="" if done < total else "\n", file=sys.stderr)


def cmd_bootstrap(args: argparse.Namespace) -> tuple[Any, int]:
    if args.action == "apply":
        installed = bootstrap.apply(bootstrap.read_plan(Path(args.plan)), args.accept_license, downloading)
        if not args.json:
            show_installed(installed)
        return installed, 0 if all(i["ready"] for i in installed) else 5
    plan = bootstrap.make_plan(args.pack, Path(args.dest) if args.dest else None)
    if args.action == "plan" and args.out:
        bootstrap.save_plan(plan, Path(args.out))
    if not args.json:
        show_plan(plan)
    return plan, 0


def show_installed(items: list[dict[str, Any]]) -> None:
    for item in items:
        for p in item["plugins"]:
            say(f"{p['name']}: {LABELS[p['status']]}" + (f". {p['reason']}" if p["reason"] else ""))


def cmd_setup(args: argparse.Namespace) -> tuple[Any, int]:
    plan = bootstrap.make_plan(args.pack, Path(args.dest) if args.dest else None)
    if not all(i["installed"] for i in plan["items"]):
        if args.json or not sys.stdin.isatty():
            raise DawError("needs_consent", "Setup needs you to review and accept licenses.",
                           "Run 'daw setup' in a terminal, or use 'daw bootstrap plan' and 'apply'.", 4)
        say("This will be downloaded and installed:", "")
        show_plan(plan)
    accepted = []
    for item in plan["items"]:
        if not item["installed"]:
            answer = input(f"\nInstall {item['name']} and accept its license? [y/N] ")
            if answer.strip().lower() not in ("y", "yes"):
                raise DawError("license_not_accepted", "Nothing was installed.",
                               "Run 'daw setup' again when you are ready.", 4)
            accepted.append(item["id"])
    installed = bootstrap.apply(plan, accepted, downloading)
    if not args.json:
        show_installed(installed)
        say("")
    checks, code = cmd_doctor(args)
    return {"installed": installed, **checks}, code


def build_parser() -> argparse.ArgumentParser:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="print machine-readable output")
    parser = argparse.ArgumentParser(prog="daw", description="A command-line recording studio.")
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(dest="command", required=True)

    commands.add_parser("doctor", parents=[common], help="check that this computer is ready"
                        ).set_defaults(run=cmd_doctor)

    plugins = commands.add_parser("plugins", help="find, approve and inspect plugins")
    actions = plugins.add_subparsers(dest="action", required=True)
    plugins.set_defaults(run=cmd_plugins)
    scan = actions.add_parser("scan", parents=[common], help="look for installed plugins")
    scan.add_argument("--folder", action="append", help="look here instead of the standard folders")
    actions.add_parser("list", parents=[common], help="show known plugins")
    approve = actions.add_parser("approve", parents=[common], help="trust one plugin and inspect it")
    approve.add_argument("path")
    approve.add_argument("--trusted", action="store_true",
                         help="run it with your normal access to files and the network")
    inspect = actions.add_parser("inspect", parents=[common], help="show a plugin's details")
    inspect.add_argument("name", help="plugin name or class ID")
    inspect.add_argument("--limit", type=int, default=20, help="how many parameters to show")
    quarantine = actions.add_parser("quarantine", parents=[common], help="show plugins that crashed")
    quarantine.add_argument("--release", metavar="NAME", help="allow a plugin to be approved again")

    boot = commands.add_parser("bootstrap", help="install reviewed free plugins")
    steps = boot.add_subparsers(dest="action", required=True)
    boot.set_defaults(run=cmd_bootstrap)
    plan = steps.add_parser("plan", parents=[common], help="show what would be installed")
    plan.add_argument("--out", help="save the plan to a new file")
    apply = steps.add_parser("apply", parents=[common], help="install a saved plan")
    apply.add_argument("--plan", required=True)
    apply.add_argument("--accept-license", action="append", default=[], metavar="ID",
                       help="confirm you accept this item's license")
    status = steps.add_parser("status", parents=[common], help="show what is installed")
    setup = commands.add_parser("setup", parents=[common], help="guided first-time setup")
    setup.set_defaults(run=cmd_setup)
    for p in (plan, status, setup):
        p.add_argument("--pack", default="studio-free")
        p.add_argument("--dest", help="folder for installed plugins")

    render = commands.add_parser("render-test", parents=[common],
                                 help="render a MIDI file through a real plugin")
    render.add_argument("--plugin", required=True, help="instrument name or class ID")
    render.add_argument("--midi", required=True)
    render.add_argument("--out", required=True, help="new WAV file")
    render.add_argument("--effect", action="append", help="effect name or class ID, in order")
    render.add_argument("--seconds", type=float, default=10.0)
    render.add_argument("--rate", type=int, default=48000, choices=[44100, 48000, 88200, 96000])
    render.add_argument("--block-size", type=int, default=512)
    render.add_argument("--format", default="pcm24", choices=["pcm24", "float32"])
    render.add_argument("--param", action="append", metavar="ID=VALUE")
    render.add_argument("--effect-param", action="append", metavar="ID=VALUE")
    render.add_argument("--patch", help="start from a sound file: .fxp for Surge XT, .h2p for u-he synths")
    render.add_argument("--sfz", help="play an SFZ instrument with sfizz")
    render.add_argument("--sounds", metavar="FOLDER",
                        help="folder of samples the plugin may read (default: the SFZ file's folder)")
    render.add_argument("--state", help="start from saved plugin settings")
    render.add_argument("--save-state", help="save the plugin settings to a new file")
    render.set_defaults(run=cmd_render_test)
    cli_project.add_commands(commands, common)
    fx_commands.add_commands(commands, common)
    studio_commands.add_commands(commands, common)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    power.apply(listening=args.command == "play")
    progress.quiet = getattr(args, "json", False)  # someone may read both outputs as one
    try:
        result, code = cli_project.run(args, say) if "project_run" in args else args.run(args)
        output: dict[str, Any] = {"status": "success" if code == 0 else "blocked", "result": result}
    except (DawError, KeyboardInterrupt, Exception) as e:
        if isinstance(e, KeyboardInterrupt):
            e = DawError("stopped", "Stopped. What was half made is gone.", "", 1)
        elif not isinstance(e, DawError):
            if not app_folder():
                raise  # while developing, the full story is worth more
            e = problems.explain(e, args.command)
        code = e.exit_code
        output = {"status": "failure",
                  "error": {"code": e.code, "message": e.message, "next_step": e.hint}}
        if not args.json:
            print(clean(f"Error: {e.message}"), file=sys.stderr)
            if e.hint:
                print(clean(e.hint), file=sys.stderr)
    if args.json:
        print(json.dumps({"schema_version": 1, **output}, ensure_ascii=True, indent=2))
    return code
