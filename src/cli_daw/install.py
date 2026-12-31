"""Puts the unpacked program in its place for one user, and takes it out again.

It needs no administrator rights, downloads nothing, and changes only: its own folder, its Start menu folder, the user's library folder,
and the settings of AI apps that the user agrees to connect. Every file is checked against the list made when the package was built.
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import json
import os
import shutil
import sys
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from . import __version__, computer, connect, library, music_setup, small_files, starter
from .errors import IO, DawError
from .files import app_folder, sha256
from .paths import is_link

MARKER, LIST = "cli-daw-app.json", "files.json"


def _local() -> Path:
    return Path(os.environ["LOCALAPPDATA"])


def target() -> Path:
    return _local() / "Programs" / "CLI DAW"


def start_menu() -> Path:
    return Path(os.environ["APPDATA"]) / "Microsoft/Windows/Start Menu/Programs/CLI DAW"


def is_app(folder: Path) -> bool:
    """Whether a folder is an installed copy of this program, and so may be replaced or removed."""
    try:
        found = json.loads((folder / MARKER).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return False
    return isinstance(found, dict) and found.get("program") == "cli-daw" and (folder / "python" / "python.exe").is_file() and not is_link(folder)


def check(folder: Path) -> list[str]:
    """Compare every file with the package's own list."""
    listed: dict[str, str] = json.loads((folder / LIST).read_text(encoding="utf-8"))["files"]
    bad = [name for name, digest in listed.items() if not (folder / name).is_file() or sha256(folder / name) != digest]
    if bad:
        raise DawError("package_damaged", f"{len(bad)} files are missing or damaged, such as {bad[0]}.", "Unpack the ZIP file again. If that does not help, get it again.", IO)
    return sorted(listed)


def install(source: Path, dest: Path, progress: Callable[[int, int], None] = lambda done, total: None) -> None:
    """Copy next to the old copy first, so that a failure in between leaves the old one working."""
    if dest.exists() and not is_app(dest):
        raise DawError("folder_in_use", f"{dest} exists and is not a copy of CLI DAW.", "Move that folder away, and install again.", IO)
    names = check(source)
    size = sum((source / n).stat().st_size for n in names)
    dest.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(dest.parent).free < size * 1.1 + 200_000_000:
        raise DawError("disk_full", f"CLI DAW needs {size / 1e6 + 200:.0f} MB free on {dest.anchor}", "Free some space and install again.", IO)
    staged, old = (dest.with_name(f".{dest.name}.{part}-{uuid.uuid4().hex[:8]}") for part in ("new", "old"))
    try:
        for n, name in enumerate([*names, LIST]):
            progress(n, len(names))
            (staged / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, staged / name)
        if dest.exists():
            try:
                dest.rename(old)
            except OSError as e:
                raise DawError("in_use", "CLI DAW is running.", "Close your AI apps completely, and install again.", IO) from e
        try:
            staged.rename(dest)
        except OSError:
            if old.exists():
                old.rename(dest)
            raise
    finally:
        shutil.rmtree(staged, ignore_errors=True)
        shutil.rmtree(old, ignore_errors=True)


def _guid(text: str) -> ctypes.Array[ctypes.c_char]:
    return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)


