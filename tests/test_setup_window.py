"""The guided installer, walked through page by page with its window out of sight."""

import json
import sys
import time
import tkinter as tk
from pathlib import Path
from tkinter import ttk

import pytest

from cli_daw import computer, connect, delivery, install, library, music_setup, recorded, rights, setup_window
from cli_daw.errors import DawError

PLAN = {"download_bytes": 4_400_000_000, "plugins": {"items": [{"id": "synth", "name": "Synth", "version": "1", "publisher": "Someone", "license": "GPL-3.0", "license_summary": "Free.", "license_url": "https://example.org/l"}]},
        "recorded": {"sources": [{"title": "Strings", "maker": "Someone", "license": "CC0-1.0", "bytes": 5e8, "from": "github.com/someone/strings", "commit": "abc"}]}}


FOUND = [{"state": "ok", "name": "Windows", "text": "11, 64-bit", "url": ""}, {"state": "add", "name": "CLI DAW", "text": "version 9", "url": ""},
         {"state": "optional", "name": "Godot", "text": "3.5 is here", "url": "https://example.org/godot"}]


@pytest.fixture
def seen(tmp_path, monkeypatch):
    """Records what the installer would have changed, instead of changing it."""
    seen = []
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(tmp_path / "Library"))
    monkeypatch.setattr(connect, "apps", lambda: {"claude": {"name": "Claude Desktop"}, "other": {"name": "Other"}})
    monkeypatch.setattr(connect, "add", lambda key: seen.append(("connect", key)) or {"app": key})
    monkeypatch.setattr(connect, "entry", connect.entry)
    monkeypatch.setattr(install, "install", lambda source, dest, progress: [progress(n, 10) for n in range(10)] and seen.append("copied"))
    monkeypatch.setattr(install, "shortcuts", lambda dest, folder: seen.append("menu"))
    monkeypatch.setattr(delivery, "available", lambda: False)
    monkeypatch.setattr(music_setup, "ready", lambda: False)
    monkeypatch.setattr(music_setup, "plan", lambda: PLAN)
    monkeypatch.setattr(computer, "look", lambda dest=None: list(FOUND))
    return seen


@pytest.fixture
def window(tmp_path, seen):
    try:
        made = setup_window.Setup(Path(__file__).parents[1], tmp_path / "Programs" / "CLI DAW")
    except tk.TclError as e:
        pytest.skip(f"no desktop here: {e}")
    made.withdraw()
    yield made
    if made._next:
        made.destroy()


def parts(widget, kind):
    return [w for c in widget.winfo_children() for w in ([c] if type(c) is kind else []) + parts(c, kind)]


def press(window, text):
    button = next(b for b in parts(window, ttk.Button) + parts(window, ttk.Checkbutton) if b.cget("text").startswith(text))
    assert str(button.cget("state")) != "disabled", f"{text} cannot be pressed"
    button.invoke()


def shown(window):
    return "\n".join(str(w.cget("text")) for w in parts(window.body, ttk.Label))


def wait(window, text):
    end = time.monotonic() + 20
    while text not in shown(window):
        assert time.monotonic() < end, shown(window)
        window.update()
        time.sleep(0.01)


def test_nothing_happens_before_the_license_and_the_choices(window, seen):
    assert str(window.dest) in shown(window) and str(library.root()) in shown(window)
    press(window, "Next")
    wait(window, "What your computer has")
    assert "3.5 is here." in shown(window) and "Get it from its maker" in shown(window)
    press(window, "Next")
    with pytest.raises(AssertionError, match="cannot be pressed"):
        press(window, "Next")
    assert "Apache License" in parts(window, tk.Text)[0].get("1.0", "end")
    press(window, "I accept the license")
    press(window, "Next")
    assert not window.music.get(), "the large download must be the user's own choice"
    assert not window.small.get() and "FFmpeg 8.1.1 is free and open source" in shown(window)
    window.update_idletasks()
    assert window.body.winfo_reqheight() + window.foot.winfo_reqheight() <= window.px(setup_window.HEIGHT), "the choices do not fit in the window"
    press(window, "Add more sounds now (4.4 GB")
    assert "Every sound is CC0" in shown(window) and "accept their license, the GPL" in shown(window)
    press(window, "See the proof")
    proof = parts(window, tk.Text)[0].get("1.0", "end")
    assert "What CC0 means" in proof and "Strings, by Someone" in proof and "Synth 1, by Someone: GPL-3.0" in proof
    press(window, "Back")
    assert window.music.get(), "looking at the proof must not change a choice"
    press(window, "Add more sounds now")
    assert not seen
    press(window, "Other")
    press(window, "Install")
    wait(window, "CLI DAW is ready")
    assert seen == ["copied", "menu", ("connect", "claude")]
    assert "Claude Desktop completely" in shown(window) and "Other" not in shown(window)


