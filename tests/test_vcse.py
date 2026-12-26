"""Our own synth: its recipes, and the real plugin playing them inside the DAW."""
import json
from collections import Counter
from pathlib import Path

import mido
import numpy as np
import pytest
from conftest import note, read_wav

from cli_daw import abilities, audition, bounce, brief, catalog, edit, living, render_test, sounds, uhe, vcse
from cli_daw.errors import DawError
from cli_daw.project import Project

ALL = [i["path"] for i in vcse.instruments()]
PARTS = [i["path"] for i in vcse.instruments() if i["roles"]]
EFFECTS = [i["path"] for i in vcse.instruments() if not i["roles"]]


def test_the_bank_is_complete():
    bank = vcse.instruments()
    assert len({i["id"] for i in bank}) == len({i["name"] for i in bank}) == len(bank) == 86
    assert Counter(i["family"] for i in bank) == {"bass": 18, "lead": 16, "keys": 9, "pluck": 14, "pad": 7, "fx": 5, "percussion": 17}
    for i in bank:
        assert len(i["intent"]) >= 10 and i["scenes"] and i["avoid"] and all(i["card"][k] for k in ("hear", "reject"))
        assert i["family"] == "fx" or brief.moods_of(i["intent"]), i["name"]


@pytest.mark.parametrize("path", EFFECTS, ids=lambda p: p.stem)
def test_every_effect_is_heard_and_ends(path, tmp_path):
    assert vcse.ready() and sounds.describe(path)["roles"] == []  # not a part of a song
    seconds = vcse.write_phrase(vcse.role(vcse.recipe(path)), tmp_path / "a.mid") + 3
    render_test.render("VCSE", tmp_path / "a.mid", tmp_path / "a.wav", patch=path, seconds=seconds, sample_format="float32")
    audio = np.abs(read_wav(tmp_path / "a.wav"))
    assert 0.1 < audio.max() < 1 and audio[-4800:].max() < 1e-3


@pytest.mark.parametrize("path", PARTS, ids=lambda p: p.stem)
def test_every_recipe_plays_in_tune_and_answers_to_force(path, tmp_path):
    assert vcse.ready()
    sound = sounds.describe(path)
    assert sound["synth"] == "VCSE" and "free to use" in sound["license"] and set(sound["roles"]) <= set(sounds.ROLES)
    assert all(vcse.recipe(path)["card"][k] for k in ("hear", "reject"))
    role = sound["roles"][0]
    sounds._fixture(role, tmp_path / "a.mid")
    render_test.render("VCSE", tmp_path / "a.mid", tmp_path / "a.wav", patch=path, seconds=sounds._SECONDS.get(role, 2.2), sample_format="float32")
    m = sounds.analyze(read_wav(tmp_path / "a.wav"), role)
    assert sounds.problem(role, m) is None, m
    assert role not in sounds.DRUMS or m["sings"] <= sounds.SINGS[role], m  # a drum gives a hit, not a note
    least = 2 if vcse.recipe(path)["family"] == "fx" else 4  # a wind behind the music is not played with feeling
    assert m["peak"] < 0 and (m["velocity"] > least or m["attack_ms"] > sounds.SPEAKS and role == "bass"), m  # its range test covers a drone's force


@pytest.mark.parametrize("path", PARTS, ids=lambda p: p.stem)
def test_every_recipe_holds_up_across_its_range(path, tmp_path):
    vcse.ready()
    sound = {**sounds.describe(path), "file": str(path)}
    m = audition.check(sound, sound["roles"][0], tmp_path)
    assert audition.problem(sound["roles"][0], m) is None, m


def test_our_lead_tells_what_it_can_do(tmp_path):
    vcse.ready()
    path = vcse.find("Velvet Current")["path"]
    found = abilities.check({**sounds.describe(path), "file": str(path)}, ["lead"], tmp_path)
    print(found)
    assert bool(found.get("joins")) != bool(found.get("stacks")) and found["wheel"]["does"] in ("vibrato", "brighter", "nothing", "unclear")


