"""Build the package that a new user unpacks and installs: one ZIP file with everything in it.

    python scripts/package.py [--recordings FOLDER] [--plugins FOLDER] [--out FOLDER]

It downloads nothing. It takes this computer's own Python, the exact versions of the libraries in pyproject.toml, the built engine, and
a library of recordings, of which only those free of all conditions are included.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata as metadata
import json
import re
import shutil
import sys
import tomllib
import zipfile
from pathlib import Path

import jsonschema
from dev import BUILD, ROOT, WORK
from packaging.requirements import Requirement
from tidy import tracked

sys.path.insert(0, str(ROOT / "src"))
from cli_daw import __version__, rights, starter  # noqa: E402
from cli_daw.fx import basics  # noqa: E402
from cli_daw.fx.samples import FREE  # noqa: E402
from cli_daw.music_setup import CARRIED  # noqa: E402

UNUSED = ["test", "idlelib", "turtledemo", "ensurepip", "site-packages", "__pycache__", "venv", "pydoc_data", "lib2to3"]
UNUSED_DLLS = re.compile(r"_test|_ctypes_test|python\.cat|_remote_debugging", re.I)
PRIVATE = re.compile(rb"[A-Za-z]:[\\/]+Users[\\/]+(?!Public|Default|\.\.\.|NAME)[A-Za-z0-9_.-]+", re.I)
CODE = {".py", ".json", ".cmd", ".txt", ".md", ".vcse", ".pth", ".tres", "._pth", ""}


def needed(name: str, found: dict[str, metadata.Distribution]) -> None:
    """A library and everything it needs on Windows."""
    key = re.sub(r"[-_.]+", "-", name).lower()
    if key in found:
        return
    found[key] = metadata.distribution(name)
    for text in found[key].requires or []:
        wanted = Requirement(text)
        if not wanted.marker or wanted.marker.evaluate({"extra": ""}):
            needed(wanted.name, found)


def python(app: Path) -> None:
    source, target = Path(sys.base_prefix), app / "python"
    shutil.copytree(source / "Lib", target / "Lib", ignore=lambda folder, names: [n for n in names if n in UNUSED and (Path(folder) == source / "Lib" or n == "__pycache__")])
    shutil.copytree(source / "DLLs", target / "DLLs", ignore=lambda _, names: [n for n in names if UNUSED_DLLS.search(n)])
    short = f"python{sys.version_info.major}{sys.version_info.minor}"
    for name in ("python.exe", "pythonw.exe", "python3.dll", f"{short}.dll", "vcruntime140.dll", "vcruntime140_1.dll", "LICENSE.txt"):
        shutil.copy2(source / name, target / name)
    for name in ("tcl8", "tcl8.6", "tk8.6"):  # for the windows of the installer
        shutil.copytree(source / "tcl" / name, target / "tcl" / name, ignore=lambda _, names: [n for n in names if n in ("demos", "tzdata", "images")])
    # With this file, Python looks only here: not at the computer's own Python, its settings or the current folder.
    (target / f"{short}._pth").write_text("Lib\nDLLs\nLib\\site-packages\n", encoding="utf-8")


def libraries(app: Path) -> list[str]:
    site = app / "python" / "Lib" / "site-packages"
    found: dict[str, metadata.Distribution] = {}
    pinned = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["dependencies"]
    for text in pinned:
        name, _, version = text.partition("==")
        if metadata.version(name) != version:
            sys.exit(f"{name} is {metadata.version(name)}, but {version} is pinned")
        needed(name, found)
    for dist in found.values():
        for file in dist.files or []:
            if ".." in file.parts or "__pycache__" in file.parts or "tests" in file.parts and dist.name == "numpy" or file.name in ("RECORD", "INSTALLER", "REQUESTED", "direct_url.json"):
                continue
            to = site / file
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(dist.locate_file(file), to)
    shutil.copytree(ROOT / "src" / "cli_daw", site / "cli_daw", ignore=shutil.ignore_patterns("__pycache__", "bin"))
    (site / "cli_daw" / "bin").mkdir()
    shutil.copyfile(BUILD / "bin" / "daw-engine.exe", site / "cli_daw" / "bin" / "daw-engine.exe")
    for ours in ("VCSE.vst3", "Woodgrain.vst3", "Iron Current.vst3"):
        shutil.copytree(BUILD / "bin" / ours, site / "cli_daw" / "bin" / ours)
    return sorted(f"{d.metadata['Name']} {d.version}: {d.metadata.get('License-Expression') or d.metadata.get('License', 'see its folder')[:60]}" for d in found.values())


def differs(package: Path, source: Path, files: list[str]) -> list[str]:
    """How the program in a package differs from the program in the repository. Empty when it is the same, file by file."""
    wanted = {f.removeprefix("src/cli_daw/") for f in files if f.startswith("src/cli_daw/")}
    inside = {p.relative_to(package).as_posix() for p in package.rglob("*") if p.is_file() and p.relative_to(package).parts[0] != "bin"}
    return [f"{n}: missing" for n in sorted(wanted - inside)] + [f"{n}: not in the repository" for n in sorted(inside - wanted)] + \
        [f"{n}: not the same" for n in sorted(wanted & inside) if (package / n).read_bytes() != (source / n).read_bytes()]


SOURCES = """Two free plugins that songs need. They are separate programs, unchanged, and each keeps its own license.

