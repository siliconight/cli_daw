"""One plain sentence in, the pieces of a soundtrack out."""

import pytest

from cli_daw import compose, scenes

GALAXY = ("Give me a great battle soundtrack for my video game about galactic space ship battle, with noir dark spy themes "
          "while on a planet talking to other pilots")


def test_a_sentence_becomes_pieces_of_one_world():
    cues, ignored = scenes.read(GALAXY)
    assert [c["scene"] for c in cues] == ["battle", "spy"] and not ignored
    battle, spy = (compose.complete(w) for w in scenes.one_world(cues, 5, 1.5))
    assert battle["bpm"] > spy["bpm"] + 30 and spy["purpose"] == "background" and battle["purpose"] == "listen"
    assert battle["key"].split()[0] == spy["key"].split()[0]
    first, second = compose.write(battle), compose.write(spy)
    assert first.motif == second.motif and not first.seamless
    assert not compose.harmony_problems(first) and not compose.harmony_problems(second)


@pytest.mark.parametrize("words,names", [
    ("a boss fight, and a sad funeral scene", ["battle", "loss"]), ("sneaking around, then a chase", ["chase", "stealth"]),
    ("horror music for a haunted house", ["horror"]), ("sad trip-hop", ["theme"]),
    ("sad music for a village that got burned down, the hero comes home and everyone is gone", ["loss"]),
    ("a horror chase through a hospital", ["chase"]), ("a detective walks home and thinks about his dead wife", ["spy"]),
    ("cozy farming game", ["rest"]), ("lofi beats to study to", ["focus"]), ("a dragon fight and calm music for the tavern", ["battle", "tavern"]),
    ("pirate adventure with a big storm", ["storm", "exploring"])])
def test_scenes_are_found(words, names):
    assert [c["scene"] for c in scenes.read(words)[0]] == names


def test_the_dominant_scene_leads_and_the_rest_only_colors():
    cues, _ = scenes.read("an epic battle in space where a spy fights a dogfight against starships in a neon city")
    assert [c["scene"] for c in cues] == ["battle"] and len(cues[0]["mood"]) <= 3


def test_two_equal_readings_become_a_choice():
    cues, _ = scenes.read("music for a funeral battle")
    assert {c["scene"] for c in cues} == {"battle", "loss"} and all("choice" in c for c in cues)
    assert not any("choice" in c for c in scenes.read(GALAXY)[0])


def test_a_long_list_keeps_a_few_strong_pieces():
    cues, ignored = scenes.read("a battle, a chase, a heist, a funeral, a horror scene")
    assert len(cues) == 3 and any("left out" in w for w in ignored)


def test_a_kind_of_story_colors_what_happens():
    chase = scenes.read("a horror chase")[0][0]
    assert chase["mood"][0] == "unsettling" and chase["key"].endswith("phrygian") and chase["bpm"] > 120


def test_old_worlds_and_orchestras_are_played_by_people():
    for words in ("an orchestral battle", "a dragon fight", "a medieval village"):
        cue = scenes.read(words)[0][0]
        assert cue["band"] == ("folk" if "village" in words else "orchestra"), words
    everything = scenes.read("an orchestral battle and calm music for the tavern")[0]
    assert [c["band"] for c in everything] == ["orchestra", "orchestra"] and "guitar" not in everything[1]


def test_a_tavern_dances_unless_it_is_quiet():
    loud, quiet = (scenes.read(w)[0][0] for w in ("a tavern", "calm music for the tavern"))
    assert (loud["guitar"], loud["purpose"]) == ("strum", "dance") and (quiet["guitar"], quiet["purpose"]) == ("pick", "listen")


def test_other_words_give_another_theme():
    def theme(words):
        return scenes.one_world(scenes.read(words)[0], scenes.seed_of(words), 1.2)[0]["motif"]
    said = ["a battle in space", "a battle at sea", "a battle on ice", "a boss battle", "a last battle", "a battle at dawn"]
    assert len({str(theme(w)) for w in said}) >= 5 and theme(said[0]) == theme(said[0])


def test_unknown_words_are_reported():
    assert "'penguins'" in scenes.read("a battle of penguins")[1]


def test_every_scene_can_be_written():
    for name, (_, _, wanted) in scenes.SCENES.items():
        for spec in scenes.one_world([{**wanted, "scene": name}], 3, 1.2):
            assert compose.write(compose.complete(spec)).parts["lead"], name


def test_a_dark_scene_has_no_cozy_chords():
    cozy = 0
    for seed in range(1, 30):
        s = compose.write(compose.complete({"template": "synthwave", "seed": seed, "mood": ["tense", "aggressive"], "key": "D minor", "chords": "loop"}))
        cozy += any(c.quality in ("69", "9") for x in s.sections for *_, c in x.chords)
    assert cozy <= 5


def test_every_part_of_every_one_sentence_song_has_a_level():
    """A song that is asked for in one sentence always shares a melody idea with its world. That once gave metal a lead that nobody had planned a level for."""
    for words in ("heavy metal boss battle", "slow doom metal", "rock song for a car chase", "campfire song", "techno battle", "trip-hop", "a sad piano", "snowy fortress battle"):
        for seed in (1, 2, 3):
            score = compose.write(compose.complete(scenes.one_world(scenes.read(words)[0], seed, 1.2)[0]))
            assert set(score.parts) <= set(score.base["levels"]), (words, seed)
            assert "metal" not in words or "lead" not in score.parts


def test_a_place_changes_who_plays():
    """The first sentence that new users are shown. "Snowy" and "fortress" were once not known, and it got a techno band."""
    (battle,), unknown = scenes.read("tense battle music in a snowy fortress")
    assert battle["band"] == "orchestra" and "cold" in battle["mood"] and unknown == []
    (siege,), _ = scenes.read("the siege of a dungeon full of orcs, a battle")
    assert siege["band"] == "orchestra"
    (stars,), _ = scenes.read("battle for a space fortress")
    assert stars["band"] == "machines"
    assert scenes.read("a winter forest")[0][0]["mood"][-1] == "cold"
