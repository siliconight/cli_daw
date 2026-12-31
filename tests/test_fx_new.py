"""Sound effects from words: made sounds, loops, families and the Godot export (milestones F4 to F8)."""

import json
import re
from pathlib import Path

import numpy as np
import pytest

from cli_daw import meter
from cli_daw.errors import DawError
from cli_daw.fx import places, repeats, samples, shape, vary
from cli_daw.fx import project as fx
from cli_daw.fx.make import KINDS, make
from cli_daw.fx.recipes import RECIPES, TONE, TRAITS, Bench, flavor, requests, season, understand
from cli_daw.wavefile import decode, encode

RATE = 48000
CALM = dict.fromkeys(TRAITS, 0)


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
    spec = {"kind": kind, "seconds": 0.6, "seed": 5, **({"patch": {"noise": "pink", "env": [1, 200, 0, 1]}} if kind == "patch" else {})}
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

@pytest.mark.parametrize("kind", sorted(set(RECIPES) - {"hit", "own", "rain", "wind", "stream", "sea", "fire", "woods", "city", "ship", "shield"}))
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
    highs = [np.mean([meter.bands(finished("impact", w, number=n)[1])[3] for n in range(6)]) for w in ("impact", "impact dark")]  # one version alone may differ by 4 dB
    assert highs[1] < highs[0] - 4 and meter.bands(dark[1])[3] < meter.bands(plain[1])[3] - 3
    assert meter.bands(far[1])[3] < meter.bands(plain[1])[3] - 4 and far[2]["seconds"] > plain[2]["seconds"]
    assert meter.bands(heavy[1])[0] > meter.bands(plain[1])[0] + 1 and heavy[2]["seconds"] > plain[2]["seconds"]
    assert "room" in plain[0] and "room" not in finished("impact", "dry impact")[0]


@pytest.mark.parametrize("text,kind", [
    ("rain on a car roof", "rain"), ("car door slam", "door"), ("sword whoosh", "whoosh"), ("spaceship engine room", "ship"), ("glass breaking", "shatter"),
    ("a huge explosion far away", "explosion"), ("shotgun blasts", "gunshot"), ("lightning strike", "thunder"), ("Footsteps in the snow!", "footstep"),
    ("car passing by", "passing"), ("ocean waves", "sea"), ("creature roar", "creature"), ("purple potato", None), ("", None)])
def test_sentences_name_a_kind(text, kind):
    assert understand(text, {})["kind"] == kind


def test_sentences_carry_numbers_traits_and_leftovers():
    asked = understand("12 distant, heavier rifle shots with purple thunder", {})
    assert asked["count"] == 12 and asked["many"] and asked["traits"] == {**CALM, "far": 1, "size": 1}
    assert asked["unknown"] == ["purple"] and asked["also"] == ["thunder"]
    assert understand("less bright", {})["traits"]["bright"] == -1 and not understand("ocean waves", {})["many"]


@pytest.mark.parametrize("text,wanted", [
    ("give me sword and bow shooting sound effects for medieval fighting", ["sword", "bow"]), ("bow and arrow", ["bow"]), ("rain on a car roof", ["rain"]),
    ("medieval fighting sounds", ["whoosh", "sword", "bow", "bow", "armor", "footstep"]), ("crossbow shots and arrows hitting wood", ["bow", "bow"]),
    ("wooden door and metal door", ["door", "door"]), ("space battle sounds", ["laser", "explosion", "shield", "whoosh", "alarm", "ship"]),
    ("heavy footsteps on gravel, slow and echoing", ["footstep"]), ("sword and shield sounds for a knight fight", ["sword", "armor"])])
def test_one_sentence_can_ask_for_several_sounds(text, wanted):
    assert [understand(p, {})["kind"] for p in requests(text, {})[0]] == wanted


def test_a_place_or_a_trait_said_once_belongs_to_all():
    both = [understand(p, {}) for p in requests("distant swords and bows in a cave", {})[0]]
    assert [a["place"] for a in both] == ["cave", "cave"] and [a["traits"]["far"] for a in both] == [1, 1]
    phrases, _ = requests("5 gunshots and 3 footsteps on gravel", {})
    assert [understand(p, {})["count"] for p in phrases] == [5, 3]


# Places

