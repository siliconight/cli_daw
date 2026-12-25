"""Song validation, editing, arrangement and MIDI (milestones 2.2, 2.3, 2.6 and 2.7)."""

import copy
import json

import mido
import pytest
from conftest import ORIGIN, note

from cli_daw import bounce, edit, midi, pulse, song as songs
from cli_daw.errors import DawError
from cli_daw.timeline import Timeline


def failing(code, function, *args, **options):
    with pytest.raises(DawError) as e:
        function(*args, **options)
    assert e.value.code == code, e.value.message


def test_no_drift_over_48_bars():
    clock = Timeline(edit.new_song("x", bpm=64, bars=48))
    assert clock.sample(clock.tick(49)) == 8_640_000
    assert [clock.sample(clock.tick(b)) for b in range(1, 50)] == [180_000 * b for b in range(49)]


def test_mixed_time_signatures_and_tempos():
    song = edit.new_song("x")
    song["meter_map"] = [{"tick": 0, "numerator": 4, "denominator": 4}, {"tick": 7680, "numerator": 7, "denominator": 8}]
    song["tempo_map"] = [{"tick": 0, "bpm": 120}, {"tick": 7680, "bpm": 60}]
    clock = Timeline(song)
    assert [clock.tick(b) for b in (1, 3, 4, 5)] == [0, 7680, 11040, 14400]
    assert clock.bar(11040) == 4 and clock.sample(11040) == 4 * 48000 + 3.5 * 48000
    song["meter_map"][1]["tick"] = 7000
    failing("project_invalid", songs.validate, song)


BREAKS = {
    "track id twice": lambda s: s["tracks"].append(copy.deepcopy(s["tracks"][0])),
    "missing pattern": lambda s: s["tracks"][0]["clips"][0].update(pattern="nope"),
    "missing bus": lambda s: s["tracks"][0].update(output="nope"),
    "clip past the end": lambda s: s["tracks"][0]["clips"][0].update(start_tick=1),
    "pitch out of range": lambda s: s["tracks"][0]["clips"][0].update(transpose=100),
    "note after pattern": lambda s: s["patterns"]["a-notes"]["notes"][0].update(tick=999_999),
    "bad velocity": lambda s: s["patterns"]["a-notes"]["notes"][0].update(velocity=128),
    "unknown field": lambda s: s.update(surprise=1),
    "no master": lambda s: s.update(buses=[{"id": "x", "name": "x", "output": "x"}]),
    "infinite gain": lambda s: s["tracks"][0].update(gain_db=1e999),
    "loud gain": lambda s: s["tracks"][0].update(gain_db=100),
    "tempo out of order": lambda s: s["tempo_map"].append({"tick": 0, "bpm": 90}),
    "too many notes": lambda s: s["patterns"]["a-notes"].update(length_ticks=1, notes=[
        {"tick": 0, "duration": 1, "pitch": 1, "velocity": 1}] * 100),
    "unknown lock": lambda s: s.update(locks=["nope"]),
}


@pytest.mark.parametrize("name", BREAKS)
def test_invalid_songs_are_refused_before_rendering(song, name):
    content = song({"a": [(0, 960, 60, 100)]})
    songs.validate(content)
    BREAKS[name](content)
    failing("project_invalid", songs.validate, content)


def test_audio_cannot_run_in_a_circle(song):
    content = song({"a": []})
    content["buses"][:0] = [{"id": "x", "name": "x", "output": "master", "sends": [{"bus": "y", "level_db": 0}]},
                            {"id": "y", "name": "y", "output": "x"}]
    failing("graph_cycle", songs.validate, content)


@pytest.mark.parametrize("category", ["unknown", "reference-only"])
def test_material_without_rights_is_refused(song, category):
    content = song({"a": [(0, 960, 60, 100)]})
    content["patterns"]["a-notes"]["origin"] = {"category": category}
    failing("rights_unclear", songs.validate, content)


def test_import_asks_where_material_comes_from(daw, approve, midi_file, tmp_path):
    approve("DawFixtureSynth")
    daw("init", tmp_path / "p")
    daw("track", "add", tmp_path / "p", "a", "--plugin", "DawFixtureSynth")
    code, out = daw("clip", tmp_path / "p", "a", midi_file(note(0, 960)))
    assert (code, out["error"]["code"]) == (3, "rights_unclear")
    assert daw("clip", tmp_path / "p", "a", midi_file(note(0, 960)), "--origin", "user-authored")[0] == 0


