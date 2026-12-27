"""Every word that is taught has to change the music, and whatever two of them ask for together has to be playable."""

import re

import pytest

from cli_daw import brief, compose, players, scenes, vocabulary

try:
    from re import _parser as parser
except ImportError:
    import sre_parse as parser


def says(tree):
    """One text for each way through a pattern, optional pieces both with and without."""
    texts = [""]
    for op, what in tree:
        name = str(op)
        if name == "LITERAL":
            more = [chr(what)]
        elif name == "BRANCH":
            more = [t for branch in what[1] for t in says(branch)]
        elif name == "SUBPATTERN":
            more = says(what[3])
        elif name in ("MAX_REPEAT", "MIN_REPEAT"):
            low, high, inner = what
            more = ([""] if low == 0 and high == 1 else []) + (["ing"] if high != 1 else says(inner))
        elif name == "IN":
            first = what[0]
            more = [chr(first[1])] if str(first[0]) == "LITERAL" else ["a"]
        else:  # what stands before or behind a word only narrows it
            more = says(what[1]) if name == "ASSERT" and what[0] > 0 else [""]
        texts = [a + b for a in texts for b in more]
    return texts


def words(pattern):
    found = [w for w in says(parser.parse(pattern)) if re.fullmatch(rf"(?:{pattern}).*", w)]
    assert found, pattern
    return found


def cue(text):
    return {k: v for k, v in scenes.read(text)[0][0].items()}


NOTHING = cue("music")


@pytest.mark.parametrize("name", vocabulary.SCENES)
def test_every_word_of_a_scene_is_heard(name):
    for word in words(vocabulary.SCENES[name][0]):
        cues, unknown = scenes.read(f"music for {word}")
        assert not unknown and any(c["scene"] != "theme" or c != NOTHING for c in cues), word


@pytest.mark.parametrize("name", vocabulary.PLACES)
def test_every_word_of_a_place_is_heard(name):
    for word in words(vocabulary.PLACES[name][0]):
        cues, unknown = scenes.read(f"music for {word}")
        assert not unknown, (word, unknown)
        assert cues[0] != NOTHING or name == "stronghold", word


@pytest.mark.parametrize("name", vocabulary.STYLES)
def test_every_style_wins_over_the_scene(name):
    for word in words(vocabulary.STYLES[name][0]):
        spec, unknown = brief.read(f"{word} for it")
        assert not unknown and spec, word
        for key, value in vocabulary.STYLES[name][1].items():
            if key in ("band", "template", "meter", "guitar"):
                assert spec[key] == value, word


def test_every_instrument_takes_its_seat():
    for pattern, (part, names, _) in vocabulary.INSTRUMENTS.items():
        for word in words(pattern):
            asked = scenes.read(f"a song with {word}")[0][0].get("sounds", {}).get("cast", {})
            assert asked.get(part), word
        for name in names:
            assert part in compose.DRUMS or name in players.REACH or name in ("Cellos", "Violas", "Violins"), name


def test_every_feeling_is_a_mood():
    for mood, pattern in vocabulary.FEELINGS.items():
        assert mood in brief.MOODS
        for word in words(pattern):
            spec, unknown = brief.read(f"a {word} song")
            assert spec.get("mood") or spec.get("template") or spec.get("density"), word
            assert not unknown, word


def played(wishes, seed=3):
    spec = compose.complete(scenes.one_world([wishes], seed, 1.0)[0])
    return spec, compose.write(spec)


@pytest.mark.parametrize("at", range(len(vocabulary.PLACES)))
def test_every_place_can_be_played_alone_and_with_a_scene(at):
    name, (pattern, _) = list(vocabulary.PLACES.items())[at]
    word, happens = words(pattern)[0], list(vocabulary.SCENES)
    for text in (word, *(f"{words(vocabulary.SCENES[s][0])[0]} in {word}" for s in happens[at % 5::5])):
        for wishes in scenes.read(text)[0]:
            spec, score = played(wishes)
            assert any(score.parts.values()), text
            for part in spec.get("sounds", {}).get("cast", {}):
                who = players.cast(score.base, spec, part)
                if part in score.parts and who in players.REACH and not score.base.get("seated"):
                    low, high = players.REACH[who]
                    assert all(low <= n.pitch <= high for notes in score.parts[part].values() for n in notes), (text, part, who)


@pytest.mark.parametrize("text, part, who", [
    ("circus music", "keys", "Transistor organ"), ("a cathedral", "pad", "Renaissance organ"), ("the baroque palace", "keys", "Harpsichord"), ("a music box", "keys", "Glockenspiel"),
    ("a jungle", "keys", "Marimba"), ("egyptian pyramid", "perc", "Darbuka"), ("a battle in egypt", "perc", "Darbuka"), ("jazz with saxophone", "lead", "Tenor sax")])
def test_words_choose_the_players(text, part, who):
    assert who in cue(text)["sounds"]["cast"][part]


def test_a_big_scene_brings_the_orchestra_and_a_quiet_one_does_not():
    battle, night = cue("a battle in the jungle"), cue("a sad night in the jungle")
    assert battle["band"] == "orchestra" and battle["sounds"]["cast"]["perc"] and night["band"] == "folk"


def test_the_calm_before_the_storm_is_calm():
    assert cue("the calm before the storm")["mood"] == ["serene"]


def test_slow_and_fast_are_meant_for_the_scene():
    assert cue("slow horror music")["bpm"] < cue("horror music")["bpm"] and cue("a fast chase")["bpm"] > cue("a chase")["bpm"]


def test_a_style_brings_its_own_players():
    assert cue("80s synthwave training montage").get("band") != "folk" and cue("dubstep boss battle")["groove"] == "half-time"
    assert cue("waltz in a ballroom")["meter"] == "3/4"


def test_nobody_is_named_whom_we_do_not_have():
    assert "'sitar'" in scenes.read("a song with sitar")[1]


def test_an_organ_and_a_choir_sing_together():
    for text in ("organ and choir in a cathedral", "a sad song with organ and choir"):
        assert {"Renaissance organ", "Synth choir"} <= set(cue(text)["sounds"]["cast"]["pad"]), text
