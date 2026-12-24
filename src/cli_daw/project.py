"""Projects on disk: immutable revisions, one writer at a time, and recovery.

Every save writes a complete revision to history/ first and replaces project.json last.
An interrupted save therefore leaves the previous version in place.
"""

from __future__ import annotations

import copy
import hashlib
import json
import msvcrt
import os
import shutil
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import song as songs
from .errors import BLOCKED, IO, DawError
from .files import app_home, promote, save_own_json, sha256, staging_name
from .paths import check_root, is_link, managed
from .song import SCHEMA_VERSION, Song

FILE = "project.json"
MAX_BYTES = 128 * 1024 * 1024
FOLDERS = ("history", "assets", "plugin-state", "renders")
# Upgrades from an older format: version -> function returning the next version.
MIGRATIONS: dict[int, Callable[[Song], Song]] = {}


def _refuse(value: str) -> None:
    raise ValueError(f"{value} is not allowed")


def read_json(path: Path) -> Any:
    try:
        if path.stat().st_size > MAX_BYTES:
            raise DawError("too_large", f"{path.name} is too large.")
        return json.loads(path.read_text(encoding="utf-8"), parse_constant=_refuse)
    except FileNotFoundError:
        raise DawError("file_missing", f"{path} does not exist.", "Check the name.", IO) from None
    except (OSError, ValueError, RecursionError) as e:
        raise DawError("file_damaged", f"{path.name} is damaged or is not a JSON file.") from e


def _dump(data: Any) -> bytes:
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


@contextmanager
def _disk_errors() -> Iterator[None]:
    try:
        yield
    except OSError as e:
        full = e.errno == 28 or getattr(e, "winerror", 0) in (39, 112)
        raise DawError("disk_full" if full else "write_failed",
                       "The disk is full." if full else "The project could not be saved.",
                       "Your last saved version is unchanged. "
                       + ("Free some space and try again." if full else "Check that you can write to its folder."),
                       IO) from e


def _made_here_path() -> Path:
    return app_home() / "made-here.txt"


def _made_here() -> set[str]:
    try:
        return set(_made_here_path().read_text(encoding="ascii").split())
    except (OSError, UnicodeDecodeError):
        return set()


def _remember_ours(digest: str) -> None:
    app_home().mkdir(parents=True, exist_ok=True)
    with _made_here_path().open("a", encoding="ascii") as f:
        f.write(digest + "\n")