def test_scan_audition_rate_and_song_choice(daw, tmp_path):
    assert daw("presets", "scan")[0] == 0
    library = sounds.load()
    assert len(library["sounds"]) == len(PARTS) and all(sounds._ranged(s) and not s["problems"] for s in library["sounds"].values())
    assert sounds.scan([])["measured"] == 0  # nothing is played twice
    picked = {s["name"] for s in sounds.rank(library, "bass")}
    assert picked and "Pure Sub" not in picked  # not in songs yet, but offered to the listener
    code, said = daw("presets", "audition", "--role", "bass", "--out", tmp_path / "a.wav")
    assert code == 0 and "Pure Sub" in json.dumps(said) and (tmp_path / "a.wav").stat().st_size > 1e6, said
    code, said = daw("presets", "rate", "Pure Sub", 4, "--note", "deep")
    assert code == 0, said
    assert "Pure Sub" in json.dumps(daw("presets", "status")[1])
    assert {s["name"] for s in sounds.rank(library, "bass")} == picked | {"Pure Sub"}


def test_the_synth_needs_no_approval_and_stays_confined(home):
    assert vcse.ready() and vcse.ready()
    entry = catalog.Catalog().lookup("VCSE")[1]
    assert entry["status"] == "ready" and entry["confined"] and len(catalog.Catalog().plugins) == 1


def test_one_that_crashed_is_not_tried_again(home):
    vcse.ready()
    book = catalog.Catalog()
    next(iter(book.plugins.values()))["status"] = "quarantined"
    book.save()
    assert not vcse.ready()


@pytest.mark.parametrize("text", ["", "[]", "{}", '{"format":"vcse-2","name":"a","sound":{}}', '{"format":"vcse-1","name":1,"sound":{}}', "[" * 60000, " " * 70000 + "{}"])
def test_broken_recipes_are_refused(tmp_path, text):
    (tmp_path / "a.vcse").write_text(text)
    with pytest.raises(DawError) as e:
        uhe.patch_state(tmp_path / "a.vcse", "VCSE")
    assert e.value.code == "patch_invalid"


@pytest.mark.parametrize("change", [{"cutof": 500}, {"cutoff": 1e9}, {"cutoff": "high"}, {"modeRatio": [1] * 7}, {"modeRatio": [1, None]}])
def test_the_plugin_refuses_settings_it_does_not_know(tmp_path, midi_file, change):
    vcse.ready()
    recipe = json.loads(vcse.find("Air Grain")["path"].read_text(encoding="utf-8"))
    recipe["sound"].update(change)
    (tmp_path / "a.vcse").write_text(json.dumps(recipe))
    with pytest.raises(DawError):
        render_test.render("VCSE", midi_file(note(0, 960)), tmp_path / "a.wav", patch=tmp_path / "a.vcse", seconds=1)