@pytest.mark.parametrize("text,place", [
    ("a gunshot in a small room", "small_room"), ("gunshot outside", "field"), ("footsteps in a huge cathedral", "cathedral"), ("explosion in the street", "street"),
    ("vault door", None), ("car door slam", None), ("rain on a car roof", None), ("traffic in the city", None), ("footsteps on wood", None), ("sword fight in the woods", "forest")])
def test_places_are_understood_and_do_not_change_the_sound_itself(text, place):
    asked = understand(text, {})
    assert asked["place"] == place and asked["traits"]["size"] == 0


@pytest.mark.parametrize("name", places.PLACES)
def test_every_place_answers_and_falls_silent(name):
    echo = places.echoes(name, places.PLACES[name]["seconds"])
    assert np.isfinite(echo).all() and abs((echo**2).sum() / 2 - 1) < 1e-4
    level = [10 * np.log10((part**2).mean() + 1e-12) for part in np.array_split(echo, 8)]
    assert level[-1] < max(level) - 25


def test_the_first_echo_tells_the_size_of_the_place():
    def middle(name):  # when half of what comes back has arrived
        energy = np.cumsum((places.echoes(name, places.PLACES[name]["seconds"]) ** 2).sum(1))
        return np.searchsorted(energy, energy[-1] / 2) / RATE
    assert middle("car") < middle("small_room") < middle("hall") < middle("cathedral") < middle("canyon")


def test_the_same_shot_in_two_places_differs_only_after_the_shot(guns):
    near, far = finished("gunshot", "gunshot in a small room", guns), finished("gunshot", "gunshot in a canyon", guns)

    def level(audio, a, b):
        return 10 * np.log10((audio[round(a * RATE):round(b * RATE)] ** 2).mean() + 1e-12)
    assert near[0]["room"]["place"] == "small_room" and near[0]["channels"] == 2
    drop = [level(x[1], 0, 0.1) - level(x[1], 0.5, 0.7) for x in (near, far)]
    assert drop[0] > drop[1] + 20


# Character

def test_one_microphone_keeps_the_highs_of_a_mono_sound(tmp_path):
    shot = bang(3)
    apart = np.stack([shot[:, 0], np.roll(shot[:, 0], 12)], 1)  # the second microphone hears it a quarter of a millisecond later
    (tmp_path / "a.wav").write_bytes(encode(apart, RATE))
    samples.add(tmp_path / "a.wav", license="CC0", maker="M", page="p", tags=["gunshot", "near", "mid"])
    sound, *_ = finished("gunshot", library=samples.load())
    assert {x["side"] for x in sound["layers"] if "sample" in x} == {"left"}
    layer = next(x for x in sound["layers"] if "sample" in x)
    audio = fx.shape_source(apart, layer)
    assert np.array_equal(audio[:, 0], audio[:, 1])


def test_words_for_taste_add_or_remove_layers():
    def ids(words, kind="impact"):
        return {x["id"] for x in finished(kind, words)[0]["layers"]}
    assert {"crunch", "juice", "alive_1"} <= ids("impact") and "squelch" not in ids("impact")
    assert "squelch" in ids("wet impact") and "squelch" in ids("sword hitting flesh", "sword") and "squelch" not in ids("wet explosion", "explosion")
    assert "crunch" not in ids("smooth impact") and "juice" not in ids("footstep", "footstep") and "alive_5" in ids("lively impact")


def test_a_scary_sound_has_something_alive_in_it():
    calm, scary = finished("door", "door slam"), finished("door", "scary door slam")
    assert "menace" in {x["id"] for x in scary[0]["layers"]} and "menace" not in {x["id"] for x in calm[0]["layers"]}
    assert meter.bands(scary[1])[1] > -20


def test_only_water_drops_are_made_of_plain_tones():
    for kind in set(RECIPES) - {"own"}:
        bench = Bench({}, np.random.RandomState(1), [])
        assert kind == "drop" or not [x for x in RECIPES[kind][0](bench)["layers"] if x.get("make", {}).get("kind") == "tone"], kind


def test_a_struck_spring_falls_as_physics_says():
    sound = make({"kind": "spring", "seconds": 0.4, "seed": 3, "hz": 1000, "glide": 0.03})[:, 0]
    for at in (0.014, 0.02, 0.03):
        part = np.abs(np.fft.rfft(sound[round(at * RATE) - 256:round(at * RATE) + 256] * np.hanning(512), 4096))
        assert np.argmax(part) * RATE / 4096 == pytest.approx(1000 * (0.03 / at) ** 2, rel=0.2)


