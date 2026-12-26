"""Everything that songs need beyond the program itself: free synths, recorded instruments, and the list of measured sounds.

It is one step that the user starts and agrees to, because it downloads a lot. Each file comes from its maker, at a fixed version, and
is compared with a fingerprint from our review. An AI app cannot start it.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from collections.abc import Callable
from importlib import resources
from pathlib import Path
from typing import Any

from . import bootstrap, recorded, sfizz, sounds, surge, vcse
from .catalog import Catalog
from .errors import BLOCKED, IO, DawError
from .files import app_folder, app_home, save_own_json, sha256

PACK = "music"
CARRIED = ("sfizz.vst3", "Airwindows Consolidated.vst3")  # small free plugins that come inside the package


def ready() -> bool:
    try:
        have = {c["name"] for e in Catalog().plugins.values() if e["status"] == "ready" for c in e.get("classes", [])}
    except DawError:
        return False
    return {surge.PLUGIN_NAME, sfizz.PLUGIN_NAME} <= have and bool(sounds.load(required=False)["sounds"])


def complete() -> bool:
    """Whether nothing is left to download. After an update, songs can be ready while newer instruments are still missing."""
    return ready() and not plan()["download_bytes"]


def _shipped() -> tuple[str, dict[str, Any]]:
    data = resources.files("cli_daw").joinpath("packs/measured.json").read_bytes()
    return hashlib.sha256(data).hexdigest()[:16], json.loads(data)


def renew() -> bool:
    """After an update of the program, bring what is known about its sounds up to date. Without this, songs would pass over new presets."""
    if sounds.load(required=False).get("shipped") == _shipped()[0]:
        return False
    vcse.ready()
    restore({i["id"]: Path(i["folder"]) for i in bootstrap.make_plan(PACK)["items"]})
    return True


def need() -> None:
    if app_folder() and started():  # a copy that runs from its source code measures for itself
        renew()
    if not ready():
        raise DawError("music_not_installed", "Songs need free instruments that are not installed yet.",
                       "The user can add them once, from the Start menu: CLI DAW, then 'Add more sounds' (about 5.4 GB). In a terminal: daw music.", BLOCKED)


def plan() -> dict[str, Any]:
    items, played = bootstrap.make_plan(PACK), recorded.plan()
    missing = [i for i in items["items"] if not i["installed"]]
    return {"plugins": items, "recorded": played, "download_bytes": sum(i["download_bytes"] for i in missing) + sum(j[2] for j in recorded.missing(Path(played["folder"])))}


def whole_size(plan: dict[str, Any]) -> int:
    """Everything that songs need, also what is here already."""
    return sum(i["download_bytes"] for i in plan["plugins"]["items"]) + sum(s["bytes"] for s in plan["recorded"]["sources"])


def presets() -> tuple[int, int]:
    """How many synth sounds come with the music, and by how many makers. Each is marked CC0 in its own file."""
    shipped = json.loads(resources.files("cli_daw").joinpath("packs/measured.json").read_text(encoding="utf-8"))["sounds"].values()
    found = [s["license"] for s in shipped if s["file"].startswith("ob-xf-patches:") and s["license"].startswith("CC0")]
    return len(found), len(set(found))


def install(say: Callable[[str], None] = lambda _: None, progress: Callable[[int, int], None] = lambda done, total: None) -> dict[str, Any]:
    """Can be run again at any time. It continues where it stopped."""
    items = bootstrap.make_plan(PACK)
    app_home().mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(app_home()).free < (space := plan()["download_bytes"] + 1_500_000_000):
        raise DawError("disk_full", f"This needs {space / 1e9:.0f} GB free on {app_home().absolute().anchor}", "Free some space and try again.", IO)
    whole, before, last = max(1, plan()["download_bytes"]), 0, 0

    def add(now: int, _: int) -> None:
        """Several downloads after each other, as one."""
        nonlocal before, last
        if now < last:
            before += last
        last = now
        progress(min(before + now, whole), whole)
    say("Synths...")
    done = bootstrap.apply(items, [i["id"] for i in items["items"]], add)
    before, last = max(before + last, whole - plan()["download_bytes"]), 0  # what an earlier, stopped run had already fetched counts as well
    _carried()
    vcse.ready()
    say("Recorded instruments. This is the large part, and can take a while...")
    recorded.install(say=say, progress=add)
    say("Checking the instruments...")
    count = restore({i["id"]: Path(i["folder"]) for i in items["items"]})
    if not ready():
        broken = [p for d in done for p in d["plugins"] if p["status"] != "ready"]
        raise DawError("music_incomplete", "Some instruments could not be started." + "".join(f" {p['name']}: {p['reason']}" for p in broken), "Run 'daw music' again, or 'daw doctor' for details.")
    return {"sounds": count, "folder": str(app_home())}


def started() -> bool:
    """Whether the user has ever agreed to this download."""
    return bool(recorded.root()) or any(i["installed"] for i in bootstrap.make_plan(PACK)["items"])


def mend() -> dict[str, list[str]]:
    """Check every downloaded file, and repair the lists. What must be downloaded again is left to the user."""
    if not started():
        return {"mended": [], "needs": []}
    damaged = recorded.drop_damaged()
    if size := plan()["download_bytes"]:
        return {"mended": [], "needs": [f"{f'{damaged} instrument files were damaged. ' if damaged else ''}Instruments are missing. Open 'Add more sounds' in the Start menu to download them again ({max(1, size / 1e6):.0f} MB)."]}
    was_ready = ready()
    try:
        install()
    except DawError as e:
        return {"mended": [], "needs": [f"Songs: {e.message} {e.hint}"]}
    return {"mended": [] if was_ready else ["Songs work again"], "needs": []}


def _carried() -> None:
    """The plugins inside the package are as trusted as the program they came with, and still run confined."""
    app = app_folder()
    catalog = Catalog()
    for name in CARRIED:
        path = app / "plugins" / name if app else None
        known = [e for e in catalog.plugins.values() if e["status"] == "ready" and e["name"] == name.removesuffix(".vst3")]
        if path and path.exists() and not known:
            catalog.approve(path)


def restore(folders: dict[str, Path]) -> int:
    """Fill the sound library with what was measured before the program was published. The user's own sounds stay, and our own
    presets and maps that were changed since are known by their new version only."""
    if recorded.root():
        recorded.place_maps(recorded.root(), only_present=True)
    stamp, shipped = _shipped()
    places = {**folders, "recorded": recorded.root(), "instruments": vcse.FOLDER}
    result = {}
    for digest, sound in shipped["sounds"].items():
        place, _, name = sound["file"].partition(":")
        folder = places.get(place)
        path = folder / name if folder else None
        if path and path.is_file():
            result[digest] = {**sound, "file": str(path)}
    mine = {k: s for k, s in sounds.load(required=False)["sounds"].items()
            if k in result or "recorded" not in s and (s.get("synth") != vcse.PLUGIN_NAME or Path(s["file"]).is_file() and sha256(Path(s["file"])) == k)}
    save_own_json(sounds.index_path(), {"version": shipped["version"], "shipped": stamp, "sounds": {**mine, **result}})
    return len(result)


def remove() -> float:
    """Delete what this module downloaded, and nothing that the user added. Returns gigabytes."""
    gone = 0
    folders = [Path(i["folder"]) for i in bootstrap.make_plan(PACK)["items"] if (Path(i["folder"]) / bootstrap.RECEIPT).is_file()]
    if (played := recorded.root()) and played.is_relative_to(app_home()):
        folders += [played / s["id"] for s in recorded.pack()["sources"] if (played / s["id"]).is_dir()]
    for folder in folders:
        gone += sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())
        shutil.rmtree(folder, ignore_errors=True)
    return gone / 1e9