def test_controllers_change_the_sound(tmp_path, midi_file):
    vcse.ready()
    lead = vcse.find("velvet current")["path"]
    def play(name, *events):
        file = midi_file([*note(0, 1920), *events], name=f"{name}.mid")
        render_test.render("VCSE", file, tmp_path / f"{name}.wav", patch=lead, seconds=1.2, sample_format="float32")
        return read_wav(tmp_path / f"{name}.wav")[24000:46000].sum(1)
    def pitch(x):
        spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x)), 1 << 18))
        return np.argmax(spectrum[:3300]) * 48000 / (1 << 18)
    plain, control = play("plain"), lambda number, value: (0, mido.Message("control_change", control=number, value=value))
    assert abs(pitch(play("bent", (0, mido.Message("pitchwheel", pitch=8191)))) / pitch(plain) - 2 ** (2 / 12)) < 0.01
    assert (play("soft", control(11, 30)) ** 2).mean() < 0.5 * (plain ** 2).mean()
    def bright(x):
        power = np.abs(np.fft.rfft(x)) ** 2
        return power[len(power) // 12:].sum() / power.sum()
    assert bright(play("open", control(74, 127))) > 1.5 * bright(plain)


def test_one_note_of_a_chord_is_shaped_alone(tmp_path, midi_file, monkeypatch):
    """Through the whole program: engine, plugin and sound. A value that the plugin has no use for is reported."""
    vcse.ready()
    file, load = midi_file([*note(0, 3840, 57), *note(0, 3840, 64)]), render_test.midi.load
    def play(name, *own):
        shaped = [{"tick": 0, "channel": 0, "number": n, "pitch": p, "value": v} for n, p, v in own]
        monkeypatch.setattr(render_test.midi, "load", lambda path: (song := load(path)) | {"controllers": [*song["controllers"], *shaped]})
        found = render_test.render("VCSE", file, tmp_path / f"{name}.wav", patch=vcse.find("hearth")["path"], seconds=1.9, sample_format="float32")
        x = read_wav(tmp_path / f"{name}.wav")[36000:84000].sum(1)
        power = np.abs(np.fft.rfft(x * np.hanning(len(x)))) ** 2  # bins of 1 Hz
        near = lambda midi: 10 * np.log10(sum(power[round(f * 0.985):round(f * 1.015) + 1].sum() for f in [440 * 2 ** ((midi - 69) / 12)]))  # noqa: E731
        return near, found["unmapped_controllers"]
    (plain, _), (less, none), (bent, _), (_, unknown) = play("plain"), play("less", (11, 64, 0.2)), play("bent", (129, 64, 1.0)), play("odd", (20, 64, 1.0))
    assert plain(64) - less(64) > 2 and abs(plain(57) - less(57)) < 1 and none == []
    assert bent(66) > plain(66) + 15 and unknown == [20]


def test_songs_keep_the_recipe_and_its_license(tmp_path, daw):
    daw("init", tmp_path / "song")
    spec = edit.plugin_spec(Project.open(tmp_path / "song"), "VCSE", patch=vcse.find("iron-floor")["path"])
    assert spec["state"]["origin"]["category"] == "approved-library" and spec["state"]["origin"]["license"] == vcse.LICENSE


def test_play_and_list(daw, tmp_path):
    code, listed = daw("instruments", "list")
    assert code == 0 and len(json.dumps(listed)) > 200
    code, result = daw("instruments", "play", "Air Grain", "--out", tmp_path / "a.wav")
    assert code == 0 and np.abs(read_wav(tmp_path / "a.wav")).max() > 0.05
    assert daw("instruments", "play", "Nothing", "--out", tmp_path / "b.wav")[0] != 0


def test_new_songs_wait_until_people_have_heard_our_instruments():
    m = {"lufs": -20, "peak": -5, "attack_ms": 5, "bands": [-3, -5, -9, -20, -30], "width": -20, "sustain": -3, "release": -30,
         "velocity": 8, "moves": 2, "tuned": 1}
    library = {"sounds": {"a" * 64: {**sounds.describe(vcse.find("iron-floor")["path"]), "file": "x", "measured": {"bass": m}, "problems": {}}}}
    assert sounds.usable(library, "bass")
    assert not sounds.rank(library, "bass") and sounds.rank(library, "bass", synths=["VCSE"])


def test_instruments_are_found_by_what_they_were_written_for():
    m = {"lufs": -20, "peak": -5, "attack_ms": 5, "bands": [-60, -20, -3, -12, -20], "width": -20, "sustain": -3, "release": -30,
         "velocity": 8, "moves": 2, "tuned": 1}
    leads = [i for i in vcse.instruments() if i["family"] == "lead"]
    library = {"sounds": {str(n) * 64: {**sounds.describe(i["path"]), "file": "x", "measured": {"lead": m}, "problems": {}} for n, i in enumerate(leads)}}
    def fits(word):
        return {s["name"]: s["why"]["mood"] for s in sounds.rank(library, "lead", mood=[word], synths=["VCSE"])}
    assert fits("melancholic")["Lyrical Lead"] == 1 > fits("melancholic")["Cutting Lead"]
    assert fits("aggressive")["Cutting Lead"] > fits("aggressive")["Lyrical Lead"]
    assert brief.read("a triumphant, restless and mysterious piece")[0]["mood"] == ["hopeful", "tense", "dreamy"]


def test_a_song_plays_ours_beside_other_synths(song, project, daw):
    """Swapping a part to our synth leaves every other part identical, sample for sample. It is also aligned:
    the plugin's own delay is made up for."""
    made = project(song({"other": [(0, 1920, 69, 100)], "part": [(960, 2880, 40, 110)]}))
    before = bounce.run(made, stems=True)
    code, out = daw("track", "set", made.root, "part", "--plugin", "VCSE", "--patch", vcse.find("Iron Floor")["path"])
    assert code == 0, out
    after = [bounce.run(Project.open(made.root), stems=True, block_size=b) for b in (512, 77)]
    def stem(result, name):
        return read_wav(next(Path(result["folder"]).rglob(f"*{name}*.wav")))
    assert np.array_equal(stem(before, "other"), stem(after[0], "other"))
    ours = stem(after[0], "part")
    assert np.array_equal(ours, stem(after[1], "part"))
    first = np.flatnonzero(np.abs(ours).max(1) > 1e-4)[0]
    assert 24000 - 30 <= first < 24000 + 100 and np.abs(ours).max() > 0.1


# Alive or read out: docs/sound-rules.md

# These were made before the rules, and each still waits for a new version that a person has compared with it. Never add a name.
STIFF = 35


def _probe(path, tmp_path, pitch):
    vcse.write_phrase("x", tmp_path / "p.mid", [(at / .6, length / .6, pitch, force) for at, length, force in living.PROBE])
    return living.measure(audition.play({"file": str(path), "synth": "VCSE"}, tmp_path / "p.mid", tmp_path / "p.wav", living.LENGTH))


def test_the_check_tells_a_living_note_from_one_that_is_read_out(tmp_path):
    vcse.ready()
    found = vcse.recipe(vcse.FOLDER / "hearth.vcse")
    assert not living.faults(_probe(vcse.FOLDER / "hearth.vcse", tmp_path, 57), "pad")
    for name in ("drift", "loose", "settle", "growl", "wide", "room"):
        del found["sound"][name]
    (tmp_path / "old.vcse").write_text(json.dumps(found), encoding="utf-8")
    assert "every note is a copy of the last" in living.faults(_probe(tmp_path / "old.vcse", tmp_path, 57), "pad")


@pytest.mark.parametrize("path", [p for p in PARTS if vcse.recipe(p)["sound"].get("loose")], ids=lambda p: p.stem)
def test_recipes_with_living_notes_keep_the_rules(path, tmp_path):
    vcse.ready()
    role = vcse.role(vcse.recipe(path))
    m = _probe(path, tmp_path, {"bass": 33, "lead": 64, "pad": 57, "texture": 45}.get(role, 60))
    assert not living.faults(m, role), m


def test_no_new_recipe_reads_its_notes_from_a_table():
    old = [i["name"] for i in vcse.instruments() if i["family"] in ("bass", "lead", "keys", "pluck", "pad") and not i["sound"].get("loose")]
    assert len(old) <= STIFF, "a new melodic recipe needs 'loose', and has to pass living.faults"


def test_faults_are_named():
    good = {"alike": .9, "moves": 1.0, "force": .3, "sides": .9}
    assert living.faults(good, "lead") == []
    assert living.faults(good | {"sides": 1.0}, "lead") and not living.faults(good | {"sides": 1.0}, "bass")
    assert living.faults(good | {"alike": 1.0}, "bass") and living.faults(good | {"force": 0.0}, "keys")


def test_the_shipped_measurements_know_every_recipe():
    """A recipe that was changed is a new sound. Measure it again: daw presets scan, then scripts/measured.py."""
    known = json.loads((vcse.FOLDER.parent / "packs" / "measured.json").read_text(encoding="utf-8"))["sounds"]
    assert [p.name for p in PARTS if sounds.sha256(p) not in known] == []
