"""Every word that is taught has to change the music, and whatever two of them ask for together has to be playable."""

import re

import pytest

from cli_daw import brief, compose, orchestra, players, scenes, vocabulary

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


def test_a_tribal_battle_is_low_and_rough():
    """Listening said: good drums, but the tune is too whiny for this style, and it wants more low, guttural sounds."""
    for text in ("battle music in the jungle", "a tribal battle", "barbarian attack"):
        score = compose.write(compose.complete(scenes.one_world([cue(text) | {"home": True}], 5, 0.75)[0]))
        assert score.key.tonic == orchestra.HOME, text  # where the didgeridoo has its note
        assert not {n for names in orchestra.tellers(score).values() for n in names} & {"Violins", "Flute above", "Trumpet, muted", "Clarinet"}
        seats = orchestra.seats(score)
        assert "Didgeridoo" in [s["name"] for s in seats["timpani"]] and "Flute" not in [s["name"] for s in seats["winds"]]
        growls = [n for notes in score.parts["timpani"].values() for n in notes if n.voice == 1]
        assert growls and {n.pitch for n in growls} <= set(range(60, 72))  # each key is something the player does
        assert all(n.voice == 0 for notes in score.parts["timpani"].values() for n in notes if n.pitch < 60)
    for text in ("victory in the jungle", "jungle music", "a robot battle in the jungle", "a battle in a snowy fortress"):
        assert "Didgeridoo" not in str(cue(text).get("sounds")), text


@pytest.mark.parametrize("seed", [3, 7, 21, 99])
def test_a_tribal_battle_never_goes_weak(seed):
    """The drums and the low voices do not wait while the tune is told for the first time, and no marimba tells it with short strings."""
    cues, _ = scenes.read("45 seconds of battle music in the jungle")
    score = compose.write(compose.complete(scenes.one_world([cues[0]], seed, 0.75)[0]))
    steps = score.meter.steps
    for section in score.sections:
        for bar in range(section.bars if section.kind in ("verse", "peak") else 0):
            here = {p for p, v in score.parts.items() if any(n.step < (bar + 1) * steps and n.step + n.length > bar * steps for n in v.get(section.id, []))}
            assert {"bass", "pad", "timpani", "perc"} <= here, (section.name, bar, here)
            assert bar >= 4 or "horns" in here
    assert "Marimba" not in [s["name"] for s in orchestra.seats(score)["keys"]]


def test_the_growls_leave_the_ending_to_the_strings():
    from types import SimpleNamespace
    last = orchestra._growls(SimpleNamespace(kind="outro", bars=8, energy=0.3), 16)
    assert len(last) == 1 and last[0].accent < 0.5
    assert len(orchestra._growls(SimpleNamespace(kind="peak", bars=8, energy=1.0), 16)) > 8


def test_a_key_that_was_asked_for_is_kept():
    assert scenes.one_world(scenes.read("a battle in E minor")[0], 3, 0.5)[0]["key"] == "E minor"
