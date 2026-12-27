"""One sentence about a whole game."""

import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest

from cli_daw import compose, game, library, mcp, meter, music_setup, scenes, settings, studio
from cli_daw.errors import DawError
from cli_daw.fx.recipes import understand
from cli_daw.wavefile import decode, encode, loops, say_loop

SENTENCE = "Make me all of the sounds and music for a video game where you are at war in a medieve, modern, and futurstiv environment"


@pytest.fixture(autouse=True)
def place(tmp_path, monkeypatch) -> Path:
    where = tmp_path / "CLI DAW"
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(where))
    monkeypatch.setenv("CLI_DAW_PRESSOR", str(tmp_path / "nowhere"))
    return where


@pytest.fixture
def songs(monkeypatch):
    """Songs without the instruments, which a test machine does not have: real projects, and noise for audio."""
    asked = []

    def make(request, name, minutes, choices, export, *, look):
        from cli_daw import edit
        from cli_daw.project import Project
        folder = library.new("music", name)
        cue = {k: v for k, v in scenes.read(request)[0][0].items() if k != "scene"}
        spec = compose.complete({**cue, **look, "minutes": 0.5, "seed": 5})
        song = edit.new_song(folder.name, bpm=100, meter="4/4", bars=4, key="D minor")
        song["composition"] = {"schema_version": 1, "spec": {**spec, "motif": [[0, 1, 0], [1, 1, 2]], "key": "E minor"}, "plan": {}, "originality": {}}
        Project.create(folder / library.WORKING, song)
        asked.append((name, look, choices))
        done = folder / "made"
        done.mkdir()
        (done / f"{folder.name}.wav").write_bytes(encode(0.1 * np.random.RandomState(1).normal(size=(round(9.6 * 48000), 2)), 48000, 2))
        (done / "RIGHTS.txt").write_text("Use in a commercial game, film or video:  YES")
        library.deliver(done, folder)
        return {"songs": [{"project": folder.name}]}
    monkeypatch.setattr(studio, "make_song", make)
    monkeypatch.setattr(music_setup, "need", lambda: None)
    return asked


def test_the_users_own_sentence_plans_a_whole_game():
    plan = game.plan(SENTENCE)
    have = {p["id"] for p in plan["pieces"]}
    assert plan["game"] == "Medieval Modern Futuristic Game"
    assert {"game_menu", "game_menu_sounds", "game_victory", "game_defeat"} < have
    assert {f"{w}_{m}" for w in ("medieval", "modern", "futuristic") for m in ("battle", "explore", "faction", "sounds", "background")} < have
    assert plan["left"] == len(have) == 19 and plan["minutes_left"] > 10


@pytest.mark.parametrize("text, has, lacks", [
    ("cozy farming game, music and sounds", ["adventure_explore"], ["adventure_battle", "game_defeat"]),
    ("sound effects for a zombie game", ["horror_sounds"], ["horror_battle", "game_menu"]),
    ("music for a space game", ["futuristic_battle"], ["futuristic_sounds"])])
def test_only_what_was_asked_for(text, has, lacks):
    have = {p["id"] for p in game.plan(text)["pieces"]}
    assert set(has) <= have and not set(lacks) & have


def test_pieces_can_be_left_out():
    have = {p["id"] for p in game.plan(SENTENCE, "My War", ["modern", "defeat"])["pieces"]}
    assert not any(i.startswith("modern") for i in have) and "game_defeat" not in have
    with pytest.raises(DawError, match="not in the list"):
        game.plan(SENTENCE, "My War", ["dinosaurs"])


def test_the_worlds_do_not_sound_the_same():
    def spec(world, moment):
        item = next(i for i in game._items(SENTENCE) if i["id"] == f"{world}_{moment}")
        cue = {**scenes.read(item["request"])[0][0], **game.LOOKS.get(world, {}).get(moment, {}), **settings.song({"loop": True}), "minutes": 1, "seed": 3}
        return compose.complete({k: v for k, v in cue.items() if k != "scene"})
    for moment in ("battle", "explore", "faction"):
        made = [spec(w, moment) for w in ("medieval", "modern", "futuristic")]
        assert len({(s.get("template"), s.get("band"), s["bpm"], s.get("groove"), s.get("chords")) for s in made}) == 3
        assert len({s.get("band") for s in made}) == 3, moment


def test_every_effect_of_every_world_is_understood():
    tags = {"a": {"origin": {"license": "CC0-1.0"}, "tags": list(settings.MATERIALS)}}
    for _, _, _, effects, around in game.WORLDS.values():
        for phrase in [*effects.split(", "), *around.split(", "), *game.MENU_SOUNDS.split(", ")]:
            found = understand(re.sub(r"^\d+ ", "", phrase), tags)
            assert found["kind"] and not found["unknown"], phrase