sfizz 1.2.3, BSD-2-Clause          https://github.com/sfztools/sfizz-ui/releases/tag/1.2.3
Airwindows Consolidated, GPL-3.0   its complete source: https://github.com/baconpaul/airwin2rack/tree/5f121f31dff3d8a47d3def65b463ca46ff270e3e
"""


def plugins(app: Path, source: Path | None) -> None:
    if not source:
        return
    for name in CARRIED:
        license = f"{name.removesuffix('.vst3')} LICENSE.txt"
        shutil.copytree(source / name, app / "plugins" / name)
        shutil.copyfile(source / license, app / "plugins" / license)
    (app / "plugins" / "ABOUT.txt").write_text(SOURCES, encoding="utf-8")


def recordings(app: Path, source: Path | None) -> int:
    if not source:
        return 0
    index = json.loads((source / "index.json").read_text(encoding="utf-8"))["samples"]
    kept = {n: i for n, i in index.items() if not i.get("mine") and i["origin"]["license"] in FREE and i["origin"]["license"] != "Yours" and i["origin"].get("page", "") in rights.proof()["pages"]}
    schema = json.loads((ROOT / "src/cli_daw/schemas/fx.schema.json").read_text(encoding="utf-8"))["$defs"]["asset"]["properties"]["origin"]
    for name, item in kept.items():  # a project that uses a recording keeps this note, and could not be saved with a wrong one
        if wrong := jsonschema.exceptions.best_match(jsonschema.Draft202012Validator(schema).iter_errors(item["origin"])):
            sys.exit(f"The origin of {name} would break every project that uses it: {wrong.message}")
    (app / "recordings").mkdir()
    for item in kept.values():
        name = f"{item['sha256'][:32]}.wav"
        data = (source / name).read_bytes()
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            sys.exit(f"{name} was changed")
        (app / "recordings" / name).write_bytes(data)
    (app / "recordings" / "index.json").write_text(json.dumps({"schema_version": 1, "samples": kept}, ensure_ascii=False), encoding="utf-8")
    makers: dict[tuple[str, str, str], int] = {}
    for item in kept.values():
        o = item["origin"]
        makers[(o["maker"], o["license"], o["page"])] = makers.get((o["maker"], o["license"], o["page"]), 0) + 1
    (app / "recordings" / "RIGHTS.txt").write_text("Recordings that come with CLI DAW. All may be used, changed, sold and passed on without credit.\nThank you to everyone who made them:\n\n" + "".join(
        f"{maker}\n  {count} recordings, {license}\n  {page}\n" for (maker, license, page), count in sorted(makers.items())), encoding="utf-8")
    print(f"{len(kept)} of {len(index)} recordings")
    return len(kept)


def basic_sounds(app: Path, source: Path) -> None:
    """The finished basic sounds, made with scripts/basic_sounds.py. Each must be what its list says, and be made from today's tables."""
    if not source.is_dir():
        print("NO basic sounds: scripts/basic_sounds.py has not made them. The program can still make them itself")
        return
    index = json.loads((source / starter.INDEX).read_text(encoding="utf-8"))["sounds"]
    if [s["name"] for s in index] != list(basics.BASICS):
        sys.exit(f"{source} does not hold today's basic sounds. Make them again with scripts/basic_sounds.py")
    for s in index:
        for file, digest in zip(s["files"], s["sha256"], strict=True):
            if hashlib.sha256((source / s["folder"] / file).read_bytes()).hexdigest() != digest:
                sys.exit(f"{file} was changed")
    shutil.copytree(source, app / starter.CARRIED)
    print(f"{sum(len(s['files']) for s in index)} files of {len(index)} basic sounds")


