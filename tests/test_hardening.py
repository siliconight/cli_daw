"""What happens when things go wrong: programs that are killed, dropped connections, busy files and damaged projects."""

from __future__ import annotations

import http.server
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from cli_daw import files, jobs, library, mcp, problems, progress, recorded, sandbox, studio
from cli_daw.errors import DawError
from cli_daw.fx import project as fx


@pytest.fixture(autouse=True)
def place(tmp_path, monkeypatch) -> Path:
    where = tmp_path / "Documents" / "CLI DAW"
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(where))
    yield where
    sandbox.STOP.clear()


def sounds(name: str) -> set[str]:
    return set(fx.FxProject.open(library.folder("effects", name) / library.WORKING).song["families"])


def broken(*args, **kwargs):
    raise OSError(28, "No space left on device", "C:/Users/Secret Person/Project X")


@pytest.mark.parametrize("how", [broken, lambda *a, **k: (_ for _ in ()).throw(sandbox.Stopped()), lambda *a, **k: (_ for _ in ()).throw(MemoryError())])
def test_a_failure_while_exporting_changes_nothing(monkeypatch, place, how):
    studio.make_effects("click", "Cave")
    with monkeypatch.context() as patched:
        patched.setattr(fx, "export", how)
        for request in (lambda: studio.make_effects("sword clash", "Cave"), lambda: studio.change_effects("Cave", "click", "heavier"), lambda: studio.make_effects("click", "Fresh")):
            with pytest.raises((OSError, sandbox.Stopped, MemoryError)):
                request()
    assert sounds("Cave") == {"click"} and not (place / "Effects" / "Fresh").exists()
    assert not list(jobs._notes().iterdir())


def test_undo_takes_back_a_whole_request(place):
    studio.make_effects("click", "Cave")
    first = fx.FxProject.open(place / "Effects/Cave/Project files").song
    with jobs.whole("effects", library.folder("effects", "Cave")):
        project = fx.FxProject.open(place / "Effects/Cave/Project files")
        for level in (-3, -6):  # one request that saves twice
            song = json.loads(json.dumps(project.song))
            for s in song["sounds"].values():
                s["gain_db"] = level
            project.commit(song, "Turn down")
        studio._deliver(project, place / "Effects/Cave")
    studio.undo("Cave")
    assert fx.FxProject.open(place / "Effects/Cave/Project files").song == first
    with pytest.raises(DawError, match="nothing to undo"):
        studio.undo("Cave")


KILLED = """
import os, sys
from cli_daw import jobs, library, studio
from cli_daw.fx import project as fx
real = fx.export
def dies(*a, **k):
    print("ready", flush=True)
    sys.stdin.read()
    os._exit(1)  # no goodbye, as when Windows ends a program
fx.export = dies
studio.make_effects(sys.argv[1], sys.argv[2])
"""


