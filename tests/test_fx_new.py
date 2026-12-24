"""Sound effects from words: made sounds, loops, families and the Godot export (milestones F4 to F8)."""

import json
import re
from pathlib import Path

import numpy as np
import pytest

from cli_daw import meter
from cli_daw.errors import DawError
from cli_daw.fx import project as fx
from cli_daw.fx import samples, shape, vary
from cli_daw.fx.make import KINDS, make
from cli_daw.fx.recipes import RECIPES, TONE, understand
from cli_daw.wavefile import decode, encode

RATE = 48000
CALM = dict.fromkeys(("size", "far", "bright", "wet", "rough", "long"), 0)


def bang(seed, seconds=1.6, rate=RATE):
    rs = np.random.RandomState(seed)
    t = np.arange(round(seconds * rate)) / rate
    noise = shape.filtered(rs.normal(0, 1, (len(t), 2)), "low", rs.uniform(1500, 9000))
    sound = noise * (np.exp(-t / rs.uniform(0.02, 0.09)) + 0.02 * np.exp(-t / 0.4))[:, None]
    return np.vstack([np.zeros((480, 2)), 0.9 * sound / np.abs(sound).max()])


@pytest.fixture
def guns(tmp_path):
    """A small library: near and far shots, with a sheet that describes them."""
    folder = tmp_path / "guns"
    folder.mkdir()
    rows = ["Filename,Description"]
    for i in range(10):
        (folder / f"G_{i}.wav").write_bytes(encode(bang(i), RATE))
        rows.append(f'G_{i}.wav,"Model {i}, {"pistol" if i % 4 < 2 else "rifle"}, gunshot, {"near" if i % 2 else "mid"} distance"')
    (folder / "sheet.csv").write_text("\n".join(rows))
    samples.add(folder, license="CC0", maker="M", page="p")
    return samples.load()


def finished(kind, words=None, library=None, number=0, **more):
    family = {"kind": kind, "words": words or kind, "seed": 1, "count": 1, **more}
    library = library or {}
    sound, ready = vary.plan(family, library, number, vary.Shelf(library))
    return sound, *vary.balance(sound, ready, kind, understand(family["words"], library)["traits"])


# Made sounds

@pytest.mark.parametrize("kind", KINDS)
def test_made_sounds_repeat_exactly_and_a_new_seed_differs(kind):
    spec = {"kind": kind, "seconds": 0.6, "seed": 5}
    one = make(spec)
    assert np.array_equal(one, make(spec)) and one.shape == (28800, 2) and np.isfinite(one).all()
    assert abs(np.abs(one).max() - 1) < 1e-9
    if kind != "engine":
        assert not np.array_equal(one, make({**spec, "seed": 6}))


# Loops