def test_a_computer_that_is_not_ready_stops_before_the_license(window, seen, monkeypatch):
    lacking = {"state": "problem", "name": "Disk space", "text": "0 GB free", "url": ""}
    monkeypatch.setattr(computer, "look", lambda dest=None: [*FOUND, lacking])
    press(window, "Next")
    wait(window, "This has to be solved first")
    with pytest.raises(StopIteration):
        press(window, "Next")
    monkeypatch.setattr(computer, "look", lambda dest=None: list(FOUND))
    press(window, "Look again")
    wait(window, "What your computer has")
    press(window, "Next")
    assert "License" in shown(window) and not seen


def test_the_download_shows_how_far_it_is_and_can_be_stopped(window, seen, tmp_path, monkeypatch):
    script = "import json,time\nfor n in range(1, 400):\n    print(json.dumps({'done': n * 1e7, 'total': 4e9}), flush=True)\n    time.sleep(0.05)\n"
    real = setup_window.subprocess.Popen
    monkeypatch.setattr(setup_window.subprocess, "Popen", lambda command, **more: real([sys.executable, "-c", script], **more))
    window.music.set(True)
    window.run()
    wait(window, "of 4.00 GB")
    assert "✓  Check and copy the program" in shown(window) and "●  Download the instruments" in shown(window)
    press(window, "Cancel")
    wait(window, "CLI DAW is ready")
    assert window.child.poll() is not None and "goes on where it stopped" in shown(window)


def test_ffmpeg_is_its_own_choice(window, seen, monkeypatch):
    asked, real = [], setup_window.subprocess.Popen
    script = "import json; print(json.dumps({'done': 5e7, 'total': 1e8})); print(json.dumps({'ready': True}))"
    monkeypatch.setattr(setup_window.subprocess, "Popen", lambda command, **more: asked.append(command[-1]) or real([sys.executable, "-c", script], **more))
    window.small.set(True)
    window.run()
    wait(window, "CLI DAW is ready")
    assert asked == ["--small-worker"] and "FFmpeg" not in shown(window)


def test_the_start_menu_offers_ffmpeg_alone(seen, monkeypatch):
    try:
        window = setup_window.Music()
    except tk.TclError as e:
        pytest.skip(f"no desktop here: {e}")
    window.withdraw()
    press(window, "Only FFmpeg")
    assert "109 MB" in shown(window) and "accept its license" in shown(window)
    window.destroy()


def test_a_problem_is_explained_and_can_be_tried_again(window, monkeypatch):
    def busy(*_):
        raise DawError("in_use", "CLI DAW is running.", "Close your AI apps completely, and install again.")
    monkeypatch.setattr(install, "install", busy)
    window.run()
    wait(window, "That did not work")
    assert "CLI DAW is running." in shown(window) and "Close your AI apps" in shown(window)
    press(window, "Try again")
    assert "Your choices" in shown(window)


def test_cancel_during_the_copy_closes_without_connecting(window, seen, monkeypatch):
    def slow(source, dest, progress):
        for n in range(1000):
            progress(n, 1000)
            time.sleep(0.01)
    monkeypatch.setattr(install, "install", slow)
    window.run()
    window.update()
    press(window, "Cancel")
    end = time.monotonic() + 10
    while window._next and time.monotonic() < end:
        window.update()
        time.sleep(0.01)
    assert not window._next and not seen


def test_the_music_worker_reports_as_lines(monkeypatch, capsys):
    def install_music(say, progress):
        say("Synths...")
        progress(1, 2)
        raise DawError("download_failed", "No connection.", "Try later.")
    monkeypatch.setattr(music_setup, "install", install_music)
    assert setup_window.worker() == 1
    assert [json.loads(x) for x in capsys.readouterr().out.splitlines()] == [{"say": "Synths..."}, {"done": 1, "total": 2}, {"error": "No connection.", "hint": "Try later."}]


