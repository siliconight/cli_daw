"""The two hundred basic sounds: complete, sound in every sense, found by plain words, and handed over as finished files."""

import json

import numpy as np
import pytest

from cli_daw import mcp, starter, studio
from cli_daw.errors import DawError
from cli_daw.fx import basics, patch, vary
from cli_daw.fx import project as fx
from cli_daw.fx.make import make

RATE = 48000


def grown(name, words="", count=None):
    b = basics.BASICS[name]
    sounds, facts = vary.grow({"kind": "basic", "words": f"{name}, {words}" if words else name, "seed": 1, "count": count or b.versions}, {})
    return [fx.mix(s, lambda x: fx.shape_source(make(x["make"]), x)) for s in sounds], facts, sounds


def test_there_are_two_hundred_and_ten_in_every_group():
    assert [b.number for b in basics.BASICS.values()] == list(range(1, 201))
    assert {g: sum(b.group == g for b in basics.BASICS.values()) for g in basics.GROUPS} == dict.fromkeys(basics.GROUPS, 10)
    assert all(b.loop == b.name.endswith("_loop") or b.name == "loading_pulse" for b in basics.BASICS.values())


@pytest.mark.parametrize("group", basics.GROUPS)
def test_every_sound_can_be_saved_and_starts_ends_and_carries_as_it_should(group):
    data = fx.empty("Basics")
    for b in (b for b in basics.BASICS.values() if b.group == group):
        (first, *_), facts, sounds = grown(b.name, count=min(2, b.versions))
        audio, about = first
        data["families"] = {b.name: {"kind": "basic", "words": b.name, "seed": 1, "count": 1}}
        data["sounds"] = {b.name: {**sounds[0], "family": b.name}}
        fx.check(data)
        mono = audio.mean(1)
        peak = np.abs(mono).max()
        assert np.isfinite(audio).all() and about["peak_db"] <= basics.PEAKS.get(group, fx.CEILING) + 0.1, b.name
        assert facts["count"] == min(2, b.versions) and about["channels"] == (2 if b.stereo else 1), b.name
        if b.loop:
            assert abs(mono[0] - mono[-1]) < 1.2 * np.percentile(np.abs(np.diff(mono)), 99.9) + 1e-3, b.name
            assert len(mono) == round(b.seconds * RATE), b.name
        else:
            assert np.argmax(np.abs(mono) > 0.01 * peak) < 0.05 * RATE and np.abs(mono[-24:]).max() < 0.05 * peak, b.name
        power = np.abs(np.fft.rfft(mono)) ** 2
        assert 10 * np.log10(power[round(200 * len(mono) / RATE):].sum() / power.sum()) > -13, f"{b.name} is lost on a small speaker"


def test_versions_differ_but_stay_the_same_sound():
    made, facts, _ = grown("step_gravel")
    assert facts["closest_db"] > 0.8 and len(made) == 5
    assert max(vary.distance(vary.fingerprint(made[0][0]), vary.fingerprint(a)) for a, _ in made[1:]) < 12


def test_a_patch_repeats_exactly_and_a_round_one_has_no_seam():
    layer = {"noise": "pink", "bp": 900, "q": 2, "flow": [200, 0.5], "uneven": [100, 6], "gate": [20, 60], "round": True}
    one, two = (patch.play(layer, RATE, np.random.RandomState(3)) for _ in range(2))
    assert np.array_equal(one, two) and np.abs(one[0] - one[-1]).max() <= 1.2 * np.abs(np.diff(one, axis=0)).max()
    tone = patch.play({"osc": "saw", "hz": 123.4, "round": True}, RATE, np.random.RandomState(1))[:, 0]
    assert np.abs(np.roll(tone, 1)[0] - tone[-1]) < 1e-9 and np.argmax(np.abs(np.fft.rfft(tone))) == 123


def test_a_saw_wave_has_no_false_tones():
    tone = patch.play({"osc": "saw", "hz": 3000}, RATE, np.random.RandomState(1))[:, 0]
    found = np.abs(np.fft.rfft(tone * np.hanning(len(tone))))
    true = np.zeros(len(found), bool)
    for k in range(0, len(found), 3000):
        true[max(0, k - 4):k + 5] = True
    assert 20 * np.log10(found[~true].max() / found.max()) < -30


@pytest.mark.parametrize("wrong", [{"grains": {"count": 10**9, "over": 100}, "noise": "pink"}, {"osc": "sine", "hz": -5}, {"noise": "pink", "q": 0}, {"system": "x"},
                                   {"osc": "sine", "repeat": [[0, 0, 1]] * 100}])
def test_a_project_cannot_ask_for_an_impossible_patch(wrong):
    data = fx.empty("X")
    data["sounds"]["x"] = {"layers": [{"id": "a", "make": {"kind": "patch", "seconds": 1, "patch": wrong}}]}
    with pytest.raises(DawError):
        fx.check(data)
    data["sounds"]["x"]["layers"][0]["make"] = {"kind": "patch", "seconds": 1}
    with pytest.raises(DawError):
        fx.check(data)


