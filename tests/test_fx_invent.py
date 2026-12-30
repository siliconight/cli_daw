"""Sounds that nobody wrote a recipe for: they are designed on the spot, but only when nothing that is known fits."""

import json
from argparse import Namespace
from pathlib import Path

import numpy as np
import pytest

import cli_daw
from cli_daw import mcp, studio
from cli_daw.errors import DawError
from cli_daw.fx import commands, invent, layered, samples, vary

NEW = {  # what is asked for, and parts that have to be in the design
    "a giant stone golem waking up": ["huge stone rumble", "huge stone crack", "huge stone grind", "huge stone hit"],
    "a crystal growing": ["crystal grow"], "a hologram flickering": ["electricity buzz"], "magnetic boots locking on": ["metal click"],
    "a wax seal breaking": ["plastic break"], "a mushroom releasing spores": ["plants hiss"], "a rolling boulder": ["large stone roll"], "a paper airplane": ["paper flap"],
    "a coin spinning on a table": ["metal spin"], "a book closing": ["paper flap", "paper hit"], "a drawbridge lowering": ["huge wood creak", "huge wood ratchet", "huge wood hit"],
    "time slowing down": ["magic shimmer", "magic whoosh"], "roots growing through soil": ["earth grow"], "nanobots assembling": ["tiny metal click"], "a leather whip": ["leather whoosh", "leather crack"],
    "an umbrella opening": ["cloth flap"], "a balloon deflating": ["rubber hiss"], "a tooth being pulled": ["bone pop"], "a match being lit": ["fire burn"], "a jar being opened": ["glass scrape"],
    "ice skates": ["ice scrape"], "a dice roll": ["plastic roll"], "cards being shuffled": ["paper scrape"], "a pulley with a rope": ["rope creak"], "a ghost passing through a wall": ["air whoosh"],
    "a mechanical spider unfolding its legs": ["machine click"], "a rope bridge snapping": ["rope crack"], "a portcullis dropping": ["metal hit", "metal rattle"], "a jellyfish stretching": ["flesh squeeze"],
    "a black hole collapsing": ["magic rumble", "magic break"], "a wet towel being wrung out": ["cloth squeeze"], "a rusty hinge squeaking": ["metal creak"], "an anvil being dragged": ["metal scrape"],
    "a bucket being lowered into a well": ["metal ratchet", "water hit"], "a chandelier falling": ["glass hit", "glass break"], "coin drop": ["metal hit"], "a very heavy tombstone sliding open": ["large stone scrape"],
    "music box winding": ["machine ratchet"], "a creaking wooden bridge": ["wood creak"], "invent a sound for a time rift": ["magic shimmer"], "a stone door opens, grinding and creaking": ["stone grind", "stone creak"]}
KNOWN = {"wooden door creaks open": "door", "heavy footsteps on snow": "footstep", "glass window breaking": "shatter", "sword being drawn": "sword", "laser burst": "laser", "spaceship flying past": "ship",
         "a car driving by": "engine", "metal door slams": "door", "a magic spell being cast": "spell", "a shield block": "armor", "metal and wood impacts": "impact", "stone, metal and wood footsteps": "footstep",
         "heavy and metallic sword swings": "whoosh", "water drop": "drop", "a car passing": "passing", "wind in the trees": "wind", "a woman screaming": "voice", "long broken scream": "voice"}


@pytest.fixture
def library():
    return samples.load()


@pytest.fixture
def quick(monkeypatch):
    """Which sounds are chosen, without the time to make them."""
    monkeypatch.setattr(vary, "put", lambda project, data, name, family, *_: data.setdefault("families", {}).update({name: family}) or {"sounds": [name], "count": family["count"], "recordings": 1, "replaced_faults": 0, "faults": []})
    monkeypatch.setattr(commands.fx.FxProject, "commit", lambda self, data, text: 2)


def asks(root, text, **more):
    return commands.make(Namespace(**{"project": str(root), "text": text, "count": 1, "seconds": None, "name": None, "seed": 1, **more}))


@pytest.mark.parametrize("text", NEW)
def test_an_unknown_thing_gets_a_design_that_fits_it(tmp_path, quick, text):
    family, = asks(tmp_path / "a", text)[1]["families"]
    assert all(part in family["invented"] for part in NEW[text]), family["invented"]


@pytest.mark.parametrize("text", KNOWN)
def test_what_has_a_tested_recipe_keeps_it(tmp_path, quick, text):
    family, = asks(tmp_path / "a", text)[1]["families"]
    assert family["kind"] == KNOWN[text] and "invented" not in family


@pytest.mark.parametrize("text", ["a dog barking", "invent a dog barking", "a church bell", "a phone ringing", "a crowd cheering", "xyzzy", "glorbnax", "make me happy", "a loud noise", "sad piano song", "a trumpet fanfare", "a spider crawling", "a chair thinking about purple"])
def test_animals_voices_instruments_and_nonsense_are_refused_as_before(tmp_path, quick, text):
    with pytest.raises(DawError) as e:
        asks(tmp_path / "a", text)
    assert e.value.code in ("no_recording", "not_understood") and not (tmp_path / "a").exists()


