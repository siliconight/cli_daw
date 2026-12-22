import copy

import numpy as np
import pytest
from conftest import read_wav

from cli_daw import bounce
from cli_daw.errors import DawError
from cli_daw.production import SHAPES, _cube, _gain, lfo, pump
from cli_daw.song import validate


def level(audio, frame):
    return 20 * np.log10(np.abs(audio[frame:frame + 480]).max() + 1e-12)


def test_pumping_follows_the_kick_and_nothing_else(song, project):
    content = song({"pad": [(0, 7680, 69, 100)], "kick": [(960, 100, 36, 100), (4800, 100, 36, 100)]})
    plain = copy.deepcopy(content)
    assert pump(content, "pad", style="duck", depth_db=12, recover_beats=1, follow="kick") == 2
    before, after = (bounce.run(project(c, n), stems=True, sample_format="float32") for c, n in
                     ((plain, "a"), (content, "b")))
    a, b = (read_wav(f"{r['folder']}/stems/01-pad.wav") for r in (before, after))
    for beat, change in ((0.5, 0), (1, -12), (2.5, 0), (5, -12), (6.5, 0)):
        frame = int(beat * 24000)
        measured = level(b, frame) - level(a, frame)
        assert measured == pytest.approx(change, abs=0.8), beat
    assert (read_wav(f"{before['folder']}/stems/02-kick.wav") == read_wav(f"{after['folder']}/stems/02-kick.wav")).all()


def test_slow_songs_swell_in_a_straight_line_each_bar(song, project):
    content = song({"bass": [(0, 7680, 69, 100)]}, bpm=84)
    plain = copy.deepcopy(content)
    assert pump(content, "bass") == 2
    a, b = (read_wav(f"{bounce.run(project(c, n), stems=True, sample_format='float32')['folder']}/stems/01-bass.wav")
            for c, n in ((plain, "a"), (content, "b")))
    for beat in (0.5, 1, 2, 3, 4.5, 6):  # -5 dB on the bar line, rising to 0
        frame = round(beat * 60 / 84 * 48000)
        assert level(b, frame) - level(a, frame) == pytest.approx(-5 + 5 * (beat % 4) / 4, abs=0.15), beat


def test_fast_songs_duck_gently_on_the_beat(song):
    content = song({"pad": [(0, 7680, 69, 100)]}, bpm=124)
    assert pump(content, "pad", start=3840) == 4
    values = [p["value"] for p in content["tracks"][0]["gain_automation"]]
    assert min(values) == -4 and values[0] == 0 == max(values)


@pytest.mark.parametrize("control", ["gain", "pan"])
@pytest.mark.parametrize("shape", SHAPES)
def test_every_shape_stays_in_range_and_in_order(song, shape, control):
    content = song({"pad": [(0, 7680, 69, 100)]}, bars=6)
    assert lfo(content, "pad", shape, control=control, bars=0.75, depth=1, start=3840, end=5 * 3840) == 6
    points = content["tracks"][0][f"{control}_automation"]
    ticks, values = [p["tick"] for p in points], [p["value"] for p in points]
    assert ticks == sorted(set(ticks)) and ticks[0] == 0 and ticks[-1] == 5 * 3840
    assert values[0] == values[-1] == 0  # untouched outside those bars
    assert min(values) >= -1 and max(values) <= (0 if control == "gain" else 1) and len(set(values)) > 1
    validate(content)


def test_curves_bend_and_mix_softens(song):
    def halfway(**options):
        content = song({"pad": [(0, 7680, 69, 100)]})
        lfo(content, "pad", "ramp", depth=6, **options)
        points = content["tracks"][0]["gain_automation"]
        assert points[0]["value"] <= points[-1]["value"] == 0
        return float(np.interp(1920, [p["tick"] for p in points], [p["value"] for p in points])), points[0]["value"]
    assert halfway()[0] == pytest.approx(-3, abs=0.02)  # straight by default
    assert halfway(curve_up=1)[0] < -5 and halfway(curve_up=-1)[0] > -1.1
    assert halfway(mix=0.5)[1] == pytest.approx(20 * np.log10(0.5 + 0.5 * 10 ** (-6 / 20)), abs=0.01)
    for wrong in ({"mix": 0}, {"curve_up": 2}):
        with pytest.raises(DawError):
            halfway(**wrong)
    with pytest.raises(DawError):
        lfo(song({"pad": [(0, 10, 69, 100)]}), "pad", "sine", curve_up=0.5)


def test_random_movement_repeats_with_its_seed(song):
    def points(seed):
        content = song({"pad": [(0, 7680, 69, 100)]})
        lfo(content, "pad", "random", bars=0.25, seed=seed)
        return content["tracks"][0]["gain_automation"]
    assert points(1) == points(1) != points(2)


def test_movement_that_does_not_fit_is_refused(song):
    moving = song({"pad": [(0, 10, 69, 100)]})
    pump(moving, "pad")
    with pytest.raises(DawError):
        pump(moving, "pad")  # it already changes volume
    for options in ({"depth_db": 0}, {"style": "duck", "follow": "nope"}, {"start": 99999}, {"style": "wobble"}):
        with pytest.raises(DawError):
            pump(song({"pad": [(0, 10, 69, 100)]}), "pad", **options)


def test_eq_controls_match_the_plugin():
    assert _gain(0) == 0.5 and 0 <= _gain(-20) < _gain(-3) < 0.5 < _gain(3) < _gain(12) <= 1
    assert _cube(600, 600, 6400) == 0 and _cube(99999, 600, 6400) == 1
