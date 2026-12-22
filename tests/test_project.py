"""Saving, history and recovery (milestones 2.1 and 2.2)."""

import copy
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from cli_daw import edit
from cli_daw import project as projects
from cli_daw.errors import DawError
from cli_daw.project import Project


def simple(**changes):
    return {**edit.new_song("test"), **changes}


def renamed(project, name):
    return {**copy.deepcopy(project.song), "name": name}


def snapshot(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in root.rglob("*") if p.is_file() and p.name != ".lock"}


def failing(code, function, *args, **options):
    with pytest.raises(DawError) as e:
        function(*args, **options)
    assert e.value.code == code, e.value.message
    return e.value


def test_save_and_reopen(project):
    made = project(simple())
    made.commit(renamed(made, "renamed"), "Rename")
    again = Project.open(made.root)
    assert again.song == made.song and again.head["revision"] == 2 and again.song["name"] == "renamed"


KILL = """
import copy, os, sys
from pathlib import Path
from cli_daw import files, project
p = project.Project.open(Path(sys.argv[1]))
calls = 0
def dying(real):
    def run(*args):
        global calls
        calls += 1
        if calls == int(sys.argv[2]):
            os._exit(9)
        return real(*args)
    return run
os.fsync, os.rename, os.replace = dying(os.fsync), dying(os.rename), dying(os.replace)
p.commit({**copy.deepcopy(p.song), "name": "new"}, "Rename")
"""


@pytest.mark.parametrize("step", [1, 2, 3, 4])
def test_killed_while_saving_keeps_the_last_version(project, step):
    """Steps: flush the history file, name it, flush project.json, replace it."""
    made = project(simple())
    done = subprocess.run([sys.executable, "-c", KILL, str(made.root), str(step)], env=os.environ)
    assert done.returncode == 9
    again = Project.open(made.root)
    assert again.song == made.song and again.head == made.head
    again.commit(renamed(again, "after"), "Rename")  # the project still works
    assert Project.open(made.root).song["name"] == "after"


def test_kill_script_reaches_the_end(project):
    made = project(simple())
    assert subprocess.run([sys.executable, "-c", KILL, str(made.root), "5"], env=os.environ).returncode == 0
    assert Project.open(made.root).song["name"] == "new"


def test_full_disk_keeps_the_last_version(project, monkeypatch):
    made = project(simple())
    before = snapshot(made.root)

    def full(_):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(os, "fsync", full)
    error = failing("disk_full", made.commit, renamed(made, "x"), "Rename")
    assert "unchanged" in error.hint and snapshot(made.root) == before


def test_stale_and_concurrent_saves_are_refused(project):
    made = project(simple())
    other = Project.open(made.root)
    other.commit(renamed(other, "theirs"), "Rename")
    failing("stale_revision", made.commit, renamed(made, "mine"), "Rename")
    with other.lock():
        failing("project_busy", other.commit, renamed(other, "again"), "Rename")
    assert Project.open(made.root).song["name"] == "theirs"


def test_undo_and_redo_walk_the_whole_history(project):
    made = project(simple(name="0"))
    for i in "123":
        made.commit(renamed(made, i), f"Name {i}")
    seen = []
    for _ in range(3):
        made.undo()
        seen.append(made.song["name"])
    failing("nothing_to_undo", made.undo)
    for _ in range(3):
        made.redo()
        seen.append(made.song["name"])
    failing("nothing_to_redo", made.redo)
    assert seen == ["2", "1", "0", "1", "2", "3"]
    made.undo()
    made.commit(renamed(made, "new"), "Name new")
    failing("nothing_to_redo", made.redo)
    made.undo()
    assert made.song["name"] == "2"


def test_damaged_project_can_be_recovered(project, daw):
    made = project(simple(name="good"))
    made.commit(renamed(made, "later"), "Rename")
    (made.root / "project.json").write_bytes(b'{"saved": ')
    failing("project_damaged", Project.open, made.root)
    code, out = daw("recover", made.root)
    assert code == 0 and [v["usable"] for v in out["result"]["versions"]] == [True, True]
    assert daw("recover", made.root, "--revision", 2)[0] == 0
    assert Project.open(made.root).song["name"] == "later"
    assert [p.read_bytes() for p in (made.root / "history").glob("replaced-*")] == [b'{"saved": ']


def test_damaged_history_is_reported_not_used(project, daw):
    made = project(simple())
    made.commit(renamed(made, "x"), "Rename")
    old = made.root / "history" / made.history()[1]["snapshot"]
    old.write_bytes(old.read_bytes().replace(b'"seed":0', b'"seed":1'))
    assert [v["usable"] for v in made.history()] == [True, False]
    assert daw("recover", made.root, "--revision", 1)[1]["error"]["code"] == "revision_missing"
    failing("revision_damaged", made.undo)