def link(path: Path, target: Path, words: str, start: Path) -> None:
    """One Windows shortcut, made by Windows itself. PowerShell could do it too, but it can take minutes to start on some computers."""
    ole = ctypes.OleDLL("ole32")

    def call(thing: ctypes.c_void_p, number: int, *values: tuple[Any, Any]) -> None:
        table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
        ctypes.WINFUNCTYPE(ctypes.HRESULT, ctypes.c_void_p, *(kind for kind, _ in values))(table[number])(thing, *(value for _, value in values))

    def let_go(thing: ctypes.c_void_p) -> None:
        if thing:
            table = ctypes.cast(thing, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(table[2])(thing)

    text = ctypes.c_wchar_p
    begun = ctypes.WinDLL("ole32").CoInitializeEx(None, 2) >= 0  # a thread that already uses COM in another way is fine too
    shell, file = ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole.CoCreateInstance(_guid("00021401-0000-0000-c000-000000000046"), None, 1, _guid("000214f9-0000-0000-c000-000000000046"), ctypes.byref(shell))
        call(shell, 20, (text, str(target)))
        call(shell, 11, (text, words))
        call(shell, 9, (text, str(start)))
        call(shell, 0, (ctypes.c_void_p, ctypes.addressof(kind := _guid("0000010b-0000-0000-c000-000000000046"))), (ctypes.c_void_p, ctypes.addressof(file)))
        call(file, 6, (text, str(path)), (ctypes.c_int, 1))
        del kind
    finally:
        let_go(file)
        let_go(shell)
        if begun:
            ole.CoUninitialize()


# Every name that a Start menu entry has or had, so that nothing is left behind
MENU = ("CLI DAW", "CLI DAW in a terminal", "Add more sounds", "Add music", "My sounds", "Repair CLI DAW", "Report a problem", "Uninstall CLI DAW")


def shortcuts(dest: Path, folder: Path) -> None:
    """Start menu entries."""
    folder.mkdir(parents=True, exist_ok=True)
    shell, sounds = Path(os.environ["SYSTEMROOT"]) / "System32/cmd.exe", library.root()
    (folder / "Add music.lnk").unlink(missing_ok=True)  # its name up to version 0.3.0
    for name, target, words, start in (
            ("CLI DAW", dest / "python" / "pythonw.exe", "-m cli_daw.window", dest), ("CLI DAW in a terminal", shell, "/k daw words", dest),
            ("Add more sounds", dest / "python" / "pythonw.exe", "-m cli_daw.setup_window --music", dest),
            ("Repair CLI DAW", shell, "/k daw fix", dest), ("Report a problem", shell, "/k daw report", dest),
            ("My sounds", sounds, "", sounds), ("Uninstall CLI DAW", dest / "Uninstall CLI DAW.cmd", "", dest)):
        link(folder / f"{name}.lnk", target, words, start)


def _entry(dest: Path) -> dict[str, Any]:
    return {"command": str(dest / "python" / "python.exe"), "args": ["-m", "cli_daw", "mcp"]}


def package() -> Path:
    source = app_folder()
    if not source:
        raise DawError("not_a_package", "This copy runs from its source code, so there is nothing to install.", "Build a package with 'python scripts/package.py'.")
    return source


def _install(args: argparse.Namespace) -> None:
    source = package()
    dest = Path(args.dest).absolute() if args.dest else target()
    if source.resolve() == dest.resolve():
        raise DawError("already_installed", "This copy is already installed.", "To update, run the installer from the newly unpacked folder.")
    print("Looking at what this computer has already...")
    lines = computer.look(dest)
    print("\n".join(computer.as_text(lines)))
    if wrong := computer.blocked(lines):
        raise DawError("computer_not_ready", "CLI DAW cannot be installed here yet.", " ".join(wrong), IO)
    if args.check:
        return
    print(f"\nInstalling CLI DAW {__version__}. This takes about a minute.")
    install(source, dest)
    made = library.prepare()
    basics()
    print(f"  The program: {dest}\n  Your sounds: {made}")
    try:
        shortcuts(dest, start_menu())
        print("  Start menu:  CLI DAW")
    except OSError:
        print("  The Start menu entries could not be made. Everything else works.")
    connect.entry = lambda: _entry(dest)
    found = connect.apps()
    if found and not args.connect and not args.quiet:
        names = " and ".join(a["name"] for a in found.values())
        print(f"\nFound {names}. Connecting adds one entry to the app's settings, and keeps a copy of the old file.")
        args.connect = input("Connect now? [Y/n] ").strip().lower() in ("", "y", "yes")
    connected = []
    for key in found if args.connect else ():
        try:
            connected.append(connect.add(key)["app"])
        except DawError as e:
            print(f"  {found[key]['name']}: {e.message} {e.hint}")
    print("\nDone.")
    if connected:
        print(f"Close {' and '.join(connected)} completely, open it again, and write:\n"
              '  Use CLI DAW to make sword clashes and bow shots for a fight in a cave.')
    else:
        print('Open "CLI DAW" in the Start menu, and write:\n  daw make "heavy footsteps on gravel"')
    if not music_setup.ready():
        print('For songs as well, open "Add more sounds" in the same Start menu folder once: clean, free-to-use instruments for your library, about 5.4 GB.')


def _remove(args: argparse.Namespace) -> None:
    folder = Path(args.remove).absolute()
    if not is_app(folder):
        raise DawError("not_installed", f"{folder} is not an installed copy of CLI DAW.", "", IO)
    if not args.quiet and input("Remove CLI DAW? Your sounds in Documents stay. [y/N] ").strip().lower() not in ("y", "yes"):
        raise DawError("cancelled", "Cancelled.")
    if not args.quiet and input("Also remove the instruments that 'Add more sounds' downloaded? [y/N] ").strip().lower() in ("y", "yes"):
        print(f"  Freed {music_setup.remove():.1f} GB.")
        small_files.remove()
    connect.entry = lambda: _entry(folder)
    for key in connect.apps():
        try:
            connect.remove(key)
        except DawError as e:
            print(f"  {e.message}")
    menu = start_menu()
    for name in MENU:
        (menu / f"{name}.lnk").unlink(missing_ok=True)
    if menu.is_dir() and not any(menu.iterdir()):
        menu.rmdir()
    print(f"CLI DAW is being removed. Your sounds are still in {library.root()}")


def basics() -> None:
    """Put the finished basic sounds beside the user's own. They are an extra that can be asked for later, so nothing stops when this fails."""
    with contextlib.suppress(DawError, OSError):
        starter.place(make=False)


def main() -> int:
    if not sys.stdout.isatty() and hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="install")
    parser.add_argument("--dest")
    parser.add_argument("--connect", action="store_true", help="connect every AI app that is found, without asking")
    parser.add_argument("--quiet", action="store_true", help="ask nothing")
    parser.add_argument("--check", action="store_true", help="only look at what this computer has, and change nothing")
    parser.add_argument("--remove", metavar="FOLDER")
    args = parser.parse_args()
    try:
        (_remove if args.remove else _install)(args)
    except (DawError, OSError) as e:
        print(f"\n{e.message if isinstance(e, DawError) else e}")
        if isinstance(e, DawError) and e.hint:
            print(e.hint)
        return 1
    except (KeyboardInterrupt, EOFError):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