def test_a_sentence_may_mix_new_and_known_sounds_and_says_what_it_left_out(tmp_path, quick):
    made = asks(tmp_path / "a", "a golem waking up and a sword clash and an umbrella opening in a cave")[1]["families"]
    assert {m["family"]: "invented" in m for m in made} == {"sword_cave": False, "golem_waking": True, "umbrella_opening": True} and {m["place"] for m in made} == {"cave"}
    _, facts, lines = asks(tmp_path / "b", "a zorp and a match being lit")
    assert [m["family"] for m in facts["families"]] == ["match_lit"] and facts["unknown"] == ["zorp"]
    assert any("newly designed" in x and "please listen" in x for x in lines)


def test_a_count_a_loop_and_a_length_are_kept(tmp_path, quick):
    project_words = asks(tmp_path / "a", "4 huge stone golems waking up", count=None)[1]["families"][0]
    assert project_words["count"] == 4
    thing, _ = invent.asked("looping steam valve hissing")
    assert thing.loop and thing.versions == 1 and thing.seconds >= 3
    thing, _ = invent.asked("a windmill turning", 3.0)
    assert max(p.at + p.seconds for p in (invent.Part(**p) for p in thing.design["parts"])) == pytest.approx(3.0, abs=0.01)


def test_a_new_sound_is_made_changed_and_taken_back_like_any_other(tmp_path):
    root = tmp_path / "a"
    project, facts, _ = asks(root, "a crystal growing in a cave", count=2)
    name = facts["families"][0]["family"]
    before = project.song["families"][name]
    lasted = [s["seconds"] for s in project.song["sounds"].values()]
    assert before["design"]["parts"] == [{"does": "grow", "of": "crystal", "size": "medium", "at": 0.0, "seconds": 1.6, "db": 0}]
    assert len(lasted) == 2 and all(s["room"]["place"] == "cave" for s in project.song["sounds"].values())
    project, _, _ = commands.change(Namespace(project=str(root), name=name, text="much longer, bigger and darker", count=None))
    after = project.song["families"][name]
    assert after["design"]["parts"][0]["size"] == "large" and after["design"]["parts"][0]["seconds"] > 2.5 and after["words"].endswith("darker")
    assert min(s["seconds"] for s in project.song["sounds"].values()) > max(lasted)
    project.undo()
    assert commands.fx.FxProject.open(root).song["families"][name] == before


@pytest.mark.parametrize("seed", range(4))
def test_every_event_and_material_makes_a_healthy_sound(library, seed):
    shelf, materials = vary.Shelf(library), list(invent.STUFF)
    for i, (does, act) in enumerate(invent.ACTS.items()):
        plan = invent.design([invent.Part(does, materials[(i * 5 + seed * 7) % len(materials)])], loop=act.lasting and seed % 2 == 1)
        sounds, facts = vary.grow({"kind": layered.KIND, "words": f"{does}_x", "seed": seed + 1, "count": 1, "design": plan}, library, shelf)
        assert not facts["faults"] and len({x["id"] for x in sounds[0]["layers"]}) == len(sounds[0]["layers"]) >= 2, plan
        assert facts["loudness"] > -34, plan


def test_a_design_works_without_any_recording_and_is_the_same_each_time():
    family = {"kind": layered.KIND, "words": "golem", "seed": 5, "count": 2, "design": invent.asked("a stone golem waking up")[0].design}
    (one, facts), (two, _) = vary.grow(family, {}), vary.grow(family, {})
    assert one == two and not facts["faults"] and all("make" in x for s in one for x in s["layers"])


def test_long_designs_are_not_cut_and_stay_small_enough(library):
    parts = [invent.Part(d, "stone", "huge", i * 1.5, 2.0) for i, d in enumerate(("rumble", "break", "grind", "scrape", "crack", "hit"))]
    thing = invent.thing("long", invent.design(parts))
    assert len(thing.layers) <= invent.MOST_LAYERS and {x["id"][:2] for x in thing.layers} == {f"p{i}" for i in range(1, 7)}
    assert layered.build(thing, 1, 0, library)["seconds"] > 7


def test_the_file_format_knows_the_same_words_as_the_designer():
    schema = json.loads((Path(cli_daw.__file__).parent / "schemas" / "fx.schema.json").read_text(encoding="utf-8"))["$defs"]["family"]["properties"]["design"]["properties"]
    part = schema["parts"]["items"]["properties"]
    assert part["does"]["enum"] == list(invent.ACTS) and part["of"]["enum"] == list(invent.STUFF) and part["size"]["enum"] == list(invent.SIZES) and schema["parts"]["maxItems"] == invent.MOST_PARTS
    assert set(invent.MADE_OF) == set(invent.USUAL) == set(invent.STUFF)


@pytest.mark.parametrize("parts", [[], "x", [{"does": "hit"}], [{"does": "sing", "of": "metal"}], [{"does": "hit", "of": "cheese"}], [{"does": "hit", "of": "metal", "at": -1}], [{"does": "hit", "of": "metal", "seconds": True}],
                                   [{"does": "hit", "of": "metal", "file": "C:/x"}], [{"does": "hum", "of": "metal", "at": 15, "seconds": 15}], [{"does": "hit", "of": "metal"}] * 7, [{"does": "hit", "of": "metal", "at": float("nan")}]])