def test_a_creature_is_close_and_nearly_dry_unless_a_place_is_asked_for():
    """The owner found creatures "too reverbed" when all of them stood in a cave."""
    cave = finished("creature", "creature roar in a cave")[0]["room"]
    assert cave["place"] == "cave" and cave["level_db"] < -7
    sound, audio, facts = finished("creature", "creature roar")
    assert "place" not in sound["room"] and sound["room"]["level_db"] <= -18 and sound["room"]["seconds"] <= 0.6
    assert next(x for x in sound["layers"] if x["id"] == "scrape")["speed"] <= 0.6
    assert meter.bands(audio)[0] > -9 and facts["channels"] == 2


def test_steps_and_knocks_are_not_drums():
    """A tuned drum puts half of its energy in one tone. Recorded steps put 19 percent there."""
    for kind, words in [("footstep", f"footsteps on {s}") for s in ("wood", "stone", "concrete", "tile")] + [("bow", "arrow hit")]:
        shares = []
        for number in range(4):
            power = np.abs(np.fft.rfft(finished(kind, words, number=number)[1][:, 0], 65536)) ** 2
            freq, total = np.fft.rfftfreq(65536, 1 / RATE), np.concatenate([[0], np.cumsum(power)])
            tones = 50 * 2 ** (np.arange(96) / 12)
            low, high = np.searchsorted(freq, tones * 2 ** (-1 / 6)), np.searchsorted(freq, tones * 2 ** (1 / 6))
            shares.append((total[high] - total[low]).max() / total[-1])
        assert np.median(shares) < 0.27 and meter.bands(finished(kind, words)[1])[1] < -5, words  # and nothing hollow


def test_a_hollow_recording_is_passed_over(tmp_path):
    rs, folder = np.random.RandomState(4), tmp_path / "steps"
    folder.mkdir()
    for i in range(6):
        noise = rs.normal(0, 1, (12000, 2)) * np.exp(-np.arange(12000) / 1500)[:, None]
        sound = shape.filtered(noise, "low" if i % 2 else "high", 200 if i % 2 else 900)
        (folder / f"{'dull' if i % 2 else 'crisp'}_{i}.wav").write_bytes(encode(0.8 * sound / np.abs(sound).max(), RATE))
    samples.add(folder, license="CC0", maker="M", page="p", tags=["footstep", "stone"])
    library = samples.load()
    for number in range(4):
        sound, audio, _ = finished("footstep", "footsteps on stone", library, number)
        assert not [x for x in sound["layers"] if "dull" in x.get("sample", "")] and meter.bands(audio)[1] < -9


def test_only_a_step_heard_close_up_has_weight():
    far, near = finished("footstep", "footsteps on wood"), finished("footstep", "close footsteps on wood")
    assert meter.bands(near[1])[0] > meter.bands(far[1])[0] + 4


@pytest.mark.parametrize("text,kind", [("shield block", "armor"), ("energy shield", "shield"), ("knight footsteps", "footstep"), ("woman breathing", "voice"),
                                       ("cape rustle", "cloth"), ("creature scream", "creature"), ("sword draw", "sword"), ("monster grunt", "creature")])
def test_words_that_belong_to_two_kinds(text, kind):
    assert understand(text, {})["kind"] == kind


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
    code, out = daw("fx", "new", root, "two quixotic clicks")
    made = out["result"]
    assert code == 0 and made["sounds"] == ["click_01", "click_02"] and made["unknown"] == ["quixotic"]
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


def test_two_sounds_from_one_sentence_are_one_step_and_can_move_to_another_place(daw, tmp_path):
    root = tmp_path / "game"
    code, out = daw("fx", "new", root, "sword and bow shooting sounds in a cave", "--count", "2")
    made = out["result"]
    assert code == 0 and [m["kind"] for m in made["families"]] == ["sword", "bow"] and made["revision"] == 2
    assert len(list(Path(made["folder"]).glob("*.wav"))) == 4
    bow = made["families"][1]["family"]
    assert daw("fx", "change", root, bow, "outside")[0] == 0
    sounds = fx.FxProject.open(root).song["sounds"]
    assert {s["room"]["place"] for n, s in sounds.items() if n.startswith(bow)} == {"field"}
    assert {s["room"]["place"] for n, s in sounds.items() if n.startswith("sword")} == {"cave"}
    assert daw("fx", "new", root, "sword and bow", "--name", "both")[1]["error"]["code"] == "invalid_input"


