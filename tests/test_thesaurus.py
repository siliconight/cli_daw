"""Every flavor and every period is understood in a sentence, changes something, and asks for nothing that does not exist."""

import pytest

from cli_daw import brief, compose, revise, scenes, sounds, taste, thesaurus
from cli_daw.fx import recipes, repeats, words as effects
from test_vocabulary import words


def cue(text):
    cues, unknown = scenes.read(text)
    return cues[0], unknown


@pytest.mark.parametrize("name", thesaurus.FLAVORS)
def test_a_flavor_is_understood_and_does_something(name):
    pattern, wishes, turns, character = thesaurus.FLAVORS[name]
    for word in [name, *words(pattern)]:
        found, unknown = cue(f"a {word} song")
        assert not unknown and name in found["flavors"], word
    assert turns or wishes
    assert set(turns) <= set(revise.WISHES) and all(0 < abs(v) <= 1.5 for v in turns.values())  # a color, not another song
    assert set(wishes.get("mood", [])) <= set(brief.MOODS)
    known = {w for sides in recipes.TRAITS.values() for side in sides for w in side.split()}
    assert character and set(character.split()) <= known, character
    compose.write(compose.complete(scenes.one_world([cue(f"a {name} battle")[0]], 3, 0.5)[0]))


@pytest.mark.parametrize("name", thesaurus.PERIODS)
def test_a_period_is_understood_and_has_players(name):
    pattern, wishes = thesaurus.PERIODS[name]
    for word in words(pattern):
        found, unknown = cue(f"a {word} song")
        assert not unknown and {"template", "band"} & set(found), word
    catalog = {s["name"] for s in sounds.catalog()} if hasattr(sounds, "catalog") else None
    for names in wishes.get("sounds", {}).get("cast", {}).values():
        assert names and (catalog is None or set(names) <= catalog)
    compose.write(compose.complete(scenes.one_world([found], 3, 0.5)[0]))


def test_flavors_from_a_sentence():
    assert thesaurus.find("a smoky velvet song, not too rusty") == ["smoky", "rich"]
    assert thesaurus.find("silkier and rustiest") == ["silky", "rusty"]
    found, unknown = cue("a sea salt song")
    assert found["flavors"] == ["salty"] and not unknown  # there is no sea in it
    assert cue("a ghostly song")[0]["scene"] == "horror"  # and a ghost is still a ghost
    assert cue("a floating battle")[0].get("drums") is not False  # a fight keeps its drums
    assert len(cue("a smoky golden rusty velvety frosty song")[0]["flavors"]) == thesaurus.MOST


def test_what_was_said_plainly_wins_over_a_flavor():
    assert cue("a busy fluffy song")[0]["density"] == 0.8
    assert "serene" not in cue("a fluffy song, not calm")[0].get("mood", [])


def test_a_flavor_changes_a_finished_song():
    changes, unknown = revise.read("make it more smoky", taste._ANY_SONG)
    assert not unknown and {c.kind for c in changes} == {"bright", "space"} and all(not c.parts for c in changes)
    less, _ = revise.read("less smoky", taste._ANY_SONG)
    assert [c.amount for c in less] == [-c.amount for c in changes]
    silky, _ = revise.read("silkier melody", taste._ANY_SONG)
    assert silky and all(c.parts == ("lead-bus",) for c in silky)


def test_flavors_give_effects_a_character():
    assert effects.flavored("a velvety whoosh", {}) == "a soft warm thick whoosh"
    assert recipes.understand(effects.flavored("smoky explosion", {}), {})["traits"]["bright"] < 0
    for echo in repeats.SAYS.values():  # a tape echo is an echo, and not an old tape
        assert effects.flavored(f"door with {echo}", {}).endswith(echo)
    for word in {w for sides in recipes.TRAITS.values() for side in sides for w in side.split()}:  # what effects knew before means the same
        assert recipes.understand(effects.flavored(f"{word} impact", {}), {})["traits"] == recipes.understand(f"{word} impact", {})["traits"], word
    assert effects.flavored("glass shatter", {}) == "glass shatter"  # what a sound is made of stays


def test_no_word_belongs_to_two_flavors():
    taken = {}
    for name, row in thesaurus.FLAVORS.items():
        for word in words(row[0]):
            assert taken.setdefault(word, name) == name, word