def test_a_game_can_be_stopped_and_goes_on(place, songs):
    name = game.plan("war game in a medieval world", "Iron Hill", ["background"])["game"]
    first = game.make(name, most=3)
    assert not first["failed"]
    assert first["left"] == 5 and Path(first["folder"]).name == "Version 1"
    done = {p["id"]: p["project"] for p in game.show(name)["pieces"] if p["done"]}
    last = game.make(name)
    assert last["left"] == 0 and not last["failed"] and last["clear_for_commercial_games"]
    assert done.items() <= {p["id"]: p["project"] for p in game.show(name)["pieces"]}.items()  # nothing was made twice
    folder = Path(last["folder"])
    assert {p.name for p in folder.iterdir()} == {"music", "sounds", "rights", "RIGHTS.txt", "HOW_TO_USE.txt", "game_audio.gd"}
    assert len(list((folder / "rights").iterdir())) == 8 and "CHECK" not in (folder / "RIGHTS.txt").read_text()
    battle, explore = (next(look for n, look, _ in songs if m in n) for m in ("Battle", "Explore"))
    assert "motif" not in battle and explore["motif"] == [[0, 1, 0], [1, 1, 2]] and explore["key"].startswith("E")  # one idea for each world


def test_a_shared_list_cannot_choose_what_is_made(songs):
    """Someone else's plan names projects, and nothing else is taken from it."""
    name = game.plan("medieval war game", "Theirs")["game"]
    path = game._file(library.folder("games", name))
    plan = json.loads(path.read_text(encoding="utf-8"))
    plan["items"][0] |= {"project": "../../Secrets", "request": "something else", "kind": "../x"}
    plan["items"].append({"id": "../../evil"})
    path.write_text(json.dumps(plan))
    _, now = game._open(name)
    assert now["items"][0]["project"] == "Secrets" and now["items"][0]["kind"] == "music" and "something" not in str(now)
    assert not any("evil" in i["id"] for i in now["items"])


def test_small_files_are_a_choice_that_can_be_changed_later(songs, monkeypatch):
    from cli_daw import delivery
    pressed = []

    def optimize(work, files, role):
        (work / "small").mkdir()
        for f in files:
            (work / "small" / f"{Path(f['file']).stem}.ogg").write_bytes(b"small")
        pressed.append(role)
        return {"files": files, "failed": []}
    monkeypatch.setattr(delivery, "optimize", optimize)
    name = game.plan("medieval war game", leave_out=["effects"])["game"]

    def kinds(done):
        return {p.suffix for p in Path(done["folder"]).rglob("*") if p.suffix in (".wav", ".ogg")}
    assert kinds(game.make(name, most=1, files="wav")) == {".wav"} and not pressed
    assert game.show(name)["files"] == "wav" and kinds(game.make(name, most=1)) == {".wav"} and not pressed  # it is remembered
    made = len(songs)
    assert kinds(game.make(name, most=0, files="small")) == {".ogg"} and pressed == ["music"]
    assert len(songs) == made  # and no song is made again for it
    with pytest.raises(DawError, match="not a choice"):
        game.choose(name, "tiny")


def test_an_app_can_plan_and_make(songs):
    answer = mcp._call({"name": "plan_game", "arguments": {"request": "medieval war game", "leave_out": ["effects"]}})
    assert not answer["isError"] and answer["structuredContent"]["left"] == 6
    made = mcp._call({"name": "make_game", "arguments": {"name": answer["structuredContent"]["game"], "most": 1}})
    assert not made["isError"] and made["structuredContent"]["songs"] == 1


def test_each_file_says_for_itself_whether_it_repeats(tmp_path, monkeypatch):
    """A song that needs no change of level, and one alarm among sounds that play once, were both given to Godot with the wrong setting."""
    made = {}
    for name, files in (("song", {"song": False}), ("sounds", {"alarm_01": True, "alarm_02": True, "sword_01": False})):
        (tmp_path / name).mkdir()
        made[name] = tmp_path / name
        for stem, repeats in files.items():
            (made[name] / f"{stem}.wav").write_bytes(encode(0.1 * np.random.RandomState(1).normal(size=(4800, 2)), 48000, 2, repeats))
    items = [{"kind": "music", "id": "medieval_battle", "project": "song", "world": "medieval", "moment": "battle", "loops": True},
             {"kind": "effects", "id": "medieval_sounds", "project": "sounds", "world": "medieval", "moment": "sounds", "loops": False}]
    monkeypatch.setattr(game, "_made", lambda item: made[item["project"]])
    monkeypatch.setattr(game.library, "folder", lambda kind, project: tmp_path / project)
    monkeypatch.setattr(studio.Project, "open", lambda path: type("P", (), {"song": {"tempo_map": [{"bpm": 90}], "meter_map": [{"numerator": 4}]}}))
    monkeypatch.setattr(studio.fx.FxProject, "open", lambda path: type("P", (), {"song": {"sounds": {}}}))
    work = tmp_path / "work"
    work.mkdir()
    files, _ = game._gather(items, work)
    assert {f["file"]: f["loop"] for f in files} == {"medieval_battle.wav": True, "medieval_alarm_01.wav": True, "medieval_alarm_02.wav": True, "medieval_sword_01.wav": False}
    assert all(loops((work / f["file"]).read_bytes()) == f["loop"] and f["sha256"] == game.sha256(work / f["file"]) for f in files)