def test_a_folder_for_godot(daw, tmp_path):
    root = tmp_path / "game"
    daw("fx", "new", root, "3 clicks")
    daw("fx", "new", root, "alarm")
    folder = Path(daw("fx", "export", root, "--for", "godot")[1]["result"]["folder"])
    assert {p.name for p in folder.iterdir()} == {"click_01.wav", "click_02.wav", "click_03.wav", "click.tres", "alarm.wav", "RIGHTS.txt", "sources.json", "HOW_TO_USE.txt"}
    text = (folder / "click.tres").read_text()
    assert text.startswith('[gd_resource type="AudioStreamRandomizer" load_steps=4 format=3]') and "streams_count = 3" in text
    assert [n for n in re.findall(r'path="(.+?)"', text) if (folder / n).exists()] == ["click_01.wav", "click_02.wav", "click_03.wav"]
    assert b"smpl" in (folder / "alarm.wav").read_bytes() and b"smpl" not in (folder / "click_01.wav").read_bytes()


def test_a_layer_cannot_loop_in_a_sound_that_ends(daw, tmp_path):
    song = fx.empty("x")
    song["sounds"]["a"] = {"seconds": 1, "layers": [{"id": "x", "loop": True, "make": {"kind": "noise", "seconds": 1}}]}
    with pytest.raises(DawError, match="can only loop"):
        fx.check(song)


def test_effects_never_pass_through_the_music_master():
    """Music has a compressor, glue and width on its master. Effects have a chain of their own, and may share only the meters,
    the step that makes smaller copies of finished files, a list of words that touches no sound, and whose sounds are whose."""
    folder, shared = Path(fx.__file__).parent, {"meter", "errors", "files", "paths", "project", "wavefile"}
    for file in folder.glob("*.py"):
        used = set(re.findall(r"^from \.\.(\w+) import|^from \.\. import (\w+)", file.read_text(encoding="utf-8"), re.M))
        assert {a or b for a, b in used} <= shared | {"archive", "sandbox", "delivery", "thesaurus", "by_hand"}, file.name
    used = set(re.findall(r"^from \.(\w+) import|^from \. import (\w+)", (folder.parent / "delivery.py").read_text(encoding="utf-8"), re.M))
    assert {a or b for a, b in used} <= shared
    for lists, needs in (("thesaurus", {"vocabulary"}), ("vocabulary", set())):
        used = set(re.findall(r"^from \.(\w+) import|^from \. import (\w+)", (folder.parent / f"{lists}.py").read_text(encoding="utf-8"), re.M))
        assert {a or b for a, b in used} <= needs, lists


def test_explosions_do_not_run_out_of_differences():
    """Blasts once differed so little that most were thrown away, and a family came out short."""
    family = {"words": "explosion", "kind": "explosion", "seed": 7, "count": 6}
    sounds, facts = vary.grow(family, {})
    assert len(sounds) == 6 and facts["tried"] <= 24 and facts["closest_db"] >= vary.ALIKE


def test_real_glass_water_and_coins_lead_when_there_are_recordings(tmp_path):
    from cli_daw.fx.recipes import impact, pickup, shatter
    origin = {"license": "CC0-1.0"}
    library = {f"{tag}_{i}": {"tags": tag.split("_"), "seconds": 0.4, "loudness": -16.0, "bands": [-40, -30, -12, -2, -6], "origin": origin}
               for tag in ("glass_break", "coin", "body_hit") for i in range(4)}
    for recipe, words, start in ((shatter, ["glass"], "glass_break"), (pickup, ["coin"], "coin"), (impact, ["punch"], "body_hit")):
        sound = recipe(Bench(library, np.random.RandomState(3), words))
        assert any(str(layer.get("sample", "")).startswith(start) for layer in sound["layers"]), recipe.__name__


