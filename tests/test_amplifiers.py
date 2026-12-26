"""Our guitar amplifiers as plugins of a song."""

import copy

import numpy as np
import pytest
from conftest import read_wav

from cli_daw import bounce, evidence, meter, production, vcse
from cli_daw.catalog import Catalog

NOTES = [(i * 960, 700, 45, 40 + 10 * i) for i in range(8)]


@pytest.fixture
def guitars(song, project):
    made = project(song({"keys-1": NOTES, "keys-2": NOTES}))
    content = made.song
    for i, track in enumerate(content["tracks"]):
        track["inserts"] = production.amplifier(made, track["id"], "heavy", i)
        track["gain_db"] = 0
    made.commit(content, "Amps")
    return made


def test_a_heavy_song_has_two_different_amplifiers(guitars):
    names = [t["inserts"][0]["plugin"]["name"] for t in guitars.song["tracks"]]
    assert names == [vcse.HEAVY, vcse.AMPLIFIER]
    done = bounce.run(guitars, stems=True)
    one, two = (read_wav(f"{done['folder']}/{f['file']}") for f in done["files"] if f["role"] == "stem")
    assert abs(meter.loudness(one) - meter.loudness(two)) < 6 and np.corrcoef(one[:, 0], two[:, 0])[0, 1] < 0.98
    warnings = evidence.analyze(guitars, wanted=["all"], profile="quick")["warnings"]
    assert not any("offset" in w or "invalid" in w for w in warnings)
    rock = [production.amplifier(guitars, "x", "driven", i)[0] for i in (0, 1)]
    assert {r["plugin"]["name"] for r in rock} == {vcse.AMPLIFIER} and rock[0]["parameters"] != rock[1]["parameters"]


def test_an_older_song_plays_after_an_update_of_our_plugins(guitars):
    """An update brings new files for our own plugins. They come with the engine and are trusted like it, so nobody has to approve them again."""
    catalog = Catalog()
    for entry in catalog.plugins.values():
        if any(c["name"] in vcse.OURS for c in entry.get("classes", [])):
            entry["fingerprint"] = "0" * 64
    catalog.save()
    assert not bounce.run(guitars)["files"][0]["silent"]


def test_a_foreign_plugin_is_never_approved_on_the_way(song, project, approve):
    made = project(copy.deepcopy(song({"a": NOTES})))
    catalog = Catalog()
    for entry in catalog.plugins.values():
        entry["fingerprint"] = "0" * 64
    catalog.save()
    from cli_daw.errors import DawError
    with pytest.raises(DawError) as e:
        bounce.run(made)
    assert e.value.code == "plugin_changed"
