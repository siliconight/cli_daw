import copy

import numpy as np
import pytest
from conftest import read_wav

from cli_daw import bounce
from cli_daw.errors import DawError
from cli_daw.production import _cube, _gain, pump


def level(audio, frame):
    return 20 * np.log10(np.abs(audio[frame:frame + 480]).max() + 1e-12)


def test_pumping_follows_the_kick_and_nothing_else(song, project):
    content = song({"pad": [(0, 7680, 69, 100)], "kick": [(960, 100, 36, 100), (4800, 100, 36, 100)]})
    plain = copy.deepcopy(content)
    assert pump(content, "pad", depth_db=12, recover_beats=1, follow="kick") == 2
    before, after = (bounce.run(project(c, n), stems=True, sample_format="float32") for c, n in
                     ((plain, "a"), (content, "b")))
    a, b = (read_wav(f"{r['folder']}/stems/01-pad.wav") for r in (before, after))
    for beat, change in ((0.5, 0), (1, -12), (2.5, 0), (5, -12), (6.5, 0)):
        frame = int(beat * 24000)
        measured = level(b, frame) - level(a, frame)
        assert measured == pytest.approx(change, abs=0.8), beat
    assert (read_wav(f"{before['folder']}/stems/02-kick.wav") == read_wav(f"{after['folder']}/stems/02-kick.wav")).all()


def test_pumping_on_the_beat_and_its_limits(song):
    content = song({"pad": [(0, 7680, 69, 100)]})
    assert pump(content, "pad", every_beats=0.5, recover_beats=4, start=3840) == 8
    points = content["tracks"][0]["gain_automation"]
    ticks = [p["tick"] for p in points]
    assert ticks == sorted(set(ticks)) and points[0] == {"tick": 0, "value": 0.0}
    for options in ({}, {"depth_db": 0}, {"follow": "nope"}, {"start": 99999}):
        with pytest.raises(DawError):  # the first: it already has volume changes
            pump(content if not options else song({"pad": [(0, 10, 69, 100)]}), "pad", **options)


def test_eq_controls_match_the_plugin():
    assert _gain(0) == 0.5 and 0 <= _gain(-20) < _gain(-3) < 0.5 < _gain(3) < _gain(12) <= 1
    assert _cube(600, 600, 6400) == 0 and _cube(99999, 600, 6400) == 1