def test_editing_one_clip_changes_nothing_else(song, project, daw):
    made = project(song({"a": [(0, 960, 60, 100), (3840, 960, 64, 100)], "b": [(0, 960, 40, 90)]}))
    before = made.song
    assert daw("note", "transpose", made.root, "a-clip", "--semitones", 5, "--bars", "2")[0] == 0
    after = type(made).open(made.root).song
    changed = {k for k in before if before[k] != after[k]}
    assert changed == {"patterns"} and after["patterns"]["b-notes"] == before["patterns"]["b-notes"]
    assert [n["pitch"] for n in after["patterns"]["a-notes"]["notes"]] == [60, 69]
    daw("undo", made.root)
    assert type(made).open(made.root).song == before


def test_editing_a_repeated_clip_leaves_its_source_alone(song):
    content = song({"a": []}, bars=4)
    content["patterns"]["riff"] = {"length_ticks": 3840, "origin": ORIGIN,
                                   "notes": [{"tick": 0, "duration": 960, "pitch": 60, "velocity": 90}],
                                   "controllers": [{"tick": 10, "number": 7, "value": 0.5}]}
    content["tracks"][0]["clips"] = [
        {"id": "one", "start_tick": 0, "length_ticks": 7680, "pattern": "riff"},
        {"id": "two", "start_tick": 7680, "length_ticks": 7680, "pattern": "riff", "transpose": 12}]
    original = copy.deepcopy(content["patterns"]["riff"])
    edit.change_notes(content, "one", "delete", bars="2")
    songs.validate(content)
    notes, controllers = songs.track_events(content, content["tracks"][0])
    assert [(n["tick"], n["pitch"]) for n in notes] == [(0, 60), (7680, 72), (11520, 72)]
    assert len(controllers) == 4 and content["patterns"]["riff"] == original
    assert content["patterns"]["one-notes"]["origin"]["parent"] == "riff"


def test_note_edits(song):
    content = song({"a": [(10, 100, 60, 50), (950, 100, 62, 50)]})
    edit.change_notes(content, "a-clip", "quantize", grid=240)
    edit.change_notes(content, "a-clip", "set", pitch=62, velocity=99, length=480)
    edit.add_note(content, "a-clip", 1920, 240, 65, 70)
    notes = content["patterns"]["a-notes"]["notes"]
    assert [(n["tick"], n["duration"], n["velocity"]) for n in notes] == [(0, 100, 50), (960, 480, 99), (1920, 240, 70)]
    failing("nothing_selected", edit.change_notes, content, "a-clip", "delete", pitch=1)


def test_what_shapes_one_note_goes_where_the_note_goes(song):
    def content():
        made = song({"a": [(0, 900, 60, 90), (0, 900, 64, 90), (970, 900, 60, 90)]})
        made["patterns"]["a-notes"]["controllers"] = [{"tick": t, "number": 11, "pitch": p, "value": 0.5} for t, p in ((0, 60), (0, 64), (400, 64), (970, 60))]
        return made
    def shapes(made):
        songs.validate(made)
        return [(c["tick"], c["pitch"]) for c in songs.track_events(made, made["tracks"][0])[1]]
    a, b, c, d = (content() for _ in range(4))
    for made in (a, b, c, d):
        made["patterns"]["a-notes"]["origin"] = {**ORIGIN, "category": "user-authored"}
    edit.change_notes(a, "a-clip", "transpose", semitones=12)  # the whole clip
    edit.change_notes(b, "a-clip", "transpose", semitones=5, pitch=64)
    edit.change_notes(c, "a-clip", "quantize", grid=960)
    edit.change_notes(d, "a-clip", "delete", pitch=60)
    assert shapes(a) == [(0, 72), (0, 76), (400, 76), (970, 72)] and shapes(b) == [(0, 60), (0, 69), (400, 69), (970, 60)]
    assert shapes(c) == [(0, 60), (0, 64), (400, 64), (960, 60)] and shapes(d) == [(0, 64), (400, 64)]


def test_locks(song, project, daw):
    made = project(song({"a": [(0, 960, 60, 100)], "b": [(0, 960, 60, 100)]}))
    daw("lock", made.root, "a")
    for command in (("note", "transpose", made.root, "a-clip", "--semitones", 1), ("track", "set", made.root, "a", "--gain", -3),
                    ("remove", made.root, "a"), ("note", "delete", made.root, "a-clip", "--bars", 1)):
        assert daw(*command)[1]["error"]["code"] in ("locked", "project_invalid")
    assert daw("track", "set", made.root, "b", "--gain", -3)[0] == 0
    daw("unlock", made.root, "a")
    assert daw("track", "set", made.root, "a", "--gain", -3)[0] == 0


