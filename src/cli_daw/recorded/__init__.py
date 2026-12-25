"""Recorded instruments: free sample libraries that sfizz plays, downloaded only when asked.

The pack lists every file with its size and Git fingerprint, taken at a fixed commit, so what is
installed is exactly what was reviewed. Some instruments play from a map of ours instead of their maker's: a text file in `maps`,
which is put next to the recordings.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import urllib.parse
import urllib.request
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path, PurePosixPath
from typing import Any

from .. import sfizz
from ..errors import BLOCKED, IO, DawError
from ..files import app_home, patiently, save_own_json, sha256, staging_name
from . import own
from .sfz import depth, keys

__all__ = ["depth", "keys"]
HOST = "https://raw.githubusercontent.com"


@lru_cache
def pack() -> dict[str, Any]:
    return json.loads((Path(__file__).parent / "pack.json").read_text(encoding="utf-8"))


def _setting() -> Path:
    return app_home() / "recorded.json"


def root() -> Path | None:
    """The folder with the installed instruments, or None."""
    try:
        folder = Path(json.loads(_setting().read_text(encoding="utf-8"))["folder"])
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return folder if folder.is_dir() else None


def plan(dest: Path | None = None) -> dict[str, Any]:
    folder = (dest or root() or app_home() / "recorded").absolute()
    return {"folder": str(folder), "sources": [
        {"title": s["title"], "maker": s["maker"], "from": f"github.com/{s['repo']}", "commit": s["commit"],
         "license": s["license"], "credit": s.get("credit", ""), "files": len(s["files"]), "bytes": sum(f[1] for f in s["files"]),
         "instruments": [i["name"] for i in s["instruments"]]} for s in pack()["sources"]]}


def add(source: Path, **about: Any) -> dict[str, Any]:
    """Add a library the user downloaded. It joins the reviewed ones in the same folder."""
    folder = root() or app_home() / "recorded"
    folder.mkdir(parents=True, exist_ok=True)
    taken = {i["name"].lower() for s in pack()["sources"] for i in s["instruments"]} | {i["name"].lower() for i in own.load()}
    result = own.add(source, folder, taken=taken, **about)
    if not root():
        save_own_json(_setting(), {"folder": str(folder)})
    return result


def _target(folder: Path, source: str, path: str) -> Path:
    parts = PurePosixPath(path).parts
    if not parts or path.startswith("/") or any(p in ("..", ".") or re.search(r'[<>:"|?*\\\x00-\x1f]', p) for p in parts):
        raise DawError("pack_invalid", "The list of instruments is damaged.", "Reinstall CLI DAW.", BLOCKED)
    return folder / source / Path(*parts)


def fingerprint(data: bytes) -> str:
    """The name Git gives to a file with this content."""
    return hashlib.sha1(b"blob %d\0" % len(data) + data, usedforsecurity=False).hexdigest()


def _fetch(url: str, size: int) -> bytes:
    with urllib.request.urlopen(url, timeout=60) as response:  # noqa: S310 (always HOST)
        if not response.geturl().startswith(HOST + "/"):
            raise DawError("download_failed", "The download was sent to another site.", "Nothing was saved.", BLOCKED)
        data = response.read(size + 1)
        if len(data) < int(response.headers.get("Content-Length") or 0):
            raise ConnectionError("The connection ended early.")
        return data


def missing(folder: Path) -> list[tuple[str, Path, int, str]]:
    """What is still to be downloaded: address, file, size and fingerprint."""
    return [(f"{HOST}/{source['repo']}/{source['commit']}/{urllib.parse.quote(path)}", target, size, digest)
            for source in pack()["sources"] for path, size, digest in source["files"]
            if not ((target := _target(folder, source["id"], path)).is_file() and target.stat().st_size == size)]


def place_maps(folder: Path, *, only_present: bool = False) -> None:
    """Put our own maps next to the recordings they play. `only_present` leaves out instruments that were not downloaded yet."""
    for source in pack()["sources"]:
        if only_present and not _target(folder, source["id"], "x").parent.is_dir():
            continue
        for name in (i["map"] for i in source["instruments"] if "map" in i):
            target, data = _target(folder, source["id"], name), (Path(__file__).parent / "maps" / name).read_bytes()
            if target.is_file() and target.read_bytes() == data:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            staged = staging_name(target)
            try:
                staged.write_bytes(data)
                staged.replace(target)
            finally:
                staged.unlink(missing_ok=True)


def drop_damaged() -> int:
    """Remove our downloads whose content has changed, so that the next setup fetches them again. Returns how many."""
    folder = root()
    if not folder:
        return 0

    def bad(item: tuple[Path, int, str]) -> bool:
        path, size, digest = item
        return path.is_file() and (path.stat().st_size != size or fingerprint(path.read_bytes()) != digest)
    files = [(_target(folder, s["id"], path), size, digest) for s in pack()["sources"] for path, size, digest in s["files"]]
    with ThreadPoolExecutor(4) as pool:
        damaged = [f[0] for f, wrong in zip(files, pool.map(bad, files)) if wrong]
    for path in damaged:
        path.unlink()
    return len(damaged)


def install(dest: Path | None = None, *, say: Callable[[str], None] = lambda _: None, workers: int = 8,
            fetch: Callable[[str, int], bytes] = _fetch, progress: Callable[[int, int], None] = lambda done, total: None) -> dict[str, Any]:
    """Download what is missing. Running it again continues where it stopped."""
    folder = Path(plan(dest)["folder"])
    if folder.exists():
        sfizz.sound_folder(folder)
    jobs = missing(folder)
    folder.mkdir(parents=True, exist_ok=True)
    needed = sum(j[2] for j in jobs)
    if shutil.disk_usage(folder).free < needed * 1.05 + 100_000_000:
        raise DawError("disk_full", f"The instruments need {needed / 1e9:.1f} GB free on {folder.anchor}",
                       "Free some space, or choose another folder with --dest.", IO)

    def get(job: tuple[str, Path, int, str]) -> int:
        url, target, size, digest = job
        data = patiently(lambda: fetch(url, size))
        if len(data) != size or fingerprint(data) != digest:
            raise DawError("hash_mismatch", f"{target.name} is not the file that was reviewed.",
                           "It was not saved. The publisher may have changed it.", BLOCKED)
        target.parent.mkdir(parents=True, exist_ok=True)
        staged = staging_name(target)
        try:
            staged.write_bytes(data)
            staged.replace(target)
        finally:
            staged.unlink(missing_ok=True)
        return size

    done, shown = 0, 0
    pool = ThreadPoolExecutor(workers)
    try:
        for size in pool.map(get, jobs):
            done += size
            progress(done, needed)
            if done * 20 // max(1, needed) > shown:
                shown = done * 20 // needed
                say(f"Downloaded {done / 1e6:.0f} of {needed / 1e6:.0f} MB.")
    finally:
        pool.shutdown(cancel_futures=True)
    place_maps(folder)
    save_own_json(_setting(), {"folder": str(folder)})
    return {"folder": str(folder), "downloaded_files": len(jobs), "downloaded_bytes": needed}


# Using them

def instruments() -> list[dict[str, Any]]:
    """Installed instruments, with their full paths."""
    folder = root()
    if not folder:
        return []
    found = [{**i, "id": f"{s['id']}/{i['file']}", "license": s["license"], "source": s["title"],
              **({"credit": s["credit"]} if "credit" in s else {}),
              "path": _target(folder, s["id"], i["file"])} for s in pack()["sources"] for i in s["instruments"]]
    found += [{**i, "id": f"{own.FOLDER}/{i['file']}", "path": _target(folder, own.FOLDER, i["file"])} for i in own.load()]
    return [i for i in found if i["path"].is_file()]


def find_file(song_name: str, wanted: dict[str, Any]) -> Path:
    """The installed file for an instrument that a song uses, checked against what the song recorded."""
    found = next((i for i in instruments() if i["id"] == wanted["id"]), None)
    if not found:
        raise DawError("recorded_missing", f"'{song_name}' plays the recorded instrument '{wanted['name']}', which is not installed.",
                       "Install the recorded instruments with 'daw recorded install', or add your own again with 'daw recorded add'.", BLOCKED)
    if sha256(found["path"]) != wanted["sha256"]:
        raise DawError("file_changed", f"The recorded instrument '{wanted['name']}' has changed since the song was made.",
                       "Delete its file and run 'daw recorded install' to get the original back.", IO)
    return found["path"]


def lookup(name: str) -> dict[str, Any]:
    """Find an installed instrument by its ID or its name."""
    known = instruments()
    if not known:
        raise DawError("recorded_missing", "The recorded instruments are not installed.",
                       "See what they are with 'daw recorded plan', then use 'daw recorded install'.", BLOCKED)
    found = [i for i in known if name == i["id"] or name.lower() == i["name"].lower()]
    if not found:
        raise DawError("not_found", f"There is no recorded instrument named '{name}'.", "List them with 'daw recorded list'.")
    return found[0]
