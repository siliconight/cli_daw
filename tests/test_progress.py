"""How far a request is, and the file types that a user can choose."""

import json
import threading
import time

import numpy as np
import pytest

from cli_daw import exports, game, library, mcp, measure, progress, studio
from cli_daw.cli import main
from cli_daw.errors import DawError
from cli_daw.wavefile import decode, encode


@pytest.fixture
def place(home, tmp_path, monkeypatch):
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(tmp_path / "library"))
    monkeypatch.setattr(progress, "quiet", False)
    return tmp_path


def noise(seconds=1.0, channels=2):
    return 0.2 * np.random.RandomState(3).normal(size=(int(seconds * 48000), channels)).clip(-3, 3)


def test_the_number_only_rises_and_follows_the_file_that_is_written(place):
    path, seen = place / "master.wav", []
    with progress.job("Song", [(progress.LOAD, 10), (progress.BALANCE, 80), (progress.EXPORT, 10)]):
        seen.append(progress.facts()["percent"])
        progress.step(progress.BALANCE)
        for _ in range(9):  # two more renders than usual
            with progress.rendering(path, 1000):
                for size in (0, 500, 1000):
                    path.write_bytes(b"x" * size)
                    seen.append(progress.facts()["percent"])
        progress.step(progress.EXPORT)
        last = progress.facts()
    assert seen == sorted(seen) and seen[0] == 0 and seen[2] > seen[1] and last["percent"] >= 90 and max(seen) <= 90
    assert last["now"] == progress.EXPORT and last["step"] == last["steps"] == 3
    assert progress.facts() == {} and progress.running() == []


def test_a_game_counts_its_pieces_and_a_song_inside_fills_one(place, capsys):
    with progress.job("Game", [("forest battle", 100), ("forest calm", 100)], pieces=True):
        progress.step("forest battle")
        with progress.job("Song", [(progress.LOAD, 50), (progress.EXPORT, 50)]):
            progress.step(progress.EXPORT)
            half = progress.facts()
        progress.step("forest calm")
        assert progress.facts()["percent"] == 50
    assert half["percent"] == 25 and half["piece"] == "forest battle" and (half["step"], half["steps"]) == (1, 2)
    assert "forest battle, 1 of 2: Exporting the song." in progress.bar(half)
    out, err = capsys.readouterr()
    assert out == "" and " 25%  forest battle, 1 of 2: Exporting the song." in err  # results alone go to standard output


def test_times_are_learned_from_finished_runs_only(place, monkeypatch):
    now = [100.0]  # its own clock, so a busy computer changes nothing
    monkeypatch.setattr(progress.time, "monotonic", lambda: now[0])
    before = progress.usual(progress.EXPORT)
    with pytest.raises(ValueError), progress.job("Song", [(progress.EXPORT, 1)]):
        now[0] += 3
        raise ValueError
    assert progress.usual(progress.EXPORT) == before and progress.facts() == {}
    with progress.job("Song", [(progress.EXPORT, 1)]):
        now[0] += 3
    assert progress.usual(progress.EXPORT) == 3


def test_another_window_sees_it_and_a_dead_program_is_forgotten(place, home, capsys):
    note = home / "progress" / "99999.json"
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps({"making": "Old", "percent": 5, "now": "x", "seconds_so_far": 1, "seconds_left": 1}))
    long_ago = time.time() - 60
    __import__("os").utime(note, (long_ago, long_ago))
    with progress.job("Tavern Dance", [(progress.EXPORT, 200)]):
        time.sleep(1.2)
        assert main(["progress"]) == 0
    assert "Tavern Dance: [" in (text := capsys.readouterr().out) and "about 3 minutes left" in text and "Old" not in text and not note.exists()
    assert main(["progress"]) == 0 and "Nothing is being made" in capsys.readouterr().out


def test_an_ai_app_hears_the_percent(place, monkeypatch):
    go_on = threading.Event()

    def slow(request):
        with progress.job("Song", [(progress.LOAD, 10), (progress.EXPORT, 10)]):
            progress.step(progress.EXPORT)
            assert go_on.wait(60)
        return {"done": request}
    monkeypatch.setattr(mcp, "PATIENCE", 0.3)
    monkeypatch.setitem(mcp.TOOLS["make_song"], "run", slow)
    now = mcp._call({"name": "make_song", "arguments": {"request": "x"}})["structuredContent"]
    for _ in range(100):  # a busy computer may need longer than this to begin
        if now.get("percent") == 50:
            break
        now = mcp._call({"name": "check_progress"})["structuredContent"]
    assert now["status"] == "still working" and now["percent"] == 50 and now["now"] == progress.EXPORT and "seconds_left" in now
    go_on.set()
    monkeypatch.setattr(mcp, "PATIENCE", 60)
    assert mcp._call({"name": "check_progress"})["structuredContent"] == {"done": "x"}


def test_flac_holds_exactly_the_same_sound_and_a_loop_is_warned_about_as_mp3(place):
    wav = place / "Song.wav"
    wav.write_bytes(encode(noise(), 48000))
    made, notes = exports.convert([wav], [True], ["wav", "flac", "mp3", "wav16"])
    assert [p.name for p in made] == ["Song.flac", "Song.mp3", "Song 16-bit.wav"] and len(notes) == 1 and "repeats" in notes[0]
    assert made[0].read_bytes()[:4] == b"fLaC" and 20_000 < made[1].stat().st_size < 80_000 < wav.stat().st_size
    short = decode(made[2].read_bytes()).samples
    assert np.abs(short - decode(wav.read_bytes()).samples).max() < 3 / 32768
    assert np.array_equal(measure.load(made[0]).samples, decode(wav.read_bytes()).samples)
    with pytest.raises(DawError, match="already there"):
        exports.convert([wav], [False], ["flac"])
    assert not list(place.glob(".*"))


def test_file_types_are_chosen_in_plain_words(place, capsys):
    assert exports.read("") == ["wav", "stems"] and exports.read("MP3, .flac") == ["wav", "mp3", "flac"]
    with pytest.raises(DawError, match="aiff"):
        exports.read("aiff")
    assert main(["export", "--usual", "mp3+midi"]) == 0 and exports.read(None) == ["wav", "mp3", "midi"]
    assert main(["export"]) == 0 and "* mp3" in capsys.readouterr().out


def test_missing_tools_are_named_before_the_work_starts(place, monkeypatch):
    monkeypatch.setattr(exports.delivery, "available", lambda: False)
    with pytest.raises(DawError, match="OGG"):
        studio.make_effects("clicks", "Menu", export=["ogg"])
    assert library.listing("effects") == []


def test_sounds_get_a_folder_for_each_type_and_older_ones_can_be_added_to(place):
    made = studio.make_effects("2 heavy footsteps", "Steps", export=["mp3"])
    folder = library.versions(library.folder("effects", "Steps"))[-1][1]
    assert sorted(p.name for p in (folder / "MP3").iterdir()) == sorted(f"{f['file'][:-4]}.mp3" for s in made["sounds"].values() for f in s)
    added = studio.export("Steps", "flac")
    assert len(added["files"]) == 2 and all((folder / f).is_file() for f in added["files"])
    with pytest.raises(DawError, match="for songs"):
        studio.export("Steps", "midi")


def test_a_plan_knows_how_long_it_takes_here(place):
    slow = game.plan("music for a medieval game")["minutes_left"]
    progress._learn(progress.BALANCE, 10, 7, 1)
    progress._learn(progress.BALANCE, 10, 7, 1)
    assert 0 < game.plan("music for a medieval game", "Again")["minutes_left"] < slow