def spec(**changes):
    return {"schema_version": 1, "sections": [
        {"id": "one", "name": "One", "bars": 4, "layers": [{"track": "a", "pattern": "riff"}]},
        {"id": "two", "name": "Two", "bars": 3, "layers": [
            {"track": "a", "pattern": "riff", "enter_bar": 2, "exit_bar": 3, "transpose": -12}]}], **changes}


def arranged_song(song):
    content = song({"a": []}, bpm=64)
    content["patterns"]["riff"] = {"length_ticks": 7680, "origin": ORIGIN,
                                   "notes": [{"tick": 0, "duration": 960, "pitch": 60, "velocity": 90}]}
    return content


def test_arrangement_lands_on_exact_samples(song):
    arranged, placed = pulse.arrange(arranged_song(song), spec(target_bars=7), 1)
    songs.validate(arranged)
    assert arranged["length_ticks"] == 7 * 3840
    assert [(p["start_frame"], p["end_frame"]) for p in placed] == [(0, 720_000), (900_000, 1_260_000)]
    notes, _ = songs.track_events(arranged, arranged["tracks"][0])
    assert [(n["tick"], n["pitch"]) for n in notes] == [(0, 60), (7680, 60), (5 * 3840, 48)]
    # Resolving the saved arrangement again gives the same song.
    assert pulse.arrange(arranged, arranged["arrangement"], 1)[0] == arranged


@pytest.mark.parametrize("change, code", [
    ({"target_bars": 8}, "project_invalid"), ({"base_revision": 3}, "stale_revision"), ({"sections": []}, "project_invalid")])
def test_arrangement_problems(song, change, code):
    failing(code, pulse.arrange, arranged_song(song), spec(**change), 1)


def test_arranging_does_not_touch_locked_tracks(song, project, daw, tmp_path):
    content = arranged_song(song)
    content["locks"] = ["a"]
    made = project(content)
    (tmp_path / "spec.json").write_text(json.dumps(spec()))
    assert daw("arrange", made.root, "--spec", tmp_path / "spec.json", "--preview")[0] == 0
    assert daw("arrange", made.root, "--spec", tmp_path / "spec.json")[1]["error"]["code"] == "locked"


def test_loop_range_excludes_its_end(song, project, daw):
    made = project(song({"a": []}, bars=8, bpm=64))
    _, out = daw("loop", "define", made.root, "Hook", "--bars", "3:4", "--repeat", 2)
    loop = out["result"]["loop"]
    assert (loop["start_frame"], loop["end_frame"], loop["frames"]) == (360_000, 720_000, 360_000)
    assert daw("loop", "define", made.root, "Late", "--bars", "8:9")[1]["error"]["code"] == "project_invalid"


def test_midi_export(song, tmp_path):
    content = song({"a": [(0, 960, 60, 100), (960, 960, 60, 80)], "b": [(480, 7200, 40, 90)]}, bpm=64)
    content["meter_map"] = [{"tick": 0, "numerator": 3, "denominator": 4}]
    content["patterns"]["a-notes"]["controllers"] = [
        {"tick": 0, "number": 129, "value": 1.0}, {"tick": 5, "number": 1, "value": 0.5}, {"tick": 6, "number": 128, "value": 1},
        {"tick": 7, "number": 128, "pitch": 60, "value": 1}, {"tick": 8, "number": 11, "pitch": 60, "value": 1}]  # MIDI has no word for the last one
    content["sections"] = [{"id": "s", "name": "Übergang 音", "start_bar": 2, "bars": 1}]
    bounce.write_midi(content, tmp_path / "x.mid")
    loaded = midi.load(tmp_path / "x.mid")
    assert loaded["tempo"] == [{"tick": 0, "micros_per_quarter": 937_500}]
    assert loaded["meter"] == [{"tick": 0, "numerator": 3, "denominator": 4}]
    assert [(n["tick"], n["duration"], n["pitch"], n["velocity"]) for n in loaded["notes"]] == [
        (0, 960, 60, 100), (480, 7200, 40, 90), (960, 960, 60, 80)]
    assert [(c["number"], round(c["value"], 1)) for c in loaded["controllers"]] == [(129, 1), (1, 0.5), (128, 1), (128, 1)]
    assert [c.get("pitch") for c in loaded["controllers"]] == [None, None, None, 60]
    file = mido.MidiFile(tmp_path / "x.mid", charset="utf-8")
    assert file.type == 1 and [t.name for t in file.tracks] == ["test", "a", "b"]
    assert [m.text for m in file.tracks[0] if m.type == "marker"] == ["Übergang 音"]