@pytest.mark.parametrize("words", ["alarm", "siren", "klaxon", "engine", "car passing by", "creature roar", "explosion"])
def test_no_level_is_spent_on_what_nobody_hears(words):
    """Alarms once were a constant push with a faint horn on top."""
    family = {"words": words, "kind": understand(words, {})["kind"], "seed": 7, "count": 1}
    shelf = vary.Shelf({})
    sound, ready = vary.plan(family, {}, 0, shelf)
    audio, facts, _ = vary.complete(sound, ready, family["kind"], understand(words, {})["traits"])
    power = (np.abs(np.fft.rfft(audio, 1 << 20, axis=0)) ** 2).sum(1)
    assert power[:20 * (1 << 20) // 48000].sum() < 0.03 * power.sum()


@pytest.mark.parametrize("kind", sorted(set(RECIPES) - {"own"}))
def test_a_long_wish_never_makes_two_layers_with_one_name(kind):
    """Two layers with one name would become one of them, twice."""
    asked = understand(f"juicy crunchy scary wet alive metal ship {RECIPES[kind][1].split(' ')[0]}", {})
    for number in range(12):
        bench = Bench({}, np.random.RandomState(number), asked["details"], "", dict(asked["traits"]))
        names = [x["id"] for x in flavor(season(bench, RECIPES[kind][0](bench), kind), bench.traits)["layers"]]
        assert len(names) == len(set(names)) <= 16, names


def test_far_away_the_highs_come_first_and_the_lows_go_on():
    click = np.zeros((4800, 2))
    click[0] = 1

    def heard(audio, low, high):
        power = (shape.filtered(shape.filtered(audio, "high", low), "low", high) ** 2).sum(1)
        return [int(np.searchsorted(np.cumsum(power) / power.sum(), share)) for share in (0.1, 0.9)]
    far = shape.away(click, 1500)
    (low_begins, low_ends), (high_begins, high_ends) = heard(far, 40, 160), heard(far, 1800, 8000)
    assert high_begins < low_begins and high_ends * 2 < low_ends
    assert heard(shape.away(click, 100), 40, 160)[1] < low_ends / 3
    assert meter.bands(far)[3] < meter.bands(shape.away(click, 200))[3] - 5


def test_only_loud_things_roll_in_from_afar():
    near, far = finished("thunder", "thunder")[0], finished("thunder", "distant thunder")[0]
    assert "meters" not in near and far["meters"] >= 1000 and far["seconds"] > near["seconds"]
    assert finished("explosion", "explosion far away")[0]["meters"] and "meters" not in finished("footstep", "distant footsteps")[0]


@pytest.mark.parametrize("name", sorted(places.PLACES))
def test_a_place_never_covers_the_sound(name):
    """What comes back stays under the sound, and leaves the lows to it."""
    noise = np.random.RandomState(1).normal(0, 0.1, (9600, 2)) * np.exp(-np.arange(9600) / 1500)[:, None]
    noise = noise.mean(1, keepdims=True) * [1, 1]
    place = places.PLACES[name]
    back = places.around(noise, name, place["seconds"], place["level"])
    back[:len(noise)] -= noise
    assert (back**2).sum() < (noise**2).sum()
    if name not in places.OPEN:
        assert meter.bands(back)[0] < -15


@pytest.mark.parametrize("words,name", [("creature roar with a reverse echo", "reverse"), ("laser, oil can delay", "oil"), ("spell with a tape echo", "tape"), ("click with slapback", "slap"),
                                        ("reverse whoosh", None), ("echoing gunshot", None)])
def test_an_echo_is_named_in_plain_words(words, name):
    assert understand(words, {})["echo"] == name and understand(words, {})["unknown"] in ([], ["reverse"])


def test_every_sound_of_a_sentence_gets_the_echo():
    assert requests("swords and bows in a cave with a tape echo", {})[0] == ["swords in a cave with a tape echo", "bows in a cave with a tape echo"]


@pytest.mark.parametrize("name", sorted(repeats.ECHOES))
def test_echoes_stay_under_the_sound_and_out_of_its_way(name):
    about, sound = repeats.ECHOES[name], np.zeros((24000, 2))
    sound[:4800] = (np.random.RandomState(2).normal(0, 0.2, 4800) * np.exp(-np.arange(4800) / 900))[:, None]
    result = repeats.echoed(sound, name)
    wet = result.copy()
    wet[:len(sound)] -= sound
    power = (wet**2).sum(1)
    assert 10 * np.log10(power.sum() / (sound**2).sum()) == pytest.approx(about["level"], abs=0.1)
    assert power[:round(about["seconds"] * RATE * 0.5)].sum() < 0.05 * power.sum()  # the attack stays clear
    assert meter.bands(wet)[0] < -15 and meter.bands(wet)[4] < meter.bands(sound)[4] - 6 and np.abs(result[-200:]).max() < 1e-3
    left, right = (wet**2).sum(0)
    assert abs(10 * np.log10(left / right)) < 3 and (wet.mean(1) ** 2).sum() > 0.7 * (left + right) / 2


def test_a_reverse_echo_swells():
    sound = np.zeros((24000, 2))
    sound[:12000] = (np.random.RandomState(2).normal(0, 0.2, 12000) * np.exp(-np.arange(12000) / 2500))[:, None]
    wet = repeats.echoed(sound, "reverse")
    wet[:len(sound)] -= sound
    first = np.convolve((wet[:round(0.55 * RATE)] ** 2).sum(1), np.ones(1200), "same")
    assert np.argmax(first) > 0.4 * RATE and first[round(0.1 * RATE)] < first.max() / 10


def test_a_loop_says_that_it_has_no_room_for_echoes(daw, tmp_path):
    code, out = daw("fx", "new", tmp_path / "x", "rain with a tape echo")
    assert code != 0 and "echoes" in out["error"]["message"]


def test_near_and_distant_sounds_of_one_kind_are_both_made(tmp_path, monkeypatch):
    from cli_daw import studio
    from cli_daw.fx.recipes import requests, understand
    assert requests("4 gunshots, 3 distant gunshots, 3 explosions", {})[0] == ["4 gunshots", "3 distant gunshots", "3 explosions"]
    assert len(requests("lasers and lasers", {})[0]) == 1
    assert not understand("loopable rain", {})["unknown"]
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(tmp_path / "Library"))
    made = studio.make_effects("2 laser shots, 2 distant laser shots")
    assert sorted(made["sounds"]) == ["distant_laser_shot", "laser_shot"] and all(len(s) == 2 for s in made["sounds"].values())


