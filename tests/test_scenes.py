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
    ("horror music for a haunted house", ["horror"]), ("sad trip-hop", [])])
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
