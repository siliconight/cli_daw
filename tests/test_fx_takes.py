"""Recordings of the very thing lead where they exist, and nothing changes where they do not."""

import copy
import dataclasses

import pytest

from cli_daw.fx import layered, takes

LED = {name: [x for x in thing.layers if "leave" in x] for name, thing in layered.LAYERED.items() if any("leave" in x for x in thing.layers)}
TWO = ("one", "two")


def item(tags):
    return {"seconds": 1.0, "channels": 1, "loudness": -20.0, "bands": [-9.0] * 5, "tags": tags.split(), "origin": {"license": "CC0-1.0"}, "sha256": "0" * 64}


def with_recordings(sound, queries):
    return {f"r_{i}_{n}": item(q) for i, q in enumerate(queries) for n in TWO}


@pytest.mark.parametrize("name", LED)
def test_every_stand_in_and_every_layer_that_steps_back_is_there(name):
    layers = layered.LAYERED[name].layers
    ids = [x["id"] for x in layers]
    assert len(ids) == len(set(ids)) <= 24
    stand_ins, made = {x["id"] for x in layers if "real" in x and "leave" not in x}, [x["id"] for x in layers if "real" not in x]
    for x in LED[name]:
        assert set(x["leave"]) <= stand_ins
        assert all(any(m.startswith(k) for m in made) for k in x["instead"]), x["id"]


@pytest.mark.parametrize("name", LED)
def test_the_thing_itself_leads_and_its_stand_ins_leave(name):
    thing = layered.LAYERED[name]
    real = [q for x in thing.layers if "real" in x for q in x["real"].replace("+", "|").split("|")]
    found = layered.build(name, 3, 0, with_recordings(name, dict.fromkeys(real)))
    ids = {x["id"] for x in found["layers"]}
    assert {x["id"] for x in LED[name]} <= ids
    assert not {i for x in LED[name] for i in x["leave"]} & ids


@pytest.mark.parametrize("name", LED)
def test_without_these_recordings_a_sound_is_what_it_was(name):
    thing = layered.LAYERED[name]
    before = dataclasses.replace(thing, layers=[copy.deepcopy(x) for x in thing.layers if "leave" not in x])
    old = with_recordings(name, dict.fromkeys(q for x in before.layers if "real" in x for q in x["real"].split("|")))
    old = {k: v for k, v in old.items() if not any(all(any(t.startswith(w) for t in v["tags"]) for w in q.split()) for x in LED[name] for q in x["real"].split("|"))}
    assert layered.build(thing, 5, 1, old) == layered.build(before, 5, 1, old)


def test_no_other_recipe_finds_these_recordings_by_accident():
    theirs = {q for xs in LED.values() for x in xs for q in x["real"].split("|")}
    others = {q for thing in layered.LAYERED.values() for x in thing.layers if "real" in x and "leave" not in x for q in x["real"].replace("+", "|").split("|")}
    assert takes.NEAR and not theirs & others
    for theirs_ in theirs:
        for q in others:
            assert not all(any(t.startswith(w) or len(t) > 3 and w.startswith(t) for t in theirs_.split()) for w in q.split()), (theirs_, q)
