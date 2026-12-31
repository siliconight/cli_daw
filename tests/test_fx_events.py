"""What comes before and after a shot or a blow, when it lands, and low waves that push together."""

import json
from pathlib import Path

import numpy as np
import pytest

from cli_daw.fx import events, layered, samples, staging, vary
from cli_daw.fx import project as fx
from cli_daw.fx.make import make


def _grown(words, kind, count=2, seed=5):
    family = {"kind": kind, "words": events.mark(words), "seed": seed, "count": count}
    return vary.grow(family, samples.load())[0]


def _heard(sound):
    return fx.mix(sound, lambda layer: fx.shape_source(make(layer["make"]), layer))


def _starts(sound, prefix):
    return [x.get("at", 0) for x in sound["layers"] if x["id"].startswith(prefix)]


@pytest.mark.parametrize("text,to", [
    ("6 cinematic gunshots in a cave", "6 gunshots [trigger] in a cave"), ("a close up of a pistol shot", "a pistol shot [trigger]"),
    ("gunshot with a trigger click, then the bullet hits metal", "gunshot [trigger] [steel]"), ("gunshot then a ricochet", "gunshot [ricochet]"),
    ("a pistol shot hitting a wall", "a pistol shot [masonry]"), ("gunshot without the trigger click", "gunshot [no trigger]"),
    ("punch and he falls to the ground", "punch [fall]"), ("4 punches with bone crunch", "4 punches [bone]"), ("knockout punch", "punch [fall]"),
    ("3 punches with a whoosh and 3 gunshots with a trigger click in a hall", "3 punches [whoosh] and 3 gunshots [trigger] in a hall")])
def test_what_comes_before_and_after_is_understood(text, to):
    assert events.mark(text) == to and events.mark(to) == to


@pytest.mark.parametrize("text", ["gunshot", "close gunshot", "gunshot that hits metal", "bullet hits metal", "gunshots and ricochets", "a punch and a gunshot", "body falls to the ground",
                                  "punch with a scream", "gunshots with reverb", "a door slams, then footsteps", "a bone breaks", "cinematic explosion", "kick drum", "a dry fire"])
def test_other_sentences_stay_as_they_are(text):
    assert events.mark(text) == text


@pytest.mark.parametrize("kind,start", [("gunshot", "gunshot"), ("impact", "punch")])
def test_what_the_help_says_is_understood(kind, start):
    for name in events.FITS[kind]:
        assert events.mark(f"{start} {events.SAYS[name]}") == f"{start} [{name}]"
    assert set(events.LANDS.values()) <= set(layered.LAYERED)


def test_what_was_said_last_counts():
    assert events.read("gunshot [trigger], darker, [no trigger]") == ([], "gunshot  , darker,  ")
    assert events.mark("add a ricochet", "gunshot") == "[ricochet]" and events.mark("no whoosh", "impact") == "[no whoosh]" and events.mark("darker", "gunshot") == "darker"


@pytest.mark.parametrize("words,kind", [("gunshot", "gunshot"), ("punch", "impact")])
def test_a_plain_shot_or_blow_answers_at_once(words, kind):
    for sound in _grown(words, kind):
        audio, facts = _heard(sound)
        loud = np.abs(audio).max(1)
        assert "hit" not in sound and "hit_seconds" not in facts and int(np.argmax(loud > loud.max() * 0.5)) < 0.012 * fx.RATE


def test_cause_event_and_result_have_moments_of_their_own():
    shot = _grown("cinematic gunshot, then the bullet hits metal", "gunshot", 1)[0]
    trigger, body, tail, lands = (min(_starts(shot, p)) for p in ("trigger", "body", "tail", "land"))
    assert trigger < 0.01 and body - trigger > 0.035 and tail - body > 0.03 and lands - body > 0.2
    blow = _grown("cinematic punch with a broken nose, then he falls", "impact", 1)[0]
    body, bone, falls = (min(_starts(blow, p)) for p in ("body", "bone", "fall"))
    assert body - min(_starts(blow, "whoosh")) > 0.15 and 0.035 < bone - body < 0.08 and falls - body > 0.5


@pytest.mark.parametrize("words,kind", [("gunshot with a trigger click", "gunshot"), ("punch with a whoosh", "impact")])
def test_every_version_lands_at_the_moment_it_says(words, kind):
    sounds = _grown(words, kind, 3)
    assert len({s["hit"] for s in sounds}) == 1
    for sound in sounds:
        audio, facts = _heard(sound)
        loud = np.abs(audio).max(1)
        assert facts["hit_seconds"] == sound["hit"]
        assert abs(int(np.argmax(loud > loud.max() * 0.5)) / fx.RATE - sound["hit"]) < 0.012


def _pair(turned, late):
    wave = np.sin(2 * np.pi * 80 * np.arange(4800) / fx.RATE) * np.exp(-np.arange(4800) / 1500)
    other = np.roll(wave, late) * (-1 if turned else 1) * 0.7
    other[:max(0, late)] = 0
    ready = {"low": np.repeat(wave[:, None], 2, 1), "mid": np.repeat(other[:, None], 2, 1)}
    return {"layers": [{"id": "low"}, {"id": "mid"}]}, ready


def _sum(sound, ready):
    total = np.zeros((6000, 2))
    for x in sound["layers"]:
        at = round(x.get("at", 0) * fx.RATE)
        total[at:at + 4800] += ready[x["id"]]
    return float((total**2).sum())


@pytest.mark.parametrize("turned,late", [(True, 0), (False, 100), (True, 60)])
def test_low_waves_push_together(turned, late):
    sound, ready = _pair(turned, late)
    before = _sum(sound, ready)
    staging.together(sound, ready)
    alone = sum(float((a**2).sum()) for a in ready.values())
    assert _sum(sound, ready) > before * 1.05 and _sum(sound, ready) > 1.6 * alone
    assert all(0 <= x.get("at", 0) <= 0.0062 for x in sound["layers"])


def test_layers_that_come_later_and_loops_stay():
    sound, ready = _pair(True, 0)
    sound["layers"][1]["at"] = 0.05
    staging.together(sound, ready)
    assert sound["layers"][1] == {"id": "mid", "at": 0.05}
    sound, ready = _pair(True, 0)
    staging.together(sound | {"loop": True}, ready)
    assert "flip" not in sound["layers"][1]


def test_from_the_sentence_to_the_file(tmp_path, daw):
    root = tmp_path / "P"
    code, out = daw("fx", "new", root, "2 gunshots with a trigger click and 2 punches with a whoosh, then he falls")
    assert code == 0, out
    made = {f["kind"]: f for f in out["result"]["families"]}
    assert set(made) == {"gunshot", "impact"} and not out["result"]["unknown"]
    song = fx.FxProject.open(root).song
    assert all("hit" in s for s in song["sounds"].values())
    name = made["gunshot"]["family"]
    code, out = daw("fx", "change", root, name, "without the trigger click")
    assert code == 0 and not any("hit" in s for s in fx.FxProject.open(root).song["sounds"].values() if s["family"] == name)
    code, out = daw("fx", "change", root, name, "add a ricochet")
    assert code == 0 and any(x["id"].startswith("land") for s in fx.FxProject.open(root).song["sounds"].values() if s["family"] == name for x in s["layers"])
    code, out = daw("fx", "export", root)
    listed = json.loads((Path(out["result"]["folder"]) / "sources.json").read_text(encoding="utf-8"))["sounds"]
    assert code == 0 and all(("hit_seconds" in s) == (s["file"].startswith(made["impact"]["family"])) for s in listed)