def jump(audio):
    """The step in level where the loop starts again, and the largest that is usual inside it."""
    twice = np.vstack([audio[-24000:], audio[:24000]])

    def level(x):
        return 10 * np.log10((x[:len(x) // 2400 * 2400] ** 2).reshape(-1, 4800).mean(1) + 1e-12)
    return abs(np.diff(level(twice))[9]), np.abs(np.diff(level(audio))).max()


def test_a_steady_sound_runs_into_its_own_beginning():
    noise = make({"kind": "noise", "seconds": 5})
    for length in (4 * RATE, 9 * RATE + 7):  # shorter, and much longer than the recording
        loop = shape.around(noise, length)
        assert len(loop) == length
        seam, usual = jump(loop)
        assert seam <= max(usual, 1.0)
        assert np.abs(loop[0] - loop[-1]).max() < np.abs(np.diff(loop, axis=0)).max()


def test_alike_ends_do_not_swell():
    tone = np.repeat(np.sin(2 * np.pi * 100 * np.arange(3 * RATE) / RATE)[:, None], 2, 1)
    assert np.abs(shape.around(tone, 2 * RATE)).max() < 1.02


@pytest.mark.parametrize("kind", ["rain", "engine", "alarm", "sea"])
def test_loops_have_no_seam_and_keep_the_room_going(kind):
    sound, audio, facts = finished(kind, seconds=4)
    assert facts["loop"] and len(audio) == 4 * RATE
    step = np.abs(audio[0] - audio[-1]).max()
    assert step <= np.abs(np.diff(audio, axis=0)).max()
    if kind != "alarm":
        seam, usual = jump(audio)
        assert seam <= usual + 0.5


def test_a_loop_is_marked_in_the_file_and_can_still_be_read():
    data = encode(np.random.default_rng(1).normal(0, 0.1, (1001, 2)), RATE, 1, loop=True)
    at = data.index(b"smpl")
    words = [int.from_bytes(data[at + 8 + 4 * i:at + 12 + 4 * i], "little") for i in range(15)]
    assert at % 2 == 0 and int.from_bytes(data[at + 4:at + 8], "little") == 60 == len(data) - at - 8
    assert words[7] == 1 and words[10] == 0 and words[11:13] == [0, 1000]  # one loop, forward, first to last frame
    assert int.from_bytes(data[4:8], "little") == len(data) - 8 and len(decode(data).samples) == 1001


# Recipes

@pytest.mark.parametrize("kind", sorted(set(RECIPES) - {"hit", "rain", "wind", "stream", "sea", "fire", "city", "ship", "shield"}))
def test_every_kind_makes_a_valid_sound_with_an_empty_library(kind):
    sound, audio, facts = finished(kind)
    fx.check({"schema_version": 1, "project_id": "0" * 36, "name": "x", "assets": {}, "sounds": {"x": sound}})
    assert facts["peak_db"] <= -0.98 and facts["loudness"] > -45 and np.isfinite(audio).all()
    if not facts["loop"]:
        assert np.abs(audio[-24:]).max() < 0.01 * np.abs(audio).max()
        loud = np.abs(audio).max(1)
        assert facts["seconds"] > 0.05 and np.argmax(loud > loud.max() * 0.001) < RATE // 100


@pytest.mark.parametrize("kind", ["gunshot", "footstep", "door", "impact", "laser", "whoosh"])
def test_sounds_are_not_dull_or_boomy(kind):
    for number in range(3):
        _, audio, _ = finished(kind, number=number)
        bands = meter.bands(audio)
        assert bands[0] <= TONE[kind][0] + 2.5 and bands[3] >= TONE[kind][1] - 4


def test_words_change_the_sound_in_the_right_direction():
    plain = finished("impact")
    dark, far, heavy = (finished("impact", f"impact {w}") for w in ("dark", "far away", "heavy"))
    assert meter.bands(dark[1])[3] < meter.bands(plain[1])[3] - 4
    assert meter.bands(far[1])[3] < meter.bands(plain[1])[3] - 4 and far[2]["seconds"] > plain[2]["seconds"]
    assert meter.bands(heavy[1])[0] > meter.bands(plain[1])[0] + 1 and heavy[2]["seconds"] > plain[2]["seconds"]
    assert "room" in plain[0] and "room" not in finished("impact", "dry impact")[0]


@pytest.mark.parametrize("text,kind", [
    ("rain on a car roof", "rain"), ("car door slam", "door"), ("sword whoosh", "whoosh"), ("spaceship engine room", "ship"), ("glass breaking", "shatter"),
    ("a huge explosion far away", "explosion"), ("shotgun blasts", "gunshot"), ("lightning strike", "thunder"), ("Footsteps in the snow!", "footstep"),
    ("car passing by", "passing"), ("ocean waves", "sea"), ("creature roar", None), ("", None)])
def test_sentences_name_a_kind(text, kind):
    assert understand(text, {})["kind"] == kind


def test_sentences_carry_numbers_traits_and_leftovers():
    asked = understand("12 distant, heavier rifle shots with purple thunder", {})
    assert asked["count"] == 12 and asked["many"] and asked["traits"] == {**CALM, "far": 1, "size": 1}
    assert asked["unknown"] == ["purple"] and asked["also"] == ["thunder"]
    assert understand("less bright", {})["traits"]["bright"] == -1 and not understand("ocean waves", {})["many"]


# Families

def test_a_family_is_varied_even_repeatable_and_made_from_what_was_asked(guns):
    family = {"kind": "gunshot", "words": "gunshot", "seed": 3, "count": 10}
    shelf = vary.Shelf(guns)
    sounds, facts = vary.grow(family, guns, shelf)
    assert facts["count"] == 10 and facts["closest_db"] >= vary.ALIKE
    assert json.dumps(sounds) == json.dumps(vary.grow(family, guns, shelf)[0])
    loud = [fx.mix({**s, "layers": [{**x, "asset": x.get("sample", "")} if "sample" in x else x for x in s["layers"]]},
                   lambda x: fx.shaped(x, shelf))[1] for s in sounds]
    levels = [f["loudness"] for f in loud]
    assert max(levels) - min(levels) <= 0.3 and all(f["peak_db"] <= -0.98 for f in loud)
    pistols = {n for n, i in guns.items() if "pistol" in i["tags"]}
    sounds, _ = vary.grow({**family, "words": "pistol", "count": 2}, guns, shelf)
    assert {x["sample"] for s in sounds for x in s["layers"] if "sample" in x} <= pistols


def test_the_loudest_moment_does_not_depend_on_level_or_on_silence_after_it():
    shot = bang(4)
    loud = meter.momentary(shot)
    assert abs(meter.momentary(shot * 0.1) - loud + 20) < 0.01 and abs(meter.momentary(np.vstack([shot, np.zeros((RATE, 2))])) - loud) < 0.05


def test_twins_are_found_and_strangers_are_not():
    one, other = bang(1), bang(2)
    prints = vary.fingerprint(one)
    assert vary.distance(prints, vary.fingerprint(one * 0.3)) < 0.1 and vary.distance(prints, vary.fingerprint(other)) > vary.ALIKE


def test_recordings_with_conditions_are_never_picked(tmp_path):
    for i in range(3):
        (tmp_path / f"{i}.wav").write_bytes(encode(bang(i), RATE))
        samples.add(tmp_path / f"{i}.wav", license="CC-BY 4.0", maker="M", page="p", tags=["gunshot", "near", "mid"])
    sound, *_ = finished("gunshot", library=samples.load())
    assert all("make" in x for x in sound["layers"])


# Commands

def test_new_change_vary_and_undo(daw, guns, tmp_path):
    root = tmp_path / "game"
    code, out = daw("fx", "new", root, "two purple clicks")
    made = out["result"]
    assert code == 0 and made["sounds"] == ["click_01", "click_02"] and made["unknown"] == ["purple"]
    assert len(list(Path(made["folder"]).glob("*.wav"))) == 2
    assert daw("fx", "new", root, "potato")[1]["error"]["code"] == "not_understood"
    assert daw("fx", "vary", root, "gunshot", "--from", "rifle", "--count", "3")[1]["result"]["recordings"] >= 1
    before = fx.FxProject.open(root).song
    code, out = daw("fx", "change", root, "gunshot", "further away")
    after = fx.FxProject.open(root).song
    assert code == 0 and after["families"]["gunshot"]["words"].endswith("further away") and after["sounds"]["click_01"] == before["sounds"]["click_01"]
    assert after["sounds"]["gunshot_01"] != before["sounds"]["gunshot_01"]
    daw("fx", "undo", root)
    assert fx.FxProject.open(root).song["sounds"] == before["sounds"]
    assert daw("fx", "change", root, "gunshot", "bananas")[1]["error"]["code"] == "not_understood"
    assert daw("fx", "vary", root, "gunshot", "--from", "cannon")[1]["error"]["code"] == "sample_missing"


def test_a_folder_for_godot(daw, tmp_path):
    root = tmp_path / "game"
    daw("fx", "new", root, "3 clicks")
    daw("fx", "new", root, "alarm")
    folder = Path(daw("fx", "export", root, "--for", "godot")[1]["result"]["folder"])
    assert {p.name for p in folder.iterdir()} == {"click_01.wav", "click_02.wav", "click_03.wav", "click.tres", "alarm.wav", "sources.json", "HOW_TO_USE.txt"}
    text = (folder / "click.tres").read_text()
    assert text.startswith('[gd_resource type="AudioStreamRandomizer" load_steps=4 format=3]') and "streams_count = 3" in text
    assert [n for n in re.findall(r'path="(.+?)"', text) if (folder / n).exists()] == ["click_01.wav", "click_02.wav", "click_03.wav"]
    assert b"smpl" in (folder / "alarm.wav").read_bytes() and b"smpl" not in (folder / "click_01.wav").read_bytes()


def test_a_layer_cannot_loop_in_a_sound_that_ends(daw, tmp_path):
    song = fx.empty("x")
    song["sounds"]["a"] = {"seconds": 1, "layers": [{"id": "x", "loop": True, "make": {"kind": "noise", "seconds": 1}}]}
    with pytest.raises(DawError, match="can only loop"):
        fx.check(song)
