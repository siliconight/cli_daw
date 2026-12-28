"""Sounds built from layers with a role each: found by plain words, sound in every sense, and changed by words for the stuff itself."""

from argparse import Namespace

import numpy as np
import pytest

from cli_daw.fx import bones, commands, layered, vary
from cli_daw.fx import project as fx
from cli_daw.fx.make import make

RATE = 48000
NAMES = sorted(layered.LAYERED)


def grown(name, words="", count=2):
    family = {"kind": layered.KIND, "words": f"{name}, {words}" if words else name, "seed": 1, "count": count}
    sounds, facts = vary.grow(family, {})
    return family, sounds, facts


def heard(sound):
    return fx.mix(sound, lambda x: fx.shape_source(make(x["make"]), x))


def share(audio, lo, hi):
    power, hz = np.abs(np.fft.rfft(audio.mean(1))) ** 2, np.fft.rfftfreq(len(audio), 1 / RATE)
    return power[(hz >= lo) & (hz < hi)].sum() / power.sum()


@pytest.mark.parametrize("name", NAMES)
def test_every_sound_can_be_saved_and_starts_ends_and_carries_as_it_should(name):
    thing = layered.LAYERED[name]
    family, sounds, facts = grown(name, count=1)
    data = fx.empty("Layers")
    data["families"], data["sounds"] = {name: family}, {name: {**sounds[0], "family": name}}
    fx.check(data)
    audio, about = heard(sounds[0])
    mono = audio.mean(1)
    assert np.isfinite(audio).all() and about["channels"] == 1 and about["peak_db"] <= fx.CEILING + 0.1
    assert abs(facts["loudness"] - thing.level) < 1.5 and not facts["faults"]
    if thing.loop:
        assert len(mono) == round(thing.seconds * RATE)
        assert abs(mono[0] - mono[-1]) < 1.2 * np.percentile(np.abs(np.diff(mono)), 99.9) + 1e-3
    else:
        assert abs(mono[0]) < 0.02 and np.abs(mono[-240:]).max() < 0.01 * np.abs(mono).max()
        assert "room" in sounds[0]  # nothing is presented bare
    if name != "heart_beat":
        assert share(audio, 150, 12000) > 0.2  # more than a speaker of a laptop leaves out


def test_versions_differ_and_the_same_seed_gives_the_same_sound():
    _, (a, b), facts = grown("slime_slap")
    assert facts["count"] == 2 and facts["closest_db"] >= 1.5 and a != b
    assert grown("slime_slap")[1] == [a, b]


@pytest.mark.parametrize(("words", "name", "more"), [
    ("a bone breaks", "bone_break", ""), ("crunchy gory bone break", "wet_bone_break", "crunchy"), ("heartbeat", "heart_beat", ""), ("thick slime slap", "slime_slap", "thick"),
    ("sticky slime pulled apart", "slime_pull", ""), ("alien egg hatching", "egg_hatch", ""), ("a zipper", "zipper_open", "a"), ("wet monster chewing", "monster_chew", "wet"),
    ("boot pulled free from thick sludge", "sludge_pull", ""), ("something dragged", None, ""), ("a bottle breaking", None, ""), ("monster growl", None, ""),
    ("heavy footsteps on stone", None, ""), ("5 wet footsteps in mud", None, ""), ("sword clash", None, ""), ("skeleton bones rattling", None, ""), ("creature dragon roar", None, "")])
def test_plain_words_find_them_and_leave_the_others_alone(words, name, more):
    found = layered.asked(words)
    assert (found and (found[0].name, found[1])) == ((name, more) if name else None)


@pytest.mark.parametrize(("words", "name"), [
    ("finger snaps", "bone_snap"), ("an axe chopping through bone", "bone_chop"), ("a mace crushing ribs", "rib_crush"), ("skull crack", "skull_split"), ("a bone splinters", "bone_splinter"),
    ("neck snap", "spine_crackle"), ("a sword cuts off an arm", "limb_sever"), ("blade twisted in the bone", "bone_grind"), ("long smeared bone crunch", "bone_smear"), ("a finishing blow", "bone_finisher"),
    ("a treasure chest breaks", None), ("a sword pulled from its sheath", None)])
def test_the_ways_to_break_a_bone_have_words_of_their_own(words, name):
    found = layered.asked(words)
    assert (found and found[0].name) == name


def test_a_fight_gets_many_kinds_of_breaking_bones_short_and_long(tmp_path):
    _, facts, _ = asks(tmp_path / "e", "bone breaks for a medieval hack and slash")
    assert [f["family"] for f in facts["families"]] == bones.BREAKS and not facts["unknown"]
    _, few, _ = asks(tmp_path / "f", "4 different bone breaks", count=None)
    assert len(few["sounds"]) == 4 and [f["family"] for f in few["families"]][::3] == ["bone_snap", "bone_finisher"]
    seconds = {n: max(x["seconds"] for x in grown(n, count=1)[1]) for n in ("bone_snap", "bone_finisher")}
    assert seconds["bone_finisher"] > 4 * seconds["bone_snap"]
    assert bones.whole_set("medieval sword fight") is None


def test_one_word_does_not_take_a_sentence_about_something_else():
    assert layered.asked("bone dragon roar", other=True) is None
    assert layered.asked("bone break", other=True)[0].name == "bone_break"


def test_words_for_the_stuff_are_apart_from_each_other_and_from_the_rest():
    assert layered.stuff("much thicker, less sticky in a cave")[0] == {"thick": 2, "sticky": -1, "bubbly": 0, "wet": 0, "springy": 0}
    assert layered.stuff("wetter and runnier")[0] == {"thick": -1, "sticky": 0, "bubbly": 0, "wet": 1, "springy": 0}
    assert "cave" in layered.stuff("wetter, in a cave")[1] and "wet" not in layered.stuff("wetter, in a cave")[1]


