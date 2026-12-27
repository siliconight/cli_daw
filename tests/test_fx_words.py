"""Everyday names for effects lead to a sound that fits, and what cannot be made well is refused openly."""

import argparse

import pytest

from cli_daw.errors import DawError
from cli_daw.fx import basics, commands, words
from cli_daw.fx.recipes import requests, understand


def kinds(text):
    return [understand(p, {})["kind"] for p in requests(words.plain(text), {})[0]]


def test_every_other_name_leads_somewhere():
    for pattern, name in words.BASIC:
        assert name in basics.BASICS, pattern
    for pattern, says in words.SAY:
        assert all(understand(p, {})["kind"] for p in requests(says, {})[0]), says
        assert not understand(says, {})["unknown"] or says in ("page paper",), says


@pytest.mark.parametrize("text, kind", [
    ("zombie groan", "creature"), ("cannon fire", "explosion"), ("sniper rifle shot far away", "gunshot"), ("knife stab", "sword"), ("cash register", "pickup"), ("kick to the body", "impact"),
    ("chains rattling", "armor"), ("laser rifle charging", "laser"), ("a sword hitting a wooden shield", "sword"), ("level up sound", "confirm"), ("high heels on marble", "footstep")])
def test_a_recipe_is_found_under_another_name(text, kind):
    assert kinds(text) == [kind]


@pytest.mark.parametrize("text, name", [
    ("treasure chest opening", "chest_open"), ("reload the gun", "reload"), ("a car skidding", "tire_skid"), ("lock picking", "mechanical_lock"), ("frog croaking", "croak"), ("space ambience", "alien_loop"),
    ("double jump", "jump"), ("silenced pistol", "silenced_shot"), ("bullet ricochet", "ricochet"), ("tv static", "radio_static_loop")])
def test_a_basic_sound_is_found_under_another_name(text, name):
    assert words.known(text, kinds(text)[0])[0] == name


def test_a_recipe_wins_over_one_word():
    for text in ("heavy rain on a window", "footsteps in snow", "an explosion", "a dragon roar", "gunshots in a cave"):
        assert words.known(text, kinds(text)[0]) is None, text


def ask(folder, text):
    return commands.make(argparse.Namespace(project=str(folder / "fx"), text=text, name=None, count=1, seconds=None, seed=1))


@pytest.mark.parametrize("text", ["dog barking", "crowd cheering in a stadium", "car horn", "a baby crying"])
def test_what_nobody_recorded_is_refused_with_a_reason(tmp_path, text):
    with pytest.raises(DawError) as error:
        ask(tmp_path, text)
    assert error.value.code == "no_recording" and not (tmp_path / "fx").exists()


def test_one_sentence_may_ask_for_both_sorts(tmp_path):
    _, made, _ = ask(tmp_path, "a treasure chest opening and a laser")
    assert {f["family"] for f in made["families"]} == {"laser", "chest_open"} and len(made["sounds"]) == 2
    _, made, _ = ask(tmp_path, "a frog croaking, an electric spark")
    assert {f["family"] for f in made["families"]} == {"croak", "spark"}