@pytest.mark.parametrize("words,names", [("laser", {"laser"}), ("laser shot", {"laser", "laser_heavy"}), ("footsteps on gravel", {"step_gravel"}), ("42", {"step_wood"}), ("teleport", {"teleport"}),
                                         ("menu select", {"menu_select"}), ("frog", {"croak"}), ("purple banana", set())])
def test_sounds_are_found_by_plain_words(words, names):
    found = {b.name for b in basics.find(words)}
    assert found == names if not names else names <= found and len(found) < 12


def test_a_request_can_ask_for_a_basic_sound_and_change_it(tmp_path):
    made = studio.make_effects("a basic laser, darker and heavier", count=2)
    assert list(made["sounds"]) == ["laser"] and len(made["sounds"]["laser"]) == 2 and not made["not_understood"]
    assert made["rights"]["clear_for_commercial_games"] and made["rights"]["recordings_used"] == 0
    changed = studio.change_effects(made["project"], "laser", "brighter")
    assert changed["changed"] == "laser"


def test_what_no_recipe_knows_falls_back_to_a_basic_sound_and_nonsense_does_not():
    assert list(studio.make_effects("frog croak", count=1)["sounds"]) == ["croak"]
    assert "laser" in studio.make_effects("laser", count=1)["sounds"]  # the richer recipe comes first
    with pytest.raises(DawError):
        studio.make_effects("a chair thinking about purple")


def test_darker_words_make_a_basic_sound_darker():
    def center(audio):
        power = np.abs(np.fft.rfft(audio.mean(1))) ** 2
        return (np.fft.rfftfreq(len(audio), 1 / RATE) * power).sum() / power.sum()
    assert center(grown("glass_break", "darker", 1)[0][0][0]) < center(grown("glass_break", "", 1)[0][0][0])


def test_the_finished_files_come_in_one_folder_that_is_made_once(monkeypatch, tmp_path):
    few = {n: b for n, b in basics.BASICS.items() if b.number in (1, 25, 41)}
    monkeypatch.setattr(basics, "BASICS", few)
    monkeypatch.setattr(basics, "GROUPS", {g: v for g, v in basics.GROUPS.items() if g in {b.group for b in few.values()}})
    done = starter.basic_sounds()
    folder = starter.library.root() / starter.FOLDER
    assert done["folder"] == str(folder) and done["count"] == 3 and done["rights"]["clear_for_commercial_games"]
    assert {p.name for p in folder.iterdir()} == {"Buttons and menus", "Success, failure and warnings", "Footsteps", "sounds.json", "LIST.txt", "RIGHTS.txt", "HOW TO USE.txt"}
    assert (folder / "Footsteps" / "step_concrete.tres").is_file() and len(list((folder / "Footsteps").glob("*.wav"))) == 5
    assert "NO" in (folder / "RIGHTS.txt").read_text(encoding="utf-8") and str(tmp_path) not in (folder / "sounds.json").read_text(encoding="utf-8")
    (folder / "LIST.txt").write_text("mine")
    assert starter.basic_sounds("concrete")["sounds"][0]["name"] == "step_concrete" and (folder / "LIST.txt").read_text() == "mine"


def test_the_installed_files_are_copied_and_never_replace_what_is_there(monkeypatch, tmp_path):
    source = tmp_path / "app" / starter.CARRIED
    source.mkdir(parents=True)
    (source / starter.INDEX).write_text(json.dumps({"sounds": [{"name": n, "folder": "F", "files": [], "seconds": 1, "loops": False} for n in basics.BASICS]}))
    monkeypatch.setattr(starter, "app_folder", lambda: tmp_path / "app")
    own = starter.library.root() / starter.FOLDER
    own.mkdir(parents=True)
    (own / "mine.txt").write_text("mine")
    placed = starter.place(make=False)
    assert placed.name == f"{starter.FOLDER} 2" and (placed / starter.INDEX).is_file() and (own / "mine.txt").read_text() == "mine"
    assert starter.place(make=False) == placed


def test_an_ai_app_can_ask_for_them():
    assert "basic_sounds" in mcp.TOOLS and mcp.TOOLS["basic_sounds"]["run"] is starter.basic_sounds


@pytest.mark.parametrize("name", ["metal_clang", "shield_block", "metal_buckle"])
def test_struck_metal_has_no_note(name):
    """A few clear tones made these sound like a church bell. No spot may stand far above what is around it."""
    for audio, _ in grown(name, count=2)[0]:
        mono = np.pad(audio.mean(1), (0, max(0, RATE - len(audio))))
        power, freq = np.abs(np.fft.rfft(mono)) ** 2, np.fft.rfftfreq(len(mono), 1 / RATE)
        spots = np.geomspace(200, 8000, 220)
        here = np.array([power[(freq > f / 1.012) & (freq < f * 1.012)].sum() for f in spots])
        around = np.array([power[(freq > f / 1.4) & (freq < f * 1.4)].mean() * f * 0.024 for f in spots])
        assert 10 * np.log10((here / around)[here > here.max() * 0.03].max()) < 10