def test_the_two_downloads_count_as_one(tmp_path, monkeypatch):
    from cli_daw import bootstrap, recorded
    monkeypatch.setenv("CLI_DAW_HOME", str(tmp_path))
    monkeypatch.setattr(bootstrap, "make_plan", lambda pack: {"items": []})
    monkeypatch.setattr(music_setup, "plan", lambda: {"download_bytes": 100})
    monkeypatch.setattr(bootstrap, "apply", lambda items, accepted, progress: [progress(n, 20) for n in (5, 20)] + [progress(n, 10) for n in (4, 10)] and [])
    monkeypatch.setattr(recorded, "install", lambda say, progress: [progress(n, 70) for n in (1, 70)])
    monkeypatch.setattr(music_setup, "_carried", lambda: None)
    monkeypatch.setattr(music_setup.vcse, "ready", lambda: None)
    monkeypatch.setattr(music_setup, "restore", lambda folders: 1)
    monkeypatch.setattr(music_setup, "ready", lambda: True)
    at = []
    music_setup.install(progress=lambda done, total: at.append((done, total)))
    assert at == [(5, 100), (20, 100), (24, 100), (30, 100), (31, 100), (100, 100)]

    sizes, at[:] = iter([100, 100, 70]), []  # the synths were fetched by an earlier run that was stopped, and only need unpacking
    monkeypatch.setattr(music_setup, "plan", lambda: {"download_bytes": next(sizes)})
    monkeypatch.setattr(bootstrap, "apply", lambda items, accepted, progress: [])
    music_setup.install(progress=lambda done, total: at.append((done, total)))
    assert at == [(31, 100), (100, 100)]


def test_every_sound_that_a_new_user_gets_is_cc0_or_ours():
    """What the "Add more sounds" page promises. A source with any other license must not come back unnoticed."""
    shipped = json.loads((Path(music_setup.__file__).parent / "packs/measured.json").read_text(encoding="utf-8"))["sounds"].values()
    assert {s["license"][:3] for s in shipped} == {"CC0", "Our"} and {s["license"] for s in recorded.pack()["sources"]} == {"CC0-1.0"}
    assert music_setup.presets()[0] > 400
    pages = rights.proof()["pages"].values()
    assert all("does not say how" not in p["says"] for p in pages)


def test_add_music_shows_the_promise_first_and_the_proof_on_request(seen):
    try:
        window = setup_window.Music()
    except tk.TclError as e:
        pytest.skip(f"no desktop here: {e}")
    window.withdraw()
    try:
        assert "Every sound is CC0" in shown(window) and "4.4 GB" in shown(window) and not parts(window, tk.Text)
        press(window, "See the proof")
        assert "https" not in shown(window) and "fingerprint" in parts(window, tk.Text)[0].get("1.0", "end")
        press(window, "Back")
        assert "Every sound is CC0" in shown(window)
    finally:
        window.destroy()


def test_the_start_menu_entries_are_made_by_windows_itself(tmp_path, monkeypatch):
    from cli_daw import install
    dest, sounds, menu = tmp_path / "App é 'x' & $y", tmp_path / "Sounds ü", tmp_path / "Menu"
    dest.mkdir()
    sounds.mkdir()
    menu.mkdir()
    (menu / "Add music.lnk").write_bytes(b"from an older version")
    monkeypatch.setattr(install.library, "root", lambda: sounds)
    install.shortcuts(dest, menu)
    links = {p.stem: p.read_bytes() for p in menu.glob("*.lnk")}
    assert set(links) == {"CLI DAW", "CLI DAW in a terminal", "Add more sounds", "Repair CLI DAW", "Report a problem", "My sounds", "Uninstall CLI DAW"}
    assert set(links) <= set(install.MENU)  # what the uninstaller takes away
    assert "-m cli_daw.window".encode("utf-16le") in links["CLI DAW"]
    assert "/k daw fix".encode("utf-16le") in links["Repair CLI DAW"] and dest.name.encode("utf-16le") in links["Repair CLI DAW"]
    assert sounds.name.encode("utf-16le") in links["My sounds"]