def place(source: Path, target: Path) -> None:
    """Copy a text file with the line ends that Windows programs expect."""
    target.write_bytes(source.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--recordings", type=Path)
    parser.add_argument("--plugins", type=Path, help="folder with sfizz.vst3, Airwindows Consolidated.vst3 and their licenses")
    parser.add_argument("--basics", type=Path, default=WORK / "basic-sounds", help="folder made by scripts/basic_sounds.py")
    parser.add_argument("--out", type=Path, default=WORK / "package")
    args = parser.parse_args()
    top = args.out / f"CLI-DAW-{__version__}"
    if top.exists():
        if not (top / "app" / "cli-daw-app.json").is_file() and any(top.iterdir()):
            sys.exit(f"{top} is not an earlier package")
        shutil.rmtree(top)
    app = top / "app"
    app.mkdir(parents=True)
    (app / "cli-daw-app.json").write_text(json.dumps({"program": "cli-daw", "version": __version__}), encoding="utf-8")
    python(app)
    used = libraries(app)
    if wrong := differs(app / "python/Lib/site-packages/cli_daw", ROOT / "src/cli_daw", tracked()):
        sys.exit("The package is not what the repository holds:\n  " + "\n  ".join(wrong))
    print("The program in the package is the one in the repository")
    count = recordings(app, args.recordings)
    plugins(app, args.plugins)
    if args.recordings and not args.basics.is_dir():
        sys.exit("A package with recordings is for people, so it needs the basic sounds too. Make them with scripts/basic_sounds.py")
    basic_sounds(app, args.basics)
    for name in ("Install CLI DAW.cmd", "READ ME FIRST.txt"):
        place(ROOT / "packaging" / name, top / name)
    for name in ("daw.cmd", "Uninstall CLI DAW.cmd"):
        place(ROOT / "packaging" / name, app / name)
    place(ROOT / "docs" / "for-ai.md", app / "GUIDE FOR AI.md")
    place(ROOT / "docs" / "capabilities.md", app / "WHAT IT CAN DO.md")
    for name in ("LICENSE", "NOTICE", "THIRD_PARTY_NOTICES.md"):
        place(ROOT / name, app / name)
    (app / "LIBRARIES.txt").write_text("The full license of each is in its .dist-info folder, and Python's is in python\\LICENSE.txt.\n\n"
                                       + "\n".join([f"Python {sys.version.split()[0]}: PSF-2.0", *used]) + "\n", encoding="utf-8")
    for path in app.rglob("*"):  # nothing from the computer it was built on may leave with it
        if path.is_file() and path.suffix.lower() in CODE and "site-packages" in path.parts and "cli_daw" in path.parts or path.parent == app and path.is_file():
            if hit := PRIVATE.search(path.read_bytes()):
                sys.exit(f"{path} names a personal folder: {hit[0]!r}")
    files = {p.relative_to(app).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(app.rglob("*")) if p.is_file()}
    (app / "files.json").write_text(json.dumps({"files": files}), encoding="utf-8")
    archive = args.out / f"{top.name}-windows.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for path in sorted(top.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(args.out))
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="utf-8", newline="\n")
    print(f"{archive}\n{archive.stat().st_size / 1e6:.0f} MB, {len(files)} files, {count} recordings\nSHA-256 {digest}")


if __name__ == "__main__":
    main()