class Project:
    FILE = FILE

    @staticmethod
    def check(song: Song) -> None:
        """Refuse a document that cannot be rendered as written. Sound effects have a check of their own."""
        songs.validate(song)

    def __init__(self, root: Path):
        self.root = check_root(root)
        self.song: Song = {}
        self.head: dict[str, Any] = {}  # revision number and snapshot name

    # Opening

    @classmethod
    def create(cls, root: Path, song: Song) -> Project:
        project = cls(root)
        if project.root.exists() and any(project.root.iterdir()):
            raise DawError("output_exists", f"{project.root} is not empty.", "Choose a new folder.", IO)
        project.check(song)
        with _disk_errors():
            for folder in FOLDERS:
                (project.root / folder).mkdir(parents=True, exist_ok=True)
        project._save(song, "Create the project", None, None, [], first=True)
        return project

    @classmethod
    def open(cls, root: Path) -> Project:
        """Read a project. Loads no plugins and follows no outside references."""
        project = cls(root)
        project.song, project.head = project._read_head()
        project.check(project.song)
        return project

    def _read_head(self) -> tuple[Song, dict[str, Any]]:
        path = managed(self.root, self.FILE)
        if not path.is_file():
            raise DawError("project_missing", f"There is no project at {self.root}.",
                           "Create one with 'daw init'.", IO)
        fix = f"See what can be restored with 'daw recover \"{self.root}\"'."
        try:
            data = read_json(path)
            head = data.pop("saved")
            record = self.record(head["snapshot"])
            version = data["schema_version"]
        except (DawError, KeyError, TypeError, AttributeError) as e:
            raise DawError("project_damaged", "The project file cannot be read.", fix, IO) from e
        if not isinstance(version, int) or version > SCHEMA_VERSION:
            raise DawError("project_too_new", "This project was made by a newer version of CLI DAW.",
                           "Update CLI DAW. The project was not changed.", BLOCKED)
        if data != record["project"] or head["revision"] != record["revision"]:
            raise DawError("project_modified", "project.json was changed outside CLI DAW.",
                           "To use your edited file, pass a copy to 'daw apply'. " + fix, IO)
        while version < SCHEMA_VERSION:  # kept in memory until the next save
            data = MIGRATIONS[version](copy.deepcopy(data))
            version = data["schema_version"]
        return data, head

    def record(self, name: str) -> dict[str, Any]:
        """Read one saved revision and check it against the hash in its name."""
        path = managed(self.root, f"history/{name}")
        try:
            data = path.read_bytes()
        except OSError as e:
            raise DawError("revision_missing", f"The saved version {name} cannot be read.", "", IO) from e
        if hashlib.sha256(data).hexdigest()[:16] != path.stem.partition("-")[2]:
            raise DawError("revision_damaged", f"The saved version {name} is damaged.", "", IO)
        return json.loads(data)

    # Who made it

    def ours(self, snapshot: str | None = None) -> bool:
        """Whether every step of this project was saved on this computer. A project from someone else can claim anything about itself."""
        try:
            return sha256(managed(self.root, f"history/{snapshot or self.head['snapshot']}")) in _made_here()
        except (DawError, OSError):
            return False

    def trust(self) -> None:
        """Treat this project as made here, because the user says so."""
        _remember_ours(sha256(managed(self.root, f"history/{self.head['snapshot']}")))

    # Saving

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Only one program may change a project at a time. Windows frees the lock after a crash."""
        with _disk_errors():
            handle = managed(self.root, ".lock").open("a+b")
        with handle:
            handle.seek(0)
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                raise DawError("project_busy", "Another command is changing this project.",
                               "Wait for it to finish and try again.", BLOCKED) from None
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

    def commit(self, song: Song, action: str, *, restores: str | None = None,
               redo: list[str] | None = None, unlock: bool = False) -> int:
        """Save a new revision, unless someone else saved one since this project was opened."""
        self.check(song)
        if song["project_id"] != self.song["project_id"]:
            raise DawError("project_mismatch", "That song belongs to a different project.")
        if not unlock:
            for item in self.song.get("locks", []):
                if songs.locked_view(song, item) != songs.locked_view(self.song, item):
                    raise DawError("locked", f"'{item}' is locked, and this would change it.",
                                   f"Unlock it first with 'daw unlock PROJECT {item}'.", BLOCKED)
        self._save(song, action, self.head["snapshot"], restores, redo or [])
        return self.head["revision"]

    def _save(self, song: Song, action: str, parent: str | None, restores: str | None, redo: list[str],
              first: bool = False, force: bool = False) -> None:
        with self.lock(), _disk_errors():
            if first and (self.root / self.FILE).exists():
                raise DawError("output_exists", "A project already exists there.", "", IO)
            if not first and not force and self._read_head()[1] != self.head:
                raise DawError("stale_revision", "The project was changed by another command.",
                               "Nothing was saved. Run the command again to use the latest version.", BLOCKED)
            ours = first or bool(parent) and self.ours(parent)
            numbers = [int(p.name[:6]) for p in (self.root / "history").glob("[0-9]*.json")]
            revision = max(numbers, default=0) + 1
            body = _dump({"schema_version": 1, "revision": revision, "parent": parent, "restores": restores,
                          "redo": redo, "action": action,
                          "created": datetime.now(UTC).isoformat(timespec="seconds"), "project": song})
            name = f"{revision:06}-{hashlib.sha256(body).hexdigest()[:16]}.json"
            self._write_new(managed(self.root, f"history/{name}"), body)
            if ours:
                _remember_ours(hashlib.sha256(body).hexdigest())
            head = {"revision": revision, "snapshot": name}
            save_own_json(managed(self.root, self.FILE), {"saved": head, **song})
        self.song, self.head = copy.deepcopy(song), head

    @staticmethod
    def _write_new(path: Path, data: bytes) -> None:
        staged = staging_name(path)
        try:
            with staged.open("xb") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
            promote(staged, path)
        finally:
            staged.unlink(missing_ok=True)

    def add_file(self, folder: str, data: bytes, suffix: str) -> tuple[str, str]:
        """Store content under its own hash. Returns its path in the project and the hash."""
        digest = hashlib.sha256(data).hexdigest()
        relative = f"{folder}/{digest[:32]}{suffix}"
        path = managed(self.root, relative)
        with _disk_errors():
            path.parent.mkdir(exist_ok=True)
            if not path.exists():
                self._write_new(path, data)
        if sha256(path) != digest:
            raise DawError("file_damaged", f"{relative} in the project is damaged.", "Restore it from a backup.", IO)
        return relative, digest

    # Files the song needs

    def files(self) -> dict[str, str]:
        """Every file this revision depends on, with its expected hash."""
        needed = {a["file"]: a["sha256"] for a in self.song.get("assets", {}).values()}
        for node in [*self.song["tracks"], *self.song["buses"]]:
            for plugin in [node.get("instrument"), *node.get("inserts", [])]:
                if plugin and "state" in plugin:
                    needed[plugin["state"]["file"]] = plugin["state"]["sha256"]
        return needed

    def checked(self, relative: str, expected: str) -> Path:
        path = managed(self.root, relative)
        if not path.is_file():
            raise DawError("file_missing", f"The project is missing {relative}.", "Restore it from a backup.", IO)
        if sha256(path) != expected:
            raise DawError("file_changed", f"{relative} changed since it was added to the project.",
                           "Restore it from a backup, or add it again.", IO)
        return path

    # History

    def history(self) -> list[dict[str, Any]]:
        """All saved versions, newest first, including damaged and unfinished ones."""
        try:
            current = read_json(managed(self.root, self.FILE))["saved"]["snapshot"]
        except (DawError, KeyError, TypeError):
            current = None
        result = []
        for path in sorted((self.root / "history").glob("[0-9]*.json"), reverse=True):
            item: dict[str, Any] = {"snapshot": path.name, "revision": int(path.name[:6]),
                                    "current": path.name == current, "usable": True}
            try:
                record = self.record(path.name)
                item.update(action=record["action"], created=record["created"])
                self.check(record["project"])
            except (DawError, ValueError, KeyError) as e:
                item.update(usable=False, problem=getattr(e, "message", "It cannot be read."))
            result.append(item)
        return result

    def undo(self) -> str:
        record = self.record(self.head["snapshot"])
        shown = record["restores"] or self.head["snapshot"]
        target = self.record(shown)["parent"]
        if not target:
            raise DawError("nothing_to_undo", "There is nothing to undo.")
        undone = self.record(shown)["action"]
        # A restored version stands for the original one, so undo keeps walking back.
        target = self.record(target)["restores"] or target
        self.commit(self.record(target)["project"], f"Undo: {undone}", restores=target,
                    redo=[shown, *record["redo"]], unlock=True)
        return undone

    def redo(self) -> str:
        waiting = self.record(self.head["snapshot"])["redo"]
        if not waiting:
            raise DawError("nothing_to_redo", "There is nothing to redo.")
        again = self.record(waiting[0])
        self.commit(again["project"], f"Redo: {again['action']}", restores=waiting[0], redo=waiting[1:],
                    unlock=True)
        return again["action"]

    def restore(self, revision: int) -> int:
        """Bring back an old version as a new revision. Works on a damaged project too."""
        matches = [h for h in self.history() if h["revision"] == revision]
        usable = [h for h in matches if h["usable"]]
        if not usable:
            raise DawError("revision_missing", f"Version {revision} cannot be restored.",
                           "Run 'daw recover PROJECT' to see which ones can.", IO)
        name = usable[0]["snapshot"]
        parent = name
        with _disk_errors():
            damaged = managed(self.root, self.FILE)
            if damaged.exists():
                try:
                    parent = self._read_head()[1]["snapshot"]
                except DawError:
                    stamp = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
                    shutil.copyfile(damaged, managed(self.root, f"history/replaced-{stamp}-{uuid.uuid4().hex[:6]}.json"))
        self._save(self.record(name)["project"], f"Restore version {revision}", parent, None, [], force=True)
        return self.head["revision"]

    def backup(self, target: Path) -> Path:
        """Copy the project to a new folder and check every file in the copy."""
        target = check_root(target)
        if target.exists() or target.is_relative_to(self.root):
            raise DawError("output_exists", f"{target} cannot be used for a backup.",
                           "Choose a new folder outside the project.", IO)
        staged = staging_name(target)
        try:
            with self.lock(), _disk_errors():
                staged.mkdir(parents=True)
                shutil.copyfile(managed(self.root, self.FILE), staged / self.FILE)
                for folder in ("history", "assets", "plugin-state"):
                    source = managed(self.root, folder)
                    (staged / folder).mkdir()
                    for file in source.iterdir() if source.is_dir() else []:
                        if file.is_file() and not is_link(file) and not file.name.endswith(".partial"):
                            shutil.copyfile(file, staged / folder / file.name)
                            if sha256(file) != sha256(staged / folder / file.name):
                                raise DawError("write_failed", "The backup does not match the project.", "", IO)
                (staged / "renders").mkdir()
            copied = type(self).open(staged)
            for name, digest in copied.files().items():
                copied.checked(name, digest)
            (staged / ".lock").unlink(missing_ok=True)
            promote(staged, target)
        finally:
            if staged.exists():
                shutil.rmtree(staged)  # our own unfinished copy
        return target


def edited_outside(path: Path) -> Song:
    """Read a song the user wrote or edited by hand."""
    data = read_json(path)
    if isinstance(data, dict):
        data.pop("saved", None)
    songs.check_shape(data)
    return data