def test_each_quality_changes_its_own_layers():
    def levels(words):
        return {x["id"]: (x["db"], x["make"]["patch"].get("grains", {}).get("count")) for x in layered.build("goo_peel", 1, 0, {}, words)["layers"]}
    plain, sticky, bubbly = levels(""), levels("stickier"), levels("bubblier")
    assert sticky["stretch"][0] > plain["stretch"][0] and sticky["pockets"] == plain["pockets"]
    assert bubbly["pockets"][0] > plain["pockets"][0] and bubbly["stretch"] == plain["stretch"]
    thick, thin = (layered.build("goo_peel", 1, 0, {}, w)["seconds"] for w in ("thicker", "runnier"))
    assert thick > thin
    assert "rebound" in levels("bouncier")


def test_a_recording_leads_and_the_made_layer_steps_back():
    library = {f"slime_{i}": {"tags": ["slime", "squelch", "wet"], "seconds": 0.4, "loudness": -16.0, "bands": [-20, -8, -4, -8, -14], "origin": {"license": "CC0-1.0"}} for i in range(4)}
    alone = {x["id"]: x["db"] for x in layered.build("slime_slap", 1, 0, {})["layers"]}
    led = layered.build("slime_slap", 1, 0, library)["layers"]
    recorded = [x for x in led if "sample" in x]
    assert len(recorded) == 2 and len({x["sample"] for x in recorded}) == 2
    levels = {x["id"]: x["db"] for x in led}
    assert levels["squelch_low"] < alone["squelch_low"] - 3 and abs(levels["drops"] - alone["drops"]) <= 3


def asks(root, text, **more):
    return commands.make(Namespace(**{"project": str(root), "text": text, "count": 1, "seconds": None, "name": None, "seed": 1, **more}))


def test_a_sentence_can_mix_them_with_others_and_say_how_they_are(tmp_path):
    project, facts, _ = asks(tmp_path / "a", "a laser, a zipper and an alien egg hatching, runnier and wetter")
    assert sorted(f["family"] for f in facts["families"])[0] == "egg_hatch" and len(facts["families"]) == 3
    assert "runnier" in project.song["families"]["egg_hatch"]["words"] and not facts["unknown"]


@pytest.mark.parametrize(("text", "name"), [("an alien egg hatching, runnier and wetter", "egg_hatch"), ("crunchy gory bone break", "wet_bone_break"), ("a scary bone break, darker", "bone_break")])
def test_words_after_a_comma_and_words_of_character_stay_with_the_sound(tmp_path, text, name):
    _, facts, _ = asks(tmp_path / "c", text)
    assert [f["family"] for f in facts["families"]] == [name] and not facts["unknown"]


def test_no_layer_shares_a_name_with_what_the_words_of_character_add():
    for words in ("crunchy juicy gory scary alive", "much stickier and bouncier"):
        for name in NAMES:
            family = {"kind": layered.KIND, "words": f"{name}, {words}", "seed": 1, "count": 1}
            sound = vary._layered(family, vary.asked_for(family, {}), 0, {})
            ids = [x["id"] for x in sound["layers"]]
            assert len(ids) == len(set(ids)) <= 24, name


def test_what_is_not_understood_beside_them_is_said(tmp_path):
    _, facts, _ = asks(tmp_path / "d", "a zipper and a glorbnax")
    assert [f["family"] for f in facts["families"]] == ["zipper_open"] and "glorbnax" in facts["unknown"]


def test_a_change_understands_the_stuff_and_the_place(tmp_path):
    project, _, _ = asks(tmp_path / "b", "slime slap")
    before = project.song["sounds"]
    changed, _, _ = commands.change(Namespace(project=str(tmp_path / "b"), name="slime_slap", text="much stickier, in a cave", count=None))
    assert changed.song["sounds"] != before and "stickier" in changed.song["families"]["slime_slap"]["words"]


@pytest.mark.parametrize("text", ["bow shot", "distant bow shots in a cave", "medieval fighting sounds", "sword clashes and bow shots in a cave", "4 sword swings, 4 bow shots, 4 arrow hits"])
def test_a_plain_bow_shot_is_the_layered_release_and_keeps_what_was_said_once_for_all(tmp_path, text):
    project, facts, _ = asks(tmp_path / "g", text, count=None if text[0] == "4" else 1)
    families = project.song["families"]
    (name, shot), = ((n, f) for n, f in families.items() if f["words"].startswith("bow_loose"))
    assert name.startswith("bow") and shot["kind"] == layered.KIND
    assert not any(f["kind"] == "bow" and "hit" not in f["words"] for f in families.values())  # hits still have their recipe
    mine = [s for s in project.song["sounds"].values() if s["family"] == name]
    assert len(mine) == (4 if text[0] == "4" else 1)
    if "cave" in text:
        assert all(s["room"]["place"] == "cave" for s in project.song["sounds"].values())
    assert "bow_loose" not in facts["unknown"]


def test_a_place_and_an_echo_that_are_said_once_belong_to_every_sound(tmp_path):
    project, facts, _ = asks(tmp_path / "h", "a zipper, a gunshot and a bone break in a cave")
    assert len(facts["families"]) == 3 and all(s["room"]["place"] == "cave" for s in project.song["sounds"].values())
    project, facts, _ = asks(tmp_path / "i", "a bow shot and a skull crack with a tape echo")
    assert len(facts["families"]) == 2 and all(s["echo"]["kind"] == "tape" for s in project.song["sounds"].values())
