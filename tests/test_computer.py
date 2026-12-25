"""Looking at a computer before anything is installed: what is found, and that nothing is changed or started."""

import shutil
import subprocess
import sys
from collections import namedtuple
from pathlib import Path

import pytest

from cli_daw import computer, connect, install, music_setup


@pytest.fixture(autouse=True)
def quiet(monkeypatch):
    def never(*_, **__):
        raise AssertionError("looking must not start anything")
    monkeypatch.setattr(subprocess, "Popen", never)
    monkeypatch.setattr(connect, "apps", lambda: {"claude": {"name": "Claude Desktop"}})
    monkeypatch.setattr(music_setup, "ready", lambda: False)
    monkeypatch.setattr(music_setup, "plan", lambda: {"download_bytes": 1_000_000_000, "plugins": {"items": [{"download_bytes": 500_000_000}]},
                                                      "recorded": {"sources": [{"bytes": 3_500_000_000}]}})


def unpack(folder, *names):
    for name in names:
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"not a program")


def test_godot_is_found_where_people_unpack_it(tmp_path):
    unpack(tmp_path, "Godot_v4.2.2-stable_win64.exe", "Godot_v4.6-stable_win64.exe/Godot_v4.6-stable_win64.exe", "Godot_v4.6-stable_win64.exe/Godot_v4.6-stable_win64_console.exe",
           "Godot_v4.9-beta2_win64.exe", "Godot_v3.5.1-stable_win64.exe", "godot-notes.txt", "Game.exe", "deep/er/Godot_v4.5-stable_win64.exe")
    found = computer.godots([tmp_path, tmp_path / "missing"], [])
    assert [(g["version"], g["preview"]) for g in found] == [((4, 6, 0), False), ((4, 2, 2), False), ((3, 5, 1), False), ((4, 9, 0), True)]


def test_a_start_menu_entry_leads_to_godot(tmp_path):
    unpack(tmp_path, "far/away/Godot_v4.4.1-stable_win64.exe")
    menu, target = tmp_path / "menu", tmp_path / "far/away/Godot_v4.4.1-stable_win64.exe"
    menu.mkdir()
    install.link(menu / "Godot Engine.lnk", target, "", target.parent)
    (menu / "Godot broken.lnk").write_bytes(b"\xff\x00garbage")
    assert [g["version"] for g in computer.godots([], [menu])] == [(4, 4, 1)]


def test_looking_stays_near_the_surface(tmp_path):
    """A desktop can hold a hundred thousand files. Only its first two levels are read."""
    unpack(tmp_path, "work/a/b/Godot_v4.6-stable_win64.exe", "godot-games/one/two/Godot_v4.6-stable_win64.exe")
    (tmp_path / "work/a/Godot.lnk").write_bytes(b"C:\\Godot_v4.6-stable_win64.exe")
    assert computer.godots([tmp_path], [tmp_path]) == []


def test_the_version_is_read_from_the_program_itself():
    assert computer.version_of(Path(sys.base_prefix) / "python.exe")[:2] == sys.version_info[:2]
    assert computer.version_of(Path(__file__)) == () == computer.version_of(Path("nowhere.exe"))


def line(name, dest):
    return next(x for x in computer.look(dest) if x["name"] == name)


@pytest.mark.parametrize("versions,state,says", [
    (["v4.6-stable"], "ok", "4.6 is here"), (["v4.2.2-stable"], "optional", "needs 4.3 or newer"), ([], "optional", "only need it for a Godot game"),
    (["v4.3-stable", "v3.6-stable"], "ok", "Also found: 3.6")])
def test_what_is_said_about_godot(tmp_path, monkeypatch, versions, state, says):
    unpack(tmp_path, "x", *(f"Godot_{v}_win64.exe" for v in versions))
    found = computer.godots([tmp_path], [])
    monkeypatch.setattr(computer, "godots", lambda: found)
    said = line("Godot", tmp_path / "app")
    assert said["state"] == state and says in said["text"] and bool(said["url"]) == (state != "ok")


def test_what_is_here_already_is_not_fetched_again(tmp_path, monkeypatch):
    monkeypatch.setattr(computer, "godots", lambda: [])
    assert "3.0 of 4.0 GB are here already. 1.0 GB are missing" in line("Instruments for songs", tmp_path)["text"]
    monkeypatch.setattr(music_setup, "ready", lambda: True)  # as after an update that brings one more instrument
    assert "1.0 GB are missing" in line("Instruments for songs", tmp_path)["text"]
    monkeypatch.setattr(music_setup, "plan", lambda: {"download_bytes": 40_000_000, "plugins": {"items": []}, "recorded": {"sources": [{"bytes": 4_000_000_000}]}})
    assert "almost all here. 40 MB are missing" in line("Instruments for songs", tmp_path)["text"]
    monkeypatch.setattr(music_setup, "plan", lambda: {"download_bytes": 0})
    assert line("Instruments for songs", tmp_path) == {"state": "ok", "name": "Instruments for songs", "text": "all here", "url": ""}
    app = tmp_path / "app"
    unpack(app, "python/python.exe", "python/Lib/site-packages/cli_daw/__init__.py")
    (app / install.MARKER).write_text('{"program": "cli-daw"}')
    (app / "python/Lib/site-packages/cli_daw/__init__.py").write_text('__version__ = "0.1.0"')
    assert "version 0.1.0 is here and becomes" in line("CLI DAW", app)["text"]


def test_too_little_space_or_an_old_windows_stops_it(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(computer, "godots", lambda: [])
    assert computer.blocked(computer.look(tmp_path)) == []
    monkeypatch.setattr(sys, "getwindowsversion", lambda: namedtuple("V", "build")(10240))
    monkeypatch.setattr(shutil, "disk_usage", lambda _: namedtuple("U", "total used free")(1, 1, 1000))
    assert [b.partition(":")[0] for b in computer.blocked(computer.look(tmp_path))] == ["Windows", "Disk space"]
    monkeypatch.setattr(install, "package", lambda: tmp_path / "package")
    monkeypatch.setattr(install, "install", lambda *_: pytest.fail("it must not begin"))
    monkeypatch.setattr(sys, "argv", ["install", "--quiet", "--dest", str(tmp_path / "app")])
    assert install.main() == 1 and "PROBLEM" in capsys.readouterr().out


def test_only_looking_changes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(computer, "godots", lambda: [])
    monkeypatch.setattr(install, "package", lambda: tmp_path / "package")
    monkeypatch.setattr(sys, "argv", ["install", "--check", "--dest", str(tmp_path / "app")])
    assert install.main() == 0 and not (tmp_path / "app").exists()
    capsys.readouterr().out.encode("ascii")  # also readable in an old text window