def test_outside_edits_are_noticed_and_can_be_applied(project, daw, tmp_path):
    made = project(simple())
    data = json.loads((made.root / "project.json").read_text("utf-8"))
    data["name"] = "by hand"
    (tmp_path / "edited.json").write_text(json.dumps(data))
    (made.root / "project.json").write_text(json.dumps(data))
    failing("project_modified", Project.open, made.root)
    daw("recover", made.root, "--revision", 1)
    assert daw("apply", made.root, tmp_path / "edited.json")[0] == 0
    assert Project.open(made.root).song["name"] == "by hand"


def test_newer_format_is_left_alone(project, monkeypatch):
    made = project(simple())
    monkeypatch.setattr(projects, "SCHEMA_VERSION", 0)
    before = snapshot(made.root)
    failing("project_too_new", Project.open, made.root)
    assert snapshot(made.root) == before


def test_older_format_is_upgraded_on_the_next_save(project, monkeypatch):
    made = project(simple())
    before = snapshot(made.root)
    monkeypatch.setattr(projects, "SCHEMA_VERSION", 2)
    monkeypatch.setattr(projects.songs, "validate", lambda song: None)
    monkeypatch.setitem(projects.MIGRATIONS, 1, lambda s: {**s, "schema_version": 2, "name": "upgraded"})
    opened = Project.open(made.root)
    assert opened.song["name"] == "upgraded" and snapshot(made.root) == before
    opened.commit(opened.song, "Upgrade")
    assert Project.open(made.root).song["schema_version"] == 2
    assert opened.record(opened.history()[1]["snapshot"])["project"]["schema_version"] == 1


def test_unsafe_project_folders(tmp_path, monkeypatch):
    for bad in (Path(tmp_path.anchor), Path.home(), Path.home() / "Documents", Path(os.environ["SYSTEMROOT"]) / "x",
                Path(os.environ["PROGRAMFILES"]) / "x"):
        failing("path_unsafe", Project, bad)
    (tmp_path / "used").mkdir()
    (tmp_path / "used" / "mine.txt").write_text("mine")
    failing("output_exists", Project.create, tmp_path / "used", simple())
    assert [p.name for p in (tmp_path / "used").iterdir()] == ["mine.txt"]


@pytest.mark.parametrize("path", ["../secret.wav", "assets/../../secret.wav", "C:/secret.wav", "assets\\..\\x", "/x",
                                  "assets/a:stream", "assets/NUL", "//server/share/x", "project.json"])
def test_paths_cannot_leave_the_project(project, tmp_path, path):
    (tmp_path / "secret.wav").write_text("secret")
    made = project(simple())
    song = copy.deepcopy(made.song)
    song["assets"]["a"] = {"file": path, "sha256": "0" * 64, "frames": 1, "sample_rate": 48000, "channels": 1,
                           "origin": {"category": "user-authored"}}
    failing("path_unsafe", made.commit, song, "Escape")


def test_links_inside_a_project_are_refused(project, tmp_path):
    made = project(simple())
    outside = tmp_path / "outside"
    outside.mkdir()
    (made.root / "assets").rmdir()
    subprocess.run(["cmd", "/c", "mklink", "/J", str(made.root / "assets"), str(outside)], check=True, capture_output=True)
    failing("path_unsafe", made.add_file, "assets", b"data", ".wav")
    assert list(outside.iterdir()) == []


def test_backup_is_complete_and_independent(project, tmp_path):
    made = project(simple())
    file, digest = made.add_file("assets", b"RIFF", ".wav")
    before = snapshot(made.root)
    copied = Project.open(made.backup(tmp_path / "backup"))
    assert copied.checked(file, digest).read_bytes() == b"RIFF"
    copied.commit(renamed(copied, "copy"), "Rename")
    assert snapshot(made.root) == before
    failing("output_exists", made.backup, tmp_path / "backup")
    failing("output_exists", made.backup, made.root / "inside")


def test_changed_project_file_is_noticed(project):
    made = project(simple())
    file, digest = made.add_file("assets", b"original", ".wav")
    (made.root / file).write_bytes(b"different")
    failing("file_changed", made.checked, file, digest)


@pytest.mark.parametrize("content", ["", "[]", "{", '{"schema_version": NaN}', "[" * 100_000, "\x00", '"x"'])
def test_damaged_song_files(daw, tmp_path, content):
    (tmp_path / "bad.json").write_text(content)
    code, out = daw("init", tmp_path / "p", "--from", tmp_path / "bad.json")
    assert code == 3 and out["status"] == "failure" and not (tmp_path / "p").exists()