def test_wrong_parts_are_refused_in_plain_words(parts):
    with pytest.raises(DawError) as e:
        invent.from_parts(parts)
    assert e.value.code == "invalid_input"


def test_a_part_can_be_typed_as_a_line():
    assert invent.from_line("Huge stone rumble, at 0.3 for 2 -4 dB") == {"size": "huge", "of": "stone", "does": "rumble", "at": 0.3, "seconds": 2.0, "db": -4.0}
    assert invent.from_line("metal hit") == {"of": "metal", "does": "hit"}
    for wrong in ("stone", "blue thing", "stone hit at 1.2.3"):
        with pytest.raises(DawError):
            invent.from_line(wrong)


def test_an_ai_app_can_tell_the_parts_itself(tmp_path, monkeypatch):
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(tmp_path / "home"))
    done = mcp._call({"name": "design_sound", "arguments": {"name": "Vault lock", "project": "Heist", "count": 2, "how": "darker, in a hall", "parts": [
        {"does": "ratchet", "of": "metal", "seconds": 0.8}, {"does": "hit", "of": "metal", "size": "huge", "at": 0.85}]}})
    facts = done["structuredContent"]
    assert not done["isError"] and facts["newly_designed"] == {"vault_lock": "metal ratchet + huge metal hit at 0.85 s"} and len(facts["sounds"]["vault_lock"]) == 2
    assert facts["rights"]["clear_for_commercial_games"] and (Path(facts["folder"]) / "RIGHTS.txt").exists()
    assert "newly_designed" in studio.make_effects("a crystal growing", "Heist", 1) and "newly_designed" not in studio.make_effects("click", "Heist", 1)
    assert mcp._call({"name": "design_sound", "arguments": {"name": "x", "parts": [{"does": "sing", "of": "metal"}]}})["isError"]
    assert np.isfinite(facts["sounds"]["vault_lock"][0]["seconds"]) and "design_sound" in studio.help_effects()


def test_no_two_layers_of_any_design_share_a_name():
    for does in invent.ACTS:
        for of in invent.STUFF:
            for loop in (False, True):
                names = [x["id"] for x in invent.thing("x", invent.design([invent.Part(does, of), invent.Part(does, of, "huge", 0.5, 3.0)], loop)).layers]
                assert len(names) == len(set(names)), (does, of, names)


def _metal():
    """A library with names and lengths like the real one, so the choice can be tested without the recordings."""
    names = {"metal_clamour_%d": 0.5, "metal_metal_%d": 0.6, "metal_metal_small_%d": 0.15, "metal_tools_%d": 0.4, "metal_dishes_%d": 0.3, "anvil_hit_%d": 1.2, "brake_drum_hammer_%d": 0.9, "brake_drum_susp_%d": 1.4, "brake_drum_yarn_%d": 1.1, "gong_%d": 15.0}
    return {name % n: {"seconds": seconds, "bands": [-9.0] * 5, "origin": {"license": "CC0-1.0"}, "tags": sorted({*name[:-3].split("_"), "metal", *(["hit"] if name.startswith("metal") else [])})}
            for name, seconds in names.items() for n in range(3)}


def _recordings(parts, library, versions=40):
    thing = invent.thing("test", invent.design(parts))
    return {x["sample"] for n in range(versions) for x in layered.build(thing, 1, n, library)["layers"] if "sample" in x}


@pytest.mark.parametrize("does", ["hit", "break", "rattle"])
def test_struck_metal_uses_recordings_that_suit_its_size(does):
    library = _metal()
    small, medium, huge = ({n.rsplit("_", 1)[0] for n in _recordings([invent.Part(does, "metal", size)], library)} for size in ("small", "medium", "huge"))
    assert "metal_metal_small" in small and not any(n.startswith(("anvil", "brake")) for n in small)
    assert {"anvil_hit", "brake_drum_hammer", "metal_metal"} <= medium
    assert {"anvil_hit", "brake_drum_susp"} <= huge
    for names in (small, medium, huge):  # music, and a soft mallet, are not a blow on metal
        assert not names & {"gong", "brake_drum_yarn"}
    if does != "break":  # its second recording is a rattle of loose pieces
        assert not (medium | huge) & {"metal_metal_small"}


def test_designs_that_were_judged_good_keep_their_recordings():
    library, old = _metal(), {"metal_clamour", "metal_tools"}
    for text in ("spikes coming out of the floor", "nanobots assembling", "magnetic boots locking on"):
        parts = [invent.Part(**p) for p in invent.asked(text)[0].design["parts"]]
        assert {n.rsplit("_", 1)[0] for n in _recordings(parts, library)} <= old, text


def test_metal_still_sounds_without_any_recording():
    assert layered.build(invent.thing("test", invent.design([invent.Part("hit", "metal", "huge")])), 1, 0, {})["layers"]