# Real backgrounds and everyday things

@pytest.fixture
def outdoors(tmp_path):
    folder = tmp_path / "outdoors"
    folder.mkdir()
    rs = np.random.default_rng(4)
    for name, seconds in (("rain_01", 6), ("rain_skylight_01", 6), ("river_01", 6), ("ocean_01", 6), ("candle_crackle_01", 6), ("forest_ambience_01", 6), ("kitchen_01", 0.5),
                          ("kitchen_02", 0.7), ("crow_call_01", 0.8), ("airplane_flyby_01", 4), ("dryer_01", 0.6), ("wood_hit_01", 0.3)):
        (folder / f"{name}.wav").write_bytes(encode(shape.fade(rs.normal(0, 0.1, (round(seconds * RATE), 2)), 0.001, 0.01), RATE))
    samples.add(folder, license="CC0", maker="M", page="p", split=False)
    return samples.load()


@pytest.mark.parametrize("words,kind,recording", [
    ("rain", "rain", "rain_"), ("rain on a roof", "rain", "rain_skylight_01"), ("river", "stream", "river_01"), ("ocean waves", "sea", "ocean_01"),
    ("campfire", "fire", "candle_crackle_01"), ("forest ambience", "woods", "forest_ambience_01"), ("plane flyby", "passing", "airplane_flyby_01"),
    ("kitchen sounds", "foley", "kitchen_"), ("crow calls", "foley", "crow_call_01"), ("dryer door slam", "foley", "dryer_01")])
def test_real_recordings_lead_when_there_are_some(outdoors, words, kind, recording):
    asked = understand(words, outdoors)
    assert asked["kind"] == kind and not asked["unknown"], asked
    sound, audio, facts = finished(kind, words, outdoors)
    lead = max((x for x in sound["layers"] if x["id"] == "recording"), key=lambda x: x["gain_db"])
    assert lead["sample"].startswith(recording) and np.isfinite(audio).all() and facts["loudness"] > -45
    if facts["loop"]:
        seam, usual = jump(audio)
        assert seam <= usual + 0.5


def test_a_place_does_not_become_the_sound(outdoors):
    asked = understand("footsteps in a kitchen", outdoors)
    assert asked["kind"] == "footstep" and not asked["also"]
    assert understand("wooden door slam", outdoors)["kind"] == "door"
    assert understand("log fire", outdoors)["kind"] == "fire"
    assert understand("footstep foley", outdoors)["kind"] == "footstep" and understand("foley", outdoors)["kind"] == "foley"
    assert understand("woods", {})["kind"] == understand("in the forest", {})["kind"] == "woods" and understand("purple potato in the forest", {})["kind"] is None
