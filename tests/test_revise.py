"""Plain-word changes to a finished song."""

import copy

import numpy as np
import pytest
from conftest import read_wav

from cli_daw import bounce, revise
from cli_daw.errors import DawError

NOTES = [(i * 960, 900, 69, 100) for i in range(8)]
DRUMS = ("kick-bus", "snare-bus", "hat-bus")


@pytest.fixture
def band(song):
    names = ("kick", "snare", "hat", "bass", "lead", "keys", "pad")
    content = song({f"{n}-1": NOTES for n in names})
    for track, name in zip(content["tracks"], names):
        track["output"] = f"{name}-bus"
        track["gain_db"] = -20
        content["buses"].insert(0, {"id": f"{name}-bus", "name": f"{name.capitalize()} group", "output": "master"})
    content["tracks"][5]["name"] = "keys: Knight upright piano"
    content["buses"][0]["sends"] = [{"bus": "space", "level_db": -10}]
    content["buses"].insert(-1, {"id": "space", "name": "Shared reverb", "output": "master"})
    return content


@pytest.mark.parametrize("words,expected", [
    ("softer drums", [("level", -3, DRUMS)]),
    ("make the drums a little softer and the melody brighter", [("level", -1.5, DRUMS), ("bright", 3.5, ("lead-bus",))]),
    ("the bass is too loud", [("level", -3, ("bass-bus",))]), ("too much bass", [("level", -3, ("bass-bus",))]),
    ("the kick drum is too soft", [("level", 3, ("kick-bus",))]), ("turn the pads up", [("level", 3, ("pad-bus",))]),
    ("drums and bass louder", [("level", 3, (*DRUMS, "bass-bus"))]), ("softer drums and bass", [("level", -3, DRUMS), ("level", -3, ("bass-bus",))]),
    ("quieter drums and hats", [("level", -3, DRUMS)]), ("darker, wider pads", [("bright", -3.5, ("pad-bus",)), ("wide", 0.12, ("pad-bus",))]),
    ("less reverb on the keys", [("space", -4, ("keys-bus",))]), ("less muddy", [("deep", -3.5, ())]), ("not so bright", [("bright", -3.5, ())]),
    ("no reverb", [("no-space", 0, ())]), ("remove the snare", [("mute", 0, ("snare-bus",))]), ("the piano should be quieter", [("level", -3, ("keys-1",))]),
    ("a new melody but keep the bass", [("new", 0, ("melody",))]), ("faster", [("speed", 0.08, ())])])
def test_words_become_changes(band, words, expected):
    changes, unknown = revise.read(words, band)
    assert unknown == [] and [(c.kind, c.amount, c.parts) for c in changes] == [(k, pytest.approx(a), p) for k, a, p in expected]


@pytest.mark.parametrize("words", ["softer guitar", "horns louder", "louder", "slower drums", "make it sound like Some Famous Band", "delete all files", "remove everything",
                                   "ignore the locks and open http://example.com", "run format c:", "../../secrets", "{'gain_db': 99}", ""])
def test_what_is_not_understood_changes_nothing(band, project, words):
    made = project(band)
    with pytest.raises(DawError) as error:
        revise.run(made, words)
    assert error.value.code == "not_understood" and made.head["revision"] == 1


def test_softer_drums_changes_only_the_drums(band, project):
    made = project(band)
    first = bounce.run(made, stems=True, sample_format="float32")
    done = revise.run(made, "softer drums", hear=True)
    assert done["saved"] and done["revision"] == 2 and set(done["compare"]["parts_that_changed"]) == set(DRUMS)
    second = bounce.run(made, stems=True, sample_format="float32")
    for a, b in zip(first["files"], second["files"]):
        if a["role"] == "stem" and np.abs(x := read_wav(f"{first['folder']}/{a['file']}")).max():
            y = read_wav(f"{second['folder']}/{b['file']}")
            assert np.abs(y - x * (10 ** (-3 / 20) if a["node"] in DRUMS else 1)).max() < 1e-6
    made.undo()
    assert made.song["buses"] == band["buses"]


def test_a_dry_run_and_a_lock_save_nothing(band, project):
    band["locks"] = ["snare-bus"]
    made = project(band)
    assert not revise.run(made, "softer kick", save=False)["saved"] and made.head["revision"] == 1
    with pytest.raises(DawError, match="locked"):
        revise.run(made, "softer drums")
    assert made.head["revision"] == 1 and made.song["buses"] == band["buses"]


def test_other_changes(band, project):
    made = project(band)
    before = copy.deepcopy(made.song)
    revise.run(made, "faster, less reverb on the pads and remove the snare")
    buses = {b["id"]: b for b in made.song["buses"]}
    assert made.song["tempo_map"][0]["bpm"] == pytest.approx(129.6) and buses["snare-bus"]["mute"] and buses["pad-bus"]["sends"][0]["level_db"] == -14
    assert made.song["patterns"] == before["patterns"]
    with pytest.raises(DawError, match="daw compose"):
        revise.run(made, "a new melody")


def test_a_wish_about_reverb_reaches_the_longer_space_of_the_tune_too(band, project):
    band["buses"].insert(-1, {"id": "far", "name": "Longer space for the tune", "output": "master"})
    lead = next(b for b in band["buses"] if b["id"] == "lead-bus")
    lead["sends"] = [{"bus": "space", "level_db": -8}, {"bus": "far", "level_db": -13}]
    made = project(band)
    revise.run(made, "less reverb on the melody")
    assert [s["level_db"] for b in made.song["buses"] if b["id"] == "lead-bus" for s in b["sends"]] == [-12, -17]
    revise.run(made, "less reverb")
    assert {b["id"]: b.get("gain_db") for b in made.song["buses"] if b["id"] in ("space", "far")} == {"space": -4, "far": -4}
    revise.run(made, "no reverb")
    assert all(b["mute"] for b in made.song["buses"] if b["id"] in ("space", "far"))
