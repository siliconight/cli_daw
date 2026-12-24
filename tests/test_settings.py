"""Choices instead of sentences."""

import itertools
import json

import pytest

from cli_daw import compose, mcp, scenes, settings, studio
from cli_daw.errors import DawError
from cli_daw.fx.recipes import understand


# Materials are known from the recordings, which a test machine does not have
RECORDED = {"a": {"origin": {"license": "CC0-1.0"}, "tags": list(settings.MATERIALS)}}


def made(**choices):
    cue = {**scenes.read("song")[0][0], **settings.song(choices)}
    return compose.write(compose.complete(scenes.one_world([cue], 7, 1)[0]))


@pytest.mark.parametrize("mood", settings.MOOD)
def test_every_mood_can_be_written_at_every_speed(mood):
    for speed, tone in zip(settings.SPEED, itertools.cycle(settings.TONE)):
        score = made(mood=[mood], speed=speed, tone=tone)
        assert score.spec["bpm"] == settings.SPEED[speed] and score.parts and score.spec["mood"]


def test_choices_change_the_music():
    sad, happy = made(mood=["sad"], speed="slow"), made(mood=["happy"], speed="fast")
    assert "minor" in sad.key.name and "major" in happy.key.name and sad.spec["bpm"] < happy.spec["bpm"]
    assert not {"kick", "snare", "hat"} & set(made(drums=False).parts)
    assert made(mood=["groovy"]).spec["groove"] == "funk" and made(fullness="dense").spec["density"] > made(fullness="sparse").spec["density"]


def test_every_effect_choice_is_understood():
    for name, options in settings.effect_schema()["properties"].items():
        for option in options["enum"]:
            text = settings.effect({"kind": "footsteps" if name == "material" else "sword", name: option})
            found = understand(text, RECORDED)
            assert not found["unknown"], (name, option, text)
            if name == "kind":
                assert found["kind"] == option.removesuffix("s") or found["kind"] == option, (option, found["kind"])
            elif name == "place":
                assert (found["place"] or "").replace("_", " ") == option


def test_the_same_choices_work_in_a_terminal_and_an_app(daw, tmp_path, monkeypatch):
    monkeypatch.setenv("CLI_DAW_LIBRARY", str(tmp_path / "Library"))
    code, answer = daw("make", "--set", "kind=footsteps", "--set", "material=stone", "--set", "weight=heavy", "--count", "2")
    assert code == 0 and len(answer["result"]["sounds"]) == 1 and not answer["result"]["not_understood"]
    result = mcp._call({"name": "make_sound_effects", "arguments": {"choices": {"kind": "laser", "distance": "far"}, "count": 1}})
    assert not result["isError"]
    assert daw("settings")[1]["result"]["songs"]["properties"]["mood"]["items"]["enum"][0] == "sad"
    json.dumps(studio.all_settings())


@pytest.mark.parametrize("pair", ["mood=purple", "speed", "drums=maybe", "bpm=9000", "nothing=1", "mood="])
def test_wrong_choices_are_explained(pair, daw):
    code, answer = daw("song", "--set", pair)
    assert code != 0 and "daw settings" in answer["error"]["next_step"]


def test_nothing_at_all_is_refused():
    with pytest.raises(DawError, match="Say what"):
        studio.make_effects()