def test_a_file_can_say_that_it_repeats_without_a_change_to_its_sound():
    for frames, channels in ((4801, 1), (4800, 2)):  # an odd number of bytes needs one more before the next part
        plain = encode(0.1 * np.random.RandomState(1).normal(size=(frames, 2)), 48000, channels)
        said = say_loop(plain)
        assert not loops(plain) and loops(said) and say_loop(said) == said
        assert said == encode(decode(plain).samples, 48000, channels, True)
        assert np.array_equal(decode(said).samples, decode(plain).samples)


GODOT = os.environ.get("CLI_DAW_GODOT")
CHECK = '''extends SceneTree
func _initialize():
	_run()
func _run():
	var audio = load("res://audio/game_audio.gd").new()
	root.add_child(audio)
	await process_frame
	for world in audio.MUSIC:
		for piece in audio.MUSIC[world]:
			audio.music(world, piece)
			await process_frame
			if not audio._player or not audio._player.playing: print("BAD music ", world, " ", piece)
	for world in audio.SOUNDS:
		for name in audio.SOUNDS[world]:
			var s = audio.stream(world, name)
			if s == null or not audio.sound(world, name): print("BAD sound ", world, " ", name)
	audio.music("medieval", "battle")
	await create_timer(0.5).timeout
	audio.music("medieval", "explore")
	var clips = audio._player.stream
	var start := Time.get_ticks_msec()
	while clips.get_clip_name(audio._player.get_stream_playback().get_current_clip_index()) != &"explore" and Time.get_ticks_msec() - start < 15000:
		await process_frame
	print("changed to ", clips.get_clip_name(audio._player.get_stream_playback().get_current_clip_index()), " of ", clips.clip_count, " after ", Time.get_ticks_msec() - start)
	print("ALL PLAYED")
	audio.free()
	await process_frame
	quit()
'''


@pytest.mark.skipif(not GODOT, reason="set CLI_DAW_GODOT to a Godot 4 program")
def test_godot_plays_everything(tmp_path, songs, monkeypatch):
    if real := os.environ.get("CLI_DAW_REAL_PRESSOR"):
        monkeypatch.setenv("CLI_DAW_PRESSOR", real)
    made = Path(game.make(game.plan("medieval war game")["game"])["folder"])
    project = tmp_path / "godot"
    project.mkdir()
    (project / "project.godot").write_text('config_version=5\n[application]\nconfig/name="t"\n')
    shutil.copytree(made, project / "audio")
    (project / "check.gd").write_text(CHECK)
    run = lambda *a: subprocess.run([GODOT, "--headless", "--audio-driver", "Dummy", "--path", str(project), *a], capture_output=True, text=True, timeout=120)  # noqa: E731
    print(*sorted(p.name for p in (project / "audio" / "music").iterdir()))
    print(run("--import").stderr[-1500:])
    out = run("--script", "res://check.gd")
    print(out.stdout)
    assert "ALL PLAYED" in out.stdout and "BAD" not in out.stdout and "changed to explore of 3" in out.stdout, out.stdout + out.stderr
    assert not [line for line in out.stderr.splitlines() if "ERROR" in line and "still in use at exit" not in line], out.stderr


def test_the_songs_fit_each_other_in_loudness(tmp_path):
    """Calm music is never louder than the fight, and no song is turned up."""
    noise = np.random.RandomState(2).normal(size=(5 * 48000, 2))
    files = []
    for moment, gain in (("battle", 0.08), ("explore", 0.1), ("victory", 0.2), ("defeat", 0.01)):
        (tmp_path / f"{moment}.wav").write_bytes(encode(gain * noise, 48000, 2))
        files.append({"file": f"{moment}.wav", "kind": "music", "moment": moment, "loop": moment in ("battle", "explore"), "sha256": ""})
    before = {f["moment"]: meter.loudness(decode((tmp_path / f["file"]).read_bytes()).samples) for f in files}
    game._level(files, tmp_path)
    after = {f["moment"]: meter.loudness(decode((tmp_path / f["file"]).read_bytes()).samples) for f in files}
    assert all(after[m] <= before[m] + 0.01 for m in before)
    assert after["battle"] - after["explore"] == pytest.approx(2, abs=0.1) and after["victory"] == pytest.approx(after["battle"], abs=0.1)
    assert after["defeat"] == pytest.approx(before["defeat"], abs=0.01) and after["battle"] > -19.2  # one very quiet song does not pull the rest down with it
    assert b"smpl" in (tmp_path / "battle.wav").read_bytes()