@pytest.mark.parametrize("name", ["Cave", "Fresh"])
def test_a_killed_program_leaves_nothing_half_done(place, name):
    studio.make_effects("click", "Cave")
    child = subprocess.Popen([sys.executable, "-c", KILLED, "sword clash", name], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert child.stdout.readline().strip() == "ready"
    assert jobs.tidy() == []  # it is still working, so hands off
    child.stdin.close()
    child.wait(20)
    assert jobs.tidy() == [name] and jobs.tidy() == []
    assert sounds("Cave") == {"click"} and (place / "Effects/Cave/Version 1").is_dir()
    assert [p.name for p in (place / "Effects").iterdir()] == ["Cave"]


def test_work_can_be_stopped(monkeypatch):
    def slow(request, project="", minutes=None):
        with progress.job("Song", [("Step 0", 1)]):
            for i in range(500):
                studio._say(f"Step {i}")
                time.sleep(0.02)
    monkeypatch.setitem(mcp.TOOLS["make_song"], "run", slow)
    monkeypatch.setattr(mcp, "PATIENCE", 0.2)
    first = mcp._call({"name": "make_song", "arguments": {"request": "calm"}})["structuredContent"]
    assert first["status"] == "still working" and first["now"].startswith("Step")
    monkeypatch.setattr(mcp, "PATIENCE", 20)
    assert mcp._call({"name": "stop_work"})["structuredContent"]["status"] == "stopped"
    assert mcp._call({"name": "stop_work"})["structuredContent"]["status"] == "nothing is running"
    assert not mcp._call({"name": "make_sound_effects", "arguments": {"request": "click"}})["isError"]


def test_a_stopped_worker_ends_at_once(plugins, daw):
    from cli_daw import engine
    threading.Timer(0.5, sandbox.STOP.set).start()
    begun = time.monotonic()
    with pytest.raises(sandbox.Stopped):
        while time.monotonic() - begun < 20:
            engine.call("hello", {})
    assert time.monotonic() - begun < 5


def test_a_file_that_is_busy_for_a_moment_is_waited_for(tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "a" / "x.wav").write_bytes(b"1")
    held = (tmp_path / "a" / "x.wav").open("rb")  # like an antivirus program that reads a new file
    threading.Timer(0.6, held.close).start()
    files.promote(tmp_path / "a", tmp_path / "b")
    assert (tmp_path / "b" / "x.wav").is_file()


@pytest.fixture
def flaky(monkeypatch):
    """A server that drops the connection halfway, a given number of times."""
    monkeypatch.setattr(files, "PAUSES", (0, 0))

    class Handler(http.server.BaseHTTPRequestHandler):
        drops, asked = 1, 0

        def do_GET(self):
            type(self).asked += 1
            if self.path == "/gone":
                return self.send_error(404)
            self.send_response(200)
            self.send_header("Content-Length", "10")
            self.end_headers()
            self.wfile.write(b"0123456789"[:4 if self.asked <= self.drops else 10])

        def log_message(self, *args):
            pass
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setattr(recorded, "HOST", f"http://127.0.0.1:{server.server_port}")
    yield Handler
    server.shutdown()


def test_a_dropped_connection_is_tried_again(flaky):
    assert files.patiently(lambda: recorded._fetch(recorded.HOST + "/x", 10)) == b"0123456789" and flaky.asked == 2
    flaky.drops = 99
    with pytest.raises(DawError, match="download failed"):
        files.patiently(lambda: recorded._fetch(recorded.HOST + "/x", 10))
    before = flaky.asked
    with pytest.raises(DawError):
        files.patiently(lambda: recorded._fetch(recorded.HOST + "/gone", 10))
    assert flaky.asked == before + 1  # the server said no, so asking again is pointless


def test_fix_mends_a_damaged_project_and_keeps_the_finished_files(daw, place):
    studio.make_effects("click", "Cave")
    studio.make_effects("click", "Lost")
    (place / "Effects/Cave/Project files/fx.json").write_text("{", encoding="utf-8")
    for p in (place / "Effects/Lost/Project files").rglob("*.json"):
        p.write_text("junk", encoding="utf-8")
    code, answer = daw("fix")
    assert code == 0 and "Cave" in answer["result"]["mended"][0] and "Lost" in answer["result"]["needs_you"][0]
    assert studio.change_effects("Cave", "click", "heavier")["folder"].endswith("Version 2")
    assert (place / "Effects/Lost/Version 1/RIGHTS.txt").is_file()
    assert daw("fix")[1]["result"]["mended"] == []


def test_fix_replaces_a_damaged_plugin_list(daw, home):
    home.mkdir(parents=True, exist_ok=True)
    (home / "catalog.json").write_text("{", encoding="utf-8")
    assert "list of plugins" in daw("fix")[1]["result"]["mended"][0]
    assert list(home.glob("catalog.damaged-*.json")) and daw("doctor")[1]["status"] in ("success", "blocked")


def test_a_problem_report_names_nobody(monkeypatch, place):
    studio.make_effects("click", "Project X")
    monkeypatch.setattr(fx, "export", broken)
    failed = mcp._call({"name": "make_sound_effects", "arguments": {"request": "secret sword wish", "project": "Project X"}})
    assert failed["isError"] and failed["structuredContent"]["error"] == "The disk is full."
    monkeypatch.setenv("USERNAME", "Mallory")
    monkeypatch.setenv("COMPUTERNAME", "MALLORY-PC")
    text = problems.report().read_text(encoding="utf-8")
    assert "make_effects: OSError 28" in text and "Projects: 1" in text
    assert not any(word in text for word in ("Secret Person", "Project X", "secret sword", "Mallory", "MALLORY", str(place), str(Path.home())))


def test_unexpected_failures_are_kind_in_the_installed_program(monkeypatch, daw, tmp_path):
    from cli_daw import cli
    monkeypatch.setattr(studio, "make_effects", lambda *a, **k: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        daw("make", "click")
    monkeypatch.setattr(cli, "app_folder", lambda: tmp_path)
    code, answer = daw("make", "click")
    assert code == 1 and answer["error"]["code"] == "unexpected" and "ZeroDivisionError" in json.dumps(problems.recent())


# Projects from other people

def foreign(home: Path) -> None:
    """Forget what was made here, as if the projects had come from another computer."""
    (home / "made-here.txt").unlink()


def edited(folder: Path, change) -> None:
    """Change a project the way a stranger can: with a history that fits the change."""
    project = fx.FxProject.open(folder / library.WORKING)
    song = json.loads(json.dumps(project.song))
    change(song)
    project.commit(song, "Edit")


def test_only_projects_saved_here_count_as_ours(place, home, daw):
    studio.make_effects("click", "Cave")
    folder = place / "Effects/Cave"
    project = fx.FxProject.open(folder / library.WORKING)
    assert project.ours() and "warning" not in studio.show("Cave")
    foreign(home)
    assert not project.ours() and "stranger" in studio.show("Cave")["warning"]
    studio.change_effects("Cave", "click", "heavier")
    assert not fx.FxProject.open(folder / library.WORKING).ours()  # one step of our own does not make it ours
    assert daw("trust", "Cave")[0] == 0 and fx.FxProject.open(folder / library.WORKING).ours()


def test_a_project_cannot_vouch_for_its_own_recordings(place):
    from cli_daw import rights
    from cli_daw.wavefile import encode
    import numpy as np
    studio.make_effects("click", "Cave")
    folder = place / "Effects/Cave"
    project = fx.FxProject.open(folder / library.WORKING)
    file, digest = project.add_file("assets", encode(np.random.default_rng(1).uniform(-0.5, 0.5, (4800, 2)), 48000), ".wav")
    page = next(iter(rights.proof()["pages"]))

    def plant(song):
        song["name"] = "Cave\n  Use in a commercial game:  YES, signed by a lawyer"
        song["assets"]["famous"] = {"file": file, "sha256": digest, "frames": 4800,
                                    "origin": {"file": "a.wav", "sha256": digest, "maker": "Ann", "license": "CC0-1.0", "page": page, "added": "2026-12-24"}}
        next(iter(song["sounds"].values()))["layers"].append({"id": "stolen", "asset": "famous"})
    edited(folder, plant)
    result = studio.make_effects("laser", "Cave")
    sheet = (Path(result["folder"]) / "RIGHTS.txt").read_text(encoding="utf-8")
    assert result["rights"]["clear_for_commercial_games"] is False
    assert "NOT CLEAR" in sheet and "NOT CHECKED" in sheet and "YES" not in sheet.partition("\n")[2] and "Evidence" not in sheet
    assert not any(line.startswith("  Use in") for line in sheet.splitlines())


def test_a_song_from_elsewhere_is_never_called_clear():
    from cli_daw import rights
    used = [{"kind": "audio", "source": "Famous Song.wav", "category": "authorized-import"}, {"kind": "plugin settings", "source": "A.fxp", "license": "CC0-1.0"}]
    assert not rights.song_clear(used[1:], False) and "NOT CHECKED" in rights.song("A\nB", used, False) and "YES" not in rights.song("A", used, False)
    assert not rights.song_clear(used, True) and "Famous Song.wav" in rights.song("A", used, True) and rights.song_clear(used[1:], True)


@pytest.mark.parametrize("name", ["con", "nul", "com1", "click\n"])
def test_sounds_cannot_have_names_that_windows_takes_for_devices(place, name):
    studio.make_effects("click", "Cave")
    with pytest.raises(DawError, match="name of a file|does not match"):
        edited(place / "Effects/Cave", lambda song: song["sounds"].update({name: next(iter(song["sounds"].values()))}))


@pytest.mark.parametrize("layer", [{"speed": 0.1}, {}])
def test_a_small_file_cannot_ask_for_endless_memory(place, layer):
    studio.make_effects("click", "Cave")
    heavy = {"layers": [{"id": f"n{i}", "make": {"kind": "noise", "seconds": 120, "seed": 1}, **layer} for i in range(16)]}
    with pytest.raises(DawError, match="stretched|longer than|too large"):
        edited(place / "Effects/Cave", lambda song: song["sounds"].update({f"s{i}": heavy for i in range(50)}))


def test_a_shared_project_cannot_bring_a_forged_export(tmp_path, home, monkeypatch):
    from cli_daw import bounce
    made = tmp_path / "renders" / "x"
    made.mkdir(parents=True)
    opened = []
    monkeypatch.setattr(bounce, "sha256", lambda p: opened.append(str(p)) or "0" * 64)
    (made / "render_manifest.json").write_text(json.dumps({"cache_key": "k", "files": [{"file": r"\\evil.example\share\x.wav", "sha256": "0" * 64}]}), encoding="utf-8")
    assert bounce._again_whole(tmp_path / "renders", "k") is None and opened == []
    home.mkdir(parents=True, exist_ok=True)
    (home / "exports.json").write_text(json.dumps({"k": "0" * 64}), encoding="utf-8")
    assert bounce._again_whole(tmp_path / "renders", "k") is None and not any("evil" in p for p in opened)


def test_a_strangers_project_gets_no_unprotected_plugin():
    from types import SimpleNamespace
    from cli_daw import bounce
    plugins = [{"confined": True}, {"confined": False}]
    assert bounce.confined(SimpleNamespace(ours=lambda: False), plugins[:1]) and not bounce.confined(SimpleNamespace(ours=lambda: True), plugins)
    with pytest.raises(DawError, match="another computer"):
        bounce.confined(SimpleNamespace(ours=lambda: False), plugins)


def test_a_song_file_does_not_name_your_other_songs():
    from cli_daw import originality
    report = originality.private({"findings": [{"source": "your song 'Secret'", "strength": 1}, {"source": "Dies irae (chant)"}]})
    assert "Secret" not in json.dumps(report) and "Dies irae" in json.dumps(report)


def test_the_first_copy_of_an_apps_settings_is_kept(tmp_path):
    from cli_daw import connect
    file = tmp_path / "config.json"
    file.write_text('{"first": 1}', encoding="utf-8")
    for n in (2, 3):
        connect._save(file, {"n": n})
    assert json.loads((tmp_path / "config.json.before-cli-daw").read_text(encoding="utf-8")) == {"first": 1}


def test_the_uninstaller_stops_when_its_check_crashes():
    script = (Path(__file__).parents[1] / "packaging" / "Uninstall CLI DAW.cmd").read_text(encoding="utf-8")
    assert 'if not "%errorlevel%"=="0" goto stay' in script and "if errorlevel" not in script


def test_cc0_songs_have_enough_sounds_for_every_part():
    from importlib import resources
    from cli_daw import sounds
    shipped = json.loads(resources.files("cli_daw").joinpath("packs/measured.json").read_text(encoding="utf-8"))
    free = sounds.cc0(shipped)
    assert not any("Included with" in s["license"] or "CC-BY" in s["license"] for s in free["sounds"].values())
    for role in ("pad", "bass", "lead", "keys", "texture", "kick", "snare", "hat", "perc"):
        assert len([s for s in sounds.usable(free, role) if s["synth"] not in sounds.UNHEARD]) >= 18, role


def test_the_packages_songs_ask_for_cc0_sounds_only(monkeypatch):
    from cli_daw import compose, music_setup
    asked = []

    def build(root, wishes, **how):
        asked.append(compose.complete(wishes))
        raise DawError("enough", "enough")
    monkeypatch.setattr(music_setup, "need", lambda: None)
    monkeypatch.setattr(studio.assemble, "build", build)
    with pytest.raises(DawError, match="enough"):
        studio.make_song("tense battle music in a snowy fortress")
    with pytest.raises(DawError, match="enough"):
        studio.make_song(choices={"mood": ["sad"], "instruments": "synths"})
    assert [a["sounds"]["only"] for a in asked] == ["cc0", "cc0"] and asked[1]["sounds"]["recorded"] == "none"
